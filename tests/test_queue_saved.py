"""The queue as the player left it comes back at the next start (F-V12, 17 December 2026: « Load the ROMS folder at start »
off, the queue was empty after a restart, though the option's tip says it stays as it was left). In scratch folders only: the
rows' files are read again by a stand-in, nothing is identified or converted."""
from __future__ import annotations

import tempfile
import threading
import time
import unittest
from pathlib import Path
from threading import Lock
from types import SimpleNamespace
from unittest.mock import patch

from retrorecomp import queue_state, ui_bridge
from retrorecomp.batch import BatchItem
from tests.bridge_host import bridge

WAIT = 30


class SavedQueue(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        for target, value in (('data_directory', self.root / 'datas'), ('ROOT', self.root)):
            patcher = patch.object(ui_bridge, target, **({'return_value': value} if target == 'data_directory' else {'new': value}))
            patcher.start()
            self.addCleanup(patcher.stop)
        (self.root / 'ROMS').mkdir()
        self.one, self.archive = self.root / 'One.sms', self.root / 'Two games.lha'
        for path in (self.one, self.archive):
            path.write_bytes(b'\0' * 16)
        self.cover = self.root / 'one.png'
        self.cover.write_bytes(b'png')

    def host(self, **saved):
        return bridge(items={}, results={}, next_key=0, recovered_batch=None, reload_covers={}, restore_choices={},
                      scan_cancel=threading.Event(), converting=False, saved=saved,
                      compiled_inventory=SimpleNamespace(games={}, lock=Lock()))

    def items(self):
        return [BatchItem(self.one, 'One', 'sms', '1' * 64, cover=self.cover, standard_override='pal', selected_system='sms'),
                BatchItem(self.archive, 'First', 'amiga', '2' * 64, variant='a/First.slave'),
                BatchItem(self.archive, 'Second', 'amiga', '3' * 64, variant='a/Second.slave')]

    def closed_with(self, items):
        host = self.host()
        host.items = {f'r{number}': item for number, item in enumerate(items)}
        with patch.object(host, 'resume'), patch.object(host, 'online_close'), patch.object(host, 'front_end_close'), \
                patch.object(host, 'multiplayer_stop'), patch.object(host, 'extras_close'):
            host.lookup_cancel, host.cover_retry, host.line = threading.Event(), None, None
            host.close()

    def rescan(self, host, paths, mode='auto'):
        """The window's scan of the start's paths, each file read again by a stand-in that gives it its games anew."""
        seen = []

        def prepare(path, mode, *_):
            seen.append((Path(path).name, mode))
            games = [BatchItem(item.path, item.title, item.system, item.sha256, variant=item.variant)
                     for item in self.items() if item.path == Path(path)]
            return {'item': games[0], 'status': 'waiting', 'result': None,
                    'rows': [{'item': game, 'status': 'waiting', 'result': None} for game in games]}
        with patch.object(ui_bridge, 'prepare_path', side_effect=prepare), \
                patch.object(ui_bridge, 'prepared_rows', side_effect=lambda prepared: prepared['rows']), \
                patch.object(ui_bridge, 'expand_paths', side_effect=lambda paths, *_: (list(paths), [])):
            host.op_scan(paths, mode)
            for thread in threading.enumerate():
                if thread.name == 'retro-recomp-scan':
                    thread.join(WAIT)
        return seen

    def test_the_queue_left_comes_back_with_its_choices_when_the_folder_option_is_off(self):
        self.closed_with(self.items())
        self.assertEqual(len(queue_state.saved_queue(self.root / 'datas' / queue_state.QUEUE_FILE)), 3)
        host = self.host(load_roms_at_start=False)
        paths = host.op_start_roms()['paths']
        self.assertEqual(paths, [str(self.one), str(self.archive)], 'each file once')
        seen = self.rescan(host, paths)
        self.assertEqual(dict(seen), {'One.sms': 'sms', 'Two games.lha': 'auto'}, 'the console each row had')
        rows = [(item.title, item.variant, item.standard_override, item.cover) for item in host.items.values()]
        self.assertEqual(rows, [('One', '', 'pal', self.cover), ('First', 'a/First.slave', None, None),
                                ('Second', 'a/Second.slave', None, None)])
        self.assertEqual(host.restore_choices, {})

    def saved(self):
        return queue_state.saved_queue(self.root / 'datas' / queue_state.QUEUE_FILE)

    def test_a_game_removed_from_a_file_of_several_stays_out_and_an_offline_file_keeps_its_rows(self):
        items = self.items()
        self.closed_with([items[0], items[2]])
        moved = self.one.rename(self.root / 'away.sms')          # its NAS is offline at this start
        host = self.host(load_roms_at_start=False)
        paths = host.op_start_roms()['paths']
        self.assertEqual(paths, [str(self.archive)])
        self.rescan(host, paths)
        self.assertEqual([item.title for item in host.items.values()], ['Second'])
        self.assertEqual([(row['path'], row['video']) for row in self.saved()],
                         [(str(self.archive), None), (str(self.one), 'pal')], 'the offline row waits in the saved queue')
        moved.rename(self.one)                                   # back at the next start
        host = self.host(load_roms_at_start=False)
        self.rescan(host, host.op_start_roms()['paths'])
        self.assertEqual(sorted((item.title, item.standard_override) for item in host.items.values()),
                         [('One', 'pal'), ('Second', None)])

    def test_a_row_removed_after_it_came_back_is_never_written_back(self):
        self.closed_with(self.items())
        host = self.host(load_roms_at_start=False)
        paths = host.op_start_roms()['paths']
        self.rescan(host, paths[:1])                             # the start's scan stopped after the first file
        first = next(key for key, item in host.items.items() if item.path == self.one)
        host.op_remove([first])
        self.assertEqual([row['variant'] for row in self.saved()], ['a/First.slave', 'a/Second.slave'],
                         'the file not read back yet waits, the removed row is gone')
        self.rescan(host, paths[1:])
        second = next(key for key, item in host.items.items() if item.variant == 'a/Second.slave')
        host.op_remove([second])
        self.assertEqual([row['variant'] for row in self.saved()], ['a/First.slave'])

    def test_a_file_saved_as_one_game_that_now_holds_several_gives_them_all(self):
        self.closed_with([BatchItem(self.archive, 'Two games', 'amiga', '9' * 64, cover=self.cover)])
        host = self.host(load_roms_at_start=False)
        self.rescan(host, host.op_start_roms()['paths'])
        self.assertEqual([(item.variant, item.cover) for item in host.items.values()],
                         [('a/First.slave', self.cover), ('a/Second.slave', self.cover)])
        self.assertEqual(host.restore_choices, {})

    def test_an_older_picture_of_the_queue_never_lands_after_a_newer_one(self):
        host = self.host()
        items = self.items()
        host.items = {'r0': items[0], 'r1': items[1]}
        real, first = queue_state.save_queue, threading.Event()

        def slow(path, rows):
            if not first.is_set():
                first.set()
                time.sleep(0.3)                                  # the worker's save, still writing
            return real(path, rows)
        with patch.object(queue_state, 'save_queue', side_effect=slow):
            worker = threading.Thread(target=host.save_queue)
            worker.start()
            first.wait(WAIT)
            host.op_remove(['r1'])                               # the window's request, meanwhile
            worker.join(WAIT)
        self.assertEqual([row['variant'] for row in self.saved()], [''])

    def test_with_the_folder_option_on_the_queue_and_the_roms_folder_merge_without_duplicates(self):
        self.closed_with(self.items()[:1])
        extra = self.root / 'ROMS' / 'Extra.sms'
        extra.write_bytes(b'\0')
        host = self.host()
        with patch('retrorecomp.systems.discover_roms', return_value=[self.one, extra]):
            self.assertEqual(host.op_start_roms()['paths'], [str(self.one), str(extra)])

    def test_a_run_restored_keeps_its_rows_and_the_rest_of_the_queue_comes_back_without_the_folder(self):
        items = self.items()
        self.closed_with(items)
        host = self.host()
        host.items = {'r0': items[0]}
        host.recovered_batch = object()            # the journal brought the first row back
        with patch('retrorecomp.systems.discover_roms', side_effect=AssertionError('no ROMS folder after a run restored')):
            self.assertEqual(host.op_start_roms()['paths'], [str(self.archive)])

    def test_a_window_closed_during_the_restore_keeps_the_rows_not_read_back_yet(self):
        self.closed_with(self.items())
        host = self.host(load_roms_at_start=False)
        host.op_start_roms()
        host.items = {'r0': self.items()[0]}
        host.save_queue()
        self.assertEqual(len(queue_state.saved_queue(self.root / 'datas' / queue_state.QUEUE_FILE)), 3)

    def test_removing_a_row_or_changing_its_choices_is_kept(self):
        host = self.host()
        items = self.items()
        host.items = {f'r{number}': item for number, item in enumerate(items)}
        host.op_remove(['r1'])
        saved = queue_state.saved_queue(self.root / 'datas' / queue_state.QUEUE_FILE)
        self.assertEqual([row['variant'] for row in saved], ['', 'a/Second.slave'])
        host.op_set_cover('r0', None)
        self.assertIsNone(queue_state.saved_queue(self.root / 'datas' / queue_state.QUEUE_FILE)[0]['cover'])
        host.op_remove(['r0'], reload=True)            # read again at once: saved when the reload's scan ends
        self.assertEqual(len(queue_state.saved_queue(self.root / 'datas' / queue_state.QUEUE_FILE)), 2)

    def test_a_damaged_or_foreign_file_is_an_empty_queue(self):
        path = self.root / 'datas' / queue_state.QUEUE_FILE
        path.parent.mkdir(parents=True)
        for text in ('{', '[]', '{"schema": 2, "rows": []}', '{"schema": 1, "rows": [{"path": "relative.sms"}]}'):
            path.write_text(text, encoding='utf-8')
            self.assertEqual(queue_state.saved_queue(path), [])


if __name__ == '__main__':
    unittest.main()
