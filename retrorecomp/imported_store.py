"""The imported banks, one file per game (Arthur's go of 1 December 2026, docs/COMPILATION_LIBRARY.md).

Other players' paths (the shared base, the per-account sync, an imported file) used to live in two files beside
the program's data, `imported.json.gz` (every game's record) and `imported-observations.json.gz` (every game's
rows), each read, validated and rewritten whole at every import and bounded to `knowledge.MAX_BYTES` together:
1,300 SNES cartridges (about 200 KB of paths each) held over a gigabyte in memory, and past the bound the whole
import was refused. Here each game has its own file, written alone:

    <knowledge>/imported/store.json                         {"format": 1, "games": {"<system>:<identity>": bytes}}
    <knowledge>/imported/<system>/<identity>.json.gz         {"format": 1, "record": {...}, "observations": [...]}

`<knowledge>` is the folder of `knowledge.imported_path()` (the data folder's, or a recipe's in recipe mode).
`store.json` is the index: each game's size as `knowledge.write_packed` would count it, for the store's bound
(STORE_LIMIT) and the room a fetch is given; the files are the truth (a missing or damaged index is rebuilt from
them). The schema 3 side bank (`imported-v3.json.gz`) and the qualified bank are not part of it.

What a game reads does not change: `knowledge.imported_record` and `knowledge.imported_observations` give the same
record and rows for the same paths, with the same checks (`path_profiles.validate_legacy_record`,
`knowledge.valid_observation_rows`) and the same switches (`_SET_ASIDE`, `_imports_off`); `discard_imported` sets a
game aside the same way. knowledge.py is a stamped module (every machine's game stamp fingerprints its code), so it
is left as it is: `install` binds these readers in its place, and the package binds them as soon as
retrorecomp.knowledge is imported (`retrorecomp/__init__.py`), in every process. This module is a judge: it says
where the converter keeps what it learned from others, never what a game is or does.

Migration (`ensure`): the first use in a process finds the former files beside the store; their games are written
into it (added to a game already there, as an import would), then each former file is renamed `<name>.migrated`
(kept one release: the N-1 rule) and so is the per-account cursors file, whose cursors were the banks'. A converter
of the release before then finds no bank and no cursor: its base use starts again and its sync fetches from the
start. A damaged former file is renamed `<name>.unreadable` and its cursors are not carried over, so the paths come
again from the service.
"""
from __future__ import annotations

from datetime import datetime, timezone
from functools import lru_cache
import gzip
import json
import os
from pathlib import Path
import re
import tempfile
import threading
import zlib

from . import path_profiles

FORMAT = 1
STORE_NAME = 'imported'
INDEX_NAME = 'store.json'
# The store's bound, in the bytes `knowledge.write_packed` counts (a game's record and rows as compact JSON): about
# 5,000 SNES cartridges of the median size. Past it a batch takes its games in queue order and leaves the others.
STORE_LIMIT = 1024 * 1024 * 1024
MIGRATED = '.migrated'
UNREADABLE = '.unreadable'
# The per-account cursors (online.CURSORS_NAME) belong to the banks: they move into the store with them.
CURSORS_NAME = 'shared-cursors.json'
_IDENTITY = re.compile('[0-9a-f]{64}')
_LOCK = threading.RLock()
_MIGRATING = threading.local()


def _knowledge():
    from . import knowledge
    return knowledge


def folder() -> Path:
    return _knowledge().imported_path().with_name(STORE_NAME)


def game_path(system: str, identity: str) -> Path:
    return folder() / system / f'{identity}.json.gz'


def cursors_path() -> Path:
    return folder() / CURSORS_NAME


def packed_length(value) -> int:
    """The length `knowledge.write_packed` measures against MAX_BYTES, for one value."""
    return len(json.dumps(value, separators=(',', ':'), sort_keys=True, ensure_ascii=True))


