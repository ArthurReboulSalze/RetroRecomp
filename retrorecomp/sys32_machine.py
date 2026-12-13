"""The Sega System 32 for the shared arcade conversion loop and player (arcade_machine.ArcadeMachine).

The V60's program is translated at every byte position in one pass; the sound Z80's fixed ROM too. What the runs observe can only add sound
code seen in a bank or in the RAM shared with the V60: none was on nine sets.
"""
from __future__ import annotations

from pathlib import Path
import random

from . import arcade_hints, sys32, sys32_board, sys32_catalogue, sys32_codegen, sys32_mame, ym_opn, z80_boards
from .arcade_game import ACTIONS
from .arcade_machine import ArcadeMachine, Build, CpuRow
from .conversion_common import write_if_changed
from .paths import ASSETS

# The catalogue's port names in the order of ArcadeInputs.port (native/sys32_machine/sys32_arcade.cpp).
PORTS = ('P1_A', 'P2_A', 'PORTC_A', 'SERVICE12_A', 'SERVICE34_A', 'EXTRA1', 'EXTRA2', 'EXTRA3')
KINDS = {'plain': 0, '4p': 1, 'analog': 2, 'trackball': 3, 'v25-ga2': 4, 'v25-arf': 4}
CONVERTER = ('ANALOG1', 'ANALOG2', 'ANALOG3', 'ANALOG4')
TRACKBALLS = ('TRACKX1', 'TRACKY1', 'TRACKX2', 'TRACKY2', 'TRACKX3', 'TRACKY3')
# The sound Z80: the fixed ROM is translated at every position; banks and RAM where a run executed them.
SOUND = (z80_boards.BoardZ80(swept=((0, 0xa000),), observed=((0xa000, 0x400000),), ram=((0xe000, 0x10000),)),)
NATIVE = ('sys32_arcade.cpp', 'sys32_board.c', 'sys32_extra.c', 'sys32_video.c', 'sys32_sound.c', 'sys32_state.c', 'sys32_walk.c', 'sys32_sched.c', 'sys32_eeprom.c',
          'sys32_gun_save.c', 'sys32_v60.cpp', 'sys32_native.cpp')
SHARED = ('cps1_eeprom.c', 'rf5c68/rf5c68.c', 'sega_arcade/sega_io_5296.c')


def game_of(found) -> dict:
    return sys32_catalogue.by_set()[found.set_name]


# The input ports (MAME's INPUT_PORTS names) whose sticks on the converter are guns. MAME tells a gun by its PORT_CROSSHAIR, which the catalogue
# does not keep, and Air Rescue's flight stick (`arescue`, refused: two linked boards) is an ad_stick too: reviewed data, pinned by
# tests/test_sys32_machine.py against every set of the catalogue that has a stick.
GUN_INPUTS = ('alien3', 'jpark')


def guns(game: dict) -> int:
    """Jurassic Park and Alien 3 have a gun a player on the converter's sticks; any other stick is no gun."""
    if game['input'] not in GUN_INPUTS:
        return 0
    return len({player for port in CONVERTER for _, name, player in game['inputs'].get(port, {}).get('inputs', ()) if name.startswith('ad_stick')})


def gun_setting(game: dict) -> list[str]:
    """The player's script rows that run the game's own gun adjustment once, from a blank EEPROM, and leave the test menu: the conversion keeps the EEPROM
    it writes as the first-start save. Only Alien3 needs it: MAME's Jurassic Park has no EEPROM and aims right without one. Its test menu opens on EXIT
    (Test); Service steps down about once in 100 frames (closer presses are missed): (INDIVIDUAL), MEMORY TEST, GUN ADJUSTMENT; Test; Service puts the
    cursor on ADJUST, Test starts « ADJUSTING », where the game keeps the lowest and highest value of each gun: both sweep the four corners; Test stores
    the limits and goes back to the menu on GUN ADJUSTMENT; nine Service presses reach EXIT and Test leaves. A row holds both guns, or they go to (0, 0)."""
    if game['init'] != 'init_alien3':
        return []
    test, service = 1 << ACTIONS['service'], 1 << ACTIONS['service1']
    rows, aim = [], (160, 112)

    def line(at: int, pad: int = 0) -> None:
        rows.append(f'{at} {pad:04x} 0000 g0={aim[0]},{aim[1]} g1={aim[0]},{aim[1]}')

    line(0)
    for at, pad in [(300, test), (400, service), (500, service), (600, service), (700, test), (850, service), (1000, test)]:
        line(at, pad)
        line(at + 15)
    for at, aim in zip(range(1100, 1300, 40), ((0, 0), (319, 0), (0, 223), (319, 223), (160, 112))):
        line(at)
    for at, pad in [(1400, test), *((1550 + 100 * n, service) for n in range(9)), (2500, test)]:
        line(at, pad)
        line(at + 15)
    return rows


