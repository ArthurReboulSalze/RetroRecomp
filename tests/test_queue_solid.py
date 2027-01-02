"""The queue and the start, 1.20.0: an emptied list stays empty, a saved row is never lost without a line, an unfinished run survives a
kill at any moment and a finished one leaves nothing behind, and the start reads the ROMS folder as a drop of it. Whole bridges in
scratch folders; the files are authored, nothing is converted."""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import threading
import time
import unittest
from contextlib import suppress
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from retrorecomp import conversion_run, queue_state, ui_bridge
from retrorecomp.batch import BatchItem
from retrorecomp.platforms import target_id
from tests import test_bridge_line as running
from tests.bridge_host import timeless

WAIT = 60


class Channel:
    """The window's side: it shows the rows it receives, but not those of a list it emptied (gui/src/app/state.rs, `of_this_queue`)."""

    def __init__(self):
        self.lock, self.seen, self.answers, self.epoch, self.shown = threading.Lock(), [], {}, 0, []

    def event(self, name, /, **values):
        with self.lock:
            self.seen.append((name, values))
            if name == 'rows' and values.get('epoch', self.epoch) >= self.epoch:
                self.shown.extend(row['key'] for row in values['rows'])

    def send(self, message):
        with self.lock:
            self.answers[message['re']] = message

    def clear(self):
        with self.lock:
            self.epoch, self.shown = self.epoch + 1, []
            return self.epoch

    def lines(self):
        return [line for name, values in self.seen if name == 'log' for line in values['lines']]

    def events(self, name):
        return [values for seen, values in self.seen if seen == name]


class Solid(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.datas = self.root / 'datas'
        (self.root / 'ROMS').mkdir()
        (self.datas / 'settings').mkdir(parents=True)
        for module in (ui_bridge, conversion_run):
            self.patched(module, 'data_directory', Mock(return_value=self.datas))
        self.patched(ui_bridge, 'ROOT', self.root)
        self.bridges = []
        self.addCleanup(self.release)

    def patched(self, target, name, value):
        patcher = patch.object(target, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)

    def start(self, **saved):
        """A converter just started, with its window."""
        host = ui_bridge.Bridge(Channel())
        host.saved = {'output': str(self.root / 'Games'), 'custom_output': True, 'online_cover': False, 'load_roms_at_start': False, **saved}
        host.set_preferences = lambda values: host.saved.update(values)
        host.compiled_inventory = SimpleNamespace(games={}, lock=threading.Lock())
        self.bridges.append(host)
        return host

    def release(self):
        for host in self.bridges:
            self.killed(host)

    def killed(self, host):
        """The process is gone: nothing more is written, its locks are free."""
        host.queue_saver.stop()
        host.scan_cancel.set()
        if host.recovered_batch is not None:
            host.recovered_batch.close()

    def joined(self, name='retro-recomp-scan'):
        for thread in threading.enumerate():
            if thread.name == name:
                thread.join(WAIT)
                self.assertFalse(thread.is_alive())

    def opened(self, host):
        """What the window asks at its start, in its order; the rows shown at the end."""
        host.channel.shown.extend(row['key'] for row in host.op_restore()['rows'])
        paths = host.op_start_roms()['paths']
        if paths:
            host.op_scan(paths)
            self.joined()
        return [host.items[key] for key in host.channel.shown]

    def file(self, name, data=None):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if data is not None else self.sms(name))
        return path

    @staticmethod
    def sms(name):
        data = bytearray(32768)
        data[:len(name)] = name.encode()
        data[0x7ff0:0x7ff8], data[0x7fff] = b'TMR SEGA', 0x4C
        return bytes(data)

    def saved(self):
        return queue_state.saved_queue(self.datas / 'settings' / queue_state.QUEUE_FILE)

    def items(self, count=3):
        return [BatchItem(self.root / f'Game {number}.sms', f'Game {number}', 'sms', f'{number:064x}') for number in range(count)]

    def runs(self):
        folder = self.datas / 'pending-batches'
        return sorted(path.name for path in folder.iterdir()) if folder.is_dir() else []


