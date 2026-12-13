"""Konami's GX400 family of boards on the shared arcade player and conversion loop (docs/ARCADE_PLAYER.md): one `ArcadeMachine`.

The 68000 comes from `m68000_boards`, the sound Z80 from `z80_boards`, the YM2151 from `ym_opm`; the board model is native/gx400_machine. ROM data only goes
to the private build folder.
"""
from __future__ import annotations

from pathlib import Path

from . import arcade_hints, arcade_regions, board_places, gx400, gx400_catalogue, konami_routes, m68000_boards, sega_cabinets, ym_opl, ym_opm, z80_boards
from .arcade_machine import ArcadeMachine, Build, CpuRow
from .conversion_common import write_if_changed
from .neogeo_build import GEOLITH_REV, pinned_dependency
from .paths import ASSETS

# The board types the model has (gx400_board.c, board_types); the others of the catalogue wait for theirs. The program ROM, a second ROM where the 68000 sees it, the
# RAMs its code may run from: (name, region number, base, bytes, dense). The Z80: the end of its ROM, its RAMs.
REGION_ROM, REGION_WORK, REGION_PROGRAM, REGION_DATA, REGION_SHAPES = 1, 2, 3, 4, 5        # gx400_board.c
LOADED = (('program', REGION_PROGRAM, 0x010000, 0x10000, True), ('shapes', REGION_SHAPES, 0x030000, 0x10000, False))        # the GX400 loads its game in the first; its loader runs in the second
BOARDS = {name: {'program': program, 'data': data, 'ram': ram, 'sound_rom': sound_rom, 'sound_ram': sound_ram} for name, program, data, ram, sound_rom, sound_ram in (
    ('konamigt', 0x40000, None, (('work', REGION_WORK, 0x060000, 0x8000, False),), 0x4000, ((0x4000, 0x4800),)),
    ('rf2_gx400', 0x10000, 0x080000, LOADED, 0x2000, ((0x4000, 0x8800),)),
    ('hcrash', 0x10000, 0x040000, (('work', REGION_WORK, 0x080000, 0x4000, False),), 0x8000, ((0x8000, 0x8800),)),
    ('citybomb', 0x20000, 0x100000, (('work', REGION_WORK, 0x080000, 0x8000, False),), 0x8000, ((0x8000, 0x8800),)),
    ('nyanpani', 0x20000, 0x100000, (('work', REGION_WORK, 0x040000, 0x8000, False),), 0x8000, ((0x8000, 0x8800),)),
    ('nemesis', 0x40000, None, (('work', REGION_WORK, 0x060000, 0x8000, False),), 0x4000, ((0x4000, 0x4800),)),
    ('gx400', 0x10000, 0x080000, LOADED, 0x2000, ((0x4000, 0x8800),)),
    ('gradius', 0x10000, 0x080000, (*LOADED, ('work', REGION_WORK, 0x070000, 0x4000, False)), 0x2000, ((0x4000, 0x8800),)),
    ('salamand', 0x80000, None, (('work', REGION_WORK, 0x080000, 0x8000, False),), 0x8000, ((0x8000, 0x8800),)),
    ('blkpnthr', 0x80000, None, (('work', REGION_WORK, 0x090000, 0x8000, False),), 0x8000, ((0x8000, 0x8800),)))}
CHANNELS = ('WHEEL', 'ACCEL')                          # the port of each analogue control, by its number
COIN_FRAME = {'gx400': 1300, 'rf2_gx400': 1500, 'gradius': 1700}          # the routes' first coin: 600, but the GX400 counts its « warming up » first
PORTS = ('IN0', 'IN1', 'IN2', 'IN3', 'DSW0', 'DSW1', 'TEST', 'WHEEL', 'ACCEL')
IMAGES = ('maincpu', 'maindata', 'audiocpu', 'k007232', 'vlm', 'k005289')      # the catalogue's regions a game carries, when the set has them
NATIVE_FILES = (*(f'gx400_machine/{name}' for name in ('gx400_board.c', 'gx400_board.h', 'gx400_video.c', 'gx400_video.h', 'gx400_psg.c', 'gx400_psg.h', 'gx400_arcade.c',
                                                      'vlm5030.c', 'vlm5030.h', 'vlm5030_tables.h')),
                *(f'konami_machine/{name}' for name in ('k007232.c', 'k007232.h', 'konami_walk.h')), 'ay38910/ay38910.c', 'ay38910/ay38910.h',
                'k051649/k051649.c', 'k051649/k051649.h')


def refusal(game: dict) -> str:
    """Why this stage cannot convert the set, or nothing. The catalogue's own reasons come first."""
    if (reason := gx400_catalogue.unsupported_reason(game)):
        return reason
    return '' if game['board'] in BOARDS else f'This set uses the « {game["board"]} » board, which the converter does not model yet.'


