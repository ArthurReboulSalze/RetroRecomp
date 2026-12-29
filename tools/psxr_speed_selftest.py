"""What we made quicker in PSXRecomp against the engine's own way: no ROM, no window; needs a checkout of the engine.

    python -B tools/psxr_speed_selftest.py [--output DIR] [--thousands N]

The picture. The engine's gpu_sw_renderer.c with our corrections (psxr_engine.FIXES, native/psxr_machine/psxr_rows.h) is compiled twice, as games are and with
RR_REFERENCE, which leaves the engine's loops alone. Both draw the same random primitives (tools/psxr_speed/picture.c: flat, shaded, textured,
rectangles, with every blending, mask, texture window, clip and perspective), at the console's size and enlarged. The video memory, the rows marked as written and the
enlarged picture must be the same, to the bit. The seconds are for a look, never a figure.

The clock of translated code (native/psxr_machine/psxr_translated.h). The same random instructions through ours and through the engine's
(tools/psxr_speed/clock.c): the console and its clock must be the same after each. The build of a conversion's checks must stop at a clock that is not
held back, which is tried with a scaled one, and the build with RR_REFERENCE must be the engine's.

PGXP inside translated code (native/psxr_machine/psxr_precision.h). The same random instructions of a small console told to the engine's pgxp.cpp by ours and by
the engine's own calls (tools/psxr_speed/precision.c): its readers must answer the same after each."""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
FILE, CLOCK = 'runtime/src/gpu_sw_renderer.c', 'runtime/include/psx_cyc.h'
WAYS = {'rows': '', 'engine': 'RR_REFERENCE=1'}
RUNS = ((1, 1), (1, 2), (3, 1))         # scale, seed
CLOCKS = {'clock': '', 'clock_checked': 'RR_CLOCK_CHECKED=1', 'clock_broken': 'RR_CLOCK_CHECKED=1 RR_BREAK_CLOCK=1', 'clock_engine': 'RR_REFERENCE=1'}

PRECISION, PRECISIONS = 'runtime/src/pgxp.cpp', {'precision': '', 'precision_engine': 'RR_REFERENCE=1'}

QUIET = getattr(subprocess, 'CREATE_NO_WINDOW', 0) | getattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0)


def ready() -> str | None:
    """Why the check cannot run here, or None."""
    from retrorecomp import psxr_engine
    try:
        from retrorecomp.core import toolchain
        toolchain()
    except Exception as error:      # no compiler in this installation
        return f'no C toolchain: {error}'
    return None if (psxr_engine.checkout() / FILE).is_file() else f'no checkout of the engine ({psxr_engine.CHECKOUT})'


