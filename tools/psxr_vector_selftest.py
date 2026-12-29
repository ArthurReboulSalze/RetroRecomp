"""Independent vectors against PSXRecomp's R3000A, the PlayStation's second core (its gate G10).

The vectors are those of the first core's check (tools/psx_vector_selftest.py, which says what they are and what they are not; tools/fetch_psx_vectors.py keeps them outside the
repository). Each instruction goes through the two ways a game of this core has: the C the engine's translator writes for it (a small program of ours holds every
instruction of the vectors, translated as a disc's program is), and the engine's interpreter. The engine is the one games are built from, with our corrections.

The GTE's vectors are a program of their own (gte/test-all of JaCzekanski/ps1-tests), which runs in a game of this core on both ways: docs/QUALIFICATION.md.

Compared: the 32 registers, HI, LO, the place the code goes to, the bytes read and written, and the call to the system for SYSCALL and BREAK. Not compared: the clock, and COP0.
What the engine does otherwise by its own choice is counted by its cause (`KNOWN`), with how many of those vectors it still gives, never as passed. A vector that is itself in a
branch's delay slot runs as the instruction it is; one that is a branch there is left out.

    python tools/psxr_vector_selftest.py --vectors FOLDER [--work FOLDER] [--report FILE]      exit 0: nothing differs but the known causes
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
LOAD, NOP, RETURN = 0x80010000, 0, 0x03E00008
KEPT = 0x40                                     # where the load on its way reads its value: address zero's page, by no vector used
BRANCHES, JUMPS = {'BCondZ', 'BEQ', 'BGTZ', 'BLEZ', 'BNE'}, {'J', 'JAL', 'JR', 'JALR'}
# Where the engine is not the console, by its authors' choice or not seen by them: (cause, does it hold for this way). Read in its code at the pin.
KNOWN = {'overflow': 'an overflow (ADD, SUB): no exception, on both ways', 'aligned': 'an address that is not aligned: an exception by the interpreter only',
         'break': 'BREAK: nothing in translated code',
         'stack': 'the stack pointer loaded just before what opens a function (ADDIU sp, sp): the new value in translated code, which starts another function there', 'encoding': 'a branch no assembler writes (REGIMM, rt not 0, 1, 16, 17): refused by the interpreter',
         'lost': 'an address that is not aligned, read into the register loaded just before: the interpreter raises the exception and loses that load',
         'merge': 'LWL or LWR whose address and result are the register loaded just before: the new address in the interpreter',
         'target': 'a jump to an address that is not aligned: the exception comes at the jump, not at the place'}


def known(way: str, name: str, word: int, before, raised: int | None) -> str | None:
    """The cause (`KNOWN`) this vector shows on `way`, or None."""
    source, loaded = word >> 21 & 31, before[41] if before[41] > 0 else None
    if way == 'interpreter' and raised == 4 and loaded and loaded == word >> 16 & 31:
        return 'lost'
    if raised in (4, 5, 12):
        return 'overflow' if raised == 12 else 'aligned'
    if way == 'interpreter':
        if name in ('LWL', 'LWR') and loaded == source == word >> 16 & 31 and loaded:
            return 'merge'
        return 'encoding' if name == 'BCondZ' and word >> 16 & 31 not in (0, 1, 16, 17) else 'target' if name in ('JR', 'JALR') and before[source] & 3 else None
    if name == 'BREAK':
        return 'break'
    return 'stack' if loaded == 29 and source == 29 else None


def vectors(folder: Path):
    """(file, opcode, state before, state after, bytes read, bytes written) of each vector. A state: 32 registers, HI, LO, EPC, TAR, CAUSE, PC, then the branch (target,
    in its delay slot, taken) and the load on its way (register or -1, value)."""
    for path in sorted(folder.glob('*.json.bin')):
        data, at = path.read_bytes(), 4
        for _ in range(struct.unpack_from('<i', data)[0]):
            word = struct.unpack_from('<I', data, at + 51)[0]
            before, after = (struct.unpack_from('<41IiI', data, at + 59 + 172 * n) for n in (0, 1))
            at += 59 + 344
            count = struct.unpack_from('<I', data, at)[0]
            reads, writes = {}, {}
            for n in range(count):
                value, _, action, raw, _, size = struct.unpack_from('<6I', data, at + 4 + 24 * n)
                raw = raw if raw < 0x80000000 else raw & 0x7FFFFFFF if raw < 0xA0000000 else raw & 0x1FFFFFFF if raw < 0xC0000000 else raw
                for k in range(min(size, 4)):
                    if action in (1, 2):
                        (reads if action == 1 else writes)[raw + k] = value >> 8 * k & 255
            at += 4 + 24 * count
            yield path.name.split('.')[0], word, before, after, reads, writes


def case(number: int, name: str, word: int, before, after, reads, writes, place: int | None):
    """(the case as cpu.c reads it, the words of its function, the exception the console raises or None). `place`: where its translated code is (None: for the interpreter, which runs code in RAM only, at `LOAD`)."""
    raised = after[36] >> 2 & 31 if (after[34], after[36]) != (before[34], before[36]) else None
    pc, load = LOAD if place is None else place, 0
    want = list(after[:32])
    if 1 <= after[41] <= 31:                        # a load lands one instruction later: the case ends after it
        want[after[41]] = after[42]
    if 1 <= before[41] <= 31:
        load, reads = 0x8C000000 | before[41] << 16 | KEPT, {**reads, **{KEPT + n: before[42] >> 8 * n & 255 for n in range(4)}}
    here = pc + 4 if place is not None and load else pc
    moves, link, goes = name in BRANCHES or name in JUMPS, None, 0
    code = word
    if name in ('JAL', 'JALR') or name == 'BCondZ' and word >> 20 & 1:
        link = word >> 11 & 31 if name == 'JALR' else 31
        if link and want[link] == before[37] + 8:
            want[link] = here + 8 & 0xFFFFFFFF
    taken = moves and after[39] and after[40]
    if place is not None and moves and name not in ('JR', 'JALR'):      # its own target is no code of ours: this one is, just behind
        there = here + 16
        code = word & 0xFFFF0000 | 3 if name in BRANCHES else word & 0xFC000000 | there >> 2 & 0x3FFFFFF
        goes = there if taken else 0
    elif moves:
        at = {'J': here & 0xF0000000 | (word & 0x3FFFFFF) << 2, 'JR': after[38], 'JALR': after[38]}.get('J' if name == 'JAL' else name, after[38] - before[37] + here & 0xFFFFFFFF)
        goes = at if taken else here + 8 if place is None else 0
    row = struct.pack('<6I', number, here if place is None else pc, load, code, len(reads), len(writes)) + struct.pack(
        '<70I', *before[:34], *want, after[32], after[33], goes, raised if raised in (8, 9) else 0) + b''.join(
        struct.pack('<2I', a, v) for side in (reads, writes) for a, v in side.items())
    return row, [*([load] if load else []), code, NOP, *([RETURN, NOP] if moves else []), RETURN, NOP], raised


def slots(first: int, place: int) -> list[tuple[bytes, list[int], str]]:
    """Cases of our own, for the translated way: a load in the slot of a branch, and the next instruction, a branch or a jump, reads that register: the old value. (case, words, name)"""
    out = []
    register, back = 8, 0xBFC01230                      # t0, and the return address, a place no function has
    loads = (('LW', 0x8C080000 | KEPT, 0x80000001), ('LBU', 0x90080000 | KEPT, 1), ('MFC2', 0x4808C000, 0))          # the GTE's registers are zero here
    readers = (('BGTZ', 0x1D000003, lambda old: 0 < old < 0x80000000), ('BLEZ', 0x19000003, lambda old: not 0 < old < 0x80000000), ('BEQ', 0x11000003, lambda old: old == 0),
               ('BLTZ', 0x05000003, lambda old: old >> 31), ('JR', 0x01000008, None), ('JALR', 0x01004009, None))
    for way, opening in (('taken', 0x10000001), ('not taken', 0x14000006), ('jump', None)):
        for load, word, value in loads:
            for name, reader, taken in readers:
                for old in (0, 1, 0x80000000, 0x80020000, 0x01000000):
                    code = [opening if opening is not None else 0x08000000 | place + 8 >> 2 & 0x3FFFFFF, word, reader, NOP, RETURN, NOP, RETURN, NOP]
                    registers = [0] * 32
                    registers[register], registers[31] = old, back
                    want = list(registers)
                    want[register] = place + 16 if name == 'JALR' else value
                    goes = old if taken is None else place + 24 if taken(old) else back
                    if taken is None and not old:
                        continue                                # no jump to address zero: the function says « nowhere » with it
                    reads = {} if load == 'MFC2' else {KEPT + n: value >> 8 * n & 255 for n in range(4)}
                    out.append((struct.pack('<6I', first + len(out), place, 0, reader, len(reads), 0) + struct.pack('<70I', *registers, 0, 0, *want, 0, 0, goes, 0)
                                + b''.join(struct.pack('<2I', a, v) for a, v in reads.items()), code, f'{load} in the slot, {way}, then {name}'))
                    place += 4 * len(code)
    return out


def translated(folder: Path, words: list[int], starts: list[int], tool: Path, engine: Path) -> list[Path]:
    """The engine's translation of a program made of `words`, whose functions start at `starts`."""
    body = b''.join(struct.pack('<I', word) for word in words)
    body += bytes(-len(body) % 2048)
    head = bytearray(2048)
    head[:8] = b'PS-X EXE'
    for at, value in ((0x10, LOAD), (0x18, LOAD), (0x1C, len(body)), (0x30, 0x801FFFF0)):
        struct.pack_into('<I', head, at, value)
    (folder / 'vectors.exe').write_bytes(bytes(head) + body)
    (folder / 'seeds.txt').write_text(''.join(f'0x{start:08X}\n' for start in starts), encoding='ascii')
    (folder / 'out').mkdir()
    (folder / 'game.toml').write_text('\n'.join((
        '[recompiler]', f'seeds = "{(folder / "seeds.txt").as_posix()}"', f'out_dir = "{(folder / "out").as_posix()}"', 'strict = true',
        f'bios_config = "{(engine / "bios/OpenBIOS.toml").as_posix()}"', '', '[runtime]', 'window_title = "Vectors"', '',
        '[game]', 'name = "Vectors"', 'id = "SLUS-99999"', 'players = 2', f'exe = "{(folder / "vectors.exe").as_posix()}"', f'load_address = "0x{LOAD:08X}"',
        f'entry_pc = "0x{LOAD:08X}"', f'text_size = "0x{len(body):08X}"', 'stack_base = "0x801FFFF0"', '')), encoding='utf-8')
    done = subprocess.run([str(tool), '--config', str(folder / 'game.toml')], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=1800)
    if done.returncode:
        raise SystemExit(f'the translator stopped: {(done.stderr or done.stdout)[-600:]}')
    return sorted((folder / 'out').glob('*_full_*.c'))


