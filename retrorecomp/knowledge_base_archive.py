"""The base of paths in format 3 (knowledge_exchange.py's second part): entries in the base's shape and back
(`record_to_v3`, `base_entry`), the qualified and usable parts of an entry, the installer's copy and the downloaded
base (`local_base`, `settle_local_base`), the archive's index, head and entries (`BaseEntries`), the room it needs,
its application (`apply_base_archive`), and the qualified bank it writes. Interface module: no game reads it."""

from __future__ import annotations

from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import zipfile
import zlib

from . import kept_base, path_profiles
from .knowledge import (imported_path, qualified_v3_path, read, read_side_bank, refuse_to_drop_games,
                        refuse_to_overwrite_side_bank, schema3_module, valid_observation_rows, validate_payload,
                        write_packed, write_side_bank)
from .knowledge_document import SYSTEMS, _current_engines, _valid_record, split_payload


# --- The shared base's game entries (online.sync_base) ------------------------
#
# An entry is one game as the base holds it, named by the SHA-256 of its
# canonical text: {"format": 2, "system", "identity", "qualified": [{"engine",
# "level", "by", "record"}], "parts": [{"source", "level", "record" | null,
# "observations"}]}. `qualified` holds the paths a successful conversion of
# another player (or a campaign of the maintainer) reached and validated, one
# element per engine revision; `parts` the paths still waiting, one per upload,
# so a revocation or a local rejection can target a part, not the whole game.
# Format 1 (parts only) is still read.
#
# Format 3 (1.6.0, the second line of the base) has the same shape with the
# CPU-keyed records of `path_profiles` (schema 3) in `record`, and `cores` in
# place of `engine`: the engine identity of the whole record, the very string
# The base holds one format since 1.6.1, 3 (the paths in schema 3, `cores` for
# the engines of a game's qualified element). `base_entry` hands an entry back in
# the shape the rest of the converter works on (`engine`, schema 1 records), so
# that nothing after it (the qualified bank, the imported banks, the claims)
# knows the schema of the base. Entries and indexes of format 1 and 2, which
# converters before 1.6.0 read, are not read any more.

BASE_FORMAT = 3
BASE_PARTS_LIMIT = 4096
QUALIFIED_BY = ('maintainer', 'players')
ENGINE_LIMIT = 128


def canonical_bytes(value) -> bytes:
    """The canonical text of a JSON value, which the service hashes and signs."""
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('ascii')


def record_engine(system: str, record) -> str:
    """The engine revision a record was built with, as the base names it: the
    compiler revision of a cartridge console, the emulator core and the loader
    together for the Neo Geo."""
    if not isinstance(record, dict):
        return ''
    module = schema3_module(system)
    if module is not None:
        return module.record_engine(record)
    if system == 'ng':
        return f"{record.get('engine')}:{record.get('loader')}"
    value = record.get('engine')
    return value if isinstance(value, str) else ''


def current_engines() -> dict:
    """This converter's engine revision for each console the base serves, in
    the form `record_engine` gives (empty when it cannot be told)."""
    try:
        return _current_engines()
    except (ImportError, OSError, KeyError, ValueError):
        return {}


def record_to_v3(system: str, identity: str, record):
    """A schema 1 record as a checked schema 3 game record, or None when it has
    no valid schema 3 form (schema 3 is stricter than schema 1 where the local
    code that uses a hint is: `path_profiles.STRICTER_THAN_V2`). The record of a schema 3-only machine is the
    document already."""
    module = schema3_module(system)
    if module is not None:
        return _valid_record(system, identity, record)
    try:
        return path_profiles.validate_game(path_profiles.to_v3(system, identity, record))
    except (ValueError, TypeError, KeyError, AttributeError):
        return None


def record_from_v3(system: str, identity: str, document):
    """A schema 3 game record of this game as a schema 1 record, or None when
    it is not a valid one or belongs to another game. A schema 3-only machine's record is the document
    itself, checked (None for a format this converter does not know)."""
    module = schema3_module(system)
    if module is not None:
        return _valid_record(system, identity, document)
    try:
        kind, key, record = path_profiles.to_legacy(document)
    except (ValueError, TypeError, KeyError, AttributeError):
        return None
    return record if (kind, key) == (system, identity) else None


