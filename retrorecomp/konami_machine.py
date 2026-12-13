"""The Konami 68000 boards on the shared arcade player and conversion loop (docs/ARCADE_PLAYER.md): one `ArcadeMachine`.

The 68000 comes from `m68000_boards`, the sound Z80 from `z80_boards`, the YM2151 from `ym_opm`; the board model is native/konami_machine. A game is built with the
trunk below and the files of its board's family (`konami_unit`), never with another family's. ROM data only goes to the private build folder.
"""
from __future__ import annotations

from functools import lru_cache
from importlib import import_module
from pathlib import Path

from . import arcade_hints, board_places, konami_board, konami_catalogue, konami_routes, konami_sets, m68000_boards, ym_opm, z80_boards
from .arcade_machine import ArcadeMachine, Build, CpuRow
from .conversion_common import write_if_changed
from .core import ConversionError
from .konami_unit import Unit
from .neogeo_build import GEOLITH_REV, pinned_dependency
from .paths import ASSETS
from .stamp_units import UNITS

REGION_ROM, REGION_WORK = 1, 2                          # konami_board.c: the ROM, then each block of work RAM
TRUNK = (*(f'konami_machine/{name}' for name in ('konami_board.c', 'konami_board.h', 'konami_internal.h', 'konami_walk.h', 'konami_arcade.c', 'k007232.h', 'sprite_cell.h')),)


@lru_cache(maxsize=None)
def unit(name: str) -> Unit:
    """The declaration of a stamp unit: the module `konami_<name>`, found by its name so that no module of the trunk knows the families."""
    return import_module(f'.konami_{name}', __package__).UNIT


def unit_of(board: str) -> Unit | None:
    """The family that models a board, or nothing: the units name more boards than are modelled, so that their sets are refused with the catalogue's reason."""
    name = UNITS['konami'][1].get(board)
    return found if name and board in (found := unit(name)).boards else None


def native_files(of: Unit) -> tuple[str, ...]:
    return (*TRUNK, *of.native)


def unit_files(name: str) -> list[str]:
    """The native files the build of a unit stages, as the stamps name them (stamp_units.BUILDS)."""
    return ['native/' + path for path in native_files(unit(name))]


def refusal(game: dict) -> str:
    """Why this stage cannot convert the set, or nothing. The catalogue's own reasons come first."""
    if (reason := konami_catalogue.unsupported_reason(game)):
        return reason
    return '' if unit_of(game['board']) else f'This set uses the « {game["board"]} » board, which the converter does not model yet.'


def processors(game: dict, program: bytes) -> tuple[tuple, tuple]:
    """(68000, Z80) as the two shared modules want them. The ROMs are swept whole; the work RAMs follow what a run saw."""
    board = unit_of(game['board']).boards[game['board']]
    work = tuple(m68000_boards.CodeRegion(f'work{n}', REGION_WORK + n, board.work_bytes, base=base, dense=False) for n, base in enumerate(board.work))
    return ((m68000_boards.BoardCpu(0, (m68000_boards.CodeRegion('rom', REGION_ROM, len(program), swept=True), *work)),),
            (z80_boards.BoardZ80(0, swept=((0, board.z80_rom),), observed=(board.banked,) if board.banked else (), ram=((board.z80_ram, board.z80_ram + board.z80_ram_bytes),)),))


