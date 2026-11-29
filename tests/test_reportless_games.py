"""Games copied without their report (29 November 2026: six exes copied to a second PC without `datas/reports` were listed
nowhere, and the multiplayer lobby told the guest to convert them). In scratch folders only: an exe that embeds its ROM
identity is listed « Report missing » (Game.reportless); one that cannot be identified is named on the status line; Delete
game proves such a row from its marker alone; the scan reads markers only where it must."""
import hashlib
import json
import os
import tempfile
import time
import tkinter as tk
import unittest
from dataclasses import asdict
from pathlib import Path
from threading import Event
from unittest.mock import patch

from retrorecomp import compiled_games, game_removal
from retrorecomp.compiled_games import Inventory, folder_system, game_from_report, scan
from retrorecomp.compiled_games_view import attention, game_status, reportless_note
from retrorecomp.feedback import encode
from tools.gui_patching import keep_windows_invisible
keep_windows_invisible()      # the window test maps a real window: transparent, Arthur works at this PC

NOTICE = b'\r\n## RetroRecomp\r\n\r\nMIT License\r\n'


def marked(path: Path, identity: str) -> Path:
    """An exe as every machine but SMS/GG/GB/GBC writes it: the explicit marker with the ROM identity."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b'MZ' + b'\0' * 64 + b'[Retro-Recomp]\0' + identity.encode() + b'\0' + NOTICE)
    return path


def unmarked(path: Path, notice=True) -> Path:
    """An exe without a ROM identity (the SMS/GG/GB/GBC exports of 1.11.0): only the embedded licence notice, or nothing."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b'MZ' + b'\0' * 64 + (NOTICE if notice else b'some other program'))
    return path


def report_for(exe: Path, identity: str, system='md') -> Path:
    report = exe.parent / f'datas/reports/{exe.stem}-{identity[:12]}/conversion-report.json'
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps({'tool': 'Retro-Recomp', 'version': '1.11.0', 'system': {'id': system},
        'title': 'Sonic The Hedgehog', 'scan_level': 'thorough', 'rom': {'sha256': identity, 'name': 'sonic.md'},
        'executable': exe.name, 'runtime_feedback': {'identity': identity,
            'fingerprint': hashlib.sha256(encode([], system, identity)).hexdigest()},
        'export_receipt': {'sha256': hashlib.sha256(exe.read_bytes()).hexdigest()},
        'final_checks': [{'interpreter_percent': 2}]}), encoding='utf-8')
    return report


