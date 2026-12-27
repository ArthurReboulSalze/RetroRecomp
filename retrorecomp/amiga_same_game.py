"""The same Amiga game in another archive: a WHDLoad install packed again (another LHA tool, other dates, another collection's
icons and readme) is found converted when the game in it is (MIT).

A game's identity stays the SHA-256 of the archive the player gave (amiga.py): reports, saves, paths and the library are keyed by
it, and nothing here changes that. Two archives of one install differ in their bytes as soon as they were packed again: a
player who converted a WHDLoad collection, then queued another collection of the same games (2,300 of them, 21 December 2026),
saw every row « waiting », and a batch would have converted each game a second time beside the first (« Game (2).exe »).

What the game is, then, is read from what the conversion takes from the archive (`amiga_whdload.install`): the slave's bytes and
the data files below the install's data folder, by their path there (letter case ignored), size and stored CRC-16. Packaging is
left out: the icons (the install already leaves the top-level ones out), a readme, a guide, a FILE_ID.DIZ, a launcher's
picture. The folder the install sits in is not part of it (« CannonFodder/ » or « Cannon Fodder/ »). Only the slave is
decompressed: a collection of thousands of archives is read in minutes, never in hours (amiga_lha is pure Python). The
container is read by amiga_media, an LHA archive or a hard-disk image alike. Their stored checksums differ in kind (an LHA
member's CRC-16, a volume file's CRC-32), so an install is matched with installs of its own kind only: an .hdf of a game
converted from an .lha stays « waiting », as before.

This is a strict key on purpose: two archives whose game files differ in a single byte (another version, another language
with the same multi-version slave, a patched data file) give two keys, and the row stays « waiting » as before. The failure
it can have is the old behaviour, never a game shown converted that is not.

The existing conversions are found through their reports (`rom.path`, the archive they were converted from, checked against
the report's own digest): a report whose archive is gone or changed is not matched. The keys are remembered in
datas/amiga-same-game.json by the archive's path, size and date, so a second scan reads no archive again.

A judge module: it says which converted game a queued archive holds; it puts nothing into a game (stamp_inputs.JUDGE_MODULES).
"""
from __future__ import annotations

import atexit
import hashlib
import json
import os
import posixpath
from pathlib import Path
from threading import Lock
import weakref

from . import amiga_media, report_folders

# The key's version: raised when what it reads changes, so that remembered keys of an older reading are never compared.
REVISION = 1
STORE = 'amiga-same-game.json'
# Files of an install that are its packaging, not the game (compared by their lower-case name, anywhere below the data folder).
PACKAGING_NAMES = frozenset(('readme', 'readme.txt', 'readme.md', 'read.me', 'file_id.diz', 'igame.iff', 'igame.png',
                             'manual.txt', 'manual.guide', 'manual'))
PACKAGING_SUFFIXES = ('.info', '.guide', '.diz')

# Keys learned before the store is written again (a scan of thousands of archives writes it now and then, and once at exit).
SAVE_EVERY = 64

_lock = Lock()
_store: dict | None = None
_dirty = 0


def packaging(relative: str) -> bool:
    """Whether a member below the data folder is the install's packaging rather than the game's files."""
    name = posixpath.basename(relative).casefold()
    return name in PACKAGING_NAMES or name.endswith(PACKAGING_SUFFIXES)


def content_key(blob: bytes, slave: str = '') -> str:
    """The key of the game an archive holds (see the module's text); `slave` names one game of an archive of several. '' when
    the archive is no install the converter reads."""
    from . import amiga_whdload
    try:
        install = amiga_whdload.install(blob, choose=slave or None)
        member = next(m for m in amiga_media.members(blob) if m.name == install.slave_path)
        code = amiga_media.extract(blob, member)
    except (ValueError, StopIteration, IndexError):
        return ''
    digest = hashlib.sha256(b'rr-amiga-same-game\0%d\0' % REVISION)
    digest.update(hashlib.sha256(code).digest())
    for relative, found in sorted(install.files.items(), key=lambda pair: (pair[0].casefold(), pair[0])):
        if found.name.endswith('/') or packaging(relative):
            continue
        digest.update(f'{relative.casefold()}\0{found.size}\0{found.crc}\n'.encode('utf-8', 'surrogateescape'))
    return digest.hexdigest()


def _path_of_store() -> Path:
    from .paths import data_directory
    return data_directory() / STORE


