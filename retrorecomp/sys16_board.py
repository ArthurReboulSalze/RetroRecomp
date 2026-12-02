"""The System 16B board of one set: its ROM regions from the player's own archive, the project that compiles it, its reference program.

The 68000 comes from `m68000_boards`, the sound Z80 from `z80_boards`, the YM2151 from the CPS-1's ymfm text, and what an encrypted
processor executes from `sega_decrypt` and the player's own key file. This module names the parts of the
board and holds no processor text of its own. ROM data only goes to the private build folder.
"""
from __future__ import annotations

from pathlib import Path

from . import arcade_regions, m68000_boards, sega_decrypt, sys16, sys16_catalogue, ym_opm, z80_boards
from .arcade_machine import ArcadeMachine, Build, CpuRow
from .conversion_common import write_if_changed
from .neogeo_build import GEOLITH_REV, pinned_dependency
from .paths import ASSETS

# sys16b_machine.h, by the ROM board's name in the catalogue.
ROM_BOARDS = {'171-5358-small': 0, '171-5358': 1, '171-5521': 2, '171-5704': 3, '171-5797': 4}
# Starts that differ from their board's by what the catalogue or sys16b_machine already knows: the older tile format, Passing Shot's four ports.
STARTS = frozenset(('init_timescan_5358_small', 'init_passshtj_5358', 'init_cencourt_5358', 'init_shinobi3_5358', 'init_shinobi4_5521',
                    'init_aliensyn7_5358_small', 'init_altbeas4_5521'))
MAPPERS = frozenset(('none', 'fd1094', 'fd1089a', 'fd1089b', 'mc8123', 'i8751'))
REGION_ROM, REGION_WORK, REGION_IMAGE = 1, 2, 3                          # sys16b_machine.c
NATIVE_FILES = ('sys16b_machine.c', 'sys16b_machine.h', 'upd7759/upd7759.c', 'upd7759/upd7759.h',
                'sega_arcade/sega_315_5195.c', 'sega_arcade/sega_315_5195.h', 'sega_arcade/sega16_video.c', 'sega_arcade/sega16_video.h',
                'sega_arcade/sega_math.c', 'sega_arcade/sega_math.h', 'mcs51/mcs51.c', 'mcs51/mcs51.h')
PORTS = ('SERVICE', 'P1', 'P2', 'DSW1', 'DSW2', 'P3', 'P4')         # sys16b_board.c
IMAGES = ('maincpu', 'soundcpu', 'tiles', 'sprites')


def convertible(game: dict) -> str:
    """Why this stage cannot convert the set, or nothing. The catalogue's own reasons come first."""
    if (reason := sys16_catalogue.unsupported_reason(game)):
        return reason
    if game['board'] not in ROM_BOARDS:
        return 'This set uses a board the converter does not model yet (the System 16A).'
    if game['mapper'] not in MAPPERS:
        return 'This set has a protection the converter does not support yet.'
    if not game['init'].startswith('init_generic_') and game['init'] not in STARTS:
        return 'This set has controls or a start state of its own that the converter does not support yet.'
    return ''


def board_bytes(game: dict) -> bytes:
    """What sys16b_board.c reads of the set: its ROM board, the older tile format, Passing Shot's four ports."""
    return bytes((ROM_BOARDS[game['board']], int(game['alternate_tiles']), int(four_players(game))))


def four_players(game: dict) -> bool:
    return 'passshtj' in game['init'] or 'cencourt' in game['init']


