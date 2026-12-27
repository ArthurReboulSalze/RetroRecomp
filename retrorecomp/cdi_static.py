"""Instructions of a CD-i disc and player ROM that no route ran (Retro-Recomp's own code, MIT): candidates for native steps, found in the OS-9 modules.

CD-RTOS is OS-9/68000: everything it loads is a module, with a header that says where it starts, how long it is and where its code begins, and whose header
parity can be checked. The modules of the ROM and of the disc's ordinary data sectors are read, and their code is followed from its entry points: the
direct branches and calls, then the functions nothing named (the code after the end of another one, when it starts as a compiled function does).

A candidate is not an observation: nothing ran it. It costs a C function and changes nothing else: a step only runs when its words are those in memory at
that moment, so a table read as code by mistake is a step that never runs. Candidates are built into the game, never recorded or shared.
"""
from __future__ import annotations

from pathlib import Path
import re
import struct
from typing import Iterable, Iterator

from . import disc_pack
from .cdi_codegen import words_of

SECTOR, USER, DATA = 2352, 24, 2048
RUN = 4096                                    # sectors looked at together
MODULE_MAX = 1 << 20
HEADER = 0x48
PROGRAM, SUBROUTINE, TRAP_LIBRARY, SYSTEM, FILE_MANAGER, DRIVER = 1, 2, 11, 12, 13, 14        # the types that hold code
TYPES = {PROGRAM, SUBROUTINE, TRAP_LIBRARY, SYSTEM, FILE_MANAGER, DRIVER}
OS9_RULES_REV = 'e6673d7c1ae80c6d15a3367988fa41b8e7989ae8'      # mstan/m68k-recomp-core, read for four rules of `_announced`; nothing of it is fetched
TABLE = 256                                   # places of one table
LIMIT = 60000                                 # candidates: four times the largest disc of our panel; a C function each
FUNCTION = b'\x4e\x55'                        # LINK A5: how the CD-i's C compiler starts a function


def is_module(data: bytes) -> int:
    """The length of the module that starts here, 0 when none does: its sync, its header parity (the 24 words exclusive-or to FFFF) and a sane size."""
    if len(data) < HEADER or data[:2] != b'\x4a\xfc':
        return 0
    parity = 0
    for word in struct.unpack('>24H', data[:48]):
        parity ^= word
    size = int.from_bytes(data[4:8], 'big')
    return size if parity == 0xFFFF and HEADER <= size <= MODULE_MAX else 0


def modules_of(data: bytes) -> Iterator[bytes]:
    """The modules of a flat image (the ROM)."""
    at = data.find(b'\x4a\xfc')
    while at >= 0:
        size = is_module(data[at:at + HEADER]) if not at & 1 else 0
        if size and at + size <= len(data):
            yield data[at:at + size]
        at = data.find(b'\x4a\xfc', at + (size or 2))


def video_sectors(modes: bytes, codings: bytes) -> bool:
    """Whether one of these sectors (their sub-headers' mode and coding bytes) is MPEG video or sound: Form 2, video coded 0x0F or
    audio coded 0x7F."""
    return any(mode & 0x22 == 0x22 and coding == 0x0F or mode & 0x24 == 0x24 and coding == 0x7F for mode, coding in zip(modes, codings))


def disc_holds_video(path: Path) -> bool:
    """`video_sectors` over a disc image as it is (no pack yet): every sector of its raw data tracks."""
    from . import cdi_disc
    disc = cdi_disc.open_disc(path)
    try:
        for track in disc.tracks:
            if track.audio or not track.raw:
                continue
            stride = track.source.stride
            for first in range(0, track.length, 256):
                count = min(256, track.length - first)
                data = track.source.read(track.offset + first * stride, (count - 1) * stride + SECTOR)
                if video_sectors(data[18::stride], data[19::stride]):
                    return True
        return False
    finally:
        disc.close()


def video_discs(pack: Path) -> list[int]:
    """The discs (from 1) that hold MPEG video or sound, which only the Digital Video cartridge plays: told by the sector's own sub-header
    (Form 2, video coded 0x0F or audio coded 0x7F; found on the one such disc in hand and on none of seven others, 16 December 2026)."""
    found = []
    with disc_pack.Reader(pack) as disc:
        for number, (tracks, _) in enumerate(disc.pack.discs, 1):
            for track in tracks:
                if track.kind == 0 or track.sector_bytes != SECTOR:
                    continue
                for first in range(0, track.sectors, RUN):
                    image = disc.sectors(track, first, min(RUN, track.sectors - first))
                    if video_sectors(image[18::SECTOR], image[19::SECTOR]):
                        found.append(number)
                        break
                if found[-1:] == [number]:
                    break
    return found


