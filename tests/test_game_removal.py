"""« Delete game… » of Compiled Games (retrorecomp/game_removal.py, the owner's request of 27 November 2026), in scratch folders
only: what goes (the exe and its report folder), what stays (the saves unless asked, the ROM, other games), what is refused
(files the converter cannot show are its own, files outside the output folders), and the list that follows at once."""
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from retrorecomp import game_removal
from retrorecomp.compiled_games import Inventory, scan
from retrorecomp.feedback import encode


def export(console: Path, name: str, identity: str):
    """A converted game as the converter writes it: the exe carries the ROM identity, the report names both."""
    exe = console / f'{name}.exe'
    exe.parent.mkdir(parents=True, exist_ok=True)
    exe.write_bytes(b'MZ[Retro-Recomp]\0' + identity.encode() + b'\0')
    report = console / f'datas/reports/{name}/conversion-report.json'
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps({'tool': 'Retro-Recomp', 'version': '1.1.4', 'system': {'id': 'sms'},
        'rom': {'sha256': identity, 'name': name + '.sms'}, 'executable': exe.name,
        'runtime_feedback': {'identity': identity, 'fingerprint': hashlib.sha256(encode([], 'sms', identity)).hexdigest()},
        'export_receipt': {'sha256': hashlib.sha256(exe.read_bytes()).hexdigest()}, 'final_checks': [{'interpreter_percent': 0}]}),
        encoding='utf-8')
    return exe, report


