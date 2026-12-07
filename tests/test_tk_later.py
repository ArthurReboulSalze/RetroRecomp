"""retrorecomp/tk_later.py: timers and idle calls on the main window, skipped once their widget is gone, and no raw
`.after(` on anything else in the converter (the Stop dialog's « Stop now » pressed by an orphaned idle script, 21 Nov
2026). A withdrawn root; nothing is shown."""
import re
import time
import tkinter as tk
import unittest
from pathlib import Path
from tkinter import ttk

from retrorecomp import tk_later
from tests.tk_cleanup import release_tk
from tools.gui_patching import keep_windows_invisible
keep_windows_invisible()      # this module maps real windows: transparent, Arthur works at this PC

SOURCE = Path(__file__).resolve().parents[1] / 'retrorecomp'
# Receivers that are the main window itself (it outlives every other widget): the Application's `app`, the `root` the
# window-wide helpers are given (dialogs.watch_windows, tk_threads.keep_draining).
MAIN_WINDOW = {'app', 'self.app', 'root'}
CALL = re.compile(r'([A-Za-z_][\w.\[\]\'"]*)\.(after|after_idle|after_cancel)\(')


class NoRawTimers(unittest.TestCase):
    def test_every_timer_of_a_widget_that_can_be_destroyed_goes_through_tk_later(self):
        found = []
        for path in sorted(SOURCE.rglob('*.py')):
            if path.name == 'tk_later.py':
                continue
            for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
                code = line.split('#', 1)[0]
                for receiver, method in CALL.findall(code):
                    if receiver not in MAIN_WINDOW:
                        found.append(f'{path.relative_to(SOURCE.parent)}:{number}: {receiver}.{method}(')
        self.assertEqual(found, [], 'use tk_later.later / tk_later.cancel (or the main window itself):\n' + '\n'.join(found))


class Later(unittest.TestCase):
    def setUp(self):
        release_tk(self)
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        self.root.withdraw()
        self.addCleanup(self.root.destroy)

    def settle(self, seconds=0.15):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            self.root.update()
            time.sleep(0.01)

    def test_a_job_runs_for_a_live_widget_with_its_arguments(self):
        calls = []
        widget = tk.Toplevel(self.root)
        tk_later.later(widget, 'idle', calls.append, 'idle')
        tk_later.later(widget, 10, calls.append, 'timer')
        self.settle()
        # Both ran, each with its argument. Their order is Tk's: when the first update() comes after the 10 ms (every core
        # busy), Tk runs the overdue timer before the idle job.
        self.assertEqual(sorted(calls), ['idle', 'timer'])

    def test_a_job_of_a_destroyed_widget_does_nothing_and_leaves_no_orphan(self):
        calls, errors = [], []
        self.root.report_callback_exception = lambda *info: errors.append(info)
        widget = tk.Toplevel(self.root)
        tk_later.later(widget, 'idle', calls.append, 'idle')
        tk_later.later(widget, 10, calls.append, 'timer')
        widget.destroy()
        self.settle()
        self.assertEqual((calls, errors), ([], []))
        self.assertEqual(self.root.tk.splitlist(self.root.tk.call('after', 'info')), ())     # all came due and went

    def test_the_command_belongs_to_the_main_window(self):
        widget = tk.Toplevel(self.root)
        job = tk_later.later(widget, 1000, lambda: None)
        script = self.root.tk.splitlist(self.root.tk.call('after', 'info', job))[0]
        self.assertIn(script, self.root._tclCommands)
        self.assertNotIn(script, widget._tclCommands or [])
        tk_later.cancel(widget, job)
        self.assertEqual(self.root.tk.splitlist(self.root.tk.call('after', 'info')), ())
        self.assertEqual(self.root.tk.splitlist(self.root.tk.call('info', 'commands', script)), ())

    def test_destroying_the_widget_cancels_its_jobs_and_frees_their_functions_at_once(self):
        """A queued job held its function until it came due: a closed window's bound poll kept the window (28 Nov 2026)."""
        import gc
        import weakref

        class Owner:
            def poll(self):
                calls.append('poll')
        calls = []
        window = tk.Toplevel(self.root)
        child = ttk.Frame(window)
        owner = Owner()
        gone = weakref.ref(owner)
        jobs = [tk_later.later(window, 60_000, owner.poll), tk_later.later(window, 'idle', owner.poll),
                tk_later.later(window, 60_000, owner.poll)]
        tk_later.cancel(window, jobs.pop())
        child.destroy()                             # a child's <Destroy> reaches the window's binding: the jobs stay
        self.assertEqual(len(self.root.tk.splitlist(self.root.tk.call('after', 'info'))), 2)
        scripts = [self.root.tk.splitlist(self.root.tk.call('after', 'info', job))[0] for job in jobs]
        del owner
        window.destroy()
        self.assertEqual(self.root.tk.splitlist(self.root.tk.call('after', 'info')), ())
        for script in scripts:
            self.assertEqual(self.root.tk.splitlist(self.root.tk.call('info', 'commands', script)), ())
        gc.collect()
        self.assertIsNone(gone())                   # before the 60 s timer would have come due
        self.settle()
        self.assertEqual(calls, [])

    def test_a_widget_s_finished_jobs_are_not_kept(self):
        widget = tk.Toplevel(self.root)
        for _ in range(5):
            tk_later.later(widget, 'idle', lambda: None)
            self.settle(0.03)
        self.assertEqual(widget.__dict__[tk_later._JOBS], set())

    def test_cancel_stops_a_job_and_ignores_none_and_finished_ones(self):
        calls = []
        widget = tk.Toplevel(self.root)
        job = tk_later.later(widget, 20, calls.append, 'late')
        tk_later.cancel(widget, job)
        tk_later.cancel(widget, None)
        done = tk_later.later(widget, 'idle', calls.append, 'done')
        self.settle()
        tk_later.cancel(widget, done)                                      # already ran: nothing to cancel
        self.assertEqual(calls, ['done'])

    def test_a_closed_dialog_s_job_presses_no_button_of_the_next_dialog(self):
        """The bug of 21 Nov 2026: the first dialog's pending script, orphaned by its destroy, ran the next dialog's button
        command that had taken its freed name. Through tk_later, the script is the main window's and checks its widget."""
        pressed, ran = [], []
        for _ in range(30):
            first = tk.Toplevel(self.root)
            tk_later.later(first, 'idle', lambda: ran.append(1))
            first.destroy()
            second = tk.Toplevel(self.root)
            for value in ('now', 'wait'):
                ttk.Button(second, command=lambda value=value: pressed.append(value)).pack()
            self.root.update_idletasks()
            second.destroy()
        self.assertEqual((pressed, ran), ([], []))