def modules_of_disc(pack: Path) -> Iterator[bytes]:
    """The modules of the data sectors of the game's discs, each read through the sectors that follow it. Sectors of a real-time record (pictures, sound) and of Form 2 hold no
    module. The pack may be compressed or not: it is read by `disc_pack.Reader`."""
    with disc_pack.Reader(pack) as disc:
        for track in (track for tracks, _ in disc.pack.discs for track in tracks):
            if track.kind == 0 or track.sector_bytes != SECTOR:
                continue
            for number in range(0, track.sectors, RUN):
                image = disc.sectors(track, number, RUN)

                def user(sector: int) -> bytes:
                    return (image[sector * SECTOR:(sector + 1) * SECTOR] if sector * SECTOR < len(image) else disc.sectors(track, number + sector, 1))[USER:USER + DATA]
                for found in re.finditer(b'\x4a\xfc\x00\x01', image):          # the sync and the only system revision
                    sector, within = divmod(found.start(), SECTOR)
                    if within & 1 or not USER <= within < USER + DATA or image[sector * SECTOR + 18] & 0x64:        # real time, Form 2, audio
                        continue
                    start = user(sector)[within - USER:]
                    size = is_module(start + user(sector + 1))
                    if not size:
                        continue
                    parts, have, sector = [start], len(start), sector + 1
                    while have < size and number + sector < track.sectors:
                        parts.append(user(sector))
                        have += DATA
                        sector += 1
                    if have >= size:
                        yield b''.join(parts)[:size]


def instructions(module: bytes, names: list[str]) -> set[tuple[int, ...]]:
    """The distinct instructions of a module's code, followed from its entry points."""
    return walk(module, names)[0]


def _signed(value: int, bits: int) -> int:
    top = 1 << bits - 1
    return ((value & 2 * top - 1) ^ top) - top


def _announced(words: tuple[int, ...], at: int, row: tuple[int, ...], previous: tuple[int, ...] | None) -> list[int]:
    """The places (byte offsets) this instruction makes code of, beyond its direct branch.

    The first four rules are those of the scc68070 profile of mstan/m68k-recomp-core (MIT, licenses/m68k-recomp-core-scc68070.md), written again on this walk; the last one is ours."""
    place, after, opcode = 2 * at, at + len(row), row[0]

    def word(n: int) -> int:
        return words[n] if 0 <= n < len(words) else -1
    if opcode == 0x41FA and word(after) == 0x4E40 and word(after + 1) == 0x2A:         # LEA (d16,PC),A0 / TRAP #0 / F$IRQ: the callback of an interrupt
        return [place + 2 + _signed(row[1], 16)]
    if opcode == 0x487A and word(after) == 0x2F2B and word(after + 2) == 0x266B and word(after + 4) == 0x4E75 \
            and _signed(word(after + 3), 16) == _signed(word(after + 1), 16) + 0x400:   # PEA / the library's code and data vectors / RTS: where the call comes back
        return [place + 2 + _signed(row[1], 16)]
    if opcode not in (0x4EBB, 0x4EFB) or row[1] & 0x700:                                # JSR, JMP (d8,PC,Xn)
        return []
    base, register = place + 2 + _signed(row[1], 8), row[1] >> 12
    if previous:
        value = None
        if previous[0] & 0xF100 == 0x7000 and previous[0] >> 9 & 7 == register:         # a constant in the register, just before
            value = _signed(previous[0], 8)
        elif len(previous) == 3 and previous[0] == (0x207C if register & 8 else 0x203C) | (register & 7) << 9:
            value = previous[1] << 16 | previous[2]
        if value is not None:
            return [base + _signed(value, 32) if row[1] & 0x800 else base + _signed(value, 16)]
    if opcode == 0x4EBB:
        return []
    found = []
    if not base & 1 and word(base >> 1) & 0xFF00 == 0x6000:                             # a run of branches of one width
        wide = 2 if word(base >> 1) == 0x6000 else 1
        while len(found) < TABLE and word((base >> 1) + wide * len(found)) & 0xFF00 == 0x6000 and (word((base >> 1) + wide * len(found)) == 0x6000) == (wide == 2):
            found.append(base + 2 * wide * len(found))
        if len(found) > 1:
            return found
    found = []
    if previous and len(previous) == 2 and previous[0] & 0xF1FF == 0x303B and previous[0] >> 9 & 7 == register:
        # MOVE.W (d8,PC,Dn),Dn / JMP (d8,PC,Dn): a table of offsets, up to the first place it leads to
        table = place - 2 + _signed(previous[1], 8)
        lowest = 2 * len(words)
        while len(found) < TABLE and HEADER <= table + 2 * len(found) < lowest:
            to = base + _signed(word((table >> 1) + len(found)), 16)
            if to & 1 or not HEADER <= to < 2 * len(words):
                break
            lowest = min(lowest, to) if to > table else lowest
            found.append(to)
    return found


