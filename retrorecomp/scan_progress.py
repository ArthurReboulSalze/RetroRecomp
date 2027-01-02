"""What a scan of Compiled Games says while it runs (compiled_games.Scan calls it, ui_bridge_games.scan_asked makes it): figures for the window, ten a
second at most, and lines for the log (Arthur, 2 January 2027: « Il faut que tu sois bavard ! »). It decides nothing and opens no file.

The figures are all known when they are said: the folders and their files are counted before any is read. The log has what is scanned, a line for each
folder with its games and its time, every new, moved, replaced, removed or unrecognised file, and the total. A thread of its own says what a scan is at when
one step is long: a file that an antivirus reads whole at its first opening says nothing by itself."""
from __future__ import annotations

import os
import threading
import time

# Why a folder is read again (compiled_games.FolderCache.why), as the log says it.
WHY = {'never': 'read in full', 'earlier': 'last read by an earlier version, read again', 'changed': 'changed since the last scan, read again',
       'list': 'the list no longer says what the last scan found, read again', 'waiting': 'reports are still to be written there, read again'}
# Why a file is no game of the list (gui/src/scan.rs says the same to the player in their language).
UNKNOWN = {'no_identity': 'no game identity inside', 'no_system': 'its folder names no system', 'not_ours': 'not made by Retro-Recomp',
           'later': 'made by a later version', 'unreadable': 'could not be read'}


MOST = 50               # the files named under one folder for one change; a first scan of 2,000 games says how many more


def counted(number: int, word: str) -> str:
    return f'{number:,} {word}' + ('' if number == 1 else 's')


def megabytes(size: int) -> str:
    return f'{size / 1e6:,.0f} MB' if size >= 1e6 else f'{size / 1e3:,.0f} KB'


