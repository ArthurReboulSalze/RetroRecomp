"""Assemble the memory regions of a Konami 68000 board and its description for the runtime.

The load operations are `arcade_regions`'. Two boards store their graphics another way round than the chips receive them: the M.I.A. and
Teenage Mutant Ninja Turtles boards swap the data lines (packed pixels to planes) and the address lines of the sprite ROMs, after MAME's
src/mame/konami/tmnt.cpp (BSD-3-Clause, copyright-holders: Nicola Salmoria; see licenses/konami-machine.md). The regions written here are
what the chips see. Nothing is written beside the ROMs. Run and Gun names its regions after MAME's rungun.cpp: `soundcpu`, `gfx1` (the
053936's tiles), `k055673` (its sprites) and `gfx3` (the text layer).
"""
from __future__ import annotations
from array import array
import hashlib
from pathlib import Path
import sys
from zipfile import ZipFile

from . import arcade_regions, konami_catalogue

# The files of a board folder and the catalogue region each one holds.
TILES, SPRITES = 'tiles', 'sprites'
RUNTIME_REGIONS = {'maincpu': 'maincpu', 'audiocpu': 'audiocpu', 'k052109': TILES, 'k051960': SPRITES, 'k053245': SPRITES, 'k053246': SPRITES,
                   'k007232': 'k007232', 'k053260': 'k053260', 'k054539': 'k054539', 'upd': 'upd', 'title': 'title',
                   'soundcpu': 'audiocpu', 'gfx1': 'roz', 'k055673': SPRITES, 'gfx3': 'text'}


def member_bytes(game_set) -> dict:
    """Re-read the identified members; contents must still match the identity."""
    return arcade_regions.members(game_set, 'Konami')


def assemble(game: dict, files: dict) -> dict:
    """{region tag: bytes as MAME's loader lays them out}; the EEPROM region is not one of them."""
    return arcade_regions.assemble({**game, 'regions': [region for region in game['regions'] if region['tag'] != 'eeprom']}, files, 'Konami')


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


def chip_regions(game: dict, regions: dict) -> dict:
    """{runtime file: bytes}: the assembled regions as the chips receive them."""
    regions = dict(regions)
    if game['board'] in ('mia', 'tmnt'):
        regions['k052109'] = chunky_to_planar(regions['k052109'])
        sprites = chunky_to_planar(regions['k051960'])
        regions['k051960'] = mia_sprites(sprites) if game['board'] == 'mia' else tmnt_sprites(sprites, regions['proms'])
    return {RUNTIME_REGIONS[tag]: data for tag, data in regions.items() if tag in RUNTIME_REGIONS}


def eeprom_bytes(game_set) -> bytes:
    """The starting contents of the board's EEPROM when the player's archive has them (read again, checked again), or nothing: a blank chip."""
    record = getattr(game_set, 'eeprom', None)
    if record is None:
        return b''
    with ZipFile(record['archive']) as archive:
        data = archive.read(record['archive_path'])
    if hashlib.sha256(data).hexdigest() != record['sha256'] or len(data) != 128:
        raise ValueError('The Konami EEPROM file changed after identification.')
    return data


def descriptor(game: dict) -> str:
    """Plain key/value text read by the C runtime."""
    lines = ['konami-board 1', 'set ' + game['set'], 'board ' + game['board'], f'rotation {game["rotation"]}', f'players {game["players"]}']
    lines += [f'input {port} {game["inputs"][port]["default"]}' for port in sorted(game['inputs']) if port != 'EEPROMOUT']
    return '\n'.join(lines) + '\n'


def write_board(directory: Path, game_set, game: dict | None = None) -> dict:
    """The board folder of a set: one file a region and `board.txt`."""
    game = game or konami_catalogue.by_set()[game_set.set_name]
    files = chip_regions(game, assemble(game, member_bytes(game_set)))
    if eeprom := eeprom_bytes(game_set):
        files['eeprom'] = eeprom
    directory.mkdir(parents=True, exist_ok=True)
    written = {}
    for name in sorted({*RUNTIME_REGIONS.values(), 'eeprom'}):
        path = directory / (name + '.bin')
        if name in files:
            path.write_bytes(files[name])
            written[name] = path
        elif path.is_file():
            path.unlink()               # a region of an earlier board in a reused folder
    written['board'] = directory / 'board.txt'
    written['board'].write_text(descriptor(game), encoding='ascii', newline='\n')
    return written