def walk(module: bytes, names: list[str]) -> tuple[set[tuple[int, ...]], set[int]]:
    """(the distinct instructions of a module's code, followed from its entry points; the byte offsets something jumps, calls or comes back to)."""
    if module[0x12] not in TYPES:
        return set(), set()
    words = struct.unpack(f'>{len(module) // 2}H', module[:len(module) & ~1])
    long = lambda at: int.from_bytes(module[at:at + 4], 'big')                 # noqa: E731
    todo = [long(0x30), long(0x34)]
    if module[0x12] == TRAP_LIBRARY:
        todo += [long(0x48), long(0x4c)]                                       # its start and its end
    if module[0x12] in (FILE_MANAGER, DRIVER):                                 # a table of offsets, from the module's start or from the table's
        table = long(0x30)
        todo += [int.from_bytes(module[table + 2 * n:table + 2 * n + 2], 'big') for n in range(16)]
        todo += [table + int.from_bytes(module[table + 2 * n:table + 2 * n + 2], 'big') for n in range(16)]
    todo += [found.start() for found in re.finditer(FUNCTION, module) if not found.start() & 1 and found.start() >= HEADER]
    out, done, ends, entered = set(), bytearray(len(words)), set(), set()
    while todo:
        at = todo.pop()
        if at < HEADER or at & 1 or at >= len(module) - 1:
            continue
        entered.add(at)
        at >>= 1
        previous = None
        while at < len(words) and not done[at]:
            opcode = words[at]
            name = names[opcode]
            count = words_of(opcode, name)
            if name == 'op_illegal' or at + count > len(words):
                break
            row = words[at:at + count]
            done[at] = 1
            out.add(row)
            todo += _announced(words, at, row, previous)
            previous = row
            if name in ('op_bcc', 'op_dbcc'):
                step = (opcode & 0xFF) if name == 'op_bcc' and opcode & 0xFF else row[1]
                wide = 0x80 if name == 'op_bcc' and opcode & 0xFF else 0x8000
                target = 2 * at + 2 + (step ^ wide) - wide
                todo.append(target)
                if name == 'op_bcc' and opcode & 0xF00 == 0x100:
                    entered.add(2 * (at + count))                              # where the call comes back
                if name == 'op_bcc' and opcode & 0xF00 == 0:
                    ends.add(at + count)
                    break
            elif name == 'op_jsr_jmp':
                if opcode & 0x3F == 0x3A:
                    todo.append(2 * at + 2 + (row[1] ^ 0x8000) - 0x8000)
                if opcode & 0x40:                                              # JMP
                    ends.add(at + count)
                    break
                entered.add(2 * (at + count))
            elif name == 'op_lea' and opcode & 0x3F == 0x3A:                   # the address of a function, or of a table: the first is followed
                target = 2 * at + 2 + (row[1] ^ 0x8000) - 0x8000
                if 0 <= target < len(module) - 1 and not target & 1 and module[target:target + 2] in (FUNCTION, b'\x48\xe7'):
                    todo.append(target)
            elif opcode in (0x4E75, 0x4E77, 0x4E73):                           # RTS, RTR, RTE
                ends.add(at + count)
                break
            at += count
            if opcode & 0xFFF0 == 0x4E40:                                      # TRAP: OS-9 puts the service's number after it
                at += 1
                entered.add(2 * at)
        if not todo:
            # What follows the end of a function and was never reached is code when it starts as a function does.
            todo = [2 * end for end in ends if end < len(words) and not done[end] and words[end] in (0x4E55, 0x48E7, 0x4E56)]
            ends.clear()
    return out, entered


def read_modules(rom: bytes, pack: Path) -> tuple[list[bytes], dict]:
    """(the modules of the player ROM, then of the disc, each once; how many of each)."""
    found, counts = {}, {'rom_modules': 0, 'disc_modules': 0}
    for key, source in (('rom_modules', modules_of(rom)), ('disc_modules', modules_of_disc(pack))):
        for module in source:
            if module not in found:
                found[module] = key
                counts[key] += 1
    return list(found), counts


def candidates(modules: Iterable[bytes], names: list[str]) -> tuple[set[tuple[int, ...]], dict]:
    """(the instructions of these modules, how many modules were left out once there were too many)."""
    found, left = set(), 0
    for module in modules:
        if len(found) > LIMIT:
            left += 1
        else:
            found |= instructions(module, names)
    return found, {'modules_left_out': left, 'instructions': len(found)}
