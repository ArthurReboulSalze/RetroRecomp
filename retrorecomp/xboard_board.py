"""The X Board of one set: its ROM regions from the player's own archive, the project that compiles it, what the board needs to know of the set.

The two 68000 come from `m68000_boards`, the sound Z80 from `z80_boards`, the YM2151 from the CPS-1's ymfm text. This module names the parts of the
board and holds no processor text of its own. ROM data only goes to the private build folder.
"""
from __future__ import annotations

from pathlib import Path

from . import arcade_hints, arcade_regions, board_places, m68000_boards, sega_cabinets, sega_decrypt, xboard, xboard_catalogue, ym_opm, z80_boards
from .arcade_machine import ArcadeMachine, Build, CpuRow
from .conversion_common import write_if_changed
from .neogeo_build import GEOLITH_REV, pinned_dependency
from .paths import ASSETS

REGION_ROM, REGION_RAM_A, REGION_RAM_B, REGION_IMAGE = 1, 2, 3, 4        # xboard_machine.c
RAM, PROGRAM = 0x4000, 0x80000
PORTS = ('IO0PORTA', 'IO0PORTB', 'IO1PORTA', 'IO1PORTB', 'IO1PORTC', 'IO1PORTD')      # xboard_board.c
NATIVE_FILES = ('xboard_machine.c', 'xboard_machine.h', 'segapcm/segapcm.c', 'segapcm/segapcm.h',
                'sega_arcade/sega_math.c', 'sega_arcade/sega_math.h', 'sega_arcade/sega_road.c', 'sega_arcade/sega_road.h',
                'sega_arcade/sega_xsprite.c', 'sega_arcade/sega_xsprite.h', 'sega_arcade/sega16_video.c', 'sega_arcade/sega16_video.h',
                'sega_arcade/sega_encrypted_68000.h')
IMAGES = ('maincpu', 'subcpu', 'soundcpu', 'gfx1', 'sprites', 'segaic16road', 'pcm')


def convertible(game: dict) -> str:
    """Why this stage cannot convert the set, or nothing. The catalogue's own reasons come first."""
    if (reason := xboard_catalogue.unsupported_reason(game)):
        return reason
    if game['cabinet'] == 'lastsurv':
        return 'This set has multiplexed controls and a knob that the converter does not support yet.'
    return ''


def settings(game: dict) -> dict:
    """What the board needs to know of the set (xboard_config), from MAME's start-up functions."""
    return {'road_behind': int(game['setup'] == 'aburner2'), 'level_6_is_4': int(game['setup'] == 'gprider'),
            'motor_port': 1 if game['machine'] == 'sega_aburner2' else 2 if game['cabinet'] == 'smgp' else 0, 'adc_reverse': 0b1010 if game['setup'] == 'loffire' else 0}


def resting_ports(game: dict) -> bytes:
    """The fourteen bytes of xboard_inputs with nothing touched and MAME's switches: the ports, the two switches, the eight analogue channels."""
    return bytes(game['inputs'][name]['default'] for name in PORTS) + resting_channels(game)


def resting_channels(game: dict) -> bytes:
    channels = {control['channel']: sega_cabinets.rest(control) for control in game['analogue']}
    return bytes(channels.get(number, 0x10) for number in range(8))      # 10h: MAME's value of a channel nothing is wired to


def regions(found) -> dict[str, bytes]:
    """The images of a set (xboard.read_set), read again from the player's archive and checked again. An encrypted main 68000 adds what it executes:
    `opcodes` (one image a state) and `states`, their table. The key stays in the player's archive."""
    game = xboard_catalogue.by_set()[found.set_name]
    built = arcade_regions.assemble(game, arcade_regions.members(found, 'X Board'), 'X Board')
    images = {name: built[name] for name in IMAGES}
    for name in ('maincpu', 'subcpu'):              # some sets declare a region twice as large, whose second half is empty
        if any(images[name][PROGRAM:]):
            raise ValueError(f'X Board set {game["set"]}: its {name} is larger than the board reads.')
        images[name] = images[name][:PROGRAM]
    if game['mapper'] == 'fd1094':
        states = sega_decrypt.fd1094(images['maincpu'], built['maincpu:key'], f'X Board set {game["set"]}')
        images.update(opcodes=b''.join(states.images), states=states.table)
    if game['cabinet'] == 'smgp':
        images.update(soundcpu2=built['soundcpu2'], pcm2=built['pcm2'])
    return images