def regions(found) -> dict[str, bytes]:
    """The images of a set (sys16.read_set), read again from the player's archive and checked again. An encrypted processor adds what it executes:
    `opcodes` (one image a state for an FD1094, described by `states`) and `soundopcodes`. The key stays in the player's archive."""
    game = sys16_catalogue.by_set()[found.set_name]
    built = arcade_regions.assemble(game, arcade_regions.members(found, 'System 16'), 'System 16')
    images = {name: built[name] for name in IMAGES}
    label = f"System 16 set {game['set']}"
    if game['mapper'] == 'fd1094':
        states = sega_decrypt.fd1094(images['maincpu'], built['maincpu:key'], label)
        images.update(opcodes=b''.join(states.images), states=states.table)
    elif game['mapper'] in ('fd1089a', 'fd1089b'):
        images['opcodes'], images['maincpu'] = sega_decrypt.two_images(game['mapper'], images['maincpu'], built['maincpu:key'], label)
    elif game['mapper'] == 'mc8123':
        sound = images['soundcpu']
        images['soundopcodes'], data = sega_decrypt.two_images('mc8123', sound[:0x8000], built['soundcpu:key'], label)
        images['soundcpu'] = data + sound[0x8000:]
    elif game['mapper'] == 'i8751':
        images['i8751_program'] = built['mcu']          # the game cannot run without it: it goes with the player's other ROMs, as the V25's on the System 32
    return images


def sources() -> tuple[Path, Path]:
    """The pinned checkouts: Geolith (the two processor cores) and ymfm."""
    return (pinned_dependency('geolith-libretro', 'https://github.com/libretro/geolith-libretro.git', GEOLITH_REV),
            pinned_dependency('ymfm', ym_opm.REPOSITORY, ym_opm.REVISION))


