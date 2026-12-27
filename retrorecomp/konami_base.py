"""The Konami 68000 boards of MAME's tmnt.cpp: M.I.A. and Teenage Mutant Ninja Turtles (native/konami_machine/konami_board1.c).

These two boards store their graphics another way round than the chips receive them: they swap the data lines (packed pixels to planes) and the address lines of the
sprite ROMs, after MAME's src/mame/konami/tmnt.cpp (BSD-3-Clause, copyright-holders: Nicola Salmoria; see licenses/konami-machine.md).
"""
from __future__ import annotations

from array import array
import sys

from .konami_unit import Board, Unit


def _words(data: bytes) -> array:
    words = array('I', data)
    if words.itemsize != 4:
        raise ValueError('No 32-bit array on this platform.')
    if sys.byteorder == 'big':
        words.byteswap()
    return words


def _bytes(words: array) -> bytes:
    if sys.byteorder == 'big':
        words = array('I', words)
        words.byteswap()
    return words.tobytes()


# The bit of the packed 32-bit word (little-endian) that each bit of the planar word takes, from bit 31 down.
_PLANAR = (31, 27, 23, 19, 15, 11, 7, 3, 30, 26, 22, 18, 14, 10, 6, 2, 29, 25, 21, 17, 13, 9, 5, 1, 28, 24, 20, 16, 12, 8, 4, 0)


def chunky_to_planar(data: bytes) -> bytes:
    """Eight packed 4-bit pixels to four planes of a byte, word by word."""
    target = {source: 31 - position for position, source in enumerate(_PLANAR)}
    tables = [[sum(1 << target[8 * lane + bit] for bit in range(8) if value >> bit & 1) for value in range(256)] for lane in range(4)]
    a, b, c, d = (data[lane::4] for lane in range(4))
    t0, t1, t2, t3 = tables
    return _bytes(array('I', [t0[w] | t1[x] | t2[y] | t3[z] for w, x, y, z in zip(a, b, c, d)]))


def _reorder(words: array, block: int, order_of) -> array:
    """Each block of `block` words read in the order `order_of(block start)` gives."""
    out = array('I', bytes(4 * len(words)))
    for start in range(0, len(words), block):
        part = words[start:start + block]
        out[start:start + block] = array('I', [part[index] for index in order_of(start)])
    return out


def mia_sprites(data: bytes) -> bytes:
    """The address lines of the M.I.A. sprite ROMs (data already in planes): the low eight, in two ways."""
    def pick(bits):
        return [sum((address >> bit & 1) << 7 - position for position, bit in enumerate(bits)) for address in range(256)]
    common, last = pick((6, 4, 2, 1, 0, 7, 5, 3)), pick((7, 6, 4, 2, 1, 0, 5, 3))
    return _bytes(_reorder(_words(data), 256, lambda start: last if start & 0x3c000 == 0x3c000 else common))


# For each sprite size class of the address PROM, the source of each of the ten low address lines (from the schematics, through MAME).
_TMNT_LINES = ((3, 3, 3, 3, 3, 3, 3, 3), (0, 0, 5, 5, 5, 5, 5, 5), (1, 1, 0, 0, 0, 7, 7, 7), (2, 2, 1, 1, 1, 0, 0, 9), (4, 4, 2, 2, 2, 1, 1, 0),
               (5, 6, 4, 4, 4, 2, 2, 1), (6, 5, 6, 6, 6, 4, 4, 2), (7, 7, 7, 7, 8, 6, 6, 4), (8, 8, 8, 8, 7, 8, 8, 6), (9, 9, 9, 9, 9, 9, 9, 8))


def tmnt_sprites(data: bytes, prom: bytes) -> bytes:
    """The address lines of the Teenage Mutant Ninja Turtles sprite ROMs, chosen by the board's address PROM."""
    tables = [[sum((address >> _TMNT_LINES[line][entry] & 1) << line for line in range(10)) for address in range(1024)] for entry in range(8)]
    return _bytes(_reorder(_words(data), 1024, lambda start: tables[prom[start >> 11 & 0xff] & 7]))      # one PROM entry for 2,048 words


def wire(game: dict, regions: dict) -> dict:
    planes = {'k052109': chunky_to_planar(regions['k052109'])}
    sprites = chunky_to_planar(regions['k051960'])
    return {**regions, **planes, 'k051960': mia_sprites(sprites) if game['board'] == 'mia' else tmnt_sprites(sprites, regions['proms'])}


def audio_model(game: dict) -> dict:
    chips = ['YM2151 (ymfm)', 'K007232 (after MAME)']
    if game['board'] == 'tmnt':
        chips += ['uPD7759 (after MAME)', 'title music ROM and YM3014']
    return {'chips': chips, 'rate': 3579545 / 64, 'channels': 2, 'analogue_stage': 'none: MAME\'s gains, no filter'}


UNIT = Unit(
    boards={'mia': Board(0x40000, (0x040000, 0x060000), 0x8000, 0x8000, 304), 'tmnt': Board(0x60000, (0x060000,), 0x8000, 0x8000, 312)},
    ports=('COINS', 'P1', 'P2', 'P3', 'P4', 'DSW1', 'DSW2', 'DSW3'),
    native=('konami_machine/konami_board1.c', 'konami_machine/k007232.c', 'konami_machine/k051960.c', 'konami_machine/k051960.h', 'konami_machine/k052109.c',
            'konami_machine/k052109.h', 'upd7759/upd7759.c', 'upd7759/upd7759.h'),
    regions={'maincpu': 'maincpu', 'audiocpu': 'audiocpu', 'k052109': 'tiles', 'k051960': 'sprites', 'k007232': 'k007232', 'upd': 'upd', 'title': 'title'},
    audio_model=audio_model, wire=wire, include=('upd7759',))