class Cleared(Solid):
    """F1: « Clear list » during a scan or a restore."""

    def test_no_row_comes_back_after_the_clear_and_both_sides_agree(self):
        files = [self.file(f'many/Game {number}.sms', b'\0') for number in range(400)]
        for _ in range(3):
            host = self.start()
            first = threading.Event()

            def reader(path, *_):
                first.set()
                time.sleep(0.002)
                return {'item': BatchItem(Path(path), Path(path).stem, 'sms', '1' * 64), 'status': 'waiting', 'result': None}
            with patch.object(ui_bridge, 'prepare_path', side_effect=reader):
                host.op_scan([str(path) for path in files])
                self.assertTrue(first.wait(WAIT))
                time.sleep(0.11)                         # some rows sent, some waiting to be
                host.channel.clear()
                host.op_clear()
                self.joined()
            self.assertEqual(host.items, {})
            self.assertEqual(host.channel.shown, [], 'the window shows no row the converter does not know')
            host.save_queue()
            self.assertEqual(self.saved(), [])

    def test_a_clear_while_a_file_just_read_is_being_added(self):
        host, path = self.start(), self.file('One.sms')
        real, clears = host.restored_rows, []

        def meanwhile(*args):
            clears.append(threading.Thread(target=host.op_clear))
            clears[0].start()
            time.sleep(0.1)
            return real(*args)
        host.restored_rows = meanwhile
        host.op_scan([str(path)])
        self.joined()
        clears[0].join(WAIT)
        self.assertEqual(host.items, {})
        host.save_queue()
        self.assertEqual(self.saved(), [])

    def test_a_clear_while_the_start_still_looks_for_the_files(self):
        self.file('ROMS/Rom.sms')
        host = self.start()
        host.items = {f'r{number}': item for number, item in enumerate(self.items())}
        host.save_queue()
        host = self.start(load_roms_at_start=True)
        real = queue_state.reachable

        def slow(choices):
            host.op_clear()
            return real(choices)
        with patch.object(queue_state, 'reachable', side_effect=slow):
            answer = host.op_start_roms()
        self.assertEqual(answer['paths'], [])
        self.assertLess(answer['epoch'], host.queue_epoch, 'the window drops this answer')
        host.save_queue()
        self.assertEqual(self.saved(), [])

    def test_a_restored_run_cleared_is_gone_in_a_few_writes(self):
        items = self.items(600)
        queue_state.BatchJournal.create(self.datas / 'pending-batches', items, self.root / 'Games').close()
        host = self.start()
        self.assertEqual(len(host.op_restore()['rows']), 600)
        with patch.object(queue_state, 'atomic_json', side_effect=queue_state.atomic_json) as writes:
            host.op_clear()
        self.assertLessEqual(writes.call_count, 2, 'F11: one write per row kept the bridge busy for a minute')
        self.assertEqual(self.runs(), [])
        self.killed(host)
        self.assertEqual(self.opened(self.start()), [])


class LeftRuns(unittest.TestCase):
    """The runs of this window: what a Stop leaves, and what became of it (F10)."""

    def setUp(self):
        running.Line.setUp(self)
        self.folder = self.folder.resolve()
        for module in ('ui_bridge', 'conversion_run'):
            patcher = patch(f'retrorecomp.{module}.data_directory', return_value=self.folder)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.addCleanup(self.close)
        self.runs = self.folder / 'pending-batches'

    def close(self):
        self.bridge.queue_saver.stop()
        if self.bridge.recovered_batch is not None:
            self.bridge.recovered_batch.close()

    def stopped_after_one(self):
        """a and b run, b never starts."""
        def convert(items, output, *, on_event=None, **options):
            first = items[0]
            result = {'rom': str(first.path), 'title': first.title, 'system': 'sms', 'sha256': first.sha256, 'status': 'success',
                      'executable': str(Path(output) / 'a.exe')}
            on_event('result', 0, result)
            return {'requested': len(items), 'games': [result], 'succeeded': 1, 'failed': 0, 'pending': len(items) - 1, 'elapsed_seconds': 0}
        with patch('retrorecomp.conversion_run.convert_batch', convert):
            self.bridge.op_convert(['a', 'b'])
            self.ended()

    def ended(self):
        self.converter.release.set()
        deadline = time.monotonic() + WAIT
        while self.bridge.line is not None and time.monotonic() < deadline:
            time.sleep(0.005)
        self.assertIsNone(self.bridge.line)

    def next_start(self):
        self.close()
        runs = queue_state.recover(self.runs)
        if runs is None:
            return []
        self.addCleanup(runs.close)
        return [item.title for item in runs.pending_items()]

    def test_a_finished_run_leaves_no_file(self):
        self.bridge.op_convert(['a', 'b'])
        self.ended()
        self.assertEqual(list(self.runs.iterdir()), [])

    def test_a_stopped_run_waits_for_the_next_start(self):
        self.stopped_after_one()
        self.assertEqual(self.next_start(), ['b'])

    def test_a_stopped_run_then_converted_does_not_come_back(self):
        self.stopped_after_one()
        self.bridge.op_convert(['b'])
        self.ended()
        self.assertEqual(list(self.runs.iterdir()), [])
        self.assertEqual(self.next_start(), [])

    def test_a_stopped_run_then_cleared_does_not_come_back(self):
        self.stopped_after_one()
        self.bridge.op_clear()
        self.assertEqual(self.next_start(), [])

    def test_a_game_killed_by_stop_now_is_still_to_convert(self):
        def convert(items, output, *, on_event=None, **options):
            results = [{'rom': str(item.path), 'title': item.title, 'system': 'sms', 'sha256': item.sha256, 'status': 'stopped'} for item in items]
            for index, result in enumerate(results):
                on_event('result', index, result)
            return {'requested': len(items), 'games': results, 'succeeded': 0, 'failed': 0, 'pending': len(items), 'elapsed_seconds': 0}
        with patch('retrorecomp.conversion_run.convert_batch', convert):
            self.bridge.op_convert(['a', 'b'])
            self.ended()
        self.assertEqual(self.next_start(), ['a', 'b'])