def build(out: Path) -> dict[str, Path]:
    from retrorecomp import psxr_engine
    from retrorecomp.core import run, toolchain
    from retrorecomp.platforms import build_executable, cmake_target_args
    engine = psxr_engine.checkout()
    # Every header we correct or write, found before the engine's own: what a game is built with (psxr_engine.source).
    (out / 'corrected').mkdir(exist_ok=True)
    for name in {name for name, _, _ in psxr_engine.FIXES if name.endswith('.h')}:
        text = (engine / name).read_bytes().decode('utf-8').replace('\r\n', '\n')
        (out / 'corrected' / Path(name).name).write_text(psxr_engine.corrected(name, text), encoding='utf-8', newline='\n')
    for name, ours in psxr_engine.OURS.items():
        if name.endswith('.h'):
            (out / 'corrected' / Path(name).name).write_bytes((ROOT / ours).read_bytes())
    text = (engine / FILE).read_bytes().decode('utf-8').replace('\r\n', '\n')
    (out / 'picture.c').write_text(psxr_engine.corrected(FILE, text), encoding='utf-8', newline='\n')
    lines = ['cmake_minimum_required(VERSION 3.24)', 'project(PsxrRows C CXX)', 'set(CMAKE_C_STANDARD 11)', 'set(CMAKE_CXX_STANDARD 20)', 'add_compile_options(-ffp-contract=off)']
    for name, define in WAYS.items():
        lines += [f'add_executable({name} picture.c "{(ROOT / "tools/psxr_speed/picture.c").as_posix()}")',
                  f'target_include_directories({name} PRIVATE "{(out / "corrected").as_posix()}" "{(engine / "runtime/include").as_posix()}" "{(engine / "runtime/src").as_posix()}" "{(ROOT / "native/psxr_machine").as_posix()}")',
                  *([f'target_compile_definitions({name} PRIVATE {define})'] if define else [])]
    core = engine / psxr_engine.SUBMODULES / 'mips-recomp-core/include'
    for name, define in CLOCKS.items():
        lines += [f'add_executable({name} "{(ROOT / "tools/psxr_speed/clock.c").as_posix()}")',
                  f'target_include_directories({name} PRIVATE "{(out / "corrected").as_posix()}" "{(engine / "runtime/include").as_posix()}" "{core.as_posix()}" "{(ROOT / "native/psxr_machine").as_posix()}")',
                  f'target_compile_definitions({name} PRIVATE PSX_ENABLE_BLOCK_CYCLES=1 PSX_NO_DEBUG_TOOLS=1 PSX_PGXP=1 PSX_EXECUTION_COUNTS=1 {define})']
    text = (engine / PRECISION).read_bytes().decode('utf-8').replace('\r\n', '\n')
    (out / 'pgxp.cpp').write_text(psxr_engine.corrected(PRECISION, text), encoding='utf-8', newline='\n')
    for name, define in PRECISIONS.items():
        lines += [f'add_executable({name} pgxp.cpp "{(ROOT / "tools/psxr_speed/precision.c").as_posix()}")',
                  f'target_include_directories({name} PRIVATE "{(out / "corrected").as_posix()}" "{(engine / "runtime/include").as_posix()}" "{(engine / "runtime/src").as_posix()}" "{core.as_posix()}" "{(ROOT / "native/psxr_machine").as_posix()}")',
                  f'target_compile_definitions({name} PRIVATE PSX_ENABLE_BLOCK_CYCLES=1 PSX_NO_DEBUG_TOOLS=1 PSX_PGXP=1 PSX_EXECUTION_COUNTS=1 {define})']
    (out / 'CMakeLists.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    cmake, generator = toolchain()
    run([cmake, '-S', out, '-B', out / 'build', '-G', generator, *cmake_target_args(), '-DCMAKE_BUILD_TYPE=Release'], log=out / 'build.log')
    run([cmake, '--build', out / 'build', '--config', 'Release'], log=out / 'build.log')
    return {name: build_executable(out / 'build', name) for name in (*WAYS, *CLOCKS, *PRECISIONS)}


def clocks(games: dict[str, Path], thousands: int = 2000) -> dict[str, tuple[bool, str]]:
    """By build of the clock's check: whether it ended well, and what it said."""
    said = {name: subprocess.run([str(games[name]), str(thousands)], capture_output=True, text=True, timeout=600, creationflags=QUIET) for name in CLOCKS}
    return {name: (answer.returncode == 0, (answer.stdout + answer.stderr).strip()) for name, answer in said.items()}


def clocks_agree(said: dict[str, tuple[bool, str]]) -> bool:
    ours, checked, broken, engine = (said[name] for name in CLOCKS)
    return (ours[0] and checked == ours and ours[1].startswith('the same, ') and not broken[0] and 'not held back' in broken[1]
            and engine == (True, ours[1].replace('the same, ', "the engine's, ")))


def precisions(games: dict[str, Path], thousands: int = 1000, seeds=(1, 2, 3)) -> list[tuple[int, int, int, str]]:
    """One row per seed: the digests, how many differ, the places that were found."""
    rows = []
    for seed in seeds:
        ours, theirs = (subprocess.run([str(games[name]), str(thousands), str(seed)], capture_output=True, text=True, timeout=600, check=True, creationflags=QUIET) for name in PRECISIONS)
        a, b = ours.stdout.splitlines(), theirs.stdout.splitlines()
        rows.append((seed, len(a), sum(x != y for x, y in zip(a, b)) + abs(len(a) - len(b)) + (ours.stderr != theirs.stderr), ours.stderr.strip()))
    return rows


def check(games: dict[str, Path], thousands: int = 60) -> list[dict]:
    """One row per run of the picture: how many digests, how many differ, the seconds of each way."""
    rows = []
    for scale, seed in RUNS:
        said = {name: subprocess.run([str(game), str(thousands), str(scale), str(seed)], capture_output=True, text=True, timeout=1800, check=True,
                                     creationflags=QUIET) for name, game in ((name, games[name]) for name in WAYS)}
        ours, theirs = (said[name].stdout.splitlines() for name in WAYS)
        rows.append({'scale': scale, 'seed': seed, 'digests': len(ours), 'differ': sum(a != b for a, b in zip(ours, theirs)) + abs(len(ours) - len(theirs)),
                     **{name: answer.stderr.strip() for name, answer in said.items()}})
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--output', type=Path, default=ROOT / '.build/psxr-rows-selftest')
    parser.add_argument('--thousands', type=int, default=60)
    options = parser.parse_args()
    out, reason = options.output.resolve(), ready()
    if reason:
        print(f'SKIP: {reason}')
        return 0
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    games = build(out)
    rows, said, places = check(games, options.thousands), clocks(games), precisions(games)
    print('\n'.join([*map(str, rows), *(f'{name}: {answer[1]}' for name, answer in said.items()),
                     *(f'precision, seed {seed}: {digests} digests, {differ} differ, {found}' for seed, digests, differ, found in places)]))
    return 0 if clocks_agree(said) and all(digests and not differ and found != '0 places' for _, digests, differ, found in places) and all(row['digests'] >= options.thousands and not row['differ'] for row in rows) else 1


if __name__ == '__main__':
    raise SystemExit(main())