def entry_to_v3(entry: dict, report: dict | None = None) -> dict:
    """The format 3 entry of an entry in the shape the builder groups a game's
    parts in (`engine`, schema 1 records; a dict, not its text): the same
    games' paths, the same parts and sources, each record in schema 3. A
    record without a valid schema 3 form is left out (a qualified element) or
    kept as a part without its record (its observations stay), and counted in
    `report` ("qualified", "parts")."""
    system, identity = entry['system'], entry['identity']
    qualified, parts = [], []
    for item in entry.get('qualified', []):
        record = record_to_v3(system, identity, item['record'])
        if record is None:
            if report is not None:
                report['qualified'] = report.get('qualified', 0) + 1
            continue
        qualified.append({'cores': item['engine'], 'level': item['level'], 'by': item['by'], 'record': record})
    for part in entry['parts']:
        record = None if part['record'] is None else record_to_v3(system, identity, part['record'])
        if record is None and part['record'] is not None and report is not None:
            report['parts'] = report.get('parts', 0) + 1
        parts.append({'source': part['source'], 'level': part['level'], 'record': record,
                      'observations': part['observations']})
    return {'format': 3, 'system': system, 'identity': identity,
            'qualified': sorted(qualified, key=lambda item: item['cores']), 'parts': parts}


def base_entry(sha: str, value, system: str, identity: str) -> dict | None:
    """The game entry `value` named `sha` for this ROM, with its well-formed
    parts and qualified elements only (a malformed one is skipped, not the
    game, though `sources` still names every part); None when it is not the
    entry asked for: its canonical text must hash to `sha`, be format 3 and
    name this ROM. The entry is returned with `engine` and schema 1 records
    (`format` says 3): an element whose schema 3 record is not valid, or has no
    schema 1 form, is skipped like a malformed one."""
    from .scan_levels import LEVELS
    if not isinstance(value, dict) or value.get('format') != BASE_FORMAT or type(value.get('format')) is not int:
        return None
    if (set(value) != {'format', 'system', 'identity', 'parts', 'qualified'}
            or value['system'] != system or value['identity'] != identity
            or not isinstance(value['parts'], list)
            or not isinstance(value['qualified'], list)):
        return None
    try:
        if hashlib.sha256(canonical_bytes(value)).hexdigest() != sha:
            return None
    except (TypeError, ValueError, RecursionError, UnicodeError):
        return None
    parts, seen = [], set()
    # Every source the entry names, whether its part is well-formed or not.
    # Parts and qualified elements past BASE_PARTS_LIMIT are not read: a bound of the entry's format
    # (a malformed or oversized entry), counted nowhere.
    sources = sorted({part['source'] for part in value['parts'][:BASE_PARTS_LIMIT]
                      if isinstance(part, dict) and type(part.get('source')) is int and part['source'] >= 0})
    for part in value['parts'][:BASE_PARTS_LIMIT]:
        if (not isinstance(part, dict) or type(part.get('source')) is not int or part['source'] < 0
                or part['source'] in seen or part.get('level') not in (*LEVELS, None)
                or not (part.get('record') is None or isinstance(part['record'], dict))
                or not isinstance(part.get('observations'), list)):
            continue
        record = part['record']
        if record is not None:
            record = record_from_v3(system, identity, record)
            if record is None:
                continue
        seen.add(part['source'])
        rows = [] if system in path_profiles.SCHEMA3_ONLY else part['observations']
        parts.append({'source': part['source'], 'level': part['level'], 'record': record, 'observations': rows})
    qualified, engines = [], set()
    name = 'cores'
    for item in value['qualified'][:BASE_PARTS_LIMIT]:
        if (not isinstance(item, dict) or not isinstance(item.get(name), str)
                or not 0 < len(item[name]) <= ENGINE_LIMIT or item[name] in engines
                or item.get('level') not in LEVELS or item.get('by') not in QUALIFIED_BY
                or not isinstance(item.get('record'), dict)):
            continue
        record = record_from_v3(system, identity, item['record'])
        if record is None:
            continue
        engines.add(item[name])
        qualified.append({'engine': item[name], 'level': item['level'], 'by': item['by'], 'record': record})
    return {'format': value['format'], 'system': system, 'identity': identity, 'parts': parts, 'sources': sources,
            'qualified': qualified}


def split_qualified(system: str, items, engine: str | None) -> tuple:
    """(the element of `items` for this converter's engine revision or None,
    the other elements). An element counts for the engine only when its record
    was really built with it."""
    current, others = None, []
    for item in items:
        if (current is None and engine and item['engine'] == engine
                and record_engine(system, item['record']) == engine):
            current = item
        else:
            others.append(item)
    return current, others