def run(vectors_folder: Path, work: Path) -> dict:
    from retrorecomp import psxr_engine
    from retrorecomp.core import run as call, toolchain
    from retrorecomp.platforms import build_executable, cmake_target_args
    engine, tools = psxr_engine.tools(print)
    rows, words, starts, names = {'translated': [], 'interpreter': []}, [], [], []
    for number, (name, word, before, after, reads, writes) in enumerate(vectors(vectors_folder / 'r3000')):
        names.append(name)
        slot, moves = bool(before[39]), name in BRANCHES or name in JUMPS
        if not (slot and moves):
            row, _, raised = case(number, name, word, before, after, reads, writes, None)
            rows['interpreter'].append((row, known('interpreter', name, word, before, raised)))
            place = LOAD + 4 * len(words)
            row, code, raised = case(number, name, word, before, after, reads, writes, place)
            starts.append(place)
            words += code
            rows['translated'].append((row, known('translated', name, word, before, raised)))
    for row, code, name in slots(len(names), LOAD + 4 * len(words)):
        names.append(name)
        starts.append(LOAD + 4 * len(words))
        words += code
        rows['translated'].append((row, None))
    shards = translated(work, words, starts, psxr_engine.tool(tools, 'psxrecomp-game'), engine)
    (work / 'entries.c').write_text('#include "psx_runtime.h"\n' + ''.join(f'void func_{start:08X}(CPUState *);\n' for start in starts)
                                    + 'typedef struct { uint32_t address; void (*code)(CPUState *); } Entry;\nconst Entry rr_entries[] = {\n'
                                    + ''.join(f'{{0x{start:08X}u, func_{start:08X}}},\n' for start in starts)
                                    + f'}};\nconst unsigned rr_entry_count = {len(starts)};\n', encoding='ascii')
    here, runtime = ROOT / 'tools/psxr_vectors', engine / 'runtime'
    folders = ' '.join(f'"{folder.as_posix()}"' for folder in (here, runtime / 'include', runtime / 'src', engine / psxr_engine.SUBMODULES / 'mips-recomp-core/include', work / 'out'))
    (work / 'CMakeLists.txt').write_text('\n'.join((
        'cmake_minimum_required(VERSION 3.24)', 'project(PsxrVectors C)', 'set(CMAKE_C_STANDARD 11)', f'include_directories({folders})',
        'add_compile_options(-w -O1 -ffunction-sections)', 'add_compile_definitions(PSX_NO_DEBUG_TOOLS=1)', 'add_link_options(-Wl,--gc-sections)',
        f'add_executable(translated "{(here / "cpu.c").as_posix()}" "{(here / "around.c").as_posix()}" entries.c "{(runtime / "src/dirty_ram_interp.c").as_posix()}" "{(runtime / "src/ws_aspect_cone_math.c").as_posix()}" {" ".join(chr(34) + path.as_posix() + chr(34) for path in shards)})',
        f'add_executable(interpreter "{(here / "cpu.c").as_posix()}" "{(here / "around.c").as_posix()}" "{(runtime / "src/ws_aspect_cone_math.c").as_posix()}")',
        'target_compile_definitions(interpreter PRIVATE RR_INTERPRETER=1)', '')), encoding='utf-8')
    cmake, generator = toolchain()
    log = work / 'build.log'
    call([cmake, '-S', work, '-B', work / 'build', '-G', generator, *cmake_target_args(), '-DCMAKE_BUILD_TYPE=Release'], log=log)
    call([cmake, '--build', work / 'build', '--config', 'Release', '--parallel', os.environ.get('RETRO_RECOMP_BUILD_JOBS', '4')], log=log, timeout=7200)
    report = {'engine': psxr_engine.PSXRECOMP_REV, 'vectors': sum(len(held) for held in rows.values())}
    for way, held in rows.items():
        cases = work / f'{way}.cases'
        cases.write_bytes(b''.join(row for row, _ in held))
        done = subprocess.run([str(build_executable(work / 'build', way)), str(cases)], capture_output=True, text=True, timeout=1800)
        (work / f'{way}.log').write_text(done.stdout + done.stderr, encoding='utf-8')
        said = done.stdout.splitlines()
        if done.returncode or not said or said[-1].split()[:2] != ['done', str(len(held))]:
            raise SystemExit(f'{way}: stopped after {len(said)} lines, exit {done.returncode}')
        cause = {struct.unpack_from('<I', row)[0]: why for row, why in held if why}
        differ = {int(line.split()[0]): line.split(' ', 1)[1] for line in said[:-1]}
        report[way] = {'exceptions raised': sum(' raised=' in f' {what}' for what in differ.values()), 'run': len(held), 'given': len(held) - len(differ),
                       'known': {KNOWN[why]: {'vectors': count, 'given': sum(1 for number, other in cause.items() if other == why and number not in differ)}
                                 for why, count in collections.Counter(cause.values()).items()},
                       'differ': dict(collections.Counter(names[number] for number in differ if number not in cause)),
                       'first': [f'{names[number]} {number}: {what}' for number, what in differ.items() if number not in cause][:20]}
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--vectors', type=Path, required=True)
    parser.add_argument('--work', type=Path)
    parser.add_argument('--report', type=Path)
    given = parser.parse_args()
    from contextlib import nullcontext
    if given.work:
        given.work.mkdir(parents=True, exist_ok=False)
    with nullcontext(given.work) if given.work else tempfile.TemporaryDirectory(prefix='psxr-vectors-') as folder:
        report = run(given.vectors, Path(folder).resolve())
    text = json.dumps(report, indent=1)
    print(text)
    if given.report:
        given.report.write_text(text + '\n', encoding='utf-8')
    return 1 if report['translated']['differ'] or report['interpreter']['differ'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
