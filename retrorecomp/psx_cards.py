"""PlayStation memory cards (the 128 KiB .mcr form): the saves of several cards put into one new card (Retro-Recomp's own code, MIT).

A game converted once per disc (« Game.exe », « Game (2).exe ») kept one card per exe. Its discs grouped into one game (1.15.7) give one new
game with its own card: the first time that game is delivered, and only when its card does not exist yet, its card is made from the old ones
(`merge`). The old cards are only read, never written over or removed; what does not go in stays in them and is named.

The card: 16 blocks of 8 KiB. Block 0 holds the header frame (« MC ») and fifteen directory frames of 128 bytes, one per data block 1 to 15:
its state (0x51 the first block of a save, 0x52 a middle one, 0x53 the last, 0xA0 free, 0xA1 to 0xA3 a deleted save's), the save's size in its
first frame, the next block of the save (0 to 14, 0xFFFF for none), the file name (20 bytes) and an XOR check of the frame's first 127 bytes.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

CARD_BYTES = 128 * 1024
BLOCK = 8192
FRAME = 128
SLOTS = 15
FIRST, MIDDLE, LAST, FREE = 0x51, 0x52, 0x53, 0xA0
NONE = 0xFFFF


@dataclass(frozen=True)
class Save:
    name: str
    size: int
    blocks: tuple          # the data of each of its blocks, in order (8 KiB each)

    @property
    def data(self) -> bytes:
        return b''.join(self.blocks)


def _frame(card: bytes, slot: int) -> bytes:
    return card[FRAME * (slot + 1):FRAME * (slot + 2)]


def valid(card: bytes) -> bool:
    return len(card) == CARD_BYTES and card[:2] == b'MC'


def saves(card: bytes) -> list[Save]:
    """The saves of a card, in the order of their first blocks. A broken chain (a loop, a block out of range) ends that save's reading."""
    if not valid(card):
        return []
    out = []
    for slot in range(SLOTS):
        frame = _frame(card, slot)
        if frame[0] != FIRST:
            continue
        name = frame[0x0A:0x1E].split(b'\0', 1)[0].decode('ascii', errors='replace')
        size = int.from_bytes(frame[4:8], 'little')
        chain, seen, at = [], set(), slot
        while 0 <= at < SLOTS and at not in seen:
            seen.add(at)
            chain.append(card[BLOCK * (at + 1):BLOCK * (at + 2)])
            nxt = int.from_bytes(_frame(card, at)[8:10], 'little')
            if nxt == NONE:
                break
            at = nxt
        out.append(Save(name, size, tuple(chain)))
    return out


def _entry(state: int, size: int, nxt: int, name: str) -> bytes:
    frame = bytearray(FRAME)
    frame[0] = state
    frame[4:8] = size.to_bytes(4, 'little')
    frame[8:10] = nxt.to_bytes(2, 'little')
    raw = name.encode('ascii', errors='replace')[:20]
    frame[0x0A:0x0A + len(raw)] = raw
    check = 0
    for byte in frame[:FRAME - 1]:
        check ^= byte
    frame[FRAME - 1] = check
    return bytes(frame)


def _free_slots(card: bytearray) -> list[int]:
    return [slot for slot in range(SLOTS) if _frame(card, slot)[0] in (FREE, 0xA1, 0xA2, 0xA3, 0x00)]


def _remove(card: bytearray, name: str) -> None:
    for slot in range(SLOTS):
        frame = _frame(card, slot)
        if frame[0] == FIRST and frame[0x0A:0x1E].split(b'\0', 1)[0].decode('ascii', errors='replace') == name:
            at, seen = slot, set()
            while 0 <= at < SLOTS and at not in seen:
                seen.add(at)
                nxt = int.from_bytes(_frame(card, at)[8:10], 'little')
                card[FRAME * (at + 1):FRAME * (at + 2)] = _entry(FREE, 0, NONE, '')
                if nxt == NONE:
                    break
                at = nxt
            return


def _put(card: bytearray, save: Save) -> bool:
    free = _free_slots(card)
    if len(free) < len(save.blocks):
        return False
    slots = free[:len(save.blocks)]
    for index, slot in enumerate(slots):
        last = index == len(slots) - 1
        state = FIRST if index == 0 else LAST if last else MIDDLE
        card[FRAME * (slot + 1):FRAME * (slot + 2)] = _entry(state, save.size if index == 0 else 0, NONE if last else slots[index + 1],
                                                             save.name if index == 0 else '')
        card[BLOCK * (slot + 1):BLOCK * (slot + 2)] = save.blocks[index]
    return True