def sources() -> tuple[Path, Path]:
    """The pinned checkouts the project reads: the processors' cores and ymfm."""
    return (pinned_dependency('geolith-libretro', 'https://github.com/libretro/geolith-libretro.git', GEOLITH_REV),
            pinned_dependency('ymfm', ym_opm.REPOSITORY, ym_opm.REVISION))


def cpus(images: dict[str, bytes], *, native: bool = True) -> tuple[tuple, tuple]:
    """(the main and the sub 68000, the Z80 or the two) as the two shared modules want them. Each ROM is swept whole, once for each image an encrypted one
    executes; the RAMs follow what a run saw."""
    count = len(images.get('opcodes', b'')) // PROGRAM

    def board_cpu(index: int, first: int) -> m68000_boards.BoardCpu:
        more = tuple(m68000_boards.CodeRegion(f'rom{n}', REGION_IMAGE + n - 1, PROGRAM, swept=True) for n in range(1, 0 if index else count))
        return m68000_boards.BoardCpu(index, (m68000_boards.CodeRegion('rom', REGION_ROM, 0x80000, swept=True),
                                              m68000_boards.CodeRegion('ram_a', REGION_RAM_A, RAM, base=first, dense=False),
                                              m68000_boards.CodeRegion('ram_b', REGION_RAM_B, RAM, base=first + 0x20000, dense=False), *more), native=native,
                                      encrypted=not index and bool(count))
    return (board_cpu(0, 0x80000), board_cpu(1, 0x80000)), tuple(z80_boards.BoardZ80(index, swept=((0, 0xf000),), ram=((0xf800, 0x10000),)) for index in range(1 + ('soundcpu2' in images)))


