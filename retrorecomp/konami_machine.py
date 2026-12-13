"""The Konami 68000 boards on the shared arcade player and conversion loop (docs/ARCADE_PLAYER.md): one `ArcadeMachine`.

The 68000 comes from `m68000_boards`, the sound Z80 from `z80_boards`, the YM2151 from `ym_opm`; the board model is native/konami_machine. ROM data only goes to
the private build folder.
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from . import arcade_hints, board_places, konami_board, konami_catalogue, konami_routes, konami_sets, m68000_boards, ym_opm, z80_boards
from .arcade_machine import ArcadeMachine, Build, CpuRow
from .conversion_common import write_if_changed
from .core import ConversionError
from .neogeo_build import GEOLITH_REV, pinned_dependency
from .paths import ASSETS

# The board types the model has (konami_board.c, board_types); the others of the catalogue wait for theirs.
# (bytes of program, work RAMs, end of the Z80's ROM, the Z80's RAM, visible columns). The sound ROMs of X-Men and Run and Gun are banked: their offsets go on
# after the fixed part.
BOARDS = {name: {'program': program, 'work': work, 'z80_rom': z80_rom, 'z80_ram': z80_ram, 'width': width} for name, program, work, z80_rom, z80_ram, width in (
    ('mia', 0x40000, (0x040000, 0x060000), 0x8000, 0x8000, 304), ('tmnt', 0x60000, (0x060000,), 0x8000, 0x8000, 320),
    ('punkshot', 0x40000, (0x080000,), 0x8000, 0xf000, 288), ('thndrx2', 0x40000, (0x100000,), 0xf000, 0xf000, 288),
    ('lgtnfght', 0x40000, (0x090000,), 0x8000, 0x8000, 320), ('blswhstl', 0x80000, (0x204000,), 0xf000, 0xf000, 320),
    ('ssriders', 0xc0000, (0x104000,), 0xf000, 0xf000, 288), ('tmnt2', 0x100000, (0x104000,), 0xf000, 0xf000, 304),
    ('xmen', 0x100000, (0x110000,), 0x8000, 0xc000, 304), ('rng', 0x300000, (0x380000,), 0x8000, 0xc000, 416))}
WORK_BYTES = {'rng': 0x20000}                          # of each block of work RAM; the others: 16 KiB
# the sound ROM's offsets the Z80's bank reaches: Run and Gun's bank 0 starts at 0x10000 (konami_board.c, z80_bank_base)
BANKED = {'xmen': (0x8000, 0x20000), 'rng': (0x10000, 0x30000)}
# the routes' first coin: 600, but the self-tests of X-Men and of Run and Gun take no coin before (Run and Gun's version screen ends near frame 1,300)
COIN_FRAME = {'xmen': 1100, 'rng': 1400}
REGION_ROM, REGION_WORK = 1, 2                          # konami_board.c: the ROM, then each block of work RAM
PORTS = ('COINS', 'P1', 'P2', 'P3', 'P4', 'DSW1', 'DSW2', 'DSW3', 'EEPROM', 'DSW1_DSW2', 'COINS_DSW3', 'P1_P2', 'P3_P4', 'P1_COINS', 'P2_EEPROM')   # konami_board.h
XMEN_PORTS = ('P1_P3', 'P2_P4', 'EEPROM')              # a table of its own: the player holds 16 ports
RNG_PORTS = ('SYSTEM', 'DSW', 'P1', 'P2', 'P3', 'P4')
NATIVE_FILES = (*(f'konami_machine/{name}' for name in (
    'konami_board.c', 'konami_board2.c', 'konami_board3.c', 'konami_board4.c', 'konami_board.h', 'konami_internal.h', 'konami_volumes.h', 'konami_walk.h', 'konami_zoom.h', 'konami_arcade.c', 'er5911.c', 'er5911.h', 'k007232.c', 'k007232.h',
    'k051960.c', 'k051960.h', 'k052109.c', 'k052109.h', 'k053245.c', 'k053245.h', 'k053247.c', 'k053247.h', 'k053260.c', 'k053260.h', 'k054000.c', 'k054000.h',
    'k054539.c', 'k054539.h', 'sprite_cell.h')),
                'upd7759/upd7759.c', 'upd7759/upd7759.h')


def refusal(game: dict) -> str:
    """Why this stage cannot convert the set, or nothing. The catalogue's own reasons come first."""
    if (reason := konami_catalogue.unsupported_reason(game)):
        return reason
    return '' if game['board'] in BOARDS else f'This set uses the « {game["board"]} » board, which the converter does not model yet.'


