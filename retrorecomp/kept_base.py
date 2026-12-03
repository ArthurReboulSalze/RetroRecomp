"""A complete base of paths, kept as the archive it was downloaded as: format 2 of the local store.

`knowledge_exchange` keeps the base of paths in `datas/knowledge/base/`. Its first format unpacks every entry of a complete
base (base 30: 6,515 files, 1,002 MiB for an archive of 209 MiB). Here the archive stays as it is and is read in place, as the
program's own copy is. Everything is in a folder of its own, which a converter before 1.15.0 neither reads nor cleans:

    v2/store.json            {"format": 2, "version", "index_sha256", "archive", "archive_sha256", "service", "cursor", "replacing"}
    v2/index-<sha12>.json    the complete index of the base in use
    v2/base-<sha12>.zip      the last complete base, as downloaded
    v2/entries/<sha>.json    the entries that came later, by differences

`store.json` is the commit point: it is written last, after everything it names is on the disk, and the files it names carry their
own hash in their name, so a write that does not finish leaves the base in use whole. `replacing` is true until the files of
format 1 that this base replaces are removed (`tidy` ends what a power cut left). A `store.json` of another number is left alone
and takes no part. Reading an entry that is not what its name says leaves a mark: the next start hashes the whole archive and,
when it is damaged, forgets this store, so that the next update downloads a complete base again."""
from __future__ import annotations

from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import re
import zipfile
import zlib

FORMAT = 2
_SHA256 = re.compile(r'[0-9a-f]{64}')
_ARCHIVE = re.compile(r'base-[0-9a-f]{12}\.zip')
_INDEX = re.compile(r'index-[0-9a-f]{12}\.json')


def directory() -> Path:
    from .knowledge_exchange import base_directory
    return base_directory() / 'v2'


def entries_directory() -> Path:
    return directory() / 'entries'


def _mark() -> Path:
    return directory() / 'check-the-archive'


