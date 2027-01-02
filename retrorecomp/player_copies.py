"""The player's own copies of a converted game (`Sonic - Copy.exe`, `Sonic for Tom.exe`), and what a conversion does with them.

Until 1.15.6 a conversion deleted every other exe of the same ROM in its games folder, the player's copies included. Arthur's rule
(22 December 2026):

- an exe that a real report of this ROM names (not one the scan rebuilt) is the converter's own former export and keeps being retired
  without a word (`former_export`): a game whose title changed leaves no twin (while the game's own exe is there with its report, another
  that has one is a copy the player reconverted). Any other is the player's, whatever its name: Explorer
  calls a pasted copy `Title (2).exe` too, so a name proves nothing;
- the window asks about the player's once, before the first conversion of a line (`offered`, `beside`): « Keep them » or « Remove them »;
- a copy goes only when the player said so, once its game is converted and in place, and once it is proved as « Delete game » proves an
  exe: inside the output folders, and an export of that ROM by its own bytes; for that machine too, when its end names one (`settle`). No
  answer (Escape, the command line, a row that joins a running line) keeps them all. Saves, reports and settings stay. There is no Recycle Bin and no remembered choice;
- the card's list is the run's (`Asked`): every copy it showed ends in one line of the log, removed or kept and why, whatever became of
  its game (`Asked.rest`).

A copy made with another core than the one the player named for this conversion is not the card's: the new game replaces it without a question
(one_version.py, which also removes it). The card keeps the copies made with that very core, and every copy on « Automatic ».

It judges and it files; it puts nothing into a game.
"""
from __future__ import annotations

from collections import defaultdict
import os
from pathlib import Path
import queue
import sys
import threading
import time

READ_SECONDS = 3.0              # the most the question waits for exes that no list knows yet
READERS = 8                     # exes read at once for it
OPEN_SECONDS = 2.0              # and for opening the copies found, once those are read
READ_WHOLE = 256 * 1024 * 1024  # a game and its ROM larger than this are not read to know whether it is up to date


def _fold(name: str) -> str:
    return name.casefold() if os.name == 'nt' else name


def place(path) -> str:
    """The one spelling of a path that two lists compare."""
    return os.path.normcase(os.path.abspath(str(path)))


def former_export(name: str, reports, there: str | None = None) -> bool:
    """Whether the exe `name` is one the converter made of this game, by the game's `reports` (report_folders.Entry): a conversion's own
    report names it. Not when one names the game's exe too (`there`, the one its conversion replaces, None when there is none): then the
    game changed no name, and this one is a copy the player reconverted from Compiled Games, which gave it a report of its own."""
    named = {_fold(report.executable) for report in reports if not report.rebuilt}
    return _fold(name) in named and (there is None or _fold(there) not in named)


def _may_be_a_game(name: str) -> bool:
    from .compiled_games import NOT_GAMES
    name = name.lower()
    return name.endswith('.exe') if os.name == 'nt' else not name.endswith((*NOT_GAMES, '.exe'))


# --- the card's list, from the question to the log ------------------------------------------------------------------------------
class Asked:
    """The copies a card showed and what the player answered about them; it goes with the request to the line, which takes it over
    (`take`). What the conversion of a game did with its copies is said by `settle`; the ones no conversion reached are said by `rest`.
    `roots`: the output folders, nothing outside them is removed. `unread`: the exes the question had no time to look at."""

    def __init__(self, copies=(), roots=(), unread: int = 0, remove: bool = False):
        self.lock = threading.Lock()
        self.copies = {place(copy['path']): {**copy, 'remove': remove} for copy in copies}
        self.roots, self.unread = list(roots), unread

    def answer(self, remove: bool) -> 'Asked':
        for copy in self.copies.values():
            copy['remove'] = remove
        return self

    def take(self, other: 'Asked') -> None:
        """What `other` holds becomes this one's: it is said once."""
        if other is self:
            return
        with other.lock:
            copies, roots, unread = other.copies, other.roots, other.unread
            other.copies, other.unread = {}, 0
        with self.lock:
            self.copies.update(copies)
            self.roots += [root for root in roots if root not in self.roots]
            self.unread += unread

    def __contains__(self, path) -> bool:
        return place(path) in self.copies

    def of(self, system: str, identity: str, folder) -> list[Path]:
        """The copies shown of this game, in the folder it is converted into."""
        folder = place(folder)
        with self.lock:
            return [Path(copy['path']) for where, copy in self.copies.items()
                    if (copy['system'], copy['identity'], os.path.dirname(where)) == (system, identity, folder)]

    def pop(self, path) -> bool | None:
        """The answer about this copy, now being settled: remove it or not; None when the card did not show it."""
        with self.lock:
            copy = self.copies.pop(place(path), None)
        return None if copy is None else copy['remove']

    def rest(self, emit, results=(), stopped: bool = False) -> None:
        """One line for every copy of the card that no conversion settled: they all stay. `results`: what became of the games."""
        with self.lock:
            copies, unread = list(self.copies.values()), self.unread
            self.copies, self.unread = {}, 0
        status = {(result.get('system'), result.get('sha256')): result.get('status') for result in results}
        for copy in copies:
            reason = CHOSEN if not copy['remove'] else NOT_DONE.get(
                status.get((copy['system'], copy['identity'])), NOT_DONE['stopped'] if stopped else 'its game was not converted')
            emit(f'{copy["title"]}: your copy stays ({reason}): {copy["path"]}')
        if unread:
            emit(f'{unread} exe(s) of the games folders are not in the list yet and were not looked at: if one is a copy of a game '
                 'converted now, it stayed.')


