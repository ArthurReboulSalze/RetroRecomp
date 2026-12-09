"""Build the reference program of a System 16B set from the player's own ZIP and run it, without a window.

    python -B tools/sys16_probe.py <romset.zip> --frames 600 [--passes 2] [--reference] [--states] [--inputs script] [--picture N ...]

The ROM images and everything built from them stay under .build/sys16-probe/<set>/, a private folder.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp import sys16, sys16_board, sys16_catalogue, sys16_project, sys18_board, sys18_catalogue
from retrorecomp.core import run, toolchain
from retrorecomp.platforms import build_executable, build_jobs, cmake_target_args


def board(game: dict) -> sys16_project.Board:
    return (sys18_board if game['driver'] == 'segas18' else sys16_board).board(game)


def flags(game: dict) -> tuple[int, int]:
    number, older, more = sys16_project.board_bytes(board(game), game)
    return number, older + 2 * more


def build(project: Path, game: dict, images: dict[str, bytes], observed: dict | None = None) -> tuple[Path, dict]:
    analysis = sys16_project.write_project(project, board(game), images, observed)
    probe = (ROOT / 'native/sys16_probe.c').as_posix()
    (project / 'CMakeLists.txt').write_text(f'''cmake_minimum_required(VERSION 3.20)
project(RetroSys16bProbe C CXX)
set(CMAKE_C_STANDARD 11)
set(CMAKE_CXX_STANDARD 14)
{sys16_project.cmake(board(game), images)}add_executable(probe "{probe}")
target_link_libraries(probe PRIVATE sys16)
target_compile_options(sys16 PRIVATE -Wall -Wextra)
''', encoding='utf-8', newline='\n')
    cmake, generator = toolchain()
    run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *cmake_target_args()], log=project / 'build.log')
    run([cmake, '--build', project / 'build', '--config', 'Release', '--parallel', build_jobs()], log=project / 'build.log', timeout=3600)
    return build_executable(project / 'build', 'probe'), analysis


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('romset', type=Path)
    parser.add_argument('--set', dest='set_name')
    parser.add_argument('--frames', type=int, default=600)
    parser.add_argument('--passes', type=int, default=1, help='conversion passes: each one translates what the run before it interpreted')
    parser.add_argument('--reference', action='store_true', help='both processors interpreted')
    parser.add_argument('--states', action='store_true', help='a state saved and loaded at every frame')
    parser.add_argument('--inputs', type=Path)
    parser.add_argument('--picture', type=int, action='append', default=[])
    parser.add_argument('--name', default='run', help='the name of the output files')
    options = parser.parse_args(argv)
    newer = options.set_name in sys18_catalogue.by_set() or (not options.set_name and options.romset.stem in sys18_catalogue.by_set())
    found = sys16.read_set(options.romset, 'sys18' if newer else 'sys16', set_name=options.set_name)
    game = (sys18_catalogue if newer else sys16_catalogue).by_set()[found.set_name]
    if (reason := sys16_project.refusal(board(game), game)):
        print(reason)
        return 3
    project = ROOT / '.build/sys16-probe' / found.set_name
    images = sys16_project.regions(board(game), game, found)
    project.mkdir(parents=True, exist_ok=True)
    for name, data in images.items():
        (project / f'{name}.bin').write_bytes(data)
    observed = None
    for number in range(options.passes):
        program, analysis = build(project, game, images, observed)
        switches = [f"{game['inputs'][name]['default']:02x}" for name in (('COINAGE', 'DSW') if newer else ('DSW1', 'DSW2'))]
        command = [program, project, *flags(game), *switches, options.frames,
                   '-t', project / f'{options.name}.trace', '-w', project / f'{options.name}.pcm', '-j', project / f'{options.name}.json']
        command += [item for wanted in options.picture for item in ('-p', f"{wanted}={project / f'{options.name}-{wanted}.ppm'}")]
        command += ['-r'] * options.reference + ['-s'] * options.states + (['-i', options.inputs] if options.inputs else [])
        print(f'pass {number + 1}:', run(command, timeout=3600).strip(), flush=True)
        observed = json.loads((project / f'{options.name}.json').read_text(encoding='utf-8'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
