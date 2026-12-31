"""A reconversion from the game's own export that fails, whatever the way: the game is left as it was, its original is asked for at once and at every
later reconversion, until a conversion of the game succeeds (reconvert_run, take_back_marks, ui_bridge_games). No ROM, no window, no conversion."""
import hashlib
import json
import queue
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from retrorecomp import reconvert_run, rom_from_export, take_back_marks
from retrorecomp.compiled_games import Game
from retrorecomp.i18n import tr

IDENTITY = 'a' * 64


class Failures(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.exe = self.root / 'Game.exe'
        self.exe.write_bytes(b'MZ the published game')
        self.report = self.root / 'datas' / 'reports' / 'Game' / 'conversion-report.json'
        self.report.parent.mkdir(parents=True)
        self.report.write_text(json.dumps({'tool': 'Retro-Recomp', 'system': {'id': 'sys16'}, 'executable': 'Game.exe', 'title': 'Alpha',
                                           'rom': {'sha256': IDENTITY, 'set': 'alpha'},
                                           'export_receipt': {'sha256': hashlib.sha256(self.exe.read_bytes()).hexdigest()}}), encoding='utf-8')
        self.before = (self.exe.read_bytes(), self.report.read_bytes())
        take_back_marks.clear('sys16', IDENTITY)
        self.addCleanup(take_back_marks.clear, 'sys16', IDENTITY)
        self.asked = []
        self.window = SimpleNamespace(
            cancel=threading.Event(), messages=queue.Queue(), tr=lambda key, **values: tr(key, 'fr', **values),
            tr_en=lambda key, **values: tr(key, 'en', **values), saved={'write_gamelist': False}, take_back_failed=set(),
            compiled_inventory=SimpleNamespace(remember=lambda game: None, save=lambda: None, snapshot=list), shared_rom_keys=lambda rows, options: [],
            prepare_shared_paths=lambda keys, use: {}, share_source=lambda *arguments: None, note_conversion=lambda *arguments: None,
            place_folder_icons=lambda *arguments: None,
            ask_original=lambda game, sentence, core=None, level=None: self.asked.append((game.identity, sentence)), forget_rejected_shared=lambda *arguments: None)

    def game(self):
        return Game(str(self.exe), 'sys16', IDENTITY, 'Alpha', str(self.report))

    def run_one(self, source, *, taken=None, item=None, result=None):
        side = reconvert_run.ReconvertSide(self.window, None)
        scratch = self.root / 'taken.zip'
        scratch.write_bytes(b'rebuilt')
        writes = taken if callable(taken) else (lambda game, folder: scratch if taken is None else taken)
        item = item or SimpleNamespace(error='', sha256=IDENTITY, key='alpha', title='Alpha', system='sys16', standard_override=None, cover=None)

        def convert(*arguments, **_):
            if isinstance(result, Exception):
                raise result
            self.report.write_text('{"a failed conversion wrote this"}', encoding='utf-8')     # what a late failure may leave
            return result
        with patch.object(rom_from_export, 'write', side_effect=writes), patch.object(reconvert_run, 'identify', return_value=item), \
                patch('retrorecomp.batch._convert_in_budget', side_effect=convert), patch('retrorecomp.game_details.Cards'):
            for _, _, work in side.tasks([(self.game(), source)], {}, 1, {}, False):
                work()
        return side

    def failed_alike(self, side):
        self.assertEqual(side.counts['failed'], 1)
        self.assertEqual((self.exe.read_bytes(), self.report.read_bytes()), self.before)
        self.assertTrue(take_back_marks.marked('sys16', IDENTITY))
        self.assertEqual(self.asked, [(IDENTITY, tr('rom_export_retry', 'fr', title='Alpha'))])
        logged = [message[1] for message in list(self.window.messages.queue) if message[0] == 'log']
        self.assertIn('Could not rebuild Alpha from its game: choose its original.', logged)

    def test_the_export_refuses(self):
        def refuses(game, folder):
            raise rom_from_export.CannotGiveBack('rom_export_room', size=10, folder='x')     # not lasting before 1.20.0, asked all the same
        self.failed_alike(self.run_one(rom_from_export.Embedded(), taken=refuses))

    def test_the_export_gives_nothing(self):
        self.failed_alike(self.run_one(rom_from_export.Embedded(), taken=lambda game, folder: None))

    def test_the_rebuilt_source_is_refused(self):
        for item in (SimpleNamespace(error='refused', sha256=''), SimpleNamespace(error='', sha256='b' * 64)):
            with self.subTest(item=item):
                self.asked.clear()
                take_back_marks.clear('sys16', IDENTITY)
                self.failed_alike(self.run_one(rom_from_export.Embedded(), item=item))

    def test_the_conversion_fails_and_its_report_is_put_back(self):
        self.failed_alike(self.run_one(rom_from_export.Embedded(), result={'status': 'error', 'message': 'no'}))

    def test_the_conversion_raises(self):
        self.failed_alike(self.run_one(rom_from_export.Embedded(), result=RuntimeError('a later change')))

    def test_a_core_that_only_measures_is_no_failure(self):
        side = self.run_one(rom_from_export.Embedded(), result={'status': 'measured', 'message': 'Nothing was published.'})
        self.assertEqual((side.counts, side.errors), ({'success': 0, 'failed': 0}, ['Nothing was published.']))
        self.assertEqual((self.exe.read_bytes(), self.report.read_bytes()), self.before)
        self.assertFalse(take_back_marks.marked('sys16', IDENTITY))
        self.assertEqual(self.asked, [])

    def test_a_stop_marks_nothing(self):
        self.window.cancel.set()
        self.run_one(rom_from_export.Embedded(), result=RuntimeError('stopped'))
        self.assertFalse(take_back_marks.marked('sys16', IDENTITY))
        self.assertEqual(self.asked, [])

    def test_a_success_from_the_original_asks_the_export_again(self):
        take_back_marks.mark('sys16', IDENTITY)
        original = self.root / 'alpha.zip'
        original.write_bytes(b'the original')
        with patch.object(reconvert_run, 'game_from_report', create=True), patch('retrorecomp.compiled_games.game_from_report', return_value=self.game()), \
                patch('retrorecomp.compiled_games.refresh', side_effect=lambda game, preferences: game), patch.object(reconvert_run, 'retire_rebuilt'), \
                patch.object(reconvert_run, 'keep_original_source'):
            self.run_one(original, result={'status': 'success', 'report': str(self.report)})
        self.assertFalse(take_back_marks.marked('sys16', IDENTITY))

    def test_a_marked_game_is_not_asked_of_its_export(self):
        from retrorecomp.ui_bridge_games import GamesServices
        take_back_marks.mark('sys16', IDENTITY)
        host = SimpleNamespace(lookup_cancel=threading.Event(), log_tr=lambda *arguments, **values: None, take_back_failed=set())
        with patch.object(rom_from_export, 'available', return_value=True) as available:
            self.assertEqual(GamesServices.take_back_from_exports(host, [(self.game(), None)])[0][1], None)
        available.assert_not_called()
        take_back_marks.clear('sys16', IDENTITY)
        with patch.object(rom_from_export, 'available', return_value=True):
            self.assertIsInstance(GamesServices.take_back_from_exports(host, [(self.game(), None)])[0][1], rom_from_export.Embedded)

    def test_the_window_asks_one_original_at_a_time_with_the_reason(self):
        from retrorecomp.ui_bridge_games import GamesServices
        events = []
        host = SimpleNamespace(looking_up=False, lookup=None, lookup_cancel=threading.Event(), originals_asked=[], originals_lock=threading.Lock(),
                               channel=SimpleNamespace(event=lambda name, **fields: events.append((name, fields))), saved={}, line=None,
                               deferred_reconversions=[], log_tr=lambda *arguments, **values: None)
        host.lookup_thread = lambda work, state: work()
        host.saved_rom_folder = lambda system: ''
        for name in ('next_original', 'locate_missing', 'end_lookup', 'start_deferred', 'ask_original'):
            setattr(host, name, getattr(GamesServices, name).__get__(host))
        host.ask_original(self.game(), 'Could not rebuild Alpha from its game: choose its original.')
        host.ask_original(Game(str(self.exe), 'sys16', 'c' * 64, 'Beta', str(self.report)), 'Beta: the same.')
        self.assertEqual([(name, fields['titles'], fields['reason']) for name, fields in events],
                         [('lookup_ask', ['Alpha'], 'Could not rebuild Alpha from its game: choose its original.')])
        host.lookup_cancel.set()
        host.end_lookup(False, host.lookup)
        self.assertEqual(events[-1][0], 'lookup_ask')
        self.assertEqual((events[-1][1]['titles'], events[-1][1]['reason']), (['Beta'], 'Beta: the same.'))


if __name__ == '__main__':
    unittest.main()