class Killed(BaseException):
    pass


class Process:
    """A converter that dies just before its n-th change to the disk: from then on it changes nothing, its locks are released."""

    def __init__(self, dies_at):
        self.left, self.dead, self.streams = dies_at, False, []

    def step(self, call):
        def changed(*args, **options):
            if not self.dead:
                self.left -= 1
                self.dead = self.left < 0
            if self.dead:
                raise Killed
            return call(*args, **options)
        return changed

    def run(self, work):
        """True when it died before the end of `work`."""
        lock, unlink = queue_state._lock, Path.unlink

        def locked(path):
            self.streams.append(lock(path))
            return self.streams[-1]
        with patch.object(queue_state, '_lock', self.step(locked)), patch.object(queue_state, 'atomic_json', self.step(queue_state.atomic_json)), \
                patch.object(queue_state.os, 'replace', self.step(os.replace)), \
                patch.object(Path, 'unlink', lambda path, missing_ok=False: self.step(unlink)(path, missing_ok=missing_ok)):
            with suppress(Killed):
                work()
        for stream in self.streams:
            stream.close()
        return self.dead


class KilledRuns(Solid):
    """F10: an unfinished run is never lost, whatever the moment of the kill, and no file outlives a finished one."""

    def setUp(self):
        super().setUp()
        self.folder = self.datas / 'pending-batches'

    def left(self):
        """The rows the next start gives back, and whether it left the folder clean."""
        runs = queue_state.recover(self.folder)
        titles = [item.title for item in runs.pending_items()] if runs is not None else []
        if runs is not None:
            runs.close()
        stems = {name.split('.')[0] for name in self.runs()}
        self.assertEqual(len(self.runs()), 3 * len(stems), f'a definition, its progress and its lock, nothing else: {self.runs()}')
        self.assertEqual(len(stems), 1 if titles else 0)
        return titles

    def every_moment(self, prepare, work, allowed):
        """`work` killed before each of its changes in turn; what comes back is in `allowed(died)`. How many changes it makes."""
        moments = 0
        while True:
            shutil.rmtree(self.folder, ignore_errors=True)
            state, self.ended = prepare(), 0
            died = Process(moments).run(lambda: work(state))
            titles = self.left()
            self.assertIn(titles, allowed(died), f'killed before change {moments}')
            self.assertEqual(self.left(), titles, 'the start after that one gives the same')
            if not died:
                return moments
            moments += 1

    def create(self, items=None):
        return queue_state.BatchJournal.create(self.folder, items or self.items(), self.root / 'Games')

    def test_while_it_is_written(self):
        everything = ['Game 0', 'Game 1', 'Game 2']
        count = self.every_moment(lambda: None, lambda _: self.create(), lambda died: ([], everything) if died else (everything,))
        self.assertGreaterEqual(count, 3)

    def test_while_its_rows_end_one_by_one_and_it_is_deleted(self):
        def work(_):
            journal = self.create()
            for index in range(3):
                self.ended = index + 1                   # written or not yet: the kill falls in between
                journal.result(index, {'status': 'success'})
            journal.finish({'pending': 0})
        left = [['Game 0', 'Game 1', 'Game 2'], ['Game 1', 'Game 2'], ['Game 2'], []]
        count = self.every_moment(lambda: None, work, lambda died: (
            ([],) if not died else ([], left[0]) if not self.ended else (left[self.ended - 1], left[self.ended])))
        self.assertGreaterEqual(count, 9)

    def test_while_the_player_empties_the_list(self):
        def prepare():
            self.create().close()
        given = []

        def work(_):
            runs = queue_state.recover(self.folder)
            self.ended = 1
            runs.discard()

        def allowed(died):
            given.append(self.ended)
            return (['Game 0', 'Game 1', 'Game 2'], []) if died and self.ended else (['Game 0', 'Game 1', 'Game 2'],) if died else ([],)
        self.assertGreaterEqual(self.every_moment(prepare, work, allowed), 4)
        self.assertEqual(given[-1], 1)

    def test_while_the_start_settles_an_older_run(self):
        """Two runs of 1.15.6: the older stopped before Game 1 and Game 2, the newer converted Game 1 and stopped in Game 0."""
        def prepare():
            items = self.items()
            old = self.create(items)
            old.result(0, {'status': 'success'})
            old.close()
            os.utime(old.path, (1, 1))
            new = self.create([items[1]])
            new.result(0, {'status': 'success'})
            new.save(True)
            new.close()

        def work(_):
            runs = queue_state.recover(self.folder)
            runs.close()
        count = self.every_moment(prepare, work, lambda died: (['Game 2'],))
        self.assertGreaterEqual(count, 5)

    def test_a_run_of_another_living_converter_is_left_alone(self):
        other = self.create()
        before = self.runs()
        self.assertIsNone(queue_state.recover(self.folder))
        self.assertEqual(self.runs(), before)
        other.result(0, {'status': 'success'})
        other.close()
        self.assertEqual(self.left(), ['Game 1', 'Game 2'])

    def test_what_1_15_6_left(self):
        """Its files, written as it wrote them: forty finished runs, an unfinished one, one whose progress was not written yet."""
        def written(name, items, done, finished, age):
            definition = {'schema': 1, 'target': target_id(), 'output': str(self.root / 'Games'), 'items': queue_state.BatchJournal.rows(items)}
            path = self.folder / f'{name}.json'
            path.write_text(json.dumps(definition, indent=2), encoding='utf-8')
            os.utime(path, (age, age))
            (self.folder / f'{name}.lock').touch()
            if done is not None:
                (self.folder / f'{name}.progress.json').write_text(json.dumps({'schema': 1, 'finished': finished, 'done': done}, indent=2), encoding='utf-8')
        self.folder.mkdir()
        items = self.items(6)
        for number in range(40):
            written(f'{number:032x}', items[:1], {'0': 'success'}, True, 1000 + number)
        written('a' * 32, items[1:4], {'0': 'success'}, False, 1010)            # Game 1 done; Game 2 and Game 3 left...
        written('b' * 32, items[3:4], {'0': 'success'}, True, 1020)             # ...Game 3 converted since
        written('c' * 32, items[4:6], None, False, 2000)
        host = self.start()
        with patch.object(queue_state, '_run', side_effect=queue_state._run) as read:
            rows = host.op_restore()['rows']
        self.assertEqual([row['title'] for row in rows], ['Game 4', 'Game 5', 'Game 2'], 'the newest run first')
        self.assertLess(read.call_count, 40, 'a finished run older than every unfinished one is deleted without being read')
        self.assertEqual(len({name.split('.')[0] for name in self.runs()}), 2)

    def test_a_run_that_cannot_be_read_is_kept_under_another_name_and_said(self):
        self.create().close()
        definition = next(path for path in self.folder.glob('*.json') if 'progress' not in path.name)
        definition.write_text('{broken', encoding='utf-8')
        host = self.start()
        self.assertEqual(host.op_restore()['rows'], [])
        kept = [name for name in self.runs()]
        self.assertEqual([name.endswith('.unread') for name in kept], [True])
        self.assertIn(kept[0], host.channel.lines()[0])
        self.assertEqual(self.start().op_restore()['rows'], [])
        self.assertEqual(self.runs(), kept, 'kept, and said once')


