"""A cache never wins over its source: each file that remembers the library (compiled-games.json, gun-games.json,
games-index.json, game-folders.json, the readings of queue.json) is deleted, damaged and made to lie, and the next reading gives
what the executables, the reports and the ROMs say. In scratch folders only: no ROM, no conversion."""
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from retrorecomp import batch, compiled_games, queue_state
from retrorecomp.batch import BatchItem
from retrorecomp.compiled_games import FOLDERS_FILE, INDEX_NAME, Inventory, scan

A, B, C = 'a' * 64, 'b' * 64, 'c' * 64
DAMAGED = (b'', b'{broken', b'[]', b'{"schema": 99}', b'\xff\xfe\x00')


class Library(unittest.TestCase):
    """One machine's folder: Alpha with its report, Beta alone (its report lost, in a folder nothing can be written to)."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.machine = self.root / 'Games/Master System'
        self.alpha, self.beta = self.exe('Alpha.exe', A), self.exe('Beta.exe', B)
        self.report(A, 'Alpha.exe')
        self.list, self.folders = self.root / 'datas/settings/compiled-games.json', self.root / 'datas/settings' / FOLDERS_FILE
        self.index = self.machine / 'datas' / INDEX_NAME

    def exe(self, name, identity):
        path = self.machine / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'MZ' + bytes(64) + b'[Retro-Recomp]\0' + identity.encode() + b'\0')
        return path

    def report(self, identity, executable):
        path = self.machine / 'datas/reports' / identity / 'conversion-report.json'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({'tool': 'Retro-Recomp', 'system': {'id': 'sms'}, 'rom': {'sha256': identity},
                                    'title': Path(executable).stem, 'executable': executable}), encoding='utf-8')
        return path

    def scan(self, *, writes=True):
        """The library as a converter that starts now reads it: {executable: identity}."""
        inventory = Inventory(self.list, base=self.root)
        refuse = patch.object(compiled_games, 'rebuild_report', return_value=None) if not writes else patch.object(
            compiled_games, 'MAX_GAMES', compiled_games.MAX_GAMES)
        with refuse:
            scan(inventory, [self.root / 'Games'], {})
        return {Path(game.executable).name: game.identity for game in inventory.snapshot()}

    def edit(self, path, change):
        data = json.loads(path.read_text(encoding='utf-8'))
        change(data)
        path.write_text(json.dumps(data), encoding='utf-8')

    def check(self, path, *, writes=True, alone=True):
        """`path` deleted, then damaged: the same library, and the file written again. `alone` False: the folders' list, which
        says that this folder need not be read, leaves with it."""
        truth = {'Alpha.exe': A, 'Beta.exe': B}
        self.assertEqual(self.scan(writes=writes), truth)
        path.unlink()
        if not alone:
            self.folders.unlink()
        self.assertEqual(self.scan(writes=writes), truth, 'deleted')
        self.assertTrue(path.is_file(), 'written again')
        for content in DAMAGED:
            path.write_bytes(content)
            if not alone:
                self.folders.unlink()
            self.assertEqual(self.scan(writes=writes), truth, content)
            json.loads(path.read_text(encoding='utf-8'))

    def test_the_games_list(self):
        self.check(self.list)

        def lie(data):
            for game in data['games']:
                game['identity'] = C
        self.edit(self.list, lie)
        self.assertEqual(self.scan(), {'Alpha.exe': A, 'Beta.exe': B}, 'the reports and the executables decide')
        self.edit(self.list, lambda data: data['games'].append({**data['games'][0], 'executable': str(self.machine / 'Ghost.exe')}))
        self.assertEqual(self.scan(), {'Alpha.exe': A, 'Beta.exe': B}, 'a game that is not there leaves')
        self.edit(self.list, lambda data: data['games'].pop())
        self.assertEqual(self.scan(), {'Alpha.exe': A, 'Beta.exe': B}, 'a game the list lost comes back')

    def test_the_folders_list(self):
        self.check(self.folders)
        self.edit(self.folders, lambda data: [entry.update(signature='0' * 64) for entry in data['folders'].values()])
        self.assertEqual(self.scan(), {'Alpha.exe': A, 'Beta.exe': B})
        # the row of a game replaced while the list was not looking: the folder's listing differs, the report decides
        self.exe('Alpha.exe', C)
        self.report(A, 'Alpha.exe').unlink()
        self.report(C, 'Alpha.exe')
        self.assertEqual(self.scan(), {'Alpha.exe': C, 'Beta.exe': B})

    def test_the_index_beside_the_games(self):
        self.check(self.index, writes=False, alone=False)
        # ill-formed facts under the right size and date
        for wrong in ({'identity': 'zz'}, {'platform': 'amiga'}, {'record': {'system': 1}}, {'identity': None}):
            self.edit(self.index, lambda data: data['exes']['Beta.exe'].update(wrong))
            self.folders.unlink()
            self.assertEqual(self.scan(writes=False), {'Alpha.exe': A, 'Beta.exe': B}, wrong)

    def test_an_index_that_names_another_game_never_writes_its_report(self):
        self.scan(writes=False)
        self.edit(self.index, lambda data: data['exes']['Beta.exe'].update(identity=C))
        self.folders.unlink()
        self.list.unlink()
        self.assertEqual(self.scan(), {'Alpha.exe': A, 'Beta.exe': B}, 'the executable was asked before its report was written')
        written = json.loads((self.machine / 'datas/reports' / B / 'conversion-report.json').read_text(encoding='utf-8'))
        self.assertEqual((written['rom']['sha256'], written['export_receipt']['sha256']),
                         (B, hashlib.sha256(self.beta.read_bytes()).hexdigest()))
        self.assertFalse((self.machine / 'datas/reports' / C).exists())

    def test_an_executable_in_use_during_a_scan_is_found_by_the_next(self):
        """A file that cannot be opened now (an antivirus, a NAS) was left out, and its folder remembered as read: the game
        stayed out of the list until something else changed in that folder."""
        real = batch._embedded_export_identity

        def busy(path, seen=None):
            if Path(path).name == 'Beta.exe':
                raise PermissionError('in use')
            return real(path, seen)
        with patch.object(batch, '_embedded_export_identity', side_effect=busy):
            self.assertEqual(self.scan(), {'Alpha.exe': A})
        self.assertEqual(self.scan(), {'Alpha.exe': A, 'Beta.exe': B})

    def test_the_gun_games(self):
        path = self.list.with_name('gun-games.json')
        self.scan()

        def guns():
            inventory = Inventory(self.list, base=self.root)
            with patch('retrorecomp.special_controls.is_gun_game', side_effect=lambda report: report['title'] == 'Alpha'):
                return {Path(key).name.casefold() for key in inventory.gun_games(inventory.snapshot())}
        self.assertEqual(guns(), {'alpha.exe'})
        path.unlink()
        self.assertEqual(guns(), {'alpha.exe'})
        for content in (*DAMAGED, b'{"schema": 1, "games": []}'):
            path.write_bytes(content)
            self.assertEqual(guns(), {'alpha.exe'}, content)

        def lie(data):
            for key, entry in data['games'].items():
                entry[1] = 'yes' if 'alpha' in key.casefold() else entry[1]
        self.edit(path, lie)
        self.assertEqual(guns(), {'alpha.exe'}, 'an answer that is not one is read again')
        self.edit(path, lambda data: [entry.__setitem__(slice(None), ['older', True]) for entry in data['games'].values()])
        self.assertEqual(guns(), {'alpha.exe'}, 'an answer of another report is read again')


class QueueReadings(unittest.TestCase):
    """queue.json: its rows are the player's, its readings (`ident`) a memory of the ROM files."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'queue.json'
        rom = Path(folder.name) / 'game.sms'
        rom.write_bytes(bytes(16))
        item = BatchItem(rom, 'Game', 'sms', A, size=16, title_checked=True)
        item.file_stat = (16, os.stat(rom).st_mtime_ns)
        self.assertTrue(queue_state.save_queue(self.path, [queue_state.queue_row(item)]))

    def test_deleted_or_damaged_it_is_an_empty_queue(self):
        self.assertIn('ident', queue_state.saved_queue(self.path)[0])
        for content in DAMAGED:
            self.path.write_bytes(content)
            self.assertEqual(queue_state.saved_queue(self.path), [], content)
        self.path.unlink()
        self.assertEqual(queue_state.saved_queue(self.path), [])

    def test_a_reading_that_cannot_be_one_is_dropped_and_its_row_stays(self):
        """A machine this converter does not have stopped the whole restore at that row."""
        good = json.loads(self.path.read_text(encoding='utf-8'))
        for wrong in ({'system': 'a-machine-of-later'}, {'sha256': 'zz'}, {'system': ''}, {'size': 'big'}):
            data = json.loads(json.dumps(good))
            data['rows'][0]['ident'].update(wrong)
            self.path.write_text(json.dumps(data), encoding='utf-8')
            rows = queue_state.saved_queue(self.path)
            self.assertEqual([('ident' in row, Path(row['path']).name) for row in rows], [(False, 'game.sms')], wrong)


if __name__ == '__main__':
    unittest.main()
