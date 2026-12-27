"""The scores and the memory card of a Neo Geo game made with the player's own BIOS, for the same game made again with NeoFree BIOS.

Each BIOS sets the backup memory up its own way, so the old memory as it is would be set up again and its scores lost. Kept from it: the
game's own block and the card, put in a memory that NeoFree BIOS set up by itself in a hidden run of the new game. A second hidden run
must accept that memory and leave the card as it was, or nothing is delivered. Whether the scores came is another fact: some games write in
their block, or make their default scores again, at every start (`scores_after`). The settings of the BIOS menu (difficulty, coins) and the
memory card of the console mode (F11) are not taken.

The old save is only read, and a NeoFree save that exists is never replaced: this happens once per game. Nothing is taken while the game
runs: it writes its scores when it closes. What could not be tried (the game open, Stop, a file held) is tried again at a later conversion
or batch, until it is done, refused, or the game made with NeoFree BIOS was played (batch.py). It is in no stamp (the player's files, not the
game's). Original work: MIT."""
from __future__ import annotations

import contextlib
from dataclasses import dataclass, replace
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import uuid

# neogeo_persistence.c: a header of 128 bytes, the backup RAM of the board, the memory card.
MAGIC, HEADER, NVRAM, CARD = b'RRNVS001', 128, 65536, 2048
BLOCK = slice(0x320, 0x1320)            # the block of the one cartridge of our board
# What a save of the player's own BIOS is named after: `neogeo.validate_bios` accepts one content only (sizes and CRCs), whose identity this is.
OWN_BIOS = 'cd215066ed98c9c7877eaab617dec2af118ef8478659f98790d033d105aaad42'
# SHA-256 of the console BIOS (neo-epo.bin) the same archive may hold: `validate_bios` accepts one content of it too.
OWN_CONSOLE_BIOS = '70f7906d68acbc3630b6e7792ebb485288b05ca72c6d4c243e07e230aae8d1e4'
# A button of player 1 with no credit, near the end: the game writes its memory only once somebody played.
FRAMES, PRESS = 2400, '0 00 00 0 0\n2300 80 00 0 0\n2308 00 00 0 0\n'
LIMIT = 240


CARRIED, LOST, UNSURE, WAITING = 'carried', 'not carried', 'not shown', 'waiting'
TRIES = 3
LATER = 'Close the game and convert it again before you play it: once it has scores of its own, those stay in their own save.'


@dataclass(frozen=True)
class Outcome:
    """What became of the card and of the scores, two facts, and the line for the log. `final`: it is not tried again. `tries`: how many
    times the hidden runs failed (`TRIES` is the last); a game that is open, or Stop, is no try."""
    card: str
    scores: str
    line: str
    final: bool = True
    tries: int = 0

    def record(self) -> dict:
        """The report's `own_bios_scores`."""
        return {'final': self.final, 'card': self.card, 'scores': self.scores, 'settings': LOST, 'note': self.line,
                **({'tries': self.tries} if self.tries else {})}


def waiting(why: str, tries: int = 0) -> Outcome:
    return Outcome(WAITING, WAITING, f'the scores and the memory card made with your own BIOS were not carried over yet: {why}', False, tries)


def failed(tries: int) -> Outcome:
    """A hidden run of the game did not end well, for the `tries`th time."""
    if tries >= TRIES:
        return replace(refused(f'the hidden runs of the game failed {tries} times'), tries=tries)
    return waiting('a hidden run of the game did not end well. It is tried again the next time the game is converted.', tries)


def refused(why: str) -> Outcome:
    return Outcome(LOST, LOST, f'the scores and the memory card made with your own BIOS could not be carried over ({why}): the game starts '
                               'fresh, and their save stays as it was.')


def checksum(memory: bytes) -> int:
    value = 14695981039346656037
    for byte in memory:
        value = ((value ^ byte) * 1099511628211) & 0xFFFFFFFFFFFFFFFF
    return value


def packed(identity: str, memory: bytes) -> bytes:
    word = lambda value: value.to_bytes(4, 'little')
    head = MAGIC + word(1) + word(3) + word(len(memory)) + word(0) + checksum(memory).to_bytes(8, 'little') + identity.encode('ascii')
    return (head + word(NVRAM) + word(CARD)).ljust(HEADER, b'\0') + memory


def memory_in(data: bytes, identity: str) -> bytes | None:
    """The memory of a save file's content, None when it is damaged or another game's."""
    return data[HEADER:] if len(data) == HEADER + NVRAM + CARD and data == packed(identity, data[HEADER:]) else None


def content(path: Path) -> bytes | None:
    """A save file as it is, None when there is none. One that is there and cannot be read raises."""
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def own_identity(cart: str) -> str:
    """The name of the arcade save of a game made with the player's own BIOS (neogeo_build.state_config)."""
    return hashlib.sha256(json.dumps({'cart': cart, 'bios': OWN_BIOS, 'system': 'mvs', 'region': 'eu'}, sort_keys=True).encode()).hexdigest()


def own_console_identity(cart: str) -> str:
    """The name of the console mode's save (F11) of that game (neogeo_build.aes_identity)."""
    return hashlib.sha256(json.dumps({'cart': cart, 'bios': OWN_BIOS, 'aes': OWN_CONSOLE_BIOS, 'system': 'aes', 'region': 'eu'},
                                     sort_keys=True).encode()).hexdigest()


