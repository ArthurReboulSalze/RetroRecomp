"""Mitchell's Kabuki board on the shared arcade player and conversion loop (docs/ARCADE_PLAYER.md): one `ArcadeMachine`.

One Z80 runs the game and its sound: it comes from `z80_boards`, which keeps a view of its own for the instruction fetches. The board model is
native/mitchell_machine, the YM2413 is ymfm's (`ym_opll`), the MSM6295 and the 93C46 are the CPS-1's. ROM data only goes to the private build folder, and
the numbers of the decryption never go into a game: the conversion undoes it.
"""
from __future__ import annotations

from pathlib import Path

from . import arcade_hints, arcade_regions, board_places, cps1_kabuki, konami_routes, mitchell, mitchell_catalogue, ym_opll, z80_boards
from .arcade_machine import ArcadeMachine, Build, CpuRow
from .conversion_common import write_if_changed
from .neogeo_build import GEOLITH_REV, pinned_dependency
from .paths import ASSETS

PROGRAM_BYTES, FIXED, BANKS, BANK = 0x50000, 0x8000, 0x10000, 0x4000            # 32 KiB, a hole of as much, 16 banks of 16 KiB
PORTS = ('SYS0', 'IN0', 'IN1', 'IN2')
IMAGES = ('chars', 'sprites', 'oki', 'eeprom')                                  # the catalogue's regions a game carries as they are
NATIVE_FILES = (*(f'mitchell_machine/{name}' for name in ('mitchell_board.c', 'mitchell_board.h', 'mitchell_video.c', 'mitchell_video.h', 'mitchell_arcade.c')),
                'cps1_oki.c', 'cps1_oki.h', 'cps1_eeprom.c', 'cps1_eeprom.h')
# The whole program is swept, at every byte. The work RAM may run code too (Super Pang copies some there): it follows what a run saw, guarded by the live bytes.
CPU = z80_boards.BoardZ80(0, swept=((0, FIXED), (BANKS, PROGRAM_BYTES)), ram=((0xe000, 0x10000),), opcodes=True)
# These two games open on a menu of the operator (game information, analyser, test program), silent, and wait there: the second player's Start begins the game. The
# game leaves it by itself after each start (Arthur, 22 December 2026): the board knows the menu by the FNV-1a of the tile numbers on the screen, the same in both games
# (docs/MITCHELL.md), and presses that Start.
MENU_FIRST = {'qtono1': 0xeac17035, 'qsangoku': 0xeac17035}


def refusal(game: dict) -> str:
    """Why the set cannot be converted, or nothing."""
    return mitchell_catalogue.unsupported_reason(game)


def descriptor(game: dict) -> str:
    """Plain key/value text read by the C runtime."""
    lines = ['mitchell-board 1', 'set ' + game['set'], f'battery {int(game["board"] == "pangnv")}', f'dials {int(game["dials"])}']
    if game['set'] in MENU_FIRST:
        mask = next(mask for mask, kind, _ in game['inputs']['IN2']['inputs'] if kind == 'start2')
        lines += [f'menu {MENU_FIRST[game["set"]]}', f'leave_menu IN2 {mask}']
    lines += [f'input {port} {game["inputs"][port]["default"]}' for port in sorted(game['inputs'])]
    return '\n'.join(lines) + '\n'


def segments() -> tuple[tuple[int, int, int], ...]:
    """(place in the program ROM, address the Z80 gives there, bytes) of what the Kabuki decodes: the fixed half, then each bank at 0x8000."""
    return ((0, 0, FIXED), *((place, 0x8000, BANK) for place in range(BANKS, PROGRAM_BYTES, BANK)))


def views(game: dict, program: bytes) -> tuple[bytes, bytes]:
    """(the program as an instruction fetch sees it, as a data read sees it). The Kabuki takes the address the Z80 gives: every bank is decoded at 0x8000. A set
    whose dump holds the instructions already decrypted has them after the data."""
    if game['kabuki'] is None:
        if len(program) != 2 * PROGRAM_BYTES:
            raise ValueError(f'Mitchell: the program of {game["set"]} has not the size of its two views.')
        return program[PROGRAM_BYTES:], program[:PROGRAM_BYTES]
    if len(program) != PROGRAM_BYTES:
        raise ValueError(f'Mitchell: the program of {game["set"]} has not its size.')
    opcodes, data = bytearray(program), bytearray(program)
    for place, base, length in segments():
        part = cps1_kabuki.decode(program[place:place + length], {**game['kabuki'], 'base': base, 'length': length})
        opcodes[place:place + length], data[place:place + length] = part
    return bytes(opcodes), bytes(data)