class GamesFolder(Solid):
    """A run restored never changes the games folder of the preferences: another folder there was chosen since the run."""

    def restored(self, folder, **saved):
        queue_state.BatchJournal.create(self.datas / 'pending-batches', self.items(), folder).close()
        host = self.start(**saved)
        host.op_restore()
        return {key: host.saved.get(key) for key in ('output', 'custom_output')}

    def test_the_default_folder_stays_the_default(self):
        from retrorecomp.paths import preferred_games_root
        default = preferred_games_root({})[0]
        self.assertEqual(self.restored(default, output='', custom_output=False), {'output': '', 'custom_output': False})

    def test_a_folder_chosen_since_the_run_stays(self):
        from retrorecomp.paths import preferred_games_root
        default, mine = preferred_games_root({})[0], {'output': str(self.root / 'Mine'), 'custom_output': True}
        self.assertEqual(self.restored(default, **mine), mine)
        self.assertEqual(self.restored(self.root / 'Before', **mine), mine)

    def test_the_default_folder_chosen_since_the_run_stays(self):
        self.assertEqual(self.restored(self.root / 'Mine', output='', custom_output=False), {'output': '', 'custom_output': False})


class SavedFile(Solid):
    """F4, F5: what is written is what is read, off the requests' thread, and never in silence."""

    def test_30000_rows_come_back(self):
        items = [BatchItem(Path(rf'\\nas\share\roms\WHDLoad\Authored game number {number:05d} (Europe) (Disk 1 of 2).lha' if os.name == 'nt'
                                else f'/nas/share/roms/WHDLoad/Authored game number {number:05d} (Europe) (Disk 1 of 2).lha'),
                           f'Authored game number {number:05d}', 'amiga', f'{number:064x}') for number in range(30000)]
        for item in items:
            item.file_stat = (880000, 1700000000000000000)
        path = self.datas / 'settings' / queue_state.QUEUE_FILE
        self.assertTrue(queue_state.save_queue(path, [queue_state.queue_row(item) for item in items]))
        self.assertEqual(len(queue_state.saved_queue(path)), 30000)

    def test_a_queue_longer_than_the_file_holds_says_so_once(self):
        host = self.start()
        host.items = {f'r{number}': item for number, item in enumerate(self.items())}
        with patch.object(queue_state, 'MAX_QUEUE_ROWS', 2):
            host.save_queue()
            host.save_queue()
        self.assertEqual(len(self.saved()), 2)
        self.assertEqual(host.channel.lines(), ['Only the first 2 games of the queue are kept for the next start.'])

    def test_a_damaged_queue_is_kept_under_another_name_and_said(self):
        for text in ('{"schema": 2, "rows": [', '{"schema": 9, "rows": []}'):
            (self.datas / 'settings' / queue_state.QUEUE_FILE).write_text(text, encoding='utf-8')
            host = self.start()
            self.assertEqual(self.opened(host), [])
            host.items = {'r0': self.items()[0]}
            host.close()
            kept = list((self.datas / 'settings').glob('*.unread'))
            self.assertEqual([path.read_text(encoding='utf-8') for path in kept], [text])
            self.assertIn(kept[0].name, host.channel.lines()[0])
            kept[0].unlink()

    def test_a_queue_that_cannot_be_read_now_is_not_written_over(self):
        host = self.start()
        host.items = {'r0': self.items()[0]}
        host.save_queue()
        before = (self.datas / 'settings' / queue_state.QUEUE_FILE).read_bytes()
        host = self.start()
        with patch.object(queue_state, 'read_queue', side_effect=PermissionError('locked by an antivirus')):
            self.assertEqual(self.opened(host), [])
            host.items = {'r0': self.items()[1]}
            host.save_queue()
        self.assertEqual((self.datas / 'settings' / queue_state.QUEUE_FILE).read_bytes(), before)
        self.assertEqual(len(host.channel.lines()), 1)
        host.save_queue()                                # readable again: its rows join those of now
        self.assertEqual([Path(row['path']).name for row in self.saved()], ['Game 1.sms', 'Game 0.sms'])

    def test_rows_that_cannot_be_understood_are_counted(self):
        good = {'path': str(self.file('One.sms')), 'variant': '', 'system': '', 'video': None, 'cover': None}
        (self.datas / 'settings' / queue_state.QUEUE_FILE).write_text(json.dumps({'schema': 2, 'app': '1.15.6', 'rows': [good, {'path': 'One.sms'}, 7]}),
                                                         encoding='utf-8')
        host = self.start()
        self.assertEqual([item.title for item in self.opened(host)], ['One'])
        self.assertEqual(sorted(timeless(host.channel.lines())), ['2 rows of the saved queue could not be read and were left out.',
                                                                  'Conversion list: 1 file looked at, 1 game added (time).'])

    def test_a_window_closed_before_its_start_ended_leaves_the_queue_as_it_was(self):
        """A second window is sent back to the first and closes at once: it wrote an empty queue over the saved one."""
        host = self.start()
        host.items = {'r0': self.items()[0]}
        host.save_queue()
        before = (self.datas / 'settings' / queue_state.QUEUE_FILE).read_bytes()
        self.start().close()
        self.assertEqual((self.datas / 'settings' / queue_state.QUEUE_FILE).read_bytes(), before)
        host = self.start()                              # closed while a file dropped at once is all it has
        host.items = {'r0': self.items()[1]}
        host.close()
        self.assertEqual(len(self.saved()), 2)

    def test_small_changes_are_written_together_and_never_by_the_request(self):
        host = self.start()
        host.items = {f'r{number}': item for number, item in enumerate(self.items(50))}
        writers = []
        real = queue_state.save_queue

        def write(path, rows):
            writers.append(threading.current_thread())
            return real(path, rows)
        with patch.object(queue_state, 'save_queue', side_effect=write):
            for key in list(host.items):
                host.op_set_video(key, 'pal')
            self.assertEqual(writers, [])
            self.joined('retro-recomp-queue')
            self.assertEqual(len(writers), 1)
            self.assertIsNot(writers[0], threading.current_thread())
            self.assertEqual({row['video'] for row in self.saved()}, {'pal'})
            host.op_set_video('r0', None)
            host.close()                                 # always before closing
        self.assertEqual([row['video'] for row in self.saved()][:2], [None, 'pal'])

    def test_a_row_read_again_survives_a_window_closed_meanwhile(self):
        path, cover = self.file('One.sms'), self.file('one.png')
        host = self.start()
        host.items = {'r0': BatchItem(path, 'One', 'sms', '1' * 64, standard_override='pal', cover=cover)}
        host.op_remove(['r0'], reload=True)              # another console was chosen; the scan that reads the file again has not begun
        host.close()
        self.assertEqual([(row['path'], row['video'], row['cover']) for row in self.saved()], [(str(path), 'pal', str(cover))])
        self.assertEqual([(item.title, item.standard_override, item.cover) for item in self.opened(self.start())], [('One', 'pal', cover)])