def processors(game: dict, program: bytes) -> tuple[tuple, tuple]:
    """(68000, Z80) as the two shared modules want them. The ROMs are swept whole; the work RAMs follow what a run saw."""
    board, banked = BOARDS[game['board']], BANKED.get(game['board'])
    work = tuple(m68000_boards.CodeRegion(f'work{n}', REGION_WORK + n, WORK_BYTES.get(game['board'], 0x4000), base=base, dense=False)
                 for n, base in enumerate(board['work']))
    return ((m68000_boards.BoardCpu(0, (m68000_boards.CodeRegion('rom', REGION_ROM, len(program), swept=True), *work)),),
            (z80_boards.BoardZ80(0, swept=((0, board['z80_rom']),), observed=(banked,) if banked else (),
                                 ram=((board['z80_ram'], board['z80_ram'] + (0x2000 if banked else 0x800)),)),))


def prepare(project: Path, found, game: dict, observations: dict) -> Build:
    """The board's sources for `arcade_conversion`: the library `board`, and what the game carries."""
    project = Path(project)
    images = konami_board.chip_regions(game, konami_board.assemble(game, konami_board.member_bytes(found)))
    images['maincpu'] = images['maincpu'][:BOARDS[game['board']]['program']]
    if eeprom := konami_board.eeprom_bytes(found):
        images['eeprom'] = eeprom
    elif (wanted := konami_catalogue.eeprom_file(game)):        # every one of these games stops on its memory test with a blank chip
        raise ConversionError(f'This archive lacks {wanted["name"]}, the starting contents of the EEPROM on this board: without it the game stops at its memory test. '
                              'Recent MAME and FBNeo romsets have it.')
    main, sound = processors(game, images['maincpu'])
    geolith = pinned_dependency('geolith-libretro', 'https://github.com/libretro/geolith-libretro.git', GEOLITH_REV)
    for name in NATIVE_FILES:
        target = project / name
        target.parent.mkdir(parents=True, exist_ok=True)
        write_if_changed(target, (ASSETS / 'native' / name).read_bytes())
    ym_opm.stage(project, pinned_dependency('ymfm', ym_opm.REPOSITORY, ym_opm.REVISION))
    m68000_boards.stage(project, main)
    rows = m68000_boards.observed_rows(main[0], observations['m68k']) if observations.get('m68k') else {}
    analysis = {'m68k': m68000_boards.generate(project, main, {0: {'rom': images['maincpu']}}, {0: rows})[0]}
    z80_boards.stage(project, sound, geolith)
    analysis['z80'] = z80_boards.generate(project, sound[0], geolith, images['audiocpu'], observations.get('z80'))
    sources = [name for name in NATIVE_FILES if name.endswith('.c')]
    cmake = m68000_boards.cmake(main) + z80_boards.cmake(sound) + f'''add_library(board STATIC {' '.join(sources)} cps1_opm.cpp ymfm/ymfm_opm.cpp)
target_include_directories(board PRIVATE . konami_machine upd7759 ymfm)
target_link_libraries(board PUBLIC m68000_cpu0 m68000_sched z80_cpu0)
'''
    return Build(analysis, cmake, {**images, 'board': konami_board.descriptor(game).encode('ascii')},
                 tuple(project / name for name in (*NATIVE_FILES, 'cps1_opm.cpp', 'm68000_board_cpu.c', 'm68000_board_sched.c', 'z80_board_cpu.c')),
                 (('m68k/readme.txt', (geolith / 'src/m68k/readme.txt').read_text(encoding='utf-8')),
                  ('z80.c', (geolith / 'src/z80/z80.c').read_text(encoding='utf-8').split('*/', 1)[0] + '*/')))


