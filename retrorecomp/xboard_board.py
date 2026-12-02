"""The X Board of one set: its ROM regions from the player's own archive, the project that compiles it, what the board needs to know of the set.

The two 68000 come from `m68000_boards`, the sound Z80 from `z80_boards`, the YM2151 from the CPS-1's ymfm text. This module names the parts of the
board and holds no processor text of its own. ROM data only goes to the private build folder.
"""
from __future__ import annotations

from pathlib import Path

from . import m68000_boards, xboard_catalogue, z80_boards
from .conversion_common import write_if_changed
from .cps1_board import assemble, member_bytes
from .cps1_build import YMFM_FILES, sources, ymfm_source
from .paths import ASSETS

REGION_ROM, REGION_RAM_A, REGION_RAM_B = 1, 2, 3        # xboard_machine.c
RAM = 0x4000
NATIVE_FILES = ('xboard_machine.c', 'xboard_machine.h', 'cps1_opm.cpp', 'cps1_opm.h', 'segapcm/segapcm.c', 'segapcm/segapcm.h',
                'sega_arcade/sega_math.c', 'sega_arcade/sega_math.h', 'sega_arcade/sega_road.c', 'sega_arcade/sega_road.h',
                'sega_arcade/sega_xsprite.c', 'sega_arcade/sega_xsprite.h', 'sega_arcade/sega16_video.c', 'sega_arcade/sega16_video.h')
IMAGES = ('maincpu', 'subcpu', 'soundcpu', 'gfx1', 'sprites', 'segaic16road', 'pcm')


def convertible(game: dict) -> str:
    """Why this stage cannot convert the set, or nothing. The catalogue's own reasons come first."""
    if (reason := xboard_catalogue.unsupported_reason(game)):
        return reason
    if game['mapper'] != 'none':
        return 'This set has an encrypted processor, which the converter does not support yet.'
    if game['cabinet']:
        return 'This set has a second sound board or multiplexed controls that the converter does not support yet.'
    return ''


def settings(game: dict) -> dict:
    """What the board needs to know of the set (xboard_config), from MAME's start-up functions."""
    return {'road_behind': int(game['setup'] == 'aburner2'), 'level_6_is_4': int(game['setup'] == 'gprider'),
            'motor_port': int(game['machine'] == 'sega_aburner2'), 'adc_reverse': 0b1010 if game['setup'] == 'loffire' else 0}


def resting_ports(game: dict) -> bytes:
    """The fourteen bytes of xboard_inputs with nothing touched and MAME's switches: the ports, the two switches, the eight analogue channels."""
    ports = [game['inputs'][name]['default'] for name in ('IO0PORTA', 'IO0PORTB', 'IO1PORTA', 'IO1PORTB', 'IO1PORTC', 'IO1PORTD')]
    channels = {control['channel']: control['default'] for control in game['analogue']}
    return bytes(ports + [channels.get(number, 0x10) for number in range(8)])      # 10h: MAME's value of a channel nothing is wired to


def regions(found) -> dict[str, bytes]:
    """The images of a set (xboard.read_set), read again from the player's archive and checked again."""
    game = xboard_catalogue.by_set()[found.set_name]
    built = assemble(game, member_bytes(found))
    return {name: bytes(built[name]) for name in IMAGES}


def cpus(*, native: bool = True) -> tuple[tuple, tuple]:
    """(the main and the sub 68000, the Z80) as the two shared modules want them. Each ROM is swept whole; the RAMs follow what a run saw."""
    def board_cpu(index: int, first: int) -> m68000_boards.BoardCpu:
        return m68000_boards.BoardCpu(index, (m68000_boards.CodeRegion('rom', REGION_ROM, 0x80000, swept=True),
                                              m68000_boards.CodeRegion('ram_a', REGION_RAM_A, RAM, base=first, dense=False),
                                              m68000_boards.CodeRegion('ram_b', REGION_RAM_B, RAM, base=first + 0x20000, dense=False)), native=native)
    return (board_cpu(0, 0x80000), board_cpu(1, 0x80000)), (z80_boards.BoardZ80(0, swept=((0, 0xf000),), ram=((0xf800, 0x10000),)),)


def write_project(project: Path, images: dict[str, bytes], observed: dict | None = None) -> dict:
    """The sources of one set's board, with the native steps of its processors. `observed`: {'main', 'sub', 'z80'} as the program reports them."""
    project = Path(project)
    project.mkdir(parents=True, exist_ok=True)
    observed = observed or {}
    main, sound = cpus()
    geolith, ymfm = sources()
    for name in NATIVE_FILES:
        target = project / name
        target.parent.mkdir(parents=True, exist_ok=True)
        write_if_changed(target, (ASSETS / 'native' / name).read_bytes())
    for name in YMFM_FILES:
        target = project / 'ymfm' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        write_if_changed(target, ymfm_source(name, (ymfm / 'src' / name).read_text(encoding='utf-8')).encode('utf-8'))
    m68000_boards.stage(project, main)
    rows = {cpu.index: m68000_boards.observed_rows(cpu, observed[name]) if observed.get(name) else {} for cpu, name in zip(main, ('main', 'sub'))}
    analyses = m68000_boards.generate(project, main, {0: {'rom': images['maincpu']}, 1: {'rom': images['subcpu']}}, rows)
    z80_boards.stage(project, sound, geolith)
    return {'main': analyses[0], 'sub': analyses[1],
            'z80': z80_boards.generate(project, sound[0], geolith, images['soundcpu'], observed.get('z80'))}


def cmake() -> str:
    """The library `xboard`, for the reference program and the game."""
    main, sound = cpus()
    return (m68000_boards.cmake(main) + z80_boards.cmake(sound) + '''add_library(xboard STATIC xboard_machine.c cps1_opm.cpp segapcm/segapcm.c
  sega_arcade/sega_math.c sega_arcade/sega_road.c sega_arcade/sega_xsprite.c sega_arcade/sega16_video.c ymfm/ymfm_opm.cpp)
target_include_directories(xboard PUBLIC ${CMAKE_CURRENT_SOURCE_DIR} PRIVATE segapcm sega_arcade ymfm)
target_link_libraries(xboard PUBLIC m68000_cpu0 m68000_cpu1 m68000_sched z80_cpu0)
''')