# --- the question --------------------------------------------------------------------------------------------------------------
_ends = {}                      # place -> (size, date, what `_end` read): kept while the converter runs, a question reads no file twice


def _end(path: Path, mark, *, late: bool = False):
    """((machine, ROM), the run's options) from the identity record at the end of an exe whose size and date are `mark`, each None when
    it says none. `late`: only if it was read before; else None."""
    known = _ends.get(place(path))
    if known is None or known[0] != mark:
        if late:
            return None
        from .compiled_games import trailer_identity, trailer_record
        from .simulation_identity import REPORT_KEY
        record = trailer_record(path)
        run = (record or {}).get(REPORT_KEY)
        options = run.get('options') if isinstance(run, dict) else None
        known = _ends[place(path)] = (mark, (trailer_identity(record), options if isinstance(options, dict) else None))
    return known[1]


def _together(items, work, deadline: float) -> dict:
    """{item: work(item)} for those done by `deadline`. Several at once: each waits for its file (an antivirus, a network folder). One
    that takes too long is left to its thread, which nothing waits for, neither the question nor the end of the program."""
    waiting, turn, done, answers = iter(items), threading.Lock(), queue.SimpleQueue(), {}

    def reader():
        while time.monotonic() < deadline:
            with turn:
                item = next(waiting, turn)
            if item is turn:
                return
            try:
                done.put((item, True, work(item)))
            except Exception as error:          # this one is not known, the others go on
                from .game_logs import swallowed
                swallowed('a copy of a game', error)
                done.put((item, False, None))
    for _ in range(min(READERS, len(items))):
        threading.Thread(target=reader, daemon=True, name='retro-recomp-copies').start()
    for _ in items:
        try:
            item, known, answer = done.get(timeout=max(0.0, deadline - time.monotonic()))
        except queue.Empty:
            break
        if known:
            answers[item] = answer
    return answers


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
        index, unknown = None, []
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
                unknown.append(name)
            elif identity:
                self.names[identity].append(name)
        for name, end in self.read(unknown).items():
            if end is None:
                self.unread += 1
            elif self.here(end[0]):
                self.names[end[0][1]].append(name)

    def indexed(self, index, name: str, mark) -> str | None:
        """The ROM the folder's index gives this exe, '' for a file that is not a game; None when it does not know it as it is."""
        entry = index.entries.get(name)
        if entry is None or tuple(entry['stat'][:2]) != mark or not index._sound(entry):
            return None
        return entry.get('identity') or self.named(entry.get('record')) or ''

    def named(self, record) -> str:
        from .compiled_games import trailer_identity
        return self.here(trailer_identity(record))

    def here(self, found) -> str:
        return found[1] if found is not None and found[0] == self.system else ''

    def read(self, names) -> dict:
        """{name: what the end of the file says (`_end`), None when it was not read by the deadline}, in the order of `names`.
        What a late one reads serves the next question."""
        found = {name: _end(self.folder / name, self.files[name], late=True) for name in names}
        found.update(_together([name for name, end in found.items() if end is None],
                               lambda name: _end(self.folder / name, self.files[name]), self.deadline))
        return found

    def options(self, name: str) -> dict | None:
        """The run's options the end of this exe says; None when it says none."""
        mark = self.files.get(name)
        return None if mark is None else _end(self.folder / name, mark)[1]

    def other_build(self, name: str, own: str | None) -> str:
        """How the copy `name` was converted, where it is not as the game `own`: its core and its video standard, as the record at the
        end of each says; '' when they are the same or one of the two does not say. So a second build of a game (another core beside
        the first, PAL beside NTSC) is not taken for the same file twice."""
        if own not in self.files:
            return ''
        ends = [_end(self.folder / each, self.files[each]) for each in (name, own)]
        if None in (ends[0][1], ends[1][1]):
            return ''
        from .machine_cores import cores, option_name, primary, short_name
        option, first = option_name(self.system), primary(self.system)
        core = [options.get(option) or (first.id if first is not None else '') for _, options in ends]
        standard = [str(options.get('standard') or '') for _, options in ends]
        said = []
        if core[0] != core[1]:
            said += [short_name(each) for each in cores(self.system) if each.id == core[0]]
        if standard[0] != standard[1] and all(standard):
            said.append(standard[0].upper())
        return ' \u00b7 '.join(said)