def blank() -> bytes:
    """An empty, formatted card."""
    card = bytearray(CARD_BYTES)
    card[:2] = b'MC'
    card[FRAME - 1] = 0x0E                      # the XOR of the header frame's « MC »
    for slot in range(SLOTS):
        card[FRAME * (slot + 1):FRAME * (slot + 2)] = _entry(FREE, 0, NONE, '')
    return bytes(card)


@dataclass
class Merged:
    card: bytes
    taken: list            # (card name, save name) put in the new card
    left: list             # (card name, save name, why) that stayed in its old card


def merge(cards: list[tuple[str, bytes, float]]) -> Merged | None:
    """One card from several (name, bytes, modification time), the first one's (disc 1's) as its base. A save another card holds too: the
    same bytes are put in once; different bytes, the newer card's are put in and the other stays in its card. A save that does not fit stays
    where it is. None when no card can be read."""
    readable = [(name, data, when) for name, data, when in cards if valid(data)]
    if not readable:
        return None
    base_name, base, base_when = readable[0]
    card = bytearray(base)
    owner = {save.name: (base_name, base_when, save.data) for save in saves(base)}
    taken = [(base_name, save.name) for save in saves(base)]
    left = []
    for name, data, when in readable[1:]:
        for save in saves(data):
            held = owner.get(save.name)
            if held is not None and held[2] == save.data:
                continue
            if held is not None and when <= held[1]:
                left.append((name, save.name, 'an older copy of a save the new card holds'))
                continue
            trial = bytearray(card)             # the older copy leaves only when the newer one fits
            if held is not None:
                _remove(trial, save.name)
            if _put(trial, save):
                card = trial
                if held is not None:
                    taken = [entry for entry in taken if entry[1] != save.name]
                    left.append((held[0], save.name, 'an older copy of a save the new card holds'))
                owner[save.name] = (name, when, save.data)
                taken.append((name, save.name))
            else:
                left.append((name, save.name, 'no room left on the new card'))
    return Merged(bytes(card), taken, left)


def merge_files(sources: list[Path], target: Path) -> Merged | None:
    """`merge` of card files into `target`, written only when it does not exist yet (a card is never written over). None: nothing done."""
    if target.exists():
        return None
    cards = []
    for path in sources:
        try:
            if path.is_file() and path.stat().st_size == CARD_BYTES:
                cards.append((path.name, path.read_bytes(), path.stat().st_mtime))
        except OSError:
            continue
    merged = merge(cards)
    if merged is None:
        return None
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(target, 'xb') as out:     # never over a card that appeared meanwhile
            out.write(merged.card)
    except FileExistsError:
        return None
    return merged


def card_file(folder: Path, title: str, identity: str) -> Path:
    """The card of the game `identity` exported in `folder`, where its exe writes it (psx_main.c: rr_game_data_file « saves »,
    RR16_STATE_NAME from psx_build.state_config: the title's file name without its extension)."""
    from .core import executable_name
    import os
    stem = Path(executable_name(title)).stem if os.name == 'nt' else executable_name(title)
    return folder / 'datas' / 'saves' / f'{stem}-{identity[:12]}.mcr'


def cards_of(folder: Path, identity: str) -> list[Path]:
    """The cards an export of `identity` wrote in `folder` (whatever its title was then), newest first."""
    try:
        found = [path for path in (folder / 'datas' / 'saves').glob(f'*-{identity[:12]}.mcr') if path.is_file()]
    except OSError:
        return []
    return sorted(found, key=lambda path: -path.stat().st_mtime)


def carry(folder: Path, title: str, identity: str, parts) -> list[str]:
    """The new game's card made from the cards of its discs' own exports (`parts`: their identities, disc 1 first), when it has none
    yet: the log's lines (empty when nothing was done)."""
    target = card_file(Path(folder), title, identity)
    sources = [card for part in parts for card in cards_of(Path(folder), part)[:1]]
    if not sources or target.exists():
        return []
    merged = merge_files(sources, target)
    if merged is None:
        return []
    lines = [f'memory card made from the cards of the exes made per disc ({", ".join(path.name for path in sources)}): '
             f'{len(merged.taken)} save(s) in {target.name}; those cards are kept as they are']
    lines += [f'save {save!r} stays in {card} only: {why}' for card, save, why in merged.left]
    return lines
