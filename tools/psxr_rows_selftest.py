"""The CPU picture of PSXRecomp drawn a row at a time against the engine's own loops: no ROM, no window; needs a checkout of the engine.

    python -B tools/psxr_rows_selftest.py [--output DIR] [--thousands N]

The engine's gpu_sw_renderer.c with our corrections (psxr_engine.FIXES, native/psxr_machine/psxr_rows.h) is compiled twice, as games are and with
RR_REFERENCE, which leaves the engine's loops alone. Both draw the same random primitives (tools/psxr_rows/check.c: flat, shaded, textured,
rectangles, with every blending, mask, texture window, clip and perspective), at the console's size and enlarged. The video memory, the rows marked as written and the
enlarged picture must be the same, to the bit. The seconds are for a look, never a figure."""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
FILE = 'runtime/src/gpu_sw_renderer.c'
WAYS = {'rows': '', 'engine': 'RR_REFERENCE=1'}
RUNS = ((1, 1), (1, 2), (3, 1))         # scale, seed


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
    text = (engine / FILE).read_bytes().decode('utf-8').replace('\r\n', '\n')
    (out / 'picture.c').write_text(psxr_engine.corrected(FILE, text), encoding='utf-8', newline='\n')
    lines = ['cmake_minimum_required(VERSION 3.24)', 'project(PsxrRows C)', 'set(CMAKE_C_STANDARD 11)', 'add_compile_options(-ffp-contract=off)']
    for name, define in WAYS.items():
        lines += [f'add_executable({name} picture.c "{(ROOT / "tools/psxr_rows/check.c").as_posix()}")',
                  f'target_include_directories({name} PRIVATE "{(engine / "runtime/include").as_posix()}" "{(engine / "runtime/src").as_posix()}" "{(ROOT / "native/psxr_machine").as_posix()}")',
                  *([f'target_compile_definitions({name} PRIVATE {define})'] if define else [])]
    (out / 'CMakeLists.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    cmake, generator = toolchain()
    run([cmake, '-S', out, '-B', out / 'build', '-G', generator, *cmake_target_args(), '-DCMAKE_BUILD_TYPE=Release'], log=out / 'build.log')
    run([cmake, '--build', out / 'build', '--config', 'Release'], log=out / 'build.log')
    return {name: build_executable(out / 'build', name) for name in WAYS}


def check(out: Path, thousands: int = 60) -> list[dict]:
    """One row per run: how many digests, how many differ, the seconds of each way."""
    games, rows = build(out), []
    for scale, seed in RUNS:
        said = {name: subprocess.run([str(game), str(thousands), str(scale), str(seed)], capture_output=True, text=True, timeout=1800, check=True,
                                     creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0) | getattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0)) for name, game in games.items()}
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
    rows = check(out, options.thousands)
    print('\n'.join(map(str, rows)))
    return 0 if all(row['digests'] >= options.thousands and not row['differ'] for row in rows) else 1


if __name__ == '__main__':
    raise SystemExit(main())