def controls(game: dict) -> dict:
    """The rows of arcade_game.c the pads do not give: (kind, player, slot, reversed, accelerator, minimum, maximum, centre, sensitivity, key delta)."""
    rows = []
    if not guns(game):
        for slot, port in enumerate(CONVERTER):
            for _, name, player in game['inputs'].get(port, {}).get('inputs', ()):
                if name == 'paddle':
                    rows.append(('ARCADE_WHEEL', player - 1, slot, 0, 0, 0, 255, 0x80, 50, 10))
                elif name in ('pedal', 'pedal2'):
                    rows.append(('ARCADE_PEDAL', player - 1, slot, 0, int(name == 'pedal'), 0, 255, 0, 50, 10))
    for number, port in enumerate(TRACKBALLS):
        for _, name, player in game['inputs'].get(port, {}).get('inputs', ()):
            kind = 'ARCADE_TRACKBALL_X' if name == 'trackball_x' else 'ARCADE_TRACKBALL_Y'
            rows.append((kind, player - 1, len(CONVERTER) + number, int(kind.endswith('X')), 0, 0, 0, 0, 100, 30))
    return {'analogs': rows, 'guns': guns(game), 'toggles': sys32_board.LEVERS.get(game['input'], ())}


def dips(game: dict) -> list[dict]:
    """Four switches on one port, without a name in MAME; what they do is the game's own."""
    rows = []
    for port in PORTS:
        described = game['inputs'].get(port, {})
        for mask, fallback in described.get('switches', ()):
            rows.append({'port': port, 'mask': mask, 'default': fallback, 'name': f'SW1:{mask.bit_length()}', 'settings': [(mask, 'Off'), (0, 'On')]})
    return rows


def refusal(game: dict) -> str:
    return '' if game['support'] == 'phase1' else f"System 32 set {game['set']}: not supported ({game['reason']})."


def merge(known: dict, new: dict) -> bool:
    """Sound code seen where nothing is translated yet; what is swept is left out (a reference run interprets it all). The V60's interpreted places
    ask for nothing: no pass would change them."""
    sound = known.setdefault('z80', {'rom': [], 'ram': []})
    seen, added = new.get('z80') or {}, False
    for offset in seen.get('rom', ()):
        if type(offset) is int and offset not in sound['rom'] and not any(first <= offset < end for first, end in SOUND[0].swept):
            sound['rom'].append(offset)
            added = True
    for row in seen.get('ram', ()):
        if isinstance(row, dict) and row not in sound['ram']:
            sound['ram'].append(row)
            added = True
    return added


def config(game: dict) -> bytes:
    return bytes((KINDS[game['board']], sys32_board.module(game), int(game['board'] == 'v25-arf'), guns(game), *sys32_board.analog_start(game), sys32_board.link(game), int(game['flip_y'])))