def _record(folder: Path, name: str, system: str, identity: str, title: str, build: str = '') -> dict:
    from .systems import get_profile
    return {'path': str(folder / name), 'machine': get_profile(system).name, 'system': system, 'identity': identity, 'title': title,
            'build': build}


def offered(items, output: Path, rows, *, options: dict | None = None, seconds: float = READ_SECONDS) -> tuple[list[dict], int]:
    """(the player's copies of the queued games `items`, the exes left unread): what the window asks about before a line of the queue.
    `rows`: the library's (compiled_games.Game). Each game's exe is chosen as its conversion will choose it (batch.kept_name).
    `options`: the run's; a game its conversion would find up to date is not asked about, since it removes nothing."""
    from .batch import NAME_KEPT, kept_name, system_output, _variant_titles
    from .one_version import asked_about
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
        if list(names) == [base]:
            continue
        reports = report_folders.entries_of(folder.folder, identity, listing=folder.listing)
        kept = kept_name({*names, *(entry.executable for entry in reports)}, base, plain)
        if kept not in names:                       # a name that is not its title's, which its report says it keeps (batch.NAME_KEPT)
            kept = next((entry.executable for entry in reports if entry.executable in names
                         and (report_folders.read_report(entry.report) or {}).get(NAME_KEPT) is True), kept)
        others = [name for name in names if name != kept and not former_export(name, reports, kept if kept in names else None)]
        if options is not None and others:
            others = asked_about(system, lambda item=item: (item.path, item.variant), options, folder, others, kept)
        if not others:
            continue
        if kept is None and not _converts(folder.folder, item, names, reports):
            continue                            # the conversion will say « already there under another name » and make nothing
        if options is not None and kept in names and _is_current(folder, item, kept, options):
            continue
        found += [(folder, name, kept, identity, item.title) for name in others]
    shown, unread = _opened(found, deadline)
    return _sorted(shown.values()), unread + sum(folder.unread for folder in folders.values())


def _opened(copies, deadline: float) -> tuple[dict, int]:
    """({copy: its row of the card}, how many were not opened in time) for (folder, name, the game's own exe, ROM, title, ...). Another
    system's program is no copy. They have a little more time than the reading, which must not cost the copies already known their
    question."""
    from .batch import _foreign_binary

    def row(copy):
        folder, name, own, identity, title, *_ = copy
        return None if _foreign_binary(folder.folder / name) else _record(
            folder.folder, name, folder.system, identity, title, folder.other_build(name, own))
    opened = _together(copies, row, deadline + OPEN_SECONDS)
    return {copy: shown for copy, shown in opened.items() if shown is not None}, len(copies) - len(opened)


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


def beside(games, rows, *, options: dict | None = None, seconds: float = READ_SECONDS, read: bool = True) -> tuple[dict, int]:
    """({game.key: the player's copies beside it}, the exes left unread) for games of the library (compiled_games.Game) about to be
    reconverted: each keeps the exe it has, so its copies are the others. Neither an exe reconverted too, nor one a real report names, nor
    the game's plain title, is a copy; `options`, the run's: nor one the reconversion replaces (one_version). `read` False: from what is known, no folder is opened (the log after a conversion)."""
    from .batch import _foreign_binary
    from .core import executable_name
    from . import report_folders
    from .one_version import asked_about
    chosen = {game.key for game in games}
    deadline, folders, found, copies = time.monotonic() + seconds, {}, {}, []
    listed, reported = defaultdict(list), defaultdict(list)
    if not read:
        for row in rows:
            name, where = os.path.basename(row.executable), (row.system, row.identity, os.path.dirname(row.key))
            listed[where].append(name)
            if row.report:
                reported[where].append(report_folders.Entry(Path(row.report), row.identity, name, row.rebuilt))
    for game in games:
        parent = Path(game.executable).parent
        if read:
            where = (game.system, place(parent))
            if where not in folders:
                folders[where] = Folder(parent, game.system, rows, deadline)
            names = folders[where].names.get(game.identity, ())
        else:
            known = (game.system, game.identity, os.path.dirname(game.key))
            names = listed.get(known, ())
        others = [name for name in names if place(parent / name) not in chosen and _fold(name) != _fold(executable_name(game.title))]
        if others:
            reports = report_folders.entries_of(parent, game.identity, listing=folders[where].listing) if read else reported[known]
            others = [name for name in others if not former_export(name, reports, os.path.basename(game.executable))]
        if read and others and options is not None:
            others = asked_about(game.system, lambda game=game: _source(game), options, folders[where], others, os.path.basename(game.executable))
        if read:
            found[game.key] = []
            copies += [(folders[where], name, os.path.basename(game.executable), game.identity, game.title, game.key)
                       for name in others]
        else:
            found[game.key] = _sorted([_record(parent, name, game.system, game.identity, game.title)
                                       for name in others if not _foreign_binary(parent / name)])
    shown, unread = _opened(copies, deadline)
    for copy, row in shown.items():
        found[copy[-1]].append(row)
    return {key: _sorted(rows) for key, rows in found.items()}, unread + sum(folder.unread for folder in folders.values())


