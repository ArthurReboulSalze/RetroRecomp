"""The Y Board of one set: its ROM regions from the player's own archive, the project that compiles it, what the board needs to know of the set.

The three 68000 come from `m68000_boards`, the sound Z80 from `z80_boards`, the YM2151 from the CPS-1's ymfm text. This module names the parts of the
board and holds no processor text of its own. ROM data only goes to the private build folder.
"""
from __future__ import annotations

from pathlib import Path

from . import arcade_hints, arcade_regions, board_places, m68000_boards, sega_cabinets, yboard, yboard_catalogue, ym_opm, z80_boards
from .arcade_machine import ArcadeMachine, Build, CpuRow
from .conversion_common import write_if_changed
from .neogeo_build import GEOLITH_REV, pinned_dependency
from .paths import ASSETS

REGION_ROM, REGION_SHARED, REGION_RAM = 1, 2, 3         # yboard_machine.c
RAM = 0x10000
PORTS = ('P1', 'GENERAL', 'LIMITSW', 'DSW', 'COINAGE')  # yboard_board.c
PROCESSORS = ('main', 'sub', 'sub2')                    # the main one, X, Y
PROGRAMS = ('maincpu', 'subx', 'suby')
NATIVE_FILES = ('yboard_machine.c', 'yboard_machine.h', 'segapcm/segapcm.c', 'segapcm/segapcm.h',
                'sega_arcade/sega_math.c', 'sega_arcade/sega_math.h', 'sega_arcade/sega_io_5296.c', 'sega_arcade/sega_io_5296.h',
                'sega_arcade/sega_ysprite.c', 'sega_arcade/sega_ysprite.h', 'sega_arcade/sega16_video.c', 'sega_arcade/sega16_video.h')
IMAGES = (*PROGRAMS, 'soundcpu', 'bsprites', 'ysprites', 'pcm')


def convertible(game: dict) -> str:
    """Why this stage cannot convert the set, or nothing."""
    return yboard_catalogue.unsupported_reason(game)


def resting_channels(game: dict) -> bytes:
    """The seven analogue inputs with nothing touched: the three direct ones read FF when nothing is wired to them, the multiplexed ones 80 (MAME)."""
    channels = {control['channel']: sega_cabinets.rest(control) for control in game['analogue']}
    return bytes(channels.get(number, 0xff if number < 3 else 0x80) for number in range(7))


def resting_ports(game: dict) -> bytes:
    """The twelve bytes of yboard_inputs with nothing touched and MAME's switches."""
    return bytes(game['inputs'][name]['default'] for name in PORTS) + resting_channels(game)


def regions(found) -> dict[str, bytes]:
    """The images of a set (yboard.read_set), read again from the player's archive and checked again."""
    game = yboard_catalogue.by_set()[found.set_name]
    built = arcade_regions.assemble(game, arcade_regions.members(found, 'Y Board'), 'Y Board')
    return {name: built[name] for name in IMAGES}


def sources() -> tuple[Path, Path]:
    """The pinned checkouts the project reads: the processors' cores and ymfm."""
    return (pinned_dependency('geolith-libretro', 'https://github.com/libretro/geolith-libretro.git', GEOLITH_REV),
            pinned_dependency('ymfm', ym_opm.REPOSITORY, ym_opm.REVISION))


def cpus(*, native: bool = True) -> tuple[tuple, tuple]:
    """(the three 68000, the Z80) as the two shared modules want them. Each ROM is swept whole; the RAMs follow what a run saw."""
    def board_cpu(index: int) -> m68000_boards.BoardCpu:
        return m68000_boards.BoardCpu(index, (m68000_boards.CodeRegion('rom', REGION_ROM, 0x40000 if index else 0x80000, swept=True),
                                              m68000_boards.CodeRegion('shared', REGION_SHARED, RAM, base=0x0c0000, dense=False),
                                              m68000_boards.CodeRegion('ram', REGION_RAM, RAM, base=0x1f0000, dense=False)), native=native)
    return tuple(board_cpu(index) for index in range(3)), (z80_boards.BoardZ80(0, swept=((0, 0xf000),), ram=((0xf800, 0x10000),)),)


def write_project(project: Path, images: dict[str, bytes], observed: dict | None = None) -> dict:
    """The sources of one set's board, with the native steps of its processors. `observed`: {'main', 'sub', 'sub2', 'z80'} as the program reports them."""
    project = Path(project)
    project.mkdir(parents=True, exist_ok=True)
    observed = observed or {}
    main, sound = cpus()
    geolith, ymfm = sources()
    for name in NATIVE_FILES:
        target = project / name
        target.parent.mkdir(parents=True, exist_ok=True)
        write_if_changed(target, (ASSETS / 'native' / name).read_bytes())
    ym_opm.stage(project, ymfm)
    m68000_boards.stage(project, main)
    rows = {cpu.index: m68000_boards.observed_rows(cpu, observed[name]) if observed.get(name) else {} for cpu, name in zip(main, PROCESSORS)}
    analyses = m68000_boards.generate(project, main, {index: {'rom': images[name]} for index, name in enumerate(PROGRAMS)}, rows)
    z80_boards.stage(project, sound, geolith)
    return {**{name: analyses[index] for index, name in enumerate(PROCESSORS)},
            'z80': z80_boards.generate(project, sound[0], geolith, images['soundcpu'], observed.get('z80'))}


