"""The conversion line: what the window converts while it is busy converting, and that takes new work as it runs.

Asked by Arthur for the version after 1.10.0: three games convert, the player adds a fourth; it joins and is converted
in the same run, within the same simultaneous limit, without waiting for the end and without restarting anything.

A line runs two kinds of entries under one limit (the shared number of games at once, and each console's own number,
read as `queue_state.console_jobs` reads them):

- the queue's rows, in *units*: one `queue_state.convert_in_groups` call each (the caller's `convert_unit`). The first
  unit is the batch chosen with Convert, exactly the call of 1.10.0; rows added later form new units;
- tasks: one callable each (a reconversion of one game from Compiled Games or the front-end).

The room is counted from real events: a unit's row is *reserved* from the moment its unit is formed until its 'start'
event, then *running* until its 'result' event; a task runs from its start to its end. A unit is formed only from rows
that fit at that moment, so `convert_batch` (a hashed, game-side module that takes a fixed list) starts all of them at
once and the limit holds across units. The first unit reserves all its rows: while some have not started, nothing else
starts (the queue's order).

Two entries that share a key (the caller gives them: a console and ROM identity, an executable name) never run at the
same time: two `convert_batch` calls do not see each other's names or duplicates, so the later one waits; entries
behind it may pass. The line's thread waits on a condition (no polling): an addition, an event, an entry's end or
`wake` (Stop) wakes it. Nothing here touches Tk; interface only, no conversion reads it.
"""
from __future__ import annotations

import threading

from . import core_budget
from .queue_state import console_jobs


class Entry:
    """One row of the queue or one task of the line."""

    __slots__ = ('kind', 'console', 'keys', 'index', 'work', 'state', 'unit')

    def __init__(self, kind, console, keys, index=None, work=None):
        self.kind, self.console, self.keys = kind, console or '', frozenset(keys or ())
        self.index, self.work = index, work
        self.state = 'waiting'          # waiting, reserved (in a unit, not started), running, done
        self.unit = None


class Unit:
    """Rows converted by one convert_unit call."""

    __slots__ = ('entries', 'first', 'record', 'error')

    def __init__(self, entries, first):
        self.entries, self.first = entries, first
        self.record = self.error = None