def read_state() -> dict | None:
    """v2/store.json, checked, or None (absent, malformed, another format)."""
    try:
        data = json.loads((directory() / 'store.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    count = lambda value: type(value) is int and value >= 0
    if (not isinstance(data, dict) or type(data.get('format')) is not int or data['format'] != FORMAT or not count(data.get('version'))
            or not all(isinstance(data.get(name), str) and _SHA256.fullmatch(data[name]) for name in ('index_sha256', 'archive_sha256'))
            or not isinstance(data.get('archive'), str) or not _ARCHIVE.fullmatch(data['archive'])):
        return None
    return {'version': data['version'], 'index_sha256': data['index_sha256'], 'archive': data['archive'],
            'archive_sha256': data['archive_sha256'], 'service': data['service'] if isinstance(data.get('service'), str) else '',
            'cursor': data['cursor'] if count(data.get('cursor')) else 0, 'replacing': data.get('replacing') is True}


def _write_state(state: dict) -> None:
    from .knowledge_exchange import _atomic_write
    _atomic_write(directory() / 'store.json', (json.dumps({'format': FORMAT, **state}, indent=1, sort_keys=True) + '\n').encode('utf-8'))


@lru_cache(maxsize=2)
def _names(path: str, size: int, modified: int):
    """The entry hashes the archive holds, or None when it is not a zip file (its directory is read, nothing else)."""
    from .knowledge_exchange import _ENTRY_NAME
    try:
        with zipfile.ZipFile(path) as archive:
            return frozenset(match.group(1) for match in map(_ENTRY_NAME.fullmatch, archive.namelist()) if match)
    except (OSError, zipfile.BadZipFile, NotImplementedError, RuntimeError):
        return None


def archive_path(state: dict) -> Path:
    return directory() / state['archive']


def local() -> dict | None:
    """The base kept here, as `knowledge_exchange.local_base` gives one, with 'store' 'archive' and 'entries' (the hashes the
    archive holds); None when there is none, or when its index or its archive cannot be read."""
    from .knowledge_exchange import BASE_INDEX_JSON_LIMIT, parse_base_index
    state = read_state()
    if state is None:
        return None
    try:
        stat = archive_path(state).stat()
        with open(directory() / f"index-{state['index_sha256'][:12]}.json", 'rb') as file:
            raw = file.read(BASE_INDEX_JSON_LIMIT + 1)
    except OSError:
        return None
    names = _names(str(archive_path(state)), stat.st_size, stat.st_mtime_ns)
    index = parse_base_index(raw, state['version']) if hashlib.sha256(raw).hexdigest() == state['index_sha256'] else None
    if names is None or index is None:
        return None
    return {'format': index['format'], 'version': state['version'], 'built_utc': index['built_utc'], 'games': len(index['games']),
            'index_sha256': state['index_sha256'], 'index': index, 'origin': 'download', 'cursor': state['cursor'],
            'store': 'archive', 'entries': names}


def _flush(path: Path) -> None:
    with open(path, 'r+b') as file:
        os.fsync(file.fileno())


def _flush_folder(folder: Path) -> None:
    """The names in a folder, on the disk (Linux; Windows has no such call and its file system keeps its own journal)."""
    if os.name == 'nt':
        return
    descriptor = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _file_sha256(path: Path) -> str:
    with open(path, 'rb') as file:
        return hashlib.file_digest(file, 'sha256').hexdigest()


def install(path: Path, *, version: int, service: str = '', cursor: int = 0, progress=None) -> dict:
    """Make the complete base at `path` (a file on the same disk as the store; it is moved) the base in use. Every entry its
    index names is read from the archive and checked against its hash before anything changes. Raises BaseArchiveError or
    OSError, the earlier base in use. The steps told are those of `knowledge_exchange.apply_base_archive`."""
    from .knowledge_exchange import BASE_ENTRY_LIMIT, BaseArchiveError, _atomic_write, _member, read_archive_head
    told = progress if progress is not None else lambda stage, done, total: None
    with zipfile.ZipFile(path) as archive:
        head = read_archive_head(archive, version)
        wanted = sorted({game['entry'] for game in head['index']['games'].values()})
        told('base_check', 0, len(wanted))
        for done, sha in enumerate(wanted, 1):
            try:
                raw = _member(archive, f'entries/{sha}.json', BASE_ENTRY_LIMIT)
            except zlib.error as error:
                raise BaseArchiveError('checksum', f'entry {sha[:12]} cannot be read') from error
            if raw is None:
                raise BaseArchiveError('incomplete', f'entry {sha[:12]} is not in the complete base')
            if hashlib.sha256(raw).hexdigest() != sha:
                raise BaseArchiveError('checksum', f'entry {sha[:12]} is not the one its name says')
            told('base_check', done, len(wanted))
    told('base_install', 0, 1)
    folder = directory()
    folder.mkdir(parents=True, exist_ok=True)
    digest = _file_sha256(path)
    target = folder / f'base-{digest[:12]}.zip'
    _flush(path)
    if not (target.is_file() and _file_sha256(target) == digest):       # the same one may be there, open in a batch
        os.replace(path, target)
    _atomic_write(folder / f"index-{head['index_sha256'][:12]}.json", head['raw_index'])
    _flush_folder(folder)
    _write_state({'version': head['version'], 'index_sha256': head['index_sha256'], 'archive': target.name,
                  'archive_sha256': digest, 'service': service, 'cursor': cursor, 'replacing': True})
    _flush_folder(folder)
    told('base_install', 1, 1)
    _mark().unlink(missing_ok=True)
    tidy()
    return local()


def commit_difference(head: dict, *, service: str, cursor: int) -> dict:
    """The index of a difference whose entries are already in `entries/`: the kept archive stays, the index changes."""
    from .knowledge_exchange import _atomic_write
    state = read_state()
    _atomic_write(directory() / f"index-{head['index_sha256'][:12]}.json", head['raw_index'])
    _flush_folder(directory())
    _write_state({**state, 'version': head['version'], 'index_sha256': head['index_sha256'], 'service': service, 'cursor': cursor})
    _flush_folder(directory())
    tidy()
    return local()


def _remove(path: Path) -> bool:
    try:
        path.unlink(missing_ok=True)
        return True
    except OSError:                # open in a batch (Windows): the next start removes it
        return False


def tidy() -> None:
    """What the base in use no longer needs: former archives and indexes, entries no game names or the archive holds, and, while
    the store says `replacing`, the files of format 1. Those go state first: without it a converter before 1.15.0 takes the
    program's copy, and never an index whose entries are gone."""
    from .knowledge_exchange import _state_path, base_directory
    state, base = read_state(), local()
    if state is None or base is None:
        return
    for path in directory().iterdir():
        if ((_ARCHIVE.fullmatch(path.name) and path.name != state['archive'])
                or (_INDEX.fullmatch(path.name) and path.name != f"index-{state['index_sha256'][:12]}.json")):
            _remove(path)
    needed = {game['entry'] for game in base['index']['games'].values()} - base['entries']
    for path in _entry_files(entries_directory()):
        if path.stem not in needed:
            _remove(path)
    if state['replacing'] and _remove(_state_path()):
        done = _remove(base_directory() / 'index.json')
        for path in _entry_files(base_directory() / 'entries'):
            done &= _remove(path)
        if done:
            _write_state({**state, 'replacing': False})


def _entry_files(folder: Path) -> list[Path]:
    try:
        return [path for path in folder.iterdir() if re.fullmatch(r'[0-9a-f]{64}\.json', path.name)]
    except OSError:
        return []


def forget() -> None:
    """Remove this store: the program's copy is the base in use, or the archive is damaged."""
    state = directory() / 'store.json'
    if not state.is_file() or not _remove(state):
        return
    for path in directory().iterdir():
        if _ARCHIVE.fullmatch(path.name) or _INDEX.fullmatch(path.name):
            _remove(path)
    for path in _entry_files(entries_directory()):
        _remove(path)
    _remove(_mark())


def settle() -> None:
    """At the start of a batch or an update: an archive a reading found wrong is hashed and, when damaged, forgotten; what an
    earlier removal could not end is ended."""
    state = read_state()
    if state is None:
        return
    if _mark().is_file():
        try:
            whole = _file_sha256(archive_path(state)) == state['archive_sha256']
        except OSError:
            whole = False
        if not whole:
            forget()
            return
        _remove(_mark())
    tidy()


class Reader:
    """The entries of this store, the archive open for as long as this object is used."""

    def __init__(self):
        self.folder, self.archive, self.held = entries_directory(), None, frozenset()

    def open(self) -> None:
        state, base = read_state(), local()
        if state is None or base is None:
            return
        try:
            self.archive, self.held = zipfile.ZipFile(archive_path(state)), base['entries']
        except (OSError, zipfile.BadZipFile):
            self.archive = None

    def close(self) -> None:
        if self.archive is not None:
            self.archive.close()
            self.archive = None

    def text(self, sha: str) -> bytes | None:
        """The bytes of entry `sha`, their hash checked; None when this store has not got it whole."""
        from .knowledge_exchange import BASE_ENTRY_LIMIT, BaseArchiveError, _member
        try:
            raw = (self.folder / f'{sha}.json').read_bytes()
            if hashlib.sha256(raw).hexdigest() == sha:
                return raw
        except OSError:
            pass
        if self.archive is None or sha not in self.held:
            return None
        try:
            raw = _member(self.archive, f'entries/{sha}.json', BASE_ENTRY_LIMIT)
        except (OSError, zipfile.BadZipFile, zlib.error, BaseArchiveError, RuntimeError, NotImplementedError):
            raw = None
        if raw is not None and hashlib.sha256(raw).hexdigest() == sha:
            return raw
        try:
            _mark().write_bytes(b'')
        except OSError:
            pass
        return None
