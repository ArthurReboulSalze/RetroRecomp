"""Folder icons (retrorecomp/folder_icons.py): the games folder and each machine's folder show Retro-Recomp's pictures in the file
manager. Scratch folders only; no network (the machine's picture is replaced), no window. On Windows one test reads back what the shell
draws, with a positive control; on every system the files and marks are checked, the other system's branch by `platform=`."""
import ast
import contextlib
import io
import json
import os
import types
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

from PIL import Image

from retrorecomp import cli_commands, folder_icons
from retrorecomp.paths import load_preferences, save_preferences

# the option switched on by the player, as a settings file of 1.21 says it
ON = {'folder_icons': True, folder_icons.REVISION: 1}

CARTRIDGE = io.BytesIO()
Image.new('RGBA', (300, 200), (30, 60, 200, 255)).save(CARTRIDGE, format='PNG')
CARTRIDGE = CARTRIDGE.getvalue()
OTHER = io.BytesIO()
Image.new('RGBA', (300, 200), (200, 60, 30, 255)).save(OTHER, format='PNG')
OTHER = OTHER.getvalue()
APP_ICO = io.BytesIO()
Image.new('RGBA', (64, 64), (20, 160, 20, 255)).save(APP_ICO, format='ICO', sizes=[(16, 16), (64, 64)])
APP_ICO = APP_ICO.getvalue()
EXPECTED_INI = '[.ShellClassInfo]\r\nIconResource=datas\\{name},0\r\n'
ROOT = Path(__file__).resolve().parents[1]
SYSTEM = 0x4
HIDDEN = 0x2


def attributes(path) -> int:
    if sys.platform != 'win32':
        return 0
    import ctypes
    return ctypes.WinDLL('kernel32').GetFileAttributesW(str(path))


def clear(folder: Path) -> None:
    """Scratch cleanup on Windows: our folders are marked system and their desktop.ini hidden."""
    if sys.platform == 'win32':
        subprocess.run(['attrib', '-r', '-s', '-h', str(folder) + '\\*', '/s', '/d'], capture_output=True, check=False)


def link(path: Path, target: Path) -> None:
    """A junction on Windows, a symbolic link elsewhere; the test is skipped where neither can be made."""
    if sys.platform == 'win32':
        made = subprocess.run(['cmd', '/c', 'mklink', '/J', str(path), str(target)], capture_output=True, check=False)
        if made.returncode:
            raise unittest.SkipTest('no junction here')
    else:
        os.symlink(target, path, target_is_directory=True)


def unlink(path: Path) -> None:
    """Take a link away without touching what it points to: a symbolic link is a file, a junction a folder."""
    if path.is_symlink():
        os.unlink(path)
    elif path.exists():
        os.rmdir(path)


def apply(root, **options):
    return folder_icons.apply(root, **{'online': True, **options})


def after(games, **options):
    return folder_icons.after_conversions(games, **{'online': True, **options})


def files(folder: Path):
    return sorted(str(path.relative_to(folder)) for path in folder.rglob('*') if path.is_file())


class Fixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.addCleanup(lambda: clear(Path(self.temp.name)))
        self.base = Path(self.temp.name).resolve()
        self.root = self.base / 'Games'
        for name in ('Master System', 'Neo Geo'):                      # two machine folders that hold an export
            (self.root / name / 'datas').mkdir(parents=True)
            (self.root / name / 'datas' / 'Retro-Recomp.ini').write_text('[Interface]\n', encoding='utf-8')
        (self.root / 'Game Boy').mkdir()                                 # a machine's name, nothing of ours in it
        (self.root / 'Hacks').mkdir()                                    # the player's own
        self.preferences = {'output': str(self.root), 'custom_output': True, **ON}
        self.pictures_asked = []
        self.picture = patch.object(folder_icons, '_machine_picture', self.ask_picture)
        self.assets = patch.object(folder_icons, '_asset', lambda name: APP_ICO if name.endswith('.ico') else CARTRIDGE)
        self.desktop = patch.object(folder_icons, '_desktops', lambda: {'kde', 'gnome'})
        for item in (self.picture, self.assets, self.desktop):
            item.start()
            self.addCleanup(item.stop)

    def ask_picture(self, system, online):
        self.pictures_asked.append((system, online))
        return CARTRIDGE

    def pictures(self, folder, pattern='*.ico'):
        return sorted(path.name for path in (folder / 'datas').glob(pattern))