def present() -> bool:
    """The imported banks exist: the store's index (written by every import and discard, even with no game left, as
    the former bank file stayed after its last game was discarded), or the former files still to migrate. Removing
    the store restarts the imports (online._base_use)."""
    knowledge = _knowledge()
    return ((folder() / INDEX_NAME).is_file() or knowledge.imported_path().is_file()
            or knowledge.imported_observations_path().is_file())


# --- One game's file ------------------------------------------------------------------------------------------

@lru_cache(maxsize=256)
def _read_file(path: str, size: int, modified: int):
    with gzip.open(path, 'rb') as stream:
        raw = stream.read(_knowledge().MAX_BYTES + 1)
    if len(raw) > _knowledge().MAX_BYTES:
        raise ValueError('Imported game exceeds its size limit.')
    document = json.loads(raw)
    if not isinstance(document, dict) or document.get('format') != FORMAT or not set(document) <= {
            'format', 'record', 'observations'}:
        raise ValueError('Invalid imported game.')
    return document


def read_game(system: str, identity: str) -> tuple[dict, list]:
    """(record, rows) stored for one game, checked as the former banks' readers checked them: ({}, []) when the
    game has none, and for a part that fails its checks."""
    try:
        ensure()
    except ValueError:
        return _former(system, identity)     # a former bank that cannot move yet: read as before
    if system not in path_profiles.LEGACY_FIELDS or not isinstance(identity, str) or not _IDENTITY.fullmatch(identity):
        return {}, []
    path = game_path(system, identity)
    try:
        stat = path.stat()
    except OSError:
        return {}, []
    return _checked(system, identity, str(path), stat.st_size, stat.st_mtime_ns)


@lru_cache(maxsize=2)
def _former_file(path: str, size: int, modified: int, kind: str) -> dict:
    knowledge = _knowledge()
    return knowledge.read(Path(path))['consoles'] if kind == 'record' else knowledge.read_observations(Path(path))


def _former(system: str, identity: str) -> tuple[dict, list]:
    """(record, rows) of one game from the former bank files, read whole as the former readers read them: only while
    `migrate` refuses to move them (a schema 3 bank holding games without a schema 1 form, which a schema 1 writer
    would drop: knowledge.refuse_to_drop_games)."""
    knowledge, found = _knowledge(), {}
    for kind, path in (('record', knowledge.imported_path()), ('rows', knowledge.imported_observations_path())):
        try:
            stat = path.stat()
            found[kind] = _former_file(str(path), stat.st_size, stat.st_mtime_ns, kind).get(system, {}).get(identity)
        except (OSError, ValueError, TypeError, KeyError, EOFError, zlib.error):
            continue
    return found.get('record') or {}, found.get('rows') or []


@lru_cache(maxsize=256)
def _checked(system: str, identity: str, path: str, size: int, modified: int) -> tuple[dict, list]:
    """One game's file read and checked once while it stays the same (the former banks were cached the same way)."""
    try:
        document = _read_file(path, size, modified)
    except (OSError, ValueError, TypeError, EOFError, zlib.error):
        return {}, []
    record, rows = document.get('record') or {}, document.get('observations') or []
    try:
        record = path_profiles.validate_legacy_record(system, identity, record) if record else {}
    except (ValueError, TypeError, KeyError):
        record = {}
    try:
        rows = _knowledge().valid_observation_rows(system, rows) if rows else []
    except (ValueError, TypeError, KeyError):
        rows = []
    return record, rows


def write_game(system: str, identity: str, record: dict | None, rows: list | None, index: dict | None = None,
               checked: bool = False) -> int:
    """Store one game's record and rows (atomic); nothing at all removes its file. Returns its size as counted
    against STORE_LIMIT. `index` (from `_index`), when given, is updated and saved by the caller. `checked`: the
    record and rows come from the import's own checks (knowledge_exchange), which are not run twice."""
    document = {'format': FORMAT}
    if record:
        document['record'] = record if checked else path_profiles.validate_legacy_record(system, identity, record)
    if rows:
        document['observations'] = rows if checked else _knowledge().valid_observation_rows(system, rows)
    key, path = f'{system}:{identity}', game_path(system, identity)
    if len(document) == 1:
        try:
            path.unlink()
        except FileNotFoundError:
            pass
        if index is not None:
            index['games'].pop(key, None)
        return 0
    raw = json.dumps(document, separators=(',', ':'), sort_keys=True, ensure_ascii=True).encode('ascii')
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name + '.', suffix='.tmp', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as file:
            file.write(gzip.compress(raw, compresslevel=6, mtime=0))
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
    if index is not None:
        index['games'][key] = len(raw)
    return len(raw)


