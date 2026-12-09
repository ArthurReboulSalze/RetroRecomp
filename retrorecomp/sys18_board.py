"""The System 18 board for the conversion: its files, its ROM boards, its sound processor. What it shares with the System 16 is `sys16_project`."""
from __future__ import annotations

import random
from dataclasses import replace

from . import sys16_project, sys18_catalogue, ym_opn, z80_boards
from .arcade_game import ACTIONS
from .scan_levels import cps1_budget
from .sys16_project import Board

PORTS = ('SERVICE', 'P1', 'P2', 'COINAGE', 'DSW', 'P3', 'EXP3', 'EXP4', 'EXSERVICE')         # sys16_board.c, in its order
SYSTEM_18 = Board(
    'SYS16_18', sys18_catalogue.unsupported_reason, ('sys18_machine.c', 'sega_arcade/sega_io_5296.c', 'sega_arcade/sega_io_5296.h', 'sega_arcade/sega_vdp18.c', 'sega_arcade/sega_vdp18.h', 'rf5c68/rf5c68.c',
                 'rf5c68/rf5c68.h'),
    # 40 KiB of program, banks of 8 KiB over the whole ROM, 8 KiB of RAM.
    lambda size, encrypted: z80_boards.BoardZ80(0, swept=((0, 0xa000),), observed=((0xa000, size),), ram=((0xe000, 0x10000),)),
    ym_opn.stage, 'ym_opn/ym_opn.cpp', fm_cmake=ym_opn.cmake, fm_links='ym_opn',
    rom_boards={'171-5873': 0, '171-5874': 1, '171-5987': 2, '837-7525': 3},                                # sys18_machine.c
    starts=frozenset(('init_hamaway', 'init_ddcrew4p', 'init_lghost')), mappers=frozenset(('none', 'fd1094', 'fd1094+i8751')), four_players=frozenset(('init_ddcrew4p',)),
    guns=frozenset(('init_lghost',)))


def board(game: dict) -> Board:
    return SYSTEM_18


def convertible(game: dict) -> str:
    return sys16_project.refusal(SYSTEM_18, game)


def audio_model(game: dict) -> dict:
    return {'chips': ['two YM3438 (ymfm)', 'RF5C68 (after MAME)'], 'rate': 500000 / 9, 'channels': 1, 'analogue_stage': 'none: the gains of MAME\'s mixer'}


# Coin slot 1 (SERVICE bit 0) is player 1's with the « Common » chutes and player 3's with the « Individual » ones, where player 1 has bit 7: by MAME's input ports, the mask of
# the switch « Coin Chute » (port DSW) and its value for « Common ». MAME says it of mwalk and mwalka (PORT_CONDITION), not of ddcrew3p, whose player 1 has bit 7 alone there: tried on
# 3 December 2026, the game ignores that bit with the cabinet's own setting (Common), in MAME as here, and its player 1 had no coin.
# Player 3 keeps slot 1 with both settings: with « Common » the credits are everyone's.
CHUTES = {'segas18:ddcrew3p': (0x04, 0x04), 'segas18:mwalk': (0x20, 0x20), 'segas18:mwalka': (0x20, 0x00)}


def controls(game: dict) -> dict:
    if game['init'] in SYSTEM_18.guns:          # no Start button: the trigger starts
        return {'guns': 3, 'start_is_button1': True}
    mask, common = CHUTES.get(game['input'], (0, 0))
    return {'when': [('SERVICE', 0, 'coin', 0x01, 'DSW', mask, common), ('SERVICE', 0, 'coin', 0x80, 'DSW', mask, mask ^ common)]} if mask else {}



GUNS = range(3)
BUTTON_1, BUTTON_2, COIN = (1 << ACTIONS[name] for name in ('button1', 'button2', 'coin'))


def _line(at: int, pads, aims) -> str:
    return ' '.join((str(at), *(f'{pad:03x}' for pad in pads), *(f'g{gun}={x},{y}' for gun, (x, y) in enumerate(aims))))


def gun_setting(game: dict) -> list[str] | None:
    """The rows that set the guns of a set that has them, None for the others. The game leaves the adjustment within 20 frames of the last row and shows its presentation
    about 70 frames later; the work RAM then holds the setting (the window's save file keeps it)."""
    return _adjustment() if game['init'] in SYSTEM_18.guns else None


def _adjustment() -> list[str]:
    """What Laser Ghost asks at its first start, its work RAM being blank: « GUN ADJUSTMENT ». Each gun in turn: a first pull, then one at each of the two circles; then the two
    special weapon buttons together."""
    low, high, none, rows, at = (8, 8), (312, 216), (0, 0, 0), [_line(0, (0, 0, 0), [(8, 8)] * 3)], 400
    for gun in GUNS:
        pull = tuple(BUTTON_1 if gun == one else 0 for one in GUNS)
        for aim in (low, low, high):
            rows += [_line(at, none, [aim] * 3), _line(at + 40, pull, [aim] * 3), _line(at + 48, none, [aim] * 3)]
            at += 100
    return rows + [_line(at, (BUTTON_2, BUTTON_2, 0), [high] * 3), _line(at + 12, none, [high] * 3)]


def gun_walk(identity: str, number: int, frames: int) -> str:
    """The setting, a coin for each player, the triggers that start the game, then three guns at random. The same on every PC, like every route."""
    rng, rows, at = random.Random(f'sys18:{identity}:{number}'), _adjustment(), 1500
    middle = [(160, 112)] * 3
    for pads in (COIN, BUTTON_1, BUTTON_1, BUTTON_1, BUTTON_1):
        rows += [_line(at, (pads,) * 3, middle), _line(at + 8, (0, 0, 0), middle)]
        at += 160
    while at < frames:
        pads = [sum(bit for bit, odds in ((BUTTON_1, 0.75), (BUTTON_2, 0.04)) if rng.random() < odds) for _ in GUNS]
        rows.append(_line(at, pads, [(rng.randrange(320), rng.randrange(224)) for _ in GUNS]))
        at += rng.randint(20, 70)
        if rng.random() < 0.06:                     # a coin and a trigger now and then: a continue screen would stop the route
            rows += [_line(at, (COIN,) * 3, middle), _line(at + 8, (0, 0, 0), middle), _line(at + 40, (BUTTON_1,) * 3, middle), _line(at + 48, (0, 0, 0), middle)]
            at += 60
    return '\n'.join(row for row in rows if int(row.split()[0]) < frames) + '\n'


def routes(game: dict, identity: str, level: str, frames: int) -> list[tuple[str, int, str]]:
    """The arcade player's pad routes, or for a set with guns the same three kinds, its guns set first."""
    if game['init'] not in SYSTEM_18.guns:
        from .arcade_conversion import pad_routes
        return pad_routes(MACHINE, game, identity, level, frames)
    budget, play = cps1_budget(level), max(frames, 3600)
    rows = [('attract', play, '\n'.join(gun_setting(game)) + '\n')] if budget['attract'] else []
    rows.append(('play', play, gun_walk(identity, 0, play)))
    return rows + [(f'long-{number}', budget['route_frames'], gun_walk(identity, number, budget['route_frames'])) for number in range(1, budget['route_count'] + 1)]


MACHINE = replace(sys16_project.machine('sys18', 'System 18', 8, sys18_catalogue, board, PORTS, audio_model, lambda game: 57.23, controls, routes),
                  gun_setting=gun_setting)          # D49: a gun set (Laser Ghost) starts calibrated
