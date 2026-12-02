"""The Sega System 32 board with its native steps, headless (development tool; needs a C++ compiler and the player's own romset).

    python -B tools/sys32_probe.py <romset.zip> <frames> [--set NAME] [--work FOLDER] [-- options of native/sys32_machine/sys32_probe.c]

Reads the romset, assembles its regions in the work folder (below .build, never in the repository), translates its V60 and Z80 programs,
builds the probe and runs it. With `--reference` the V60 runs on MAME's core alone. `--trace FILE FRAMES` writes the V60's instructions one a
line (PC R0 R1 SP), `--hash FILE` one checksum line a frame, `--census FILE` how often each address began an instruction, `--inputs FILE`
plays the port values of a route, `--pictures FILE` writes a checksum of the picture a frame, `--picture FRAME FILE.ppm` one whole picture,
`--sound FILE` the samples, `--memory FRAME FILE` the work RAM and the shared RAM.

The boards with a converter, trackballs or the V25 miss those parts. tools/sys32_mame_compare.py compares a run with MAME; that says
nothing about the original board.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp import sys32, sys32_board, sys32_catalogue, sys32_codegen, sys32_mame, ym_opn, z80_boards  # noqa: E402
from retrorecomp.paths import ROOT as DEPENDENCIES  # noqa: E402
from retrorecomp.core import run, toolchain  # noqa: E402
from retrorecomp.platforms import build_executable, build_jobs, cmake_target_args  # noqa: E402

KINDS = {'plain': 0, '4p': 1, 'analog': 2, 'trackball': 3, 'v25-ga2': 4, 'v25-arf': 4}


# The sound Z80: its fixed ROM is translated at every position; the banks and the RAM shared with the V60 are interpreted when they run.
SOUND = (z80_boards.BoardZ80(swept=((0, 0xa000),), observed=((0xa000, 0x400000),), ram=((0xe000, 0x10000),)),)


def build(project: Path, maincpu: bytes, soundcpu: bytes) -> Path:
    project.mkdir(parents=True, exist_ok=True)
    geolith, ymfm = DEPENDENCIES / '.deps/geolith-libretro', DEPENDENCIES / '.deps/ymfm'
    z80_boards.generate(project, SOUND[0], geolith, soundcpu)
    z80_boards.stage(project, SOUND, geolith)
    ym_opn.stage(project, ymfm)
    sys32_mame.stage(project / 'v60')
    sys32_mame.stage(project / 'v25', core=sys32_mame.V25)
    steps = sys32_codegen.generate(project, maincpu, project / 'v60')
    print({name: value for name, value in steps.items() if name != 'files'})
    native = (ROOT / 'native').as_posix()
    board = native + '/sys32_machine'
    sources = ' '.join(f'"{board}/{name}"' for name in ('sys32_probe.c', 'sys32_board.c', 'sys32_extra.c', 'sys32_video.c', 'sys32_sound.c', 'sys32_state.c', 'sys32_walk.c', 'sys32_sched.c', 'sys32_eeprom.c', 'sys32_v60.cpp', 'sys32_native.cpp'))
    (project / 'CMakeLists.txt').write_text(f'''cmake_minimum_required(VERSION 3.20)
project(RetroSys32Probe C CXX)
set(CMAKE_C_STANDARD 11)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
{ym_opn.cmake()}{z80_boards.cmake(SOUND)}
add_library(v25 STATIC "{board}/sys32_v25.cpp" v25/v25.cpp v25/v25sfr.cpp)
target_include_directories(v25 PRIVATE "{board}/mame_v25" "{board}" v25)
target_compile_features(v25 PRIVATE cxx_std_20)
add_executable(sys32_probe {sources} "{native}/cps1_eeprom.c" "{native}/rf5c68/rf5c68.c" "{native}/sega_arcade/sega_io_5296.c" v60/v60.cpp
  {" ".join("steps/" + name for name in steps["files"])})
target_include_directories(sys32_probe PRIVATE "{board}/mame" "{board}" "{native}" "{native}/rf5c68" "{native}/sega_arcade" v60)
target_link_libraries(sys32_probe PRIVATE ym_opn z80_cpu0 v25)
target_compile_definitions(sys32_probe PRIVATE NDEBUG)
if(NOT MSVC)
  target_compile_options(sys32_probe PRIVATE -ffp-contract=off)
endif()
''', encoding='utf-8', newline='\n')
    cmake, generator = toolchain()
    run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *cmake_target_args()], log=project / 'build.log')
    run([cmake, '--build', project / 'build', '--config', 'Release', '--parallel', build_jobs()], log=project / 'build.log', timeout=900)
    return build_executable(project / 'build', 'sys32_probe')


def run_set(found, work: Path, frames: int, options=()) -> int:
    """Assembles the regions of a set, builds its program and runs it with the probe's options; its exit code."""
    folder = work / found.set_name
    folder.mkdir(parents=True, exist_ok=True)
    data = sys32_board.regions(found, ('maincpu', 'soundcpu', 'tiles', 'sprites') + (('mcu',) if found.board.startswith('v25') else ()))
    for tag, region in data.items():
        (folder / f'{tag}.bin').write_bytes(region)
    program = build(work / ('project-' + found.set_name), data['maincpu'], data['soundcpu'])
    game = sys32_catalogue.by_set()[found.set_name]
    command = [program, folder / 'maincpu.bin', folder / 'soundcpu.bin', KINDS[found.board], frames,
               '--module', sys32_board.module(game), '--analog', *sys32_board.analog_start(game),
               '--graphics', folder / 'tiles.bin', folder / 'sprites.bin',
               *(('--mcu', folder / 'mcu.bin', int(found.board == 'v25-arf')) if 'mcu' in data else ()), *options]
    return subprocess.run([str(part) for part in command]).returncode


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('romset', type=Path)
    parser.add_argument('frames', type=int)
    parser.add_argument('--set', dest='set_name')
    parser.add_argument('--work', type=Path, default=ROOT / '.build' / 'sys32-probe')
    parser.add_argument('options', nargs='*', help='after --: options of the probe')
    args = parser.parse_args()
    return run_set(sys32.read_set(args.romset, set_name=args.set_name), args.work, args.frames, args.options)


if __name__ == '__main__':
    raise SystemExit(main())
