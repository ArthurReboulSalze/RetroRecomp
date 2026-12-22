"""The player's own copies of a converted game (`Sonic - Copy.exe`, `Sonic for Tom.exe`), and what a conversion does with them.

Until 1.15.6 a conversion deleted every other exe of the same ROM in its games folder, the player's copies included. Arthur's rule
(22 December 2026):

- the exes the converter named itself keep being retired without a word: `Title (2).exe` and the oldest `<slug>-<sha12>` names
  (`converter_duplicate`). A label's name (`Title (De)`) is the converter's when it is the exe being kept; beside another it is taken
  for the player's: nothing is deleted on a doubt;
- the window asks about the others once, before the first conversion of a line (`offered`, `beside`): « Keep them » or « Remove them »;
- a copy goes only when the player said so, once its game is converted and in place, and once its own bytes say again that it is an
  export of that ROM (`settle`). No answer (Escape, the command line, a row that joins a running line) keeps them all. Saves, reports
  and settings stay. There is no Recycle Bin and no remembered choice; every copy kept or removed is one line of the log.

It judges and it files; it puts nothing into a game.
"""
from __future__ import annotations

from collections import defaultdict
import os
from pathlib import Path
import re
import sys
import time

LAST_NUMBER = 99                # `Title (2)` to `Title (99)`: a higher number is more likely a year or the player's own
READ_SECONDS = 3.0              # the most the question waits for exes that no list knows yet
OPEN_SECONDS = 2.0              # and for opening the copies found, once those are read
READ_WHOLE = 256 * 1024 * 1024  # a game and its ROM larger than this are not read to know whether it is up to date


def _fold(name: str) -> str:
    return name.casefold() if os.name == 'nt' else name


def place(path) -> str:
    """The one spelling of a path that two lists compare."""
    return os.path.normcase(os.path.abspath(str(path)))


def converter_duplicate(name: str, titles, identity: str) -> bool:
    """Whether the converter gave this name itself to one more exe of the game: `Title (n)` for one of `titles` (its title, and its
    title with its edition's label), n from 2, or the oldest `<slug>-<sha12>`."""
    from .core import executable_name
    suffix = r'\.exe' if os.name == 'nt' else ''
    flags = re.IGNORECASE if os.name == 'nt' else 0
    slug = re.fullmatch('[A-Za-z0-9_]+-([0-9a-f]{12})' + suffix, name, flags)
    if slug is not None and _fold(slug[1]) == identity[:12]:
        return True
    number = re.search(r' \(([1-9][0-9]?)\)' + suffix + r'\Z', name, flags)
    if number is None or not 2 <= int(number[1]) <= LAST_NUMBER:
        return False
    return any(_fold(name) == _fold(executable_name(title, suffix=f' ({number[1]})')) for title in titles)


def _may_be_a_game(name: str) -> bool:
    from .compiled_games import NOT_GAMES
    name = name.lower()
    return name.endswith('.exe') if os.name == 'nt' else not name.endswith((*NOT_GAMES, '.exe'))


# --- the question --------------------------------------------------------------------------------------------------------------
class Folder:
    """The exes of one machine's games folder and the ROM each one holds, for the question before a line: from what the converter
    already knows (the library's rows, then the folder's own index) while a file's size and date are the ones it knew. Another file is
    read at its end only (the identity record, since 1.11.0), never whole, until `deadline`: one that is not known then is not asked
    about, so it stays."""

    def __init__(self, folder: Path, system: str, rows, deadline: float):
        from .report_folders import Listing
        self.folder, self.system, self.deadline = Path(folder), system, deadline
        self.unread, self.listing = 0, Listing()
        self.files = {}                         # name -> (size, date)
        try:
            with os.scandir(self.folder) as entries:
                for entry in entries:
                    if _may_be_a_game(entry.name) and entry.is_file(follow_symlinks=False):
                        stat = entry.stat(follow_symlinks=False)
                        self.files[entry.name] = (stat.st_size, stat.st_mtime_ns)
        except OSError:
            pass
        self.names = defaultdict(list)          # the ROM's SHA-256 -> the names of its exes
        here = {place(self.folder), place(self.folder.resolve())}      # a report's row holds the resolved path
        known = {os.path.basename(row.executable): row for row in rows
                 if row.system == system and os.path.dirname(row.key) in here} if self.files else {}
        index = None
        for name, mark in self.files.items():
            row = known.get(name)
            if row is not None and (row.size, row.modified) == mark:
                self.names[row.identity].append(name)
                continue
            if index is None:
                from .compiled_games import ExeIndex
                index = ExeIndex(self.folder)
            identity = self.indexed(index, name, mark)
            if identity is None:
                identity = self.read(name)
            if identity:
                self.names[identity].append(name)

    def indexed(self, index, name: str, mark) -> str | None:
        """The ROM the folder's index gives this exe, '' for a file that is not a game; None when it does not know it as it is."""
        entry = index.entries.get(name)
        if entry is None or tuple(entry['stat'][:2]) != mark or not index._sound(entry):
            return None
        return entry.get('identity') or self.named(entry.get('record')) or ''

    def named(self, record) -> str:
        from .compiled_games import trailer_identity
        found = trailer_identity(record)
        return found[1] if found is not None and found[0] == self.system else ''

    def ours(self, name: str) -> bool:
        """Whether this system can run it: another one's program is no copy. It opens the file: it has a little more time
        than the reading, which must not cost the copies already known their question."""
        from .batch import _foreign_binary
        if time.monotonic() > self.deadline + OPEN_SECONDS:
            self.unread += 1
            return False
        return not _foreign_binary(self.folder / name)

    def read(self, name: str) -> str:
        if time.monotonic() > self.deadline:
            self.unread += 1
            return ''
        from .compiled_games import trailer_record
        return self.named(trailer_record(self.folder / name))