class Restored(Solid):
    """F2, F12: what the start reads again, what it says and what it does not."""

    def left_by(self, version, paths):
        """The queue these files gave, as 1.15.6 wrote it."""
        host = self.start()
        host.op_scan([str(path) for path in paths])
        self.joined()
        rows = [queue_state.queue_row(item) for item in host.items.values()]
        for row in rows:
            if row.get('ident', {}).get('error'):
                del row['ident'], row['file']
            for name in ('error', 'refusal', 'unknown', 'skipped'):
                row.get('ident', {}).pop(name, None)
        (self.datas / 'settings' / queue_state.QUEUE_FILE).write_text(json.dumps({'schema': 2, 'app': version, 'rows': rows}, indent=2), encoding='utf-8')

    def read_at_start(self, host):
        with patch.object(ui_bridge, 'prepare_path', side_effect=ui_bridge.prepare_path) as read:
            rows = self.opened(host)
        return rows, [call.args[0].name for call in read.call_args_list]

    def test_the_readings_of_1_15_6_are_kept_and_those_of_another_revision_are_not(self):
        paths = [self.file(f'Game {number}.sms') for number in range(5)]
        self.left_by('1.15.6', paths)
        host = self.start()
        with patch('retrorecomp.__version__', '1.20.0'):
            rows, read = self.read_at_start(host)
            self.assertEqual((len(rows), read), (5, []))
            host.close()
        with patch('retrorecomp.__version__', '1.16.0'):
            self.assertEqual(self.read_at_start(self.start())[1], [], 'and across the next update')
        with patch.object(queue_state, 'READING_REVISION', queue_state.READING_REVISION + 1):
            rows, read = self.read_at_start(self.start())
            self.assertEqual((len(rows), len(read)), (5, 5))

    def test_a_revision_that_touches_a_few_kinds_of_file_reads_only_those_again(self):
        # 1.20.0 recognises a ColecoVision `.bin` or `.rom` anywhere: the same files of a 1.15.6 queue, and no other, are read again.
        self.left_by('1.15.6', [self.file(name) for name in ('One.sms', 'Two.BIN', 'Three.rom', 'Four.gg')])
        rows, read = self.read_at_start(self.start())
        self.assertEqual((len(rows), sorted(read)), (4, ['Three.rom', 'Two.BIN']))

    def test_a_file_that_is_no_game_is_not_read_again_and_one_in_error_is(self):
        unknown, archive = self.file('notes.bin', b'nothing' * 200), self.file('Games.7z', b'7z')
        broken = self.file('Broken.zip', b'PK no zip')
        host = self.start()
        host.op_scan([str(path) for path in (unknown, archive, broken)])
        self.joined()
        before = [(item.title, item.error, item.refusal, item.unknown) for item in host.items.values()]
        self.assertEqual([bool(error) for _, error, _, _ in before], [True] * 3)
        host.close()
        host = self.start()
        rows, read = self.read_at_start(host)
        self.assertEqual([(item.title, item.error, item.refusal, item.unknown) for item in rows], before)
        self.assertEqual(read, ['Broken.zip'], 'why it failed may not be in the file')
        sent = [row for event in host.channel.events('rows') for row in event['rows']]
        self.assertEqual([row['status'] for row in sent], ['unrecognized', 'unrecognized', 'invalid'])
        unknown.write_bytes(self.sms('now a game'))
        self.assertIn('notes.bin', self.read_at_start(self.start())[1], 'a changed file is read')

    def test_the_figures_come_from_the_first_file_on(self):
        self.left_by('1.15.4', [self.file('One.sms'), self.file('Two.sms')])
        host = self.start()
        self.opened(host)
        figures = [(event['done'], event['total']) for event in host.channel.events('scan_progress')]
        self.assertEqual(figures, [(0, 2), (1, 2), (2, 2)])

    def test_a_drive_that_does_not_answer_keeps_its_rows_and_is_counted_once(self):
        here, away = self.file('One.sms'), self.file('nas/Two.sms')
        self.left_by('1.15.6', [here, away, self.file('nas/Three.sms')])
        (self.root / 'nas').rename(self.root / 'offline')
        host = self.start()
        self.assertEqual([item.title for item in self.opened(host)], ['One'])
        host.close()
        self.assertEqual(len(self.saved()), 3)
        lines = [line for line in host.channel.lines() if not line.startswith('Conversion list: ')]
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith('2 games of the queue are not shown'), lines)
        here.unlink()
        host = self.start()
        self.assertEqual(self.opened(host), [])
        self.assertEqual(len(host.channel.lines()), 1, 'nothing to read: said all the same')
        (self.root / 'offline').rename(self.root / 'nas')
        self.assertEqual(sorted(item.title for item in self.opened(self.start())), ['Three', 'Two'])

    def test_a_dead_share_is_asked_once(self):
        # (the drive's own name is the only thing a path says of it; on Linux every path hangs from one root)
        gone = [{'path': rf'\\nas\share\Game {number}.sms' if os.name == 'nt' else f'/gone/Game {number}.sms', 'variant': ''} for number in range(50)]
        asked = []
        with patch.object(queue_state.os, 'stat', side_effect=lambda path: asked.append(path) or (_ for _ in ()).throw(OSError())), \
                patch.object(queue_state.os.path, 'isdir', return_value=False):
            self.assertEqual(queue_state.reachable(queue_state.by_file(gone)), ({}, []))
        self.assertEqual(len(asked), 1)

    def test_a_drive_lost_while_its_file_is_read_again_costs_no_row(self):
        path = self.file('nas/Two.sms')
        self.left_by('1.15.4', [path])
        host = self.start()
        real = ui_bridge.prepare_path

        def reader(path, *rest):
            if (self.root / 'nas').is_dir():
                (self.root / 'nas').rename(self.root / 'offline')
            return real(path, *rest)
        with patch.object(ui_bridge, 'prepare_path', side_effect=reader):
            self.assertEqual(self.opened(host), [])
        host.close()
        self.assertEqual([Path(row['path']).name for row in self.saved()], ['Two.sms'])
        self.assertTrue(host.channel.lines()[-1].startswith('1 games of the queue are not shown'), host.channel.lines())