def cmake() -> str:
    """The library `yboard`, for the reference program and the game."""
    main, sound = cpus()
    return (m68000_boards.cmake(main) + z80_boards.cmake(sound) + '''add_library(yboard STATIC yboard_machine.c cps1_opm.cpp segapcm/segapcm.c
  sega_arcade/sega_math.c sega_arcade/sega_io_5296.c sega_arcade/sega_ysprite.c sega_arcade/sega16_video.c ymfm/ymfm_opm.cpp)
target_include_directories(yboard PUBLIC ${CMAKE_CURRENT_SOURCE_DIR} PRIVATE segapcm sega_arcade ymfm)
target_link_libraries(yboard PUBLIC m68000_cpu0 m68000_cpu1 m68000_cpu2 m68000_sched z80_cpu0)
''')


# ---------------------------------------------------------------- the shared arcade player

# The throttles whose LOW value is the fast one, by MAME's input block: read from pictures of the running game (docs/SEGA_YBOARD.md). MAME's description says nothing of it.
FAST_IS_LOW = frozenset(('gforce2',))

# Where a game shows the values 0 and 255 of its guns, read from its own marker at fourteen places (docs/SEGA_YBOARD.md): the place aimed at is then the place hit.
AIM = {'rchase': (((10, 307), (40, 210)),)}


# MAME's PORT_NAME of the buttons that keep their place, by (port, mask): the window says each change (arcade_game.toggle_notices). Power Drift's lever,
# segaybd.cpp:1337 « Gear Shift », IP_ACTIVE_HIGH: moved from its power-on place it is the high gear, read from pictures (about 212 km/h at the first bend against
# about 165). The catalogue keeps no name (tools/mame_driver_parse.toggles, shared with other boards).
TOGGLE_NAMES = {('GENERAL', 0x20): 'Gear Shift'}


def controls(game: dict) -> dict:
    """The set's controls for the player; a throttle pushed up flies faster on every cabinet and comes back to the middle speed, and Power Drift's gear lever
    keeps its place and says its gear."""
    toggles = [(port, mask, TOGGLE_NAMES[port, mask]) if (port, mask) in TOGGLE_NAMES else (port, mask) for port, mask in game['toggles']]
    found = {**sega_cabinets.controls(game), 'toggles': toggles}
    if game['input'] in FAST_IS_LOW:
        found['analogs'] = [(*row[:3], 1 - row[3], *row[4:]) if row[0] == 'ARCADE_SPRING' else row for row in found['analogs']]
    return found


def board_region(game: dict) -> bytes:
    """What yboard_board.c reads of the set: the guns, the analogue inputs a control moves, the resting value of the seven, the guns' values."""
    described = controls(game)
    return bytes((described['guns'], sum(1 << row[2] for row in described['analogs']))) + resting_channels(game) + sega_cabinets.aim(*AIM.get(game['input'], ()))


def prepare(project: Path, found, game: dict, observations: dict) -> Build:
    """The board's sources for `arcade_conversion`: the library `board`, and what the game carries."""
    images = regions(found)
    analysis = write_project(project, images, observations)
    write_if_changed(project / 'yboard_board.c', (ASSETS / 'native/yboard_board.c').read_bytes())
    geolith, _ = sources()
    return Build(analysis, cmake() + 'add_library(board STATIC yboard_board.c)\ntarget_include_directories(board PRIVATE .)\ntarget_link_libraries(board PUBLIC yboard)\n',
                 {**images, 'board': board_region(game)},
                 tuple(project / name for name in (*NATIVE_FILES, 'cps1_opm.cpp', 'yboard_board.c', 'm68000_board_cpu.c', 'm68000_board_sched.c', 'z80_board_cpu.c')),
                 (('m68k/readme.txt', (geolith / 'src/m68k/readme.txt').read_text(encoding='utf-8')),
                  ('z80.c', (geolith / 'src/z80/z80.c').read_text(encoding='utf-8').split('*/', 1)[0] + '*/')))


def revisions() -> dict:
    return {'mame_revision': yboard_catalogue.MAME_REVISION, 'cpu_cores_revision': GEOLITH_REV, 'ymfm_revision': ym_opm.REVISION,
            'native_cpu': 'three guarded 68000 (static sweep of each program ROM), in the exact order of their clocks, and a guarded Z80 at every byte of its program ROM'}


MACHINE = ArcadeMachine(
    system='yboard', label='Y Board', state_number=15, read_set=yboard.read_set, game=lambda found: yboard_catalogue.by_set()[found.set_name], refusal=convertible,
    cpus=lambda game: (CpuRow('main', '68000'), CpuRow('sub', '68000'), CpuRow('sub2', '68000'), CpuRow('sound', 'Z80')), prepare=prepare,
    merge=lambda known, new: board_places.merge(known, new, PROCESSORS),
    hints=lambda identity: arcade_hints.document('yboard', identity, (*PROCESSORS, 'z80')), ports=PORTS, dips=yboard_catalogue.dips,
    audio_model=lambda game: {'chips': ['YM2151 (ymfm)', 'SegaPCM (after MAME)'], 'rate': 62922, 'channels': 2, 'analogue_stage': "MAME's two gains, no filter"},
    video_model=lambda game: {'standard': 'arcade', 'visible_pixels': [320, 224], 'hz': 60.0, 'rotation': game.get('rotation', 0), 'display_aspect': '4:3'},
    board_text='Retro-Recomp Y Board model adapted from MAME (BSD-3-Clause)', revisions=revisions,
    routes=lambda *given: sega_cabinets.routes('yboard', *given), controls=controls)
