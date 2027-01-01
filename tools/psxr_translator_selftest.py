"""PSXRecomp's translator against its interpreter, on small random programs of ours: no ROM, no window.

    python -B tools/psxr_translator_selftest.py [--programs 600] [--seeds 1 2 3] [--output DIR]

What it is for: on the console the instruction right after a load still has the old value of the register (psxr_engine.AFTER_A_LOAD). Each program is a random string of loads (LWL, LWR
and MFC2 too), additions and branches, half of them on the register just loaded, and two fixed ones stand for a fault of 29 December 2026. **Everything the translator writes is compiled**: data taken for
code can hold any shape, and one that does not compile stops a conversion. Then every program runs from twelve states, translated and interpreted.

A run may differ only where the translator said so in its C (« read too early »: a label between the load and its reader), or after the two halves of an unaligned load that a label or a branch
parts, read at once. Any other difference, or a file that does not compile, is a failure. The interpreter is the engine's own; an independent reading of it is the vectors' part (tools/psxr_vector_selftest.py)."""
from __future__ import annotations

import argparse
import random
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for folder in (str(ROOT), str(ROOT / 'tools')):
    if folder not in sys.path:
        sys.path.insert(0, folder)
WORDS, REGISTERS, KEEPS_RA = 40, (8, 9, 10, 11, 2, 3), 16
FIXED = ((0x8C880000, 0x98880004, 0x1D000002, 0), (0x8C880000, 0x91090004, 0x11200002, 0))         # lw t0; lwr t0; bgtz t0 -- lw t0; lbu t1,4(t0); beqz t1
CONTROL = {1, 2, 4, 5, 6, 7}


def ready() -> str | None:
    """Why the check cannot run here, or None."""
    import psxr_drive_selftest
    return psxr_drive_selftest.ready()


def loaded(word: int) -> int | None:
    return word >> 16 & 31 if 0x20 <= word >> 26 <= 0x26 or word >> 26 == 0x12 else None


def load(pick: random.Random) -> int:
    register, op = pick.choice(REGISTERS), pick.choice((0x23, 0x23, 0x23, 0x21, 0x25, 0x20, 0x24, 0x22, 0x26, 0x12))
    if op == 0x12:
        return 0x48000000 | register << 16 | pick.choice((0, 1, 12, 24)) << 11
    return op << 26 | 4 << 21 | register << 16 | pick.randrange(60) & (~3 if op == 0x23 else ~1 if op in (0x21, 0x25) else ~0)


def sum_(pick: random.Random) -> int:
    a, b, d = (pick.choice(REGISTERS) for _ in range(3))
    return pick.choice((a << 21 | b << 16 | d << 11 | 0x21, a << 21 | b << 16 | d << 11 | 0x23, a << 21 | b << 16 | d << 11 | 0x26, a << 21 | b << 16 | d << 11 | 0x2A,
                        9 << 26 | a << 21 | b << 16 | pick.randrange(-9, 9) & 0xFFFF, b << 16 | d << 11 | pick.randrange(1, 31) << 6))


def program(pick: random.Random, base: int, start: tuple[int, ...]) -> list[int]:
    words, end = [0] * WORDS, WORDS - 4
    words[0] = 31 << 21 | KEEPS_RA << 11 | 0x21                 # the return address waits in s0: BLTZAL and BGEZAL write ra
    words[1:1 + len(start)] = start
    at = 1 + len(start)
    while at < end - 1:
        kind = pick.random()
        if kind < .38:
            words[at] = load(pick)
        elif kind < .55:
            words[at] = sum_(pick)
        else:
            last = loaded(words[at - 1])
            register = last if last in REGISTERS and pick.random() < .75 else pick.choice(REGISTERS)
            target = pick.randrange(at + 2, min(end, at + 9) + 1)
            far, other = target - at - 1 & 0xFFFF, pick.choice((0, pick.choice(REGISTERS)))
            words[at] = pick.choice((4 << 26 | register << 21 | other << 16 | far, 5 << 26 | register << 21 | other << 16 | far, 6 << 26 | register << 21 | far, 7 << 26 | register << 21 | far,
                                     1 << 26 | register << 21 | far, 1 << 26 | register << 21 | 1 << 16 | far, 1 << 26 | register << 21 | pick.choice((0x10, 0x11)) << 16 | far,
                                     2 << 26 | (base + 4 * target) >> 2 & 0x3FFFFFF))
            at += 1
            words[at] = pick.choice((0, 0, load(pick), load(pick), sum_(pick)))
        at += 1
    words[end:] = KEEPS_RA << 21 | 31 << 11 | 0x21, 0, 0x03E00008, 0
    return words


def explained(words: list[int], base: int, ran: list[int], named: set[int]) -> bool:
    """Whether a run passed over a load the translator named, or over the parted halves of an unaligned load."""
    order = [step for at in ran for step in ((at, at + 1) if words[at] >> 26 in CONTROL else (at,))]
    if named & set(order):
        return True
    heads = {at + 2 for at, word in enumerate(words) if word >> 26 in CONTROL} | {
        (word & 0x3FFFFFF) - (base >> 2 & 0x3FFFFFF) if word >> 26 == 2 else at + 1 + (word & 0xFFFF) for at, word in enumerate(words) if word >> 26 in CONTROL}
    for one, two in zip(order, order[1:]):
        half = words[two] >> 26 in (0x22, 0x26) and loaded(words[one]) == loaded(words[two]) and loaded(words[one])
        if half and (two in heads or two != one + 1):
            return True
    return False


