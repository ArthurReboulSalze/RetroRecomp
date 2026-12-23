"""The identity trailer: what a published executable says about itself, so a lost report can be rebuilt from it.

A conversion's report (`datas/reports/<game>/conversion-report.json`) is what the multiplayer lobby compares (lobby_check):
the converter version, the simulation identity, the firmware, the light guns and the players. A player who copies only the
executable to another PC loses it, and the executable alone said only the dump's SHA-256 (its marker). Since 1.11.0 the batch
appends those same report fields to every published executable, after packing and before the receipt is taken (Arthur, 29 Nov
2026: a lost datas folder must repair itself). The collection's rebuild of a lost report (compiled_games) copies them back, and
the lobby compares the rebuilt report like the original.

Layout, at the very end of the file::

    [Retro-Recomp-identity] NUL <decimal length of the JSON> NUL <the JSON, compact UTF-8> NUL

with the JSON ``{"schema": 1, "report": {...}}``. `report` holds only the report's own keys listed in `REPORT_KEYS`, copied
as they are (a key the report lacks is absent), each limited to the fields named there: never a title, a cover, a path or a
date. PE and ELF loaders ignore data after the image, and UPX's stub too: the program runs as it was replayed.
`_embedded_export_identity` (batch) is not misled: the magic does not contain the byte string ``[Retro-Recomp]``.

What is NOT in it: a game, build or host stamp. The lobby compares the simulation identity (simulation_identity.py), which a
game stamp cannot replace (it also hashes the cover, the title and the target).

A machine whose program reads data of its own from the end of the file (ScummVM's appended pack, found from the last 24
bytes) declares `SystemProfile.identity_trailer = False` and gets none. A file that carries no valid trailer is read as
having none: `read` never raises.

The replayed bytes are the file without its trailer: `program_sha256` is what the freshness check compares with
`packed_candidate_sha256`, and `split` is how a rewrite of the program (cover_apply) sets the trailer aside and puts it back.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

MAGIC = b'[Retro-Recomp-identity]\0'
SCHEMA = 1
MAX_JSON = 60 * 1024             # far above a real record (about 1 KiB); the reader looks at the last TAIL bytes only
TAIL = MAX_JSON + 64
# Where a report names the firmware it was converted with: top-level keys holding a record with a `sha256` (Neo Geo and the
# PlayStation write `bios`). The one list: lobby_check reads it from here.
FIRMWARE_KEYS = ('bios', 'firmware', 'bios_source', 'kickstart', 'tos')
# The report keys the trailer carries, each with the fields of it to keep (None: the value as it is).
REPORT_KEYS = {
    'version': None,
    'system': ('id',),
    'rom': ('sha256',),
    'simulation_identity': None,
    **{key: ('sha256',) for key in FIRMWARE_KEYS},
    'light_guns': None,
    'zapper': None,
    'peripheral': ('type', 'device', 'guns'),
    'input_players': None,
    'qualification_scope': ('controls',),
    'multiplayer': ('session', 'reason'),        # only a game whose machine plays matches and that has none (no_session)
}


def record_of(report: dict) -> dict:
    """The trailer's record of one conversion report: its `REPORT_KEYS`, each limited to its fields."""
    kept = {}
    for key, fields in REPORT_KEYS.items():
        value = report.get(key) if isinstance(report, dict) else None
        if value is None:
            continue
        if fields is not None:
            if not isinstance(value, dict):
                continue
            value = {field: value[field] for field in fields if field in value}
            if not value:
                continue
        kept[key] = value
    return {'schema': SCHEMA, 'report': kept}


def no_session(raw) -> str:
    """Why this very game plays no match though its machine does, as its own report says (`multiplayer`: {'session': False, 'reason'}); '' for
    every game whose report says nothing of the kind."""
    said = raw.get('multiplayer') if isinstance(raw, dict) else None
    if not isinstance(said, dict) or said.get('session') is not False:
        return ''
    reason = said.get('reason')
    return reason if isinstance(reason, str) and reason else 'this game has no multiplayer session'


def trailer(record: dict) -> bytes:
    """The bytes appended to an executable for `record` (record_of)."""
    text = json.dumps(record, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
    if len(text) > MAX_JSON or b'\0' in text:
        raise ValueError('an identity record too large to append')
    return MAGIC + str(len(text)).encode('ascii') + b'\0' + text + b'\0'


def _parse(tail: bytes) -> tuple[int, dict] | None:
    """(the trailer's size in bytes, its record) when `tail` ends with a valid trailer, else None."""
    if not tail.endswith(b'\0'):
        return None
    start = tail.rfind(MAGIC)
    while start >= 0:
        head = start + len(MAGIC)
        stop = tail.find(b'\0', head)
        digits = tail[head:stop] if stop > head else b''
        if digits.isdigit() and len(digits) <= 6:
            size = int(digits)
            if size <= MAX_JSON and stop + 1 + size + 1 == len(tail):
                try:
                    record = json.loads(tail[stop + 1:stop + 1 + size].decode('utf-8'))
                except (UnicodeDecodeError, ValueError):
                    return None
                if (isinstance(record, dict) and record.get('schema') == SCHEMA and isinstance(record.get('report'), dict)
                        and set(record['report']) <= set(REPORT_KEYS)):
                    return len(tail) - start, record
                return None
        start = tail.rfind(MAGIC, 0, start)
    return None


def split(data: bytes) -> tuple[bytes, dict | None]:
    """(the program without its trailer, the record) of an executable's bytes; (data, None) when it carries none."""
    found = _parse(data[-TAIL:])
    if found is None:
        return data, None
    size, record = found
    return data[:len(data) - size], record


def _tail(path) -> tuple[bytes, int]:
    with open(path, 'rb') as stream:
        stream.seek(0, os.SEEK_END)
        length = stream.tell()
        stream.seek(max(0, length - TAIL))
        return stream.read(), length


def read(path) -> dict | None:
    """The report fields an executable's trailer carries (`report` of its record), or None: no trailer, a damaged one, another
    schema, or a file that cannot be read. Reads the last TAIL bytes only; never raises."""
    try:
        found = _parse(_tail(path)[0])
    except (OSError, ValueError, TypeError):
        return None
    return found[1]['report'] if found else None


def program_sha256(path) -> str:
    """The SHA-256 of an executable without its trailer: the bytes the conversion replayed. Raises OSError as reading does."""
    tail, length = _tail(path)
    found = _parse(tail)
    end = length - (found[0] if found else 0)
    digest = hashlib.sha256()
    with open(path, 'rb') as stream:
        left = end
        while left:
            chunk = stream.read(min(left, 1 << 20))
            if not chunk:
                break
            digest.update(chunk)
            left -= len(chunk)
    return digest.hexdigest()


def append(path: Path, report: dict) -> int:
    """Append the trailer of `report` to `path` (a staged copy, never a published file). Returns the bytes appended."""
    data = trailer(record_of(report))
    tail, length = _tail(path)
    found = _parse(tail)
    with open(path, 'r+b') as stream:
        if found:                                   # a file that carries one already gets this one instead, never two
            stream.truncate(length - found[0])
        stream.seek(0, os.SEEK_END)
        stream.write(data)
    return len(data)
