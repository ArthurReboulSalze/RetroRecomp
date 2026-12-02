"""The memory regions of a Sega System 32 set, assembled from the player's own romset in memory (or in the build folder), never in the
repository.

Load operations follow MAME's ROM loader: grouped and skipped writes, a RELOAD that writes the last file again elsewhere with the same
layout. A region keeps the order of the files' bytes: the tile and sprite regions MAME declares big endian are read by the board as big
endian words, so nothing is swapped here.
"""
from __future__ import annotations

import hashlib
from zipfile import ZipFile

from . import sys32_catalogue, zip_sets

# (bytes written together, bytes skipped after them, whether the group is written backwards) per load operation.
LAYOUTS = {'load': (1, 0, False), 'load16_byte': (1, 1, False), 'load16_word': (2, 0, False), 'load16_word_swap': (2, 0, True),
           'load32_byte': (1, 3, False), 'load32_word': (2, 2, False), 'load32_word_swap': (2, 2, True),
           'load64_byte': (1, 7, False), 'load64_word': (2, 6, False)}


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
    return {tag: assemble(game, data, tag) for tag in tags}