def cpus(images: dict[str, bytes]) -> tuple[tuple, tuple]:
    """(68000, Z80) as the two shared modules want them. The 68000's ROM is swept whole, once for each image an encrypted one executes; its work RAM and the
    Z80's sample banks follow what a run saw."""
    size = len(images['maincpu'])
    regions_68k = (m68000_boards.CodeRegion('rom', REGION_ROM, size, swept=True),
                   m68000_boards.CodeRegion('work', REGION_WORK, 0x4000, base=0xffc000, dense=False),
                   *(m68000_boards.CodeRegion(f'rom{n}', REGION_IMAGE + n - 1, size, swept=True) for n in range(1, len(images.get('opcodes', b'')) // size)))
    sound = len(images['soundcpu'])
    return ((m68000_boards.BoardCpu(0, regions_68k, encrypted='opcodes' in images),),
            (z80_boards.BoardZ80(0, swept=((0, 0x8000),), observed=((0x10000, sound),) if sound > 0x10000 else (), ram=((0xf800, 0x10000),),
                                opcodes='soundopcodes' in images),))


def executed(images: dict[str, bytes]) -> dict[str, bytes]:
    """What the 68000 executes, by the name of its code region."""
    size, opcodes = len(images['maincpu']), images.get('opcodes') or images['maincpu']
    return {f'rom{n}' if n else 'rom': opcodes[n * size:(n + 1) * size] for n in range(len(opcodes) // size)}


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
    ym_opm.stage(project, ymfm)
    m68000_boards.stage(project, main)
    rows = m68000_boards.observed_rows(main[0], observed['m68k']) if observed.get('m68k') else {}
    analysis = {'m68k': m68000_boards.generate(project, main, {0: executed(images)}, {0: rows})[0]}
    z80_boards.stage(project, sound, geolith)
    analysis['z80'] = z80_boards.generate(project, sound[0], geolith, images['soundcpu'], observed.get('z80'),
                                           images['soundopcodes'] + images['soundcpu'][0x8000:] if 'soundopcodes' in images else None)
    return analysis


def cmake(images: dict[str, bytes]) -> str:
    """The library `sys16b`, for the reference program and the game."""
    main, sound = cpus(images)
    return (m68000_boards.cmake(main) + z80_boards.cmake(sound) + '''add_library(sys16b STATIC sys16b_machine.c cps1_opm.cpp upd7759/upd7759.c mcs51/mcs51.c
  sega_arcade/sega_315_5195.c sega_arcade/sega16_video.c sega_arcade/sega_math.c ymfm/ymfm_opm.cpp)
target_include_directories(sys16b PUBLIC ${CMAKE_CURRENT_SOURCE_DIR} PRIVATE upd7759 mcs51 sega_arcade ymfm)
target_link_libraries(sys16b PUBLIC m68000_cpu0 m68000_sched z80_cpu0)
''')


# ---------------------------------------------------------------- the shared arcade player

def prepare(project: Path, found, game: dict, observations: dict) -> Build:
    """The board's sources for `arcade_conversion`: the library `board`, and what the game carries."""
    images = regions(found)
    analysis = write_project(project, images, observations)
    write_if_changed(project / 'sys16b_board.c', (ASSETS / 'native/sys16b_board.c').read_bytes())
    geolith, _ = sources()
    return Build(analysis, cmake(images) + 'add_library(board STATIC sys16b_board.c)\ntarget_include_directories(board PRIVATE .)\ntarget_link_libraries(board PUBLIC sys16b)\n',
                 {**{name: data for name, data in images.items() if name != 'states'}, 'board': board_bytes(game) + images.get('states', b'')},
                 tuple(project / name for name in (*NATIVE_FILES, 'cps1_opm.cpp', 'sys16b_board.c', 'm68000_board_cpu.c', 'm68000_board_sched.c', 'z80_board_cpu.c')),
                 (('m68k/readme.txt', (geolith / 'src/m68k/readme.txt').read_text(encoding='utf-8')),
                  ('z80.c', (geolith / 'src/z80/z80.c').read_text(encoding='utf-8').split('*/', 1)[0] + '*/')))


def merge(known: dict, new: dict) -> bool:
    """The places interpreted instructions ran (sys16b_write_observed): 68000 rows by region, offset and words, Z80 sample-bank offsets and RAM bytes."""
    changed = False
    rows = known.setdefault('m68k', {'rows': []})['rows']
    seen = {(row['region'], row['offset'], row['words']) for row in rows}
    for row in new.get('m68k', {}).get('rows', ()):
        if (row['region'], row['offset'], row['words']) not in seen:
            seen.add((row['region'], row['offset'], row['words'])); rows.append(dict(row)); changed = True
    z80 = known.setdefault('z80', {'rom': [], 'ram': []})
    for offset in new.get('z80', {}).get('rom', ()):
        if offset not in z80['rom']:
            z80['rom'].append(offset); changed = True
    ram = {(row['address'], row['bytes']) for row in z80['ram']}
    for row in new.get('z80', {}).get('ram', ()):
        if (row['address'], row['bytes']) not in ram:
            ram.add((row['address'], row['bytes'])); z80['ram'].append(dict(row)); changed = True
    return changed


def revisions() -> dict:
    return {'mame_revision': sys16_catalogue.MAME_REVISION, 'cpu_cores_revision': GEOLITH_REV, 'ymfm_revision': ym_opm.REVISION,
            'native_cpu': 'guarded 68000 (static sweep of the program ROM) and guarded Z80 at every byte of its program ROM'}


MACHINE = ArcadeMachine(
    system='sys16', label='System 16', state_number=7, read_set=lambda path: sys16.read_set(path, 'sys16'),
    game=lambda found: sys16_catalogue.by_set()[found.set_name], refusal=convertible,
    cpus=lambda game: (CpuRow('main', '68000'), CpuRow('sound', 'Z80'), *([CpuRow('device', 'i8751', native=False)] if game['mapper'] == 'i8751' else [])), prepare=prepare, merge=merge, ports=PORTS, dips=sys16_catalogue.dips,
    audio_model=lambda game: {'chips': ['YM2151 (ymfm)', 'uPD7759 (after MAME)'], 'rate': 62500, 'channels': 1,
                              'analogue_stage': 'linear filters from the component values of MAME\'s netlist; amplifiers never saturate'},
    video_model=lambda game: {'standard': 'arcade', 'visible_pixels': [320, 224], 'hz': 6293700 / 104800, 'rotation': game.get('rotation', 0), 'display_aspect': '4:3'},
    board_text='Retro-Recomp System 16B board adapted from MAME (BSD-3-Clause)', revisions=revisions)
