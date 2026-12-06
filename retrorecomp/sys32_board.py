"""The memory regions of a Sega System 32 set, assembled from the player's own romset in memory (or in the build folder), never in the
repository.

The load operations are the shared `arcade_regions`'. A region keeps the order of the files' bytes: the tile and sprite regions MAME declares
big endian are read by the board as big endian words, so nothing is swapped here.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from zipfile import ZipFile

from . import arcade_regions, sys32, sys32_catalogue, zip_sets

# The FD1149 module of a set, by the set's own start in MAME's driver (`init` in the catalogue; every file of the set is checked against its
# SHA-1 first): the numbers of native/sys32_machine/sys32_extra.h. What a module does is « simulated after MAME »: its program was never read out.
MODULES = {'init_sonic': 1, 'init_brival': 2, 'init_darkedge': 3, 'init_dbzvrvs': 4, 'init_f1lap': 5, 'init_jleague': 6}
# The program of the board that links two cabinets, where the driver names one: what it says alone is native/sys32_machine/sys32_board.c's.
LINKS = {'init_f1lap': 1, 'init_f1lapt': 1, 'init_radr': 2}
# Jurassic Park waits for a drive board MAME has no model of: its driver skips the wait by writing two words of the program (an offset and a
# value each). The same two words here, named in docs/SYSTEM32.md.
PATCHES = {'init_jpark': ((0xc15a8, 0xcd70), (0xc15aa, 0xd8cd))}


def module(game: dict) -> int:
    return MODULES.get(game['init'], 0)


# Where a gun game puts its cursor for a value of the gun's potentiometer, measured on the board: (pixel, value) points, a straight line between two.
# Jurassic Park starts with a gun adjustment of 40 to C0 (hexadecimal), and its two guns stand at the two sides of the cabinet, so that the same turn moves
# the cursor less on the gun's own side. Alien 3 needs its gun adjustment once (the test menu), unless the romset has the EEPROM of the factory.
AIM = {'init_jpark': {'x': (((0, 0x40), (118, 0x90), (319, 0xc0)), ((0, 0x40), (201, 0x70), (319, 0xc0))), 'y': (((0, 0x40), (223, 0xc0)),) * 2},
       'init_alien3': {'x': (((0, 0), (319, 255)),) * 2, 'y': (((8, 1), (200, 255)),) * 2}}


# The gear lever of two driving games keeps its place (PORT_TOGGLE in MAME's description, by the name of the set's input ports). MAME names it « Gear
# Change »; 'Gear Shift' is the shared player's name of a two-place lever, so the window says « Gear: High/Low ». Moved from its power-on place is HIGH:
# seen on Slip Stream (docs/SYSTEM32.md, « The gear lever »); Rad Rally never runs.
LEVERS = {'slipstrm': (('P1_A', 0x01, 'Gear Shift'),), 'radr': (('P1_A', 0x01, 'Gear Shift'),)}


def _along(points, size: int) -> bytes:
    """The value for every pixel of one axis; outside the points, the value of the nearest."""
    row = bytearray()
    for pixel in range(size):
        at = min(max(pixel, points[0][0]), points[-1][0])
        (first, low), (last, high) = next((a, b) for a, b in zip(points, points[1:]) if a[0] <= at <= b[0])
        row.append(low + ((high - low) * (at - first) * 2 + last - first) // (2 * (last - first)))
    return bytes(row)


def aim(game: dict) -> bytes:
    """The table of a gun game: for each of the two guns the value for 320 pixels across, then for 224 down."""
    curves = AIM[game['init']]
    return b''.join(_along(curves['x'][gun], 320) + _along(curves['y'][gun], 224) for gun in range(2))


def link(game: dict) -> int:
    return LINKS.get(game['init'], 0)


def analog_start(game: dict) -> tuple[int, ...]:
    """What the converter's four inputs read with nothing touched (a wheel in its middle, a pedal up)."""
    return tuple(game['inputs'].get(f'ANALOG{n}', {'default': 0xff})['default'] for n in range(1, 5))


def patched(game: dict, data: bytes) -> bytes:
    """The main program with the set's reviewed words written over it."""
    program = bytearray(data)
    for offset, word in PATCHES.get(game['init'], ()):
        program[offset:offset + 2] = word.to_bytes(2, 'little')
    return bytes(program)


# Where each address bit of the V25's program comes from in the chip as dumped (MAME's segas32_m.cpp), from bit 0.
V25_LINES = (0, 1, 6, 9, 8, 2, 10, 5, 7, 3, 4, 13, 12, 15, 11, 14)


def v25_program(chip: bytes) -> bytes:
    """The V25's 64 KB in the order it reads them; its opcodes stay encrypted, as on the board."""
    sources = [0] * 0x10000
    for bit, line in enumerate(V25_LINES):
        for address in range(0x10000):
            if address >> line & 1:
                sources[address] |= 1 << bit
    return bytes(chip[source] for source in sources)


def eeprom_image(found, game: dict) -> bytes | None:
    """The first contents of the EEPROM for the three games whose romset may hold them, or None: they are never required."""
    from . import capcom_sets
    region = next((region for region in game['regions'] if region['tag'] == 'eeprom'), None)
    if region is None or len(region['loads']) != 1:
        return None
    load = region['loads'][0]
    for archive in dict.fromkeys([str(found.path), *(member['archive'] for member in found.members)]):
        for record in capcom_sets.archive_members(Path(archive), sys32.FAMILY):
            if (record['crc32'], record['bytes']) == (load['crc32'], load['bytes']):
                with zip_sets.zip_errors('System 32'), ZipFile(archive) as source:
                    payload = source.read(record['archive_path'])
                if hashlib.sha1(payload).hexdigest() == load['sha1']:
                    return payload
    return None


def regions(found, tags=('maincpu', 'soundcpu', 'tiles', 'sprites')) -> dict[str, bytes]:
    """The named regions of a set read from the player's archives."""
    game = sys32_catalogue.by_set()[found.set_name]
    wanted = {**game, 'regions': [region for region in game['regions'] if region['tag'] in tags]}        # the others may have files a romset lacks
    result = arcade_regions.assemble(wanted, arcade_regions.members(found, 'System 32'), 'System 32')
    if 'maincpu' in result:
        result['maincpu'] = patched(game, result['maincpu'])
    if 'mcu' in result:
        result['mcu'] = v25_program(result['mcu'])
    return result
