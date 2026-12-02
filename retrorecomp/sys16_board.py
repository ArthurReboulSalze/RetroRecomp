"""The System 16B board of one set: its ROM regions from the player's own archive, the project that compiles it, its reference program.

The 68000 comes from `m68000_boards`, the sound Z80 from `z80_boards`, the YM2151 from the CPS-1's ymfm text. This module names the parts of the
board and holds no processor text of its own. ROM data only goes to the private build folder.
"""
from __future__ import annotations

from pathlib import Path

from . import m68000_boards, sys16_catalogue, z80_boards
from .conversion_common import write_if_changed
from .cps1_board import assemble, member_bytes
from .cps1_build import YMFM_FILES, sources, ymfm_source
from .paths import ASSETS

# sys16b_machine.h, by the ROM board's name in the catalogue.
ROM_BOARDS = {'171-5358-small': 0, '171-5358': 1, '171-5521': 2, '171-5704': 3}
REGION_ROM, REGION_WORK = 1, 2                          # sys16b_machine.c
NATIVE_FILES = ('sys16b_machine.c', 'sys16b_machine.h', 'cps1_opm.cpp', 'cps1_opm.h', 'upd7759/upd7759.c', 'upd7759/upd7759.h',
                'sega_arcade/sega_315_5195.c', 'sega_arcade/sega_315_5195.h', 'sega_arcade/sega16_video.c', 'sega_arcade/sega16_video.h')
IMAGES = ('maincpu', 'soundcpu', 'tiles', 'sprites')


def convertible(game: dict) -> str:
    """Why this stage cannot convert the set, or nothing. The catalogue's own reasons come first."""
    if (reason := sys16_catalogue.unsupported_reason(game)):
        return reason
    if game['board'] not in ROM_BOARDS:
        return 'This set uses a board the converter does not model yet (the System 16A, or the maths chips of the 171-5797).'
    if game['mapper'] != 'none':
        return 'This set has an encrypted processor or a microcontroller, which the converter does not support yet.'
    if not game['init'].startswith('init_generic_'):
        return 'This set has controls or a start state of its own that the converter does not support yet.'
    return ''


def regions(found) -> dict[str, bytes]:
    """The four images of a set (sys16.read_set), read again from the player's archive and checked again."""
    game = sys16_catalogue.by_set()[found.set_name]
    built = assemble(game, member_bytes(found))
    return {name: bytes(built[name]) for name in IMAGES}


def cpus(images: dict[str, bytes]) -> tuple[tuple, tuple]:
    """(68000, Z80) as the two shared modules want them. The 68000's ROM is swept whole; its work RAM and the Z80's sample banks follow what a run saw."""
    regions_68k = (m68000_boards.CodeRegion('rom', REGION_ROM, len(images['maincpu']), swept=True),
                   m68000_boards.CodeRegion('work', REGION_WORK, 0x4000, base=0xffc000, dense=False))
    sound = len(images['soundcpu'])
    return ((m68000_boards.BoardCpu(0, regions_68k),),
            (z80_boards.BoardZ80(0, swept=((0, 0x8000),), observed=((0x10000, sound),) if sound > 0x10000 else (), ram=((0xf800, 0x10000),)),))


def write_project(project: Path, images: dict[str, bytes], observed: dict | None = None) -> dict:
    """The sources of one set's board, with the native steps of both processors. `observed`: {'m68k': ..., 'z80': ...} as the program reports them."""
    project = Path(project)
    project.mkdir(parents=True, exist_ok=True)
    observed = observed or {}
    main, sound = cpus(images)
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
    rows = m68000_boards.observed_rows(main[0], observed['m68k']) if observed.get('m68k') else {}
    analysis = {'m68k': m68000_boards.generate(project, main, {0: {'rom': images['maincpu']}}, {0: rows})[0]}
    z80_boards.stage(project, sound, geolith)
    analysis['z80'] = z80_boards.generate(project, sound[0], geolith, images['soundcpu'], observed.get('z80'))
    return analysis


def cmake(images: dict[str, bytes]) -> str:
    """The library `sys16b`, for the reference program and the game."""
    main, sound = cpus(images)
    return (m68000_boards.cmake(main) + z80_boards.cmake(sound) + '''add_library(sys16b STATIC sys16b_machine.c cps1_opm.cpp upd7759/upd7759.c
  sega_arcade/sega_315_5195.c sega_arcade/sega16_video.c ymfm/ymfm_opm.cpp)
target_include_directories(sys16b PUBLIC ${CMAKE_CURRENT_SOURCE_DIR} PRIVATE upd7759 sega_arcade ymfm)
target_link_libraries(sys16b PUBLIC m68000_cpu0 m68000_sched z80_cpu0)
''')
