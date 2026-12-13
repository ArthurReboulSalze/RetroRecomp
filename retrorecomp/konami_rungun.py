"""The Konami 68000 board of Run and Gun and Slam Dunk on one screen, MAME's rungun.cpp (native/konami_machine/konami_board4.c).

MAME's names of its regions: `soundcpu`, `gfx1` (the 053936's tiles), `k055673` (its sprites) and `gfx3` (the text layer).
"""
from __future__ import annotations

from .konami_unit import Board, Unit


def audio_model(game: dict) -> dict:
    return {'chips': ['two K054539 (after MAME), the music one at 0.6, its timer driving the Z80\'s NMI', 'K054321 (after MAME)'], 'rate': 48000,
            'channels': 2, 'analogue_stage': 'none: four times MAME\'s gains (a chosen level), no filter'}


def dips(game: dict) -> list[dict]:
    """Not « Monitors » (one window here: at 2 the board shows two pictures in turn), nor the bits MAME names for its own developers."""
    return [row for row in game['switches'] if row['name'] != 'Monitors' and not row['name'].endswith(('(Unknown)', '(DEBUG)'))]


UNIT = Unit(
    # Bank 0 of the sound ROM starts at 0x10000. The version screen ends near frame 1,300.
    boards={'rng': Board(0x300000, (0x380000,), 0x8000, 0xc000, 416, work_bytes=0x20000, z80_ram_bytes=0x2000, banked=(0x10000, 0x30000), coin_frame=1400)},
    ports=('SYSTEM', 'DSW', 'P1', 'P2', 'P3', 'P4'),
    native=tuple(f'konami_machine/{name}' for name in (
        'konami_board4.c', 'konami_volumes.h', 'er5911.c', 'er5911.h', 'k053247.c', 'k053247.h', 'k053936.h', 'k054321.c', 'k054321.h', 'k054539.c', 'k054539.h')),
    regions={'maincpu': 'maincpu', 'soundcpu': 'audiocpu', 'gfx1': 'roz', 'k055673': 'sprites', 'k054539': 'k054539', 'gfx3': 'text'},
    audio_model=audio_model, dips=dips)