class Scratch(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.games = self.root / 'Games'
        self.inventory = Inventory(self.root / 'converter/compiled-games.json')
        env = patch.dict(os.environ, {'RETRO_RECOMP_LIBRARY_DIR': str(self.root / 'knowledge')})
        env.start()
        self.addCleanup(env.stop)

    def listed(self):
        return {Path(game.executable).relative_to(self.root).as_posix(): game for game in self.inventory.snapshot()}


class Scan(Scratch):
    def test_a_bare_exe_in_a_console_folder_is_listed_report_missing(self):
        marked(self.games / 'mega drive/Sonic.exe', 'c' * 64)          # any case: Windows folders are not case-sensitive
        found = []
        self.assertEqual(scan(self.inventory, [self.games], {}, unidentified=found), 1)
        game = self.listed()['Games/mega drive/Sonic.exe']
        self.assertTrue(game.reportless)
        self.assertEqual((game.system, game.identity, game.title), ('md', 'c' * 64, 'Sonic'))
        self.assertEqual((game.report, game.level, game.version, game.compatible), ('', '', '', ''))
        self.assertFalse(game.tested_fallback)
        self.assertEqual(game.target, 'windows-x86_64')
        self.assertEqual(found, [])

    def test_a_copy_never_borrows_the_report_of_the_original(self):
        original = marked(self.games / 'Mega Drive/Sonic.exe', 'c' * 64)
        report_for(original, 'c' * 64)
        copy = marked(self.root / 'Other PC/Games/Mega Drive/Sonic.exe', 'c' * 64)
        scan(self.inventory, [self.games], {})
        scan(self.inventory, [self.games, copy.parent.parent], {})
        rows = self.listed()
        self.assertFalse(rows['Games/Mega Drive/Sonic.exe'].reportless)
        self.assertEqual(rows['Games/Mega Drive/Sonic.exe'].level, 'thorough')
        borrowed = rows['Other PC/Games/Mega Drive/Sonic.exe']
        self.assertTrue(borrowed.reportless)
        self.assertEqual(borrowed.title, 'Sonic The Hedgehog')          # the name the player knows it by stays
        self.assertEqual((borrowed.level, borrowed.version, borrowed.tested_fallback), ('', '', False))

    def test_copying_the_report_folder_too_makes_it_a_normal_row(self):
        exe = marked(self.games / 'Mega Drive/Sonic.exe', 'c' * 64)
        scan(self.inventory, [self.games], {})
        self.assertTrue(self.listed()['Games/Mega Drive/Sonic.exe'].reportless)
        report_for(exe, 'c' * 64)
        scan(self.inventory, [self.games], {})
        game = self.listed()['Games/Mega Drive/Sonic.exe']
        self.assertFalse(game.reportless)
        self.assertEqual(game.level, 'thorough')

    def test_what_cannot_be_identified_is_only_named(self):
        unmarked(self.games / 'Master System/Operation Wolf.exe')         # ours, no ROM identity
        unmarked(self.games / 'Master System/Tool.exe', notice=False)      # someone else's program
        unmarked(self.games / 'Light guns/Shooting Gallery.exe')           # no console folder: never read for the notice
        lost = marked(self.root / 'Games/Light guns/Rambo.exe', 'd' * 64)  # ours, but which machine?
        found = []
        self.assertEqual(scan(self.inventory, [self.games], {}, unidentified=found), 0)
        self.assertEqual(self.inventory.snapshot(), [])
        self.assertEqual(sorted(path.name for path in found), ['Operation Wolf.exe', 'Rambo.exe'])
        self.assertIn(lost, found)

    def test_markers_are_read_only_for_exes_no_report_claims(self):
        claimed = marked(self.games / 'Mega Drive/Sonic.exe', 'c' * 64)
        report_for(claimed, 'c' * 64)
        bare = marked(self.games / 'Mega Drive/Streets of Rage 2.exe', 'e' * 64)
        from retrorecomp import batch
        read = []
        real = batch._embedded_export_identity
        with patch.object(batch, '_embedded_export_identity', side_effect=lambda path: read.append(Path(path)) or real(path)), \
                patch.object(compiled_games, 'branded', side_effect=AssertionError('marked exes need no notice read')):
            scan(self.inventory, [self.games], {})
        self.assertEqual(read, [bare])
        self.assertEqual(len(self.inventory.snapshot()), 2)

    def test_a_cancelled_scan_reads_nothing(self):
        marked(self.games / 'Mega Drive/Sonic.exe', 'c' * 64)
        cancel = Event()
        cancel.set()
        with patch.object(compiled_games, 'branded', side_effect=AssertionError('cancelled')):
            scan(self.inventory, [self.games], {}, cancel=cancel)
        self.assertEqual(self.inventory.snapshot(), [])

    def test_the_flag_is_never_saved_so_the_release_before_reads_the_list(self):
        marked(self.games / 'Mega Drive/Sonic.exe', 'c' * 64)
        scan(self.inventory, [self.games], {})
        saved = json.loads(self.inventory.path.read_text(encoding='utf-8'))['games'][0]
        self.assertNotIn('reportless', saved)
        self.assertEqual(set(saved), {field for field in asdict(self.inventory.snapshot()[0]) if field != 'custom_settings'})
        self.assertTrue(Inventory(self.inventory.path).snapshot()[0].reportless)

    def test_one_console_folder_name_per_machine(self):
        self.assertEqual(folder_system(Path('X/Master System')), 'sms')
        self.assertEqual(folder_system(Path('X/game boy advance')), 'gba')
        self.assertIsNone(folder_system(Path('X/Light guns')))
        self.assertTrue(compiled_games.branded(unmarked(self.root / 'a.exe')))
        self.assertFalse(compiled_games.branded(unmarked(self.root / 'b.exe', notice=False)))
        # A notice cut by the read chunk is still found.
        split = self.root / 'c.exe'
        split.write_bytes(b'MZ' + b'\0' * 9 + b'RetroRecomp')
        self.assertTrue(compiled_games.branded(split, chunk=16))


class Removal(Scratch):
    def test_delete_game_proves_a_reportless_row_from_its_marker(self):
        exe = marked(self.games / 'Mega Drive/Sonic.exe', 'c' * 64)
        scan(self.inventory, [self.games], {})
        game = self.inventory.snapshot()[0]
        self.assertEqual(game_removal.plan(game, [self.games]).files, [exe])
        exe.write_bytes(b'MZ another game')                                  # replaced since the scan: not this game
        with self.assertRaises(game_removal.Refused):
            game_removal.plan(game, [self.games])


class Labels(unittest.TestCase):
    def game(self, **fields):
        return compiled_games.Game('C:/G/Sonic.exe', 'md', 'c' * 64, 'Sonic', **fields)

    def test_the_conversion_column_and_the_review_filter(self):
        self.assertEqual(game_status(self.game()), 'game_reportless')
        self.assertEqual(game_status(self.game(status='covered')), 'game_reportless')
        self.assertEqual(game_status(self.game(status='missing')), 'game_missing')       # its own word wins
        self.assertEqual(game_status(self.game(report='C:/G/datas/reports/x/conversion-report.json')), 'game_no_hints')
        self.assertTrue(attention(self.game()))
        self.assertFalse(attention(self.game(report='r')))

    def test_the_status_line_names_three_files_then_an_ellipsis(self):
        tr = lambda key, **values: key + ''.join(f'|{name}={value}' for name, value in values.items())
        self.assertEqual(reportless_note(tr, 0, []), '')
        note = reportless_note(tr, 2, [Path(f'/G/Master System/{n}.exe') for n in 'ABCD'])
        self.assertIn('reportless_listed|count=2', note)
        self.assertIn('reportless_unlisted|count=4|names=A.exe, B.exe, C.exe, \u2026', note)
        self.assertIn(str(Path('datas', 'reports')), note)


class InTheCollection(Scratch):
    """Scan games from the window: the row, its Conversion word, the status line and the detail line."""
    def setUp(self):
        super().setUp()
        from tools.gui_patching import keep_window_data_in, patch_gui
        from tests.tk_cleanup import release_tk
        release_tk(self)
        keep_window_data_in(self, self.root / 'datas')
        try:
            self.tk = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        self.tk.withdraw()
        self.addCleanup(self.tk.destroy)
        from retrorecomp.gui import Application
        with patch_gui('load_preferences', return_value={'language': 'fr'}), \
                patch_gui('preferred_games_root', return_value=(self.games, False)):
            self.app = Application(self.tk)
        self.app.compiled_inventory = self.inventory
        with patch('retrorecomp.compiled_games_view.CompiledGamesView.scan'):
            self.app.toggle_compiled_games()
        self.tk.update()
        self.view = self.app.compiled_view
        self.view.inventory = self.inventory
        roots = patch('retrorecomp.compiled_games_view.default_roots', return_value=[self.games])
        roots.start()
        self.addCleanup(roots.stop)

    def test_scan_lists_the_copy_and_names_what_it_cannot_list(self):
        marked(self.games / 'Mega Drive/Sonic.exe', 'c' * 64)
        unmarked(self.games / 'Master System/Operation Wolf.exe')
        self.view.scan()
        deadline = time.monotonic() + 30
        while self.view.running and time.monotonic() < deadline:
            self.tk.update()
            time.sleep(0.01)
        self.tk.update()
        self.assertFalse(self.view.running)
        [(row, game)] = self.view.rows.items()
        self.assertEqual(game.title, 'Sonic')
        self.assertEqual(self.view.table.item(row, 'values')[-1], 'Rapport absent')
        self.assertIn('reportless', self.view.table.item(row, 'tags'))
        status = self.view.status.get()
        self.assertIn('1 jeux listés sans leur rapport', status)
        self.assertIn('Operation Wolf.exe', status)
        self.assertIn(str(Path('datas', 'reports')), status)
        self.view.table.selection_set(row)
        self.tk.update()
        self.assertIn('seul l’exécutable a été copié', self.view.detail.get())


if __name__ == '__main__':
    unittest.main()