# --- The index --------------------------------------------------------------------------------------------------

def _index() -> dict:
    """{'format': 1, 'games': {key: bytes}}: read, else rebuilt from the files (a missing or damaged index)."""
    path = folder() / INDEX_NAME
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        if (isinstance(data, dict) and data.get('format') == FORMAT and isinstance(data.get('games'), dict)
                and all(isinstance(k, str) and type(v) is int and v >= 0 for k, v in data['games'].items())):
            return data
    except (OSError, ValueError):
        pass
    games = {}
    if folder().is_dir():
        for system_folder in folder().iterdir():
            if not system_folder.is_dir() or system_folder.name not in path_profiles.LEGACY_FIELDS:
                continue
            for file in system_folder.glob('*.json.gz'):
                identity = file.name[:-len('.json.gz')]
                if not _IDENTITY.fullmatch(identity):
                    continue
                try:
                    games[f'{system_folder.name}:{identity}'] = packed_length(_read_file(
                        str(file), file.stat().st_size, file.stat().st_mtime_ns))
                except (OSError, ValueError, TypeError, EOFError, zlib.error):
                    continue
    return {'format': FORMAT, 'games': games}


def load_index() -> dict:
    ensure()
    return _index()


def save_index(index: dict) -> None:
    path = folder() / INDEX_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name + '.', suffix='.tmp', dir=path.parent)
    with os.fdopen(fd, 'w', encoding='utf-8') as file:
        json.dump({'format': FORMAT, 'games': dict(sorted(index['games'].items()))}, file, separators=(',', ':'))
    os.replace(temporary, path)


def used(index: dict) -> int:
    return sum(index['games'].values())


def games(index: dict, system: str) -> int:
    prefix = system + ':'
    return sum(key.startswith(prefix) for key in index['games'])


# --- The readers knowledge.py's callers use (bound by `install`) -------------------------------------------------

def imported_record(system: str, identity: str) -> dict:
    """The imported bank's record; a changed file is read again. (knowledge.imported_record, read from the store.)"""
    if (system, identity) in _knowledge()._SET_ASIDE:
        return {}
    return read_game(system, identity)[0]


def imported_observations(system: str, identity: str) -> list:
    """Imported ROM-free rows of one cartridge (none while set aside). (knowledge.imported_observations.)"""
    knowledge = _knowledge()
    if (system, identity) in knowledge._SET_ASIDE or knowledge._imports_off():
        return []
    return read_game(system, identity)[1]


def discard_imported(system: str, identity: str, reason: str) -> bool:
    """Remove one cartridge's imported hints and observations after they broke a conversion that succeeded without
    them; the rejection is logged (knowledge.discard_imported, on the store)."""
    knowledge = _knowledge()
    if knowledge.schema3_module(system) is not None:
        return knowledge._discard_side(system, identity, reason)
    with _LOCK:
        record, observations = read_game(system, identity)
        if not record and not observations:
            return False
        index = load_index()
        write_game(system, identity, None, None, index)
        save_index(index)
    log = knowledge.imported_path().with_name('imported-rejected.json')
    try:
        entries = json.loads(log.read_text(encoding='utf-8'))
        entries = entries if isinstance(entries, list) else []
    except (OSError, ValueError):
        entries = []
    entries.append({'system': system, 'rom_sha256': identity, 'engine': record.get('engine', ''),
                    'observations': len(observations or []),
                    'reason': str(reason)[:300],
                    'rejected_utc': datetime.now(timezone.utc).isoformat(timespec='seconds')})
    log.write_text(json.dumps(entries[-500:], indent=2) + '\n', encoding='utf-8')
    return True


