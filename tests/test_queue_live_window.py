"""The window's queue takes new games while it converts (gui_queue.py, gui_conversion.py, gui_collection.py, live_queue.py).

The real window is built withdrawn, its data in a temporary folder (keep_window_data_in); `convert_batch` and the
reconversion's `_convert_in_budget` are authored stand-ins that wait on events, and the ROMs are authored rows (no ROM
is read, nothing is converted, nothing is downloaded)."""
import contextlib
import hashlib
import json
import tempfile
import threading
import time
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from retrorecomp import core
from retrorecomp.batch import BatchItem
from retrorecomp.compiled_games import Game
from retrorecomp.gui import Application
from retrorecomp.gui_common import INTERFACE_PREFERENCES
from retrorecomp.queue_state import recover
from tools.gui_patching import keep_window_data_in, patch_gui, keep_windows_invisible
keep_windows_invisible()      # this module maps real windows: transparent, Arthur works at this PC

WAIT = 10


def all_widgets(widget):
    yield widget
    for child in widget.winfo_children():
        yield from all_widgets(child)


def sha(name):
    return hashlib.sha256(name.encode()).hexdigest()


class Converter:
    """`convert_batch` stand-in: at most `jobs` rows at once, none after Stop; each row waits for its gate."""

    def __init__(self, folder):
        self.folder = folder
        self.lock = threading.Condition()
        self.gates, self.started, self.running, self.peak, self.calls = {}, [], set(), 0, []
        self.options = []

    def gate(self, title):
        with self.lock:
            return self.gates.setdefault(title, threading.Event())

    def release(self, *titles):
        for title in titles:
            self.gate(title).set()

    def __call__(self, items, output, *, cancel=None, on_event=None, emit=print, jobs=1, **options):
        self.calls.append(([item.title for item in items], cancel, jobs))
        self.options.append(options)
        room, results, threads = threading.Semaphore(jobs), [None] * len(items), []

        def one(index, item):
            with room:
                if cancel is not None and cancel.is_set():
                    return
                with self.lock:
                    self.started.append(item.title)
                    self.running.add(item.title)
                    self.peak = max(self.peak, len(self.running))
                    self.lock.notify_all()
                on_event('start', index, item.title)
                self.gate(item.title).wait(WAIT)
                with self.lock:
                    self.running.discard(item.title)
                    self.lock.notify_all()
                executable = self.folder / 'games' / (item.title + '.exe')
                results[index] = {'status': 'success', 'title': item.title, 'system': item.system,
                                  'sha256': item.sha256, 'rom': str(item.path), 'executable': str(executable)}
                on_event('result', index, results[index])
        for index, item in enumerate(items):
            thread = threading.Thread(target=one, args=(index, item), daemon=True)
            thread.start()
            threads.append(thread)
        for thread in threads:
            thread.join(WAIT)
        games = [result for result in results if result is not None]
        record = {'requested': len(items), 'succeeded': len(games), 'failed': 0, 'unrecognized': 0, 'skipped': 0,
                  'duplicates': 0, 'existing': 0, 'current': 0, 'stopped': 0, 'pending_installations': 0,
                  'pending': len(items) - len(games), 'cancelled': len(games) < len(items), 'games': games,
                  'elapsed_seconds': 0}
        (Path(output) / 'datas').mkdir(parents=True, exist_ok=True)
        (Path(output) / 'datas' / 'Retro-Recomp-batch.json').write_text(json.dumps(record), encoding='utf-8')
        return record


