"""The conversion line (retrorecomp/live_queue.py): new rows and reconversions join a running line within the same
simultaneous limit, two entries with a key in common never run together, Stop leaves the rows that never started, a
closed line refuses. No conversion: the units and tasks are authored stand-ins that wait on events."""
import threading
import unittest

from retrorecomp import core_budget
from retrorecomp.live_queue import LiveLine

WAIT = 10       # seconds: a stand-in that never gets its event fails the test instead of hanging it


class Board:
    """The stand-ins' shared state: which rows run, the peak, the order of the starts; each row waits for its gate."""

    def __init__(self, jobs=8):
        self.lock = threading.Lock()
        self.gates, self.started, self.running, self.peak = {}, [], set(), 0
        self.by_console, self.peak_by_console = {}, {}
        self.console = {}
        self.changed = threading.Condition(self.lock)
        self.jobs = jobs

    def gate(self, index):
        with self.lock:
            return self.gates.setdefault(index, threading.Event())

    def begin(self, index):
        with self.lock:
            self.started.append(index)
            self.running.add(index)
            self.peak = max(self.peak, len(self.running))
            console = self.console.get(index, '')
            self.by_console[console] = self.by_console.get(console, 0) + 1
            self.peak_by_console[console] = max(self.peak_by_console.get(console, 0), self.by_console[console])
            self.changed.notify_all()

    def end(self, index):
        with self.lock:
            self.running.discard(index)
            console = self.console.get(index, '')
            self.by_console[console] -= 1
            self.changed.notify_all()

    def wait_for(self, test):
        with self.lock:
            if not self.changed.wait_for(lambda: test(self), timeout=WAIT):
                raise AssertionError('the line never reached the awaited state')

    def release(self, *indices):
        for index in indices:
            self.gate(index).set()


def unit(board, cancel):
    """A convert_unit stand-in: like convert_batch, at most `board.jobs` rows of the unit at once, none after Stop."""
    calls = []

    def convert_unit(indices, forward, first):
        calls.append((list(indices), first))
        room = threading.Semaphore(board.jobs)
        threads = []

        def one(local, index):
            with room:
                if cancel.is_set():
                    return
                board.begin(index)
                forward('start', local, index)
                board.gate(index).wait(WAIT)
                board.end(index)
                forward('result', local, {'status': 'success'})
        for local, index in enumerate(indices):
            thread = threading.Thread(target=one, args=(local, index), daemon=True)
            thread.start()
            threads.append(thread)
        for thread in threads:
            thread.join(WAIT)
        return {'rows': list(indices)}
    return convert_unit, calls


