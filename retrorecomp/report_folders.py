"""Where a game's conversion report lives: `<machine folder>/datas/reports/<folder>/conversion-report.json`, one folder per
game, found by the game's identity and never by its title (F-V11, 1.15.4).

The identity is the one the library index and the queue already use: the machine (its folder says it) and the ROM's SHA-256
(`BatchItem.sha256`, a report's `rom.sha256`; a file of several games: each game's own; a Neo Geo cartridge: its file's, as
the batch names it, the shared base's cartridge-and-BIOS key being read from the report when needed).

Names. A conversion of this release that finds no folder of its game names a new one after the identity alone
(`<sha256>`, the name the single-game command lines already used). Up to 1.15.3 the batch named it `<title slug>-<sha12>`
after the queue row's title, so a row retitled from the title cache between two conversions gave the same game two folders
(a player's 166 games, 17 December 2026). Every name that holds the identity's first 12 hex digits may be the game's (the
promise `batch.newer_export` already relies on), and only the report inside says whose it is: lookups read it.

Existing folders are never renamed: an untouched export of 1.15.3 keeps its folder, so its report is read where it was
written (freshness finds it « unchanged ») and a 1.15.3 converter reading the folder afterwards (one version back) still finds
it under the name it looks for. A conversion writes into the game's existing folder (`folder_for`), whatever its name, so it
reads what an earlier conversion left there.

Duplicates (`retire_duplicates`): when one identity has several folders and one of them is the report of the executable
that is there, the others that describe the same executable, or one that is gone, are moved whole, one rename each, into
`datas/reports-merged/` beside them: out of every listing (the scan, the queue, the batch read `datas/reports/*`), nothing
deleted, the learned data they hold still on disk under the games folder (where the Master System's conversion looks for older
outputs of the same ROM). What is never moved: a folder where anything was written within the hour (a conversion may still
be writing its build or learned data there, this converter's, 1.15.3's or another PC's on a NAS), a folder of a game this
process is converting (`converting`), a real report when the one kept is a report the scan rebuilt, and a folder that names
another executable that is there (a copy of the game beside it: another export). A move that fails leaves the folder as it
is. At most KEEP_MERGED folders of one name are kept in `reports-merged` (a converter of the release before that names the
game's folder again at each conversion never makes it grow), the oldest going first.

« Is this game converted, and where are its executable and its report » is answered by `find_export` alone: the queue and the
batch's previous export ask it, with the library's rows (`there`) when the caller has them. The executable that is there
decides; a list that says otherwise never does.

A folder name is only ever made from a whole identity (64 hex digits); anything else is refused (`name_for` raises), and
the batch falls back to the name of 1.15.3. The 64 digits are no longer than the titles 1.15.3 used (60 characters and 13),
and no build happens in a report folder (builds are under the converter's `.build`).

A judge module: it locates and moves report folders, it puts nothing into a game (stamp_inputs.JUDGE_MODULES)."""
from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import re
import shutil
from threading import Lock
import time
import uuid

REPORT = 'conversion-report.json'
MERGED = 'reports-merged'
# A folder written within this time may belong to a conversion still running (here or in another converter sharing the folder).
RECENT_SECONDS = 3600
# The entries looked at to date a folder; one that holds more is taken as recent (left as it is).
WALK_LIMIT = 4000
# Folders of one name kept in reports-merged.
KEEP_MERGED = 3
# The largest report read: a Nintendo 64 game's reached 55 MB (its route's full record). Up to 1.15.5 a report over 16 MB was taken as
# damaged, and the scan listed the game from a rebuilt one, its figures unknown.
MAX_REPORT = 128 * 1024 * 1024
SHA = re.compile('[0-9a-f]{64}')

_CONVERTING: dict[str, int] = {}
_CONVERTING_LOCK = Lock()


class converting:
    """`with converting(identity):` around a conversion of this process: no folder of that game is moved meanwhile."""

    def __init__(self, identity: str):
        self.identity = (identity or '').lower()

    def __enter__(self):
        with _CONVERTING_LOCK:
            _CONVERTING[self.identity] = _CONVERTING.get(self.identity, 0) + 1
        return self

    def __exit__(self, *exc):
        with _CONVERTING_LOCK:
            left = _CONVERTING.get(self.identity, 1) - 1
            if left:
                _CONVERTING[self.identity] = left
            else:
                _CONVERTING.pop(self.identity, None)
        return False


