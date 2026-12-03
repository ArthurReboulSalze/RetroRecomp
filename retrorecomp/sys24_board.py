"""The System 24 of one set: its ROM and disk regions from the player's own archive, the project that compiles it, what the board needs to know of the set.

The two 68000 come from `m68000_boards`, the YM2151 from the CPS-1's ymfm text. This module names the parts of the board and holds no processor text of its
own. ROM and disk data only go to the private build folder.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

from . import arcade_hints, arcade_regions, board_places, m68000_boards, sega_cabinets, sega_decrypt, sys24, sys24_catalogue, ym_opm
from .arcade_machine import ArcadeMachine, Build, CpuRow
from .conversion_common import write_if_changed
from .core import run, toolchain
from .neogeo_build import GEOLITH_REV, pinned_dependency
from .paths import ASSETS
from .platforms import build_executable, build_jobs, cmake_target_args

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
    if 'mahjong' in game['cabinet']:
        return 'This set has a mahjong panel that the converter does not support yet.'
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


def merge(known: dict, new: dict) -> bool:
    """board_places.merge, and the places that a play gives without their bytes (`rom`: sys24_board.c note_offset)."""
    changed = board_places.merge(known, new, ('main', 'sub'), ())
    for name in ('main', 'sub'):
        if fresh := [place for place in new.get(name, {}).get('rom', ()) if place not in known[name].get('rom', ())]:
            known[name].setdefault('rom', []).extend(fresh)
            changed = True
    return changed


def hinted(images: dict[str, bytes], document: dict) -> dict:
    """`document` with the rows of its `rom` places, whose words are read here in the ROM board or in the decrypted image of the player's own romset."""
    rows = list(document.get('rows', ()))
    known = {(row['region'], row['offset'], row['words']) for row in rows}
    for place in document.get('rom', ()):
        region, offset = place >> 24, place & 0xffffff
        data = images.get('romboard', b'') if region == REGION_BOARD else images.get('opcodes', b'')[(region - REGION_IMAGE) * RAM:][:RAM] if region >= REGION_IMAGE else b''
        words = data[offset:offset + 10].hex()
        if words and not offset & 1 and (region, offset, words) not in known:
            rows.append({'region': region, 'offset': offset, 'words': words, 'times': 0})
    return {**document, 'rows': rows}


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
    rows = {cpu.index: m68000_boards.observed_rows(cpu, hinted(images, observed[name])) if observed.get(name) else {} for cpu, name in zip(main, ('main', 'sub'))}
    analyses = m68000_boards.generate(project, main, {index: {'rom': images['maincpu']} for index in range(2)}, rows)
    return {'main': analyses[0], 'sub': analyses[1]}


def cmake(images: dict[str, bytes], *, native: bool = True) -> str:
    """The library `sys24`, for the reference program and the game."""
    return m68000_boards.cmake(cpus(images, native=native)) + '''add_library(sys24 STATIC sys24_machine.c cps1_opm.cpp sega_arcade/sega24_video.c sega_arcade/sega_io_5296.c ymfm/ymfm_opm.cpp)
target_include_directories(sys24 PUBLIC ${CMAKE_CURRENT_SOURCE_DIR} PRIVATE sega_arcade ymfm)
target_link_libraries(sys24 PUBLIC m68000_cpu0 m68000_cpu1 m68000_sched)
'''


# ---------------------------------------------------------------- an encrypted second 68000

def loaded_program(project: Path, images: dict[str, bytes]) -> bytes:
    """The RAM of the second 68000 when the main one, having read the disk, lets it go: run once by a small interpreted program, kept beside the project with the
    hash of what it was made from."""
    folder, sources_of = Path(project) / 'loader', (*NATIVE_FILES, 'sys24_loader.c')
    made_from = hashlib.sha256(b''.join((images['maincpu'], images['floppy'], images['settings'], *((ASSETS / 'native' / name).read_bytes() for name in sources_of)))).hexdigest()
    kept, mark = folder / 'loaded.bin', folder / 'loaded.sha256'
    if kept.is_file() and mark.is_file() and mark.read_text(encoding='ascii') == made_from:
        return kept.read_bytes()
    folder.mkdir(parents=True, exist_ok=True)
    processors = cpus(images, native=False)
    _, ymfm = sources()
    for name in sources_of:
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        write_if_changed(folder / name, (ASSETS / 'native' / name).read_bytes())
    ym_opm.stage(folder, ymfm)
    m68000_boards.stage(folder, processors)
    write_if_changed(folder / 'CMakeLists.txt', (f'''cmake_minimum_required(VERSION 3.20)
project(RetroSystem24Loader C CXX)
set(CMAKE_C_STANDARD 11)
set(CMAKE_CXX_STANDARD 14)
{cmake(images, native=False)}add_executable(loader sys24_loader.c)
target_link_libraries(loader PRIVATE sys24)
''').encode())
    for name in ('maincpu', 'floppy'):
        (folder / f'{name}.bin').write_bytes(images[name])
    tool, generator = toolchain()
    run([tool, '-S', folder, '-B', folder / 'build', '-G', generator, '-DCMAKE_BUILD_TYPE=Release', *cmake_target_args()], log=folder / 'build.log')
    run([tool, '--build', folder / 'build', '--config', 'Release', '--parallel', build_jobs()], log=folder / 'build.log', timeout=1800)
    told = images['settings']
    run([build_executable(folder / 'build', 'loader'), folder / 'maincpu.bin', folder / 'floppy.bin', told[0] | told[1] << 8, told[2], kept], timeout=600)
    mark.write_text(made_from, encoding='ascii')
    return kept.read_bytes()


