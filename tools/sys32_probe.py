"""The Sega System 32 board on its reference core, headless (development tool; needs a C++ compiler and the player's own romset).

    python -B tools/sys32_probe.py <romset.zip> <frames> [--set NAME] [--work FOLDER] [-- options of native/sys32_machine/sys32_probe.c]

Reads the romset, assembles the two program regions in the work folder (below .build, never in the repository), builds the probe and runs
it. With `--trace FILE FRAMES` the V60's instructions are written one a line (PC R0 R1 SP), with `--hash FILE` one checksum line a frame,
with `--census FILE` how often each address began an instruction, with `--inputs FILE` the port values of a route.

Stage 2 of the machine: the sound board is absent (its processor never runs), no picture is drawn, and the boards with a converter,
trackballs or the V25 miss those parts. Equal checksums with MAME say that our V60, its interrupts and the order of events agree with MAME
on that run; they say nothing about the original board.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp import sys32, sys32_board, sys32_mame  # noqa: E402
from retrorecomp.core import run, toolchain  # noqa: E402
from retrorecomp.platforms import build_executable, build_jobs, cmake_target_args  # noqa: E402

KINDS = {'plain': 0, '4p': 1, 'analog': 2, 'trackball': 3, 'v25-ga2': 4, 'v25-arf': 4}


def build(project: Path) -> Path:
    project.mkdir(parents=True, exist_ok=True)
    sys32_mame.stage(project / 'v60')
    native = (ROOT / 'native').as_posix()
    board = native + '/sys32_machine'
    sources = ' '.join(f'"{board}/{name}"' for name in ('sys32_probe.c', 'sys32_board.c', 'sys32_sched.c', 'sys32_eeprom.c', 'sys32_v60.cpp'))
    (project / 'CMakeLists.txt').write_text(f'''cmake_minimum_required(VERSION 3.20)
project(RetroSys32Probe C CXX)
set(CMAKE_C_STANDARD 11)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
add_executable(sys32_probe {sources} "{native}/cps1_eeprom.c" v60/v60.cpp)
target_include_directories(sys32_probe PRIVATE "{board}/mame" "{board}" "{native}" v60)
target_compile_definitions(sys32_probe PRIVATE NDEBUG)
if(NOT MSVC)
  target_compile_options(sys32_probe PRIVATE -ffp-contract=off)
endif()
''', encoding='utf-8', newline='\n')
    cmake, generator = toolchain()
    run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *cmake_target_args()], log=project / 'build.log')
    run([cmake, '--build', project / 'build', '--config', 'Release', '--parallel', build_jobs()], log=project / 'build.log', timeout=900)
    return build_executable(project / 'build', 'sys32_probe')


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('romset', type=Path)
    parser.add_argument('frames', type=int)
    parser.add_argument('--set', dest='set_name')
    parser.add_argument('--work', type=Path, default=ROOT / '.build' / 'sys32-probe')
    parser.add_argument('options', nargs='*', help='after --: options of the probe')
    args = parser.parse_args()
    found = sys32.read_set(args.romset, set_name=args.set_name)
    folder = args.work / found.set_name
    folder.mkdir(parents=True, exist_ok=True)
    for tag, data in sys32_board.regions(found, ('maincpu', 'soundcpu')).items():
        (folder / f'{tag}.bin').write_bytes(data)
    command = [build(args.work / 'project'), folder / 'maincpu.bin', folder / 'soundcpu.bin', KINDS[found.board], args.frames, *args.options]
    return subprocess.run([str(part) for part in command]).returncode


if __name__ == '__main__':
    raise SystemExit(main())
