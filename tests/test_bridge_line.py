"""The queue's running line through the bridge: rows that join it, what they may not be, Stop. The converter is replaced by one
that waits to be released: nothing is built. The line itself (places, limits) is test_live_queue's."""
from __future__ import annotations

import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from retrorecomp import ui_bridge
from retrorecomp.batch import BatchItem
from retrorecomp.i18n import tr

WAIT = 30


class Converter:
    """convert_batch's stand-in: each call waits for `release`, then every row of it succeeds."""

    def __init__(self):
        self.calls, self.release, self.started = [], threading.Event(), threading.Event()
        self.fail_after = None       # calls from this one on raise

    def __call__(self, items, output, *, cancel=None, on_event=None, clear_stop=True, **options):
        self.calls.append([item.title for item in items])
        number = len(self.calls)
        self.started.set()
        self.release.wait(WAIT)
        if self.fail_after is not None and number > self.fail_after:
            raise OSError('the build tools vanished')
        results = []
        for index, item in enumerate(items):
            result = {'rom': str(item.path), 'title': item.title, 'system': item.system, 'sha256': item.sha256,
                      'status': 'success', 'executable': str(Path(output) / f'{item.title}.exe')}
            on_event('result', index, result)
            results.append(result)
        return {'requested': len(items), 'games': results, 'succeeded': len(results), 'failed': 0, 'elapsed_seconds': 0}