def decrypted(project: Path, found, game: dict, images: dict[str, bytes]) -> dict[str, bytes]:
    """`images` with what an encrypted second 68000 executes: `loaded`, `opcodes` (one image a state) and `states`, their table. The key stays in the player's archive."""
    if game['mapper'] != 'fd1094':
        return images
    label = f'System 24 set {game["set"]}'
    key = arcade_regions.assemble(game, arcade_regions.members(found, 'System 24'), 'System 24')['subcpu:key']
    program = loaded_program(project, images)
    states = sega_decrypt.fd1094(program, key, label)
    return {**images, 'loaded': program, 'opcodes': b''.join(states.images), 'states': states.table}


# ---------------------------------------------------------------- the shared arcade player

def played(found) -> dict:
    """The set as the player wants it: without the coin chutes of players it does not have (the board reads eight), which would count as players."""
    game = sys24_catalogue.by_set()[found.set_name]
    kept = lambda row: not (row[1].startswith('coin') and int(row[1][4:]) > game['players'])
    return {**game, 'inputs': {name: {**port, 'inputs': [row for row in port['inputs'] if kept(row)]} for name, port in game['inputs'].items()}}


# Quiz Rouka Ni Tattenasai, « Coin Chute » (DSW bit 3): players 1 and 2 have the first two slots when it says « Common », their own ones (bits 7 and 6) when it says « Separate »
# (MAME's PORT_CONDITION, the only one on a control of the three drivers). Players 3 and 4 keep the first two slots with both settings: with « Common » the credits are everyone's.
CHUTES = {'qrouka': [('SERVICE', player, 'coin', mask, 'DSW', 0x08, value) for player, mask, value in ((0, 0x01, 0x08), (1, 0x02, 0x08), (0, 0x80, 0), (1, 0x40, 0))]}


def controls(game: dict) -> dict:
    """The dials, the pedals and the golf club of a set, in the slots of sys24_board.c, and the coin slots that depend on a switch."""
    return {'when': CHUTES.get(game['input'], []), 'analogs': [('ARCADE_DIAL' if c['kind'] == 'dial' else 'ARCADE_PEDAL', c['player'] - 1, c['channel'], int(c['reverse']), int(c['kind'] != 'dial'), c['min'], c['max'], c['default'],
                         c['sensitivity'], c['key_delta']) for c in game['analogue']]}


def board_region(game: dict) -> bytes:
    """What sys24_board.c reads of the set (its enum): the settings, the slots a control moves, the pedals and the club at rest."""
    return settings(game) + bytes([sum(1 << c['channel'] for c in game['analogue'])]) + resting_ports(game)[-5:]


def prepare(project: Path, found, game: dict, observations: dict) -> Build:
    """The board's sources for `arcade_conversion`: the library `board`, and what the game carries."""
    images = decrypted(project, found, game, regions(found))
    analysis = write_project(project, images, observations)
    write_if_changed(project / 'sys24_board.c', (ASSETS / 'native/sys24_board.c').read_bytes())
    geolith, _ = sources()
    return Build(analysis, cmake(images) + 'add_library(board STATIC sys24_board.c)\ntarget_include_directories(board PRIVATE .)\ntarget_link_libraries(board PUBLIC sys24)\n',
                 {**{name: data for name, data in images.items() if name not in ('states', 'settings')}, 'board': board_region(game) + images.get('states', b'')},
                 tuple(project / name for name in (*NATIVE_FILES, 'cps1_opm.cpp', 'sys24_board.c', 'm68000_board_cpu.c', 'm68000_board_sched.c')),
                 (('m68k/readme.txt', (geolith / 'src/m68k/readme.txt').read_text(encoding='utf-8')),))


def revisions() -> dict:
    return {'mame_revision': sys24_catalogue.MAME_REVISION, 'cpu_cores_revision': GEOLITH_REV, 'ymfm_revision': ym_opm.REVISION,
            'native_cpu': 'two guarded 68000 in the exact order of their clocks: a static sweep of the program ROM, and the code of the RAMs, of the ROM board and of the decrypted images that runs saw'}


MACHINE = ArcadeMachine(
    system='sys24', label='System 24', state_number=12, read_set=sys24.read_set, game=played, refusal=convertible,
    cpus=lambda game: (CpuRow('main', '68000'), CpuRow('sub', '68000')), prepare=prepare, merge=merge,
    hints=lambda identity: arcade_hints.document('sys24', identity, ('main', 'sub')), ports=PORTS,
    dips=sys24_catalogue.dips, audio_model=lambda game: {'chips': ['YM2151 (ymfm)', '8-bit DAC'], 'rate': 62500, 'channels': 2, 'analogue_stage': "MAME's two gains, no filter"},
    video_model=lambda game: {'standard': 'arcade', 'visible_pixels': [496, 384], 'hz': 10000000 / (410 * 424), 'rotation': game.get('rotation', 0), 'display_aspect': '4:3'},
    board_text='Retro-Recomp System 24 model adapted from MAME (BSD-3-Clause)', revisions=revisions, routes=lambda *given: sega_cabinets.routes('sys24', *given, late=1300), controls=controls)
