"""The System 16A, 16B or System 18 board of one set: its ROM regions from the player's own archive, the project that compiles it, its reference program.

The 68000 comes from `m68000_boards`, the sound Z80 from `z80_boards`, the YM2151 from the CPS-1's ymfm text, and what an encrypted
processor executes from `sega_decrypt` and the player's own key file. This module names the parts of the
board and holds no processor text of its own. ROM data only goes to the private build folder.
"""
from __future__ import annotations

from pathlib import Path

from . import arcade_regions, m68000_boards, sega_decrypt, sys16, sys16_catalogue, sys18_catalogue, ym_opm, ym_opn, z80_boards
from .arcade_machine import ArcadeMachine, Build, CpuRow
from .conversion_common import write_if_changed
from .neogeo_build import GEOLITH_REV, pinned_dependency
from .paths import ASSETS

# sys16_machine.h, by the ROM board's name in the catalogue.
ROM_BOARDS = {'171-5358-small': 0, '171-5358': 1, '171-5521': 2, '171-5704': 3, '171-5797': 4}
ROM_BOARDS_18 = {'171-5873': 0, '171-5874': 1, '171-5987': 2, '837-7525': 3}      # sys18_machine.c
# Starts that differ from their board's by what the catalogue or sys16b_machine already knows: the older tile format, Passing Shot's four ports.
STARTS = frozenset(('init_timescan_5358_small', 'init_passshtj_5358', 'init_cencourt_5358', 'init_shinobi3_5358', 'init_shinobi4_5521',
                    'init_aliensyn7_5358_small', 'init_altbeas4_5521', 'init_generic', 'init_passsht16a', 'init_hamaway', 'init_ddcrew4p'))
MAPPERS = frozenset(('none', 'fd1094', 'fd1089a', 'fd1089b', 'mc8123', 'i8751', 'fd1094+i8751'))
REGION_ROM, REGION_WORK, REGION_IMAGE = 1, 2, 3                          # sys16b_machine.c
# What every board compiles, then by board: its SYS16_MODEL and its own files. The library `sys16` is made of their .c files.
COMMON_FILES = ('sys16_machine.h', 'sys16_core.inc', 'mcs51/mcs51.c', 'mcs51/mcs51.h', 'sega_arcade/sega_315_5195.c', 'sega_arcade/sega_315_5195.h',
                'sega_arcade/sega16_video.c', 'sega_arcade/sega16_video.h')
MODELS = {'a': ('SYS16_A', ('sys16a_machine.c', 'mcs48/mcs48.c', 'mcs48/mcs48.h')),
          'b': ('SYS16_B', ('sys16b_machine.c', 'upd7759/upd7759.c', 'upd7759/upd7759.h', 'sega_arcade/sega_math.c', 'sega_arcade/sega_math.h')),
          '18': ('SYS16_18', ('sys18_machine.c', 'sega_arcade/sega_io_5296.c', 'sega_arcade/sega_io_5296.h', 'sega_arcade/sega_vdp18.c', 'sega_arcade/sega_vdp18.h',
                              'rf5c68/rf5c68.c', 'rf5c68/rf5c68.h'))}
PORTS_18 = ('SERVICE', 'P1', 'P2', 'COINAGE', 'DSW', 'P3', 'EXP3', 'EXP4', 'EXSERVICE')
PORTS = ('SERVICE', 'P1', 'P2', 'DSW1', 'DSW2', 'P3', 'P4')         # sys16_board.c
IMAGES = ('maincpu', 'soundcpu', 'tiles', 'sprites')


