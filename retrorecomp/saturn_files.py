"""The code files of a Saturn disc, and where each one runs in work RAM.

A game loads its program in pieces: the first file at start, then others (a stage, a menu, a film player) over one another at the same place.
The engine's preparation run only keeps the code it met, so the pieces it never loaded would stay interpreted. Nothing on the disc says where a
file goes, but two things tell it, and neither needs a hand-written list:

* **seen** (`place`): the preparation run recorded every word it executed in work RAM (`execution.json`, `ram_words`). A file whose bytes are
  those words at one address was loaded there.
* **linked** (`link_base`): SH-2 code calls by absolute address (`mov.l @(d,pc),Rn` then `jsr @Rn`). The one base that puts the called
  addresses of a file on its own function starts is the address it was linked for. This finds the pieces the run never loaded: whole games on
  Sonic Jam's disc, of which a run plays one.

A wrong placement costs build time, never correctness: the engine runs a module only where memory holds exactly its code, and interprets
(counted) otherwise. A compressed file matches neither test and is left out.
"""
from __future__ import annotations

import bisect
from collections import Counter, defaultdict
from dataclasses import dataclass
import re

from . import psx_disc
from .saturn_disc import USER, SaturnFile, _le32

MIN_FILE, MAX_FILE = 0x100, 0x100000          # a piece of program: from a few instructions to a whole work RAM bank
MAX_DIRECTORY = 64 * USER
MAX_FILES = 8192
BANKS = ((0x00200000, 0x00300000), (0x06000000, 0x06100000))
CACHE_THROUGH = 0x20000000
ANCHOR = 16                                    # bytes of executed code looked for in the files
ANCHORS_PER_PAGE = 4
MIN_NEW = 64                                   # executed words a placement must explain that no better one did
MOST_ENTRIES = 2400                            # of one file: the generator takes them on its command line (about 3,000 on Windows)
MOST_CALLS = 1500                              # of one file that vote for its address: Sonic Jam's largest program has 542
MOST_BASES = 200                               # the addresses with the most calls that are looked at
MIN_CALLS = 8                                  # absolute calls that must land on function starts for a linked base
LINK_SHARE = 0.5                               # of the calls that would fall inside the file at that base
KNOWN_CALLS, KNOWN_SHARE = 3, 0.8              # the same for a base other files already proved (a game's overlay slot)
STRANGER_SHARE = 0.1                           # of the executed words inside a seen file that nothing placed explains: more is a partial copy
MIN_RETURNS = 4
RTS, RTE, NOP, RETURN = 0x000B, 0x002B, 0x0009, b'\x00\x0b'
SAVE_PR = 0x4F22                              # sts.l pr,@-r15


@dataclass(frozen=True)
class Placement:
    """One file at one address. `kind`: `seen` in the preparation run, or `linked` (its own calls give the address)."""
    name: str
    base: int
    data: bytes
    kind: str
    weight: int                                # executed words explained, or calls landing on a function start

    @property
    def end(self) -> int:
        return self.base + len(self.data)


