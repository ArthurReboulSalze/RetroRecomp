"""The bundles in the window's list (retrorecomp/bundle_files.py, ui_bridge_bundles.py): found, planned, made, renamed, deleted.
The « games » are the marked files of tests/test_bundle.py and the launcher a stand-in: no ROM, no compiler, no program started."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from retrorecomp import bundle, bundle_files, bundle_format, game_presence, ui_bridge
from retrorecomp.compiled_games import Game
from retrorecomp.game_removal import Refused
from retrorecomp.i18n import tr
from retrorecomp.platforms import target_id
from tests.bridge_host import bridge, events
from tests.test_bundle import fake_report, publish, sha

SUFFIX = '.exe' if os.name == 'nt' else ''
GAME_FILE = 'Alpha' if os.name == 'nt' else 'Alpha.exe'         # the name that meets the file of the game « Alpha »


class Bench(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.home = self.root / 'SG-1000'
        self.home.mkdir()
        self.launcher = self.root / 'launcher.exe'
        self.launcher.write_bytes(b'MZ not a real launcher' * 40)
        for patched in (patch.object(bundle, 'ensure_launcher', return_value=self.launcher),
                        patch.object(bundle, 'launcher_check'), patch.object(bundle_files, 'launcher_check')):
            patched.start()
            self.addCleanup(patched.stop)
        self.listed = {}
        self.owner = bridge(compiled_inventory=Mock(roots=[str(self.root)], games=self.listed, snapshot=lambda: list(self.listed.values())),
                            game_process=None, played=None, line=None, games_running=False)
        self.owner.game = lambda key: self.listed[key]
        self.owner.output_folders = lambda: [self.root]
        self.owner.bundles_setup()

    def game(self, name, folder=None, **changes) -> str:
        """A published « game » in the list; its key."""
        exe, report = publish(folder or self.home, name, **changes)
        game = Game(str(exe), changes.get('system', 'sg1000'), sha(name.encode()), name, report=str(report), target=target_id(), status='no_hints')
        self.listed[game.key] = game
        return game.key

    def make(self, name='Box', games=('Alpha', 'Beta')) -> str:
        return self.owner.op_bundle_make(name, [self.game(title) for title in games])['key']

    def names(self):
        return sorted(row.title for row in self.owner.bundles.values())


class Making(Bench):
    def test_the_plan_gives_the_order_the_reasons_and_a_free_name(self):
        keys = [self.game('Beta'), self.game('Old', bundle_home=None), self.game('Alpha')]
        plan = self.owner.op_bundle_plan(keys)
        self.assertEqual([(game['title'], game['refused']) for game in plan['games']],
                         [('Beta', ''), ('Old', 'bundle_refused_old'), ('Alpha', '')])
        self.assertEqual((plan['machine'], plan['name']), ('SG-1000', 'SG-1000 Bundle'))
        self.assertEqual(plan['games'][0]['size'], (self.home / 'Beta.exe').stat().st_size)
        self.make('SG-1000 Bundle')
        self.assertEqual(self.owner.op_bundle_plan(keys)['name'], 'SG-1000 Bundle 2')       # never a name that would replace one
        self.owner.language = 'fr'
        self.assertEqual(self.owner.op_bundle_plan(keys)['name'], 'Coffret SG-1000')

    def test_nothing_that_can_go_in_still_gives_a_card(self):
        plan = self.owner.op_bundle_plan([self.game('Old', bundle_home=None), self.game('Nes', system='nes')])
        self.assertTrue(all(game['refused'] for game in plan['games']))
        self.assertEqual((plan['name'], plan['icon']), ('', None))

    def test_the_name_says_what_it_meets(self):
        key = self.game('Alpha')
        self.make('Box')
        for name, state in (('Free', ''), ('Box', 'bundle_replaces'), (GAME_FILE, 'bundle_name_taken'), ('  ', 'bundle_name_bad')):
            self.assertEqual(self.owner.op_bundle_name(key, name), {'name': name, 'state': state})
            self.assertTrue(not state or tr(state, 'en') != state)

    def test_a_bundle_made_joins_the_list_with_its_games_in_order(self):
        keys = [self.game('Beta'), self.game('Alpha'), self.game('Old', bundle_home=None)]
        made = self.owner.op_bundle_make('My games', keys)
        self.assertEqual((made['name'], made['titles'], made['machine']), ('My games', ['Beta', 'Alpha'], 'SG-1000'))
        self.assertEqual(made['refused'], [{'title': 'Old', 'reason': 'bundle_refused_old'}])
        record, = self.owner.bundle_records()
        self.assertEqual((record['key'], record['title'], record['status'], record['bundle'], record['system']),
                         (made['key'], 'My games', 'bundle', ['Beta', 'Alpha'], 'sg1000'))
        self.assertEqual(len(events(self.owner, 'games_changed')), 1)
        self.assertTrue(all((self.home / f'{name}.exe').is_file() for name in ('Alpha', 'Beta', 'Old')))
        self.assertIn('My games', '\n'.join(self.owner.lines))

    def test_a_games_folder_behind_a_link_keeps_the_path_of_the_list(self):
        link = self.root / 'Linked'
        if os.name == 'nt':
            import _winapi
            _winapi.CreateJunction(str(self.home), str(link))
            self.addCleanup(os.rmdir, link)
        else:
            link.symlink_to(self.home, target_is_directory=True)
        made = self.owner.op_bundle_make('Box', [self.game('Alpha', link), self.game('Beta', link)])
        self.assertEqual(made['key'], os.path.normcase(link / ('Box' + SUFFIX)))
        self.assertEqual(self.owner.bundles[made['key']].titles(), ['Alpha', 'Beta'])
        # the same folder by its two paths is one folder
        plan = self.owner.op_bundle_plan([self.game('Gamma', link), self.game('Delta')])
        self.assertEqual([game['refused'] for game in plan['games']], ['', ''])

    def test_only_a_player_who_was_told_replaces_one(self):
        key = self.make('Box')
        before = Path(key).read_bytes()
        keys = [self.game('Gamma'), self.game('Alpha')]
        self.assertEqual(self.owner.op_bundle_make('Box', keys), {'exists': True})
        self.assertEqual(Path(key).read_bytes(), before)
        self.owner.op_bundle_make('Box', keys, replace=True)
        self.assertEqual(self.owner.bundles[key].titles(), ['Gamma', 'Alpha'])
        self.assertEqual(self.names(), ['Box'])

    def test_a_bundle_among_the_rows_is_left_out(self):
        key = self.make()
        plan = self.owner.op_bundle_plan([self.game('Alpha'), key, self.game('Beta')])
        self.assertEqual([game['refused'] for game in plan['games']], ['', 'bundle_refused_bundle', ''])

    def test_a_refusal_is_said_in_the_players_language(self):
        self.owner.language = 'fr'
        with self.assertRaises(ValueError) as caught:
            self.owner.op_bundle_make('Box', [self.game('Alpha')])
        self.assertEqual(str(caught.exception), tr('bundle_too_few', 'fr'))


class Finding(Bench):
    def test_those_beside_the_games_and_under_the_games_folders_are_found_the_damaged_ones_not(self):
        self.make('Box')
        (self.home / 'Broken.exe').write_bytes(Path(next(iter(self.owner.bundles))).read_bytes()[:-40])
        (self.home / 'Notes.txt').write_bytes(b'text')
        self.listed.clear()                                 # its single games all left the list: found by the folder's own look
        fresh = bundle_files.Finder().look(bundle_files.game_folders([], [self.root]))
        self.assertEqual([row.title for row in fresh.values()], ['Box'])

    def test_a_file_already_read_is_not_opened_again(self):
        self.make('Box')
        with patch.object(bundle_format, 'is_bundle', side_effect=AssertionError('read again')):
            self.assertFalse(self.owner.look_for_bundles())
        self.assertEqual(self.names(), ['Box'])

    def test_deleted_beside_the_window_it_leaves_its_drive_away_it_stays(self):
        key = self.make('Box')
        row = self.owner.bundles[key]
        with patch('retrorecomp.compiled_games.gone', return_value=False), patch.object(bundle_files.Finder, 'folder', return_value=[]):
            self.owner.look_for_bundles()
        self.assertEqual(self.owner.bundle_records()[0]['status'], 'missing')
        self.assertTrue(self.owner.bundles_told([row], {row.executable: game_presence.THERE}))
        self.assertEqual(self.owner.bundle_records()[0]['status'], 'bundle')
        self.assertFalse(self.owner.bundles_told([row], {row.executable: game_presence.THERE}))
        self.assertTrue(self.owner.bundles_told([row], {row.executable: game_presence.GONE}))
        self.assertEqual(self.owner.bundle_records(), [])
        self.owner.look_for_bundles()
        self.assertEqual(self.names(), ['Box'])
        Path(key).unlink()
        self.assertTrue(self.owner.look_for_bundles())
        self.assertEqual(self.names(), [])

    def test_the_first_list_does_not_wait_for_the_look(self):
        self.make('Box')
        self.owner.bundles, self.owner.bundles_looked = {}, False
        self.owner.channel.reset_mock()
        self.owner.bundles_first_look()
        deadline = time.monotonic() + 10
        while not events(self.owner, 'games_changed') and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertEqual(self.names(), ['Box'])
        self.owner.channel.reset_mock()
        self.owner.bundles_first_look()
        self.assertEqual(events(self.owner, 'games_changed'), [])


class Renaming(Bench):
    def test_its_file_its_name_and_its_folder_change_its_games_do_not(self):
        key = self.make('Box')
        row = self.owner.bundles[key]
        (row.data / 'last.txt').write_text('Beta.exe', encoding='utf-8')
        before = bundle_format.read(row.executable)
        stored = [bundle_format.cover_bytes(row.executable, game) for game in before.games]
        new = self.owner.op_bundle_rename(key, 'My games')['key']
        path = self.home / ('My games' + SUFFIX)
        self.assertEqual((Path(new), Path(key).exists(), row.data.exists()), (Path(os.path.normcase(path)), False, False))
        after = bundle_format.verify(path)
        self.assertEqual((after.manifest['name'], after.folder), ('My games', bundle.folder_name('My games')))
        self.assertEqual([game.sha256 for game in after.games], [game.sha256 for game in before.games])
        self.assertEqual([bundle_format.cover_bytes(path, game) for game in after.games], stored)
        renamed = self.owner.bundles[new]
        self.assertEqual((renamed.data / 'last.txt').read_text(encoding='utf-8'), 'Beta.exe')
        self.assertIn('My games', (renamed.data / 'bundle.json').read_text(encoding='utf-8'))
        self.assertEqual([item.name for item in renamed.data.parent.iterdir()], [renamed.data.name])        # no staging left
        self.assertEqual(self.names(), ['My games'])

    def test_a_name_in_use_a_bad_one_and_an_open_bundle_are_refused(self):
        key = self.make('Box')
        self.make('Other')
        before = Path(key).read_bytes()
        (self.home / ('Taken' + SUFFIX)).write_bytes(b'any file of the player')
        for name, reason in (('Other', 'bundle_name_used'), ('Taken', 'bundle_name_used'), (' ', 'bundle_name_bad')):
            with self.assertRaises(ValueError) as caught:
                self.owner.op_bundle_rename(key, name)
            self.assertEqual(str(caught.exception), tr(reason, 'en'))
        with patch.object(bundle_files, 'is_open', return_value=True), self.assertRaises(ValueError) as caught:
            self.owner.op_bundle_rename(key, 'New')
        self.assertEqual(str(caught.exception), tr('bundle_busy', 'en'))
        self.assertEqual((Path(key).read_bytes(), self.names()), (before, ['Box', 'Other']))

    def test_one_started_while_its_copy_was_checked_is_left_as_it_was(self):
        key = self.make('Box')
        before = Path(key).read_bytes()
        with patch.object(bundle_files, 'is_open', side_effect=[False, True]), self.assertRaises(ValueError) as caught:
            self.owner.op_bundle_rename(key, 'New')
        self.assertEqual(str(caught.exception), tr('bundle_busy', 'en'))
        self.assertEqual((Path(key).read_bytes(), self.names()), (before, ['Box']))
        self.assertFalse((self.home / ('New' + SUFFIX)).exists())

    def test_only_its_capitals(self):
        key = self.make('Box')
        self.owner.op_bundle_rename(key, 'BOX')
        self.assertEqual([path.name for path in self.home.iterdir() if path.name.lower().startswith('box')], ['BOX' + SUFFIX])
        self.assertEqual(self.names(), ['BOX'])

    def test_a_copy_made_by_hand_keeps_the_folder_they_shared(self):
        key = self.make('Box')
        shutil.copyfile(key, self.home / ('Copy' + SUFFIX))
        self.owner.look_for_bundles()
        data = self.owner.bundles[key].data
        self.owner.op_bundle_rename(key, 'New')
        self.assertTrue((data / 'bundle.json').is_file())
        self.assertEqual(self.names(), ['Copy', 'New'])

    def test_a_launcher_that_refuses_the_renamed_file_leaves_the_old_one(self):
        key = self.make('Box')
        with patch.object(bundle_files, 'launcher_check', side_effect=bundle.BundleRefused('bundle_check_failed', 'exit 1')):
            with self.assertRaises(ValueError):
                self.owner.op_bundle_rename(key, 'New')
        self.assertEqual(self.names(), ['Box'])
        self.assertTrue(bundle_format.verify(key))


class Deleting(Bench):
    def test_the_bundle_and_its_folder_go_the_games_and_their_saves_stay(self):
        key = self.make('Box')
        saves = self.home / 'datas' / 'games' / 'Alpha.exe'
        saves.mkdir(parents=True)
        (saves / 'save.dat').write_bytes(b'save')
        data = self.owner.bundles[key].data
        plan = self.owner.op_bundle_delete_plan([key])
        self.assertEqual([Path(path).name for path in plan['plans'][0]['files']], ['Box' + SUFFIX, data.name])
        self.assertTrue(Path(key).is_file(), 'nothing goes before the answer')
        with patch('retrorecomp.game_removal.trash_available', return_value=False):
            self.owner.op_bundle_delete_plan([key])
            done = self.owner.op_bundle_delete()
        self.assertEqual(done, {'done': 1, 'errors': []})
        self.assertFalse(Path(key).exists() or data.exists())
        self.assertTrue((saves / 'save.dat').is_file() and all((self.home / f'{name}.exe').is_file() for name in ('Alpha', 'Beta')))
        self.assertEqual(self.names(), [])
        self.assertEqual(self.owner.op_bundle_delete(), {'done': 0, 'errors': []}, 'a plan serves once')

    def test_an_open_one_is_refused_a_copy_keeps_the_shared_folder(self):
        key = self.make('Box')
        with patch.object(bundle_files, 'is_open', return_value=True), self.assertRaises(ValueError):
            self.owner.op_bundle_delete_plan([key])
        shutil.copyfile(key, self.home / ('Copy' + SUFFIX))
        self.owner.look_for_bundles()
        self.assertEqual(len(self.owner.op_bundle_delete_plan([key])['plans'][0]['files']), 1)
        both = self.owner.op_bundle_delete_plan(list(self.owner.bundles))
        self.assertTrue(all(len(item['files']) == 2 for item in both['plans']))

    def test_never_a_game_nor_anything_outside_the_output_folders(self):
        key = self.make('Box')
        row = self.owner.bundles[key]
        with self.assertRaises(Refused):
            bundle_files.removal(row, [self.root / 'Elsewhere'])
        Path(key).write_bytes((self.home / 'Alpha.exe').read_bytes())       # a game took the bundle's name since
        with self.assertRaises(Refused):
            bundle_files.removal(row, [self.root])
        self.assertEqual(self.owner.op_bundle_delete_plan([key])['refused'], ['Box'])

    def test_deleting_a_game_with_its_saves_names_the_bundles_that_use_them(self):
        self.make('Box')
        alpha = next(game for game in self.listed.values() if game.title == 'Alpha')
        elsewhere = self.root / 'Other'
        elsewhere.mkdir()
        twin = self.listed[self.game('Alpha', folder=elsewhere)]
        self.assertEqual((self.owner.bundles_with([alpha]), self.owner.bundles_with([twin])), (['Box'], []))


@unittest.skipUnless(os.name == 'nt', 'the icon of a file is a Windows resource')
class Icon(unittest.TestCase):
    def test_an_icon_replaced_after_the_build_is_the_one_read(self):
        # apply_icon leaves the icons of the build in the file, named by no group: the window showed them (24 December 2026)
        from io import BytesIO
        from PIL import Image
        from retrorecomp.game_details import pe_icon
        from retrorecomp.scummvm_export import apply_icon
        with tempfile.TemporaryDirectory() as folder:
            exe = Path(folder) / 'program.exe'
            shutil.copyfile(Path(sys.base_prefix) / 'python.exe', exe)          # any program with an icon group
            first = pe_icon(exe)
            icon = Path(folder) / 'new.ico'
            Image.new('RGBA', (256, 256), (200, 20, 20, 255)).save(icon, format='ICO', sizes=[(256, 256), (32, 32)])
            self.assertTrue(apply_icon(exe, icon))
            read = pe_icon(exe)
            self.assertNotEqual(read, first)
            with Image.open(BytesIO(read)) as image:
                self.assertEqual((image.size, image.convert('RGB').getpixel((9, 9))), ((256, 256), (200, 20, 20)))


class Lock(unittest.TestCase):
    def test_a_launcher_that_runs_holds_its_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertFalse(bundle_files.is_open(Path(folder)))
            lock = Path(folder) / 'launcher.lock'
            lock.write_bytes(b'')
            self.assertFalse(bundle_files.is_open(Path(folder)))
            # as bundle_launcher.c takes it, in another process
            held = ('import ctypes,sys\nk=ctypes.WinDLL("kernel32")\nk.CreateFileW.restype=ctypes.c_void_p\n'
                    'k.CreateFileW.argtypes=[ctypes.c_wchar_p,ctypes.c_uint32,ctypes.c_uint32,ctypes.c_void_p,ctypes.c_uint32,ctypes.c_uint32,ctypes.c_void_p]\n'
                    'h=k.CreateFileW(sys.argv[1],0xC0000000,0,None,4,0x80,None)\n' if os.name == 'nt' else
                    'import fcntl,sys\nh=open(sys.argv[1],"r+b")\nfcntl.lockf(h,fcntl.LOCK_EX|fcntl.LOCK_NB)\n')
            with subprocess.Popen([sys.executable, '-c', held + 'print("held",flush=True)\nsys.stdin.read()', str(lock)], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)) as other:
                self.assertEqual(other.stdout.readline().strip(), b'held')
                self.assertTrue(bundle_files.is_open(Path(folder)))
                other.stdin.close()
                other.wait(20)
            self.assertFalse(bundle_files.is_open(Path(folder)))


class Window(Bench):
    def test_the_list_holds_the_games_then_the_bundles(self):
        key = self.make('Box')
        owner = self.owner
        owner.compiled_inventory.gun_games = lambda games: set()
        records = owner.games_records()
        self.assertEqual(records[-1]['key'], key)
        self.assertEqual(len(records), 3)

    def test_a_bundle_is_played_without_settings_and_not_counted_as_a_game(self):
        key = self.make('Box')
        owner = self.owner
        owner.played_memory, owner.op_games_refresh = Mock(), Mock()
        with patch('retrorecomp.device_settings.share_devices'), patch('retrorecomp.ui_bridge_games.append_bridge_log'), \
                patch('retrorecomp.game_logs.new_game_log', return_value=None), patch('retrorecomp.ui_bridge_games.subprocess.Popen') as started:
            started.return_value.wait.return_value = 0
            self.assertEqual(owner.op_play(key), {'started': True})
            deadline = time.monotonic() + 10
            while not events(owner, 'played') and time.monotonic() < deadline:
                time.sleep(0.01)
        self.assertEqual(Path(started.call_args.args[0][0]), Path(self.owner.bundles[key].executable))
        self.assertNotIn('RETRO_RECOMP_SETTINGS', started.call_args.kwargs['env'])
        owner.played_memory.assert_not_called()
        owner.op_games_refresh.assert_not_called()

    def test_its_card_is_its_icon_or_its_covers_stacked(self):
        from io import BytesIO
        from PIL import Image
        stream = BytesIO()
        Image.new('RGB', (40, 60), (200, 20, 20)).save(stream, 'PNG')
        with patch.object(bundle, 'game_icon', side_effect=lambda path: stream.getvalue() if Path(path).stem in ('Alpha', 'Beta') else None):
            key = self.make('Box')
            with patch.object(bundle_files, 'describe', side_effect=AssertionError):
                self.owner.op_card(key, 'en')
                deadline = time.monotonic() + 10
                while not events(self.owner, 'card') and time.monotonic() < deadline:
                    time.sleep(0.01)
        card, = events(self.owner, 'card')
        self.assertEqual((card['key'], card['metadata']), (key, {}))
        self.assertTrue(Path(card['cover']).is_file())

    def test_the_machines_that_can_have_bundles_are_their_profiles_word(self):
        from retrorecomp.systems import PROFILES
        self.assertIn("'bundles': bool(profile.bundle_home)", Path(ui_bridge.__file__).read_text(encoding='utf-8'))
        self.assertTrue(any(profile.bundle_home for profile in PROFILES))


if __name__ == '__main__':
    unittest.main()
