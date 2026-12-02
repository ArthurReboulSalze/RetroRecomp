"""Instructions of a CD-i disc and player ROM that no route ran (Retro-Recomp's own code, MIT): candidates for native steps, found in the OS-9 modules.

CD-RTOS is OS-9/68000: everything it loads is a module, with a header that says where it starts, how long it is and where its code begins, and whose header
parity can be checked. The modules of the ROM and of the disc's ordinary data sectors are read, and their code is followed from its entry points: the
direct branches and calls, then the functions nothing named (the code after the end of another one, when it starts as a compiled function does).

A candidate is not an observation: nothing ran it. It costs a C function and changes nothing else: a step only runs when its words are those in memory at
that moment, so a table read as code by mistake is a step that never runs. Candidates are built into the game, never recorded or shared.
"""
from __future__ import annotations

import mmap
from pathlib import Path
import re
import struct
from typing import Iterable, Iterator

from .cdi_codegen import words_of

SECTOR, USER, DATA = 2352, 24, 2048
MODULE_MAX = 1 << 20
HEADER = 0x48
PROGRAM, SUBROUTINE, TRAP_LIBRARY, SYSTEM, FILE_MANAGER, DRIVER = 1, 2, 11, 12, 13, 14        # the types that hold code
TYPES = {PROGRAM, SUBROUTINE, TRAP_LIBRARY, SYSTEM, FILE_MANAGER, DRIVER}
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


def modules_of_disc(pack: Path, tracks: Iterable) -> Iterator[bytes]:
    """The modules of a disc pack's data sectors, each read through the sectors that follow it. Sectors of a real-time record (pictures, sound) and of
    Form 2 hold no module."""
    with open(pack, 'rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as image:
        def user(sector: int) -> bytes:
            return image[sector + USER:sector + USER + DATA]
        for track in tracks:
            if track.kind == 0 or track.sector_bytes != SECTOR:
                continue
            first = track.offset
            last = first + (track.start - track.stored + track.length) * SECTOR
            for found in re.finditer(b'\x4a\xfc\x00\x01', image):          # the sync and the only system revision
                at = found.start()
                within = (at - first) % SECTOR
                if not first <= at < last or within & 1 or not USER <= within < USER + DATA:
                    continue
                sector = at - within
                submode = image[sector + 18]
                if submode & 0x64:                                          # real time, Form 2, audio
                    continue
                head = image[at:sector + USER + DATA] + (user(sector + SECTOR) if sector + SECTOR < last else b'')
                size = is_module(head)
                if not size:
                    continue
                parts, have, sector = [image[at:sector + USER + DATA]], sector + USER + DATA - at, sector + SECTOR
                while have < size and sector < last:
                    parts.append(user(sector))
                    have += DATA
                    sector += SECTOR
                if have >= size:
                    yield b''.join(parts)[:size]


def instructions(module: bytes, names: list[str]) -> set[tuple[int, ...]]:
    """The distinct instructions of a module's code, followed from its entry points."""
    if module[0x12] not in TYPES:
        return set()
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
    out, done, ends = set(), bytearray(len(words)), set()
    while todo:
        at = todo.pop()
        if at < HEADER or at & 1 or at >= len(module) - 1:
            continue
        at >>= 1
        while at < len(words) and not done[at]:
            opcode = words[at]
            name = names[opcode]
            count = words_of(opcode, name)
            if name == 'op_illegal' or at + count > len(words):
                break
            row = words[at:at + count]
            done[at] = 1
            out.add(row)
            if name in ('op_bcc', 'op_dbcc'):
                step = (opcode & 0xFF) if name == 'op_bcc' and opcode & 0xFF else row[1]
                wide = 0x80 if name == 'op_bcc' and opcode & 0xFF else 0x8000
                target = 2 * at + 2 + (step ^ wide) - wide
                todo.append(target)
                if name == 'op_bcc' and opcode & 0xF00 == 0:
                    ends.add(at + count)
                    break
            elif name == 'op_jsr_jmp':
                if opcode & 0x3F == 0x3A:
                    todo.append(2 * at + 2 + (row[1] ^ 0x8000) - 0x8000)
                if opcode & 0x40:                                              # JMP
                    ends.add(at + count)
                    break
            elif name == 'op_lea' and opcode & 0x3F == 0x3A:                   # the address of a function, or of a table: the first is followed
                target = 2 * at + 2 + (row[1] ^ 0x8000) - 0x8000
                if 0 <= target < len(module) - 1 and not target & 1 and module[target:target + 2] in (FUNCTION, b'\x48\xe7'):
                    todo.append(target)
            elif opcode in (0x4E75, 0x4E77, 0x4E73):                           # RTS, RTR, RTE
                ends.add(at + count)
                break
            at += count
            if opcode == 0x4E40 or opcode & 0xFFF0 == 0x4E40:                  # TRAP: OS-9 puts the service's number after it
                at += 1
        if not todo:
            # What follows the end of a function and was never reached is code when it starts as a function does.
            todo = [2 * end for end in ends if end < len(words) and not done[end] and words[end] in (0x4E55, 0x48E7, 0x4E56)]
            ends.clear()
    return out


def candidates(rom: bytes, pack: Path, tracks: Iterable, names: list[str]) -> tuple[set[tuple[int, ...]], dict]:
    """(instructions, what was read) of the player ROM and of the disc. The same module found twice is read once."""
    found, seen, counts = set(), set(), {'rom_modules': 0, 'disc_modules': 0, 'modules_left_out': 0}
    for key, source in (('rom_modules', modules_of(rom)), ('disc_modules', modules_of_disc(pack, tracks))):
        for module in source:
            if module in seen:
                continue
            seen.add(module)
            if len(found) > LIMIT:
                counts['modules_left_out'] += 1
                continue
            counts[key] += 1
            found |= instructions(module, names)
    return found, counts | {'instructions': len(found)}