def images(found, game: dict) -> dict[str, bytes]:
    """The regions of a set (mitchell.read_set), read again from the player's archive and checked again, and the board's description."""
    built = arcade_regions.assemble(game, arcade_regions.members(found, mitchell_catalogue.LABEL), mitchell_catalogue.LABEL)
    opcodes, data = views(game, built['maincpu'])
    return {'program': data, 'opcodes': opcodes, **{name: built[name] for name in IMAGES if name in built}, 'board': descriptor(game).encode('ascii')}


def prepare(project: Path, found, game: dict, observations: dict) -> Build:
    """The board's sources for `arcade_conversion`: the library `board`, and what the game carries."""
    project = Path(project)
    regions = images(found, game)
    geolith = pinned_dependency('geolith-libretro', 'https://github.com/libretro/geolith-libretro.git', GEOLITH_REV)
    for name in NATIVE_FILES:
        target = project / name
        target.parent.mkdir(parents=True, exist_ok=True)
        write_if_changed(target, (ASSETS / 'native' / name).read_bytes())
    ym_opll.stage(project, pinned_dependency('ymfm', ym_opll.REPOSITORY, ym_opll.REVISION))
    z80_boards.stage(project, (CPU,), geolith)
    analysis = {'z80': z80_boards.generate(project, CPU, geolith, regions['program'], observations.get('z80'), regions['opcodes'])}
    sources = ' '.join(name for name in NATIVE_FILES if name.endswith('.c'))
    cmake = z80_boards.cmake((CPU,)) + f'''add_library(board STATIC {sources} {' '.join(ym_opll.SOURCES)})
target_include_directories(board PRIVATE . mitchell_machine ymfm)
target_link_libraries(board PUBLIC z80_cpu0)
'''
    return Build(analysis, cmake, regions, tuple(project / name for name in (*NATIVE_FILES, *ym_opll.NATIVE_FILES, 'z80_board_cpu.c')),
                 (('z80.c', (geolith / 'src/z80/z80.c').read_text(encoding='utf-8').split('*/', 1)[0] + '*/'),))


def coin_frame(game: dict) -> int:
    """When a route's first coin falls. The sets with dials show their warning longer and drop a Start pressed during it, and only their first player has a coin."""
    return 900 if game['analogue'] else 600


def turned(script: str) -> str:
    """A pad route for a game with dials: the left and right of each player also turn that player's dial, a step a row."""
    places, rows = [0, 0], []
    for line in script.splitlines():
        frame, *words = line.split()
        for seat, word in enumerate(words[:2]):
            places[seat] += 24 * (bool(int(word, 16) & konami_routes.RIGHT) - bool(int(word, 16) & konami_routes.LEFT))
        rows.append(f'{frame} {" ".join(words)} a0={places[0] & 0xffff} a1={places[1] & 0xffff}\n')
    return ''.join(rows)


def routes(game: dict, identity: str, level: str, frames: int) -> list[tuple[str, int, str]]:
    rows = konami_routes.routes(game, identity, level, frames, coin_frame(game))
    return [(name, length, turned(script)) for name, length, script in rows] if game['analogue'] else rows


def controls(game: dict) -> dict:
    """Block Block's dials: slot 0 the first player's, 1 the second's."""
    return {'analogs': [('ARCADE_DIAL', c['player'] - 1, c['channel'], int(c['reverse']), 0, c['min'], c['max'], c['default'], c['sensitivity'], c['key_delta'])
                        for c in game['analogue']]}


def revisions() -> dict:
    return {'mame_revision': mitchell_catalogue.MAME_REVISION, 'cpu_cores_revision': GEOLITH_REV, 'ymfm_revision': ym_opll.REVISION,
            'native_cpu': 'guarded Z80 at every byte of its program ROM'}


def audio_model(game: dict) -> dict:
    return {'chips': ['YM2413 (ymfm)', 'MSM6295 (after MAME), straight lines between its 7,576 samples a second'], 'rate': 4000000 / 72, 'channels': 1,
            'analogue_stage': "none: MAME's gains, no filter"}


MACHINE = ArcadeMachine(
    system='mitchell', label='Mitchell', state_number=18, read_set=mitchell.read_set, game=lambda found: mitchell_catalogue.by_set()[found.set_name],
    refusal=refusal, cpus=lambda game: (CpuRow('main', 'Z80'),), prepare=prepare,
    merge=lambda known, new: board_places.merge(known, new, ()), hints=lambda identity: arcade_hints.document('mitchell', identity, ('z80',)), ports=PORTS,
    dips=mitchell_catalogue.dips, audio_model=audio_model,
    video_model=lambda game: {'standard': 'arcade', 'visible_pixels': [384, 240], 'hz': 57.42, 'rotation': game['rotation'], 'display_aspect': '4:3'},
    board_text='Retro-Recomp Mitchell board adapted from MAME (BSD-3-Clause)', revisions=revisions, routes=routes, controls=controls)