def cmake(project: Path, steps: list[str]) -> str:
    board, native = 'sys32', 'native'
    sources = ' '.join([*(f'{board}/{name}' for name in NATIVE), *(f'{native}/{name}' for name in SHARED), 'v60/v60.cpp', *(f'steps/{name}' for name in steps)])
    return f'''{ym_opn.cmake()}{z80_boards.cmake(SOUND)}add_library(v25 STATIC {board}/sys32_v25.cpp v25/v25.cpp v25/v25sfr.cpp)
target_include_directories(v25 PRIVATE {board}/mame_v25 {board} v25)
target_compile_features(v25 PRIVATE cxx_std_20)
add_library(board STATIC {sources})
target_include_directories(board PRIVATE . {board}/mame {board} {native} {native}/rf5c68 {native}/sega_arcade v60)
target_compile_features(board PRIVATE cxx_std_17)
target_compile_definitions(board PRIVATE NDEBUG)
if(NOT MSVC)
  target_compile_options(board PRIVATE -ffp-contract=off)
endif()
target_link_libraries(board PUBLIC ym_opn z80_cpu0 v25)
'''


def native_files() -> tuple[str, ...]:
    """What is copied below the project, by its path under native/ (never the development programs, *_probe and *_checks)."""
    folder = ASSETS / 'native/sys32_machine'
    ours = [path.relative_to(folder.parent).as_posix() for path in sorted(folder.rglob('*')) if path.is_file()
            and not path.stem.endswith(('_probe', '_checks'))]
    return (*ours, 'cps1_eeprom.c', 'cps1_eeprom.h', 'rf5c68/rf5c68.c', 'rf5c68/rf5c68.h', 'sega_arcade/sega_io_5296.c', 'sega_arcade/sega_io_5296.h')


def prepare(project: Path, found, game: dict, observations: dict) -> Build:
    from .neogeo_build import GEOLITH_REV, pinned_dependency
    geolith = pinned_dependency('geolith-libretro', 'https://github.com/libretro/geolith-libretro.git', GEOLITH_REV)
    ymfm = pinned_dependency('ymfm', ym_opn.REPOSITORY, ym_opn.REVISION)
    tags = ('maincpu', 'soundcpu', 'tiles', 'sprites') + (('mcu',) if game['board'].startswith('v25') else ())
    regions = sys32_board.regions(found, tags)
    sys32_mame.stage(project / 'v60')
    sys32_mame.stage(project / 'v25', core=sys32_mame.V25)
    steps = sys32_codegen.generate(project, regions['maincpu'], project / 'v60')
    sound = z80_boards.generate(project, SOUND[0], geolith, regions['soundcpu'], observations.get('z80'))
    z80_boards.stage(project, SOUND, geolith)
    ym_opn.stage(project, ymfm)
    for name in native_files():
        short = name.removeprefix('sys32_machine/')
        target = project / ('sys32' if short != name else 'native') / short
        target.parent.mkdir(parents=True, exist_ok=True)
        write_if_changed(target, (ASSETS / 'native' / name).read_bytes())
    write_if_changed(project / 'board/board.txt', f"{game['set']} {game['board']} {config(game).hex()}\n".encode('ascii'))
    if 'mcu' in regions:
        regions['v25_program'] = regions.pop('mcu')             # already in the order the V25 sees it (sys32_board.regions)
    regions['config'] = config(game)
    if guns(game):
        regions['aim'] = sys32_board.aim(game)
    if image := sys32_board.eeprom_image(found, game):
        regions['eeprom'] = image
    files = steps.pop('files')
    return Build(analysis={'v60': steps, 'z80': sound, 'replaced_words': len(sys32_board.PATCHES.get(game['init'], ())), 'notes': notes(game)}, cmake=cmake(project, files),
                 regions=regions, state_sources=tuple(ASSETS / 'native' / name for name in native_files() if name.endswith(('.c', '.cpp', '.h'))))


def cpus(game: dict) -> tuple[CpuRow, ...]:
    rows = (CpuRow('main', 'V60'), CpuRow('sound', 'Z80'))
    return (*rows, CpuRow('device', 'V25', native=False)) if game['board'].startswith('v25') else rows


def video_model(game: dict) -> dict:
    return {'source': 'MAME segas32_v.cpp', 'drawn': 'one whole picture at the start of the vertical blanking, as MAME; no effect inside a frame',
            'compared': 'with MAME 0.289, never with a board'}