class WindowsFiles(Fixture):
    """What is written for Windows, checked on any system (the attribute calls only act on Windows)."""

    def test_the_games_folder_and_the_machine_folders_that_hold_an_export_are_marked(self):
        report = apply(self.root, platform='win32')
        self.assertEqual(sorted(path.name for path in report.marked), ['Games', 'Master System', 'Neo Geo'])
        for folder in (self.root, self.root / 'Master System'):
            ini = folder / 'desktop.ini'
            picture = self.pictures(folder)
            self.assertEqual(len(picture), 1)
            self.assertRegex(picture[0], r'^folder-[0-9a-f]{8}\.ico$')
            self.assertEqual(ini.read_bytes().decode('utf-16'), EXPECTED_INI.format(name=picture[0]))
            if sys.platform == 'win32':
                self.assertEqual(attributes(ini) & (SYSTEM | HIDDEN), SYSTEM | HIDDEN)
                self.assertTrue(attributes(folder) & SYSTEM)
        for name in ('Hacks', 'Game Boy'):                       # the player's own folders, and a machine's name with nothing of ours
            self.assertEqual(os.listdir(self.root / name), [])
        with Image.open(self.root / 'Master System' / 'datas' / self.pictures(self.root / 'Master System')[0]) as icon:
            self.assertEqual(sorted(icon.ico.sizes()), [(n, n) for n in folder_icons.FRAMES])
        self.assertTrue((self.root / 'Master System' / 'datas' / 'Retro-Recomp.ini').is_file())

    def test_a_second_pass_changes_nothing_and_draws_nothing(self):
        apply(self.root, platform='win32')
        before = {path: path.stat().st_mtime_ns for path in self.root.rglob('*') if path.is_file()}
        with patch.object(folder_icons, '_ico', side_effect=AssertionError('drawn again')):
            report = apply(self.root, platform='win32')
        self.assertEqual((len(report.marked), len(report.current)), (0, 3))
        self.assertEqual(before, {path: path.stat().st_mtime_ns for path in self.root.rglob('*') if path.is_file()})

    def test_a_desktop_ini_that_is_not_ours_stays_exactly_as_it_is(self):
        theirs = '[.ShellClassInfo]\r\nIconResource=C:\\Windows\\System32\\shell32.dll,12\r\n'.encode('utf-16')
        folder = self.root / 'Neo Geo'
        for text in (theirs, b'[.ShellClassInfo]\r\nIconResource=datas\\folder-0123abcd.ico,0\r\nInfoTip=mine\r\n'):
            (folder / 'desktop.ini').write_bytes(text)
            report = apply(self.root, platform='win32')
            self.assertEqual([path.name for path in report.foreign], ['Neo Geo'])
            self.assertEqual((folder / 'desktop.ini').read_bytes(), text)
            self.assertEqual(self.pictures(folder), [])
            folder_icons.remove(self.root, platform='win32')
            self.assertEqual((folder / 'desktop.ini').read_bytes(), text)          # switching off never touches it
            (folder / 'desktop.ini').unlink()

    def test_switching_off_takes_ours_away_and_nothing_else_not_even_an_empty_datas(self):
        before = files(self.root)
        folders = sorted(path.name for path in self.root.iterdir())
        apply(self.root, platform='win32')
        (self.root / 'Master System' / 'Mario.exe').write_bytes(b'MZ')
        (self.root / 'Master System' / 'datas' / 'mine.ico').write_bytes(b'x')           # a file of the player's, same folder
        report = folder_icons.remove(self.root, platform='win32')
        self.assertEqual(sorted(path.name for path in report.removed), ['Games', 'Master System', 'Neo Geo'])
        self.assertEqual(files(self.root), sorted(before + ['Master System\\Mario.exe', 'Master System\\datas\\mine.ico']
                                                  if os.sep == '\\' else before + ['Master System/Mario.exe', 'Master System/datas/mine.ico']))
        self.assertEqual(sorted(path.name for path in self.root.iterdir()), folders)       # no `Games\datas` left behind
        self.assertEqual(folder_icons.remove(self.root, platform='win32').removed, [])

    def test_a_new_picture_gets_a_new_name_and_the_old_one_goes(self):
        apply(self.root, platform='win32')
        first = self.pictures(self.root / 'Neo Geo')
        with patch.object(folder_icons, '_machine_picture', lambda system, online: OTHER):
            report = apply(self.root, platform='win32')
        second = self.pictures(self.root / 'Neo Geo')
        self.assertEqual(len(second), 1)
        self.assertNotEqual(first, second)
        self.assertEqual(len(report.marked), 2)
        self.assertIn(second[0], (self.root / 'Neo Geo' / 'desktop.ini').read_bytes().decode('utf-16'))

    def test_without_a_picture_the_folder_waits_and_nothing_fails(self):
        with patch.object(folder_icons, '_machine_picture', lambda system, online: None):
            report = apply(self.root, platform='win32')
        self.assertEqual(sorted(path.name for path in report.waiting), ['Master System', 'Neo Geo'])
        self.assertEqual([path.name for path in report.marked], ['Games'])
        self.assertFalse((self.root / 'Master System' / 'desktop.ini').exists())

    def test_a_folder_that_cannot_be_written_is_left_quietly_and_the_others_still_get_theirs(self):
        real = folder_icons._write

        def refuse(path, data):
            if 'Master System' in str(path):
                raise PermissionError('read-only share')
            real(path, data)
        with patch.object(folder_icons, '_write', refuse):
            report = apply(self.root, platform='win32')
        self.assertEqual(report.stopped[0].name, 'Master System')                             # the first refusal is the one reported
        self.assertIn('PermissionError', report.stopped[1])
        self.assertEqual([path.name for path in report.marked], ['Neo Geo', 'Games'])

    def test_what_is_not_a_games_folder_gets_nothing(self):
        other = self.base / 'Elsewhere'
        (other / 'Pictures').mkdir(parents=True)
        self.assertEqual(apply(other, platform='win32').marked, [])
        self.assertEqual(os.listdir(other), ['Pictures'])

    # B2: the root of a drive or of a share
    def test_the_root_of_a_drive_or_a_share_is_never_marked_but_its_machine_folders_are_and_off_finds_them(self):
        apply(self.root, platform='win32')                                      # as a folder that is no root: all three marked
        top = patch.object(folder_icons, '_is_top', lambda root: root == self.root)
        with top:
            removed = folder_icons.remove(self.root, platform='win32')
            self.assertEqual(sorted(path.name for path in removed.removed), ['Master System', 'Neo Geo'])
            self.assertTrue((self.root / 'desktop.ini').exists())                  # the root's own mark is not looked for
            report = apply(self.root, platform='win32')
            self.assertEqual(sorted(path.name for path in report.marked + report.current), ['Master System', 'Neo Geo'])
            games = [(self.root / 'Master System' / 'a.exe', 'sms')]
            self.assertEqual([path.name for path in after(games, preferences=self.preferences, platform='win32').current], ['Master System'])
            folder_icons.remove(self.root, platform='win32')
        self.assertFalse((self.root / 'Master System' / 'desktop.ini').exists())
        folder_icons.remove(self.root, platform='win32')

    # B3: « off » is complete, and stops a pass in flight
    def test_off_goes_on_past_a_folder_that_refuses_and_the_next_off_finishes(self):
        apply(self.root, platform='win32')
        real = folder_icons._unmark_windows

        def locked(folder):
            if folder.name == 'Master System':
                raise PermissionError('desktop.ini is open elsewhere')
            return real(folder)
        with patch.object(folder_icons, '_unmark_windows', locked):
            report = folder_icons.remove(self.root, platform='win32')
        self.assertEqual(sorted(path.name for path in report.removed), ['Games', 'Neo Geo'])
        self.assertEqual(report.stopped[0].name, 'Master System')
        self.assertEqual([path.name for path in folder_icons.remove(self.root, platform='win32').removed], ['Master System'])

    def test_off_during_an_on_pass_ends_that_pass_at_its_next_folder(self):
        asked = []

        def picture(system, online):
            asked.append(system)
            if len(asked) == 1:
                folder_icons.stop_passes()                           # « off » is pressed while the first folder is being done
            return CARTRIDGE
        with patch.object(folder_icons, '_machine_picture', picture):
            report = apply(self.root, platform='win32')
        self.assertEqual(len(report.marked), 1)
        self.assertFalse((self.root / 'Neo Geo' / 'desktop.ini').exists())
        self.assertFalse((self.root / 'desktop.ini').exists())

    def test_a_pass_that_was_started_before_off_does_nothing_after_it(self):
        apply(self.root, platform='win32')
        started = folder_icons.generation()
        folder_icons.stop_passes()
        self.assertEqual(folder_icons.remove(self.root, platform='win32', generation=started).removed, [])      # nor a removal
        self.assertTrue((self.root / 'Neo Geo' / 'desktop.ini').exists())
        folder_icons.remove(self.root, platform='win32')
        self.assertEqual(apply(self.root, platform='win32', generation=started).marked, [])
        self.assertEqual(after([(self.root / 'Neo Geo' / 'a.exe', 'ng')], preferences=self.preferences, generation=started,
                               platform='win32').marked, [])
        self.assertFalse((self.root / 'Neo Geo' / 'desktop.ini').exists())

    # B4: the SYSTEM mark
    @unittest.skipUnless(sys.platform == 'win32', 'the attributes of Windows')
    def test_a_folder_that_was_system_before_us_is_left_as_it_is(self):
        folder = self.root / 'Neo Geo'
        subprocess.run(['attrib', '+s', str(folder)], check=True, capture_output=True)
        before = attributes(folder)
        report = apply(self.root, platform='win32')
        self.assertEqual([path.name for path in report.foreign], ['Neo Geo'])
        folder_icons.remove(self.root, platform='win32')
        self.assertEqual(attributes(folder), before)
        self.assertFalse((folder / 'desktop.ini').exists())

    def test_a_failed_clearing_of_the_mark_leaves_a_folder_the_next_off_still_knows_as_ours(self):
        apply(self.root, platform='win32')
        real = folder_icons._attributes

        def refuse(path, add=0, remove=0):
            if remove & SYSTEM and Path(path).name == 'Neo Geo':
                raise PermissionError('attributes')
            real(path, add, remove)
        with patch.object(folder_icons, '_attributes', refuse):
            report = folder_icons.remove(self.root, platform='win32')
        self.assertEqual(report.stopped[0].name, 'Neo Geo')
        self.assertTrue((self.root / 'Neo Geo' / 'desktop.ini').exists())                  # the .ini goes last
        self.assertEqual([path.name for path in folder_icons.remove(self.root, platform='win32').removed], ['Neo Geo'])
        self.assertFalse((self.root / 'Neo Geo' / 'desktop.ini').exists())

    # B5: links
    def test_a_machine_folder_that_is_a_link_gets_nothing_and_nothing_is_written_or_cleaned_through_it(self):
        elsewhere = self.base / 'other'
        (elsewhere / 'Mega Drive' / 'datas').mkdir(parents=True)
        (elsewhere / 'Mega Drive' / 'datas' / 'Retro-Recomp.ini').write_text('[Interface]\n', encoding='utf-8')
        apply(elsewhere, platform='win32')                                  # a folder of the player's own, marked by us once
        target = elsewhere / 'Mega Drive'
        self.assertTrue((target / 'desktop.ini').exists())
        link(self.root / 'Mega Drive', target)
        self.addCleanup(unlink, self.root / 'Mega Drive')
        before = files(target)
        self.assertEqual(folder_icons.mark_folder(self.root / 'Mega Drive', 'md', online=True, platform='win32'), 'foreign')
        self.assertEqual([path.name for path, _ in folder_icons.machine_folders(self.root)], ['Master System', 'Neo Geo'])
        self.assertEqual(sorted(path.name for path in apply(self.root, platform='win32').marked), ['Games', 'Master System', 'Neo Geo'])
        after([(self.root / 'Mega Drive' / 'a.exe', 'md')], preferences=self.preferences, platform='win32')
        folder_icons.remove(self.root, platform='win32')
        self.assertEqual(files(target), before)                             # not written, not cleaned

    def test_a_datas_that_is_a_link_is_not_written_through_either(self):
        elsewhere = self.base / 'Target'
        elsewhere.mkdir()
        shutil_rmtree = __import__('shutil').rmtree
        shutil_rmtree(self.root / 'Neo Geo' / 'datas')
        (self.root / 'Neo Geo' / 'datas').mkdir()
        os.rmdir(self.root / 'Neo Geo' / 'datas')
        link(self.root / 'Neo Geo' / 'datas', elsewhere)
        (elsewhere / 'Retro-Recomp.ini').write_text('[Interface]\n', encoding='utf-8')
        apply(self.root, platform='win32')
        self.assertEqual(os.listdir(elsewhere), ['Retro-Recomp.ini'])
        self.assertFalse((self.root / 'Neo Geo' / 'desktop.ini').exists())

    def test_off_never_cleans_through_a_datas_the_player_moved_and_linked_after_on(self):
        apply(self.root, platform='win32')
        datas, moved = self.root / 'Neo Geo' / 'datas', self.base / 'Moved'
        os.rename(datas, moved)
        link(datas, moved)
        self.addCleanup(unlink, datas)
        before = files(moved)
        self.assertTrue(any(name.endswith('.ico') for name in before))
        folder_icons.remove(self.root, platform='win32')
        self.assertEqual(files(moved), before)                                  # the picture is left where it is, not deleted through the link
        self.assertTrue(datas.exists())                                         # and the link itself stays, the games keep their saves

    # B6: two writers
    def test_two_passes_at_once_never_collide_and_a_players_tmp_file_is_never_ours(self):
        (self.root / 'Neo Geo' / 'desktop.ini.tmp').write_bytes(b'the player\'s')
        reports = []
        threads = [threading.Thread(target=lambda: reports.append(apply(self.root, platform='win32'))) for _ in range(6)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(60)
        self.assertEqual([report.stopped for report in reports], [None] * 6)
        self.assertEqual((self.root / 'Neo Geo' / 'desktop.ini.tmp').read_bytes(), b'the player\'s')
        self.assertEqual([name for name in files(self.root) if name.endswith('.tmp') and 'desktop.ini.tmp' not in name], [])

    def test_the_writer_gives_every_write_a_name_of_its_own(self):
        target = self.base / 'one.bin'
        names = []
        real = os.replace
        with patch('os.replace', lambda source, destination: names.append(Path(source).name) or real(source, destination)):
            for _ in range(5):
                folder_icons._write(target, b'x' * 100)
        self.assertEqual(len(set(names)), 5)
        self.assertNotIn('one.bin.tmp', names)
        self.assertEqual(sorted(path.name for path in self.base.glob('one.bin*')), ['one.bin'])


class Choice(Fixture):
    """Which folders, which games, which network."""

    def test_the_games_of_one_folder_are_done_once_and_the_games_folder_once(self):
        games = [(self.root / 'Master System' / f'{n}.exe', 'sms') for n in range(40)] + [(self.root / 'Neo Geo' / 'a.exe', 'ng')]
        calls = []
        real = folder_icons.mark_folder
        with patch.object(folder_icons, 'mark_folder', lambda folder, *a, **k: calls.append(folder.name) or real(folder, *a, **k)):
            after(games, preferences=self.preferences, platform='win32')
        self.assertEqual(sorted(calls), ['Games', 'Master System', 'Neo Geo'])
        self.assertEqual(len(self.pictures_asked), 2)

    def test_the_network_follows_the_players_choice_everywhere(self):
        for flag in (False, True):
            self.pictures_asked.clear()
            apply(self.root, online=flag, platform='win32')
            self.assertEqual({asked for _, asked in self.pictures_asked}, {flag})
        self.assertTrue(folder_icons.online({}))
        self.assertTrue(folder_icons.online({'online_cover': True}))
        self.assertFalse(folder_icons.online({'online_cover': False}))
        with self.assertRaises(TypeError):
            folder_icons.apply(self.root)                       # no default: a caller that forgets the choice fails loudly

    def test_an_emulators_folder_that_carries_a_machines_name_is_not_marked(self):
        emulators = self.base / 'Emulators'
        (emulators / 'Neo Geo').mkdir(parents=True)
        (emulators / 'Neo Geo' / 'NeoRAGEx.exe').write_bytes(b'MZ' + os.urandom(200))
        self.assertEqual(apply(emulators, platform='win32').marked, [])
        self.assertEqual(os.listdir(emulators), ['Neo Geo'])
        self.assertEqual(os.listdir(emulators / 'Neo Geo'), ['NeoRAGEx.exe'])

    def test_a_one_off_output_folder_is_never_marked(self):
        oneoff = self.base / 'try'
        (oneoff / 'Master System' / 'datas').mkdir(parents=True)
        report = after([(oneoff / 'Master System' / 'a.exe', 'sms')], preferences=self.preferences, platform='win32')
        self.assertEqual((report.marked, report.current), ([], []))
        self.assertEqual(files(oneoff), [])

    def test_the_games_folder_itself_is_the_configured_one_only(self):
        report = after([(self.root / 'Master System' / 'a.exe', 'sms')], preferences=self.preferences, platform='win32')
        self.assertEqual(sorted(path.name for path in report.marked), ['Games', 'Master System'])
        self.assertTrue((self.root / 'desktop.ini').exists())

    def test_the_games_folder_that_refuses_denies_no_machine_folder(self):
        real = folder_icons._write

        def refuse(path, data):
            if path.parent == self.root:
                raise PermissionError('read-only')
            real(path, data)
        with patch.object(folder_icons, '_write', refuse):
            report = apply(self.root, platform='win32')
        self.assertEqual(sorted(path.name for path in report.marked), ['Master System', 'Neo Geo'])
        self.assertEqual(report.stopped[0], self.root)

    def test_the_log_line_comes_once_for_a_folder(self):
        folder_icons._SAID.clear()
        report = folder_icons.Report(stopped=(Path('/games/Neo Geo'), 'PermissionError: x'))
        self.assertEqual(folder_icons.to_say(report), (str(Path('/games/Neo Geo')), 'PermissionError: x'))
        self.assertIsNone(folder_icons.to_say(report))
        self.assertIsNone(folder_icons.to_say(folder_icons.Report()))
        self.addCleanup(folder_icons._SAID.clear)

    def test_the_option_is_off_until_the_player_asks(self):
        self.assertIs(folder_icons.DEFAULT_ON, False)
        self.assertFalse(folder_icons.enabled({}))
        self.assertFalse(folder_icons.enabled({'folder_icons': True}))        # 1.20.0 saved it untouched: no choice
        self.assertTrue(folder_icons.enabled(ON))
        self.assertFalse(folder_icons.enabled({**ON, 'folder_icons': False}))

    def test_a_player_who_never_chose_gets_no_icon_from_a_conversion(self):
        preferences = {key: value for key, value in self.preferences.items() if key != 'folder_icons'}
        before = files(self.root)
        self.assertIsNone(after([(self.root / 'Master System' / 'a.exe', 'sms')], preferences=preferences, platform='win32'))
        self.assertIsNone(after([(self.root / 'Neo Geo' / 'a.exe', 'ng')], preferences=preferences, platform='linux'))
        self.assertEqual(files(self.root), before)

    def test_the_option_off_or_a_file_outside_a_machine_folder_does_nothing(self):
        exe = self.root / 'Master System' / 'Alex Kidd.exe'
        self.assertIsNone(after([(exe, 'sms')], preferences={**self.preferences, 'folder_icons': False}, platform='win32'))
        self.assertEqual(after([(self.root / 'Hacks' / 'x.exe', 'sms')], preferences=self.preferences, platform='win32').marked, [])
        self.assertFalse((self.root / 'desktop.ini').exists())

    def test_an_error_never_reaches_the_conversion(self):
        with patch.object(folder_icons, 'machine_folder_of', side_effect=RuntimeError('boom')):
            report = after([(self.root / 'Master System' / 'a.exe', 'sms')], preferences=self.preferences)
        self.assertIn('RuntimeError', report.stopped[1])

    def test_a_test_run_never_marks_the_owners_own_export_folder(self):
        from retrorecomp.paths import export_directory
        games = export_directory() / 'Games'
        with patch.object(folder_icons, 'mark_folder', side_effect=AssertionError('written')), \
                patch.object(folder_icons, 'machine_folders', lambda root: [(root / 'Master System', 'sms')]):
            self.assertEqual(apply(games).marked, [])
            self.assertEqual(folder_icons.remove(games).removed, [])
            self.assertEqual(after([(games / 'Master System' / 'a.exe', 'sms')], preferences={'output': str(games), 'custom_output': True, **ON}).marked, [])


class LinuxFiles(Fixture):
    """KDE's `.directory` and gio's metadata, the commands replaced: nothing here ran on a real desktop."""

    def gio(self, value=None, answers=True, hangs=False):
        calls = []

        def run(command, **options):
            calls.append(command[1:])
            if hangs:
                raise subprocess.TimeoutExpired(command, options.get('timeout'))
            text = f'attributes:\n  metadata::custom-icon: {value}\n' if value and command[1] == 'info' else ''
            return subprocess.CompletedProcess(command, 0 if answers else 1, text, '')
        return calls, [patch('shutil.which', lambda name: '/usr/bin/gio'), patch.object(folder_icons.subprocess, 'run', run)]

    @contextlib.contextmanager
    def using(self, *patches):
        with contextlib.ExitStack() as stack:
            for item in patches:
                stack.enter_context(item)
            yield

    def test_kde_gets_a_directory_file_with_an_absolute_path_and_gio_its_metadata(self):
        calls, patches = self.gio()
        with self.using(*patches):
            report = apply(self.root, platform='linux')
        self.assertEqual(len(report.marked), 3)
        folder = self.root / 'Neo Geo'
        picture = self.pictures(folder, '*.png')[0]
        self.assertRegex(picture, r'^folder-[0-9a-f]{8}\.png$')
        self.assertEqual((folder / '.directory').read_text(encoding='utf-8'),
                         f'[Desktop Entry]\nIcon={folder / "datas" / picture}\n')
        sets = [call for call in calls if call[0] == 'set' and str(folder) in call]
        self.assertEqual(sets, [['set', '-t', 'string', '--', str(folder), 'metadata::custom-icon',
                                 (folder / 'datas' / picture).as_uri()]])

    def test_a_directory_file_or_a_gio_icon_that_is_not_ours_is_left_alone(self):
        folder = self.root / 'Neo Geo'
        (folder / '.directory').write_text('[Desktop Entry]\nIcon=mine\n', encoding='utf-8')
        calls, patches = self.gio(value='file:///home/me/pic.png')
        with self.using(*patches):
            report = apply(self.root, platform='linux')
        self.assertEqual([path.name for path in report.foreign], ['Neo Geo'])
        self.assertEqual((folder / '.directory').read_text(encoding='utf-8'), '[Desktop Entry]\nIcon=mine\n')
        self.assertFalse([call for call in calls if call[0] == 'set' and str(folder) in call])
        other = self.root / 'Master System'
        (other / '.directory').write_text('[Desktop Entry]\nIcon=mine\n', encoding='utf-8')
        calls, patches = self.gio()
        with self.using(*patches):
            apply(self.root, platform='linux')
        self.assertTrue([call for call in calls if call[0] == 'set' and str(other) in call])
        self.assertEqual((other / '.directory').read_text(encoding='utf-8'), '[Desktop Entry]\nIcon=mine\n')

    def test_what_a_player_added_to_our_directory_file_survives_a_pass_and_off(self):
        with patch('shutil.which', lambda name: None):
            apply(self.root, platform='linux')
            path = self.root / 'Neo Geo' / '.directory'
            path.write_text(path.read_text(encoding='utf-8') + '\n[Dolphin]\nViewMode=1\n', encoding='utf-8')
            with patch.object(folder_icons, '_machine_picture', lambda system, online: OTHER):
                self.assertEqual(len(apply(self.root, platform='linux').marked), 2)            # a new picture: only our key moves
            text = path.read_text(encoding='utf-8')
            self.assertIn('[Dolphin]\nViewMode=1', text)
            self.assertIn('Icon=' + str(self.root / 'Neo Geo' / 'datas' / self.pictures(self.root / 'Neo Geo', '*.png')[0]), text)
            folder_icons.remove(self.root, platform='linux')
        self.assertEqual(path.read_text(encoding='utf-8').strip(), '[Dolphin]\nViewMode=1')
        self.assertFalse((self.root / 'Master System' / '.directory').exists())             # nothing else in it: the file goes

    def test_nothing_is_written_where_the_desktop_is_not_one_we_know(self):
        for desktops in (set(), {'xfce'}, {'lxqt'}):
            with patch.object(folder_icons, '_desktops', lambda desktops=desktops: desktops):
                report = apply(self.root, platform='linux')
                self.assertEqual((report.marked, report.foreign, report.stopped), ([], [], None))
                self.assertIsNone(after([(self.root / 'Neo Geo' / 'a.exe', 'ng')], preferences=self.preferences, platform='linux'))
            self.assertEqual([name for name in files(self.root) if 'directory' in name or '.png' in name], [])

    def test_gnome_gets_gio_only_and_kde_the_directory_file_only(self):
        calls, patches = self.gio()
        with self.using(*patches, patch.object(folder_icons, '_desktops', lambda: {'gnome'})):
            apply(self.root, platform='linux')
        self.assertFalse((self.root / 'Neo Geo' / '.directory').exists())
        self.assertTrue([call for call in calls if call[0] == 'set'])
        calls, patches = self.gio()
        with self.using(*patches, patch.object(folder_icons, '_desktops', lambda: {'kde'})):
            folder_icons.remove(self.root, platform='linux')
            apply(self.root, platform='linux')
        self.assertTrue((self.root / 'Neo Geo' / '.directory').exists())
        self.assertFalse([call for call in calls if call[0] == 'set'])

    def test_a_gio_icon_is_unset_only_on_the_desktops_that_use_it(self):
        folder = self.root / 'Neo Geo'
        uri = (folder / 'datas' / 'folder-12345678.png').as_uri()
        calls, patches = self.gio(value=uri)
        with self.using(*patches, patch.object(folder_icons, '_desktops', lambda: {'xfce'})):
            folder_icons.remove(self.root, platform='linux')
        self.assertEqual([call for call in calls if call[0] != 'info'], [])
        self.assertEqual([call for call in calls if call[0] == 'info'], [])

    def test_a_file_without_our_icon_line_in_the_right_section_is_not_ours(self):
        folder = self.root / 'Neo Geo'
        for text in ('Icon=/x/datas/folder-12345678.png\n', '[Desktop Entry]\nIcon=/mine.png\n'):
            (folder / '.directory').write_text(text, encoding='utf-8')
            with patch('shutil.which', lambda name: None):
                report = apply(self.root, platform='linux')
                folder_icons.remove(self.root, platform='linux')
            self.assertEqual(folder_icons._directory_state(folder), 'foreign')
            self.assertEqual((folder / '.directory').read_text(encoding='utf-8'), text)

    def test_without_gio_or_where_gio_refuses_or_hangs_nothing_fails(self):
        with patch('shutil.which', lambda name: None):
            report = apply(self.root, platform='linux')
        self.assertEqual((len(report.marked), report.stopped), (3, None))
        for options in ({'answers': False}, {'hangs': True}):
            calls, patches = self.gio(**options)
            with self.using(*patches):
                report = apply(self.root, platform='linux')
            self.assertIsNone(report.stopped, options)

    def test_every_gio_call_has_a_timeout(self):
        seen = []
        with patch('shutil.which', lambda name: '/usr/bin/gio'), \
                patch.object(folder_icons.subprocess, 'run', lambda command, **options: seen.append(options.get('timeout')) or
                             subprocess.CompletedProcess(command, 0, '', '')):
            apply(self.root, platform='linux')
        self.assertTrue(seen and all(timeout and timeout <= 10 for timeout in seen), seen)

    def test_switching_off_removes_ours_and_unsets_the_gio_icon(self):
        calls, patches = self.gio()
        with self.using(*patches):
            apply(self.root, platform='linux')
            (self.root / 'Neo Geo' / 'Mario').write_bytes(b'ELF')
        folder = self.root / 'Neo Geo'
        uri = (folder / 'datas' / self.pictures(folder, '*.png')[0]).as_uri()
        calls, patches = self.gio(value=uri)
        with self.using(*patches):
            report = folder_icons.remove(self.root, platform='linux')
        self.assertEqual(len(report.removed), 3)
        self.assertIn(['set', '-t', 'unset', '--', str(folder), 'metadata::custom-icon'], calls)
        self.assertEqual(files(self.root), sorted(['Game Boy'][:0] + ['Master System/datas/Retro-Recomp.ini', 'Neo Geo/Mario',
                                                                      'Neo Geo/datas/Retro-Recomp.ini'] if os.sep == '/' else
                                                  ['Master System\\datas\\Retro-Recomp.ini', 'Neo Geo\\Mario',
                                                   'Neo Geo\\datas\\Retro-Recomp.ini']))

    def test_a_relative_games_folder_on_the_command_line_is_made_absolute(self):
        import RetroRecomp
        previous = os.getcwd()
        os.chdir(self.base)
        self.addCleanup(os.chdir, previous)
        out = io.StringIO()
        with patch('sys.argv', ['RetroRecomp.py', 'folder-icons', 'on', '--output', 'Games', '--json']), contextlib.redirect_stdout(out), \
                patch.object(folder_icons, '_platform', lambda platform: 'linux'), patch('shutil.which', lambda name: None):
            RetroRecomp.main()
        result = json.loads(out.getvalue())['result']
        self.assertEqual((result['marked'], result['stopped']), (3, None))
        self.assertIn(f'Icon={self.root}', (self.root / 'Neo Geo' / '.directory').read_text(encoding='utf-8'))


class Entry(Fixture):
    def test_the_command_saves_the_option_and_applies_it(self):
        import RetroRecomp

        def command(*argv):
            out = io.StringIO()
            with patch('sys.argv', ['RetroRecomp.py', 'folder-icons', *map(str, argv)]), contextlib.redirect_stdout(out):
                code = RetroRecomp.main()
            return code, json.loads(out.getvalue())['result']
        code, result = command('on', '--output', self.root, '--json')
        self.assertEqual((code, result['folder_icons'], result['marked']), (0, 'on', 3))
        code, result = command('--output', self.root, '--json')
        self.assertEqual(result['folder_icons'], 'on')
        code, result = command('off', '--output', self.root, '--json')
        self.assertEqual((result['folder_icons'], result['removed']), ('off', 3))
        code, result = command('--output', self.root, '--json')
        self.assertEqual(result['folder_icons'], 'off')


class Upgrade(Fixture):
    """1.20.0 marked folders unasked and saved « on » untouched: the option is off once, the cleaning is kept until done."""

    def setUp(self):
        super().setUp()
        self.data = self.base / 'data'
        self.data.mkdir()
        environment = patch.dict(os.environ, {'RETRO_RECOMP_DATA_DIR': str(self.data)})
        # the default games folder is this test's own `Games`: the guard of the owner's Export would see it as one
        for item in (environment, patch('retrorecomp.paths.export_directory', lambda: self.base),
                     patch.object(folder_icons, '_protected', lambda folder: False),
                     patch.object(folder_icons, '_platform', lambda platform: 'windows')):
            item.start()
            self.addCleanup(item.stop)
        folder_icons._SAID.clear()
        self.addCleanup(folder_icons._SAID.clear)
        folder_icons.apply(self.root, online=True)                          # what 1.20.0 left

    def saved(self, **values) -> dict:
        save_preferences(values) if values else None
        return load_preferences()

    def marked(self, root=None) -> list:
        root = root or self.root
        return sorted(path.parent.name for path in root.rglob('desktop.ini'))

    def test_a_saved_on_of_1_20_0_is_switched_off_once_and_ours_are_taken_away(self):
        self.saved(folder_icons=True, language='fr')
        settled = folder_icons.settle()
        self.assertEqual((settled['folder_icons'], settled[folder_icons.REVISION], settled['language']), (False, 1, 'fr'))
        self.assertEqual(settled[folder_icons.CLEANUP], {'root': '', 'tries': 0})
        self.assertFalse(folder_icons.enabled(settled))
        self.assertEqual(len(folder_icons.clean_pending().removed), 3)
        self.assertIsNone(folder_icons.clean_pending())                     # done: no line at the next start
        self.assertEqual(self.marked(), [])
        self.assertNotIn(folder_icons.CLEANUP, self.saved())

    def test_a_new_installation_gets_the_marker_with_nothing_to_clean(self):
        with patch('retrorecomp.paths.export_directory', lambda: self.base / 'fresh'):
            settled = folder_icons.settle()
        self.assertEqual((settled['folder_icons'], settled[folder_icons.REVISION]), (False, 1))
        self.assertNotIn(folder_icons.CLEANUP, settled)

    def test_a_chosen_games_folder_on_a_disk_that_is_away_waits_without_a_word_and_is_cleaned_when_it_is_back(self):
        disk, away = self.base / 'disk' / 'Roms', self.base / 'unplugged'
        disk.parent.mkdir()
        os.rename(self.root, disk)
        self.saved(output=str(disk), custom_output=True, folder_icons=True)
        os.rename(disk.parent, away)
        self.assertFalse(folder_icons.enabled(folder_icons.settle()))
        for _ in range(folder_icons.CLEANUP_TRIES + 2):                     # as many starts as it takes
            self.assertIsNone(folder_icons.clean_pending())
        self.assertEqual(self.saved()[folder_icons.CLEANUP]['tries'], 0)
        os.rename(away, disk.parent)
        folder_icons.clean_pending()
        self.assertEqual(self.marked(disk), [])
        self.assertNotIn(folder_icons.CLEANUP, self.saved())

    def test_switching_on_while_the_disk_is_away_drops_the_cleaning_for_good(self):
        from retrorecomp.ui_bridge_options import OptionsServices
        disk, away = self.base / 'disk' / 'Roms', self.base / 'unplugged'
        disk.parent.mkdir()
        os.rename(self.root, disk)
        self.saved(output=str(disk), custom_output=True, folder_icons=True)
        os.rename(disk.parent, away)
        folder_icons.settle()

        def command(*argv):
            with patch('sys.argv', ['RetroRecomp.py', 'folder-icons', *argv, '--json']), contextlib.redirect_stdout(io.StringIO()):
                import RetroRecomp
                return RetroRecomp.main()
        command('on')
        saved = self.saved()
        self.assertTrue(folder_icons.enabled(saved))
        self.assertNotIn(folder_icons.CLEANUP, saved)
        os.rename(away, disk.parent)
        self.assertEqual(folder_icons.settle()['folder_icons'], True)       # the next start does not switch it off again
        self.assertIsNone(folder_icons.clean_pending())
        self.assertEqual(self.marked(disk), ['Master System', 'Neo Geo', 'Roms'])

    def test_a_folder_that_refuses_is_said_once_and_given_up_after_a_few_starts(self):
        folder_icons.settle()
        real = folder_icons._unmark_windows
        asked = []

        def locked(folder):
            if folder.name == 'Neo Geo':
                asked.append(folder)
                raise PermissionError('read-only')
            return real(folder)
        with patch.object(folder_icons, '_unmark_windows', locked):
            reports = [folder_icons.clean_pending() for _ in range(folder_icons.CLEANUP_TRIES + 3)]
        self.assertEqual(len(asked), folder_icons.CLEANUP_TRIES)
        self.assertEqual([report is not None for report in reports], [True] + [False] * (len(reports) - 1))
        self.assertEqual(reports[0].stopped[0].name, 'Neo Geo')
        self.assertNotIn(folder_icons.CLEANUP, self.saved())
        self.assertEqual(self.marked(), ['Neo Geo'])

    def test_a_pass_that_ends_after_on_never_brings_the_cleaning_back(self):
        folder_icons.settle()
        real = folder_icons.remove

        def on_meanwhile(root, **options):
            report = real(root, **options)
            saved = load_preferences()
            saved.pop(folder_icons.CLEANUP)
            save_preferences({**saved, 'folder_icons': True})
            report.stopped = (root, 'PermissionError: x')
            return report
        with patch.object(folder_icons, 'remove', on_meanwhile):
            folder_icons.clean_pending()
        self.assertNotIn(folder_icons.CLEANUP, self.saved())

    def test_the_command_line_cleans_as_the_window_does(self):
        self.saved(folder_icons=True)
        cli_commands.place_folder_icons(Mock(no_folder_icons=False, no_online_cover=False), [])
        self.assertEqual(self.marked(), [])
        saved = self.saved()
        self.assertEqual((saved['folder_icons'], saved[folder_icons.REVISION]), (False, 1))
        self.assertNotIn(folder_icons.CLEANUP, saved)

    def window_cleans(self) -> list:
        from retrorecomp.ui_bridge_options import OptionsServices
        lines = []
        host = types.SimpleNamespace(saved=load_preferences(), log=lines.append, log_tr=lambda key, **values: lines.append(key))
        OptionsServices.start_folder_icons(host, None, 'clean')
        for thread in threading.enumerate():
            if thread.name == 'retro-recomp-folder-icons':
                thread.join(10)
        return lines

    def test_the_window_says_in_the_log_what_it_took_away_once(self):
        self.saved(folder_icons=True)
        folder_icons.settle()
        self.assertEqual(self.window_cleans(), ['Folder icons are off since 1.21: taken away from 3 folders. '
                                                'Options → General turns them on again.'])
        self.assertEqual(self.window_cleans(), [])

    def test_the_command_line_says_it_too(self):
        self.saved(folder_icons=True)
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            cli_commands.place_folder_icons(Mock(no_folder_icons=False, no_online_cover=False), [])
        self.assertIn('taken away from 3 folders', errors.getvalue())

    def save_options(self, **values):
        from retrorecomp.ui_bridge_options import OptionsServices
        from retrorecomp import core_budget
        from tests.bridge_host import bridge
        with patch.object(core_budget, 'max_conversions', return_value=8), patch('retrorecomp.cover_settings.save_settings'), \
                patch.object(OptionsServices, 'folder_icons_changed', lambda *a: None):
            bridge().op_save_options({'passes': '3', 'frames': '3600', 'jobs': '0', **values})
        return self.saved()

    def test_an_untouched_save_of_the_options_keeps_the_cleaning_and_on_drops_it(self):
        self.saved(folder_icons=True)
        saved = self.save_options(folder_icons=False)                       # as the page showed it: the file was not settled yet
        self.assertEqual((saved['folder_icons'], saved[folder_icons.REVISION]), (False, 1))
        self.assertIn(folder_icons.CLEANUP, saved)
        saved = self.save_options(folder_icons=True)
        self.assertTrue(folder_icons.enabled(saved))
        self.assertNotIn(folder_icons.CLEANUP, saved)

    def test_the_window_settles_before_it_reads_the_option_and_tries_the_cleaning_at_its_start(self):
        from retrorecomp import ui_bridge
        source = Path(ui_bridge.__file__)
        self.assertEqual(calls_in(source, '__init__', 'settle'), 1)
        stub, calls = Wiring.stub(self)
        stub.saved = {folder_icons.CLEANUP: {'root': '', 'tries': 0}}
        stub.start_folder_icons = lambda root, what='apply', preferences=None: calls.append((root, what))
        ui_bridge.Bridge.folder_icons_at_start(stub)
        self.assertEqual(calls, [(None, 'clean')])


def calls_in(path: Path, function: str, name: str) -> int:
    """How many times a function's body calls something named `name` (the wiring is looked at in the source)."""
    tree = ast.parse(path.read_text(encoding='utf-8'))
    found = [node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == function]
    if not found:
        raise AssertionError(f'{function} not found in {path}')
    return sum(1 for node in found for call in ast.walk(node) if isinstance(call, ast.Call) and
               getattr(call.func, 'attr', getattr(call.func, 'id', None)) == name)


class Wiring(unittest.TestCase):
    """The places that call the module: the conversion of the window, the reconversion, both command lines, the start, the Options."""

    def test_the_window_conversion_asks_for_the_icons_with_the_players_network_choice(self):
        from retrorecomp import conversion_run
        asked, done = [], threading.Event()
        window = Mock()
        window.messages = queue.Queue()
        game = Mock(executable='X/Master System/a.exe', system='sms')
        with patch.object(folder_icons, 'after_conversion', lambda *a, **k: asked.append((a, k)) or done.set()):
            for flag in (False, True):
                done.clear()
                conversion_run.RunHost.place_folder_icons(window, game, {'online_cover': flag, **ON})
                self.assertTrue(done.wait(10))
        self.assertEqual([k['online'] for _, k in asked], [False, True])
        self.assertEqual(asked[0][0], ('X/Master System/a.exe', 'sms'))
        with patch.object(folder_icons, 'after_conversion', side_effect=AssertionError('asked')):
            conversion_run.RunHost.place_folder_icons(window, game, {'folder_icons': False})          # off: not even a thread

    def test_the_window_conversion_works_in_a_thread_of_its_own(self):
        from retrorecomp import conversion_run
        seen, done = [], threading.Event()
        with patch.object(folder_icons, 'after_conversion', lambda *a, **k: seen.append(threading.current_thread()) or done.set()):
            conversion_run.RunHost.place_folder_icons(Mock(messages=queue.Queue()), Mock(executable='a', system='sms'), dict(ON))
            self.assertTrue(done.wait(10))
        self.assertIsNot(seen[0], threading.current_thread())

    def test_a_remembered_export_asks_for_its_icons_and_so_does_a_reconversion(self):
        from retrorecomp import compiled_games, conversion_run, one_version
        window = Mock(messages=queue.Queue())
        with patch.object(compiled_games, 'game_from_report', lambda *a, **k: 'GAME'), patch.object(compiled_games, 'refresh', lambda g, p: g), \
                patch.object(one_version, 'enlist'):              # (a stand-in game: what it replaces is test_one_version's)
            conversion_run.RunHost.remember_export(window, {'status': 'success', 'report': 'r.json', 'executable': 'x/a.exe'}, {'a': 1})
        window.place_folder_icons.assert_called_once_with('GAME', {'a': 1})
        self.assertEqual(calls_in(ROOT / 'retrorecomp' / 'reconvert_run.py', 'convert_from', 'place_folder_icons'), 1)

    def test_both_command_lines_place_the_icons_and_the_flag_exists_on_both(self):
        source = (ROOT / 'RetroRecomp.py').read_text(encoding='utf-8')
        self.assertEqual(source.count('cli_commands.place_folder_icons('), 2)
        import RetroRecomp
        for command in ('convert', 'batch'):
            out = io.StringIO()
            with patch('sys.argv', ['RetroRecomp.py', command, '--help']), contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
                RetroRecomp.main()
            self.assertIn('--no-folder-icons', out.getvalue(), command)

    def test_the_command_line_does_one_call_for_all_its_games_and_follows_the_network_flags(self):
        games = [{'status': 'success', 'executable': f'G/Master System/{n}.exe', 'system': 'sms'} for n in range(30)]
        games.append({'status': 'error', 'executable': 'G/Neo Geo/a.exe', 'system': 'ng'})
        seen = []
        with patch.object(folder_icons, 'after_conversions', lambda pairs, **k: seen.append((list(pairs), k))), \
                patch.object(folder_icons, 'online', lambda preferences=None: True):
            cli_commands.place_folder_icons(Mock(no_folder_icons=False, no_online_cover=False), games)
            cli_commands.place_folder_icons(Mock(no_folder_icons=False, no_online_cover=True), games)
            cli_commands.place_folder_icons(Mock(no_folder_icons=True, no_online_cover=False), games)
        self.assertEqual(len(seen), 2)                                       # `--no-folder-icons`: not asked
        self.assertEqual(len(seen[0][0]), 30)                                # the failed game is left out
        self.assertEqual([k['online'] for _, k in seen], [True, False])

    def test_the_start_and_the_options_save_call_the_module(self):
        self.assertEqual(calls_in(ROOT / 'retrorecomp' / 'ui_bridge.py', 'op_start_roms', 'folder_icons_at_start'), 1)
        self.assertEqual(calls_in(ROOT / 'retrorecomp' / 'ui_bridge_options.py', 'op_save_options', 'folder_icons_changed'), 1)

    def stub(self):
        from retrorecomp.ui_bridge_options import OptionsServices
        calls = []

        class Stub(OptionsServices):
            saved = {}

            def start_folder_icons(self, root, what='apply', preferences=None):
                calls.append((Path(root).name, what))
        return Stub(), calls

    def test_the_page_offers_the_option_with_the_default_constant(self):
        from retrorecomp.ui_bridge_options import COMMON_FLAGS
        self.assertIn((folder_icons.PREFERENCE, folder_icons.DEFAULT_ON), COMMON_FLAGS)

    def test_switching_on_marks_off_cleans_and_another_games_folder_cleans_the_old_one(self):
        stub, calls = self.stub()
        generation = folder_icons.generation()
        with patch('retrorecomp.paths.preferred_games_root', lambda saved: (Path('/g') / saved.get('output', 'one'), True)):
            off = {**ON, 'folder_icons': False}
            stub.folder_icons_changed(off, ON)
            stub.folder_icons_changed(ON, off)
            stub.folder_icons_changed(ON, ON)                                                      # nothing changed
            stub.folder_icons_changed({**ON, 'output': 'a'}, {**ON, 'output': 'b'})                # another folder
            stub.folder_icons_changed({**off, 'output': 'a'}, {**off, 'output': 'b'})
        self.assertEqual(calls, [('one', 'apply'), ('one', 'remove'), ('a', 'remove'), ('b', 'apply')])
        self.assertEqual(folder_icons.generation(), generation + 3)          # every change stops the passes in flight

    def test_the_first_reading_of_the_start_marks_the_folders_once_and_only_when_on(self):
        from retrorecomp import ui_bridge
        for saved, expected in ((ON, 1), ({}, 0), ({'folder_icons': True}, 0), ({**ON, 'folder_icons': False}, 0)):
            stub, calls = self.stub()
            stub.saved = saved
            with patch.object(ui_bridge, 'preferred_games_root', lambda prefs: (Path('/games'), False)):
                ui_bridge.Bridge.folder_icons_at_start(stub)
                ui_bridge.Bridge.folder_icons_at_start(stub)
            self.assertEqual(len(calls), expected, saved)

    def test_a_pass_of_the_window_follows_the_network_choice_runs_in_a_worker_and_says_one_line(self):
        from retrorecomp.ui_bridge_options import OptionsServices
        said, threads, done = [], [], threading.Event()
        stub = Mock()
        stub.saved = {'online_cover': False}
        stub.log_tr = lambda key, **values: said.append((key, values))
        report = folder_icons.Report(stopped=(Path('/games/Neo Geo'), 'PermissionError: read-only'))
        folder_icons._SAID.clear()
        self.addCleanup(folder_icons._SAID.clear)

        def fake_apply(root, **options):
            threads.append((threading.current_thread(), options['online']))
            done.set()
            return report
        with patch.object(folder_icons, 'apply', fake_apply):
            for _ in range(2):
                done.clear()
                OptionsServices.start_folder_icons(stub, Path('/games'))
                self.assertTrue(done.wait(10))
                time.sleep(0.3)
        self.assertTrue(all(thread is not threading.current_thread() and online is False for thread, online in threads))
        self.assertEqual([key for key, _ in said], ['folder_icons_stopped'])                  # twice the pass, once the line
        self.assertIn('Neo Geo', said[0][1]['folder'])


@unittest.skipUnless(sys.platform == 'win32', 'the shell of Windows')
class WindowsShell(Fixture):
    """What the shell draws for the folder, read back as Explorer asks (SHGetFileInfo, COM initialised): the marks are real."""

    @staticmethod
    def colour(folder):
        import ctypes
        from ctypes import wintypes

        class Info(ctypes.Structure):
            _fields_ = [('hIcon', wintypes.HANDLE), ('iIcon', ctypes.c_int), ('dwAttributes', wintypes.DWORD),
                        ('szDisplayName', ctypes.c_wchar * 260), ('szTypeName', ctypes.c_wchar * 80)]

        class IconInfo(ctypes.Structure):
            _fields_ = [('fIcon', wintypes.BOOL), ('xHotspot', wintypes.DWORD), ('yHotspot', wintypes.DWORD),
                        ('hbmMask', wintypes.HBITMAP), ('hbmColor', wintypes.HBITMAP)]

        class Bitmap(ctypes.Structure):
            _fields_ = [('bmType', wintypes.LONG), ('bmWidth', wintypes.LONG), ('bmHeight', wintypes.LONG),
                        ('bmWidthBytes', wintypes.LONG), ('bmPlanes', wintypes.WORD), ('bmBitsPixel', wintypes.WORD),
                        ('bmBits', ctypes.c_void_p)]

        class Header(ctypes.Structure):
            _fields_ = [('biSize', wintypes.DWORD), ('biWidth', wintypes.LONG), ('biHeight', wintypes.LONG),
                        ('biPlanes', wintypes.WORD), ('biBitCount', wintypes.WORD), ('biCompression', wintypes.DWORD),
                        ('biSizeImage', wintypes.DWORD), ('biXPelsPerMeter', wintypes.LONG),
                        ('biYPelsPerMeter', wintypes.LONG), ('biClrUsed', wintypes.DWORD), ('biClrImportant', wintypes.DWORD)]
        ctypes.WinDLL('ole32').OleInitialize(None)            # without COM the shell answers « the default icon » to everything
        shell, user, gdi = ctypes.WinDLL('shell32'), ctypes.WinDLL('user32'), ctypes.WinDLL('gdi32')
        shell.SHGetFileInfoW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(Info), wintypes.UINT, wintypes.UINT]
        user.GetIconInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(IconInfo)]
        gdi.GetObjectW.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p]
        gdi.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT, ctypes.c_void_p,
                                  ctypes.c_void_p, wintypes.UINT]
        user.GetDC.restype = wintypes.HDC
        info = Info()
        shell.SHGetFileInfoW(str(folder), 0, ctypes.byref(info), ctypes.sizeof(info), 0x100)
        icon = IconInfo()
        user.GetIconInfo(info.hIcon, ctypes.byref(icon))
        bitmap = Bitmap()
        gdi.GetObjectW(icon.hbmColor, ctypes.sizeof(bitmap), ctypes.byref(bitmap))
        width, height = bitmap.bmWidth, bitmap.bmHeight
        header = Header(ctypes.sizeof(Header), width, -height, 1, 32, 0)
        pixels = (ctypes.c_ubyte * (width * height * 4))()
        gdi.GetDIBits(user.GetDC(None), icon.hbmColor, 0, height, pixels, ctypes.byref(header), 0)
        raw = bytes(pixels)
        opaque = [(raw[i + 2], raw[i + 1], raw[i]) for i in range(0, len(raw), 4) if raw[i + 3] > 200]
        user.DestroyIcon(info.hIcon)
        return tuple(sum(pixel[k] for pixel in opaque) // max(1, len(opaque)) for k in range(3))

    def test_the_shell_draws_our_icon_on_the_marked_folders_and_not_on_the_others(self):
        # positive control: a folder whose desktop.ini names a system icon must not look like a plain folder, or the probe is blind
        control = self.root / 'control'
        control.mkdir()
        (control / 'desktop.ini').write_bytes('[.ShellClassInfo]\r\nIconResource=C:\\Windows\\System32\\shell32.dll,12\r\n'.encode('utf-16'))
        folder_icons._attributes(control / 'desktop.ini', add=6)
        folder_icons._attributes(control, add=4)
        plain = self.colour(self.root / 'Hacks')
        if self.colour(control) == plain:
            self.skipTest('this shell does not answer for folder icons here (no positive control)')
        report = folder_icons.apply(self.root, online=True)
        self.assertEqual(len(report.marked), 3, report)
        near = lambda found, wanted: all(abs(a - b) <= 4 for a, b in zip(found, wanted))
        self.assertTrue(near(self.colour(self.root / 'Neo Geo'), (30, 60, 200)))           # the cartridge picture's colour
        self.assertTrue(near(self.colour(self.root), (20, 160, 20)))                       # the Retro-Recomp icon's colour
        self.assertEqual(self.colour(self.root / 'Hacks'), plain)
        folder_icons.remove(self.root)
        self.assertFalse((self.root / 'Neo Geo' / 'desktop.ini').exists())
        self.assertFalse(folder_icons._has_system_mark(self.root / 'Neo Geo'))

    def test_the_marked_folder_can_be_removed_with_a_plain_rmtree(self):
        import shutil
        folder_icons.apply(self.root, online=True)
        shutil.rmtree(self.root / 'Neo Geo')                                              # a read-only mark would refuse this
        self.assertFalse((self.root / 'Neo Geo').exists())


if __name__ == '__main__':
    unittest.main()
