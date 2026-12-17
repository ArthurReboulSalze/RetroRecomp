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
deleted, the learned data they hold still on disk. A folder whose report is recent (a conversion may still be writing it,
this converter's or another's sharing the folder) is left for a later scan. A folder that names another executable that is
there (a copy of the game beside it) is another export and stays.

A judge module: it locates and moves report folders, it puts nothing into a game (stamp_inputs.JUDGE_MODULES)."""
from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import re
import time

REPORT = 'conversion-report.json'
MERGED = 'reports-merged'
# A report written within this time may belong to a conversion still running (here or in another converter sharing the folder).
RECENT_SECONDS = 3600
MAX_REPORT = 16 * 1024 * 1024
SHA = re.compile('[0-9a-f]{64}')


def reports_folder(machine_folder) -> Path:
    return Path(machine_folder) / 'datas' / 'reports'


def name_for(identity: str) -> str:
    """The folder a new conversion of this game names: its identity alone."""
    return identity.lower()


def may_hold(name: str, identity: str) -> bool:
    """Whether a folder of this name may hold this game's report: its name holds the identity's first 12 hex digits."""
    return identity[:12].lower() in name.casefold()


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


def entry(report, data: dict | None = None) -> Entry | None:
    """The entry of one report file (its JSON already read: `data`), None when it is not a report of a game (unreadable, no
    identity, no executable file name)."""
    report = Path(report)
    if data is None:
        try:
            with report.open('rb') as stream:
                raw = stream.read(MAX_REPORT + 1)
            if len(raw) > MAX_REPORT:
                return None
            data = json.loads(raw)
        except (OSError, ValueError):
            return None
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


def folder_for(machine_folder, identity: str, *, executable: str = '', listing: Listing | None = None,
               entries=None) -> Path:
    """The folder a conversion of this game writes its report into: the game's existing one (`find`), whatever its name,
    else the new name."""
    report = find(machine_folder, identity, executable=executable, listing=listing, entries=entries)
    return report.parent if report is not None else reports_folder(machine_folder) / name_for(identity)


def _retire(folder: Path, merged: Path) -> Path | None:
    """Move one report folder whole into `merged`, under its own name (a number added when taken): one rename, so it is
    either here or there, never half. None when it cannot be moved now (in use, gone, read-only)."""
    try:
        merged.mkdir(parents=True, exist_ok=True)
    except OSError:
        return None
    for number in range(1, 100):
        target = merged / (folder.name if number == 1 else f'{folder.name}~{number}')
        if target.exists():
            continue
        try:
            os.rename(folder, target)
            return target
        except FileExistsError:
            continue
        except OSError:
            # Windows: a target made meanwhile by another converter is « access denied » too; a source in use stays.
            if target.exists() and folder.exists():
                continue
            return None
    return None


def retire_duplicates(machine_folder, entries, present, *, now: float | None = None) -> list[Entry]:
    """Merge the report folders of each game that has several (see the module's text); returns the entries moved.
    `entries`: every report of the folder (Entry); `present`: the file names of the machine's folder."""
    machine_folder = Path(machine_folder)
    reports = reports_folder(machine_folder)
    present = {name.casefold() for name in present}
    limit = ((time.time() if now is None else now) - RECENT_SECONDS) * 1e9
    groups: dict[str, list[Entry]] = {}
    for found in entries:
        if found.folder.parent == reports:
            groups.setdefault(found.identity, []).append(found)
    moved = []
    for identity in sorted(groups):
        found = groups[identity]
        if len({item.folder for item in found}) < 2:
            continue
        kept = choose(found, machine_folder)
        if kept.executable.casefold() not in present:
            continue                            # no folder names the game that is here: nothing to merge into
        for item in sorted(found, key=lambda value: value.folder.name):
            if item.folder == kept.folder:
                continue
            if item.executable.casefold() in present and item.executable.casefold() != kept.executable.casefold():
                continue                        # another export of the same ROM, still there: its own report
            if not item.rebuilt and item.modified > limit:
                continue                        # recent: a conversion may still be writing it
            if _retire(item.folder, machine_folder / 'datas' / MERGED) is not None:
                moved.append(item)
    return moved