class Scratch(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.games = self.root / 'Games'
        self.console = self.games / 'Master System'
        environment = patch.dict(os.environ, {'RETRO_RECOMP_LIBRARY_DIR': str(self.root / 'knowledge')})
        environment.start()
        self.addCleanup(environment.stop)
        self.alpha_exe, self.alpha_report = export(self.console, 'Alpha', 'a' * 64)
        self.beta_exe, self.beta_report = export(self.console, 'Beta', 'b' * 64)
        saves = self.console / 'datas' / 'games'
        (saves / f'Alpha-{"a" * 12}').mkdir(parents=True)
        (saves / f'Alpha-{"a" * 12}' / 'Alpha-quicksave.state').write_bytes(b'state')
        (saves / f'Alpha-{"a" * 12}.sav').write_bytes(b'battery')
        (saves / f'Beta-{"b" * 12}').mkdir()
        self.rom = self.root / 'roms' / 'Alpha.sms'
        self.rom.parent.mkdir()
        self.rom.write_bytes(b'rom')
        self.inventory = Inventory(self.root / 'converter' / 'compiled-games.json')
        scan(self.inventory, [self.games])
        self.alpha = next(g for g in self.inventory.snapshot() if g.title == 'Alpha')
        self.alpha.source = str(self.rom)


class Plans(Scratch):
    def test_the_exe_and_its_report_go_and_only_this_game_s_saves_are_offered(self):
        plan = game_removal.plan(self.alpha, [self.games])
        self.assertEqual(plan.files, [self.alpha_exe, self.alpha_report.parent])
        self.assertEqual([p.name for p in plan.saves], [f'Alpha-{"a" * 12}', f'Alpha-{"a" * 12}.sav'])

    def test_saves_kept_unless_asked(self):
        plan = game_removal.plan(self.alpha, [self.games])
        plan.trash = False                         # never the real Recycle Bin from a test
        game_removal.delete(plan, with_saves=False)
        self.assertFalse(self.alpha_exe.exists())
        self.assertFalse(self.alpha_report.parent.exists())
        self.assertTrue((self.console / 'datas/games' / f'Alpha-{"a" * 12}' / 'Alpha-quicksave.state').exists())
        self.assertTrue((self.console / 'datas/games' / f'Alpha-{"a" * 12}.sav').exists())
        self.assertTrue(self.beta_exe.exists() and self.beta_report.exists())       # the other game is untouched
        self.assertTrue(self.rom.exists())                                           # the ROM is never touched

    def test_saves_go_when_asked(self):
        plan = game_removal.plan(self.alpha, [self.games])
        plan.trash = False
        game_removal.delete(plan, with_saves=True)
        self.assertEqual(sorted(p.name for p in (self.console / 'datas/games').iterdir()), [f'Beta-{"b" * 12}'])

    def test_the_recycle_bin_gets_the_same_list(self):
        plan = game_removal.plan(self.alpha, [self.games])
        plan.trash = True
        with patch.object(game_removal, 'to_trash') as trash:
            game_removal.delete(plan, with_saves=False)
        trash.assert_called_once_with([self.alpha_exe, self.alpha_report.parent])
        self.assertTrue(self.alpha_exe.exists())                                     # the bin was not really called

    def test_its_custom_settings_go_with_it_and_another_game_s_stay(self):
        from retrorecomp.game_profiles import profile_path
        alpha, beta = profile_path(self.alpha_exe), profile_path(self.beta_exe)
        alpha.parent.mkdir(parents=True, exist_ok=True)
        alpha.write_text('[rr]', encoding='utf-8')
        beta.write_text('[rr]', encoding='utf-8')
        plan = game_removal.plan(self.alpha, [self.games])
        self.assertEqual(plan.files, [self.alpha_exe, self.alpha_report.parent, alpha])
        plan.trash = False
        game_removal.delete(plan, with_saves=False)
        self.assertFalse(alpha.exists())
        self.assertTrue(beta.exists())

    def test_settings_alone_are_not_a_game(self):
        from retrorecomp.game_profiles import profile_path
        profile = profile_path(self.alpha_exe)
        profile.parent.mkdir(parents=True, exist_ok=True)
        profile.write_text('[rr]', encoding='utf-8')
        self.alpha_exe.unlink()
        import shutil
        shutil.rmtree(self.alpha_report.parent)
        with self.assertRaises(game_removal.Refused):
            game_removal.plan(self.alpha, [self.games])
        self.assertTrue(profile.exists())

    def test_refused_when_the_exe_is_not_this_game(self):
        self.alpha_exe.write_bytes(b'MZ another program with the same name')
        with self.assertRaises(game_removal.Refused):
            game_removal.plan(self.alpha, [self.games])

    def test_refused_when_the_report_names_another_game(self):
        data = json.loads(self.alpha_report.read_text(encoding='utf-8'))
        data['executable'] = 'Other.exe'
        self.alpha_report.write_text(json.dumps(data), encoding='utf-8')
        with self.assertRaises(game_removal.Refused):
            game_removal.plan(self.alpha, [self.games])

    def test_refused_outside_the_output_folders(self):
        with self.assertRaises(game_removal.Refused):
            game_removal.plan(self.alpha, [self.root / 'elsewhere'])


def all_widgets(widget):
    yield widget
    for child in widget.winfo_children():
        yield from all_widgets(child)


class InTheFrontEnd(unittest.TestCase):
    def test_the_front_end_asks_first_through_the_same_plan_and_always_keeps_the_saves(self):
        # « dans le front-end, sur le clic droit, supprimer un jeu, moyennant une confirmation derrière » (Arthur, 14 December 2026; it had
        # offered none since 27 November)
        root = Path(__file__).resolve().parents[1]
        source = (root / 'gui/src/wall_app.rs').read_text(encoding='utf-8')
        self.assertIn('WAct::Delete(keys) => {\n                let fields = obj([("keys", keys.clone().into())]);\n'
                      '                self.wall_request("delete_plan"', source)
        self.assertEqual(source.count('self.games_request("delete",'), 1)
        self.assertIn('WAct::DeleteGo => self.games_request("delete", obj([("with_saves", false.into())])', source)
        question = source[source.index('fn ask_delete'):]
        self.assertIn('self.ask(heading, Some(WAct::DeleteGo), true);', question[:question.index('\n    }\n')], 'asked, No chosen at first')


if __name__ == '__main__':
    unittest.main()


class RecycleBinCapacity(Scratch):
    """Windows deletes for good, without a word, what its Recycle Bin cannot take (a file bigger than the bin, a bin set to delete
    at once, no bin): such a removal is refused and nothing goes (Arthur, 21 December 2026). Fake volumes only, never the real bin."""
    MB = 1 << 20

    def test_the_decision_on_fake_volumes(self):
        refusal, Bin = game_removal.recycle_refusal, game_removal.RecycleBin
        exe = [('K:\\', 'Game.exe', 700 * self.MB)]
        self.assertIsNone(refusal(exe, {'K:\\': Bin(capacity=97_433 * self.MB)}))
        self.assertIn('would not fit', refusal(exe, {'K:\\': Bin(capacity=500 * self.MB)}))
        self.assertIn('delete files at once', refusal(exe, {'K:\\': Bin(nuke=True, capacity=97_433 * self.MB)}))
        self.assertIn('no Recycle Bin', refusal(exe, {'K:\\': Bin(present=False)}))
        self.assertIn('no Recycle Bin', refusal(exe, {}))
        self.assertIn('could not be read', refusal(exe, {'K:\\': Bin()}))
        # the files of one removal count together on their drive: two exes of 700 MB overflow a bin of 1,535 MB...
        two = exe + [('K:\\', 'Disc 2.exe', 900 * self.MB)]
        self.assertIn('would not fit', refusal(two, {'K:\\': Bin(capacity=1_535 * self.MB)}))
        # ...but not each its own drive's
        apart = exe + [('D:\\', 'Disc 2.exe', 900 * self.MB)]
        self.assertIsNone(refusal(apart, {'K:\\': Bin(capacity=1_535 * self.MB), 'D:\\': Bin(capacity=1_535 * self.MB)}))

    def test_the_plan_refuses_and_nothing_is_deleted(self):
        with patch.object(game_removal, 'trash_available', return_value=True), \
                patch.object(game_removal, 'trash_refusal', return_value='too big for the bin'):
            plan = game_removal.plan(self.alpha, [self.games])
        self.assertEqual((plan.trash, plan.refusal), (False, 'too big for the bin'))
        with patch.object(game_removal, 'to_trash') as trash, self.assertRaisesRegex(OSError, 'too big for the bin'):
            game_removal.delete(plan, with_saves=True)
        trash.assert_not_called()
        self.assertTrue(self.alpha_exe.exists() and self.alpha_report.exists())     # never deleted for good instead
        self.assertTrue((self.console / 'datas/games' / f'Alpha-{"a" * 12}.sav').exists())

    def test_a_drive_without_a_bin_keeps_its_warned_path(self):
        with patch.object(game_removal, 'trash_available', return_value=False), patch.object(game_removal, 'trash_refusal') as asked:
            plan = game_removal.plan(self.alpha, [self.games])
        self.assertEqual((plan.trash, plan.refusal), (False, None))                 # the dialog says the deletion is final
        asked.assert_not_called()

    def test_the_last_moment_check_stops_the_bin(self):
        with patch.object(game_removal.sys, 'platform', 'win32'), \
                patch.object(game_removal, 'trash_refusal', return_value='set to delete files at once'), \
                patch.object(game_removal, '_windows_trash') as bin_, self.assertRaisesRegex(OSError, 'nothing deleted'):
            game_removal.to_trash([self.alpha_exe])
        bin_.assert_not_called()
        self.assertTrue(self.alpha_exe.exists())

    def test_sizes_count_a_folder_whole_and_round_to_the_cluster(self):
        if game_removal.sys.platform != 'win32':
            self.skipTest('the volumes are read from Windows')
        with patch.object(game_removal, '_windows_bin', return_value=game_removal.RecycleBin(capacity=1)):
            files, bins = game_removal._windows_bins([self.alpha_exe, self.alpha_report.parent])
        self.assertEqual([name for _, name, _ in files], ['Alpha.exe', 'Alpha'])
        self.assertTrue(all(size >= 4096 and size % 4096 == 0 for _, _, size in files))
        self.assertEqual(len(bins), 1)

