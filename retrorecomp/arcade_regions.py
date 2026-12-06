"""The ROM regions of an arcade set, assembled in memory from the player's own archive after MAME's ROM loader. For the machines on the shared arcade player.

The catalogue's rows are `capcom_catalogue`'s: a region has a tag, a size, an erase value and its loads in MAME's order. Regions keep the bytes as addressed
(a 68000 program and a sprite ROM declared big-endian read as big-endian words). Nothing is written beside the ROMs.
"""
from __future__ import annotations

import hashlib
from zipfile import ZipFile

from . import zip_sets

# (bytes written together, bytes skipped after them, whether the group is written backwards) per load operation.
LAYOUTS = {'load': (1, 0, False), 'load16_byte': (1, 1, False), 'load16_word': (2, 0, False), 'load16_word_swap': (2, 0, True),
           'load32_byte': (1, 3, False), 'load32_word': (2, 2, False), 'load32_word_swap': (2, 2, True),
           'load64_byte': (1, 7, False), 'load64_word': (2, 6, False)}


def members(found, label: str) -> dict[str, bytes]:
    """The files of a verified set (capcom_sets.read_set), read again and checked again against their SHA-256."""
    data = {}
    for member in found.members:
        with zip_sets.zip_errors(label), ZipFile(member['archive']) as archive:
            payload = archive.read(member['archive_path'])
        if member.get('half'):                  # a ROM stored twice over: the first half is the ROM
            payload = payload[:len(payload) // 2]
        if hashlib.sha256(payload).hexdigest() != member['sha256']:
            raise ValueError(f'{label} ROM {member["name"]} changed after identification.')
        data[member['name']] = payload
    return data


def _write(region: bytearray, offset: int, payload: bytes, layout: tuple[int, int, bool], where: str) -> None:
    group, skip, backwards = layout
    if not payload or len(payload) % group:
        raise ValueError(f'{where} is not a whole number of words.')
    count, step = len(payload) // group, group + skip
    if offset < 0 or offset + (count - 1) * step + group > len(region):
        raise ValueError(f'{where} does not fit its region.')
    for index in range(group):
        first = offset + (group - 1 - index if backwards else index)
        region[first:first + (count - 1) * step + 1:step] = payload[index::group]


def assemble(game: dict, data: dict[str, bytes], label: str) -> dict[str, bytes]:
    """Every region of a set. CONTINUE goes on in the last file with its layout, RELOAD starts it again, IGNORE skips; FILL and COPY as in MAME."""
    regions: dict[str, bytearray] = {}
    for described in game['regions']:
        tag = described['tag']
        region = regions[tag] = bytearray([described['erase'] or 0]) * described['bytes']
        payload, cursor, layout = None, 0, LAYOUTS['load']
        for load in described['loads']:
            operation, where = load['op'], f'{label} {game["set"]} {tag} {load.get("name", load["op"])}'
            if operation == 'fill':
                region[load['offset']:load['offset'] + load['bytes']] = bytes([load['value'] & 0xff]) * load['bytes']
            elif operation == 'copy':
                region[load['offset']:load['offset'] + load['bytes']] = regions[load['source']][load['source_offset']:load['source_offset'] + load['bytes']]
            elif operation in LAYOUTS or operation in ('continue', 'reload', 'ignore'):
                if operation in LAYOUTS:
                    payload, cursor, layout = None if load.get('no_dump') else data[load['name']], 0, LAYOUTS[operation]
                elif operation == 'reload':
                    cursor = 0
                if payload is None:
                    continue
                part = payload[cursor:cursor + load['bytes']]
                if len(part) != load['bytes']:
                    raise ValueError(f'{where} is shorter than its layout.')
                cursor += load['bytes']
                if operation != 'ignore':
                    _write(region, load['offset'], part, layout, where)
            else:
                raise ValueError(f'{where}: unknown load operation.')
    return {tag: bytes(region) for tag, region in regions.items()}