def convertible(game: dict) -> str:
    """Why this stage cannot convert the set, or nothing. The catalogue's own reasons come first."""
    if (reason := sys16_catalogue.unsupported_reason(game)):
        return reason
    if model(game) == 'b' and game['board'] not in ROM_BOARDS:
        return 'This set uses a ROM board the converter does not model.'
    if model(game) == '18' and game['board'] not in ROM_BOARDS_18:
        return 'This set uses a ROM board the converter does not model.'
    if game['mapper'] not in MAPPERS:
        return 'This set has a protection the converter does not support yet.'
    if not game['init'].startswith('init_generic_') and game['init'] not in STARTS:
        return 'This set has controls or a start state of its own that the converter does not support yet.'
    return ''


def model(game: dict) -> str:
    return {'segas16a': 'a', 'segas18': '18'}.get(game['driver'], 'b')


def native_files(game: dict) -> tuple[str, ...]:
    return COMMON_FILES + MODELS[model(game)][1]


def board_bytes(game: dict) -> bytes:
    """What sys16_board.c reads of the set: its ROM board (the 16B's), the older tile format, Passing Shot's four ports."""
    return bytes(((ROM_BOARDS_18 if model(game) == '18' else ROM_BOARDS).get(game['board'], 0), int(game['alternate_tiles']), int(four_players(game))))


def four_players(game: dict) -> bool:
    return any(name in game['init'] for name in ('passshtj', 'passsht16a', 'cencourt', 'ddcrew4p'))


def regions(found) -> dict[str, bytes]:
    """The images of a set (sys16.read_set), read again from the player's archive and checked again. An encrypted processor adds what it executes:
    `opcodes` (one image a state for an FD1094, described by `states`) and `soundopcodes`. The key stays in the player's archive."""
    game = (sys18_catalogue if found.system_id == 'sys18' else sys16_catalogue).by_set()[found.set_name]
    built = arcade_regions.assemble(game, arcade_regions.members(found, 'System 16'), 'System 16')
    if model(game) == 'a':                                          # a fixed map: the Z80 reads its first 32 KiB, and the tiles have another name
        images = {'maincpu': built['maincpu'], 'soundcpu': built['soundcpu'][:0x8000], 'tiles': built['gfx1'], 'sprites': built['sprites']}
        if 'upd7751' in built:
            images.update(speech_program=built['upd7751'], speech_data=built['upd7751data'])
    else:
        images = {name: built[name] for name in IMAGES}
    label = f"System 16 set {game['set']}"
    if game['mapper'].startswith('fd1094'):
        states = sega_decrypt.fd1094(images['maincpu'], built['maincpu:key'], label)
        images.update(opcodes=b''.join(states.images), states=states.table)
    elif game['mapper'] in ('fd1089a', 'fd1089b'):
        images['opcodes'], images['maincpu'] = sega_decrypt.two_images(game['mapper'], images['maincpu'], built['maincpu:key'], label)
    elif game['mapper'] == 'mc8123':
        sound = images['soundcpu']
        images['soundopcodes'], data = sega_decrypt.two_images('mc8123', sound[:0x8000], built['soundcpu:key'], label)
        images['soundcpu'] = data + sound[0x8000:]
    if 'i8751' in game['mapper']:
        images['i8751_program'] = built['mcu'][:0x1000]          # the game cannot run without it: it goes with the player's other ROMs, as the V25's on the System 32
    return images


def sources() -> tuple[Path, Path]:
    """The pinned checkouts: Geolith (the two processor cores) and ymfm."""
    return (pinned_dependency('geolith-libretro', 'https://github.com/libretro/geolith-libretro.git', GEOLITH_REV),
            pinned_dependency('ymfm', ym_opm.REPOSITORY, ym_opm.REVISION))


