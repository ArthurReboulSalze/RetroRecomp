"""The queue as the player left it comes back at the next start (F-V12, 17 December 2026: « Load the ROMS folder at start »
off, the queue was empty after a restart, though the option's tip says it stays as it was left). In scratch folders only: the
rows' files are read again by a stand-in, nothing is identified or converted."""
from __future__ import annotations

import json
import os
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
        self.assertEqual(len(queue_state.saved_queue(self.root / 'datas/settings' / queue_state.QUEUE_FILE)), 3)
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
        return queue_state.saved_queue(self.root / 'datas/settings' / queue_state.QUEUE_FILE)

    def test_discs_saved_beside_their_players_playlist_leave_the_saved_queue(self):
        """Review F1 (21 December 2026): a 1.15.6 queue held a player's own M3U and its discs as rows; the M3U keeps them now, so their
        rows must leave the saved queue, never wait there « out of reach » for ever."""
        from tests.test_psx_disc_sets import write_disc
        discs = [write_disc(self.root, f'Quest (Europe) (Disc {number})', number) for number in (1, 2)]
        own = self.root / 'Quest (Europe).m3u'
        own.write_text(''.join(f'{disc.name}\n' for disc in discs), encoding='utf-8')
        self.closed_with([BatchItem(own, 'Quest', 'psx', '6' * 64), BatchItem(discs[0], 'Quest', 'psx', '4' * 64),
                          BatchItem(discs[1], 'Quest', 'psx', '5' * 64), self.items()[0]])
        host = self.host(load_roms_at_start=False)
        with patch('retrorecomp.psx.converter_available', return_value=True):
            paths = host.op_start_roms()['paths']
        self.assertEqual(sorted(Path(path).name for path in paths), sorted([own.name, self.one.name]))
        self.assertFalse([place for place in host.restore_choices if place.endswith('.cue')])

    def test_a_restore_cleared_meanwhile_is_left_alone(self):
        """Review F5: a « Clear list » between the reachable files and the regrouping: nothing is written into the saved choices."""
        host = self.host(load_roms_at_start=False)
        host.restore_choices, host.queue_epoch = {}, 2
        from tests.test_psx_disc_sets import write_disc
        discs = [str(write_disc(self.root, f'Quest (Europe) (Disc {number})', number)) for number in (1, 2)]
        with patch('retrorecomp.psx.converter_available', return_value=True):
            self.assertEqual(host.regrouped(discs, {}, epoch=1), discs)
        self.assertEqual(host.restore_choices, {})

    def test_the_discs_of_one_game_saved_as_two_rows_come_back_as_one(self):
        """A queue of 1.15.6 kept a PlayStation game's discs as two rows: it comes back as their playlist, with the first disc's
        choices, and the two rows leave the saved queue."""
        from tests.test_psx_disc_sets import write_disc
        discs = [write_disc(self.root, f'Quest (Europe) (Disc {number})', number) for number in (1, 2)]
        self.closed_with([BatchItem(discs[0], 'Quest', 'psx', '4' * 64, cover=self.cover, standard_override='pal'),
                          BatchItem(discs[1], 'Quest', 'psx', '5' * 64), self.items()[0]])
        host = self.host(load_roms_at_start=False)
        with patch('retrorecomp.psx.converter_available', return_value=True):
            paths = host.op_start_roms()['paths']
        self.assertEqual(len(paths), 2)
        playlist = next(Path(path) for path in paths if path.endswith('.m3u'))
        self.assertIn(str(self.one), paths)
        choice = host.restore_choices[os.path.normcase(str(playlist))]['']
        self.assertEqual((choice['system'], choice['video'], choice['cover']), ('', 'pal', str(self.cover)))      # the console chosen: Automatic
        self.assertFalse([place for place in host.restore_choices if place.endswith('.cue')])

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
        paths = host.op_start_roms()['paths']
        self.assertEqual(paths, [str(self.one), str(self.root / 'ROMS')], 'the scan walks the folder')
        with patch.object(ui_bridge, 'prepare_path', side_effect=lambda path, *_: {
                'item': BatchItem(Path(path), Path(path).stem, 'sms', '1' * 64), 'status': 'waiting', 'result': None}):
            host.op_scan(paths)
            for thread in threading.enumerate():
                if thread.name == 'retro-recomp-scan':
                    thread.join(WAIT)
        self.assertEqual([item.title for item in host.items.values()], ['One', 'Extra'])

    def test_a_run_restored_keeps_its_rows_and_the_rest_of_the_queue_comes_back_without_the_folder(self):
        items = self.items()
        self.closed_with(items)
        host = self.host()
        host.items = {'r0': items[0]}
        host.recovered_batch = object()            # the journal brought the first row back
        self.assertEqual(host.op_start_roms()['paths'], [str(self.archive)], 'no ROMS folder after a run restored')

    def test_a_window_closed_during_the_restore_keeps_the_rows_not_read_back_yet(self):
        self.closed_with(self.items())
        host = self.host(load_roms_at_start=False)
        host.op_start_roms()
        host.items = {'r0': self.items()[0]}
        host.save_queue()
        self.assertEqual(len(queue_state.saved_queue(self.root / 'datas/settings' / queue_state.QUEUE_FILE)), 3)

    def test_removing_a_row_or_changing_its_choices_is_kept(self):
        host = self.host()
        items = self.items()
        host.items = {f'r{number}': item for number, item in enumerate(items)}
        host.op_remove(['r1'])
        saved = queue_state.saved_queue(self.root / 'datas/settings' / queue_state.QUEUE_FILE)
        self.assertEqual([row['variant'] for row in saved], ['', 'a/Second.slave'])
        host.op_set_cover('r0', None)
        self.assertIsNone(queue_state.saved_queue(self.root / 'datas/settings' / queue_state.QUEUE_FILE)[0]['cover'])
        host.op_remove(['r0'], reload=True)            # read again at once: saved when the reload's scan ends
        self.assertEqual(len(queue_state.saved_queue(self.root / 'datas/settings' / queue_state.QUEUE_FILE)), 2)

    def test_a_damaged_or_foreign_file_is_an_empty_queue(self):
        path = self.root / 'datas/settings' / queue_state.QUEUE_FILE
        path.parent.mkdir(parents=True)
        for text in ('{', '[]', '{"schema": 3, "rows": [{"path": "/x"}]}', '{"schema": 1, "rows": [{"path": "relative.sms"}]}'):
            path.write_text(text, encoding='utf-8')
            self.assertEqual(queue_state.saved_queue(path), [])