def _remembered() -> dict:
    global _store
    if _store is None:
        try:
            data = json.loads(_path_of_store().read_text(encoding='utf-8'))
            _store = data['keys'] if isinstance(data, dict) and data.get('revision') == REVISION \
                and isinstance(data.get('keys'), dict) else {}
        except (OSError, ValueError, KeyError):
            _store = {}
    return _store


def save() -> None:
    """Write the remembered keys when new ones were learned (every SAVE_EVERY keys, after reading a folder's reports, at exit)."""
    global _dirty
    with _lock:
        if not _dirty or _store is None:
            return
        from .library import atomic_json
        try:
            path = _path_of_store()
            path.parent.mkdir(parents=True, exist_ok=True)
            atomic_json(path, {'revision': REVISION, 'keys': _store})
            _dirty = 0
        except OSError:
            pass                    # a store that cannot be written is read again next time: never a scan in error


def archive_key(path, slave: str = '', expected_sha256: str = '') -> str:
    """The key of the archive at `path` (one game of several: `slave`), remembered by its path, size and date. With
    `expected_sha256`, an archive whose bytes are not those any more gives ''."""
    global _dirty
    try:
        info = os.stat(path)
    except OSError:
        return ''
    place = os.path.normcase(os.path.abspath(path)) + ('|' + slave if slave else '')
    stamp = [info.st_size, info.st_mtime_ns]
    with _lock:
        known = _remembered().get(place)
    if isinstance(known, dict) and known.get('stat') == stamp and (not expected_sha256 or known.get('sha256') == expected_sha256):
        return known.get('key') or ''
    try:
        blob = Path(path).read_bytes()
    except OSError:
        return ''
    whole = hashlib.sha256(blob).hexdigest()
    key = content_key(blob, slave)
    with _lock:
        _remembered()[place] = {'stat': stamp, 'sha256': whole, 'key': key}
        _dirty += 1
        due = _dirty >= SAVE_EVERY
    if due:
        save()
    return key if not expected_sha256 or whole == expected_sha256 else ''


class Converted:
    """The converted games of one machine folder by their key, read once per scan (a queue of 5,000 archives reads each report
    once, never once per archive)."""

    def __init__(self):
        self.folders: dict[str, dict[str, list[tuple[Path, str]]]] = {}

    def of(self, machine_folder) -> dict[str, list[tuple[Path, str]]]:
        place = os.path.normcase(os.path.abspath(machine_folder))
        found = self.folders.get(place)
        if found is None:
            found = self.folders[place] = _converted(Path(machine_folder))
        return found


def _converted(machine_folder: Path) -> dict[str, list[tuple[Path, str]]]:
    """key -> [(report, identity)] of every Amiga report of the folder whose archive is still there, unchanged."""
    found: dict[str, list[tuple[Path, str]]] = {}
    for report in report_folders.report_files(machine_folder):
        data = report_folders.read_report(report)
        rom = data.get('rom') if isinstance(data, dict) else None
        if not isinstance(rom, dict) or not str(rom.get('format', '')).startswith('whdload-') or data.get('rebuilt'):
            continue
        identity, source = rom.get('sha256'), rom.get('path')
        if not report_folders.valid(identity) or not isinstance(source, str) or not source:
            continue
        variant = rom.get('variant') if isinstance(rom.get('variant'), str) else ''
        whole = rom.get('archive_sha256') if variant else identity
        key = archive_key(source, variant, whole if isinstance(whole, str) else '')
        if key:
            found.setdefault(key, []).append((report, identity))
    save()
    return found


atexit.register(save)
# One reading of the converted games per scan: kept beside the scan's report_folders.Listing, dropped with it.
_per_scan: 'weakref.WeakKeyDictionary' = weakref.WeakKeyDictionary()


def same_game_export(item, machine_folder, listing=None):
    """The export (report_folders.Export) of the same game converted from another archive in `machine_folder`, None when there
    is none. `listing` (the scan's report_folders.Listing): the folder's reports are read once for its life. The queued
    archive's own identity is never answered here: report_folders.find_export answers it first."""
    key = archive_key(item.path, getattr(item, 'variant', '') or '')
    if not key:
        return None
    if listing is None:
        converted = Converted()
    else:
        with _lock:
            converted = _per_scan.setdefault(listing, Converted())
    for report, identity in sorted(converted.of(machine_folder).get(key, ()), key=lambda pair: str(pair[0])):
        if identity == item.sha256:
            continue
        found = report_folders.export_of(report, identity, machine_folder)
        if found is not None:
            return found
    return None
