"""The memory regions of a Sega System 32 set, assembled from the player's own romset in memory (or in the build folder), never in the
repository.

Load operations follow MAME's ROM loader: grouped and skipped writes, a RELOAD that writes the last file again elsewhere with the same
layout. A region keeps the order of the files' bytes: the tile and sprite regions MAME declares big endian are read by the board as big
endian words, so nothing is swapped here.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from zipfile import ZipFile

from . import sys32, sys32_catalogue, zip_sets

# (bytes written together, bytes skipped after them, whether the group is written backwards) per load operation.
LAYOUTS = {'load': (1, 0, False), 'load16_byte': (1, 1, False), 'load16_word': (2, 0, False), 'load16_word_swap': (2, 0, True),
           'load32_byte': (1, 3, False), 'load32_word': (2, 2, False), 'load32_word_swap': (2, 2, True),
           'load64_byte': (1, 7, False), 'load64_word': (2, 6, False)}


# The FD1149 module of a set, by the set's own start in MAME's driver (`init` in the catalogue; every file of the set is checked against its
# SHA-1 first): the numbers of native/sys32_machine/sys32_extra.h. What a module does is « simulated after MAME »: its program was never read out.
MODULES = {'init_sonic': 1, 'init_brival': 2, 'init_darkedge': 3, 'init_dbzvrvs': 4, 'init_f1lap': 5, 'init_jleague': 6}
# Jurassic Park waits for a drive board MAME has no model of: its driver skips the wait by writing two words of the program (an offset and a
# value each). The same two words here, named in docs/SYSTEM32.md.
PATCHES = {'init_jpark': ((0xc15a8, 0xcd70), (0xc15aa, 0xd8cd))}


def module(game: dict) -> int:
    return MODULES.get(game['init'], 0)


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


def read_members(found) -> dict[str, bytes]:
    """The files of a set (sys32.read_set) read from the player's archives; each one is checked again against its SHA-256."""
    data = {}
    for member in found.members:
        with zip_sets.zip_errors('System 32'), ZipFile(member['archive']) as archive:
            payload = archive.read(member['archive_path'])
        if hashlib.sha256(payload).hexdigest() != member['sha256']:
            raise ValueError(f"System 32 member {member['archive_path']} changed while it was being read.")
        data[member['name']] = payload
    return data


def _write(region: bytearray, offset: int, payload: bytes, layout: tuple[int, int, bool], where: str) -> None:
    group, skip, reverse = layout
    count = (len(payload) + group - 1) // group
    if offset + (count - 1) * (group + skip) + group > len(region):
        raise ValueError(f'System 32: {where} does not fit its region.')
    for index in range(group):
        target = offset + (group - 1 - index if reverse else index)
        region[target:target + (count - 1) * (group + skip) + 1:group + skip] = payload[index::group]


def assemble(game: dict, data: dict[str, bytes], tag: str) -> bytes:
    """One region of a set, as the board's chips see it."""
    described = next(region for region in game['regions'] if region['tag'] == tag)
    region = bytearray([described['erase'] or 0]) * described['bytes']
    payload, layout = b'', LAYOUTS['load']
    for load in described['loads']:
        operation = load['op']
        if operation == 'reload':
            _write(region, load['offset'], payload[:load['bytes']], layout, tag)
        elif operation in LAYOUTS:
            if load.get('no_dump'):
                payload = b''
                continue
            payload, layout = data[load['name']], LAYOUTS[operation]
            if len(payload) != load['bytes']:
                raise ValueError(f"System 32: {load['name']} has {len(payload)} bytes, not {load['bytes']}.")
            _write(region, load['offset'], payload, layout, f"{tag} {load['name']}")
        else:
            raise ValueError(f'System 32: the load operation {operation} is not handled ({game["set"]}, {tag}).')
    return bytes(region)


def regions(found, tags=('maincpu', 'soundcpu', 'tiles', 'sprites')) -> dict[str, bytes]:
    """The named regions of a set read from the player's archives."""
    game, data = sys32_catalogue.by_set()[found.set_name], read_members(found)
    result = {tag: assemble(game, data, tag) for tag in tags}
    if 'maincpu' in result:
        result['maincpu'] = patched(game, result['maincpu'])
    if 'mcu' in result:
        result['mcu'] = v25_program(result['mcu'])
    return result