def usable_part(system: str, identity: str, part: dict) -> tuple[bool, int]:
    """(its record is valid, how many of its rows are valid) for one part of a
    base entry: what `import_fetched` will keep of it."""
    record = part.get('record') is not None and _valid_record(system, identity, part['record']) is not None
    rows = 0
    for row in (part.get('observations') or ()) if system != 'ng' and system not in path_profiles.SCHEMA3_ONLY else ():
        try:
            valid_observation_rows(system, [row])
            rows += 1
        except (ValueError, TypeError, KeyError):
            pass
    return record, rows


# --- The local base: datas/knowledge/base/ and the installer's copy -------------
#
# One base of paths, kept outside the executable. The installer lays a copy
# beside the program (`Retro-Recomp-base.zip`: manifest.json, index.json and
# entries/<sha>.json); it is only ever read, never unpacked wholesale. Updates
# (online.update_base) keep the newer index in `base/index.json` and, in
# `base/entries/<sha>.json`, only the entries the installer's copy lacks. An
# entry is looked up in the local folder first, then in the copy, and the
# entries no index names any more are removed. `base/state.json` says which
# version is in use and where its index lives (`origin`: "installer" points at
# the copy, without a copy of it; "download" at base/index.json).
# A complete base that is downloaded is not unpacked any more (1.15.0): it stays
# the archive it is, in `base/v2/` (kept_base.py). The base in use is the one of
# the highest version of the three: this store's, kept_base's, the copy.

INSTALLER_BASE = 'Retro-Recomp-base.zip'
# A base archive, its manifest and its index are all of the one format of the base. An archive of
# another one (the format 2 line of the converters before 1.6.0) is not a base for this converter.
BASE_INDEX_FORMATS = (BASE_FORMAT,)
BASE_INDEX_JSON_LIMIT = 64 * 1024 * 1024
BASE_ENTRY_LIMIT = 16 * 1024 * 1024
BASE_MANIFEST_LIMIT = 64 * 1024
BASE_ZIP_MEMBERS = 250000
# The ceiling on the sum of the unpacked sizes of a base archive. It exists only against a damaged or hostile archive (a zip
# bomb): it is not a size the base is meant to reach. The base grows with the players' discoveries (no. 28: 1,218,222,201 bytes
# unpacked in 5,370 members, 261 MB zipped), so the SERVER MUST STAY WELL BELOW IT, and below the ceiling of the oldest
# converter it still serves (`base_unpacked_ceiling`, which the site mirrors): a converter refuses a base above its own ceiling.
BASE_UNPACKED_LIMIT = 8 * 1024 * 1024 * 1024
# What a converter of each release accepts, newest first: (the first release with it, its ceiling in bytes). Releases up to 1.9.1
# bounded the unpacked size to 1 GiB, which the full base no. 28 already passed.
BASE_CEILING_HISTORY = (((1, 9, 2), BASE_UNPACKED_LIMIT), ((0, 0, 0), 1024 * 1024 * 1024))
# Room the disk must keep beyond the unpacked size of a base before it is unpacked (the store, its temporary files, the state).
BASE_DISK_MARGIN = 256 * 1024 * 1024


def base_unpacked_ceiling(converter_version: str) -> int:
    """The unpacked-size ceiling of the converter of this release ('1.9.1', '1.9.2'...): the largest base it reads. Pure, so
    the site can mirror it and publish a base no supported converter would refuse (the minimum over the oldest release it
    still serves)."""
    try:
        version = tuple(int(part) for part in re.findall(r'\d+', converter_version)[:3])
        version += (0,) * (3 - len(version))
    except ValueError:
        version = (0, 0, 0)
    return next(ceiling for first, ceiling in BASE_CEILING_HISTORY if version >= first)


class BaseRoomError(OSError):
    """The disk has not got the room a base needs (`needed` and `free`, in bytes): the 'room' reason of an update."""
    reason = 'room'

    def __init__(self, needed: int, free: int):
        import errno
        super().__init__(errno.ENOSPC, f'not enough room for the base ({needed} bytes needed, {free} free)')
        self.needed, self.free = needed, free


def require_room_for(path: Path, size: int) -> None:
    """BaseRoomError unless the disk holding `path` keeps `size` bytes and the margin free."""
    import shutil
    folder = path
    while not folder.exists() and folder.parent != folder:
        folder = folder.parent
    try:
        free = shutil.disk_usage(folder).free
    except OSError:
        return   # cannot be measured: the write itself will say
    if free < size + BASE_DISK_MARGIN:
        raise BaseRoomError(size + BASE_DISK_MARGIN, free)
BASE_ORIGINS = ('installer', 'download')
_GAME_KEY = path_profiles.game_key(SYSTEMS)
_SHA256 = re.compile(r'[0-9a-f]{64}')
_ENTRY_NAME = re.compile(r'entries/([0-9a-f]{64})\.json')


