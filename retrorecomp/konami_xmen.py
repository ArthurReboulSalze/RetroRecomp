"""The Konami 68000 board of X-Men for two and for four players, MAME's xmen.cpp (native/konami_machine/konami_board3.c)."""
from __future__ import annotations

from .konami_unit import Board, Unit


def audio_model(game: dict) -> dict:
    return {'chips': ['YM2151 (ymfm)', 'K054539 (after MAME), straight lines between its 48,000 samples a second', 'K054321 (after MAME)'], 'rate': 4000000 / 64,
            'channels': 2, 'analogue_stage': 'none: MAME\'s gains, no filter'}


UNIT = Unit(
    boards={'xmen': Board(0x100000, (0x110000,), 0x8000, 0xc000, 304, z80_ram_bytes=0x2000, banked=(0x8000, 0x20000), coin_frame=1100)},
    ports=('P1_P3', 'P2_P4', 'EEPROM'),
    native=tuple(f'konami_machine/{name}' for name in (
        'konami_board3.c', 'konami_layers.c', 'konami_layers.h', 'konami_volumes.h', 'er5911.c', 'er5911.h', 'k052109.c', 'k052109.h', 'k053247.c', 'k053247.h', 'k054321.c',
        'k054321.h', 'k054539.c', 'k054539.h')),
    regions={'maincpu': 'maincpu', 'audiocpu': 'audiocpu', 'k052109': 'tiles', 'k053246': 'sprites', 'k054539': 'k054539'},
    audio_model=audio_model)