def descriptor(game: dict) -> str:
    """Plain key/value text read by the C runtime."""
    lines = ['gx400-board 1', 'set ' + game['set'], 'board ' + game['board'], f'rotation {game["rotation"]}', f'players {game["players"]}']
    lines += [f'input {port} {game["inputs"][port]["default"]}' for port in sorted(game['inputs'])]
    lines += [f'input {CHANNELS[control["channel"]]} {control["default"]}' for control in game['analogue']]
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
    board = BOARDS[game['board']]
    regions = [m68000_boards.CodeRegion('rom', REGION_ROM, board['program'], swept=True)]
    if board['data']:
        size = next(region['bytes'] for region in game['regions'] if region['tag'] == 'maindata')
        regions.append(m68000_boards.CodeRegion('data', REGION_DATA, size, base=board['data'], dense=False))
    regions += [m68000_boards.CodeRegion(name, number, size, base=base, dense=dense) for name, number, base, size, dense in board['ram']]
    return ((m68000_boards.BoardCpu(0, tuple(regions)),), (z80_boards.BoardZ80(0, swept=((0, board['sound_rom']),), ram=board['sound_ram']),))


COPY_PAGE, COPY_WINDOW = 0x800, 10              # bytes; the longest instruction of a 68000


def copied_rows(rom: bytes, size: int, rows: list[dict]) -> list[dict]:
    """The rows a run never saw of a program copied from a ROM to a RAM of `size` bytes: {'offset', 'words'} at every even offset.

    Each observed row is looked for in the ROM. A page of the RAM whose rows agree on one distance (three at least, and nine of ten) is a copy at that distance; a page
    without such rows takes the one of the nearest page that has it. Every step is guarded by the live words, so a wrong guess is never run: it only costs its place."""
    votes: dict[int, dict[int, int]] = {}
    seen: dict[int, int] = {}
    for row in rows:
        words, page = bytes.fromhex(row['words']), row['offset'] // COPY_PAGE
        seen[page] = seen.get(page, 0) + 1
        found = rom.find(words) if len(words) == COPY_WINDOW else -1
        while found >= 0:
            if not found & 1:
                counts = votes.setdefault(page, {})
                counts[found - row['offset']] = counts.get(found - row['offset'], 0) + 1
            found = rom.find(words, found + 1)
    known = {}
    for page, counts in votes.items():
        distance, count = max(counts.items(), key=lambda item: (item[1], -abs(item[0])))
        if count >= 3 and 10 * count >= 9 * seen[page]:
            known[page] = distance
    if not known:
        return []
    made, observed = [], {(row['offset'], row['words']) for row in rows}
    for page in range(size // COPY_PAGE):
        distance = known[min(known, key=lambda other: (abs(other - page), other))]
        for offset in range(page * COPY_PAGE, (page + 1) * COPY_PAGE, 2):
            place = offset + distance
            if 0 <= place <= len(rom) - COPY_WINDOW and offset <= size - COPY_WINDOW and (offset, words := rom[place:place + COPY_WINDOW].hex()) not in observed:
                made.append({'offset': offset, 'words': words})
    return made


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
    if rows.get('program'):
        rows['program'] = rows['program'] + copied_rows(regions['maindata'], 0x10000, rows['program'])
    analysis = {'m68k': m68000_boards.generate(project, main, {0: {'rom': regions['maincpu']}}, {0: rows})[0]}
    ymfm = pinned_dependency('ymfm', ym_opm.REPOSITORY, ym_opm.REVISION)
    ym_opl.stage(project, ymfm)
    z80_boards.stage(project, sound, geolith)
    analysis['z80'] = z80_boards.generate(project, sound[0], geolith, regions['audiocpu'], observations.get('z80'))
    sources = ' '.join(name for name in NATIVE_FILES if name.endswith('.c'))
    cmake = m68000_boards.cmake(main) + z80_boards.cmake(sound) + f'''add_library(board STATIC {sources} cps1_opm.cpp ymfm/ymfm_opm.cpp {' '.join(ym_opl.SOURCES)})
target_include_directories(board PRIVATE . gx400_machine konami_machine ym_opl ymfm)
target_link_libraries(board PUBLIC m68000_cpu0 m68000_sched z80_cpu0)
'''
    return Build(analysis, cmake, regions,
                 tuple(project / name for name in (*NATIVE_FILES, *ym_opl.NATIVE_FILES, 'cps1_opm.cpp', 'm68000_board_cpu.c', 'm68000_board_sched.c', 'z80_board_cpu.c')),
                 (('m68k/readme.txt', (geolith / 'src/m68k/readme.txt').read_text(encoding='utf-8')),
                  ('z80.c', (geolith / 'src/z80/z80.c').read_text(encoding='utf-8').split('*/', 1)[0] + '*/')))


def wheel(game: dict) -> list:
    """The wheel and the pedal the player has: none on a cabinet with joysticks (City Bomber), whose « Device Type » switch is on Joystick by default."""
    return [] if any(name.startswith('joystick') for entry in game['inputs'].values() for _, name, _ in entry['inputs']) else game['analogue']


def routes(game: dict, identity: str, level: str, frames: int) -> list[tuple[str, int, str]]:
    if wheel(game):                                         # a wheel: the routes of the Sega cabinets turn it and press the pedal
        return sega_cabinets.routes('gx400', game, identity, level, frames)
    return konami_routes.routes(game, identity, level, frames, COIN_FRAME.get(game['board'], 600))


KINDS = {'paddle': 'ARCADE_WHEEL', 'dial': 'ARCADE_DIAL', 'pedal': 'ARCADE_PEDAL'}


# MAME's PORT_NAME of the buttons that keep their place, by (port, mask): the window says each change (arcade_game.toggle_notices). Konami GT's lever,
# nemesis.cpp « Gear Shift », IP_ACTIVE_HIGH: moved from its power-on place it is the high gear, read from the dials on the board model (6 December 2026:
# about 45 km/h for a thousand turns of the engine against about 30). The catalogue keeps no name (tools/mame_driver_parse.toggles, shared with other boards).
TOGGLE_NAMES = {('IN1', 0x10): 'Gear Shift'}


def controls(game: dict) -> dict:
    """The gear levers that keep their place, the wheel (slot 0) and the pedal (slot 1) for the player."""
    return {'toggles': [(port, mask, TOGGLE_NAMES[port, mask]) if (port, mask) in TOGGLE_NAMES else (port, mask) for port, mask in game['toggles']],
            'analogs': [(KINDS[c['kind']], c['player'] - 1, c['channel'], int(c['reverse']), int(c['kind'] == 'pedal'), c['min'], c['max'], c['default'], c['sensitivity'],
                         sega_cabinets.key_step(c))       # a held direction: the rule of the Sega cabinets (Hyper Crash's wheel, 26 frames to its end with MAME's step, now 16)
                        for c in wheel(game)]}


def revisions() -> dict:
    return {'mame_revision': gx400_catalogue.MAME_REVISION, 'cpu_cores_revision': GEOLITH_REV, 'ymfm_revision': ym_opm.REVISION,
            'native_cpu': 'guarded 68000 (static sweep of the program ROM) and guarded Z80 at every byte of its program ROM'}


def audio_model(game: dict) -> dict:
    if game['board'] in ('citybomb', 'nyanpani'):
        return {'chips': ['YM3812 (ymfm), straight lines between its 49,716 samples a second', 'K051649 (after MAME)', 'K007232 (after MAME)'], 'rate': 3579545 / 64, 'channels': 2,
                'analogue_stage': "none: MAME's gains, no filter"}
    old = any(region['tag'] == 'k005289' for region in game['regions'])
    speech = any(region['tag'] == 'vlm' for region in game['regions']) or BOARDS[game['board']]['sound_rom'] == 0x2000
    chips = (['two AY-3-8910 (our counters, the levels after MAME)', 'K005289 (after MAME)'] if old else ['YM2151 (ymfm)', 'K007232 (after MAME)']) + \
        (['VLM5030 (after MAME), straight lines between its 8,135 samples a second'] if speech else [])
    return {'chips': chips, 'rate': 3579545 / 64, 'channels': 2, 'analogue_stage': "MAME's gains" + (' and the RC filters of one AY' if old else ', no filter')}


MACHINE = ArcadeMachine(
    system='gx400', label='Konami GX400', state_number=16, read_set=gx400.read_set, game=lambda found: gx400_catalogue.by_set()[found.set_name],
    refusal=refusal, cpus=lambda game: (CpuRow('main', '68000'), CpuRow('sound', 'Z80')), prepare=prepare,
    merge=lambda known, new: board_places.merge(known, new, ('m68k',)), hints=lambda identity: arcade_hints.document('gx400', identity, ('m68k', 'z80')), ports=PORTS, dips=gx400_catalogue.dips, audio_model=audio_model,
    video_model=lambda game: {'standard': 'arcade', 'visible_pixels': [256, 224], 'hz': 6144000 / 101376, 'rotation': game['rotation'], 'display_aspect': '4:3'},
    board_text='Retro-Recomp Konami GX400 board adapted from MAME (BSD-3-Clause)', revisions=revisions, routes=routes,
    controls=controls)