class Line(unittest.TestCase):
    def setUp(self):
        import tempfile
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.converter = Converter()
        self.channel = Mock()
        self.bridge = ui_bridge.Bridge(self.channel)
        self.bridge.saved = {}
        self.bridge.items = {key: BatchItem(self.folder / f'{key}.sms', key, 'sms', key * 64) for key in 'abc'}
        self.bridge.settings = lambda keys: {'options': {}, 'output': self.folder, 'per_console': {}, 'jobs': 1,
                                             'use_shared': False, 'pad_light': None}
        for target, value in (('retrorecomp.conversion_run.convert_batch', self.converter),
                              ('retrorecomp.ui_bridge.check_firmware', Mock())):
            patcher = patch(target, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.addCleanup(self.converter.release.set)
        for name in ('prepare_shared_paths', 'share_source', 'stop_shared_source', 'refresh_first_use', 'send_discoveries_soon',
                     'start_estimate_clock', 'stop_estimate_clock', 'remember_export'):
            setattr(self.bridge, name, Mock(return_value={}))

    def done(self):
        """Release the converter and wait for the line's end; the `line_done` event's values."""
        self.converter.release.set()
        for thread in threading.enumerate():
            if thread.name == 'retro-recomp-line':
                thread.join(WAIT)
        return next(call.kwargs for call in self.channel.event.call_args_list if call.args == ('line_done',))

    def results(self):
        return {call.kwargs['key']: call.kwargs['result']['status'] for call in self.channel.event.call_args_list
                if call.args == ('job_result',)}

    def test_rows_join_the_running_line_and_one_already_there_does_not(self):
        self.assertEqual(self.bridge.op_convert(['a', 'b']), {'joined': 2})
        self.assertTrue(self.converter.started.wait(WAIT))
        self.assertEqual(self.bridge.op_convert(['b', 'c']), {'joined': 1, 'keys': ['c']}, 'b waits already: only c joins')
        self.assertEqual(self.bridge.op_convert(['c']), {'joined': 0, 'keys': []})
        self.done()
        self.assertEqual(self.converter.calls, [['a', 'b'], ['c']])
        self.assertEqual(self.results(), {'a': 'success', 'b': 'success', 'c': 'success'})
        self.assertIsNone(self.bridge.line)
        self.assertFalse(self.bridge.converting)

    def test_convert_all_during_a_run_adds_only_what_the_run_does_not_hold(self):
        self.bridge.op_convert(['a'])
        self.assertTrue(self.converter.started.wait(WAIT))
        self.assertEqual(self.bridge.op_convert(['a', 'b', 'c'], new_only=True), {'joined': 2, 'keys': ['b', 'c']})
        self.done()
        self.assertEqual(self.results(), {'a': 'success', 'b': 'success', 'c': 'success'})

    def picked(self):
        return ''.join(key for key, item in self.bridge.items.items() if item.picked)

    def test_the_mark_of_the_rows_the_player_selected_is_that_of_the_request_that_adds_them(self):
        self.bridge.op_convert(['a', 'b'], picked=True)
        self.assertTrue(self.converter.started.wait(WAIT))
        self.bridge.op_convert(['a', 'b', 'c'], new_only=True, picked=False)
        self.assertEqual(self.picked(), 'ab', 'only c is added')
        self.done()
        self.bridge.op_convert(['b', 'c'], picked=None)
        self.assertEqual(self.picked(), 'ab', '« Retry »: each as it was asked')
        self.done()
        self.bridge.op_convert(['a', 'b', 'c'], picked=False)
        self.assertEqual(self.picked(), '')
        self.done()

    def test_a_selection_of_an_earlier_line_does_not_come_back(self):
        self.bridge.op_convert(['a', 'b'], picked=True)
        self.assertTrue(self.converter.started.wait(WAIT))
        self.done()
        self.converter.release.clear()
        self.converter.started.clear()
        self.bridge.op_convert(['c'], picked=True)
        self.assertTrue(self.converter.started.wait(WAIT))
        self.assertEqual(self.bridge.op_convert(['a', 'b', 'c'], new_only=True, picked=False)['keys'], ['a', 'b'])
        self.assertEqual(self.picked(), 'c')
        self.done()

    def test_compiled_games_are_scanned_during_a_run_without_rebuilding_a_report(self):
        self.bridge.op_convert(['a'])
        self.assertTrue(self.converter.started.wait(WAIT))
        scanned = threading.Event()
        with patch('retrorecomp.ui_bridge_games.scan', Mock(side_effect=lambda *a, **k: scanned.set())) as scan:
            self.assertEqual(self.bridge.op_games_scan(), {'started': True})
            self.assertTrue(scanned.wait(WAIT))
        self.assertFalse(scan.call_args.kwargs['rebuild'])
        for thread in threading.enumerate():
            if thread.name == 'retro-recomp-games':
                thread.join(WAIT)
        self.done()

    def test_stop_ends_the_line_once_and_a_stopped_line_takes_nothing(self):
        self.assertEqual(self.bridge.op_stop(), {'stopped': False}, 'nothing runs')
        self.bridge.op_convert(['a'])
        self.assertTrue(self.converter.started.wait(WAIT))
        self.assertEqual(self.bridge.op_stop(), {'stopped': True})
        self.assertEqual(self.bridge.op_stop(), {'stopped': False})
        self.assertEqual(self.bridge.op_convert(['b']), {'joined': 0, 'keys': []})
        self.done()
        self.assertEqual(self.converter.calls, [['a']])

    def test_a_joined_unit_that_fails_fails_its_rows_only(self):
        self.converter.fail_after = 1
        self.bridge.op_convert(['a'])
        self.assertTrue(self.converter.started.wait(WAIT))
        self.bridge.op_convert(['b'])
        end = self.done()
        self.assertIsNone(end['fatal'])
        self.assertEqual(self.results(), {'a': 'success', 'b': 'error'})

    def test_a_failure_of_the_first_unit_is_its_rows_and_the_line_goes_on(self):
        converter = self.converter

        def convert(items, output, **options):
            if any(item.title == 'a' for item in items):
                converter.started.set()
                converter.release.wait(WAIT)
                converter.calls.append([item.title for item in items])
                raise OSError('the build tools vanished')
            return converter(items, output, **options)
        with patch('retrorecomp.conversion_run.convert_batch', convert):
            self.bridge.op_convert(['a', 'b'])
            self.assertTrue(converter.started.wait(WAIT))
            self.bridge.op_convert(['c'])
            end = self.done()
        self.assertIsNone(end['fatal'])
        self.assertEqual(self.results(), {'a': 'error', 'b': 'success', 'c': 'success'})
        self.assertIsNone(self.bridge.line)

    def test_stop_leaves_the_rows_that_never_started_to_the_recovery(self):
        self.bridge.op_convert(['a'])
        self.assertTrue(self.converter.started.wait(WAIT))
        self.bridge.op_convert(['b'])
        journal = self.bridge.line.batch_side.journal
        self.assertEqual([item['title'] for item in journal.definition['items']], ['a', 'b'])
        self.bridge.op_stop()
        self.done()
        self.assertEqual(self.converter.calls, [['a']])
        self.assertNotIn('b', self.results())

    def test_a_reconversion_asked_while_the_line_closes_waits_for_its_end_and_a_stopped_one_is_refused(self):
        self.bridge.saved = {}
        line = self.bridge.open_line(1, {})
        self.bridge.joinable = lambda: False
        self.assertFalse(self.bridge.begin_reconvert(['game']))
        self.assertEqual([entry[:2] for entry in self.bridge.deferred_reconversions], [(['game'], None)])
        kept = self.bridge.deferred_reconversions[0][2]         # the player's copies its card showed
        self.assertIs(self.bridge.line, line, 'never a second line')
        self.bridge.cancel.set()
        self.assertFalse(self.bridge.begin_reconvert(['other']))
        self.assertEqual(len(self.bridge.deferred_reconversions), 1)
        self.bridge.cancel.clear()
        with patch.object(self.bridge, 'begin_reconvert') as begin:
            self.bridge.run_line(line)
        begin.assert_called_once_with(['game'], None, kept, None)
        self.assertEqual(self.bridge.deferred_reconversions, [])

    def test_a_reconversion_put_off_tells_the_window_the_line_it_opens(self):
        """The window asks nothing then: it showed neither the line nor Pause and Stop (30 December 2026)."""
        first = self.bridge.open_line(1, {})
        self.bridge.counts()
        with patch.object(self.bridge, 'joinable', return_value=False):
            self.assertFalse(self.bridge.begin_reconvert(['game']))
        release = threading.Event()
        self.addCleanup(release.set)
        with patch('retrorecomp.ui_bridge_games.ReconvertSide') as side:
            side.return_value.tasks.return_value = [('sms', (('id', 'sms', 'x'),), lambda: release.wait(WAIT))]
            side.return_value.finish.return_value = {}
            self.bridge.run_line(first)
            told = [(call.args[0], call.kwargs) for call in self.channel.event.call_args_list if call.args[0] in ('counts', 'line_done')]
            over = next(at for at, (name, _) in enumerate(told) if name == 'line_done')
            release.set()
            self.done()
        self.assertFalse(told[0][1]['reconverting'])
        self.assertTrue(told[over + 1:])
        for _, counts in told[over + 1:]:
            self.assertTrue(counts['converting'] and counts['reconverting'])
            self.assertGreater(counts['line'], told[over][1]['line'], 'never taken for the line that ended')

    def test_a_reconversion_joins_the_running_line(self):
        line = self.bridge.open_line(1, {})
        with patch('retrorecomp.ui_bridge_games.ReconvertSide') as side, patch.object(line, 'add_tasks', return_value=True) as add:
            self.assertTrue(self.bridge.begin_reconvert(['game']))
        add.assert_called_once()
        side.assert_called_once_with(self.bridge, line)
        self.assertIs(self.bridge.line, line)

    def test_a_reconversion_asked_while_convert_opens_the_line_joins_it(self):
        """The ROM lookup ends in its worker while Convert checks its settings: two lines were open, and the first to end left the
        other without Stop."""
        settings, opened, workers = self.bridge.settings, [], []
        open_line = self.bridge.open_line
        self.bridge.open_line = lambda *arguments: opened.append(1) or open_line(*arguments)
        reconverted = threading.Event()

        def slow(keys):
            worker = threading.Thread(target=self.bridge.begin_reconvert, args=(['game'],), daemon=True)
            workers.append(worker)
            worker.start()
            worker.join(0.5)             # time enough to open a line, were it let to
            return settings(keys)
        self.bridge.settings = slow
        with patch('retrorecomp.ui_bridge_games.ReconvertSide') as side:
            side.return_value.tasks.return_value = [('sms', (('id', 'sms', 'other'),), reconverted.set)]
            side.return_value.finish.return_value = {}
            self.assertEqual(self.bridge.op_convert(['a']), {'joined': 1})
            workers[0].join(WAIT)
            self.assertFalse(workers[0].is_alive())
            self.assertEqual(len(opened), 1)
            self.done()
        self.assertTrue(reconverted.wait(WAIT))
        self.assertEqual(self.results(), {'a': 'success'})
        self.assertEqual(sum(call.args == ('line_done',) for call in self.channel.event.call_args_list), 1)

    def test_the_first_event_of_the_first_unit_finds_its_row(self):
        from retrorecomp.live_queue import LiveLine
        self.converter.release.set()

        def at_once(line, target, value):       # a unit as fast as can be: over before add_rows returns
            line.threads += 1
            target(value)
        with patch.object(LiveLine, '_thread', at_once):
            self.bridge.op_convert(['a', 'b'])
        self.done()
        self.assertEqual(self.results(), {'a': 'success', 'b': 'success'})

    def test_a_line_that_cannot_start_is_not_left_open(self):
        def closed():
            self.assertIsNone(self.bridge.line)
            self.assertFalse(self.bridge.converting)
            self.assertEqual(self.converter.calls, [])
        with patch.object(self.bridge, 'start_estimate_clock', side_effect=OSError('no estimate')), self.assertRaises(OSError):
            self.bridge.op_convert(['a'])
        closed()
        with patch('retrorecomp.ui_bridge_games.ReconvertSide'), patch.object(threading.Thread, 'start', side_effect=RuntimeError('no thread')):
            for ask in (lambda: self.bridge.op_convert(['a']), lambda: self.bridge.begin_reconvert(['game'])):
                with patch('retrorecomp.live_queue.LiveLine.add_tasks', return_value=True), self.assertRaises(RuntimeError):
                    ask()
                closed()
        self.assertEqual(self.bridge.op_convert(['a']), {'joined': 1}, 'the next Convert opens a line')
        self.done()
        self.assertEqual(self.results(), {'a': 'success'})

    def test_no_folder_is_removed_while_a_rom_lookup_is_pending(self):
        self.bridge.looking_up = True
        with patch('retrorecomp.object_store.clear') as clear, \
                self.assertRaisesRegex(ValueError, tr('object_store_busy', 'en')[:10]):
            self.bridge.op_space_free('store')
        clear.assert_not_called()
        self.assertFalse(self.bridge.cleaning)

    def test_a_reconversion_whose_lookup_ends_during_a_cleaning_waits_for_its_end(self):
        removing, over, reconverted = threading.Event(), threading.Event(), threading.Event()

        def clear():
            removing.set()
            over.wait(WAIT)
            return 0
        self.bridge.space_event = Mock()
        with patch('retrorecomp.object_store.clear', side_effect=clear), patch('retrorecomp.ui_bridge_games.ReconvertSide') as side:
            side.return_value.tasks.return_value = [('sms', (), reconverted.set)]
            side.return_value.finish.return_value = {}
            self.assertEqual(self.bridge.op_space_free('store'), {'started': True})
            self.assertTrue(removing.wait(WAIT))
            self.assertFalse(self.bridge.begin_reconvert(['game']))
            self.bridge.end_lookup(False, None)
            self.assertIsNone(self.bridge.line)
            self.assertFalse(reconverted.is_set())
            over.set()
            self.assertTrue(reconverted.wait(WAIT), 'started once the folders are gone')
            self.done()
        self.assertEqual(self.bridge.deferred_reconversions, [])

    def test_no_reconversion_opens_a_line_once_the_window_closed(self):
        self.bridge.closing = True
        self.assertFalse(self.bridge.begin_reconvert(['game']))
        self.assertIsNone(self.bridge.line)

    def test_low_priority_is_off_by_default_and_the_line_takes_the_saved_choice(self):
        line = self.bridge.open_line(1, {})
        self.assertFalse(line.low_priority)
        self.bridge.saved = {'low_priority_conversions': True}
        self.assertTrue(self.bridge.open_line(1, {}).low_priority)

    def test_nothing_starts_without_rows_or_while_folders_are_removed(self):
        with self.assertRaisesRegex(ValueError, tr('need_rom', 'en')[:10]):
            self.bridge.op_convert(['unknown'])
        self.bridge.cleaning = True
        with self.assertRaises(ValueError):
            self.bridge.op_convert(['a'])
        self.assertEqual(self.converter.calls, [])


if __name__ == '__main__':
    unittest.main()