class FastRestore(SavedQueue):
    """1.15.5: the saved queue keeps what each file's reading found (schema 2); an unchanged file is restored without being read,
    « Clear list » works during a scan, an unfinished scan keeps its unread files, and the option can switch the restore off."""
    COUNT = 5000

    def many(self, count):
        folder = self.root / 'many'
        folder.mkdir(exist_ok=True)
        items = []
        for number in range(count):
            path = folder / f'game{number:05d}.lha'
            path.write_bytes(b'x' * 8)
            item = BatchItem(path, f'Game {number}', 'amiga', f'{number:064x}', size=8, title_checked=True)
            item.file_stat = (os.stat(path).st_size, os.stat(path).st_mtime_ns)
            items.append(item)
        return items

    def start(self, **saved):
        host = self.host(load_roms_at_start=False, output=str(self.root / 'out'), **saved)
        return host, host.op_start_roms()['paths']

    def scan_real(self, host, paths, reader=None):
        """The start's scan with the real restore and a reader that fails the test when a file is read (or is `reader`)."""
        def refuse(path, *_):
            raise AssertionError(f'{path} was read')
        with patch.object(ui_bridge, 'prepare_path', side_effect=reader or refuse) as read, \
                patch.object(ui_bridge, 'expand_paths', side_effect=lambda paths, *_: (list(paths), [])):
            host.op_scan(paths)
            for thread in threading.enumerate():
                if thread.name == 'retro-recomp-scan':
                    thread.join(WAIT * 4)
        return read

    def test_5000_rows_come_back_without_reading_a_file(self):
        items = self.many(self.COUNT)
        host = self.host()
        host.items = {f'r{number}': item for number, item in enumerate(items)}
        host.save_queue()
        saved = self.saved()
        self.assertEqual(len(saved), self.COUNT)
        self.assertTrue(all('ident' in row and 'file' in row for row in saved))
        host, paths = self.start()
        self.assertEqual(len(paths), self.COUNT)
        read = self.scan_real(host, paths)
        read.assert_not_called()
        self.assertEqual(len(host.items), self.COUNT, 'the rows saved are the rows restored')
        self.assertEqual(sorted(item.sha256 for item in host.items.values()), sorted(item.sha256 for item in items))
        first = next(item for item in host.items.values() if item.title == 'Game 7')
        self.assertEqual((first.system, first.size, first.path), ('amiga', 8, items[7].path))
        self.assertEqual(len(self.saved()), self.COUNT, 'saved again at the end of the scan, with its readings')
        self.assertTrue(all('ident' in row for row in self.saved()))

    def test_a_changed_file_is_read_again_and_the_others_are_not(self):
        items = self.many(3)
        host = self.host()
        host.items = {f'r{number}': item for number, item in enumerate(items)}
        host.save_queue()
        items[1].path.write_bytes(b'longer than before')
        host, paths = self.start()
        names = []

        def reader(path, mode, *_):
            names.append(Path(path).name)
            return {'item': BatchItem(Path(path), 'Again', 'amiga', 'f' * 64), 'status': 'waiting', 'result': None}
        self.scan_real(host, paths, reader)
        self.assertEqual(names, ['game00001.lha'])
        self.assertEqual(sorted(item.title for item in host.items.values()), ['Again', 'Game 0', 'Game 2'])

    def test_a_game_of_a_file_of_several_comes_back_with_its_choices_from_the_cache(self):
        games = [BatchItem(self.archive, 'First', 'amiga', '2' * 64, variant='a/First.slave', title_checked=True),
                 BatchItem(self.archive, 'Second', 'amiga', '3' * 64, variant='a/Second.slave', cover=self.cover)]
        for game in games:
            game.file_stat = (os.stat(self.archive).st_size, os.stat(self.archive).st_mtime_ns)
        self.closed_with(games)
        host, paths = self.start()
        self.scan_real(host, paths).assert_not_called()
        self.assertEqual([(item.variant, item.cover) for item in host.items.values()],
                         [('a/First.slave', None), ('a/Second.slave', self.cover)])

    def test_a_scan_closed_in_mid_way_keeps_the_files_it_had_not_read(self):
        files = self.many(3)
        paths = [item.path for item in files]
        release, second = threading.Event(), threading.Event()

        def reader(path, mode, *_):
            if Path(path) == paths[1]:
                second.set()
                release.wait(WAIT)
            return {'item': BatchItem(Path(path), Path(path).stem, 'amiga', Path(path).stem.rjust(64, '0')), 'status': 'waiting', 'result': None}
        host = self.host()
        host.channel = SimpleNamespace(event=lambda *args, **kwargs: None)
        with patch.object(ui_bridge, 'prepare_path', side_effect=reader), \
                patch.object(ui_bridge, 'expand_paths', side_effect=lambda paths, *_: (list(paths), [])):
            host.op_scan(paths)
            self.assertTrue(second.wait(WAIT))
            host.save_queue()                          # the window closes here
            self.assertEqual(sorted(Path(row['path']).name for row in self.saved()), ['game00000.lha', 'game00001.lha', 'game00002.lha'])
            release.set()
            for thread in threading.enumerate():
                if thread.name == 'retro-recomp-scan':
                    thread.join(WAIT)
        self.assertEqual(len(self.saved()), 3)

    def test_clear_list_during_a_scan_stops_it_and_leaves_an_empty_saved_queue(self):
        self.closed_with(self.items())                       # the queue of the last session, waiting to be read back
        host, paths = self.start()
        release, started = threading.Event(), threading.Event()

        def reader(path, mode, *_):
            started.set()
            release.wait(WAIT)
            return {'item': BatchItem(Path(path), 'One', 'sms', '1' * 64), 'status': 'waiting', 'result': None}
        host.channel = SimpleNamespace(event=lambda *args, **kwargs: None)
        with patch.object(ui_bridge, 'prepare_path', side_effect=reader), \
                patch.object(ui_bridge, 'expand_paths', side_effect=lambda paths, *_: (list(paths), [])):
            host.op_scan(paths)
            self.assertTrue(started.wait(WAIT))
            host.op_clear()
            release.set()
            for thread in threading.enumerate():
                if thread.name == 'retro-recomp-scan':
                    thread.join(WAIT)
        self.assertEqual(host.items, {})
        self.assertEqual(self.saved(), [])
        self.assertEqual(self.host(load_roms_at_start=False).op_start_roms()['paths'], [], 'the next start shows nothing')

    def test_the_option_off_restores_nothing(self):
        self.closed_with(self.items())
        host = self.host(restore_queue_at_start=False, load_roms_at_start=False)
        self.assertEqual(host.op_start_roms()['paths'], [])
        self.assertEqual(host.restore_choices, {})
        host = self.host(restore_queue_at_start=False)       # the ROMS folder still follows its own option
        self.assertEqual(host.op_start_roms()['paths'], [str(self.root / 'ROMS')])

    def test_a_schema_1_file_still_loads_and_its_files_are_read(self):
        path = self.root / 'datas/settings' / queue_state.QUEUE_FILE
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({'schema': 1, 'rows': [{'path': str(self.one), 'variant': '', 'system': 'sms', 'video': 'pal', 'cover': None}]}),
                        encoding='utf-8')
        rows = queue_state.saved_queue(path)
        self.assertEqual([(row['path'], row['video']) for row in rows], [(str(self.one), 'pal')])
        self.assertNotIn('ident', rows[0])
        host, paths = self.start()
        names = []

        def reader(path, mode, *_):
            names.append(Path(path).name)
            return {'item': BatchItem(Path(path), 'One', 'sms', '1' * 64), 'status': 'waiting', 'result': None}
        self.scan_real(host, paths, reader)
        self.assertEqual((names, [item.standard_override for item in host.items.values()]), (['One.sms'], ['pal']))

    def test_readings_of_another_revision_are_dropped_and_the_rows_stay(self):
        items = self.many(2)
        host = self.host()
        host.items = {f'r{number}': item for number, item in enumerate(items)}
        host.save_queue()
        path = self.root / 'datas/settings' / queue_state.QUEUE_FILE
        data = json.loads(path.read_text(encoding='utf-8'))
        data['reading'] = queue_state.READING_REVISION + 1
        path.write_text(json.dumps(data), encoding='utf-8')
        rows = queue_state.saved_queue(path)
        self.assertEqual(len(rows), 2)
        self.assertTrue(all('ident' not in row for row in rows))


if __name__ == '__main__':
    unittest.main()
