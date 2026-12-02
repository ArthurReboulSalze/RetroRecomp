"""The System 24 of one set: its ROM and disk regions from the player's own archive, the project that compiles it, what the board needs to know of the set.

The two 68000 come from `m68000_boards`, the YM2151 from the CPS-1's ymfm text. This module names the parts of the board and holds no processor text of its
own. ROM and disk data only go to the private build folder.
"""
from __future__ import annotations

from pathlib import Path

from . import arcade_regions, m68000_boards, sys24_catalogue, ym_opm
from .conversion_common import write_if_changed
from .neogeo_build import GEOLITH_REV, pinned_dependency
from .paths import ASSETS

REGION_ROM, REGION_RAM_MAIN, REGION_RAM_SUB, REGION_BOARD, REGION_IMAGE = 1, 2, 3, 4, 5          # sys24_machine.c
RAM = 0x40000
PORTS = ('P1', 'P2', 'P3', 'SERVICE', 'COINAGE', 'DSW')
NATIVE_FILES = ('sys24_machine.c', 'sys24_machine.h', 'sega_arcade/sega24_video.c', 'sega_arcade/sega24_video.h', 'sega_arcade/sega_io_5296.c', 'sega_arcade/sega_io_5296.h',
                'sega_arcade/sega_encrypted_68000.h')
HOTROD, DIALS, GOLF, MAHJONG = 1, 2, 4, 8
CABINETS = {'hotrod': HOTROD, 'dials': DIALS, 'golf': GOLF, 'mahjong': MAHJONG, 'rom': 0}


def convertible(game: dict) -> str:
    """Why this stage cannot convert the set, or nothing. The catalogue's own reasons come first."""
    if (reason := sys24_catalogue.unsupported_reason(game)):
        return reason
    if game['mapper'] != 'none':
        return 'This set has an encrypted processor that runs from RAM, which the converter does not support yet.'
    return ''


def cabinet(game: dict) -> int:
    return sum(CABINETS[name] for name in game['cabinet'].split())


def resting_ports(game: dict) -> bytes:
    """The twenty-seven bytes of sys24_inputs with nothing touched and MAME's switches."""
    ports = game['inputs']
    at_rest = lambda name, value: ports[name]['default'] if name in ports else value
    return (bytes(ports[name]['default'] for name in PORTS) + bytes(at_rest(f'MJ{n}', 0xff) for n in range(8)) + bytes(8) +
            bytes(at_rest(f'PEDAL{n}', 0) for n in range(1, 5)) + bytes([at_rest('PADDLE', 0)]))


def settings(game: dict) -> bytes:
    """What the machine reads of the set: the track's size (two bytes, low first), the cabinet, whether there is a latch, its table, whether the second
    68000 is encrypted."""
    setup = game['setup']
    return setup['track_bytes'].to_bytes(2, 'little') + bytes((cabinet(game), bool(setup['latch_table']), *(setup['latch_table'] or range(8)), game['mapper'] == 'fd1094'))


def regions(found) -> dict[str, bytes]:
    """The images of a set (sys24.read_set), read again from the player's archive and checked again."""
    game = sys24_catalogue.by_set()[found.set_name]
    built = arcade_regions.assemble(game, arcade_regions.members(found, 'System 24'), 'System 24')
    if any(built['maincpu'][RAM:]):
        raise ValueError(f'System 24 set {game["set"]}: its program is larger than the board reads.')
    images = {'maincpu': built['maincpu'][:RAM], 'settings': settings(game)}
    images.update({name: built[name] for name in ('romboard', 'floppy') if name in built})
    return images


def sources() -> tuple[Path, Path]:
    """The pinned checkouts the project reads: the 68000's reference core and ymfm."""
    return (pinned_dependency('geolith-libretro', 'https://github.com/libretro/geolith-libretro.git', GEOLITH_REV),
            pinned_dependency('ymfm', ym_opm.REPOSITORY, ym_opm.REVISION))


def cpus(images: dict[str, bytes], *, native: bool = True) -> tuple[m68000_boards.BoardCpu, ...]:
    """The two 68000. The program ROM is swept whole; the RAMs, where the games run, and the ROM board follow what a run saw."""
    def board_cpu(index: int) -> m68000_boards.BoardCpu:
        rows = [m68000_boards.CodeRegion('rom', REGION_ROM, RAM, base=0x100000 if index else 0, swept=True),
                m68000_boards.CodeRegion('ram_main', REGION_RAM_MAIN, RAM, base=0x080000), m68000_boards.CodeRegion('ram_sub', REGION_RAM_SUB, RAM, base=0 if index else 0xf00000)]
        if 'romboard' in images:
            rows.append(m68000_boards.CodeRegion('board', REGION_BOARD, 16 * RAM, base=0xb80000, dense=False))
        if index:
            rows += [m68000_boards.CodeRegion(f'image{n}', REGION_IMAGE + n, RAM) for n in range(len(images.get('opcodes', b'')) // RAM)]
        return m68000_boards.BoardCpu(index, tuple(rows), native=native, observed_limit=262144, encrypted=bool(index and images['settings'][12]))
    return board_cpu(0), board_cpu(1)


def write_project(project: Path, images: dict[str, bytes], observed: dict | None = None) -> dict:
    """The sources of one set's board, with the native steps of its processors. `observed`: {'main', 'sub'} as the program reports them."""
    project = Path(project)
    project.mkdir(parents=True, exist_ok=True)
    observed = observed or {}
    main = cpus(images)
    _, ymfm = sources()
    for name in NATIVE_FILES:
        target = project / name
        target.parent.mkdir(parents=True, exist_ok=True)
        write_if_changed(target, (ASSETS / 'native' / name).read_bytes())
    ym_opm.stage(project, ymfm)
    m68000_boards.stage(project, main)
    rows = {cpu.index: m68000_boards.observed_rows(cpu, observed[name]) if observed.get(name) else {} for cpu, name in zip(main, ('main', 'sub'))}
    analyses = m68000_boards.generate(project, main, {index: {'rom': images['maincpu']} for index in range(2)}, rows)
    return {'main': analyses[0], 'sub': analyses[1]}


def cmake(images: dict[str, bytes]) -> str:
    """The library `sys24`, for the reference program and the game."""
    return m68000_boards.cmake(cpus(images)) + '''add_library(sys24 STATIC sys24_machine.c cps1_opm.cpp sega_arcade/sega24_video.c sega_arcade/sega_io_5296.c ymfm/ymfm_opm.cpp)
target_include_directories(sys24 PUBLIC ${CMAKE_CURRENT_SOURCE_DIR} PRIVATE sega_arcade ymfm)
target_link_libraries(sys24 PUBLIC m68000_cpu0 m68000_cpu1 m68000_sched)
'''
