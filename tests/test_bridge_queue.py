"""What the old window's tests kept safe in the queue, asked of the bridge (1.15.0): a pause never outlives a Stop, the line or the
window; an interrupted run comes back and its removed rows do not; a reconversion writes over its own game only. The converter is
replaced by one that waits to be released (test_bridge_line): nothing is built."""
from __future__ import annotations

import hashlib
import json
import tempfile
import threading
import time
import unittest
from dataclasses import asdict, replace
from pathlib import Path
from unittest.mock import Mock, patch

from retrorecomp import core_budget, queue_state, ui_bridge
from retrorecomp.batch import BatchItem
from retrorecomp.compiled_games import Game, Inventory, game_from_report
from retrorecomp.platforms import target_id
from tests.bridge_host import bridge
from tests import test_bridge_line as running


class Pauses(unittest.TestCase):
    """A run in progress, its processes' suspension replaced: no process is frozen."""
    setUp, done, results = running.Line.setUp, running.Line.done, running.Line.results

    def start(self):
        for target, value in (('retrorecomp.conversion_pause._roots', Mock(return_value=set())),
                              ('retrorecomp.core.stop_processes', Mock())):
            patcher = patch(target, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.bridge.op_convert(['a', 'b'])
        self.assertTrue(self.converter.started.wait(running.WAIT))
        self.addCleanup(self.bridge.resume)

    def counts(self):
        return [call.kwargs for call in self.channel.event.call_args_list if call.args == ('counts',)][-1]

    def test_stop_is_set_before_the_resume_so_that_a_waiting_game_never_starts(self):
        from retrorecomp import core
        self.start()
        seen, real = [], self.bridge.resume
        self.bridge.resume = lambda: (seen.append((self.bridge.cancel.is_set(), core.stop_processes.called)), real())[1]
        for now in (False, True):
            self.bridge.cancel.clear()
            self.bridge.op_pause()
            self.assertTrue(core_budget.paused())
            self.assertEqual(self.bridge.op_stop(now=now), {'stopped': True})
            self.assertEqual(seen.pop(), (True, now), 'stopped, and killed when asked, then resumed')
            self.assertFalse(core_budget.paused())
        self.bridge.op_pause()
        self.assertIsNone(self.bridge.conversion_pause, 'after Stop there is nothing to pause')
        self.done()

    def test_closing_the_window_while_paused_stops_the_line_and_leaves_nothing_suspended(self):
        self.start()
        self.bridge.op_pause()
        self.assertTrue(self.counts()['paused'])
        from retrorecomp import core
        seen, real = [], core_budget.resume
        with patch.object(core_budget, 'resume', side_effect=lambda: (seen.append(core.stop_processes.called), real())):
            self.bridge.close()
        self.assertEqual(seen, [True], 'stopped first: a game held between two steps starts no other')
        self.assertFalse(core_budget.paused())
        self.assertTrue(self.bridge.cancel.is_set() and self.bridge.stop_now.is_set())
        self.done()

    def test_closing_the_window_after_a_gentle_stop_kills_the_running_games(self):
        """No compiler outlives the window: closed while the running games were let to finish, it used to leave them alone."""
        from retrorecomp import core
        self.start()
        self.assertEqual(self.bridge.op_stop(), {'stopped': True})
        self.assertFalse(core.stop_processes.called or self.bridge.stop_now.is_set(), 'the running games finish')
        self.bridge.close()
        self.assertTrue(self.bridge.stop_now.is_set())
        core.stop_processes.assert_called_once_with()
        self.done()

    def test_a_pause_asked_as_the_line_ends_never_outlives_it(self):
        from retrorecomp.conversion_pause import Pause
        self.start()
        enders = []

        def end():
            with ui_bridge.LINE_LOCK:
                self.bridge.close_line()

        def pause_as_the_line_ends():
            enders.append(threading.Thread(target=end, daemon=True))
            enders[0].start()
            enders[0].join(0.5)          # time enough to end the line, were it let to
            return Pause()
        with patch('retrorecomp.conversion_pause.Pause', side_effect=pause_as_the_line_ends):
            self.bridge.op_pause()
        enders[0].join(running.WAIT)
        self.assertIsNone(self.bridge.line)
        self.assertFalse(core_budget.paused())
        self.assertIsNone(self.bridge.conversion_pause)
        self.done()

    def test_it_says_pausing_until_every_conversion_is_held(self):
        self.start()
        with patch('retrorecomp.conversion_pause.Pause.settled', return_value=False):
            self.bridge.op_pause()
            self.assertEqual((self.counts()['paused'], self.counts()['held']), (True, False))
        self.bridge.counts()
        held = self.bridge.conversion_pause.settled()
        self.assertEqual(self.counts()['held'], held)
        self.bridge.op_resume()
        self.assertFalse(self.counts()['paused'])
        self.done()

    def test_the_lines_end_never_leaves_a_pause_behind(self):
        self.start()
        self.bridge.op_pause()
        self.converter.release.set()             # the last games were past their last gate: the line ends by itself
        for thread in threading.enumerate():
            if thread.name == 'retro-recomp-line':
                thread.join(running.WAIT)
        self.assertIsNone(self.bridge.line)
        self.assertIsNone(self.bridge.conversion_pause)
        self.assertFalse(core_budget.paused())


class Recovery(unittest.TestCase):
    """The rows of a run that ended badly: they come back once, and a row the player removed stays out."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        patcher = patch.object(ui_bridge, 'data_directory', return_value=self.root)
        patcher.start()
        self.addCleanup(patcher.stop)
        archive = self.root / 'Two games.lha'
        self.items = [BatchItem(self.root / 'One.sms', 'One', 'sms', '1' * 64, cover=self.root / 'one.png', standard_override='pal'),
                      BatchItem(archive, 'First', 'amiga', '2' * 64, variant='a/First.slave'),
                      BatchItem(archive, 'Second', 'amiga', '3' * 64, variant='a/Second.slave')]

    def interrupted(self, done=()):
        journal = queue_state.BatchJournal.create(self.root / 'pending-batches', self.items, self.root / 'Games')
        for index in done:
            journal.result(index, {'status': 'success'})
        journal.close()                          # the converter was killed: the run was never finished

    def host(self):
        """A converter just started."""
        host = bridge(items={}, results={}, next_key=0, recovered_batch=None, reload_covers={}, scan_cancel=threading.Event(),
                      converting=False)
        self.addCleanup(lambda: host.recovered_batch is not None and host.recovered_batch.close())
        return host

    def restart(self, host):
        if host.recovered_batch is not None:
            host.recovered_batch.close()
        host = self.host()
        return host, host.op_restore()['rows']

    def test_the_rows_left_come_back_with_their_choices_and_the_finished_ones_do_not(self):
        self.interrupted(done=[1])
        host = self.host()
        rows = host.op_restore()['rows']
        self.assertEqual([row['title'] for row in rows], ['One', 'Second'])
        self.assertEqual(list(host.items.values()), [self.items[0], self.items[2]])
        self.assertNotIn('output', host.saved, 'the games folder is the preferences\' own')
        self.assertEqual(self.host().op_restore()['rows'], [], 'a second converter never takes the same rows')

    def test_a_games_folder_changed_since_the_run_stays_the_players_at_every_start(self):
        self.interrupted()                       # into Games
        chosen = {'output': str(self.root / 'Elsewhere'), 'custom_output': True}
        host = self.host()
        for _start in range(2):
            host.saved = dict(chosen)
            self.assertEqual(len(host.op_restore()['rows']), 3)
            self.assertEqual(host.saved, chosen)
            host.recovered_batch.close()
            host = self.host()

    def test_a_row_removed_from_a_recovered_run_is_gone_for_good_and_its_neighbours_stay(self):
        self.interrupted()
        host = self.host()
        host.op_restore()
        first = next(key for key, item in host.items.items() if item.title == 'First')
        host.op_remove([first, 'a row no one has'])
        self.assertEqual([item.title for item in host.items.values()], ['One', 'Second'])
        host, rows = self.restart(host)
        self.assertEqual([row['title'] for row in rows], ['One', 'Second'], 'the other game of the archive is still there')
        host.op_remove(list(host.items))
        self.assertEqual(host.items, {})
        self.assertIsNone(host.recovered_batch, 'nothing is left of that run')
        self.assertEqual(self.host().op_restore()['rows'], [], 'a queue emptied by hand never comes back')

    def test_reading_the_queue_again_keeps_the_chosen_box_art_and_the_recovered_run(self):
        """Another console or games folder reads the rows again: since the Rust window that marked them « removed » in the recovered
        run, gone at the next start if they were not converted by then, and forgot the box art chosen for them."""
        self.interrupted()
        host = self.host()
        host.op_restore()
        host.saved['online_cover'] = False
        paths = sorted({item.path for item in host.items.values()})
        for path in paths:
            path.write_bytes(b'x')
        host.op_remove(list(host.items), reload=True)
        self.assertEqual(host.items, {})
        fresh = {'One.sms': [self.items[0]], 'Two games.lha': self.items[1:]}

        def prepare(path, *_):
            return {'status': 'waiting', 'result': None, 'rows': [{'item': replace(item, cover=None), 'status': 'waiting', 'result': None}
                                                                  for item in fresh[path.name]], 'item': fresh[path.name][0]}
        with patch.object(ui_bridge, 'prepare_path', side_effect=prepare), \
                patch.object(ui_bridge, 'prepared_rows', side_effect=lambda prepared: prepared['rows']), \
                patch.object(ui_bridge, 'expand_paths', side_effect=lambda paths, *_: (list(paths), [])):
            host.op_scan(paths)
            for thread in threading.enumerate():
                if thread.name == 'retro-recomp-scan':
                    thread.join(running.WAIT)
        self.assertEqual([(item.title, item.cover) for item in host.items.values()],
                         [('One', self.root / 'one.png'), ('First', None), ('Second', None)])
        self.assertEqual(host.reload_covers, {})
        _host, rows = self.restart(host)
        self.assertEqual(len(rows), 3, 'closed before converting: the three rows come back')

    def test_a_video_choice_changed_on_a_converted_row_converts_it_again(self):
        host = self.host()
        host.items, host.results = {'a': self.items[0]}, {'a': {'status': 'success'}}
        self.assertEqual(host.op_set_video('a', 'pal'), {'standard_override': 'pal', 'dropped': False})
        self.assertEqual(host.op_set_video('a', 'ntsc'), {'standard_override': 'ntsc', 'dropped': True})
        self.assertEqual(host.results, {})
        self.assertEqual(host.op_set_video('a', 'secam')['standard_override'], None, 'a timing the machine has not: automatic')


class RecoveredRun(unittest.TestCase):
    """The recovered rows converted again, through the whole line."""
    setUp, done, results = running.Line.setUp, running.Line.done, running.Line.results

    def test_converting_some_of_the_recovered_rows_keeps_the_others_for_the_next_start(self):
        items = list(self.bridge.items.values())
        for module in ('ui_bridge', 'conversion_run'):
            patcher = patch(f'retrorecomp.{module}.data_directory', return_value=self.folder)
            patcher.start()
            self.addCleanup(patcher.stop)
        queue_state.BatchJournal.create(self.folder / 'pending-batches', items, self.folder / 'Games').close()
        self.bridge.items = {}
        self.bridge.op_restore()
        keys = list(self.bridge.items)
        self.converter.release.set()
        self.bridge.op_convert(keys[:1])
        self.done()
        self.assertEqual(self.results(), {keys[0]: 'success'})
        self.assertEqual([item.title for item in self.bridge.recovered_batch.pending_items()], ['b', 'c'])
        for thread in threading.enumerate():     # the line's thread is over: a second run may start
            self.assertNotEqual(thread.name, 'retro-recomp-line')
        self.bridge.op_convert(keys[1:])
        deadline = time.monotonic() + running.WAIT
        while self.bridge.line is not None and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertIsNone(self.bridge.recovered_batch, 'every row done: that run is over')
        self.assertIsNone(queue_state.recover(self.folder / 'pending-batches'))


class Reconversion(unittest.TestCase):
    def test_a_reconversion_takes_the_exact_source_and_writes_over_its_own_game_only(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name).resolve()
        console, identity = root / 'Games/Master System', 'a' * 64
        report = console / 'datas/reports/example/conversion-report.json'
        report.parent.mkdir(parents=True)
        exe = console / 'Example.exe'
        exe.write_bytes(b'MZ[Retro-Recomp]\0' + identity.encode() + b'\0')
        data = {'tool': 'Retro-Recomp', 'version': '1.1.4', 'system': {'id': 'sms'}, 'rom': {'sha256': identity, 'name': 'Example.sms'},
                'executable': exe.name, 'export_receipt': {'sha256': hashlib.sha256(exe.read_bytes()).hexdigest()},
                'final_checks': [{'interpreter_percent': 0}]}
        report.write_text(json.dumps(data), encoding='utf-8')
        source = root / 'original.sms'
        source.write_bytes(b'placeholder')
        game = game_from_report(report, source=str(source))
        game.target = target_id()
        second = Game(**{**asdict(game), 'executable': str(root / 'another/Example.exe')})
        item = BatchItem(source, 'Example', system='sms', sha256=identity)
        lock, at_once, most, seen = threading.Lock(), [], [], []

        def convert(*args, **_):
            with lock:
                at_once.append(1)
                most.append(len(at_once))
                seen.append(args)
            time.sleep(0.03)
            target, reports = args[7], args[6]
            reports.mkdir(parents=True, exist_ok=True)
            written = reports / 'conversion-report.json'
            written.write_text(json.dumps(data), encoding='utf-8')
            target.write_bytes(exe.read_bytes())
            with lock:
                at_once.pop()
            return {'status': 'success', 'report': str(written), 'executable': str(target)}

        channel = Mock()
        host = ui_bridge.Bridge(channel)
        host.saved = {'console_jobs': {'sms': 1}, 'discoveries_waiting': True, 'rom_paths': {}, 'jobs': 2}
        host.compiled_inventory = Inventory(root / 'converter/compiled-games.json')
        for name in ('prepare_shared_paths', 'share_source', 'stop_shared_source', 'note_conversion'):
            setattr(host, name, Mock(return_value={}))
        with patch('retrorecomp.reconvert_run.identify', return_value=item), \
                patch('retrorecomp.batch._convert_in_budget', side_effect=convert):
            self.assertTrue(host.begin_reconvert([(game, source), (second, source)]))
            deadline = time.monotonic() + running.WAIT
            while host.line is not None and time.monotonic() < deadline:
                time.sleep(0.01)
        self.assertEqual({args[7] for args in seen}, {exe, Path(second.executable)})
        for args in seen:
            options = args[-1]
            self.assertEqual((args[2].path, args[5]), (source, args[7].parent))
            self.assertTrue(options['force'])
            self.assertFalse({'console_jobs', 'discoveries_waiting', 'rom_paths', 'jobs'} & set(options), 'the interface keeps its own')
            self.assertEqual(options['gb_parallel_games'], 1, 'one game at once on this console, as the options say')
        self.assertEqual(max(most), 1, 'the same cartridge never converts twice at once')
        done = next(call.kwargs for call in channel.event.call_args_list if call.args == ('line_done',))
        self.assertEqual((done['counts']['success'], done['counts']['failed']), (2, 0))
        self.assertEqual(host.compiled_inventory.snapshot()[0].source, str(source))



class ReadAhead(unittest.TestCase):
    """Discs of a scan read side by side (ui_bridge.read_ahead): the rows keep the files' order, the rest is read in turn."""
    def test_the_order_is_kept_and_only_discs_go_ahead(self):
        import threading
        from pathlib import Path
        from retrorecomp.ui_bridge import read_ahead
        files = [Path(name) for name in ('a.chd', 'b.sms', 'c.cue', 'd.chd', 'skip.chd')]
        seen = []
        for path, future in read_ahead(files, lambda path: path.name.upper(), lambda path: path.stem == 'skip', threading.Event()):
            seen.append((path.name, future.result() if future else None))
        self.assertEqual(seen, [('a.chd', 'A.CHD'), ('b.sms', None), ('c.cue', 'C.CUE'), ('d.chd', 'D.CHD'), ('skip.chd', None)])

    def test_a_scan_that_stops_early_reads_no_disc_still_queued(self):
        from retrorecomp.ui_bridge import DISCS_AT_ONCE, read_ahead
        files = [Path(f'{number}.chd') for number in range(2 * DISCS_AT_ONCE)]
        read, busy, release = [], threading.Semaphore(0), threading.Event()

        def prepare(path):
            read.append(path)
            busy.release()
            release.wait(running.WAIT)
        ahead = read_ahead(files, prepare, lambda path: False, threading.Event())
        next(ahead)
        for _ in range(DISCS_AT_ONCE):
            self.assertTrue(busy.acquire(timeout=running.WAIT))
        threading.Timer(0.3, release.set).start()       # the discs being read end once the generator is closing
        ahead.close()
        self.assertEqual(len(read), DISCS_AT_ONCE)


if __name__ == '__main__':
    unittest.main()