def write_project(project: Path, images: dict[str, bytes], observed: dict | None = None) -> dict:
    """The sources of one set's board, with the native steps of its processors. `observed`: {'main', 'sub', 'z80'} as the program reports them."""
    project = Path(project)
    project.mkdir(parents=True, exist_ok=True)
    observed = observed or {}
    main, sound = cpus(images)
    geolith, ymfm = sources()
    for name in NATIVE_FILES:
        target = project / name
        target.parent.mkdir(parents=True, exist_ok=True)
        write_if_changed(target, (ASSETS / 'native' / name).read_bytes())
    ym_opm.stage(project, ymfm)
    m68000_boards.stage(project, main)
    rows = {cpu.index: m68000_boards.observed_rows(cpu, observed[name]) if observed.get(name) else {} for cpu, name in zip(main, ('main', 'sub'))}
    programs = {f'rom{n or ""}': images['opcodes'][n * PROGRAM:(n + 1) * PROGRAM] for n in range(len(images['opcodes']) // PROGRAM)} if 'opcodes' in images else {'rom': images['maincpu']}
    analyses = m68000_boards.generate(project, main, {0: programs, 1: {'rom': images['subcpu']}}, rows)
    z80_boards.stage(project, sound, geolith)
    return {'main': analyses[0], 'sub': analyses[1],
            **{name: z80_boards.generate(project, cpu, geolith, images[rom], observed.get(name)) for cpu, name, rom in zip(sound, ('z80', 'z80_2'), ('soundcpu', 'soundcpu2'))}}


def cmake(images: dict[str, bytes]) -> str:
    """The library `xboard`, for the reference program and the game."""
    main, sound = cpus(images)
    second = len(sound) > 1
    return (m68000_boards.cmake(main) + z80_boards.cmake(sound) + '''add_library(xboard STATIC xboard_machine.c cps1_opm.cpp segapcm/segapcm.c
  sega_arcade/sega_math.c sega_arcade/sega_road.c sega_arcade/sega_xsprite.c sega_arcade/sega16_video.c ymfm/ymfm_opm.cpp)
target_include_directories(xboard PUBLIC ${CMAKE_CURRENT_SOURCE_DIR} PRIVATE segapcm sega_arcade ymfm)
target_link_libraries(xboard PUBLIC m68000_cpu0 m68000_cpu1 m68000_sched z80_cpu0)
''' + ('target_link_libraries(xboard PUBLIC z80_cpu1)\ntarget_compile_definitions(xboard PUBLIC XBOARD_SOUND2)\n' if second else ''))


# ---------------------------------------------------------------- the shared arcade player

def gun_setting() -> str:
    """What Line of Fire asks at its first start, its memory being blank: each gun in turn at the two flashing points, top left then bottom right, then both missile buttons."""
    rows, low, high = ['0 000 000 g0=8,8 g1=8,8'], 'g0=8,8 g1=8,8', 'g0=312,216 g1=312,216'
    for start, pads in ((300, '001 000'), (600, '000 001')):
        for at, aim in ((start, low), (start + 100, low), (start + 200, high)):
            rows += [f'{at - 40} 000 000 {aim}', f'{at} {pads} {aim}', f'{at + 6} 000 000 {aim}']
    return '\n'.join((*rows, '900 002 002', '912 000 000'))


def routes(game: dict, identity: str, level: str, frames: int) -> list[tuple[str, int, str]]:
    """A cabinet with guns is set first; its Start is the trigger, which a route pulls all the time."""
    guns = any(control['kind'] == 'lightgun_x' for control in game['analogue'])
    return sega_cabinets.routes('xboard', game, identity, level, frames, **({'late': 1000, 'first': gun_setting()} if guns else {}))


def board_region(game: dict) -> bytes:
    """What xboard_board.c reads of the set: its settings, the guns, the channels a control moves, the resting value of the eight channels, the guns' values."""
    board, described = settings(game), sega_cabinets.controls(game)
    moved = sum(1 << row[2] for row in described['analogs'])
    return bytes((board['road_behind'], board['level_6_is_4'], board['motor_port'], board['adc_reverse'], described['guns'], moved)) + resting_channels(game) + sega_cabinets.aim()


def prepare(project: Path, found, game: dict, observations: dict) -> Build:
    """The board's sources for `arcade_conversion`: the library `board`, and what the game carries."""
    images = regions(found)
    analysis = write_project(project, images, observations)
    write_if_changed(project / 'xboard_board.c', (ASSETS / 'native/xboard_board.c').read_bytes())
    geolith, _ = sources()
    return Build(analysis, cmake(images) + 'add_library(board STATIC xboard_board.c)\ntarget_include_directories(board PRIVATE .)\ntarget_link_libraries(board PUBLIC xboard)\n',
                 {**{name: data for name, data in images.items() if name != 'states'}, 'board': board_region(game) + images.get('states', b'')},
                 tuple(project / name for name in (*NATIVE_FILES, 'cps1_opm.cpp', 'xboard_board.c', 'm68000_board_cpu.c', 'm68000_board_sched.c', 'z80_board_cpu.c')),
                 (('m68k/readme.txt', (geolith / 'src/m68k/readme.txt').read_text(encoding='utf-8')),
                  ('z80.c', (geolith / 'src/z80/z80.c').read_text(encoding='utf-8').split('*/', 1)[0] + '*/')))


def revisions() -> dict:
    return {'mame_revision': xboard_catalogue.MAME_REVISION, 'cpu_cores_revision': GEOLITH_REV, 'ymfm_revision': ym_opm.REVISION,
            'native_cpu': 'two guarded 68000 (static sweep of each program ROM, of every decrypted image of an encrypted one), in the exact order of their clocks, and a guarded Z80 at every byte of its program ROM'}


MACHINE = ArcadeMachine(
    system='xboard', label='X Board', state_number=11, read_set=xboard.read_set, game=lambda found: xboard_catalogue.by_set()[found.set_name], refusal=convertible,
    cpus=lambda game: (CpuRow('main', '68000'), CpuRow('sub', '68000'), CpuRow('sound', 'Z80'), *((CpuRow('sound2', 'Z80'),) if game['cabinet'] == 'smgp' else ())), prepare=prepare, merge=lambda known, new: board_places.merge(known, new, ('main', 'sub'), ('z80', 'z80_2') if 'z80_2' in new else ('z80',)),
    hints=lambda identity: arcade_hints.document('xboard', identity, ('main', 'sub', 'z80', 'z80_2')), ports=PORTS, dips=xboard_catalogue.dips,
    audio_model=lambda game: {'chips': ['YM2151 (ymfm)', 'SegaPCM (after MAME)'], 'rate': 62500, 'channels': 2, 'analogue_stage': "MAME's two gains, no filter"},
    video_model=lambda game: {'standard': 'arcade', 'visible_pixels': [320, 224], 'hz': 12500000 / (800 * 262), 'rotation': game.get('rotation', 0), 'display_aspect': '4:3'},
    board_text='Retro-Recomp X Board model adapted from MAME (BSD-3-Clause)', revisions=revisions, routes=routes, controls=sega_cabinets.controls,
    # D49: Line of Fire stops on its gun adjustment with a blank memory, and leaving it takes both guns: the window plays it unseen on a first start.
    gun_setting=lambda game: gun_setting().split('\n') if game['setup'] == 'loffire' else None)