class NoRawTraces(unittest.TestCase):
    def test_every_variable_trace_goes_through_follow(self):
        found = []
        for path in sorted(SOURCE.rglob('*.py')):
            if path.name in ('tk_later.py', 'tk_threads.py'):
                continue
            for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
                code = line.split('#', 1)[0]
                if re.search(r'\.trace(_add|_variable)?\(', code):
                    found.append(f'{path.relative_to(SOURCE.parent)}:{number}: {code.strip()}')
        self.assertEqual(found, [], 'use tk_later.follow(widget, variable, callback):\n' + '\n'.join(found))


class Follow(unittest.TestCase):
    def setUp(self):
        release_tk(self)
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        self.root.withdraw()
        self.addCleanup(self.root.destroy)

    def python_commands(self):
        return {name for name in self.root.tk.splitlist(self.root.tk.call('info', 'commands')) if re.match(r'^[0-9]', name)}

    def test_the_trace_lives_with_its_widget_and_goes_with_it(self):
        import gc
        import weakref

        class Owner:
            def changed(self, *_):
                self.seen.append(variable.get())
        variable = tk.StringVar(self.root)          # the session's variable: it outlives the window
        window = tk.Toplevel(self.root)
        child = ttk.Frame(window)
        owner = Owner()
        owner.seen = []
        before = self.python_commands()
        tk_later.follow(window, variable, owner.changed)
        variable.set('a')
        child.destroy()                             # a child's <Destroy> reaches the window's binding: the trace stays
        variable.set('b')
        self.assertEqual(owner.seen, ['a', 'b'])
        gone = weakref.ref(owner)
        del owner
        window.destroy()
        variable.set('c')                           # no trace any more, and no error
        gc.collect()
        self.assertIsNone(gone())                   # nothing in Tcl holds the window's object
        self.assertEqual(variable.trace_info(), [])
        self.assertEqual(self.python_commands() - before, set())


if __name__ == '__main__':
    unittest.main()