def busy(identity: str) -> bool:
    with _CONVERTING_LOCK:
        return identity.lower() in _CONVERTING


def reports_folder(machine_folder) -> Path:
    return Path(machine_folder) / 'datas' / 'reports'


def valid(identity) -> bool:
    return isinstance(identity, str) and bool(SHA.fullmatch(identity.lower()))


def name_for(identity: str) -> str:
    """The folder a new conversion of this game names: its identity alone. ValueError for anything but 64 hex digits."""
    if not valid(identity):
        raise ValueError(f'not a ROM identity: {identity!r}')
    return identity.lower()


def may_hold(name: str, identity: str) -> bool:
    """Whether a folder of this name may hold this game's report: its name holds the identity's first 12 hex digits."""
    return valid(identity) and identity[:12].lower() in name.casefold()


@dataclass
class Entry:
    """One report folder of a machine's folder, as its report says: whose game, which executable, rebuilt by the scan or not."""
    report: Path
    identity: str
    executable: str
    rebuilt: bool = False
    _modified: int | None = field(default=None, repr=False)

    @property
    def folder(self) -> Path:
        return self.report.parent

    @property
    def modified(self) -> int:
        if self._modified is None:
            try:
                self._modified = self.report.stat().st_mtime_ns
            except OSError:
                self._modified = 0
        return self._modified


def report_files(machine_folder):
    """Every report file of a machine's folder, one per report folder."""
    return reports_folder(machine_folder).glob('*/' + REPORT)


def read_bounded(path, limit: int) -> bytes | None:
    """A file's bytes, None when it holds more than `limit`. The size is asked first: `read(limit)` takes a buffer of the whole
    limit for each small file (128 MB a report made a scan of 2,100 games six times slower)."""
    with Path(path).open('rb') as stream:
        size = os.fstat(stream.fileno()).st_size
        raw = stream.read(min(size, limit) + 1)
    return raw if len(raw) <= limit else None


def read_report(report) -> dict | None:
    """The JSON of a report file; None when it is missing, damaged, too large or not an object."""
    try:
        raw = read_bounded(report, MAX_REPORT)
        data = json.loads(raw) if raw is not None else None
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def entry(report, data: dict | None = None) -> Entry | None:
    """The entry of one report file (its JSON already read: `data`), None when it is not a report of a game (unreadable, no
    identity, no executable file name)."""
    report = Path(report)
    if data is None:
        data = read_report(report)
    if not isinstance(data, dict):
        return None
    rom, name = data.get('rom'), data.get('executable')
    identity = rom.get('sha256') if isinstance(rom, dict) else None
    if (not isinstance(identity, str) or not SHA.fullmatch(identity) or not isinstance(name, str) or not name
            or Path(name).name != name):
        return None
    return Entry(report, identity, name, bool(data.get('rebuilt')))


class Listing:
    """The report folders of machine folders, listed once each (one directory read) and kept for the life of this object: a
    queue scan of 5,000 ROMs reads each machine's `datas/reports` once, never once per ROM. A folder created after the listing
    is not in it; the new name of a game is always looked for directly."""

    def __init__(self):
        self.names: dict[str, dict[str, list[str]]] = {}

    def candidates(self, machine_folder, identity: str) -> list[Path]:
        """The folders whose name may hold this game's report, the new name first."""
        if not valid(identity):
            return []
        reports = reports_folder(machine_folder)
        key = os.path.normcase(str(reports))
        index = self.names.get(key)
        if index is None:
            index = {}
            try:
                with os.scandir(reports) as entries:
                    for found in entries:
                        if found.is_dir(follow_symlinks=False):
                            # each run of 12 hex digits or more, by its first and last 12: `<slug>-<sha12>`, `<sha256>`
                            runs = re.findall('[0-9a-f]{12,}', found.name.casefold())
                            for digits in {part for run in runs for part in (run[:12], run[-12:])}:
                                index.setdefault(digits, []).append(found.name)
            except OSError:
                pass
            self.names[key] = index
        new = reports / name_for(identity)
        found = [new] if new.is_dir() else []
        found.extend(reports / name for name in sorted(index.get(identity[:12].lower(), ()))
                     if name != new.name and may_hold(name, identity))
        return found