class LineTests(unittest.TestCase):
    def line(self, jobs, per_console=None):
        self.cancel = threading.Event()
        self.board = Board(jobs)
        self.events = []
        convert_unit, self.calls = unit(self.board, self.cancel)
        line = LiveLine(jobs, per_console, self.cancel, convert_unit=convert_unit,
                        on_row_event=lambda kind, index, value: self.events.append((kind, index)))
        self.units = None
        self.thread = threading.Thread(target=lambda: setattr(self, 'units', line.run()), daemon=True)
        return line

    def run_line(self):
        self.thread.start()

    def finished(self):
        self.thread.join(WAIT)
        self.assertFalse(self.thread.is_alive(), 'the line did not end')
        return self.units

    def test_a_row_added_while_running_is_converted_by_the_same_line_within_the_limit(self):
        line = self.line(2)
        self.assertEqual(line.add_rows([('sms', ()), ('sms', ()), ('sms', ())], first=True), 0)
        self.run_line()
        self.board.wait_for(lambda b: len(b.running) == 2)
        # A fourth game joins: number 3, waiting while two run and one of the first batch has not started.
        self.assertEqual(line.add_rows([('sms', ())]), 3)
        self.assertEqual(line.pending_rows(), {0, 1, 2, 3})
        self.board.release(0)
        self.board.wait_for(lambda b: 2 in b.started)
        self.assertNotIn(3, self.board.started)         # the first batch's rows come first
        self.board.release(1)
        self.board.wait_for(lambda b: 3 in b.started)
        self.board.release(2, 3)
        units = self.finished()
        self.assertEqual([unit.record['rows'] for unit in units], [[0, 1, 2], [3]])
        self.assertEqual([first for _, first in self.calls], [True, False])
        self.assertLessEqual(self.board.peak, 2)
        self.assertEqual(sorted(index for kind, index in self.events if kind == 'result'), [0, 1, 2, 3])
        self.assertEqual(line.pending_rows(), set())

    def test_the_console_limit_holds_for_added_rows_and_tasks_share_the_room(self):
        line = self.line(3, {'ng': 1})
        line.add_rows([('ng', ())], first=True)
        self.board.console.update({0: 'ng', 1: 'ng', 2: 'sms'})
        self.run_line()
        self.board.wait_for(lambda b: 0 in b.running)
        line.add_rows([('ng', ()), ('sms', ())])
        self.board.wait_for(lambda b: 2 in b.running)
        task_ran = threading.Event()
        task_gate = threading.Event()
        def task():
            task_ran.set()
            task_gate.wait(WAIT)
        self.assertTrue(line.add_tasks([('md', (), task)]))
        self.assertTrue(task_ran.wait(WAIT))          # the third place: a reconversion
        self.assertNotIn(1, self.board.started)         # the Neo Geo's own place is taken
        self.assertEqual(line.pending_tasks(), 1)
        self.board.release(0)
        self.board.wait_for(lambda b: 1 in b.started)
        self.board.release(1, 2)
        task_gate.set()
        self.finished()
        self.assertEqual(self.board.peak_by_console['ng'], 1)
        self.assertEqual(line.pending_tasks(), 0)

    def test_an_identical_rom_or_the_same_name_waits_for_the_first_to_end(self):
        line = self.line(4)
        line.add_rows([('sms', (('id', 'sms', 'a'),))], first=True)
        self.run_line()
        self.board.wait_for(lambda b: 0 in b.running)
        line.add_rows([('sms', (('id', 'sms', 'a'),)), ('sms', (('name', 'sms', 'sonic'),))])
        self.board.wait_for(lambda b: 2 in b.running)    # an unrelated row passes the held one
        self.assertNotIn(1, self.board.started)
        self.board.release(0)
        self.board.wait_for(lambda b: 1 in b.started)
        self.board.release(1, 2)
        self.finished()

    def test_a_game_of_the_line_is_found_by_its_key_as_waiting_then_running_then_gone(self):
        line, started, go = LiveLine(1), threading.Event(), threading.Event()
        key, other = ('id', 'sms', 'a'), ('id', 'sms', 'b')
        def work():
            started.set()
            go.wait(WAIT)
        line.add_tasks([('sms', (key,), work), ('sms', (other,), lambda: None)])
        self.assertEqual([line.state_of(key), line.state_of(('id', 'sms', 'c'))], ['waiting', ''])
        worker = threading.Thread(target=line.run, daemon=True)
        worker.start()
        self.assertTrue(started.wait(WAIT))
        self.assertEqual([line.state_of(key), line.state_of(other)], ['running', 'waiting'])
        go.set()
        worker.join(WAIT)
        self.assertEqual([line.state_of(key), line.state_of(other)], ['', ''])

    def test_stop_leaves_the_rows_that_never_started_and_a_stopped_line_takes_nothing(self):
        line = self.line(1)
        line.add_rows([('sms', ())], first=True)
        self.run_line()
        self.board.wait_for(lambda b: 0 in b.running)
        line.add_rows([('sms', ())])
        line.add_tasks([('md', (), lambda: self.fail('a reconversion started after Stop'))])
        self.cancel.set()
        line.wake()
        self.assertIsNone(line.add_rows([('sms', ())]))
        self.assertFalse(line.add_tasks([('md', (), lambda: None)]))
        self.assertFalse(line.accepting())
        self.assertEqual(line.pending_rows(), {0})       # after Stop only what runs is pending
        self.assertEqual(line.pending_tasks(), 0)
        self.board.release(0)
        units = self.finished()
        self.assertEqual(len(units), 1)
        self.assertEqual(self.board.started, [0])

    def test_a_closed_line_refuses_additions(self):
        line = self.line(2)
        line.add_rows([('sms', ())], first=True)
        self.board.release(0)
        self.run_line()
        self.finished()
        self.assertIsNone(line.add_rows([('sms', ())]))
        self.assertFalse(line.add_tasks([('sms', (), lambda: None)]))

    def test_a_failing_unit_never_stops_the_line(self):
        cancel = threading.Event()
        converted = []
        def convert_unit(indices, forward, first):
            if first:
                raise OSError('disk full')
            converted.extend(indices)
        line = LiveLine(1, None, cancel, convert_unit=convert_unit)
        line.add_rows([('sms', ())], first=True)
        line.add_rows([('sms', ())])
        units = line.run()
        self.assertIsInstance(units[0].error, OSError)
        self.assertEqual(converted, [1])

    def test_what_the_caller_writes_follows_the_line_taking_the_entries(self):
        line = self.line(2)
        seen = []
        def taken(start, count):
            seen.append((start, count, list(self.calls)))       # no unit was formed with them yet
        self.assertEqual(line.add_rows([('sms', ()), ('sms', ())], first=True, on_taken=taken), 0)
        self.assertEqual(seen, [(0, 2, [])])
        tasks_taken = []
        self.assertTrue(line.add_tasks([('md', (), lambda: None)], lambda: tasks_taken.append(True)))
        self.board.release(0, 1)
        self.run_line()
        self.finished()
        self.assertIsNone(line.add_rows([('sms', ())], on_taken=lambda *_: self.fail('a refused row was taken')))
        self.assertFalse(line.add_tasks([('md', (), lambda: None)], lambda: self.fail('a refused task was taken')))
        self.assertEqual(tasks_taken, [True])

    def test_the_limit_is_checked(self):
        for jobs in (-1, '2'):
            with self.assertRaises(ValueError):
                LiveLine(jobs)
        # 0 is automatic and a number past what the PC can run is brought down to it.
        self.assertEqual((LiveLine(0).jobs, LiveLine(10_000).jobs), (core_budget.automatic_conversions(), core_budget.max_conversions()))


if __name__ == '__main__':
    unittest.main()