class LiveLine:
    """See the module's text. `convert_unit(indices, on_event, first)` converts the rows `indices` (global numbers,
    in the order they were added) and returns their record, calling `on_event(kind, local, value)` with the position
    of a row in `indices`; `on_row_event(kind, index, value)` then receives each event with the row's global number,
    one at a time. `on_change()` is called (under the line's lock: it must only post a message) when what the line
    holds changes: an addition, a start, an end."""

    def __init__(self, jobs, per_console=None, cancel=None, *, convert_unit=None, on_row_event=None, on_change=None):
        if not isinstance(jobs, int) or jobs < 0:
            raise ValueError('Concurrent conversions must be 0 (automatic) or more.')
        self.jobs, self.per_console = core_budget.resolve_conversions(jobs), dict(per_console or {})
        self.cancel = cancel if cancel is not None else threading.Event()
        self.convert_unit, self.on_row_event = convert_unit, on_row_event
        self.on_change = on_change or (lambda: None)
        self.condition = threading.Condition()
        self.events_lock = threading.Lock()     # the receiver was written for one scheduler thread: one at a time
        self.rows: list[Entry] = []
        self.tasks: list[Entry] = []
        self.waiting: list[Entry] = []
        self.active: list[Entry] = []           # reserved or running
        self.units: list[Unit] = []
        self.threads = 0
        self.closed = False

    # --- additions (any thread) --------------------------------------------------------------------------------

    def add_rows(self, rows, *, first=False, on_taken=None):
        """Queue rows, each (console, keys). Returns the global number of the first one, or None when the line has
        closed or was stopped (the rows were not taken). `first`: the batch chosen with Convert, one unit whatever
        the room. `on_taken(start, count)` runs under the line's lock once the rows are taken and before any unit can
        use them: what the caller writes for them (the recovery journal's count) follows the line's acceptance."""
        with self.condition:
            if self.closed or self.cancel.is_set():
                return None
            start = len(self.rows)
            if on_taken is not None:
                on_taken(start, len(rows))
            entries = [Entry('row', console, keys, start + offset) for offset, (console, keys) in enumerate(rows)]
            self.rows.extend(entries)
            if first and entries:
                self._form(entries, first=True)
            else:
                self.waiting.extend(entries)
            self.condition.notify_all()
            self.on_change()
            return start

    def add_tasks(self, tasks, on_taken=None):
        """Tasks, each (console, keys, work): work() runs in a thread of its own when there is room. False when the
        line has closed or was stopped (nothing was taken). `on_taken()` runs under the line's lock once they are
        taken, before any of them can start."""
        with self.condition:
            if self.closed or self.cancel.is_set():
                return False
            if on_taken is not None:
                on_taken()
            entries = [Entry('task', console, keys, work=work) for console, keys, work in tasks]
            self.tasks.extend(entries)
            self.waiting.extend(entries)
            self.condition.notify_all()
            self.on_change()
            return True

    def wake(self):
        """Stop was chosen (or anything else the line must look at again)."""
        with self.condition:
            self.condition.notify_all()

    # --- what the window reads -----------------------------------------------------------------------------------

    def accepting(self):
        with self.condition:
            return not (self.closed or self.cancel.is_set())

    def pending_tasks(self):
        """Tasks not finished yet (waiting or running); after Stop, only the running ones."""
        with self.condition:
            stopped = self.cancel.is_set()
            return sum(entry.state == 'running' or (entry.state == 'waiting' and not stopped) for entry in self.tasks)

    def task_counts(self):
        """(running, finished, all) of the line's tasks (the reconversions), for the window's indicator."""
        with self.condition:
            return (sum(entry.state == 'running' for entry in self.tasks),
                    sum(entry.state in ('done', 'stopped') for entry in self.tasks), len(self.tasks))

    def state_of(self, key) -> str:
        """A game in this line, by one of its keys (`Entry.keys`, as ('id', system, identity)): 'running', 'waiting' or ''."""
        with self.condition:
            states = {entry.state for entry in (*self.rows, *self.tasks) if key in entry.keys}
            if 'running' in states:
                return 'running'
            return 'waiting' if 'reserved' in states or ('waiting' in states and not self.cancel.is_set()) else ''

    def pending_rows(self):
        """The global numbers of the rows not finished yet: reserved or running, and waiting unless Stop was chosen."""
        with self.condition:
            stopped = self.cancel.is_set()
            return {entry.index for entry in self.rows
                    if entry.state in ('reserved', 'running') or (entry.state == 'waiting' and not stopped)}

    # --- the line's own thread -----------------------------------------------------------------------------------

    def run(self):
        """Run until nothing is waiting or running (after Stop: until nothing runs; a failed game or unit never stops it). Returns the units
        in the order they were formed (their record, or their error)."""
        with self.condition:
            while True:
                self._launch()
                if not self.active and not self.threads and (
                        not self.waiting or self.cancel.is_set()):
                    self.closed = True
                    return list(self.units)
                self.condition.wait()

    def _room(self, entry, beside=()):
        """Whether `entry` may start now: a free place, a free place of its console, no key in common with an entry
        reserved or running (`beside`: the unit being formed, whose rows may share keys: convert_batch handles them)."""
        if len(self.active) >= self.jobs:
            return False
        if sum(other.console == entry.console for other in self.active) >= console_jobs(
                self.jobs, self.per_console, entry.console):
            return False
        return not any(other.keys & entry.keys for other in self.active if other not in beside)

    def _launch(self):
        if self.closed or self.cancel.is_set():
            return
        forming = []
        for entry in list(self.waiting):
            if len(self.active) >= self.jobs:
                break
            if entry.kind == 'row' and self.convert_unit is None:
                continue
            if not self._room(entry, forming):
                continue
            self.waiting.remove(entry)
            if entry.kind == 'row':
                entry.state = 'reserved'
                self.active.append(entry)
                forming.append(entry)
            else:
                entry.state = 'running'
                self.active.append(entry)
                self._thread(self._task, entry)
        if forming:
            self._form(forming, first=False)

    def _form(self, entries, first):
        unit = Unit(entries, first)
        for entry in entries:
            entry.unit = unit
            if entry.state == 'waiting':
                entry.state = 'reserved'
                self.active.append(entry)
        self.units.append(unit)
        self._thread(self._unit, unit)

    def _thread(self, target, value):
        self.threads += 1
        threading.Thread(target=target, args=(value,), daemon=True, name='retro-recomp-line').start()

    def _unit(self, unit):
        def forward(kind, local, value):
            entry = unit.entries[local]
            if kind == 'start':
                with self.condition:
                    if entry.state == 'reserved':
                        entry.state = 'running'
                        self.on_change()
            if self.on_row_event is not None:
                with self.events_lock:
                    self.on_row_event(kind, entry.index, value)
            if kind == 'result':
                with self.condition:
                    self._finish(entry)
        try:
            unit.record = self.convert_unit([entry.index for entry in unit.entries], forward, unit.first)
        except Exception as exc:              # said at the line's end; what waits is still converted
            unit.error = exc
        finally:
            with self.condition:
                for entry in unit.entries:      # rows that never started (Stop) leave the room
                    if entry.state in ('reserved', 'running'):
                        self._finish(entry, started=entry.state == 'running')
                self.threads -= 1
                self.condition.notify_all()

    def _task(self, entry):
        try:
            entry.work()
        except Exception as error:              # a task says its own failure (the reconversion counts it)
            from .game_logs import swallowed
            swallowed('task of the line', error)
        finally:
            with self.condition:
                self._finish(entry)
                self.threads -= 1
                self.condition.notify_all()

    def _finish(self, entry, started=True):
        if entry in self.active:
            self.active.remove(entry)
        # A row that never started is not done: it stays waiting for the table and the journal (not converted).
        entry.state = 'done' if started else 'stopped'
        self.condition.notify_all()
        self.on_change()