def entries_of(machine_folder, identity: str, *, listing: Listing | None = None) -> list[Entry]:
    """The reports of this game in a machine's folder, read from the folders whose name may hold it."""
    listing = listing or Listing()
    found = []
    for folder in listing.candidates(machine_folder, identity):
        read = entry(folder / REPORT)
        if read is not None and read.identity == identity:
            found.append(read)
    return found


def choose(entries, machine_folder, executable: str = '') -> Entry | None:
    """The report that names the game best, the same whatever the order of `entries`: the one of `executable` when asked, then
    one whose executable is there, a real report before one the scan rebuilt, the newest, the new name, then by name."""
    entries = list(entries)
    if not entries:
        return None
    machine_folder = Path(machine_folder)
    wanted = executable.casefold()

    def rank(found: Entry):
        try:
            present = (machine_folder / found.executable).is_file()
        except OSError:
            present = False
        return (bool(wanted) and found.executable.casefold() == wanted, present, not found.rebuilt, found.modified,
                found.folder.name == name_for(found.identity), found.folder.name)
    return max(entries, key=rank)


def find(machine_folder, identity: str, *, executable: str = '', listing: Listing | None = None,
         entries=None) -> Path | None:
    """The report file of this game in a machine's folder (see `choose`), None when it has none. `entries`: its reports
    already read (the batch reads every report of the folder once). A game with one folder is answered from its name, its
    report unread (on a NAS, a queue of 5,000 ROMs would read each report twice): the caller reads it and checks whose it is."""
    if entries is None and not executable:
        folders = (listing or Listing()).candidates(machine_folder, identity)
        if len(folders) == 1 and (folders[0] / REPORT).is_file():
            return folders[0] / REPORT
    found = list(entries) if entries is not None else entries_of(machine_folder, identity, listing=listing)
    best = choose(found, machine_folder, executable)
    return best.report if best is not None else None


@dataclass
class Export:
    """A game that is converted: its executable, which is there, and its report. `data`: what the conversion measured, read
    from that report; None when the report is missing, unreadable or rebuilt by the scan (nothing was measured). `row`: the
    library's row of that executable (compiled_games.Game), None when the caller's rows do not hold it."""
    executable: Path
    report: Path | None = None
    data: dict | None = None
    row: object = None


def is_there(executable) -> bool:
    """Whether a converted game is there: its executable is a file now, whatever any list says."""
    try:
        return bool(executable) and os.path.isfile(executable)
    except (OSError, ValueError):
        return False


def there(rows) -> list:
    """The library's rows (compiled_games.Game) whose executable is there."""
    return [row for row in rows if is_there(row.executable)]


def export_of(report, identity: str, machine_folder) -> Export | None:
    """The export a real report of this game describes, when its executable is in `machine_folder`; else None."""
    data = read_report(report)
    found = entry(report, data) if data is not None else None
    if found is None or found.identity != identity or found.rebuilt or not is_there(Path(machine_folder) / found.executable):
        return None
    return Export(Path(machine_folder) / found.executable, found.report, data)


def find_export(machine_folder, identity: str, *, listing: Listing | None = None, entries=None, rows=()) -> Export | None:
    """« Is this game converted, and where are its executable and its report »: the one answer (see the module's text).

    First the machine's folder: the report that names the game best (`choose`), when it is a conversion's own and its
    executable is there. Then the library's `rows` of this game (an export the player moved or sorted, a report lost or
    rebuilt): the first whose executable is there, with what its own report says when that is a real one."""
    if not identity:
        return None
    report = find(machine_folder, identity, listing=listing, entries=entries)
    found = export_of(report, identity, machine_folder) if report is not None else None
    if found is None:
        row = next(iter(there(rows)), None)
        if row is None:
            return None
        executable = Path(row.executable)
        found = (export_of(row.report, identity, executable.parent) if row.report else None) or Export(
            executable, Path(row.report) if row.report else None)
    place = os.path.normcase(os.path.abspath(found.executable))
    found.row = next((row for row in rows if row.key == place), None)
    return found


