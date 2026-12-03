"""The System 18 board for the conversion: its files, its ROM boards, its sound processor. What it shares with the System 16 is `sys16_project`."""
from __future__ import annotations

from . import sys16_project, sys18_catalogue, ym_opn, z80_boards
from .sys16_project import Board

PORTS = ('SERVICE', 'P1', 'P2', 'COINAGE', 'DSW', 'P3', 'EXP3', 'EXP4', 'EXSERVICE')         # sys16_board.c, in its order
SYSTEM_18 = Board(
    'SYS16_18', sys18_catalogue.unsupported_reason, ('sys18_machine.c', 'sega_arcade/sega_io_5296.c', 'sega_arcade/sega_io_5296.h', 'sega_arcade/sega_vdp18.c', 'sega_arcade/sega_vdp18.h', 'rf5c68/rf5c68.c',
                 'rf5c68/rf5c68.h'),
    # 40 KiB of program, banks of 8 KiB over the whole ROM, 8 KiB of RAM.
    lambda size, encrypted: z80_boards.BoardZ80(0, swept=((0, 0xa000),), observed=((0xa000, size),), ram=((0xe000, 0x10000),)),
    ym_opn.stage, 'ym_opn/ym_opn.cpp', fm_cmake=ym_opn.cmake, fm_links='ym_opn',
    rom_boards={'171-5873': 0, '171-5874': 1, '171-5987': 2, '837-7525': 3},                                # sys18_machine.c
    starts=frozenset(('init_hamaway', 'init_ddcrew4p')), mappers=frozenset(('none', 'fd1094', 'fd1094+i8751')), four_players=frozenset(('init_ddcrew4p',)))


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
    mask, common = CHUTES.get(game['input'], (0, 0))
    return {'when': [('SERVICE', 0, 'coin', 0x01, 'DSW', mask, common), ('SERVICE', 0, 'coin', 0x80, 'DSW', mask, mask ^ common)]} if mask else {}


MACHINE = sys16_project.machine('sys18', 'System 18', 8, sys18_catalogue, board, PORTS, audio_model, lambda game: 57.23, controls)
