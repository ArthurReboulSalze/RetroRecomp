"""The System 16A and 16B boards for the conversion: their files, their ROM boards, their sound processors. What both share with the System 18 is `sys16_project`."""
from __future__ import annotations

from . import sys16_catalogue, sys16_project, ym_opm, z80_boards
from .sys16_project import Board

PORTS = ('SERVICE', 'P1', 'P2', 'DSW1', 'DSW2', 'P3', 'P4')         # sys16_board.c


def _images_16a(built: dict) -> dict:
    """A fixed map: the Z80 reads its first 32 KiB, and the tiles have another name."""
    images = {'maincpu': built['maincpu'], 'soundcpu': built['soundcpu'][:0x8000], 'tiles': built['gfx1'], 'sprites': built['sprites']}
    if 'upd7751' in built:
        images.update(speech_program=built['upd7751'], speech_data=built['upd7751data'])
    return images


SYSTEM_16A = Board(
    'SYS16_A', sys16_catalogue.unsupported_reason, ('sys16a_machine.c', 'mcs48/mcs48.c', 'mcs48/mcs48.h'), lambda size, encrypted: z80_boards.BoardZ80(0, swept=((0, 0x8000),), ram=((0xf800, 0x10000),)),
    ym_opm.stage, 'cps1_opm.cpp', 'cps1_opm.cpp ymfm/ymfm_opm.cpp', starts=frozenset(('init_generic', 'init_passsht16a')),
    mappers=frozenset(('none', 'fd1094', 'fd1089a', 'fd1089b', 'i8751')), four_players=frozenset(('init_passsht16a',)), images=_images_16a)
SYSTEM_16B = Board(
    'SYS16_B', sys16_catalogue.unsupported_reason, ('sys16b_machine.c', 'upd7759/upd7759.c', 'upd7759/upd7759.h', 'sega_arcade/sega_math.c', 'sega_arcade/sega_math.h'),
    lambda size, encrypted: z80_boards.BoardZ80(0, swept=((0, 0x8000),), observed=((0x10000, size),) if size > 0x10000 else (), ram=((0xf800, 0x10000),), opcodes=encrypted),
    ym_opm.stage, 'cps1_opm.cpp', 'cps1_opm.cpp ymfm/ymfm_opm.cpp',
    rom_boards={'171-5358-small': 0, '171-5358': 1, '171-5521': 2, '171-5704': 3, '171-5797': 4},        # sys16_machine.h
    starts=frozenset(('init_timescan_5358_small', 'init_passshtj_5358', 'init_cencourt_5358', 'init_shinobi3_5358', 'init_shinobi4_5521', 'init_aliensyn7_5358_small',
                      'init_altbeas4_5521')),
    mappers=frozenset(('none', 'fd1094', 'fd1089a', 'fd1089b', 'mc8123', 'i8751')), four_players=frozenset(('init_passshtj_5358', 'init_cencourt_5358')))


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


MACHINE = sys16_project.machine('sys16', 'System 16', 7, sys16_catalogue, board, PORTS, audio_model,
                                lambda game: 60.0 if board(game) is SYSTEM_16A else 6293700 / 104800)