class BaseArchiveError(ValueError):
    """A base archive that is not what it claims to be (`reason`: 'format',
    'checksum', 'incomplete' or 'too_large': beyond the bounds this version reads)."""

    def __init__(self, reason: str, message: str = ''):
        super().__init__(message or reason)
        self.reason = reason


def installer_base_path() -> Path:
    """The installer's copy of the base: beside the executable, or, from the
    source tree, at the repository root."""
    import sys
    from .paths import ROOT, program
    folder = program().resolve().parent if getattr(sys, 'frozen', False) else ROOT
    return folder / INSTALLER_BASE


def base_directory() -> Path:
    return imported_path().with_name('base')


def qualified_bank_path() -> Path:
    """The bank of qualified paths for this converter's engines, filled from
    the base before a batch (knowledge.qualified_path() names the same file)."""
    return imported_path().with_name('qualified.json.gz')


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name + '.', suffix='.tmp', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _count(value) -> bool:
    return type(value) is int and value >= 0


def _short(value) -> str | None:
    return value[:64] if isinstance(value, str) else None


def parse_base_index(raw: bytes, version: int | None = None) -> dict | None:
    """{'format', 'version', 'built_utc', 'games': {key: {'entry', 'sources'}}}
    from an index file's bytes, or None when it is not a format 3 index (of
    `version`, when given). A malformed game is left out; the file is bounded."""
    if len(raw) > BASE_INDEX_JSON_LIMIT:
        return None
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError):
        return None
    if (not isinstance(data, dict) or type(data.get('format')) is not int or data['format'] not in BASE_INDEX_FORMATS
            or not _count(data.get('version')) or (version is not None and data['version'] != version)
            or not isinstance(data.get('games'), dict)):
        return None
    games = {}
    for key, value in data['games'].items():
        if (isinstance(key, str) and _GAME_KEY.fullmatch(key) and isinstance(value, dict)
                and isinstance(value.get('entry'), str) and _SHA256.fullmatch(value['entry'])
                and isinstance(value.get('sources'), list)):
            games[key] = {'entry': value['entry'], 'sources': sorted({s for s in value['sources'] if _count(s)})}
    return {'format': data['format'], 'version': data['version'], 'built_utc': _short(data.get('built_utc')),
            'games': games}


def _member(archive: zipfile.ZipFile, name: str, limit: int) -> bytes | None:
    """One archive member, read within `limit` bytes (None when absent)."""
    try:
        info = archive.getinfo(name)
    except KeyError:
        return None
    if info.file_size > limit:
        raise BaseArchiveError('too_large', f'{name} is too large')
    with archive.open(info) as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise BaseArchiveError('too_large', f'{name} is too large')
    return raw


def read_archive_head(archive: zipfile.ZipFile, version: int | None = None) -> dict:
    """The verified manifest and index of a base archive: {'format',
    'version', 'built_utc', 'games', 'index_sha256', 'index', 'raw_index'}.
    Raises BaseArchiveError when the archive is not a format 3 base (of
    `version`, when given), or its index is not the one its manifest names."""
    infos = archive.infolist()
    if len(infos) > BASE_ZIP_MEMBERS or sum(info.file_size for info in infos) > BASE_UNPACKED_LIMIT:
        raise BaseArchiveError('too_large', 'the archive is too large')
    try:
        manifest = json.loads(_member(archive, 'manifest.json', BASE_MANIFEST_LIMIT) or b'')
    except ValueError as error:
        raise BaseArchiveError('format', 'no manifest') from error
    if (not isinstance(manifest, dict) or type(manifest.get('format')) is not int
            or manifest['format'] not in BASE_INDEX_FORMATS
            or not _count(manifest.get('version')) or (version is not None and manifest['version'] != version)
            or not isinstance(manifest.get('index_sha256'), str) or not _SHA256.fullmatch(manifest['index_sha256'])):
        raise BaseArchiveError('format', 'unknown manifest')
    raw = _member(archive, 'index.json', BASE_INDEX_JSON_LIMIT)
    if raw is None or hashlib.sha256(raw).hexdigest() != manifest['index_sha256']:
        raise BaseArchiveError('checksum', 'the index is not the one the manifest names')
    index = parse_base_index(raw, manifest['version'])
    if index is None:
        raise BaseArchiveError('format', 'unknown index')
    return {'format': manifest['format'], 'version': manifest['version'], 'built_utc': _short(manifest.get('built_utc')) or index['built_utc'],
            'games': len(index['games']), 'index_sha256': manifest['index_sha256'], 'index': index,
            'raw_index': raw}