def audio_model(game: dict) -> dict:
    return {'chips': ['YM3438', 'YM3438', 'RF5C68'], 'rate_hz': round(8053975 / 144, 2),
            'compared': 'level and wave against recordings of MAME 0.289, never with a board',
            'named': 'the sound Z80 runs whole instructions: a voice may begin some milliseconds away from MAME\'s'}


def notes(game: dict) -> list[str]:
    """What the report says beside the numbers."""
    found = []
    if sys32_board.module(game):
        found.append('FD1149 protection module: simulated after MAME; its program was never read out')
    if game['board'].startswith('v25'):
        found.append('NEC V25 of the protection board: emulated by MAME\'s core, counted apart, never native')
    if game['init'] in sys32_board.PATCHES:
        found.append('two words of the program are replaced, as MAME does, for a drive board that has no model')
    return found


def routes(game: dict, identity: str, level: str, frames: int) -> list[tuple[str, int, str]]:
    """Scripts of the player: an attract run and a credited one, with the set's own controls moving. The pads are the CPS-1's walk; the rest is seeded
    by the romset."""
    from .arcade_conversion import pad_routes
    plans = pad_routes(MACHINE, game, identity, level, frames)
    special = controls(game)
    if not special['analogs'] and not special['guns']:
        return plans
    result = []
    for name, count, text in plans:
        if name == 'attract':
            result.append((name, count, text))
            continue
        rng = random.Random(f'sys32:{identity}:{name}')
        result.append((name, count, _moving(text, count, special, rng)))
    return result


def _moving(text: str, frames: int, special: dict, rng) -> str:
    """The pad script with a wheel that steps, an accelerator held, guns that aim and trackballs that roll, every 20 frames from frame 900."""
    held, rows, positions = {}, [], {row[2]: 0 for row in special['analogs'] if row[0].startswith('ARCADE_TRACKBALL')}
    for line in text.splitlines():
        if line.strip() and not line.startswith('#'):
            frame, *words = line.split()
            held[int(frame)] = words
    words = next(iter(held.values()), ['0', '0'])
    for frame in range(frames):
        if frame in held:
            words = held[frame]
        moving = frame >= 900 and frame % 20 == 0
        if frame not in held and not moving:
            continue
        extra = []
        if moving:
            for kind, _, slot, _, accelerator, *_ in special['analogs']:
                if kind == 'ARCADE_WHEEL':
                    extra.append(f'a{slot}={rng.choice((0x20, 0x60, 0x80, 0xa0, 0xe0))}')
                elif kind == 'ARCADE_PEDAL':
                    extra.append(f'a{slot}={255 if accelerator else 160 if frame % 400 < 20 else 0}')
                else:
                    positions[slot] = (positions[slot] + rng.randrange(-240, 241)) & 0xffff
                    extra.append(f'a{slot}={positions[slot]}')
            extra += [f'g{n}={rng.randrange(320)},{rng.randrange(224)}' for n in range(special['guns'])]
        rows.append(' '.join([str(frame), *words, *extra]))
    return '\n'.join(rows) + '\n'


def revisions() -> dict:
    return {'mame_revision': sys32_mame.MAME_REVISION, 'v60_steps_revision': sys32_codegen.REVISION, 'ymfm_revision': ym_opn.REVISION}


MACHINE = ArcadeMachine(
    system='sys32', label='System 32', state_number=10,
    # What the player's own game met (F12): the Z80's places only, the V60's whole program being translated at every byte position.
    hints=lambda identity: arcade_hints.document('sys32', identity, ('', 'z80', '')),
    read_set=sys32.read_set, game=game_of, refusal=refusal, cpus=cpus, prepare=prepare, merge=merge, ports=PORTS, dips=dips, audio_model=audio_model,
    video_model=video_model, board_text='Retro-Recomp System 32 board adapted from MAME (BSD-3-Clause)', revisions=revisions, routes=routes, controls=controls,
    gun_setting=lambda game: gun_setting(game) or None)          # D49: Alien3 starts calibrated (its EEPROM's gun limits)
