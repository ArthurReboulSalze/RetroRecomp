"""Konami's GX400 family of boards on the shared arcade player and conversion loop (docs/ARCADE_PLAYER.md): one `ArcadeMachine`.

The 68000 comes from `m68000_boards`, the sound Z80 from `z80_boards`, the YM2151 from `ym_opm`; the board model is native/gx400_machine. ROM data only goes
to the private build folder.
"""
from __future__ import annotations

from pathlib import Path

from . import arcade_regions, board_places, gx400, gx400_catalogue, m68000_boards, ym_opm, z80_boards
from .arcade_machine import ArcadeMachine, Build, CpuRow
from .conversion_common import write_if_changed
from .neogeo_build import GEOLITH_REV, pinned_dependency
from .paths import ASSETS

# The board types the model has (gx400_board.c, board_types), with the address of their work RAM; the others of the catalogue wait for theirs.
BOARDS = {'salamand': 0x080000, 'blkpnthr': 0x090000}
PROGRAM_BYTES, WORK_BYTES, SOUND_BYTES = 0x80000, 0x8000, 0x8000
REGION_ROM, REGION_WORK = 1, 2                          # gx400_board.c
PORTS = ('IN0', 'IN1', 'IN2', 'IN3', 'DSW0', 'DSW1', 'TEST', 'WHEEL', 'ACCEL')
IMAGES = ('maincpu', 'audiocpu', 'k007232', 'vlm')      # the catalogue's regions a game carries, when the set has them
NATIVE_FILES = (*(f'gx400_machine/{name}' for name in ('gx400_board.c', 'gx400_board.h', 'gx400_video.c', 'gx400_video.h', 'gx400_arcade.c',
                                                      'vlm5030.c', 'vlm5030.h', 'vlm5030_tables.h')),
                *(f'konami_machine/{name}' for name in ('k007232.c', 'k007232.h', 'konami_walk.h')))


def refusal(game: dict) -> str:
    """Why this stage cannot convert the set, or nothing. The catalogue's own reasons come first."""
    if (reason := gx400_catalogue.unsupported_reason(game)):
        return reason
    return '' if game['board'] in BOARDS else f'This set uses the « {game["board"]} » board, which the converter does not model yet.'


def descriptor(game: dict) -> str:
    """Plain key/value text read by the C runtime."""
    lines = ['gx400-board 1', 'set ' + game['set'], 'board ' + game['board'], f'rotation {game["rotation"]}', f'players {game["players"]}']
    lines += [f'input {port} {game["inputs"][port]["default"]}' for port in sorted(game['inputs'])]
    return '\n'.join(lines) + '\n'


def images(found, game: dict) -> dict[str, bytes]:
    """The regions of a set (gx400.read_set), read again from the player's archive and checked again, and the board's description."""
    built = arcade_regions.assemble(game, arcade_regions.members(found, gx400_catalogue.LABEL), gx400_catalogue.LABEL)
    return {**{name: built[name] for name in IMAGES if name in built}, 'board': descriptor(game).encode('ascii')}


def write_board(directory: Path, found, game: dict | None = None) -> None:
    """The board folder of the headless probe: one file a region and `board.txt`."""
    game = game or gx400_catalogue.by_set()[found.set_name]
    directory.mkdir(parents=True, exist_ok=True)
    for old in directory.glob('*.bin'):
        old.unlink()                    # a region of an earlier board in a reused folder
    for name, data in images(found, game).items():
        (directory / ('board.txt' if name == 'board' else name + '.bin')).write_bytes(data)


def processors(game: dict) -> tuple[tuple, tuple]:
    """(68000, Z80) as the two shared modules want them. The ROMs are swept whole; the work RAMs follow what a run saw."""
    return ((m68000_boards.BoardCpu(0, (m68000_boards.CodeRegion('rom', REGION_ROM, PROGRAM_BYTES, swept=True),
                                        m68000_boards.CodeRegion('work', REGION_WORK, WORK_BYTES, base=BOARDS[game['board']], dense=False))),),
            (z80_boards.BoardZ80(0, swept=((0, SOUND_BYTES),), ram=((0x8000, 0x8800),)),))