def routes(game: dict, identity: str, level: str, frames: int) -> list[tuple[str, int, str]]:
    return konami_routes.routes(game, identity, level, frames, COIN_FRAME.get(game['board'], 600))


def revisions() -> dict:
    return {'mame_revision': konami_catalogue.MAME_REVISION, 'cpu_cores_revision': GEOLITH_REV, 'ymfm_revision': ym_opm.REVISION,
            'native_cpu': 'guarded 68000 (static sweep of the program ROM) and guarded Z80 at every byte of its program ROM'}


def audio_model(game: dict) -> dict:
    if game['board'] == 'rng':
        return {'chips': ['two K054539 (after MAME), the music one at 0.6, its timer driving the Z80\'s NMI', 'K054321 (after MAME)'], 'rate': 48000,
                'channels': 2, 'analogue_stage': 'none: four times MAME\'s gains (a chosen level), no filter'}
    if game['board'] == 'xmen':
        return {'chips': ['YM2151 (ymfm)', 'K054539 (after MAME), straight lines between its 48,000 samples a second', 'K054321 (after MAME)'], 'rate': 4000000 / 64,
                'channels': 2, 'analogue_stage': 'none: MAME\'s gains, no filter'}
    chips = ['YM2151 (ymfm)', 'K007232 (after MAME)' if game['board'] in ('mia', 'tmnt') else 'K053260 (after MAME)']
    if game['board'] == 'tmnt':
        chips += ['uPD7759 (after MAME)', 'title music ROM and YM3014']
    return {'chips': chips, 'rate': 3579545 / 64, 'channels': 2, 'analogue_stage': 'none: MAME\'s gains, no filter'}


MACHINE = ArcadeMachine(
    system='konami', label='Konami 68000', state_number=9, read_set=konami_sets.read_set, game=lambda found: konami_catalogue.by_set()[found.set_name],
    refusal=refusal, cpus=lambda game: (CpuRow('main', '68000'), CpuRow('sound', 'Z80')), prepare=prepare,
    merge=lambda known, new: board_places.merge(known, new, ('m68k',)), hints=lambda identity: arcade_hints.document('konami', identity, ('m68k', 'z80')), ports=PORTS,
    dips=lambda game: game['switches'], audio_model=audio_model,
    video_model=lambda game: {'standard': 'arcade', 'visible_pixels': [BOARDS[game['board']]['width'], 224], 'hz': 6000000 / 101376,
                              'rotation': game['rotation'], 'display_aspect': '4:3'},
    board_text='Retro-Recomp Konami 68000 board adapted from MAME (BSD-3-Clause)', revisions=revisions, routes=routes,
    controls=lambda game: {'start_is_button1': not konami_routes.has_start(game)})
XMEN = replace(MACHINE, ports=XMEN_PORTS)
# Run and Gun's switches as the player sees them: not « Monitors » (one window here: at 2 the board shows two pictures in turn), nor the bits MAME names for its own developers.
RNG = replace(MACHINE, ports=RNG_PORTS, dips=lambda game: [row for row in game['switches'] if row['name'] != 'Monitors' and not row['name'].endswith(('(Unknown)', '(DEBUG)'))])


def machine_for(path: Path) -> ArcadeMachine:
    """The declaration of a romset's kind of board: they differ by the ports the player keeps."""
    found = konami_sets.identify_set(Path(path))
    return {'xmen': XMEN, 'rng': RNG}.get(found['board'], MACHINE)