class RomsFolder(Solid):
    """F6, F7, F8: the ROMS folder at start."""

    def fill(self):
        self.file('ROMS/sub/One.sms')
        self.file('ROMS/Two.sms')
        self.file('ROMS/Pack.7z', b'7z')
        self.file('ROMS/disc/Track.bin', b'\0' * 2352)
        self.file('ROMS/disc/Disc.cue', b'FILE "Track.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n')
        self.file('ROMS/Adventure/GAME.000', b'data')
        self.file('ROMS/Adventure/voices.bin', b'data')

    def rows(self, paths=None):
        """(the rows, the lines) of the folder dropped, or of the start."""
        adventure = self.root / 'ROMS' / 'Adventure'
        real = ui_bridge.prepare_path

        def reader(path, *rest):
            if Path(path) != adventure:
                return real(path, *rest)
            return {'item': BatchItem(adventure, 'Adventure', 'scummvm', 'a' * 64), 'status': 'waiting', 'result': None}
        with patch('retrorecomp.systems.registry.discover_folders', lambda folder, *_: [adventure] if adventure.is_dir() else []), \
                patch('retrorecomp.systems.scummvm.ScummvmProfile.look_ahead', lambda *_: None), \
                patch('retrorecomp.systems.scummvm.ScummvmProfile.claims_image', lambda *_: None), \
                patch.object(ui_bridge, 'prepare_path', side_effect=reader):
            host = self.start(load_roms_at_start=True)
            if paths is None:
                self.opened(host)
            else:
                host.op_scan(paths)
                self.joined()
        return sorted((str(item.path), item.title, item.system) for item in host.items.values()), host.channel.lines()

    def test_the_start_gives_the_rows_of_a_drop(self):
        self.fill()
        dropped, lines = self.rows([str(self.root / 'ROMS')])
        self.assertEqual([Path(path).name for path, _, _ in dropped], ['Adventure', 'One.sms', 'Two.sms', 'Disc.cue'][:1] + ['Two.sms', 'Disc.cue', 'One.sms'])
        self.assertTrue(lines, 'the files of a format no machine reads are said')
        again, said = self.rows()
        self.assertEqual((again, timeless(said)), (dropped, timeless(lines)))
        self.assertEqual(timeless(said)[-1], 'Conversion list: 4 files looked at, 4 games added (time).')

    def test_an_empty_folder_says_nothing_at_start(self):
        self.assertEqual(self.rows(), ([], []))

    def test_the_request_does_not_wait_for_the_walk(self):
        self.fill()
        host = self.start(load_roms_at_start=True)
        self.assertIs(host.handle({'id': 4, 'op': 'start_roms'}), ui_bridge.LATER)
        self.joined('retro-recomp-start_roms')
        self.assertEqual(host.channel.answers[4]['paths'], [str(self.root / 'ROMS')])

    def test_converted_games_stay_out_whatever_path_leads_to_the_folder(self):
        self.fill()
        elsewhere = os.path.normcase(str(Path('//nas/share/roms' if os.name == 'nt' else '/nas/share/roms')))
        real = os.path.realpath
        through = lambda path, **options: str(path).replace(str(self.root / 'ROMS'), elsewhere) if 'ROMS' in str(path) else real(path, **options)
        source = os.path.join(elsewhere, 'sub', 'One.sms')
        with patch.object(ui_bridge.Bridge, 'converted_sources', return_value={os.path.normcase(source)}), patch.object(ui_bridge.os.path, 'realpath', through):
            rows, lines = self.rows()
        self.assertNotIn('One', [title for _, title, _ in rows])
        self.assertIn('1 games in ROMS already converted, not queued', lines)

    def test_a_game_of_the_saved_queue_and_of_the_folder_is_one_row(self):
        self.fill()
        host = self.start()
        host.op_scan([str(self.root / 'ROMS' / 'Two.sms')])
        self.joined()
        host.close()
        rows, _ = self.rows()
        self.assertEqual(sum(Path(path).name == 'Two.sms' for path, _, _ in rows), 1)


if __name__ == '__main__':
    unittest.main()
