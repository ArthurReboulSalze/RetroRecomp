"""The Konami 68000 boards of MAME's tmnt2.cpp: Punk Shot, Thunder Cross II, Lightning Fighters, Bells & Whistles, Sunset Riders, Turtles in Time
(native/konami_machine/konami_board2.c)."""
from __future__ import annotations

from .konami_unit import Board, Unit


def audio_model(game: dict) -> dict:
    return {'chips': ['YM2151 (ymfm)', 'K053260 (after MAME)'], 'rate': 3579545 / 64, 'channels': 2, 'analogue_stage': 'none: MAME\'s gains, no filter'}


UNIT = Unit(
    boards={'punkshot': Board(0x40000, (0x080000,), 0x8000, 0xf000, 288), 'thndrx2': Board(0x40000, (0x100000,), 0xf000, 0xf000, 288),
            'lgtnfght': Board(0x40000, (0x090000,), 0x8000, 0x8000, 320), 'blswhstl': Board(0x80000, (0x204000,), 0xf000, 0xf000, 320),
            'ssriders': Board(0xc0000, (0x104000,), 0xf000, 0xf000, 288), 'tmnt2': Board(0x100000, (0x104000,), 0xf000, 0xf000, 304)},
    ports=('COINS', 'P1', 'P2', 'P3', 'P4', 'DSW1', 'DSW2', 'DSW3', 'EEPROM', 'DSW1_DSW2', 'COINS_DSW3', 'P1_P2', 'P3_P4', 'P1_COINS', 'P2_EEPROM'),
    native=tuple(f'konami_machine/{name}' for name in (
        'konami_board2.c', 'konami_layers.c', 'konami_layers.h', 'konami_zoom.h', 'er5911.c', 'er5911.h', 'k051960.c', 'k051960.h', 'k052109.c', 'k052109.h', 'k053245.c',
        'k053245.h', 'k053260.c', 'k053260.h', 'k054000.c', 'k054000.h')),
    regions={'maincpu': 'maincpu', 'audiocpu': 'audiocpu', 'k052109': 'tiles', 'k051960': 'sprites', 'k053245': 'sprites', 'k053260': 'k053260'},
    audio_model=audio_model)