def save_path(folder: Path, identity: str) -> Path:
    return folder / 'datas' / 'saves' / f'NeoGeo-{identity}.rrsave'


def _run(executable: Path, folder: Path, identity: str, memory: bytes) -> bytes | None:
    """The memory a hidden run of the game leaves, started from `memory`."""
    from .conversion_common import spawn
    save = save_path(folder, identity)
    save.parent.mkdir(parents=True, exist_ok=True)
    save.write_bytes(packed(identity, memory))
    script = folder / 'press.inputs'
    script.write_text(PRESS, encoding='ascii', newline='\n')
    try:
        done = spawn([executable, '--headless', '--mvs', '--frames', FRAMES, '--persistent-memory', '--script', script,
                      '--report', folder / 'run.json'], cwd=folder, timeout=LIMIT, capture_output=True)
    except subprocess.TimeoutExpired:
        return None
    return memory_in(content(save) or b'', identity) if done.returncode == 0 else None


def merged(old: bytes, new: bytes) -> bytes:
    memory = bytearray(new)
    memory[BLOCK] = old[BLOCK]
    memory[NVRAM:] = old[NVRAM:]
    return bytes(memory)


def scores_after(old: bytes, fresh: bytes, after: bytes) -> str:
    """What a start of the game did to its block: the bytes where the player's scores differ from the ones the game makes by itself are
    all there, all gone, or neither (the game wrote in them: whether the scores show is not known)."""
    apart = [place for place in range(BLOCK.start, BLOCK.stop) if old[place] != fresh[place]]
    if all(after[place] == old[place] for place in apart):
        return CARRIED
    return LOST if all(after[place] == fresh[place] for place in apart) else UNSURE


SAID = {CARRIED: 'the scores and the memory card made with your own BIOS were carried over (the settings of its menu were not).',
        LOST: 'the memory card made with your own BIOS was carried over; the scores were not: this game makes its own again when it starts.',
        UNSURE: 'the memory card made with your own BIOS was carried over; the scores were put in the game too, but it writes in them when it '
                'starts: whether they show was not checked.'}
CONSOLE_CARD = ' The memory card of the console mode (F11) stays in its own save.'


def take_over(folder: Path, executable: Path, report: dict, open_now=lambda: False, tries: int = 0) -> Outcome | None:
    """The game of `report`, in `folder`, was made with NeoFree BIOS: what became of its scores of the player's own BIOS. None when there is
    nothing to do. `open_now()`: whether the game is being played, asked before the save is read and before the new one is written.
    `tries`: the hidden runs that failed before."""
    from .neogeo_home import family_identity
    from .neogeo_neofree import FAMILY
    cart = (report.get('prepared_cartridge') or {}).get('sha256')
    if (report.get('bios') or {}).get('family') != FAMILY or not cart:
        return None
    identity, own = family_identity(cart, FAMILY), own_identity(cart)
    target, source = save_path(folder, identity), save_path(folder, own)
    if target.exists():
        return None
    console = save_path(folder, own_console_identity(cart)).is_file()
    if not source.is_file():
        return Outcome(LOST, LOST, 'only the console mode (F11) was played with your own BIOS: its memory card stays in its own save.') if console else None
    if open_now():
        return waiting(f'the game is open. {LATER}', tries)
    kept = content(source)
    if kept is None:
        return None
    old = memory_in(kept, own)
    if old is None:
        return refused('their save is damaged')
    # The clean-up may meet a file an antivirus still holds: what was found out stands all the same.
    with tempfile.TemporaryDirectory(prefix='neofree-save-', ignore_cleanup_errors=True) as scratch:
        room = Path(scratch)
        binary = room / ('game.exe' if os.name == 'nt' else 'game')
        shutil.copy2(executable, binary)
        fresh = _run(binary, room, identity, bytes(NVRAM + CARD))
        if fresh is None:
            return failed(tries + 1)
        if not any(fresh[:NVRAM]):
            return refused('the game keeps no memory of its own')
        memory = merged(old, fresh)
        after = _run(binary, room, identity, memory)
        if after is None:
            return failed(tries + 1)
        if after[NVRAM:] != old[NVRAM:]:
            return refused('the game did not keep the card')
    if open_now() or content(source) != kept:
        return waiting(f'the game was opened meanwhile. {LATER}', tries)
    if not deliver(target, packed(identity, memory)):
        return None
    scores = scores_after(old, fresh, after)
    return Outcome(CARRIED, scores, SAID[scores] + (CONSOLE_CARD if console else ''))


def deliver(target: Path, data: bytes) -> bool:
    """`data` as the new save `target`, whole or not at all; False when one is there: never over a save written meanwhile."""
    target.parent.mkdir(parents=True, exist_ok=True)
    staged = target.with_name(f'{target.name}.{uuid.uuid4().hex}.new')
    try:
        staged.write_bytes(data)
        try:
            os.link(staged, target)
        except FileExistsError:
            return False
        except OSError:                             # a drive without hard links
            if target.exists():
                return False
            os.replace(staged, target)
        return True
    finally:
        with contextlib.suppress(OSError):          # held by another program: the save is there all the same
            staged.unlink(missing_ok=True)
