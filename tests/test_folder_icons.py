"""Folder icons (retrorecomp/folder_icons.py): the games folder and each machine's folder show Retro-Recomp's pictures in the file
manager. Scratch folders only; no network (the machine's picture is replaced), no window. On Windows one test reads back what the shell
draws, with a positive control; on every system the files and marks are checked, the other system's branch by `platform=`."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from PIL import Image

from retrorecomp import cli_commands, folder_icons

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


def clear(folder: Path) -> None:
    """Scratch cleanup on Windows: our folders are marked system and their desktop.ini hidden."""
    if sys.platform == 'win32':
        subprocess.run(['attrib', '-r', '-s', '-h', str(folder) + '\\*', '/s', '/d'], capture_output=True, check=False)


class Fixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.addCleanup(lambda: clear(self.root))
        self.root = Path(self.temp.name).resolve() / 'Games'
        for name in ('Master System', 'Neo Geo'):                      # two machine folders that hold an export
            (self.root / name / 'datas').mkdir(parents=True)
            (self.root / name / 'datas' / 'Retro-Recomp.ini').write_text('[Interface]\n', encoding='utf-8')
        (self.root / 'Game Boy').mkdir()                                 # a machine's name, nothing of ours in it
        (self.root / 'Hacks').mkdir()                                    # the player's own
        self.picture = patch.object(folder_icons, '_machine_picture', lambda system, online: CARTRIDGE)
        self.assets = patch.object(folder_icons, '_asset', lambda name: APP_ICO if name.endswith('.ico') else CARTRIDGE)
        self.picture.start(); self.assets.start()
        self.addCleanup(self.picture.stop); self.addCleanup(self.assets.stop)

    def pictures(self, folder, pattern='*.ico'):
        return sorted(path.name for path in (folder / 'datas').glob(pattern))


class WindowsFiles(Fixture):
    """What is written for Windows, checked on any system (the attribute calls only act on Windows)."""

    def test_the_games_folder_and_the_machine_folders_that_hold_an_export_are_marked(self):
        report = folder_icons.apply(self.root, platform='win32')
        self.assertEqual(sorted(path.name for path in report.marked), ['Games', 'Master System', 'Neo Geo'])
        for folder in (self.root, self.root / 'Master System'):
            ini = folder / 'desktop.ini'
            picture = self.pictures(folder)
            self.assertEqual(len(picture), 1)
            self.assertRegex(picture[0], r'^folder-[0-9a-f]{8}\.ico$')
            self.assertEqual(ini.read_bytes().decode('utf-16'), EXPECTED_INI.format(name=picture[0]))
        # the player's own folders, and a machine folder with nothing of ours in it, are left alone
        for name in ('Hacks', 'Game Boy'):
            self.assertEqual(os.listdir(self.root / name), [])
        # the drawn icon is a real .ico with the frames, and the other files of `datas` stay
        with Image.open(self.root / 'Master System' / 'datas' / self.pictures(self.root / 'Master System')[0]) as icon:
            self.assertEqual(sorted(icon.ico.sizes()), [(n, n) for n in folder_icons.FRAMES])
        self.assertTrue((self.root / 'Master System' / 'datas' / 'Retro-Recomp.ini').is_file())

    def test_a_second_pass_changes_nothing(self):
        folder_icons.apply(self.root, platform='win32')
        before = {path: path.stat().st_mtime_ns for path in self.root.rglob('*') if path.is_file()}
        report = folder_icons.apply(self.root, platform='win32')
        self.assertEqual((len(report.marked), len(report.current)), (0, 3))
        self.assertEqual(before, {path: path.stat().st_mtime_ns for path in self.root.rglob('*') if path.is_file()})

    def test_a_desktop_ini_that_is_not_ours_stays_exactly_as_it_is(self):
        theirs = '[.ShellClassInfo]\r\nIconResource=C:\\Windows\\System32\\shell32.dll,12\r\n'.encode('utf-16')
        for text in (theirs, b'[.ShellClassInfo]\r\nIconResource=datas\\folder-0123abcd.ico,0\r\nInfoTip=mine\r\n'):
            folder = self.root / 'Neo Geo'
            (folder / 'desktop.ini').write_bytes(text)
            report = folder_icons.apply(self.root, platform='win32')
            self.assertEqual([path.name for path in report.foreign], ['Neo Geo'])
            self.assertEqual((folder / 'desktop.ini').read_bytes(), text)
            self.assertEqual(self.pictures(folder), [])
            folder_icons.remove(self.root, platform='win32')
            self.assertEqual((folder / 'desktop.ini').read_bytes(), text)          # switching off never touches it
            (folder / 'desktop.ini').unlink()

    def test_switching_off_takes_ours_away_and_nothing_else(self):
        folder_icons.apply(self.root, platform='win32')
        (self.root / 'Master System' / 'Mario.exe').write_bytes(b'MZ')
        (self.root / 'Master System' / 'datas' / 'mine.ico').write_bytes(b'x')           # a file of the player's, same folder
        report = folder_icons.remove(self.root, platform='win32')
        self.assertEqual(sorted(path.name for path in report.removed), ['Games', 'Master System', 'Neo Geo'])
        self.assertEqual(sorted(path.name for path in self.root.rglob('*') if path.is_file()),
                         ['Mario.exe', 'Retro-Recomp.ini', 'Retro-Recomp.ini', 'mine.ico'])
        self.assertEqual(folder_icons.remove(self.root, platform='win32').removed, [])

    def test_a_new_picture_gets_a_new_name_and_the_old_one_goes(self):
        folder_icons.apply(self.root, platform='win32')
        first = self.pictures(self.root / 'Neo Geo')
        with patch.object(folder_icons, '_machine_picture', lambda system, online: OTHER):
            report = folder_icons.apply(self.root, platform='win32')
        second = self.pictures(self.root / 'Neo Geo')
        self.assertEqual(len(second), 1)
        self.assertNotEqual(first, second)
        self.assertEqual(len(report.marked), 2)
        self.assertIn(second[0], (self.root / 'Neo Geo' / 'desktop.ini').read_bytes().decode('utf-16'))

    def test_without_a_picture_the_folder_waits_and_nothing_fails(self):
        with patch.object(folder_icons, '_machine_picture', lambda system, online: None):
            report = folder_icons.apply(self.root, platform='win32')
        self.assertEqual(sorted(path.name for path in report.waiting), ['Master System', 'Neo Geo'])
        self.assertEqual([path.name for path in report.marked], ['Games'])
        self.assertFalse((self.root / 'Master System' / 'desktop.ini').exists())

    def test_the_pass_stops_quietly_at_the_first_folder_that_cannot_be_written(self):
        real = folder_icons._write

        def refuse(path, data):
            if 'Master System' in str(path):
                raise PermissionError('read-only share')
            real(path, data)
        with patch.object(folder_icons, '_write', refuse):
            report = folder_icons.apply(self.root, platform='win32')
        self.assertEqual(report.stopped[0].name, 'Master System')
        self.assertIn('PermissionError', report.stopped[1])
        self.assertEqual([path.name for path in report.marked], ['Games'])
        self.assertFalse((self.root / 'Neo Geo' / 'desktop.ini').exists())             # the pass ended there

    def test_what_is_not_a_games_folder_gets_nothing(self):
        other = Path(self.temp.name) / 'Elsewhere'
        (other / 'Pictures').mkdir(parents=True)
        self.assertEqual(folder_icons.apply(other, platform='win32').marked, [])
        self.assertEqual(os.listdir(other), ['Pictures'])
        self.assertFalse(folder_icons.is_games_folder(Path(other.anchor)))             # a drive's root never


class LinuxFiles(Fixture):
    """KDE's `.directory` and gio's metadata, the commands replaced: nothing here ran on a real desktop."""

    def gio(self, value=None, answers=True):
        calls = []

        def run(command, **options):
            calls.append(command[1:])
            text = f'attributes:\n  metadata::custom-icon: {value}\n' if value and command[1] == 'info' else ''
            return subprocess.CompletedProcess(command, 0 if answers else 1, text, '')
        return calls, [patch('shutil.which', lambda name: '/usr/bin/gio'), patch.object(folder_icons.subprocess, 'run', run)]

    def test_kde_gets_a_directory_file_with_an_absolute_path_and_gio_its_metadata(self):
        calls, patches = self.gio()
        with contextlib.ExitStack() as stack:
            for item in patches:
                stack.enter_context(item)
            report = folder_icons.apply(self.root, platform='linux')
        self.assertEqual(len(report.marked), 3)
        folder = self.root / 'Neo Geo'
        picture = self.pictures(folder, '*.png')[0]
        self.assertRegex(picture, r'^folder-[0-9a-f]{8}\.png$')
        self.assertEqual((folder / '.directory').read_text(encoding='utf-8'),
                         f'# Retro-Recomp folder icon\n[Desktop Entry]\nIcon={folder / "datas" / picture}\n')
        self.assertTrue(Path(f'{folder / "datas" / picture}').is_absolute())
        sets = [call for call in calls if call[0] == 'set' and str(folder) in call]
        self.assertEqual(sets, [['set', '-t', 'string', '--', str(folder), 'metadata::custom-icon',
                                 (folder / 'datas' / picture).as_uri()]])

    def test_a_directory_file_or_a_gio_icon_that_is_not_ours_is_left_alone(self):
        folder = self.root / 'Neo Geo'
        (folder / '.directory').write_text('[Desktop Entry]\nIcon=mine\n', encoding='utf-8')
        calls, patches = self.gio(value='file:///home/me/pic.png')
        with contextlib.ExitStack() as stack:
            for item in patches:
                stack.enter_context(item)
            report = folder_icons.apply(self.root, platform='linux')
        self.assertEqual([path.name for path in report.foreign], ['Neo Geo'])
        self.assertEqual((folder / '.directory').read_text(encoding='utf-8'), '[Desktop Entry]\nIcon=mine\n')
        self.assertFalse([call for call in calls if call[0] == 'set' and str(folder) in call])
        # a foreign .directory with a free gio entry: gio alone is set
        other = self.root / 'Master System'
        (other / '.directory').write_text('[Desktop Entry]\nIcon=mine\n', encoding='utf-8')
        calls, patches = self.gio()
        with contextlib.ExitStack() as stack:
            for item in patches:
                stack.enter_context(item)
            folder_icons.apply(self.root, platform='linux')
        self.assertTrue([call for call in calls if call[0] == 'set' and str(other) in call])
        self.assertEqual((other / '.directory').read_text(encoding='utf-8'), '[Desktop Entry]\nIcon=mine\n')

    def test_without_gio_or_where_gio_refuses_nothing_fails(self):
        with patch('shutil.which', lambda name: None):
            report = folder_icons.apply(self.root, platform='linux')
        self.assertEqual((len(report.marked), report.stopped), (3, None))
        calls, patches = self.gio(answers=False)
        with contextlib.ExitStack() as stack:
            for item in patches:
                stack.enter_context(item)
            self.assertEqual(len(folder_icons.apply(self.root, platform='linux').current), 3)

    def test_switching_off_removes_ours(self):
        with patch('shutil.which', lambda name: None):
            folder_icons.apply(self.root, platform='linux')
            (self.root / 'Neo Geo' / 'Mario').write_bytes(b'ELF')
            report = folder_icons.remove(self.root, platform='linux')
        self.assertEqual(len(report.removed), 3)
        self.assertEqual(sorted(path.name for path in self.root.rglob('*') if path.is_file()),
                         ['Mario', 'Retro-Recomp.ini', 'Retro-Recomp.ini'])


class Entry(Fixture):
    def test_after_a_conversion_the_machine_folder_and_the_games_folder_take_their_icons(self):
        exe = self.root / 'Master System' / 'Alex Kidd.exe'
        exe.write_bytes(b'MZ')
        report = folder_icons.after_conversion(exe, 'sms', online=False, preferences={}, platform='win32')
        self.assertEqual(sorted(path.name for path in report.marked), ['Games', 'Master System'])
        self.assertFalse((self.root / 'Neo Geo' / 'desktop.ini').exists())

    def test_the_option_off_or_a_file_outside_a_machine_folder_does_nothing(self):
        exe = self.root / 'Master System' / 'Alex Kidd.exe'
        self.assertIsNone(folder_icons.after_conversion(exe, 'sms', preferences={'folder_icons': False}, platform='win32'))
        self.assertIsNone(folder_icons.after_conversion(self.root / 'Hacks' / 'x.exe', 'sms', preferences={}, platform='win32'))
        self.assertFalse((self.root / 'desktop.ini').exists())

    def test_a_test_run_never_marks_the_owners_own_export_folder(self):
        from retrorecomp.paths import export_directory
        games = export_directory() / 'Games'
        with patch.object(folder_icons, 'mark_folder', side_effect=AssertionError('written')), \
                patch.object(folder_icons, 'machine_folders', lambda root: [(root / 'Master System', 'sms')]), \
                patch.object(folder_icons, 'is_games_folder', lambda root: True):
            self.assertEqual(folder_icons.apply(games).marked, [])
            self.assertEqual(folder_icons.remove(games).removed, [])
            self.assertIsNone(folder_icons.after_conversion(games / 'Master System' / 'a.exe', 'sms', preferences={}))

    def test_the_default_is_one_constant(self):
        self.assertIs(folder_icons.enabled({}), folder_icons.DEFAULT_ON)
        self.assertTrue(folder_icons.enabled({'folder_icons': True}))
        self.assertFalse(folder_icons.enabled({'folder_icons': False}))

    def test_an_error_never_reaches_the_conversion(self):
        with patch.object(folder_icons, 'machine_folder_of', side_effect=RuntimeError('boom')):
            report = folder_icons.after_conversion(self.root / 'Master System' / 'a.exe', 'sms', preferences={})
        self.assertIn('RuntimeError', report.stopped[1])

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


class Window(unittest.TestCase):
    """The Options switch and the start-up pass of the bridge, the worker replaced: what each one asks for."""

    def stub(self):
        from retrorecomp.ui_bridge_options import OptionsServices
        calls = []

        class Stub(OptionsServices):
            saved = {}

            def start_folder_icons(self, root, what='apply'):
                calls.append((Path(root).name, what))
        return Stub(), calls

    def test_the_page_offers_the_option_with_the_default_constant(self):
        from retrorecomp.ui_bridge_options import COMMON_FLAGS
        self.assertIn((folder_icons.PREFERENCE, folder_icons.DEFAULT_ON), COMMON_FLAGS)

    def test_switching_on_marks_the_existing_folders_and_off_takes_ours_away(self):
        stub, calls = self.stub()
        with patch('retrorecomp.paths.preferred_games_root', lambda saved: (Path('/g') / saved.get('output', 'one'), True)):
            stub.folder_icons_changed({'folder_icons': False}, {'folder_icons': True})
            stub.folder_icons_changed({'folder_icons': True}, {'folder_icons': False})
            stub.folder_icons_changed({'folder_icons': True}, {'folder_icons': True})                        # nothing changed
            stub.folder_icons_changed({'folder_icons': True, 'output': 'a'}, {'folder_icons': True, 'output': 'b'})  # another folder
            stub.folder_icons_changed({'folder_icons': False, 'output': 'a'}, {'folder_icons': False, 'output': 'b'})
        self.assertEqual(calls, [('one', 'apply'), ('one', 'remove'), ('b', 'apply')])

    def test_the_first_reading_of_the_start_marks_the_folders_once_and_only_when_on(self):
        from retrorecomp import ui_bridge
        for saved, expected in (({}, 1), ({'folder_icons': False}, 0)):
            stub, calls = self.stub()
            stub.saved = saved
            with patch.object(ui_bridge, 'preferred_games_root', lambda prefs: (Path('/games'), False)):
                ui_bridge.Bridge.folder_icons_at_start(stub)
                ui_bridge.Bridge.folder_icons_at_start(stub)
            self.assertEqual(len(calls), expected, saved)

    def test_a_pass_that_stops_says_one_english_line(self):
        from retrorecomp import ui_bridge
        said = []
        stub, _ = self.stub()
        stub.log_tr = lambda key, **values: said.append((key, values))
        report = folder_icons.Report(stopped=(Path('/games/Neo Geo'), 'PermissionError: read-only'))
        with patch.object(folder_icons, 'apply', lambda root: report):
            ui_bridge.OptionsServices.start_folder_icons(stub, Path('/games'))
            for _ in range(200):
                if said:
                    break
                time.sleep(0.05)
        self.assertEqual([key for key, _ in said], ['folder_icons_stopped'])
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
        report = folder_icons.apply(self.root)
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
        folder_icons.apply(self.root)
        shutil.rmtree(self.root / 'Neo Geo')                                              # a read-only mark would refuse this
        self.assertFalse((self.root / 'Neo Geo').exists())


if __name__ == '__main__':
    unittest.main()