def folder_for(machine_folder, identity: str, *, executable: str = '', listing: Listing | None = None,
               entries=None, fallback: str = '') -> Path:
    """The folder a conversion of this game writes its report into: the game's existing one (`find`), whatever its name,
    else the new name. An identity that is not 64 hex digits never names a folder: `fallback` (the name of 1.15.3, the
    batch's `BatchItem.key`), else ValueError."""
    if not valid(identity):
        if fallback and Path(fallback).name == fallback and fallback not in ('.', '..'):
            return reports_folder(machine_folder) / fallback
        raise ValueError(f'not a ROM identity: {identity!r}')
    report = find(machine_folder, identity, executable=executable, listing=listing, entries=entries)
    return report.parent if report is not None else reports_folder(machine_folder) / name_for(identity)


def newest_write(folder: Path) -> float:
    """The newest date (seconds) of the folder and of anything in it, looked at up to WALK_LIMIT entries; infinity past that,
    or when it cannot be read (so it counts as recent)."""
    try:
        newest, seen, pending = folder.stat().st_mtime, 0, [folder]
        while pending:
            with os.scandir(pending.pop()) as entries:
                for found in entries:
                    seen += 1
                    if seen > WALK_LIMIT:
                        return float('inf')
                    info = found.stat(follow_symlinks=False)
                    newest = max(newest, info.st_mtime)
                    if found.is_dir(follow_symlinks=False):
                        pending.append(Path(found.path))
        return newest
    except OSError:
        return float('inf')


def _merged_names(merged: Path, name: str) -> list[Path]:
    """The folders of reports-merged that came from a folder of this name, oldest first."""
    try:
        with os.scandir(merged) as entries:
            found = [Path(entry.path) for entry in entries if entry.is_dir(follow_symlinks=False)
                     and (entry.name == name or entry.name.startswith(name + '~'))]
    except OSError:
        return []
    return sorted(found, key=lambda path: (newest_write(path), path.name))


def _retire(folder: Path, merged: Path) -> Path | None:
    """Move one report folder whole into `merged` (one rename: here or there, never half), under its own name, or its name and
    a unique tail when that is taken; then keep KEEP_MERGED folders of that name at most. None when it cannot be moved now (in
    use, gone, read-only): it is left as it is. A name that appears meanwhile is never written over: Windows refuses it, and
    elsewhere a folder of reports-merged is never empty, which a rename refuses too."""
    try:
        merged.mkdir(parents=True, exist_ok=True)
    except OSError:
        return None
    for name in (folder.name, f'{folder.name}~{uuid.uuid4().hex[:8]}', f'{folder.name}~{uuid.uuid4().hex}'):
        target = merged / name
        if os.path.lexists(target):
            continue
        try:
            os.rename(folder, target)
        except OSError:
            if os.path.lexists(folder) and os.path.lexists(target):
                continue                    # taken meanwhile: another name
            return None
        for old in _merged_names(merged, folder.name)[:-KEEP_MERGED]:
            shutil.rmtree(old, ignore_errors=True)
        return target
    return None


def retire_duplicates(machine_folder, entries, present, *, now: float | None = None) -> list[Entry]:
    """Merge the report folders of each game that has several (see the module's text); returns the entries moved.
    `entries`: every report of the folder (Entry); `present`: the file names of the machine's folder."""
    machine_folder = Path(machine_folder)
    reports = reports_folder(machine_folder)
    present = {name.casefold() for name in present}
    limit = (time.time() if now is None else now) - RECENT_SECONDS
    groups: dict[str, list[Entry]] = {}
    for found in entries:
        if found.folder.parent == reports:
            groups.setdefault(found.identity, []).append(found)
    moved = []
    for identity in sorted(groups):
        found = groups[identity]
        if len({item.folder for item in found}) < 2 or busy(identity):
            continue
        kept = choose(found, machine_folder)
        if kept.executable.casefold() not in present:
            continue                            # no folder names the game that is here: nothing to merge into
        for item in sorted(found, key=lambda value: value.folder.name):
            if item.folder == kept.folder:
                continue
            if item.executable.casefold() in present and item.executable.casefold() != kept.executable.casefold():
                continue                        # another export of the same ROM, still there: its own report
            if kept.rebuilt and not item.rebuilt:
                continue                        # a real report never leaves for one the scan rebuilt
            if newest_write(item.folder) > limit:
                continue                        # written lately: a conversion may still be writing it
            if _retire(item.folder, machine_folder / 'datas' / MERGED) is not None:
                moved.append(item)
    return moved