def built_and_run(folder: Path, name: str, engine: Path, sources: list[Path], options: str = '') -> subprocess.CompletedProcess:
    """`name`.c of tools/psxr_vectors, which reads the engine's interpreter, built with the translated `sources` (`options`: what the compiler is told of these alone), and run once."""
    from retrorecomp import psxr_engine
    from retrorecomp.core import run, toolchain
    from retrorecomp.platforms import build_executable, cmake_target_args
    here, runtime = ROOT / 'tools/psxr_vectors', engine / 'runtime'
    held = folder / 'test'
    held.mkdir()
    (held / f'{name}.c').write_text((here / f'{name}.c').read_text(encoding='utf-8').replace('../src/dirty_ram_interp.c', (runtime / 'src/dirty_ram_interp.c').as_posix()), encoding='utf-8')
    folders = ' '.join(f'"{path.as_posix()}"' for path in (folder, ROOT / 'native/psxr_machine', runtime / 'include', runtime / 'src', engine / psxr_engine.SUBMODULES / 'mips-recomp-core/include', folder / 'out'))
    names = ' '.join(f'"{path.as_posix()}"' for path in (held / f'{name}.c', here / 'around.c', runtime / 'src/ws_aspect_cone_math.c', *sources))
    (folder / 'CMakeLists.txt').write_text('\n'.join((
        'cmake_minimum_required(VERSION 3.24)', 'project(PsxrPrograms C)', 'set(CMAKE_C_STANDARD 11)', f'include_directories({folders})', 'add_compile_options(-w -O1 -ffunction-sections)',
        'add_compile_definitions(PSX_NO_DEBUG_TOOLS=1)', 'add_link_options(-Wl,--gc-sections)', f'add_executable({name} {names})',
        *(f'set_source_files_properties("{source.as_posix()}" PROPERTIES COMPILE_OPTIONS "{options}")' for source in sources if options), '')), encoding='utf-8')
    cmake, generator = toolchain()
    run([cmake, '-S', folder, '-B', folder / 'build', '-G', generator, *cmake_target_args(), '-DCMAKE_BUILD_TYPE=Release'], log=folder / 'build.log')
    run([cmake, '--build', folder / 'build', '--config', 'Release'], log=folder / 'build.log', timeout=3600)
    done = subprocess.run([str(build_executable(folder / 'build', name))], capture_output=True, text=True, timeout=600)
    (folder / 'run.log').write_text(done.stdout + done.stderr, encoding='utf-8')
    return done


def check(folder: Path, seed: int, count: int) -> dict:
    """{'runs', 'apart', 'unexplained': [...], 'named': how many loads the translator named}; a file that does not compile raises."""
    import psxr_vector_selftest as vectors
    from retrorecomp import psxr_engine
    engine, tools = psxr_engine.tools(print)
    pick = random.Random(seed)
    programs = [program(pick, vectors.LOAD + 4 * WORDS * n, FIXED[n] if n < len(FIXED) else ()) for n in range(count)]
    starts = [vectors.LOAD + 4 * WORDS * n for n in range(count)]
    sources = vectors.translated(folder, [word for words in programs for word in words], starts, psxr_engine.tool(tools, 'psxrecomp-game'), engine)
    (folder / 'programs.h').write_text(
        f'enum {{ COUNT = {count}, WORDS = {WORDS} }};\nstatic const uint32_t programs[COUNT][WORDS] = {{\n' + ',\n'.join('{' + ', '.join(f'0x{word:08X}u' for word in words) + '}' for words in programs)
        + '};\n' + ''.join(f'void func_{start:08X}(CPUState *);\n' for start in starts) + 'static void (*const code[COUNT])(CPUState *) = {' + ', '.join(f'func_{start:08X}' for start in starts) + '};\n',
        encoding='ascii')
    done = built_and_run(folder, 'programs', engine, sources)
    said = done.stdout.splitlines()
    if done.returncode or not said or not said[-1].startswith('done '):
        raise RuntimeError(f'the programs did not end (exit {done.returncode})')
    named = {int(address, 16) for source in sources for address in psxr_engine.READ_TOO_EARLY.findall(source.read_text(encoding='utf-8', errors='replace'))}
    unexplained = []
    for line in said[:-1]:
        head, registers, ran = line.split(' ; ')
        number = int(head.split()[1])
        base = starts[number]
        if not explained(programs[number], base, [int(at) for at in ran.split()], {(address - base) // 4 for address in named if base <= address < base + 4 * WORDS}):
            unexplained.append(line)
    return {'seed': seed, 'runs': int(re.search(r'done (\d+) runs', said[-1])[1]), 'apart': len(said) - 1, 'named': len(named), 'unexplained': unexplained}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--programs', type=int, default=600)
    parser.add_argument('--seeds', type=int, nargs='+', default=[1, 2, 3])
    parser.add_argument('--output', type=Path, help='keep the builds here')
    given = parser.parse_args()
    why = ready()
    if why:
        print(why)
        return 0
    bad = 0
    for seed in given.seeds:
        with tempfile.TemporaryDirectory(prefix='psxr-translator-', ignore_cleanup_errors=True) as folder:
            out = Path(given.output or folder).resolve() / f'seed-{seed}'
            out.mkdir(parents=True)
            found = check(out, seed, given.programs)
        bad += len(found['unexplained'])
        print(f'seed {seed}: all compiled; {found["runs"]} runs, {found["apart"]} apart, {len(found["unexplained"])} of them with no cause named; {found["named"]} loads named')
        print('\n'.join(found['unexplained'][:4]))
    return bad != 0


if __name__ == '__main__':
    raise SystemExit(main())
