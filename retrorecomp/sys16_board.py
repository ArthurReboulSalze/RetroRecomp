"""The System 16A and 16B boards for the conversion: their files, their ROM boards, their sound processors. What both share with the System 18 is `sys16_project`."""
from __future__ import annotations

import random

from . import sys16_catalogue, sys16_project, ym_opm, z80_boards
from .arcade_game import ACTIONS
from .scan_levels import cps1_budget
from .sys16_project import Board

PORTS = ('SERVICE', 'P1', 'P2', 'DSW1', 'DSW2', 'P3', 'P4', 'UNUSED', 'BUTTONS1', 'BUTTONS2')         # sys16_board.c


def _images_16a(built: dict) -> dict:
    """A fixed map: the Z80 reads its first 32 KiB, and the tiles have another name."""
    images = {'maincpu': built['maincpu'], 'soundcpu': built['soundcpu'][:0x8000], 'tiles': built['gfx1'], 'sprites': built['sprites']}
    if 'upd7751' in built:
        images.update(speech_program=built['upd7751'], speech_data=built['upd7751data'])
    return images


SYSTEM_16A = Board(
    'SYS16_A', sys16_catalogue.unsupported_reason, ('sys16a_machine.c', 'mcs48/mcs48.c', 'mcs48/mcs48.h'), lambda size, encrypted: z80_boards.BoardZ80(0, swept=((0, 0x8000),), ram=((0xf800, 0x10000),)),
    ym_opm.stage, 'cps1_opm.cpp', 'cps1_opm.cpp ymfm/ymfm_opm.cpp', starts=frozenset(('init_generic', 'init_passsht16a', 'init_mjleague')),
    mappers=frozenset(('none', 'fd1094', 'fd1089a', 'fd1089b', 'i8751')), four_players=frozenset(('init_passsht16a',)), balls=frozenset(('init_mjleague',)), images=_images_16a)
SYSTEM_16B = Board(
    'SYS16_B', sys16_catalogue.unsupported_reason, ('sys16b_machine.c', 'upd7759/upd7759.c', 'upd7759/upd7759.h', 'sega_arcade/sega_math.c', 'sega_arcade/sega_math.h'),
    lambda size, encrypted: z80_boards.BoardZ80(0, swept=((0, 0x8000),), observed=((0x10000, size),) if size > 0x10000 else (), ram=((0xf800, 0x10000),), opcodes=encrypted),
    ym_opm.stage, 'cps1_opm.cpp', 'cps1_opm.cpp ymfm/ymfm_opm.cpp',
    rom_boards={'171-5358-small': 0, '171-5358': 1, '171-5521': 2, '171-5704': 3, '171-5797': 4},        # sys16_machine.h
    second_rom={'171-5704': (0x40000, 0x80000)},                                                         # sys16b_machine.c says when a game puts them elsewhere
    starts=frozenset(('init_timescan_5358_small', 'init_passshtj_5358', 'init_cencourt_5358', 'init_shinobi3_5358', 'init_shinobi4_5521', 'init_aliensyn7_5358_small',
                      'init_altbeas4_5521', 'init_exctleag_5358')),
    mappers=frozenset(('none', 'fd1094', 'fd1089a', 'fd1089b', 'mc8123', 'i8751')), four_players=frozenset(('init_passshtj_5358', 'init_cencourt_5358')),
    balls=frozenset(('init_exctleag_5358',)))


def board(game: dict) -> Board:
    return SYSTEM_16A if game['driver'] == 'segas16a' else SYSTEM_16B


def convertible(game: dict) -> str:
    return sys16_project.refusal(board(game), game)


def audio_model(game: dict) -> dict:
    if board(game) is SYSTEM_16A:
        return {'chips': ['YM2151 (ymfm)'] + ['uPD7751 (8048 after MAME, 8-bit converter)'] * game['speech'], 'rate': 62500, 'channels': 1,
                'analogue_stage': 'none: the gains of MAME\'s mixer'}
    return {'chips': ['YM2151 (ymfm)', 'uPD7759 (after MAME)'], 'rate': 62500, 'channels': 1,
            'analogue_stage': 'linear filters from the component values of MAME\'s netlist; amplifiers never saturate'}


# The speed of a trackball, in counts a frame at the end of the stick or with a key held. MAME's is 5 and its sensitivity 75 %: tried on a screen by nobody yet.
BALL_STEP = 8