def walk(disc: psx_disc.Disc) -> list[SaturnFile]:
    """Every file of the data track's ISO 9660 tree, by path. A damaged record ends its directory: the list only feeds a search."""
    base = disc.tracks[0].start
    volume = disc.user(base + 16)
    root = volume[156:156 + 34]
    found, pending, seen = [], [('', _le32(root, 2), _le32(root, 10))], set()
    while pending and len(found) < MAX_FILES:
        path, start, size = pending.pop()
        if start in seen or not 0 < size <= MAX_DIRECTORY:
            continue
        seen.add(start)
        try:
            data = b''.join(disc.user(base + start + n) for n in range(-(-size // USER)))
        except psx_disc.DiscError:
            continue
        offset = 0
        while offset < size:
            length = data[offset]
            if length == 0:
                offset = (offset // USER + 1) * USER
                continue
            record = data[offset:offset + length]
            offset += length
            if length < 34 or len(record) < length or 33 + record[32] > length:
                break
            name = record[33:33 + record[32]]
            if name in (b'\0', b'\1'):
                continue
            entry = path + name.decode('latin-1'), _le32(record, 2), _le32(record, 10)
            if record[25] & 2:
                pending.append((entry[0] + '/', *entry[1:]))
            else:
                found.append(SaturnFile(*entry))
    return sorted(found, key=lambda file: (file.start, file.name))


def read(disc: psx_disc.Disc, file: SaturnFile) -> bytes:
    base = disc.tracks[0].start + file.start
    return b''.join(disc.user(base + n) for n in range(-(-file.size // USER)))[:file.size]


def candidates(disc: psx_disc.Disc, skip: int | None = None) -> dict[str, bytes]:
    """The files that may hold program code, by path (`skip`: the first file's sector, a module of its own already), each content once."""
    out, contents = {}, set()
    for file in walk(disc):
        if file.start == skip or not MIN_FILE <= file.size <= MAX_FILE:
            continue
        try:
            data = read(disc, file)
        except psx_disc.DiscError:
            continue
        data = data[:len(data) & ~1]
        if data.count(RETURN) >= MIN_RETURNS and data not in contents:     # no return at all: pictures, sounds, compressed data
            contents.add(data)
            out[file.name] = data
    return out


def executed_words(evidence: dict) -> dict[int, set[int]]:
    """The preparation run's executed work-RAM words: address -> every word seen there (several when code was replaced)."""
    words: dict[int, set[int]] = defaultdict(set)
    for address, word in evidence['ram_words']:
        words[int(address, 16)].add(int(word, 16))
    return words


def _anchors(words: dict[int, set[int]]) -> list[tuple[int, re.Pattern]]:
    """Runs of executed words to look for in the files: the longest few of each 4 KiB page. Where pieces replaced one another, a place has
    several words and any of them matches there; a run with fewer of those is looked for first."""
    pages = defaultdict(list)
    ordered = sorted(words)
    run: list[int] = []
    for address in [*ordered, None]:
        if run and (address != run[-1] + 2 if address is not None else True):
            for at in range(0, len(run) - ANCHOR // 2 + 1, ANCHOR // 2):
                piece = run[at:at + ANCHOR // 2]
                pages[piece[0] >> 12].append((sum(len(words[a]) for a in piece), piece[0], piece))
            run = []
        if address is not None:
            run.append(address)
    out = []
    for group in pages.values():
        for _, first, piece in sorted(group)[:ANCHORS_PER_PAGE]:
            # Each place in turn: the word seen there, or one of those seen.
            out.append((first, re.compile(b''.join(b'(?:' + b'|'.join(re.escape(word.to_bytes(2, 'big')) for word in sorted(words[address]))
                                                   + b')' for address in piece), re.DOTALL)))
    return out


def _inside_bank(base: int, size: int) -> bool:
    return any(first <= base and base + size <= end for first, end in BANKS)


def place(words: dict[int, set[int]], files: dict[str, bytes]) -> list[Placement]:
    """The files the preparation run executed, each at its address, best explained first. A file is kept when it explains enough executed
    words that the placements before it did not."""
    joined, starts, names = bytearray(), [], []
    for name, data in files.items():
        starts.append(len(joined))
        names.append(name)
        joined += data + bytes(ANCHOR)
    joined = bytes(joined)
    found = set()
    for address, code in _anchors(words):
        for match in code.finditer(joined):
            at = match.start()
            index = bisect.bisect_right(starts, at) - 1
            offset = at - starts[index]
            if not offset & 1:
                found.add((names[index], address - offset))
    addresses = sorted(words)
    scored = []
    for name, base in found:
        data = files[name]
        first, last = bisect.bisect_left(addresses, base), bisect.bisect_left(addresses, base + len(data))
        own = {(address, word) for address in addresses[first:last]
               if (word := int.from_bytes(data[address - base:address - base + 2], 'big')) in words[address]}
        scored.append((len(own), name, base, own))
    explained, kept = set(), []
    for _, name, base, own in sorted(scored, key=lambda row: (-row[0], row[1], row[2])):
        new = own - explained
        if len(new) < MIN_NEW or len(new) * 2 < len(own):
            continue
        if _inside_bank(base, len(files[name])):
            explained |= own
            kept.append(Placement(name, base, files[name], 'seen', len(own)))
    # A piece of a file copied elsewhere explains little of what ran around it: the RAM image covers it, not the whole file.
    known = {address for address, _ in explained}
    out = []
    for item in kept:
        inside = addresses[bisect.bisect_left(addresses, item.base):bisect.bisect_left(addresses, item.end)]
        if sum(1 for address in inside if address not in known) <= STRANGER_SHARE * len(inside):
            out.append(item)
    return out


def _words(data: bytes) -> list[int]:
    return [data[n] << 8 | data[n + 1] for n in range(0, len(data) - 1, 2)]


def absolute_calls(data: bytes) -> Counter:
    """The addresses a file's code calls by `mov.l @(d,pc),Rn` / `jsr @Rn` (or jumps to by `jmp`), from its own literals. The base's two low
    bits do not matter: the literal is taken from the instruction's 4-byte aligned place, and program files start aligned."""
    code = _words(data)
    out: Counter = Counter()
    for index, word in enumerate(code):
        if word & 0xF0FF not in (0x400B, 0x402B):
            continue
        register = word >> 8 & 15
        for back in range(1, 5):               # the load sits a few instructions before the call at most
            if index < back:
                break
            load = code[index - back]
            if load >> 8 == 0xD0 | register:
                at = ((index - back) * 2 + 4 & ~3) + (load & 255) * 4
                if at + 4 <= len(data):
                    out[int.from_bytes(data[at:at + 4], 'big') & ~CACHE_THROUGH] += 1
                break
    return out


def _literals(code: list[int]) -> set[int]:
    """The offsets of the constants the code loads from beside itself (`mov.l @(d,pc),Rn`, `mov.w @(d,pc),Rn`), in words of two bytes."""
    out = set()
    for index, word in enumerate(code):
        if word >> 12 == 0xD:
            at = (index * 2 + 4 & ~3) + (word & 255) * 4
            out.update((at, at + 2))
        elif word >> 12 == 0x9:
            out.add(index * 2 + 4 + (word & 255) * 2)
    return out


def function_starts(data: bytes) -> set[int]:
    """Offsets where a function can start: every usual prologue, and what follows the end of the code before it (a return, `jmp` or `bra` with its
    delay slot), past the constants and the padding kept there. A program written by hand has few prologues: Sonic Jam's four games are found
    by these ends (two thirds to four fifths of their calls land on one; one in ten when the constants were taken for starts)."""
    code = _words(data)
    literals, size, out = _literals(code), len(code) * 2, _prologues(data)
    for index, word in enumerate(code):
        if word in (RTS, RTE) or word & 0xF0FF == 0x402B or word >> 12 == 0xA:
            at = index * 2 + 4
            while at < size and (at in literals or code[at // 2] in (0, NOP)):
                at += 2
            if at < size:
                out.add(at)
    return out


def _call_targets(data: bytes) -> list[int]:
    return [address for address in absolute_calls(data) if not address & 1 and any(first <= address < end for first, end in BANKS)]


def _voters(data: bytes) -> list[int]:
    """The called addresses that vote for a file's own address: all of them, or a part spread over them where a file is made of calls."""
    targets = sorted(_call_targets(data))
    return targets[::-(-len(targets) // MOST_CALLS) or 1]


def link_base(data: bytes, known: tuple = ()) -> tuple[int, int] | None:
    """(base, calls that land on a function start) of a program file, from its own absolute calls; None when they do not agree. `known`:
    bases other files of the disc already proved, where a small piece with few calls is accepted on fewer, more consistent ones."""
    targets = _voters(data)
    if len(targets) < (KNOWN_CALLS if known else MIN_CALLS):
        return None
    starts = function_starts(data)
    votes: Counter = Counter()
    if known:
        for base in known:
            votes[base] = sum(1 for target in targets if target - base in starts)
    else:
        for target in targets:
            for start in starts:
                if not (target - start) & 0xF:
                    votes[target - start] += 1
    least, share = (KNOWN_CALLS, KNOWN_SHARE) if known else (MIN_CALLS, LINK_SHARE)
    best = None                                # the greatest part of the calls that fall inside: a small piece also calls the program it is loaded beside
    for base, count in votes.most_common(None if known else MOST_BASES):
        if count < least:
            break
        if not _inside_bank(base, len(data)):
            continue
        inside = sum(1 for target in targets if base <= target < base + len(data))
        if count >= share * inside and (best is None or count * best[2] > best[1] * inside):
            best = base, count, inside
    return best and best[:2]


def find(evidence: dict | None, files: dict[str, bytes], answers: dict | None = None) -> list[Placement]:
    """Every placement of the disc's files: the ones seen in the preparation run (none before it ran), then the ones linked for an
    address, the second look given to the small pieces that go where a surer one goes. `answers` keeps what `link_base` said of each file from one
    call to the next, for the same `files`."""
    answers = {} if answers is None else answers

    def linked_at(name: str, known: tuple = ()):
        if (name, known) not in answers:
            answers[name, known] = link_base(files[name], known)
        return answers[name, known]

    seen = place(executed_words(evidence), files) if evidence else []
    names = {item.name for item in seen}
    linked = {}
    for name in files:
        if name not in names and (found := linked_at(name)):
            linked[name] = found
    slots = tuple(sorted({item.base for item in seen} | {base for base, _ in linked.values()}))
    if slots:
        for name in files:
            if name not in names and name not in linked and (found := linked_at(name, slots)):
                linked[name] = found
    return seen + sorted((Placement(name, base, files[name], 'linked', weight) for name, (base, weight) in linked.items()),
                         key=lambda item: (item.base, item.name))


def _prologues(data: bytes) -> set[int]:
    """The first register save of each run of them: `mov.l Rn,@-r15` of a register a function must give back (r8 to r14: one compiler saves
    r14 first, another r8) or `sts.l pr,@-r15`."""
    code = _words(data)
    return {index * 2 for index, word in enumerate(code) if (word == SAVE_PR or word & 0xFF8F == 0x2F86 and word != 0x2FF6) and
            (not index or code[index - 1] & 0xFF0F != 0x2F06 and code[index - 1] != SAVE_PR)}


def _pointer(data: bytes, at: int) -> int | None:
    """The work-RAM address the four bytes at `at` hold, if they hold one."""
    if data[at] & 0xDF == 0x06 or (data[at] & 0xDF == 0 and data[at + 1] & 0xF0 == 0x20):
        return int.from_bytes(data[at:at + 4], 'big') & ~CACHE_THROUGH
    return None


def entries(images: list[tuple[int, bytes]], left_out: dict[int, int] | None = None, played: tuple[int, ...] = ()) -> dict[int, list[int]]:
    """The function entries the program's own code and tables name, for each image (its index): an absolute call from any of the images, or an
    aligned pointer from any of them, that lands on a function start (a table of pointers is no function: Sonic Jam reaches most of its
    objects by such tables). `images`: (base, bytes), some of them alternatives at one address. Two that lie over one another are never in memory
    together, so one names a place in the other at a usual prologue only: a hundred pieces at one address, full of pictures, would name thousands
    of places in each other (Clockwork Knight 2). A variable taken for code is never entered, but the game's first write there drops the native code
    of the whole image: `played`, by index, are the images the preparation run plays, where a pointer names a usual prologue only (Sonic R fell to
    half native, Virtua Fighter Remix for some seconds); the passes find what is missing there.
    `left_out` receives, by index, how many were past MOST_ENTRIES: the called ones and the prologues are kept first."""
    named = [(set(_call_targets(data)), {address for at in range(0, len(data) - 3, 4) if (address := _pointer(data, at)) is not None}) for _, data in images]
    out = {}
    for index, (base, data) in enumerate(images):
        end = base + len(data)
        starts, prologues = ({base + at for at in found} for found in (function_starts(data), _prologues(data)))
        tables = {address for address in starts if address + 4 > end or _pointer(data, address - base) is not None}
        sure, more = set(), set()
        for other, (called, pointed) in enumerate(named):
            over = other != index and images[other][0] < end and base < images[other][0] + len(images[other][1])
            sure |= called & (prologues if over else starts)
            sure |= pointed & prologues - tables
            if not over and index not in played:
                more |= pointed & starts
        more -= tables
        found = sorted(sure) + sorted(more - sure)
        if len(found) > MOST_ENTRIES and left_out is not None:
            left_out[index] = len(found) - MOST_ENTRIES
        out[index] = sorted(found[:MOST_ENTRIES])
    return out