def _record(folder: Path, name: str, system: str, identity: str) -> dict:
    from .systems import get_profile
    return {'path': str(folder / name), 'machine': get_profile(system).name, 'system': system, 'identity': identity}


def offered(items, output: Path, rows, *, options: dict | None = None, seconds: float = READ_SECONDS) -> tuple[list[dict], int]:
    """(the player's copies of the queued games `items`, the exes left unread): what the window asks about before a line of the queue.
    `rows`: the library's (compiled_games.Game). Each game's exe is chosen as its conversion will choose it (batch.kept_name).
    `options`: the run's; a game its conversion would find up to date is not asked about, since it removes nothing."""
    from .batch import kept_name, system_output, _variant_titles
    from . import report_folders
    from .core import executable_name
    usable = [item for item in items if item.system and item.sha256 and not (item.error or item.skipped or item.unknown)]
    titles = {(usable[index].system, usable[index].sha256): title for index, title in _variant_titles(usable).items()}
    games = {}
    for item in usable:
        games.setdefault((item.system, item.sha256), item)
    deadline, folders, found = time.monotonic() + seconds, {}, []
    for (system, identity), item in games.items():
        folder = folders.get(system)
        if folder is None:
            folder = folders[system] = Folder(system_output(Path(output), system), system, rows, deadline)
        names = folder.names.get(identity, ())
        if not names:
            continue
        export_title = titles.get((system, identity)) or item.title
        base, plain = executable_name(export_title), executable_name(item.title)
        # An exe that is gone but that a report still names gives its name to the conversion all the same (batch._OutputNames).
        reports = [] if base in names else report_folders.entries_of(folder.folder, identity, listing=folder.listing)
        kept = kept_name({*names, *(entry.executable for entry in reports)}, base, plain)
        others = [name for name in names if name != kept and not converter_duplicate(name, (item.title, export_title), identity)]
        if not others:
            continue
        if kept is None and not _converts(folder.folder, item, names, reports):
            continue                            # the conversion will say « already there under another name » and make nothing
        if options is not None and kept in names and _is_current(folder, item, kept, options):
            continue
        found += [_record(folder.folder, name, system, identity) for name in others if folder.ours(name)]
    return _sorted(found), sum(folder.unread for folder in folders.values())


def _is_current(folder: Folder, item, kept: str, options: dict) -> bool:
    """Whether the conversion would find the game up to date (batch.leaves_as_it_is). It reads the game's files whole: not once the
    time is up nor for a large one, and then the question is asked."""
    from . import report_folders
    from .batch import leaves_as_it_is
    executable = folder.folder / kept
    try:
        if time.monotonic() > folder.deadline or folder.files[kept][0] + item.path.stat().st_size > READ_WHOLE:
            return False
        report = report_folders.choose(report_folders.entries_of(folder.folder, item.sha256, listing=folder.listing), folder.folder, kept)
        return report is not None and leaves_as_it_is(item, folder.folder, executable, report.report, options)
    except Exception as error:                  # its own conversion will say what is wrong with it
        from .game_logs import swallowed
        swallowed('whether a game with copies is up to date', error)
        return False


def _converts(folder: Path, item, names, entries) -> bool:
    """Whether the batch converts a game none of whose exes has a name of its own (batch._OutputNames.matching_export): one of them was
    made from this very file, by its report (`entries`) or its name."""
    from . import report_folders
    from .batch import same_source
    shown = report_folders.find_export(folder, item.sha256, entries=entries)
    sources = defaultdict(set)
    for entry in entries:
        data = report_folders.read_report(entry.report) or {}
        source = (data.get('rom') or {}).get('name')
        if isinstance(source, str):
            sources[entry.executable.casefold()].add(Path(source).stem.casefold())
    if shown is not None and shown.executable.name in names:
        names = [shown.executable.name]
    return any(same_source(item, name, sources.get(name.casefold())) for name in names)