def whole_bank() -> dict:
    """{'schema': 1, 'consoles': {system: {identity: record}}} of the store: what the former bank file held (for an
    export, a preview and the tests). Every game is read: not for the paths of a batch."""
    consoles = {}
    for key in sorted(load_index()['games']):
        system, _, identity = key.partition(':')
        record = read_game(system, identity)[0]
        if record:
            consoles.setdefault(system, {})[identity] = record
    return {'schema': 1, 'consoles': consoles}


def whole_observations() -> dict:
    """{system: {identity: rows}} of the store (what the former observation bank held)."""
    banks = {}
    for key in sorted(load_index()['games']):
        system, _, identity = key.partition(':')
        rows = read_game(system, identity)[1]
        if rows:
            banks.setdefault(system, {})[identity] = rows
    return banks


def install(module) -> None:
    """Bind the store's readers in knowledge.py's place (its code, and so every stamp, stays as it is)."""
    module.imported_record = imported_record
    module.imported_observations = imported_observations
    module.discard_imported = discard_imported


# --- The migration from the former files --------------------------------------------------------------------------

def ensure() -> None:
    """The former bank files beside the store, if any, are moved into it first: checked at every use (two `stat`s,
    as the former readers made one), so a file a converter of the release before writes later joins the store too."""
    knowledge = _knowledge()
    if not (knowledge.imported_path().is_file() or knowledge.imported_observations_path().is_file()):
        return
    with _LOCK:
        if getattr(_MIGRATING, 'on', False):
            return                  # the migration's own reads of the store
        _MIGRATING.on = True
        try:
            migrate()
        finally:
            _MIGRATING.on = False


def migrate() -> dict:
    """Move the former banks into the store: {'games': moved, 'unreadable': [names set aside]}. A game already in the
    store keeps what it has and gains what the former file adds (`knowledge_exchange.merge_into`)."""
    knowledge = _knowledge()
    bank_file, rows_file = knowledge.imported_path(), knowledge.imported_observations_path()
    outcome = {'games': 0, 'unreadable': []}
    if not bank_file.is_file() and not rows_file.is_file():
        return outcome
    consoles, observed, broken = {}, {}, False
    if bank_file.is_file():
        try:
            consoles = knowledge.read(bank_file)['consoles']
        except (OSError, ValueError, TypeError, KeyError, EOFError, zlib.error):
            broken = True
            outcome['unreadable'].append(bank_file.name)
    if rows_file.is_file():
        try:
            observed = knowledge.read_observations(rows_file)
        except (OSError, ValueError, TypeError, KeyError, EOFError, zlib.error):
            broken = True
            outcome['unreadable'].append(rows_file.name)
    # A schema 3 bank holding games without a schema 1 form is not moved: the store holds schema 1 records only, and
    # moving would drop those games (ValueError, as every schema 1 writer refuses; the readers read it as before).
    knowledge.refuse_to_drop_games(bank_file)
    from .knowledge_exchange import merge_into
    index = _index()
    keys = sorted({(system, identity) for system, games_ in consoles.items() for identity in games_}
                  | {(system, identity) for system, games_ in observed.items() for identity in games_})
    for system, identity in keys:
        if system not in path_profiles.LEGACY_FIELDS:
            continue
        record, rows = merge_into(system, identity, consoles.get(system, {}).get(identity),
                                  observed.get(system, {}).get(identity))
        write_game(system, identity, record, rows, index)
        outcome['games'] += 1
    save_index(index)
    cursors = bank_file.with_name(CURSORS_NAME)
    for path in (bank_file, rows_file):
        if path.is_file():
            os.replace(path, path.with_name(path.name + (UNREADABLE if path.name in outcome['unreadable'] else MIGRATED)))
    if cursors.is_file():
        if not broken and not cursors_path().is_file():
            cursors_path().parent.mkdir(parents=True, exist_ok=True)
            cursors_path().write_bytes(cursors.read_bytes())
        os.replace(cursors, cursors.with_name(cursors.name + MIGRATED))
    return outcome