def controls(game: dict) -> dict:
    """The trackballs and the bats of the three baseball games (the slots of sys16_board.c): (kind, player, slot, reversed, word 2 of the seat, minimum, maximum, centre,
    sensitivity, step). The cabinet's input test and pictures of the batter say what the switches are (docs/SEGA_SYSTEM16.md)."""
    if game['init'] not in board(game).balls:
        return {}
    reverse = {'ANALOGX1'} if game['init'] == 'init_exctleag_5358' else set()                                                    # MAME's PORT_REVERSE
    rows = [(f'ARCADE_TRACKBALL_{axis}', player, 2 * player + number, int(f'ANALOG{axis}{player + 1}' in reverse), 0, 0, 0, 0, 75, BALL_STEP)
            for player in range(2) for number, axis in enumerate('XY')]
    for player in range(2):
        if game['init'] == 'init_mjleague':
            rows.append(('ARCADE_SPRING', player, 4 + player, 1, 1, 0, 255, 0x80, 75, 64))                                        # the right stick pushed right swings
        else:
            rows += [('ARCADE_SPRING', player, 5 + 3 * player, 0, 1, 0, 3, 0, 5, 1),                                              # swing: right
                     ('ARCADE_SPRING', player, 6 + 3 * player, 1, 0, 1, 5, 3, 5, 1),                                              # the bat's height: up and down, the middle at rest
                     ('ARCADE_SPRING', player, 4 + 3 * player, 1, 1, 0, 5, 0, 5, 1)]                                              # bunt: left
    return {'analogs': rows}



BUTTON_1, BUTTON_2, START, COIN = (1 << ACTIONS[name] for name in ('button1', 'button2', 'start', 'coin'))


def baseball_walk(game: dict, identity: str, number: int, frames: int) -> str:
    """Two coins, Start, then both players' balls at random, the buttons that choose, and the bats: each swing passes its notches as the cabinet's lever does. The same on every PC."""
    rng, ball, rows, at = random.Random(f'sys16:{identity}:{number}'), [0] * 4, ['0 000 000'], 600
    for pads in (f'{COIN:03x} 000', f'{COIN:03x} 000', f'{START:03x} 000'):
        rows += [f'{at} {pads}', f'{at + 8} 000 000']
        at += 120
    while at < frames:
        words = []
        for slot in range(4):
            ball[slot] = (ball[slot] + rng.choice((0, 0, rng.randint(-120, 120)))) & 0xffff
            words.append(f'a{slot}={ball[slot]}')
        pads = [sum(bit for bit, odds in ((BUTTON_1, 0.35), (BUTTON_2, 0.1)) if rng.random() < odds) for _ in range(2)]
        if game['init'] != 'init_mjleague':
            words += [f'a{6 + 3 * player}={rng.randint(1, 5)}' for player in range(2)]                            # the bats' height
        rows += [f'{at} {pads[0]:03x} {pads[1]:03x} ' + ' '.join(words), f'{at + 8} 000 000']
        at += rng.randint(12, 40)
        if rng.random() < 0.5:
            swings = [(4, 5, (0x40, 0, 0x40, 0x80))] if game['init'] == 'init_mjleague' else [(5, 8, (1, 2, 3, 0))] if rng.random() < 0.9 else [(4, 7, (1, 2, 3, 3, 3, 3, 3, 3, 0))]
            for one, two, places in swings:
                for place in places:
                    rows.append(f'{at} 000 000 a{one}={place} a{two}={place}')
                    at += 2 if len(places) < 5 else 12
            at += rng.randint(4, 30)
        if rng.random() < 0.02:                     # a coin and Start now and then: the end of the innings asks for them
            rows += [f'{at} {COIN:03x} 000', f'{at + 8} {START:03x} 000', f'{at + 16} 000 000']
            at += 30
    return '\n'.join(row for row in rows if int(row.split()[0]) < frames) + '\n'


def routes(game: dict, identity: str, level: str, frames: int) -> list[tuple[str, int, str]]:
    """The arcade player's pad routes, or the same three kinds with the trackballs and the bats. A match starts about 3,200 frames after the power: the play route is longer for it."""
    if game['init'] not in board(game).balls:
        from .arcade_conversion import pad_routes
        return pad_routes(MACHINE, game, identity, level, frames)
    budget, play = cps1_budget(level), max(frames, 7200)
    rows = [('attract', play, '0 000 000\n')] if budget['attract'] else []
    rows.append(('play', play, baseball_walk(game, identity, 0, play)))
    return rows + [(f'long-{number}', budget['route_frames'], baseball_walk(game, identity, number, budget['route_frames'])) for number in range(1, budget['route_count'] + 1)]


MACHINE = sys16_project.machine('sys16', 'System 16', 7, sys16_catalogue, board, PORTS, audio_model,
                                lambda game: 60.0 if board(game) is SYSTEM_16A else 6293700 / 104800, controls, routes)