def beside(games, rows, *, seconds: float = READ_SECONDS, read: bool = True) -> tuple[dict, int]:
    """({game.key: the player's copies beside it}, the exes left unread) for games of the library (compiled_games.Game) about to be
    reconverted: each keeps the exe it has, so its copies are the others. Neither an exe reconverted too, nor one the converter named,
    the game's plain title included, is a copy. `read` False: from what is known, no folder is opened (the log after a conversion)."""
    from .batch import _foreign_binary
    from .core import executable_name
    chosen = {game.key for game in games}
    deadline, folders, found, unread = time.monotonic() + seconds, {}, {}, 0
    listed = defaultdict(list)
    if not read:
        for row in rows:
            listed[(row.system, row.identity, os.path.dirname(row.key))].append(os.path.basename(row.executable))
    for game in games:
        parent = Path(game.executable).parent
        if read:
            where = (game.system, place(parent))
            if where not in folders:
                folders[where] = Folder(parent, game.system, rows, deadline)
            names = folders[where].names.get(game.identity, ())
        else:
            names = listed.get((game.system, game.identity, os.path.dirname(game.key)), ())
        others = [name for name in names if place(parent / name) not in chosen
                  and _fold(name) != _fold(executable_name(game.title)) and not converter_duplicate(name, (game.title,), game.identity)]
        found[game.key] = _sorted([_record(parent, name, game.system, game.identity) for name in others
                                   if (folders[where].ours(name) if read else not _foreign_binary(parent / name))])
    return found, sum(folder.unread for folder in folders.values())


def _sorted(copies) -> list[dict]:
    return sorted(copies, key=lambda copy: (copy['machine'].casefold(), os.path.basename(copy['path']).casefold(), copy['path']))


# --- after the conversion -------------------------------------------------------------------------------------------------------
def _still_that_game(path: Path, system: str, identity: str) -> bool:
    """The file itself says that it is an export of this ROM: its marker, or the identity record at its end; both when it has both."""
    from .batch import _embedded_export_identity
    from .export_identity import read
    marked, record = _embedded_export_identity(path), read(path)
    if record is not None:
        from .compiled_games import trailer_identity
        return trailer_identity(record) == (system, identity) and marked in (None, identity)
    return marked == identity


def _running(path: Path) -> bool:
    """Linux lets a running program's file be deleted: whether a process runs this one. Windows refuses the deletion itself."""
    if not sys.platform.startswith('linux'):
        return False
    try:
        wanted = os.stat(path)
        processes = [name for name in os.listdir('/proc') if name.isdigit()]
    except OSError:
        return False
    for process in processes:
        try:
            found = os.stat(f'/proc/{process}/exe')
        except OSError:
            continue
        if (found.st_dev, found.st_ino) == (wanted.st_dev, wanted.st_ino):
            return True
    return False


def _remove(path: Path, system: str, identity: str, in_use) -> str | None:
    """The copy deleted for good; else why it stays (English, for the log)."""
    if path.is_symlink() or not path.is_file():
        return 'it is a link' if path.is_symlink() else 'it is no longer there'
    if in_use is not None and in_use(path) or _running(path):
        return 'it is running'
    try:
        if not _still_that_game(path, system, identity):
            return 'the file does not say that it is this game'
        with path.open('r+b'):                  # refused while something holds the file, or when it is protected
            pass
        path.unlink()
    except OSError as error:
        return f'it is running, locked or protected: {error.strerror or type(error).__name__}'
    try:
        from .linux_desktop import retire_launcher
        retire_launcher(path, identity)
    except OSError:
        pass                                    # its starter stays; the copy is gone all the same
    return None


NOT_DONE = {'current': 'the game was up to date, nothing was converted', 'stopped': 'the conversion was stopped',
            'skipped': 'nothing was converted'}


def settle(title: str, system: str, identity: str, copies, remove, result: dict, emit, in_use=None) -> list[str]:
    """After a conversion: the player's `copies` of the game, removed when `remove` (their places) holds them and the game is converted
    and in place, kept otherwise; one line each. The removed ones are named in `result` (`copies_removed`)."""
    removed = []
    for path in copies:
        path = Path(path)
        if place(path) not in remove:
            emit(f'{title}: your copy stays: {path}')
            continue
        if result.get('status') != 'success':
            reason = NOT_DONE.get(result.get('status'), 'the conversion failed')
        elif result.get('pending_install'):
            reason = 'the new game waits for the one that runs to close'
        elif result.get('executable') and place(result['executable']) == place(path):
            reason = 'it is the game itself'
        else:
            try:
                reason = _remove(path, system, identity, in_use)
            except Exception as error:          # the game is converted: nothing about a copy fails it
                reason = str(error) or type(error).__name__
        if reason is None:
            removed.append(str(path))
            emit(f'{title}: your copy was removed, as you asked: {path}')
        else:
            emit(f'{title}: your copy stays ({reason}): {path}')
    if removed:
        result['copies_removed'] = removed
    return removed


def forget(inventory, result: dict) -> None:
    """The copies a conversion removed leave the library's list at once; the caller saves it."""
    from .compiled_games import Game
    for path in result.get('copies_removed') or ():
        inventory.forget(Game(path, '', '', ''))