def prepare(project: Path, found, game: dict, observations: dict) -> Build:
    """The board's sources for `arcade_conversion`: the library `board`, and what the game carries."""
    project, family = Path(project), unit_of(game['board'])
    images = konami_board.chip_regions(game, konami_board.assemble(game, konami_board.member_bytes(found)), family)
    images['maincpu'] = images['maincpu'][:family.boards[game['board']].program]
    if eeprom := konami_board.eeprom_bytes(found):
        images['eeprom'] = eeprom
    elif (wanted := konami_catalogue.eeprom_file(game)):        # every one of these games stops on its memory test with a blank chip
        raise ConversionError(f'This archive lacks {wanted["name"]}, the starting contents of the EEPROM on this board: without it the game stops at its memory test. '
                              'Recent MAME and FBNeo romsets have it.')
    main, sound = processors(game, images['maincpu'])
    geolith = pinned_dependency('geolith-libretro', 'https://github.com/libretro/geolith-libretro.git', GEOLITH_REV)
    files = native_files(family)
    for name in files:
        target = project / name
        target.parent.mkdir(parents=True, exist_ok=True)
        write_if_changed(target, (ASSETS / 'native' / name).read_bytes())
    ym_opm.stage(project, pinned_dependency('ymfm', ym_opm.REPOSITORY, ym_opm.REVISION))
    m68000_boards.stage(project, main)
    rows = m68000_boards.observed_rows(main[0], observations['m68k']) if observations.get('m68k') else {}
    analysis = {'m68k': m68000_boards.generate(project, main, {0: {'rom': images['maincpu']}}, {0: rows})[0]}
    z80_boards.stage(project, sound, geolith)
    analysis['z80'] = z80_boards.generate(project, sound[0], geolith, images['audiocpu'], observations.get('z80'))
    sources = [name for name in files if name.endswith('.c')]
    cmake = m68000_boards.cmake(main) + z80_boards.cmake(sound) + f'''add_library(board STATIC {' '.join(sources)} cps1_opm.cpp ymfm/ymfm_opm.cpp)
target_include_directories(board PRIVATE . konami_machine {' '.join(family.include)} ymfm)
target_link_libraries(board PUBLIC m68000_cpu0 m68000_sched z80_cpu0)
'''
    return Build(analysis, cmake, {**images, 'board': konami_board.descriptor(game).encode('ascii')},
                 tuple(project / name for name in (*files, 'cps1_opm.cpp', 'm68000_board_cpu.c', 'm68000_board_sched.c', 'z80_board_cpu.c')),
                 (('m68k/readme.txt', (geolith / 'src/m68k/readme.txt').read_text(encoding='utf-8')),
                  ('z80.c', (geolith / 'src/z80/z80.c').read_text(encoding='utf-8').split('*/', 1)[0] + '*/'),
                  *((name, (ASSETS / name).read_text(encoding='utf-8')) for name in family.notices)))


def routes(game: dict, identity: str, level: str, frames: int) -> list[tuple[str, int, str]]:
    return konami_routes.routes(game, identity, level, frames, unit_of(game['board']).boards[game['board']].coin_frame)


def revisions() -> dict:
    return {'mame_revision': konami_catalogue.MAME_REVISION, 'cpu_cores_revision': GEOLITH_REV, 'ymfm_revision': ym_opm.REVISION,
            'native_cpu': 'guarded 68000 (static sweep of the program ROM) and guarded Z80 at every byte of its program ROM'}


@lru_cache(maxsize=None)
def machine(name: str) -> ArcadeMachine:
    """The declaration of one family's boards: they differ by the ports and the switches the player keeps, and by their sound."""
    of = unit(name)
    return ArcadeMachine(
        system='konami', label='Konami 68000', state_number=9, read_set=konami_sets.read_set, game=lambda found: konami_catalogue.by_set()[found.set_name],
        refusal=refusal, cpus=lambda game: (CpuRow('main', '68000'), CpuRow('sound', 'Z80')), prepare=prepare,
        merge=lambda known, new: board_places.merge(known, new, ('m68k',)), hints=lambda identity: arcade_hints.document('konami', identity, ('m68k', 'z80')), ports=of.ports,
        dips=of.dips, audio_model=of.audio_model,
        video_model=lambda game: {'standard': 'arcade', 'visible_pixels': [of.boards[game['board']].width, 224], 'hz': 6000000 / 101376,
                                  'rotation': game['rotation'], 'display_aspect': '4:3'},
        board_text='Retro-Recomp Konami 68000 board adapted from MAME (BSD-3-Clause)', revisions=revisions, routes=routes,
        controls=lambda game: {'start_is_button1': not konami_routes.has_start(game)})


def machine_for(path: Path) -> ArcadeMachine:
    """The declaration of a romset's family of boards; of a set no family has, the first one's, which refuses it with the catalogue's reason."""
    return machine(UNITS['konami'][1].get(konami_sets.identify_set(Path(path))['board'], 'base'))
