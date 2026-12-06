"""Build the reference program of an X Board, Y Board or System 24 set from the player's own ZIP and run it, without a window.

    python -B tools/sega_cabinet_probe.py <romset.zip> [--board yboard|sys24] --frames 600 [--passes 2] [--reference] [--states] [--inputs script] [--picture N ...]

The ROM images and everything built from them stay under .build/<board>-probe/<set>/, a private folder.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp import sys24, sys24_board, sys24_catalogue, xboard, xboard_board, xboard_catalogue, yboard, yboard_board, yboard_catalogue
from retrorecomp.core import run, toolchain
from retrorecomp.platforms import build_executable, build_jobs, cmake_target_args


BOARDS = {'xboard': (xboard, xboard_board, xboard_catalogue), 'yboard': (yboard, yboard_board, yboard_catalogue),
          'sys24': (sys24, sys24_board, sys24_catalogue)}


def build(project: Path, images: dict[str, bytes], observed: dict | None = None, board: str = 'xboard') -> tuple[Path, dict]:
    analysis = BOARDS[board][1].write_project(project, images, observed)
    probe = (ROOT / 'native/sega_cabinet_probe.c').as_posix()
    (project / 'CMakeLists.txt').write_text(f'''cmake_minimum_required(VERSION 3.20)
project(RetroCabinetProbe C CXX)
set(CMAKE_C_STANDARD 11)
set(CMAKE_CXX_STANDARD 14)
{BOARDS[board][1].cmake() if board == 'yboard' else BOARDS[board][1].cmake(images)}add_executable(probe "{probe}")
target_link_libraries(probe PRIVATE {board})
target_compile_definitions(probe PRIVATE {board.upper()})
target_compile_options({board} PRIVATE -Wall -Wextra)
''', encoding='utf-8', newline='\n')
    cmake, generator = toolchain()
    run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *cmake_target_args()], log=project / 'build.log')
    run([cmake, '--build', project / 'build', '--config', 'Release', '--parallel', build_jobs()], log=project / 'build.log', timeout=3600)
    return build_executable(project / 'build', 'probe'), analysis


def command(program: Path, project: Path, game: dict, frames: int) -> list:
    made = BOARDS[game['board']][1]
    board = made.settings(game) if game['board'] == 'xboard' else {}
    settings = bytes(board.get(name, 0) for name in ('road_behind', 'level_6_is_4', 'motor_port', 'adc_reverse'))
    return [program, project, settings.hex(), made.resting_ports(game).hex(), frames]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('romset', type=Path)
    parser.add_argument('--board', choices=sorted(BOARDS), default='xboard')
    parser.add_argument('--set', dest='set_name')
    parser.add_argument('--frames', type=int, default=600)
    parser.add_argument('--passes', type=int, default=1, help='conversion passes: each one translates what the run before it interpreted')
    parser.add_argument('--reference', action='store_true', help='every processor interpreted')
    parser.add_argument('--states', action='store_true', help='a state saved and loaded at every frame')
    parser.add_argument('--inputs', type=Path)
    parser.add_argument('--picture', type=int, action='append', default=[])
    parser.add_argument('--name', default='run', help='the name of the output files')
    options = parser.parse_args(argv)
    sets, made, catalogue = BOARDS[options.board]
    found = sets.read_set(options.romset, set_name=options.set_name)
    game = catalogue.by_set()[found.set_name]
    if (reason := made.convertible(game)):
        print(reason)
        return 3
    project = ROOT / f'.build/{options.board}-probe' / found.set_name
    images = made.regions(found)
    project.mkdir(parents=True, exist_ok=True)
    for name, data in images.items():
        (project / f'{name}.bin').write_bytes(data)
    observed = None
    for number in range(options.passes):
        program, _ = build(project, images, observed, options.board)
        line = command(program, project, game, options.frames) + ['-t', project / f'{options.name}.trace', '-w', project / f'{options.name}.pcm', '-j', project / f'{options.name}.json']
        line += [item for wanted in options.picture for item in ('-p', f"{wanted}={project / f'{options.name}-{wanted}.ppm'}")]
        line += ['-r'] * options.reference + ['-s'] * options.states + (['-i', options.inputs] if options.inputs else [])
        print(f'pass {number + 1}:', run(line, timeout=3600).strip(), flush=True)
        observed = json.loads((project / f'{options.name}.json').read_text(encoding='utf-8'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