def prepare(project: Path, found, game: dict, observations: dict) -> Build:
    """The board's sources for `arcade_conversion`: the library `board`, and what the game carries."""
    project = Path(project)
    regions = images(found, game)
    main, sound = processors(game)
    geolith = pinned_dependency('geolith-libretro', 'https://github.com/libretro/geolith-libretro.git', GEOLITH_REV)
    for name in NATIVE_FILES:
        target = project / name
        target.parent.mkdir(parents=True, exist_ok=True)
        write_if_changed(target, (ASSETS / 'native' / name).read_bytes())
    ym_opm.stage(project, pinned_dependency('ymfm', ym_opm.REPOSITORY, ym_opm.REVISION))
    m68000_boards.stage(project, main)
    rows = m68000_boards.observed_rows(main[0], observations['m68k']) if observations.get('m68k') else {}
    analysis = {'m68k': m68000_boards.generate(project, main, {0: {'rom': regions['maincpu']}}, {0: rows})[0]}
    z80_boards.stage(project, sound, geolith)
    analysis['z80'] = z80_boards.generate(project, sound[0], geolith, regions['audiocpu'], observations.get('z80'))
    sources = ' '.join(name for name in NATIVE_FILES if name.endswith('.c'))
    cmake = m68000_boards.cmake(main) + z80_boards.cmake(sound) + f'''add_library(board STATIC {sources} cps1_opm.cpp ymfm/ymfm_opm.cpp)
target_include_directories(board PRIVATE . gx400_machine konami_machine ymfm)
target_link_libraries(board PUBLIC m68000_cpu0 m68000_sched z80_cpu0)
'''
    return Build(analysis, cmake, regions,
                 tuple(project / name for name in (*NATIVE_FILES, 'cps1_opm.cpp', 'm68000_board_cpu.c', 'm68000_board_sched.c', 'z80_board_cpu.c')),
                 (('m68k/readme.txt', (geolith / 'src/m68k/readme.txt').read_text(encoding='utf-8')),
                  ('z80.c', (geolith / 'src/z80/z80.c').read_text(encoding='utf-8').split('*/', 1)[0] + '*/')))


def revisions() -> dict:
    return {'mame_revision': gx400_catalogue.MAME_REVISION, 'cpu_cores_revision': GEOLITH_REV, 'ymfm_revision': ym_opm.REVISION,
            'native_cpu': 'guarded 68000 (static sweep of the program ROM) and guarded Z80 at every byte of its program ROM'}


def audio_model(game: dict) -> dict:
    speech = ['VLM5030 (after MAME), straight lines between its 8,135 samples a second'] if any(region['tag'] == 'vlm' for region in game['regions']) else []
    return {'chips': ['YM2151 (ymfm)', 'K007232 (after MAME)', *speech], 'rate': 3579545 / 64, 'channels': 2, 'analogue_stage': 'none: MAME\'s gains, no filter'}


MACHINE = ArcadeMachine(
    system='gx400', label='Konami GX400', state_number=16, read_set=gx400.read_set, game=lambda found: gx400_catalogue.by_set()[found.set_name],
    refusal=refusal, cpus=lambda game: (CpuRow('main', '68000'), CpuRow('sound', 'Z80')), prepare=prepare,
    merge=lambda known, new: board_places.merge(known, new, ('m68k',)), ports=PORTS, dips=gx400_catalogue.dips, audio_model=audio_model,
    video_model=lambda game: {'standard': 'arcade', 'visible_pixels': [256, 224], 'hz': 6144000 / 101376, 'rotation': game['rotation'], 'display_aspect': '4:3'},
    board_text='Retro-Recomp Konami GX400 board adapted from MAME (BSD-3-Clause)', revisions=revisions,
    controls=lambda game: {'toggles': [tuple(row) for row in game['toggles']]})