class ScanProgress:
    """`tell`: receives the figures, a dictionary at a time; `log`: a line; `known`: the games listed before, {key: (identity, size, date, its path)}; `rows`: how many
    games are checked after the folders (refresh_changed)."""

    EVERY = 0.1
    BEAT = 0.25
    SLOW = 2.0              # a step this long says what it is at
    AGAIN = 10.0            # and again, while it is the same one

    def __init__(self, tell=None, known=(), rows=0, log=None):
        self.tell, self.known, self.rows, self.log = tell, known, rows, log
        self.folders, self.folder, self.total, self.done = 0, 0, rows, 0
        self.place, self.machine, self.games, self.new, self.last = '', '', set(), 0, 0.0
        self.why, self.reasons, self.held, self.times = '', {}, False, {}
        self.sizes, self.empty = {}, [0, 0.0]    # {folder read again: its files}; the folders without a game, and their time
        self.here, self.since, self.found = '', time.monotonic(), {}        # the folder read now, since when; {folder: [games, new ones]}
        self.began, self.step = time.monotonic(), time.monotonic()
        self.said, self.over, self.beat = ('', 0.0), threading.Event(), None
        self.lock = threading.Lock()

    # --- the thread that speaks when a step is long ------------------------------------------------------------------------
    def __enter__(self):
        if self.tell is not None or self.log is not None:
            self.beat = threading.Thread(target=self._beats, daemon=True, name='retro-recomp-scan-progress')
            self.beat.start()
        return self

    def __exit__(self, *_):
        self.over.set()
        if self.beat is not None:
            self.beat.join()

    def _beats(self):
        while not self.over.wait(self.BEAT):
            if self.held:
                self.say()
            self._slow()

    def _slow(self):
        now, place = time.monotonic(), self.place
        if self.log is None or not place or now - self.step < self.SLOW or self.said[0] == place and now - self.said[1] < self.AGAIN:
            return
        self.said = (place, now)
        try:
            size = f' ({megabytes(os.stat(place).st_size)})' if os.path.isfile(place) else ''
        except OSError:
            size = ''
        self.log(f'  still at {place}{size}, for {now - self.step:.0f} s')

    # --- the figures --------------------------------------------------------------------------------------------------------
    def say(self, **fields):
        with self.lock:
            moment = time.monotonic()
            self.held = moment - self.last < self.EVERY         # the thread says it a little later
            if self.tell is None or self.held:
                return
            self.last = moment
        self.tell({'folder': min(self.folder + 1, self.folders), 'folders': self.folders, 'done': min(self.done, self.total), 'total': self.total,
                   'count': len(self.games), 'new': self.new, 'machine': self.machine, 'place': self.place, 'again': self.why == 'earlier', **fields})

    def at(self, place):
        self.place, self.step = str(place), time.monotonic()

    def counting(self, folders, place):
        self.at(place)
        self.say(counting=True, folders=folders)

    def counted(self, folders, files):
        self.folders, self.total = folders, files + self.rows
        if self.log is not None:
            self.log(f'  {counted(folders, "folder")}, {counted(files, "file")} to look at (counted in {time.monotonic() - self.began:.1f} s)')

    # --- a folder ---------------------------------------------------------------------------------------------------------------
    def more(self, files):
        """A folder holds so many files more, or fewer, than when it was counted."""
        self.total = max(self.total + files, 0)

    def reading(self, folder, machine):
        self._leave()
        self.here, self.machine = str(folder), machine
        self.why = self.reasons.get(self.here, '')
        self.at(folder)
        self.say()

    def _leave(self):
        now = time.monotonic()
        if self.here:
            self.times[self.here] = self.times.get(self.here, 0.0) + now - self.since
        self.since = now

    def read_again(self, why, files=1):
        """The folder being read is not as the last scan left it: its line says why once it is done."""
        self.why = self.reasons[self.here] = why
        self.sizes[self.here] = files

    def folder_done(self, files):
        self._leave()
        self.folder += 1
        self.done += files
        games, new = self.found.get(os.path.normcase(self.here), (0, 0))
        again = self.reasons.get(self.here)
        if not games:
            if files or self.sizes.get(self.here):          # said together at the end: a folder of programs the player adds can hold hundreds
                self.empty = [self.empty[0] + 1, self.empty[1] + self.times[self.here]]
        elif self.log is not None:
            said = counted(games, 'game') + (f', {new:,} new' if new else '') + ('' if again else ', nothing changed')
            self.log(f'  {self.here}: {said} ({self.times[self.here]:.1f} s)' + (f'; {WHY.get(again, again)}' if again else ''))
        self.say()

    # --- what is in it --------------------------------------------------------------------------------------------------------
    def file(self, path):
        """A file no report names is looked at: said before it is read, since a large one is long."""
        self.at(path)
        self.done += 1
        self.say()

    def opening(self, path):
        """A file that is opened although a report names it."""
        self.at(path)
        self.say()

    def _count(self, key):
        if key not in self.games:
            self.games.add(key)
            entry = self.found.setdefault(os.path.dirname(key), [0, 0])
            entry[0] += 1
            if key not in self.known:
                self.new += 1
                entry[1] += 1

    def listed(self, key):
        if os.path.normcase(self.place) != key or key in self.games:         # (else its file was counted when it was looked at)
            self.done += 1
        self._count(key)
        self.say()

    def kept(self, keys):
        for key in keys:
            self._count(key)

    def after(self, words):
        """The folders are done: what is left to do, in a few words of the log."""
        self._leave()
        if self.empty[0] and self.log is not None:
            self.log(f'  {counted(self.empty[0], "folder")} without a game ({self.empty[1]:.1f} s)')
        self.empty = [0, 0.0]
        self.here, self.why, self.machine = '', '', ''
        self.at(words)
        self.say(place='')

    def checked(self, game):
        """One of the games checked after the folders."""
        self.at(game.executable)
        self.machine = game.system
        self.done += 1
        self.say()

    # --- the end ------------------------------------------------------------------------------------------------------------------
    def changes(self, now: dict, unknown=(), stopped=False, away=(), missing=0) -> dict:
        """What changed between `known` and `now` (the same shape), each told to the log: the sentence the window leaves. A game that is not where it was,
        and is somewhere new, was moved. `away`: the folders that cannot be read; `missing`: how many games of `now` are on a drive that is away."""
        before, log = self.known, self.log or (lambda line: None)
        added, gone = sorted(now.keys() - before.keys()), sorted(before.keys() - now.keys())
        places = {}
        for key in gone:
            places.setdefault(before[key][0], []).append(key)
        moved = {key: places[now[key][0]].pop() for key in added if places.get(now[key][0])}
        # (a row of a version before sizes were kept has none: read now, not changed)
        replaced = sorted(key for key in now.keys() & before.keys() if now[key][:3] != before[key][:3] and tuple(before[key][1:3]) != (0, 0))
        removed = [key for key in gone if key not in moved.values()]
        name, folder = os.path.basename, os.path.dirname
        said = {}                               # {folder: {what happened: the files it happened to}}, each folder's under its own line

        def say(path, what, words=None):
            said.setdefault(folder(path), {}).setdefault(what, []).append(words or name(path))
        for key in added:
            path = now[key][3]
            if key not in moved:
                say(path, 'new')
                continue
            old = before[moved[key]][3]
            same = os.path.normcase(folder(old)) == os.path.normcase(folder(path))
            say(path, 'renamed' if same else 'moved', f'{name(old)} is now {name(path)}' if same else f'{name(path)}, from {folder(old)}')
        for key in replaced:
            say(now[key][3], 'replaced by another file')
        for key in removed:
            say(before[key][3], 'removed from the list, its file is gone')
        for place in away:
            log(f'  cannot be read: {place}')
        named = list(unknown)[:MOST]
        for path, why in named:
            say(path, 'not recognised', f'{name(path)} ({UNKNOWN.get(why, why)})')
        for place, changes in sorted(said.items()):
            log(f'  In {place}:')
            for what, files in changes.items():
                for words in files[:MOST]:
                    log(f'    {what}: {words}')
                if len(files) > MOST:
                    log(f'    {what}: and {len(files) - MOST:,} more')
        if len(unknown) > len(named):
            log(f'  not recognised: and {len(unknown) - len(named):,} more')
        summary = {'added': len(added) - len(moved), 'moved': len(moved), 'same': len(now) - len(added) - len(replaced) - missing, 'updated': len(replaced),
                   'removed': len(removed), 'missing': missing, 'stopped': stopped, 'away': list(away), 'unrecognised': len(unknown),
                   'unknown': [{'name': name(path), 'why': why} for path, why in named]}
        words = [f'{counted(summary["added"], "game")} added', f'{summary["same"]:,} unchanged', f'{summary["removed"]:,} removed',
                 *(f'{summary[key]:,} {word}' for key, word in (('moved', 'moved'), ('updated', 'replaced'), ('missing', 'out of reach')) if summary[key]),
                 *([f'{len(unknown):,} not recognised'] if unknown else [])]
        log(f'Scan {"stopped before its end" if stopped else "done"} in {time.monotonic() - self.began:.1f} s: {", ".join(words)}.')
        return summary
