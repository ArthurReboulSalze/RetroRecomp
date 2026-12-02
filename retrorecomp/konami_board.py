"""Assemble the memory regions of a Konami 68000 board and its description for the runtime.

Load operations follow MAME's ROM loader. Two boards store their graphics another way round than the chips receive them: the M.I.A. and
Teenage Mutant Ninja Turtles boards swap the data lines (packed pixels to planes) and the address lines of the sprite ROMs, after MAME's
src/mame/konami/tmnt.cpp (BSD-3-Clause, copyright-holders: Nicola Salmoria; see licenses/konami-machine.md). The regions written here are
what the chips see. Nothing is written beside the ROMs.
"""
from __future__ import annotations
from array import array
import hashlib
from pathlib import Path
import sys
from zipfile import ZipFile

from . import konami_catalogue

# (group size, skip, reversed) per load operation.
LAYOUTS = {'load': (1, 0, False), 'load16_byte': (1, 1, False), 'load16_word_swap': (2, 0, True),
           'load32_byte': (1, 3, False), 'load32_word': (2, 2, False), 'load32_word_swap': (2, 2, True)}
# The files of a board folder and the catalogue region each one holds.
TILES, SPRITES = 'tiles', 'sprites'
RUNTIME_REGIONS = {'maincpu': 'maincpu', 'audiocpu': 'audiocpu', 'k052109': TILES, 'k051960': SPRITES, 'k053245': SPRITES,
                   'k007232': 'k007232', 'k053260': 'k053260', 'upd': 'upd', 'title': 'title'}


def member_bytes(game_set) -> dict:
    """Re-read the identified members; contents must still match the identity."""
    data = {}
    for member in game_set.members:
        with ZipFile(member['archive']) as archive:
            payload = archive.read(member['archive_path'])
        if hashlib.sha256(payload).hexdigest() != member['sha256']:
            raise ValueError('Konami ROM ' + member['name'] + ' changed after identification.')
        data[member['name']] = payload
    return data


def assemble(game: dict, files: dict) -> dict:
    """{region tag: bytes as MAME's loader lays them out}; the EEPROM region is not one of them."""
    regions = {}
    for spec in game['regions']:
        if spec['tag'] == 'eeprom':
            continue
        region = bytearray([spec['erase'] or 0]) * spec['bytes']
        for load in spec['loads']:
            if load['op'] not in LAYOUTS:
                raise ValueError('Unknown Konami load operation ' + load['op'])
            group, skip, reverse = LAYOUTS[load['op']]
            payload = files[load['name']]
            if len(payload) != load['bytes'] or len(payload) % group:
                raise ValueError('Konami ROM ' + load['name'] + ' does not have the size of its layout.')
            step, count = group + skip, len(payload) // group
            if load['offset'] + (count - 1) * step + group > len(region):
                raise ValueError(f"Konami ROM {load['name']} does not fit region {spec['tag']}.")
            for part in range(group):
                source = group - 1 - part if reverse else part
                region[load['offset'] + part:load['offset'] + (count - 1) * step + part + 1:step] = payload[source::group]
        regions[spec['tag']] = bytes(region)
    return regions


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


def descriptor(game: dict) -> str:
    """Plain key/value text read by the C runtime."""
    lines = ['konami-board 1', 'set ' + game['set'], 'board ' + game['board'], f'rotation {game["rotation"]}', f'players {game["players"]}']
    lines += [f'input {port} {game["inputs"][port]["default"]}' for port in sorted(game['inputs']) if port != 'EEPROMOUT']
    return '\n'.join(lines) + '\n'


def write_board(directory: Path, game_set, game: dict | None = None) -> dict:
    """The board folder of a set: one file a region and `board.txt`."""
    game = game or konami_catalogue.by_set()[game_set.set_name]
    files = chip_regions(game, assemble(game, member_bytes(game_set)))
    directory.mkdir(parents=True, exist_ok=True)
    written = {}
    for name in sorted(set(RUNTIME_REGIONS.values())):
        path = directory / (name + '.bin')
        if name in files:
            path.write_bytes(files[name])
            written[name] = path
        elif path.is_file():
            path.unlink()               # a region of an earlier board in a reused folder
    written['board'] = directory / 'board.txt'
    written['board'].write_text(descriptor(game), encoding='ascii', newline='\n')
    return written
