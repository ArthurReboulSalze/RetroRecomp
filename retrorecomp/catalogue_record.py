"""What one set of an arcade catalogue is, for its game stamp (stamps after 1.15.0, P2; Arthur, 7 December 2026).

A catalogue (assets/*-catalogue.json) is a « sliced file » (`stamp_inputs.SLICED_FILES`): it is in no machine's stamp.
Each game's request hashes instead the record of its own set, and nothing else of the catalogue:

* the set's row and, for a clone, its parent's row;
* the entries of the catalogue's tables (boards, mappers, dip_blocks, kabuki...) that those rows name, and the entries
  those entries name in turn; a catalogue whose tables live in another one (the CPS-2's boards and mappers are the
  CPS-1's) declares it with `shared_catalogues()` in its module;
* the catalogue's own plain values (its schema, the Neo Geo's loader), but not its `source` and `notice`, which no game
  reads (the MAME revision a family is built from is a constant of its stamped module).

A set added to a catalogue, or a row of another set changed, then moves no other set's game stamp; a table entry changed
moves exactly the sets that name it. A table entry is taken when any text of a row (a value or a key, at any depth) is its
key: wider than what a conversion reads, never narrower (tests/test_sliced_files.py).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from zipfile import BadZipFile

# The keys of a catalogue that are not tables a set's row names, or that no game reads.
NOT_TABLES = frozenset(('games', 'source', 'notice'))


def _texts(value, out: set) -> set:
    if isinstance(value, str):
        out.add(value)
    elif isinstance(value, dict):
        for key, item in value.items():
            _texts(key, out)
            _texts(item, out)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _texts(item, out)
    return out


def _data(module) -> dict:
    data = module.catalogue()
    return data if isinstance(data, dict) else {'games': data}      # the Neo Geo's catalogue() is the list of its games


def record(data: dict, set_name: str, shared: tuple = ()) -> dict:
    """The record of `set_name` in the catalogue `data` (its tables, then those of the `shared` catalogues)."""
    games = {game['set']: game for game in data['games']}
    row = games[set_name]
    parent = games.get(row.get('parent') or '')
    sources = (data, *shared)
    picked: list[dict] = [{} for _ in sources]
    names = _texts(row, set()) | (_texts(parent, set()) if parent else set())
    pending = set(names)
    while pending:
        found = set()
        for index, source in enumerate(sources):
            for table_name, table in source.items():
                if table_name in NOT_TABLES or not isinstance(table, dict):
                    continue
                for key in sorted(pending & table.keys()):
                    entries = picked[index].setdefault(table_name, {})
                    if key not in entries:
                        entries[key] = table[key]
                        found |= _texts(table[key], set())
        pending = found - names
        names |= found
    return {'set': row, 'parent': parent,
            'tables': [{name: entries for name, entries in tables.items() if entries} for tables in picked],
            'catalogue': {key: value for key, value in data.items() if key not in NOT_TABLES and not isinstance(value, dict)}}


def record_stamp(module, set_name: str) -> str:
    """The SHA-256 of the record of `set_name` in the catalogue `module` reads (a `*_catalogue` module)."""
    shared = tuple(_data(other) for other in getattr(module, 'shared_catalogues', tuple)())
    value = record(_data(module), set_name, shared)
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(',', ':')).encode('ascii')).hexdigest()


def request_record(settings: dict, module, identify, path) -> None:
    """Put the record stamp of the set `identify(path)` finds (its catalogue row, a dict with 'set') in the request as
    `catalogue`; None when the file is none of the catalogue's sets (the conversion then refuses it with its reason)."""
    try:
        found = identify(Path(path))
        settings['catalogue'] = record_stamp(module, found['set']) if found else None
    except (OSError, ValueError, KeyError, BadZipFile):
        settings['catalogue'] = None