def cpus(images: dict[str, bytes], game: dict | None = None) -> tuple[tuple, tuple]:
    """(68000, Z80) as the two shared modules want them. The 68000's ROM is swept whole, once for each image an encrypted one executes; its work RAM and the
    Z80's sample banks follow what a run saw."""
    size = len(images['maincpu'])
    regions_68k = (m68000_boards.CodeRegion('rom', REGION_ROM, size, swept=True),
                   m68000_boards.CodeRegion('work', REGION_WORK, 0x4000, base=0xffc000, dense=False),
                   *(m68000_boards.CodeRegion(f'rom{n}', REGION_IMAGE + n - 1, size, swept=True) for n in range(1, len(images.get('opcodes', b'')) // size)))
    sound = len(images['soundcpu'])
    if game is not None and model(game) == '18':                     # 40 KiB of program, banks of 8 KiB over the whole ROM, 8 KiB of RAM
        return ((m68000_boards.BoardCpu(0, regions_68k, encrypted='opcodes' in images),),
                (z80_boards.BoardZ80(0, swept=((0, 0xa000),), observed=((0xa000, sound),), ram=((0xe000, 0x10000),)),))
    return ((m68000_boards.BoardCpu(0, regions_68k, encrypted='opcodes' in images),),
            (z80_boards.BoardZ80(0, swept=((0, 0x8000),), observed=((0x10000, sound),) if sound > 0x10000 else (), ram=((0xf800, 0x10000),),
                                opcodes='soundopcodes' in images),))


def executed(images: dict[str, bytes]) -> dict[str, bytes]:
    """What the 68000 executes, by the name of its code region."""
    size, opcodes = len(images['maincpu']), images.get('opcodes') or images['maincpu']
    return {f'rom{n}' if n else 'rom': opcodes[n * size:(n + 1) * size] for n in range(len(opcodes) // size)}


def write_project(project: Path, game: dict, images: dict[str, bytes], observed: dict | None = None) -> dict:
    """The sources of one set's board, with the native steps of both processors. `observed`: {'m68k': ..., 'z80': ...} as the program reports them."""
    project = Path(project)
    project.mkdir(parents=True, exist_ok=True)
    observed = observed or {}
    main, sound = cpus(images, game)
    geolith, ymfm = sources()
    for name in native_files(game):
        target = project / name
        target.parent.mkdir(parents=True, exist_ok=True)
        write_if_changed(target, (ASSETS / 'native' / name).read_bytes())
    (ym_opn if model(game) == '18' else ym_opm).stage(project, ymfm)
    m68000_boards.stage(project, main)
    rows = m68000_boards.observed_rows(main[0], observed['m68k']) if observed.get('m68k') else {}
    analysis = {'m68k': m68000_boards.generate(project, main, {0: executed(images)}, {0: rows})[0]}
    z80_boards.stage(project, sound, geolith)
    analysis['z80'] = z80_boards.generate(project, sound[0], geolith, images['soundcpu'], observed.get('z80'),
                                           images['soundopcodes'] + images['soundcpu'][0x8000:] if 'soundopcodes' in images else None)
    return analysis


def cmake(game: dict, images: dict[str, bytes]) -> str:
    """The library `sys16`, for the reference program and the game."""
    main, sound = cpus(images, game)
    files = [name for name in native_files(game) if name.endswith('.c')]
    folders = sorted({name.rpartition('/')[0] for name in files if '/' in name})
    newer = model(game) == '18'                                     # two YM3438 instead of the YM2151
    return (m68000_boards.cmake(main) + z80_boards.cmake(sound) + (ym_opn.cmake() if newer else '') +
            f'''add_library(sys16 STATIC {' '.join(files)}{'' if newer else ' cps1_opm.cpp ymfm/ymfm_opm.cpp'})
target_compile_definitions(sys16 PUBLIC SYS16_MODEL={MODELS[model(game)][0]})
target_include_directories(sys16 PUBLIC ${{CMAKE_CURRENT_SOURCE_DIR}} PRIVATE {' '.join(folders)} ymfm)
target_link_libraries(sys16 PUBLIC m68000_cpu0 m68000_sched z80_cpu0{' ym_opn' if newer else ''})
''')


# ---------------------------------------------------------------- the shared arcade player

def prepare(project: Path, found, game: dict, observations: dict) -> Build:
    """The board's sources for `arcade_conversion`: the library `board`, and what the game carries."""
    images = regions(found)
    analysis = write_project(project, game, images, observations)
    write_if_changed(project / 'sys16_board.c', (ASSETS / 'native/sys16_board.c').read_bytes())
    geolith, _ = sources()
    return Build(analysis, cmake(game, images) + 'add_library(board STATIC sys16_board.c)\ntarget_include_directories(board PRIVATE .)\ntarget_link_libraries(board PUBLIC sys16)\n',
                 {**{name: data for name, data in images.items() if name != 'states'}, 'board': board_bytes(game) + images.get('states', b'')},
                 tuple(project / name for name in (*native_files(game), 'ym_opn/ym_opn.cpp' if model(game) == '18' else 'cps1_opm.cpp', 'sys16_board.c', 'm68000_board_cpu.c', 'm68000_board_sched.c', 'z80_board_cpu.c')),
                 (('m68k/readme.txt', (geolith / 'src/m68k/readme.txt').read_text(encoding='utf-8')),
                  ('z80.c', (geolith / 'src/z80/z80.c').read_text(encoding='utf-8').split('*/', 1)[0] + '*/')))


def merge(known: dict, new: dict) -> bool:
    """The places interpreted instructions ran (sys16_write_observed): 68000 rows by region, offset and words, Z80 sample-bank offsets and RAM bytes."""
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


def audio_model(game: dict) -> dict:
    if model(game) == '18':
        return {'chips': ['two YM3438 (ymfm)', 'RF5C68 (after MAME)'], 'rate': 500000 / 9, 'channels': 1, 'analogue_stage': 'none: the gains of MAME\'s mixer'}
    if model(game) == 'a':
        return {'chips': ['YM2151 (ymfm)'] + ['uPD7751 (8048 after MAME, 8-bit converter)'] * game['speech'], 'rate': 62500, 'channels': 1,
                'analogue_stage': 'none: the gains of MAME\'s mixer'}
    return {'chips': ['YM2151 (ymfm)', 'uPD7759 (after MAME)'], 'rate': 62500, 'channels': 1,
            'analogue_stage': 'linear filters from the component values of MAME\'s netlist; amplifiers never saturate'}


MACHINE = ArcadeMachine(
    system='sys16', label='System 16', state_number=7, read_set=lambda path: sys16.read_set(path, 'sys16'),
    game=lambda found: sys16_catalogue.by_set()[found.set_name], refusal=convertible,
    cpus=lambda game: (CpuRow('main', '68000'), CpuRow('sound', 'Z80'), *([CpuRow('device', 'i8751', native=False)] if 'i8751' in game['mapper'] else []),
                       *([CpuRow('device', 'uPD7751', native=False)] if game.get('speech') else [])), prepare=prepare, merge=merge, ports=PORTS, dips=sys16_catalogue.dips,
    audio_model=audio_model,
    video_model=lambda game: {'standard': 'arcade', 'visible_pixels': [320, 224], 'hz': 60.0 if model(game) == 'a' else 6293700 / 104800, 'rotation': game.get('rotation', 0), 'display_aspect': '4:3'},
    board_text='Retro-Recomp System 16 board adapted from MAME (BSD-3-Clause)', revisions=revisions)


MACHINE_18 = ArcadeMachine(
    system='sys18', label='System 18', state_number=8, read_set=lambda path: sys16.read_set(path, 'sys18'),
    game=lambda found: sys18_catalogue.by_set()[found.set_name], refusal=convertible,
    cpus=MACHINE.cpus, prepare=prepare, merge=merge, ports=PORTS_18, dips=sys18_catalogue.dips, audio_model=audio_model,
    video_model=lambda game: {'standard': 'arcade', 'visible_pixels': [320, 224], 'hz': 57.23, 'rotation': game.get('rotation', 0), 'display_aspect': '4:3'},
    board_text='Retro-Recomp System 18 board adapted from MAME (BSD-3-Clause)', revisions=revisions)
