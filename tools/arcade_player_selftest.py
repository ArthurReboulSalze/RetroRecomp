"""The core of the shared arcade player (native/arcade_player/arcade_core.c) checked without a ROM and without a window.

    python -B tools/arcade_player_selftest.py

A made-up set goes through the real generator (retrorecomp/arcade_game.py) and a small board answers it: ports of both polarities, switches mixed with controls,
analogue positions, states, snapshots, the digest. The window, the pack and the program are checked by each machine's conversion.
"""
from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp import arcade_game
from retrorecomp.arcade_machine import ArcadeMachine, CpuRow
from retrorecomp.core import run, toolchain
from retrorecomp.platforms import build_executable, build_jobs, cmake_target_args

GAME = {'set': 'made_up', 'rotation': 270, 'inputs': {
    'P1': {'default': 0xff, 'inputs': [[0x10, 'joystick_up', 1], [0x20, 'button1', 1]]},
    'SYSTEM': {'default': 0, 'inputs': [[0x80, 'start2', 2], [0x40, 'service', 1], [0x10, 'service1', 1], [0x01, 'button3', 2]]}, 'DSW': {'default': 0, 'inputs': []}}}
DIPS = [{'port': 'P1', 'mask': 3, 'default': 1, 'name': 'Lives', 'settings': [[0, '1'], [1, '2'], [2, '"3"']], 'condition': ['DSW', 1, True, 1]},
        {'port': 'DSW', 'mask': 1, 'default': 1, 'name': 'Demo', 'settings': [[0, 'Off'], [1, 'On']]}]


SPRINGS = {'analogs': [['ARCADE_SPRING', 0, 0, 0, 1, 0, 3, 0, 5, 1], ['ARCADE_SPRING', 0, 1, 1, 0, 1, 5, 3, 5, 1]]}


def machine(**changes) -> ArcadeMachine:
    """A declaration with nothing behind it, for the generator."""
    never = lambda *_: None
    return ArcadeMachine(**{**dict(
        system='sys16', label='Made up', state_number=99, read_set=never, game=never, refusal=never, cpus=lambda game: (CpuRow('main', 'none'),), prepare=never, merge=never,
        ports=('P1', 'SYSTEM', 'DSW'), dips=lambda game: DIPS, audio_model=never, video_model=never, board_text='', revisions=dict,
        controls=lambda game: {'toggles': [('SYSTEM', 1)], 'when': [('P1', 2, 'coin', 0x40, 'DSW', 1, 1)], 'analogs': [['ARCADE_WHEEL', 0, 0, 0, 0, 0x20, 0xe0, 0x80, 50, 10], ['ARCADE_DIAL', 0, 1, 0, 0, 0, 0, 0, 25, 4], ['ARCADE_PEDAL', 0, 2, 0, 1, 0, 0xff, 0, 50, 10],
                                              ['ARCADE_THROTTLE', 0, 3, 0, 0, 0, 0xff, 0x80, 50, 8],
                                              ['ARCADE_PEDAL', 0, 4, 0, 0, 0, 0xff, 0xff, 50, 10]]}), **changes})


def main() -> int:
    project = ROOT / '.build/arcade-player-selftest'
    project.mkdir(parents=True, exist_ok=True)
    (project / 'arcade_game.c').write_text(arcade_game.game_source(machine(), GAME, 'Made « up »'), encoding='ascii', newline='\n')
    (project / 'springs_game.c').write_text(arcade_game.game_source(machine(controls=lambda game: SPRINGS), GAME, 'Springs'), encoding='ascii', newline='\n')
    native = (ROOT / 'native').as_posix()
    (project / 'CMakeLists.txt').write_text(f'''cmake_minimum_required(VERSION 3.20)
project(RetroArcadePlayer C)
set(CMAKE_C_STANDARD 11)
add_executable(checks "{native}/arcade_player_checks.c" "{native}/arcade_player/arcade_core.c" "{native}/arcade_player/arcade_hints.c" arcade_game.c)
add_executable(springs "{native}/arcade_player_checks.c" "{native}/arcade_player/arcade_core.c" "{native}/arcade_player/arcade_hints.c" springs_game.c)
target_compile_definitions(springs PRIVATE ARCADE_CHECK_SPRINGS)
foreach(target checks springs)
  target_include_directories(${{target}} PRIVATE "{native}/arcade_player" "{native}")
  target_compile_options(${{target}} PRIVATE -Wall -Wextra -Wno-unused)
endforeach()
''', encoding='utf-8', newline='\n')
    cmake, generator = toolchain()
    run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *cmake_target_args()], log=project / 'build.log')
    run([cmake, '--build', project / 'build', '--config', 'Release', '--parallel', build_jobs()], log=project / 'build.log', timeout=600)
    output = ''.join(run([build_executable(project / 'build', name)], timeout=300) for name in ('checks', 'springs'))      # a failure raises, with the checks' own lines
    print(output)
    return 0 if output.rstrip().endswith('PASS') else 1


if __name__ == '__main__':
    sys.exit(main())