class LiveQueueWindow(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name).resolve()
        keep_window_data_in(self, self.folder / 'datas')
        # Nothing reaches the site or the player's tools: the account corner, the welcome message, the sends.
        for name in ('fetch_announcement', 'refresh_player', 'quiet_refresh_collection', 'refresh_first_use',
                     'send_discoveries_soon', 'send_new_discoveries', 'enable_drops'):
            patcher = patch.object(Application, name)
            patcher.start()
            self.addCleanup(patcher.stop)
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        self.root.withdraw()
        with patch_gui('load_preferences', return_value={'language': 'en', 'jobs': 2, 'use_shared_base': False,
                                                         'ask_missing_cover': False}), \
                patch_gui('preferred_games_root', return_value=(self.folder / 'exports', False)):
            self.app = Application(self.root)
        self.root.update_idletasks()
        self.addCleanup(self.close_window)
        self.converter = Converter(self.folder)
        for name, value in (('convert_batch', self.converter),):
            patcher = patch_gui(name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        app = self.app
        app.ensure_build_tools = Mock(return_value=True)
        app.prepare_shared_paths = Mock(return_value={})
        app.start_shared_source = Mock()
        app.offer_compiled = Mock()
        app.app.bell = Mock()
        # The ROMs: authored rows, read from their names (no file is opened).
        app._expand_paths = lambda paths, *args, **kwargs: ([Path(path) for path in paths], [])
        app._prepare_path = lambda path, mode, output: {
            'item': BatchItem(Path(path).resolve(), Path(path).stem, system='sms', sha256=sha(Path(path).stem),
                              size=1024), 'status': 'waiting', 'result': None}

    def close_window(self):
        self.converter.release(*'ABCDEFGH')
        line = getattr(self.app, 'line', None)
        if line is not None:
            self.app.cancel.set()
            line.wake()
            self.pump(lambda: getattr(self.app, 'line', None) is None)
        owners = {name: widget for widget in all_widgets(self.root) for name in (widget._tclCommands or [])}
        for job in self.root.tk.call('after', 'info'):
            command = self.root.tk.call('after', 'info', job)[0]
            owners.get(command, self.root).after_cancel(job)
        self.root.destroy()

    def pump(self, until, seconds=WAIT):
        deadline = time.monotonic() + seconds
        while not until() and time.monotonic() < deadline:
            self.root.update()
            time.sleep(0.01)
        self.root.update()
        self.assertTrue(until(), 'the window never reached the awaited state')

    def rom(self, title):
        return self.folder / 'ROMS' / f'{title}.sms'

    def add(self, *titles):
        self.app.add_paths([self.rom(title) for title in titles])

    def row(self, title):
        return next(row for row, item in self.app.items.items() if item.title == title)

    def status(self, title):
        return self.app.row_status.get(self.row(title))

    def pill(self):
        return self.app.queue_pill_text

    def started(self, *titles):
        return lambda: all(title in self.converter.started for title in titles)

    def finished(self):
        return not self.app.busy and getattr(self.app, 'line', None) is None

    def test_a_game_added_while_three_convert_joins_the_run_and_waits_for_a_free_place(self):
        app = self.app
        self.add('A', 'B', 'C')
        self.assertEqual(self.pill(), '')                       # idle: nothing to count
        app.start()
        self.pump(self.started('A', 'B'))
        self.assertTrue(app.may_add())
        self.assertEqual(str(app.add_roms_button.cget('state')), 'normal')
        self.assertEqual(str(app.add_folder_button.cget('state')), 'normal')
        self.add('D')
        self.assertEqual(self.status('D'), 'waiting')
        self.assertEqual(len(app.active_rows), 4)
        self.assertEqual(app.status_values['total'], 4)
        # The circle turns (no game ended yet); the four games wait in progress_total for the indicator's count.
        self.assertTrue(app.progress.running)
        self.assertEqual(app.progress_total, 4)
        self.assertRegex(self.pill(), r'^\d running · \d/4$')         # the indicator: running, finished / all of the line
        # The recovery file holds the added row too.
        journals = [path for path in (self.folder / 'datas' / 'pending-batches').glob('*.json')
                    if not path.name.endswith('.progress.json')]
        self.assertEqual(len(journals), 1)
        definition = json.loads(journals[0].read_text(encoding='utf-8'))
        self.assertEqual([Path(row['path']).stem for row in definition['items']], ['A', 'B', 'C', 'D'])
        self.converter.release('A')
        self.pump(self.started('C'))
        self.pump(lambda: self.pill().endswith(' · 1/4'))      # A finished: one of four, the others running or waiting
        self.assertNotIn('D', self.converter.started)           # two run: D waits for a free place
        self.converter.release('B')
        self.pump(self.started('D'))
        self.converter.release('C', 'D')
        self.pump(self.finished)
        self.assertLessEqual(self.converter.peak, 2)
        self.assertEqual([call[0] for call in self.converter.calls], [['A', 'B', 'C'], ['D']])
        # The first batch and the joined unit share the window's own cancel.
        self.assertIs(self.converter.calls[0][1], app.cancel)
        self.assertIs(self.converter.calls[1][1], app.cancel)
        self.assertEqual({self.status(title) for title in 'ABCD'}, {'created'})
        self.assertEqual(app.status_key, 'summary')
        self.assertEqual((app.status_values['requested'], app.status_values['succeeded']), (4, 4))
        record = json.loads((self.folder / 'exports' / 'datas' / 'Retro-Recomp-batch.json').read_text(encoding='utf-8'))
        self.assertEqual(record['requested'], 4)
        self.assertEqual(self.pill(), '')
        self.assertEqual(str(app.start_button.cget('state')), 'normal')
        self.assertIsNone(recover(self.folder / 'datas' / 'pending-batches'))     # all done: nothing to recover

    def test_a_batch_with_nothing_added_is_the_former_single_call(self):
        self.add('A', 'B')
        self.app.start()
        self.converter.release('A', 'B')
        self.pump(self.finished)
        self.assertEqual([call[0] for call in self.converter.calls], [['A', 'B']])
        self.assertIs(self.converter.calls[0][1], self.app.cancel)
        self.assertEqual(self.app.status_values['requested'], 2)

    def test_a_game_already_waiting_or_converting_is_not_added_twice(self):
        app = self.app
        self.add('A', 'B', 'C')
        app.start()
        self.pump(self.started('A', 'B'))
        lines = []
        app.write_log = lambda found: (lines.extend(found), found.clear())
        before = len(app.items)
        self.add('A', 'C')
        self.root.update()
        app.drain()
        self.assertEqual(len(app.items), before)
        self.assertEqual(len(app.active_rows), 3)
        self.assertIn('A : Identical ROM skipped', lines)
        self.assertIn('C : Identical ROM skipped', lines)

    def test_stop_covers_the_added_rows_and_the_recovery_keeps_them(self):
        app = self.app
        app.jobs.set(1)
        self.add('A')
        app.start()
        self.pump(self.started('A'))
        self.add('B')
        self.assertRegex(self.pill(), r'^\d running · \d/2$')
        with patch.object(Application, 'stop_dialog', return_value='wait'):
            self.assertTrue(app.stop())
        # After Stop nothing joins: the buttons close, a drop is refused, a new ROM stays a plain waiting row.
        self.assertFalse(app.may_add())
        self.assertEqual(str(app.add_roms_button.cget('state')), 'disabled')
        app.queue_drop([self.rom('C')])
        posted = []
        while not app.messages.empty():
            posted.append(app.messages.get_nowait())
        self.assertIn(('drop_blocked', [self.rom('C')]), posted)
        for event in posted:
            app.messages.put(event)
        self.assertRegex(self.pill(), r'^\d running · \d/1$')
        self.converter.release('A')
        self.pump(self.finished)
        self.assertEqual(self.converter.started, ['A'])
        self.assertEqual(self.status('B'), 'waiting')
        self.assertTrue(app.status_values['cancelled'])
        journal = recover(self.folder / 'datas' / 'pending-batches')
        self.assertIsNotNone(journal)
        try:
            self.assertEqual([item.title for item in journal.pending_items()], ['B'])
        finally:
            journal.close()

    def test_the_line_clears_the_stop_flag_once_and_no_unit_clears_it(self):
        app = self.app
        self.addCleanup(core.reset_stop)
        core.stop_processes()           # the flag a « Stop now » of an earlier run left up
        self.add('A')
        app.start()
        self.assertFalse(core.stop_requested())         # lowered when the run starts, before any unit
        self.pump(self.started('A'))
        self.add('B')                                   # joins the line: a second unit
        self.pump(self.started('B'))
        self.assertEqual([options.get('clear_stop') for options in self.converter.options], [False, False])
        self.converter.release('A', 'B')
        self.pump(self.finished)

    def test_a_reconversion_after_stop_now_starts_with_the_flag_down(self):
        app = self.app
        self.addCleanup(core.reset_stop)
        core.stop_processes()           # a run of reconversions alone was stopped: nothing else lowers it
        game, source, item = self.reconversion()
        seen = []

        def reconvert(*args):
            seen.append(core.stop_requested())
            core.stop_processes()       # « Stop now » while it converts
            return {'status': 'error', 'message': 'no'}
        with patch_gui('identify', return_value=item), \
                patch('retrorecomp.batch._convert_in_budget', side_effect=reconvert), \
                patch.object(app.compiled_inventory, 'save'), patch.object(app.compiled_inventory, 'remember'):
            app.begin_reconvert([(game, source)])
            self.pump(self.finished)
        self.assertEqual(seen, [False])
        self.assertFalse(core.stop_requested())         # and the run's end lowers it

    def test_low_priority_is_off_by_default_saved_and_applied_to_the_line(self):
        app = self.app
        self.assertFalse(app.preferences()['low_priority_conversions'])
        self.assertIn('low_priority_conversions', INTERFACE_PREFERENCES)      # never handed to a converter
        # Options shows it, and its box is the setting (the window is withdrawn: nothing appears).
        app.show_options()
        box, = [widget for widget in all_widgets(self.root)
                if widget.winfo_class() == 'TCheckbutton' and str(widget.cget('text')) == 'Convert at low priority']
        box.invoke()
        self.assertTrue(app.low_priority.get())
        box.invoke()
        app.close_options()
        self.assertFalse(app.low_priority.get())
        seen = []

        @contextlib.contextmanager
        def conversions(low):
            seen.append((low, threading.current_thread() is threading.main_thread()))
            yield
        with patch('retrorecomp.run_priority.conversions', conversions):
            self.add('A')
            app.start()
            self.pump(self.started('A'))
            self.converter.release('A')
            self.pump(self.finished)
            app.low_priority.set(True)
            self.assertTrue(app.preferences()['low_priority_conversions'])
            self.add('B')
            app.start()
            self.pump(self.started('B'))
            self.converter.release('B')
            self.pump(self.finished)
        self.assertEqual(seen, [(False, False), (True, False)])           # each on the line's own thread
        self.assertNotIn('low_priority_conversions', self.converter.options[-1])

    def test_what_must_stay_blocked_stays_blocked_during_a_run(self):
        app = self.app
        self.add('A', 'B')
        app.start()
        self.pump(self.started('A', 'B'))
        self.assertTrue(app.joinable())
        for button in (app.start_button, app.selected_button, app.retry_button, app.options_button,
                       app.update_button):
            self.assertEqual(str(button.cget('state')), 'disabled', button.cget('text'))
        self.assertEqual(str(app.stop_button.cget('state')), 'normal')
        # Removing a row or emptying the list, the console menu, the output, a new run: nothing happens.
        app.table.selection_set(self.row('A'))
        app.remove_selected()
        app.clear()
        self.assertEqual(len(app.items), 2)
        with patch.object(app, 'reload_queue') as reload:
            app.change_system()
            app.change_output_mode()
            reload.assert_not_called()
        app.start()
        self.assertEqual(len(self.converter.calls), 1)
        # An import or an update in progress closes the additions again.
        app.importing = True
        self.assertFalse(app.may_add())
        app.importing = False
        app.updating = True
        self.assertFalse(app.may_add())
        self.assertFalse(app.can_reconvert())
        app.updating = False
        # A busy step that is not a conversion line (a disk-space clean, a ROM search) refuses as before.
        line, app.line = app.line, None
        self.assertFalse(app.may_add())
        self.assertFalse(app.can_reconvert())
        app.line = line
        # A finished import does not unlock the window while the run goes on.
        app.set_controls(True)
        self.assertEqual(str(app.start_button.cget('state')), 'disabled')
        self.assertEqual(str(app.add_roms_button.cget('state')), 'normal')
        self.converter.release('A', 'B')
        self.pump(self.finished)

    def test_a_reconversion_asked_during_a_run_joins_the_same_line(self):
        app = self.app
        self.add('A')
        app.start()
        self.pump(self.started('A'))
        self.assertTrue(app.can_reconvert())
        app.jobs.set(5)         # the run's limit (2) governs the joined reconversion, not the field read now
        source = self.folder / 'ROMS' / 'Sonic.sms'
        game = Game(str(self.folder / 'games' / 'Sonic.exe'), 'sms', sha('Sonic'), 'Sonic')
        item = BatchItem(source, 'Sonic', system='sms', sha256=sha('Sonic'))
        gate, began = threading.Event(), threading.Event()
        def reconvert(*args):
            began.set()
            gate.wait(WAIT)
            return {'status': 'error', 'message': 'authored failure'}
        with patch_gui('identify', return_value=item), \
                patch('retrorecomp.batch._convert_in_budget', side_effect=reconvert) as compiler, \
                patch.object(app.compiled_inventory, 'save'), patch.object(app.compiled_inventory, 'remember'):
            app.begin_reconvert([(game, source)])
            self.assertTrue(began.wait(WAIT))       # beside A: the second place of the same line
            self.assertIn('A', self.converter.running)
            self.pump(lambda: self.pill().endswith(' · 0/2'))      # the line holds the row and the reconversion
            gate.set()
            self.converter.release('A')
            self.pump(self.finished)
        compiler.assert_called_once()
        self.assertEqual(compiler.call_args.args[0], 2)                         # games at once: the line's
        self.assertEqual(compiler.call_args.args[-1]['gb_parallel_games'], 2)
        self.assertEqual(app.status_key, 'summary')
        self.assertEqual(self.status('A'), 'created')
        self.assertEqual(self.pill(), '')

    def reconversion(self, title='Sonic'):
        source = self.folder / 'ROMS' / f'{title}.sms'
        game = Game(str(self.folder / 'games' / f'{title}.exe'), 'sms', sha(title), title)
        return game, source, BatchItem(source, title, system='sms', sha256=sha(title))

    def test_a_reconversion_found_while_the_line_closes_waits_for_its_end_and_never_opens_a_second_line(self):
        app = self.app
        self.add('A')
        app.start()
        self.pump(self.started('A'))
        old = app.line
        self.converter.release('A')
        # The line has ended in its thread, its « done » not drained yet (no Tk turn here).
        deadline = time.monotonic() + WAIT
        while not old.closed and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertTrue(old.closed)
        game, source, item = self.reconversion()
        with patch_gui('identify', return_value=item), \
                patch('retrorecomp.batch._convert_in_budget', return_value={'status': 'error', 'message': 'x'}) \
                as compiler, \
                patch.object(app.compiled_inventory, 'save'), patch.object(app.compiled_inventory, 'remember'):
            app.begin_reconvert([(game, source)])
            self.assertIs(app.line, old)                    # no second line over the closing one
            self.assertIsNone(old.reconvert_side)           # and no side that would say « 0 reconverted »
            self.assertEqual(len(app.active_rows), 1)
            compiler.assert_not_called()
            # The old line's end is drained: the window shows its summary, then the reconversion starts on its own.
            self.pump(lambda: compiler.called)
            self.assertIsNot(app.line, old)
            self.pump(self.finished)
        self.assertEqual(self.status('A'), 'created')
        compiler.assert_called_once()

    def test_a_failure_in_a_joined_unit_fails_its_rows_only(self):
        app = self.app
        self.add('A')
        app.start()
        self.pump(self.started('A'))
        app.prepare_shared_paths.side_effect = OSError('authored shared-base failure')
        self.add('B')
        self.pump(lambda: self.status('B') == 'error')
        self.assertTrue(app.busy)                           # the run goes on
        self.assertNotIn('B', self.converter.started)
        self.add('C')                                       # and still takes games
        self.pump(lambda: self.status('C') == 'error')
        app.prepare_shared_paths.side_effect = None
        self.add('D')
        self.pump(self.started('D'))
        self.converter.release('A', 'D')
        self.pump(self.finished)
        self.assertEqual(app.status_key, 'summary')
        values = app.status_values
        self.assertEqual((values['requested'], values['succeeded'], values['failed']), (4, 2, 2))
        self.assertEqual(app.results[self.row('B')]['message'], 'authored shared-base failure')
        self.assertEqual(app.failed_rows(), [self.row('B'), self.row('C')])     # Retry offers them after the run
        self.assertIsNone(recover(self.folder / 'datas' / 'pending-batches'))  # the journal was finished

    def test_a_failure_of_the_first_batch_still_ends_the_run_as_before(self):
        app = self.app
        app.prepare_shared_paths.side_effect = OSError('authored first failure')
        self.add('A')
        app.start()
        self.pump(self.finished)
        self.assertEqual(app.status_key, 'fatal')
        self.assertEqual(self.converter.calls, [])

    def test_the_status_line_says_where_the_shared_paths_preparation_stands(self):
        """Arthur, 1 December 2026: a big batch showed only « Converting » while its shared paths came. The worker's steps
        reach the status line with their counts, on Tk's thread; each step that took long enough gets one log line; then
        the batch's own status comes back and the games start."""
        from retrorecomp import gui_sharing, shared_batch
        app, gate, reached = self.app, threading.Event(), threading.Event()

        def prepare(keys, enabled, progress=None):
            progress('fetch', 0, 1300)
            for done in range(1, 640):
                progress('fetch', done, 1300)          # throttled: most never reach the window
            progress('fetch', 640, 1300)
            time.sleep(gui_sharing.SharingMixin.PREP_EVERY + 0.05)
            progress('fetch', 640, 1300)
            reached.set()
            gate.wait(WAIT)
            progress('fetch', 1300, 1300)
            progress('import', 300, 1300)
            return {'paths': {}, 'summary': None, 'error': None, 'base': None}
        app.prepare_shared_paths = gui_sharing.SharingMixin.prepare_shared_paths.__get__(app)
        log = lambda: app.log.get('1.0', 'end')
        with patch.object(shared_batch, 'prepare', prepare), \
                patch.object(gui_sharing.SharingMixin, 'PREP_LOGGED', 0.0):
            self.add('A', 'B')
            app.start()
            self.pump(reached.is_set)
            self.pump(lambda: '640 / 1300' in app.status.get())
            self.assertEqual(app.status.get().splitlines()[0], app.tr('prep_fetch', done=640, total=1300))
            self.assertEqual(self.converter.started, [])                  # nothing converts before its paths
            gate.set()
            self.pump(self.started('A', 'B'))
            self.pump(lambda: getattr(app, 'prep_saved_status', None) is None
                      and not str(app.status_key).startswith('prep_'))    # the end drained: the batch's status is back
        self.converter.release('A', 'B')
        self.pump(self.finished)
        # One line for each step, at its total, with its time; never one line per count.
        lines = [line for line in log().splitlines() if 'Shared paths' in line]
        self.assertEqual(len(lines), 2, lines)
        self.assertTrue(lines[0].startswith(app.tr('prep_fetch', done=1300, total=1300) + ' ('), lines)
        self.assertTrue(lines[1].startswith(app.tr('prep_import', done=1300, total=1300) + ' ('), lines)
        self.assertFalse(str(app.status_key).startswith('prep_'))

    def test_the_counter_shows_the_box_art_searches_of_the_front_end(self):
        app = self.app
        app.front_end_view = Mock(searching=(2, 5, 1), search_queue=[(('a',), [1, 2, 3])])
        app.update_queue_pill()
        self.assertEqual(self.pill(), 'Box art: 6')
        self.add('A')
        app.start()
        self.pump(self.started('A'))
        self.assertRegex(self.pill(), r'^\d running · \d/1 · Box art: 6$')
        app.front_end_view = None
        self.converter.release('A')
        self.pump(self.finished)
        self.assertEqual(self.pill(), '')
        self.assertFalse(app.queue_pill.winfo_ismapped())
        self.assertFalse(app.progress.running)                    # the circle stops with the line

    # --- sorting by a column (Arthur, 30 November 2026): what the list shows at Convert is what converts -------------

    def mixed_rows(self):
        """Five rows of three machines, added out of title order, sizes in another order still."""
        systems = {'A': 'sms', 'B': 'md', 'C': 'sms', 'D': 'gb', 'E': 'md', 'F': 'gb'}
        sizes = {'A': 512, 'B': 64, 'C': 2048, 'D': 256, 'E': 128, 'F': 32}
        self.app._prepare_path = lambda path, mode, output: {
            'item': BatchItem(Path(path).resolve(), Path(path).stem, system=systems[Path(path).stem],
                              sha256=sha(Path(path).stem), size=sizes[Path(path).stem] * 1024),
            'status': 'waiting', 'result': None}
        self.add('E', 'C', 'A', 'D', 'B')

    def shown(self):
        return [self.app.items[row].title for row in self.app.table.get_children()]

    def caption(self, column):
        return str(self.app.table.heading(column, 'text'))

    def click(self, column):
        self.assertTrue(self.app.table.heading(column, 'command'))      # the caption is clickable
        self.app.sort_queue(column)
        self.root.update()

    def test_a_click_on_a_caption_sorts_by_it_a_second_reverses_and_ties_keep_the_titles_order(self):
        self.mixed_rows()
        self.assertEqual(self.shown(), ['E', 'C', 'A', 'D', 'B'])     # nothing clicked: the order they came in
        self.assertEqual(self.caption('system'), 'Console')
        self.app.table.selection_set([self.row('A')])
        self.click('system')
        # Game Boy, then Master System (A, C), then Mega Drive (B, E): machines together, titles in order within.
        self.assertEqual(self.shown(), ['D', 'A', 'C', 'B', 'E'])
        self.assertEqual(self.caption('system'), 'Console  ▲')
        self.assertEqual(self.caption('title'), 'Game')
        self.assertEqual(self.app.table.selection(), (self.row('A'),))   # the selection follows its row
        self.click('system')
        self.assertEqual(self.shown(), ['B', 'E', 'A', 'C', 'D'])      # reversed; equal machines still A before C
        self.assertEqual(self.caption('system'), 'Console  ▼')
        self.click('size')                                              # numbers, not their text
        self.assertEqual(self.shown(), ['B', 'E', 'D', 'A', 'C'])
        self.assertEqual((self.caption('size'), self.caption('system')), ('ROM  ▲', 'Console'))
        self.click('title')
        self.assertEqual(self.shown(), ['A', 'B', 'C', 'D', 'E'])
        self.click('title')
        self.assertEqual(self.shown(), ['E', 'D', 'C', 'B', 'A'])
        # A language change keeps the arrow on the translated caption.
        self.app.language = 'fr'
        self.app.refresh_language()
        self.assertEqual(self.caption('title'), self.app.tr('game') + '  ▼')
        self.assertEqual(self.caption('system'), self.app.tr('console'))

    def test_convert_follows_the_sorted_list_and_a_sort_while_converting_only_moves_rows(self):
        self.mixed_rows()
        self.click('system')
        self.app.start()
        self.pump(self.started('D', 'A'))
        self.assertEqual(self.converter.calls[0][0], ['D', 'A', 'C', 'B', 'E'])     # as shown at Convert
        self.click('title')                                                        # while the line runs
        self.assertEqual(self.shown(), ['A', 'B', 'C', 'D', 'E'])
        self.add('F')                                    # joins the line behind it, shown at its sorted place
        self.assertEqual(self.shown(), ['A', 'B', 'C', 'D', 'E', 'F'])
        self.click('title')
        self.assertEqual(self.shown()[0], 'F')
        self.converter.release(*'ABCDEF')
        self.pump(self.finished)
        self.assertEqual([call[0] for call in self.converter.calls], [['D', 'A', 'C', 'B', 'E'], ['F']])


class TakenRowsOnly(unittest.TestCase):
    """The recovery journal holds only the rows the line took; the Neo Geo source covers the whole line."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name).resolve()

    def test_rows_the_line_refused_never_reach_the_journal(self):
        from retrorecomp.gui_conversion import BatchSide
        from retrorecomp.live_queue import LiveLine
        window = Mock()
        window.items = {name: BatchItem(self.folder / f'{name}.sms', name, system='sms', sha256=sha(name))
                        for name in 'ABC'}
        side = BatchSide(window, {'output': self.folder / 'out'}, None, False, {})
        line = LiveLine(2)
        with patch('retrorecomp.gui_conversion.data_directory', return_value=self.folder / 'datas'):
            side.add(['A'])
            self.assertEqual(line.add_rows([('sms', ())], on_taken=side.taken_up_to), 0)
            side.save_rows()
            # B is given to the side, then refused by a line that closed; a unit saving meanwhile writes A only.
            side.add(['B'])
            line.closed = True
            side.save_rows()
            self.assertIsNone(line.add_rows([('sms', ())], on_taken=side.taken_up_to))
            side.take_back(1)
            line.closed = False
            side.add(['C'])
            self.assertEqual(line.add_rows([('sms', ())], on_taken=side.taken_up_to), 1)
            side.save_rows()
        try:
            self.assertEqual([Path(row['path']).stem for row in side.journal.definition['items']], ['A', 'C'])
            saved = json.loads(side.journal.path.read_text(encoding='utf-8'))
            self.assertEqual([Path(row['path']).stem for row in saved['items']], ['A', 'C'])
        finally:
            side.journal.close()

    def test_the_neo_geo_source_grows_over_the_line_and_is_never_replaced_with_less(self):
        from retrorecomp.gui_conversion import ConversionMixin
        window = Mock()
        line = Mock(shared_source={'keys': set(), 'systems': set(), 'lock': threading.Lock()})
        share = lambda keys, systems: ConversionMixin.share_source(window, line, True, keys, systems)
        share(['sms:a'], {'sms'})
        window.start_shared_source.assert_not_called()          # no Neo Geo: no source (as start_source does)
        share(['ng:b'], {'ng'})
        window.start_shared_source.assert_called_with(True, ['ng:b', 'sms:a'], {'sms', 'ng'})
        share(['ng:b'], {'ng'})                                  # nothing new: the running source stays
        self.assertEqual(window.start_shared_source.call_count, 1)
        share(['md:c'], {'md'})                                  # a later unit: the union, never its keys alone
        window.start_shared_source.assert_called_with(True, ['md:c', 'ng:b', 'sms:a'], {'sms', 'ng', 'md'})


if __name__ == '__main__':
    unittest.main()