def _source(game) -> tuple:
    """(the original a game of the library was made from, which game of it), () when it is not there now: a core may refuse it."""
    from . import report_folders
    try:
        if not game.source or not Path(game.source).is_file():
            return ()
    except OSError:
        return ()
    rom = (report_folders.read_report(game.report) or {}).get('rom') if game.report else None
    return Path(game.source), str(rom.get('variant') or '') if isinstance(rom, dict) else ''


def _sorted(copies) -> list[dict]:
    return sorted(copies, key=lambda copy: (copy['machine'].casefold(), os.path.basename(copy['path']).casefold(), copy['path']))


# --- after the conversion -------------------------------------------------------------------------------------------------------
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


def game_running(paths) -> bool:
    """Whether a process runs one of these exes, on both systems. On Linux also one whose file was replaced since it started."""
    from .publishing import _running as windows_running
    paths = [Path(path) for path in paths]
    if os.name == 'nt':
        return any(windows_running(path) for path in paths if path.is_file())
    if any(_running(path) for path in paths if path.is_file()):
        return True
    names = {os.path.realpath(path) + ' (deleted)' for path in paths}
    try:
        processes = [name for name in os.listdir('/proc') if name.isdigit()]
    except OSError:
        return False
    for process in processes:
        try:
            if os.readlink(f'/proc/{process}/exe') in names:
                return True
        except OSError:
            continue
    return False


def _remove(path: Path, system: str, identity: str, roots, in_use, *, trash: bool = False) -> str | None:
    """The copy deleted, for good or to the Recycle Bin (`trash`: its drive has one); else why it stays (English, for the log). It is proved as « Delete game » proves an exe; and one whose
    end names another machine (or one unknown here) is another build of the ROM, not a copy of this game."""
    from .compiled_games import trailer_identity, trailer_record
    from .game_removal import identity_of, inside, to_trash
    if path.is_symlink() or not path.is_file():
        return 'it is a link' if path.is_symlink() else 'it is no longer there'
    if in_use is not None and in_use(path) or _running(path):
        return 'it is running'
    if not inside(path.parent, [Path(root).resolve() for root in roots]):
        return 'it is outside the output folders'
    if identity_of(path) != identity:
        return 'the file does not say that it is this game'
    record = trailer_record(path)
    if record is not None and (trailer_identity(record) or ('',))[0] != system:
        return 'it was made for another machine'
    try:
        with path.open('r+b'):                  # refused while something holds the file, or when it is protected
            pass
        if trash:
            to_trash([path])
        else:
            path.unlink()
    except OSError as error:
        return f'it is running, locked or protected: {error.strerror or type(error).__name__}'
    try:
        from .linux_desktop import retire_launcher
        retire_launcher(path, identity)
    except OSError:
        pass                                    # its starter stays; the copy is gone all the same
    return None


CHOSEN = 'you chose to keep it'
NOT_DONE = {'current': 'the game was up to date, nothing was converted', 'stopped': 'the conversion was stopped',
            'skipped': 'nothing was converted', 'error': 'the conversion failed', 'unrecognized': 'the ROM was not recognized',
            'duplicate': 'the game is already there under another name', 'existing': 'the game is already there and is not replaced'}


def settle(title: str, system: str, identity: str, copies, asked: Asked, result: dict, emit, in_use=None) -> list[str]:
    """After a conversion: the player's `copies` of the game, those of the card among them, removed when the answer was « Remove them »
    and the game is converted and in place, kept otherwise; one line each. The removed ones are named in `result`
    (`copies_removed`)."""
    removed = []
    for path in copies:
        path, remove = Path(path), asked.pop(path)
        if remove is None and not path.exists():
            continue                            # known by an older list only
        if result.get('executable') and place(result['executable']) == place(path):
            reason = 'it is the game itself'
        elif not remove:
            reason = 'it was not asked about' if remove is None else CHOSEN
        elif result.get('status') != 'success':
            reason = NOT_DONE.get(result.get('status'), NOT_DONE['error'])
        elif result.get('pending_install'):
            reason = 'the new game waits for the one that runs to close'
        else:
            try:
                reason = _remove(path, system, identity, asked.roots, in_use)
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