@lru_cache(maxsize=2)
def _installer_head(path: str, size: int, modified: int):
    try:
        with zipfile.ZipFile(path) as archive:
            head = read_archive_head(archive)
            names = frozenset(match.group(1) for match in map(_ENTRY_NAME.fullmatch, archive.namelist()) if match)
    except (OSError, zipfile.BadZipFile, BaseArchiveError, NotImplementedError, RuntimeError):
        return None
    head.pop('raw_index')
    return {**head, 'entries': names}


def installer_base() -> dict | None:
    """The installer's copy as {'version', 'built_utc', 'games',
    'index_sha256', 'index', 'entries' (the entry hashes it holds)}, or None
    when it is absent or not a base. Read again when the file changes."""
    path = installer_base_path()
    try:
        stat = path.stat()
    except OSError:
        return None
    return _installer_head(str(path), stat.st_size, stat.st_mtime_ns)


def _state_path() -> Path:
    return base_directory() / 'state.json'


def read_base_state() -> dict | None:
    """base/state.json as {'version', 'index_sha256', 'origin', 'service',
    'cursor'}, or None when it is absent or malformed."""
    try:
        data = json.loads(_state_path().read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if (not isinstance(data, dict) or not _count(data.get('version')) or data.get('origin') not in BASE_ORIGINS
            or not isinstance(data.get('index_sha256'), str) or not _SHA256.fullmatch(data['index_sha256'])):
        return None
    return {'version': data['version'], 'index_sha256': data['index_sha256'], 'origin': data['origin'],
            'service': data['service'] if isinstance(data.get('service'), str) else '',
            'cursor': data['cursor'] if _count(data.get('cursor')) else 0}


def write_base_state(base: dict, service: str = '') -> None:
    state = {'version': base['version'], 'index_sha256': base['index_sha256'], 'origin': base['origin'],
             'service': service, 'cursor': base.get('cursor', 0)}
    _atomic_write(_state_path(), (json.dumps(state, indent=1, sort_keys=True) + '\n').encode('utf-8'))


def _downloaded_base(state: dict | None) -> dict | None:
    if not state or state['origin'] != 'download':
        return None
    try:
        with open(base_directory() / 'index.json', 'rb') as file:
            raw = file.read(BASE_INDEX_JSON_LIMIT + 1)
    except OSError:
        return None
    if hashlib.sha256(raw).hexdigest() != state['index_sha256']:
        return None
    index = parse_base_index(raw, state['version'])
    if index is None:
        return None
    return {'format': index['format'], 'version': state['version'], 'built_utc': index['built_utc'],
            'games': len(index['games']),
            'index_sha256': state['index_sha256'], 'index': index, 'origin': 'download', 'cursor': state['cursor'], 'store': 'files'}


def local_base() -> dict | None:
    """The base in use: {'version', 'built_utc', 'games', 'index_sha256',
    'index', 'origin', 'cursor', 'store' ('copy', the program's; 'archive', kept_base's; 'files', unpacked)} or None. The
    downloaded one (the highest version, kept_base's on a tie), unless the
    installer's copy is newer (a program update brought a later base), is the very same base (the same index file: the
    copy needs nothing unpacked) or the download is damaged; without either, the copy. `cursor` is the highest record id the
    base is known to hold (0 when not known). Reads only."""
    state = read_base_state()
    local, kept = _downloaded_base(state), kept_base.local()
    if kept and (local is None or kept['version'] >= local['version']):
        local = kept
    installer = installer_base()
    if installer and (local is None or installer['version'] > local['version']
                      or (installer['version'] == local['version'] and installer['index_sha256'] == local['index_sha256'])):
        cursor = next((known['cursor'] for known in (state, local) if known and known['version'] == installer['version']
                       and known['index_sha256'] == installer['index_sha256']), 0)
        return {'format': installer['format'], 'version': installer['version'], 'built_utc': installer['built_utc'],
                'games': installer['games'], 'index_sha256': installer['index_sha256'], 'index': installer['index'],
                'origin': 'installer', 'cursor': cursor, 'store': 'copy'}
    return local


def settle_local_base(service: str = '') -> dict | None:
    """`local_base`, with the store made to say so: the first run on the
    installer's copy points state.json at it (nothing is copied), a newer copy
    replaces the download, and the entries no index names any more are removed.
    When the copy is the base in use, the entries it holds itself go too: a
    complete base downloaded before a program update leaves about 1 GB of them."""
    kept_base.settle()
    base = local_base()
    if base is None or base['store'] == 'archive':
        return base
    state = read_base_state()
    if (state is None or state['version'] != base['version'] or state['origin'] != base['origin']
            or state['index_sha256'] != base['index_sha256']):
        if base['origin'] == 'installer':
            try:
                (base_directory() / 'index.json').unlink(missing_ok=True)
            except OSError:
                pass
        write_base_state(base, service)
        prune_entries(base['index'])
    if base['origin'] == 'installer':
        drop_held_entries()
        kept_base.forget()
    return base


class BaseEntries:
    """Entry texts of the local base: the local folder first, then the archive kept_base holds, then the
    installer's copy (both opened read-only for as long as this object is used)."""

    def __init__(self):
        self.folder = base_directory() / 'entries'
        self.archive = None
        self.held = frozenset()
        self.kept = kept_base.Reader()

    def __enter__(self):
        self.kept.open()
        head = installer_base()
        if head:
            try:
                self.archive = zipfile.ZipFile(installer_base_path())
                self.held = head['entries']
            except (OSError, zipfile.BadZipFile):
                self.archive = None
        return self

    def __exit__(self, *exc):
        self.kept.close()
        if self.archive is not None:
            self.archive.close()
            self.archive = None

    def text(self, sha: str) -> bytes | None:
        """The bytes of entry `sha` (their hash is the caller's to check), or
        None when none of them has it."""
        if not _SHA256.fullmatch(sha):
            return None
        try:
            with open(self.folder / f'{sha}.json', 'rb') as file:
                raw = file.read(BASE_ENTRY_LIMIT + 1)
            if len(raw) <= BASE_ENTRY_LIMIT:
                return raw
        except OSError:
            pass
        raw = self.kept.text(sha)
        if raw is not None:
            return raw
        if self.archive is not None and sha in self.held:
            try:
                return _member(self.archive, f'entries/{sha}.json', BASE_ENTRY_LIMIT)
            except (OSError, zipfile.BadZipFile, BaseArchiveError, RuntimeError, NotImplementedError):
                return None
        return None


RESUME_KEPT = 7 * 86400.0       # seconds the beginning of a complete base waits for the next update (online._resume_path)


def clean_leftovers(older: float = 3600.0, now: float | None = None) -> int:
    """Remove the unfinished files of a base update that ended with its process: a download never applied, an entry never
    put in place. Only files this module and online.py name so, and not touched for `older` seconds."""
    import time
    now, removed = time.time() if now is None else now, 0
    for folder, pattern, age in ((base_directory(), 'download-*.part', older), (base_directory() / 'entries', '*.tmp', older),
                                 (kept_base.entries_directory(), '*.tmp', older), (kept_base.directory(), '*.tmp', older),
                                 (base_directory(), 'resume-*.part', max(older, RESUME_KEPT))):
        for path in folder.glob(pattern):
            try:
                if now - path.stat().st_mtime > age:
                    path.unlink()
                    removed += 1
            except OSError:
                pass
    return removed


def prune_entries(index: dict) -> int:
    """Remove the local entries no game of `index` names. The count removed."""
    wanted = {game['entry'] for game in index['games'].values()}
    removed = 0
    try:
        names = list((base_directory() / 'entries').iterdir())
    except OSError:
        return 0
    for path in names:
        match = re.fullmatch(r'([0-9a-f]{64})\.json', path.name)
        if match and match.group(1) not in wanted:
            try:
                path.unlink()
                removed += 1
            except OSError:
                pass
    return removed


def drop_held_entries() -> int:
    """Remove the local entries the installer's copy holds too. Only for a base in use that is that copy: one that came later
    by differences keeps them, so that a program put back to an older copy still finds every entry its index names. Each entry is
    read from the copy and its hash checked before the local file goes. The count removed."""
    folder, removed = base_directory() / 'entries', 0
    try:
        names = {match.group(1) for match in (re.fullmatch(r'([0-9a-f]{64})\.json', path.name) for path in folder.iterdir()) if match}
    except OSError:
        return 0
    head = installer_base() if names else None
    if head is None:
        return 0
    try:
        with zipfile.ZipFile(installer_base_path()) as archive:
            for sha in sorted(names & head['entries']):
                try:
                    raw = _member(archive, f'entries/{sha}.json', BASE_ENTRY_LIMIT)
                except (zipfile.BadZipFile, zlib.error, BaseArchiveError, RuntimeError, NotImplementedError):
                    continue             # the copy's is damaged: the local one stays, and is read first
                if raw is None or hashlib.sha256(raw).hexdigest() != sha:
                    continue
                try:
                    (folder / f'{sha}.json').unlink()
                    removed += 1
                except OSError:
                    pass
    except (OSError, zipfile.BadZipFile):
        pass
    return removed


# A base's entries are written by a few threads (2 December 2026: one after the other, each waits for the disk): at most this
# many, within the PC's logical CPUs or, while conversions run, their share of them (core_budget).
BASE_WRITERS = 8
BASE_WAITING_BYTES = 64 * 1024 * 1024       # entries read and not yet on the disk, beyond the one being handed over


def _write_flushed(fd: int, raw: bytes) -> None:
    """One entry's temporary file, on the disk when this returns; `fd` is closed whatever happens."""
    with os.fdopen(fd, 'wb') as file:
        file.write(raw)
        file.flush()
        os.fsync(file.fileno())


def apply_base_archive(path: Path, *, version: int, service: str = '', cursor: int = 0, progress=None, complete: bool = False) -> dict:
    """Make the base archive at `path` the local base. A `complete` one is kept as it is (kept_base.install, which moves the
    file). A difference, whose index is the complete index of `version`, is verified and its entries are laid in the store of the
    base in use:
    every entry it carries is checked against the hash that names it, the
    index against its manifest, and every entry the index names must be held
    by the archive, the local folder or the installer's copy. Nothing changes
    until all of it holds; the state file is written last. Raises
    BaseArchiveError (nothing applied) or OSError (the store may keep entries
    that nothing names, removed by the next pruning). Returns `local_base`.
    The archive is read and checked on the calling thread; a few others write
    (BASE_WRITERS). Every file is flushed to the disk before the first one takes
    its name, and all the writes are over before anything is undone.
    `progress(stage, done, total)` hears, on the calling thread, ('base_check',
    entries checked and on the disk, in the archive's order, entries) then
    ('base_install', entries put in place, entries)."""
    from collections import deque
    from concurrent.futures import ThreadPoolExecutor
    from . import core_budget
    if complete:
        try:
            return kept_base.install(path, version=version, service=service, cursor=cursor, progress=progress)
        except zipfile.BadZipFile as error:
            raise BaseArchiveError('format', 'not a zip file') from error
    kept = local_base()
    kept = kept if kept and kept['store'] == 'archive' else None
    folder = kept_base.entries_directory() if kept else base_directory() / 'entries'
    written = []
    told = progress if progress is not None else lambda stage, done, total: None
    try:
        with zipfile.ZipFile(path) as archive:
            head = read_archive_head(archive, version)
            require_room_for(folder, sum(info.file_size for info in archive.infolist()))
            index = head['index']
            wanted = {game['entry'] for game in index['games'].values()}
            installer = (installer_base() or {}).get('entries', frozenset())
            # What need not be written: the copy's entries, or, on a kept archive, that archive's own (it stands without the copy).
            held = kept['entries'] if kept else installer
            carried = set()
            entries = [(match.group(1), info) for info in archive.infolist()
                       if (match := _ENTRY_NAME.fullmatch(info.filename)) and match.group(1) in wanted and not info.is_dir()]
            done, waiting = 0, deque()       # (the write or None for an entry already held, its size), in the archive's order

            def settle():
                nonlocal done
                write, _ = waiting.popleft()
                if write is not None:
                    write.result()           # raises what the write raised
                done += 1
                if done < len(entries):
                    told('base_check', done, len(entries))
            writers = core_budget.workers(BASE_WRITERS)
            with ThreadPoolExecutor(writers, thread_name_prefix='base-write') as pool:
                # Leaving this block, by a failure too, waits for every write handed over: no file is left open.
                if entries:
                    told('base_check', 0, len(entries))
                for sha, info in entries:
                    carried.add(sha)
                    if sha in held or (folder / f'{sha}.json').is_file():
                        waiting.append((None, 0))   # content-addressed: what is held under this name is this entry
                    else:
                        raw = _member(archive, info.filename, BASE_ENTRY_LIMIT)
                        if raw is None or hashlib.sha256(raw).hexdigest() != sha:
                            raise BaseArchiveError('checksum', f'entry {sha[:12]} is not the one its name says')
                        folder.mkdir(parents=True, exist_ok=True)
                        fd, temporary = tempfile.mkstemp(prefix=sha + '.', suffix='.tmp', dir=folder)
                        written.append((temporary, folder / f'{sha}.json'))
                        waiting.append((pool.submit(_write_flushed, fd, raw), len(raw)))
                    while waiting and (len(waiting) > 2 * writers or sum(size for _, size in waiting) > BASE_WAITING_BYTES
                                       or waiting[0][0] is None or waiting[0][0].done()):
                        settle()
                while waiting:
                    settle()
            for sha in wanted - carried - held - installer:
                if not (folder / f'{sha}.json').is_file():
                    raise BaseArchiveError('incomplete', f'entry {sha[:12]} is nowhere')
            told('base_check', len(entries), len(entries))
        for done, (temporary, target) in enumerate(written):
            told('base_install', done, len(written))
            os.replace(temporary, target)
        told('base_install', len(written), len(written))
        written = []
        if kept:
            return kept_base.commit_difference(head, service=service, cursor=cursor)
        target = base_directory() / 'index.json'
        try:
            earlier = target.read_bytes()
        except OSError:
            earlier = None
        _atomic_write(target, head['raw_index'])
        base = {'format': head['format'], 'version': head['version'], 'built_utc': head['built_utc'],
                'games': head['games'], 'index_sha256': head['index_sha256'], 'index': index, 'origin': 'download',
                'cursor': cursor, 'store': 'files'}
        try:
            write_base_state(base, service)
        except BaseException:
            # The state is the commit point: until it is written, the earlier index stays.
            try:
                if earlier is None:
                    target.unlink(missing_ok=True)
                else:
                    _atomic_write(target, earlier)
            except OSError:
                pass
            raise
        prune_entries(index)
        return base
    except zipfile.BadZipFile as error:
        raise BaseArchiveError('format', 'not a zip file') from error
    finally:
        for temporary, _ in written:
            try:
                os.unlink(temporary)
            except OSError:
                pass


def missing_entries(base: dict) -> set:
    """The entries the index of `base` (`local_base`) names and that nothing here holds any more: a file deleted, or the
    program's copy no longer beside the program. By their names only, as `apply_base_archive` looks for them."""
    folder = kept_base.entries_directory() if base['store'] == 'archive' else base_directory() / 'entries'
    held = base.get('entries', frozenset()) | (installer_base() or {}).get('entries', frozenset())
    wanted = {game['entry'] for game in base['index']['games'].values()} - held
    return wanted - {path.stem for path in kept_base._entry_files(folder)} if wanted else wanted


def base_facts() -> dict:
    """The local base in a few figures, for `doctor` and the command line: {'version' (None without a base), 'store' ('copy': the
    program's own, read in place; 'archive': a complete base kept as downloaded; 'files': unpacked), 'files' and 'bytes' (what
    datas/knowledge/base holds), 'copy_version' (the program's copy, or None), 'missing' (`missing_entries`, a count)}. Reads only."""
    base, copy = local_base(), installer_base()
    sizes = []
    for folder, _, names in os.walk(base_directory()):
        for name in names:
            try:
                sizes.append(os.path.getsize(os.path.join(folder, name)))
            except OSError:
                pass
    return {'version': base['version'] if base else None, 'store': base['store'] if base else None, 'files': len(sizes),
            'bytes': sum(sizes), 'copy_version': copy['version'] if copy else None, 'missing': len(missing_entries(base)) if base else 0}


def read_qualified_bank() -> dict:
    """{system: {identity: record}} of the qualified bank ({} when absent or
    unreadable), CPS-1's schema 3 side bank included."""
    path = qualified_bank_path()
    try:
        bank = read(path)['consoles'] if path.is_file() else {}
    except (OSError, ValueError, EOFError, zlib.error):
        bank = {}
    try:
        side = read_side_bank(qualified_v3_path()) if qualified_v3_path().is_file() else {}
    except (OSError, ValueError, EOFError, zlib.error):
        side = {}
    for key, record in side.items():
        system, _, identity = key.partition(':')
        bank.setdefault(system, {})[identity] = record
    return bank


def write_qualified_bank(consoles: dict) -> None:
    """The schema 1 bank and, apart, the schema 3 side bank. The schema 1 file is rewritten from its own consoles
    only, so it is byte for byte what it was before CPS-1 shared (and a side bank never reaches a schema 1
    writer). The side bank keeps, as stored, the games this converter does not read (`write_side_bank`)."""
    legacy, only = split_payload({'schema': 1, 'consoles': consoles})
    refuse_to_drop_games(qualified_bank_path())
    refuse_to_overwrite_side_bank(qualified_v3_path())
    write_packed(qualified_bank_path(), validate_payload(
        {'schema': 1, 'consoles': {system: games for system, games in sorted(legacy['consoles'].items()) if games}}))
    side = {record['game']: record for games in only.values() for record in games.values()}
    if side or qualified_v3_path().is_file():
        write_side_bank(qualified_v3_path(), side)
