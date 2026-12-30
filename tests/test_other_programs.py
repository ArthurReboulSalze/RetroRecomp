"""« Other », the player's own programs in the front-end (retrorecomp/other_programs.py, other_shortcuts.py, other_start.py, ui_bridge_programs.py).
The programs started here are this Python, without a window."""
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from retrorecomp import game_presence, other_programs, other_shortcuts, other_start, ui_bridge_programs
from retrorecomp.other_programs import Programs, Refused
from retrorecomp.other_shortcuts import Choice

WINDOWS = os.name == 'nt'
HERE = other_programs.here()
PATH = r'C:\Games\Game One\one.exe' if WINDOWS else '/opt/game one/one'
# a program that shows nothing: Python without its console on Windows
PYTHON = str(Path(sys.executable).with_name('pythonw.exe')) if WINDOWS else sys.executable
PIXEL = other_shortcuts._png(__import__('PIL.Image', fromlist=['Image']).new('RGBA', (8, 12), (200, 20, 20, 255)))


# An address no PC knows, so that nothing of the player's could open even if a guard broke; `outside` refuses to open any in a test run.
NOWHERE = 'rr-no-such-launcher://game/1'


def setUpModule():
    """Nothing here may leave for a real program of this PC, with any version of the code (a test opened the owner's Steam, 27 December 2026)."""
    for name in ('os.startfile', 'webbrowser.open'):
        patcher = mock.patch(name, create=True, side_effect=AssertionError(f'{name} in a test'))
        patcher.start()
        unittest.addModuleCleanup(patcher.stop)


def entry(number=1, **more):
    return {'id': f'{number:064x}', 'name': f'Game {number}', 'platform': HERE, 'kind': 'file', 'target': PATH, 'picture': 'own', 'added': 1_700_000_000, **more}


def arguments(*words):
    return subprocess.list2cmdline(words) if WINDOWS else shlex.join(words)


class Case(unittest.TestCase):
    def setUp(self):
        room = tempfile.TemporaryDirectory(prefix='rr-other-', ignore_cleanup_errors=True)
        self.addCleanup(room.cleanup)
        (Path(room.name) / 'settings').mkdir()
        self.root = Path(room.name).resolve()         # Windows may name the temporary folder shortly (RUNNER~1); a shortcut gives the long name

    def write(self, value):
        text = value if isinstance(value, str) else json.dumps(value)
        (self.root / 'settings/front-end-other.json').write_text(text, encoding='utf-8')
        return Programs(self.root)

    def kept(self):
        return json.loads((self.root / 'settings/front-end-other.json').read_text(encoding='utf-8'))


class FileTests(Case):
    def test_a_program_is_added_changed_and_taken_out(self):
        programs = Programs(self.root)
        self.assertEqual(programs.all(), [])
        added = programs.save(Choice('One', 'file', PATH, '-x', ''), ' Game   One ', icon=PIXEL)
        self.assertEqual((added.name, added.target, added.arguments, added.picture, added.key[:6]), ('Game One', PATH, '-x', 'own', 'other:'))
        self.assertRegex(added.id, '^[0-9a-f]{64}$')
        self.assertEqual(Programs(self.root).all(), [added])
        self.assertEqual((programs.icon(added), programs.picture(added)), (PIXEL, None))
        changed = programs.save(Choice('One', 'file', PATH), 'Other name', PIXEL, identity=added.id)
        self.assertEqual((changed.id, changed.name, changed.arguments, changed.picture, programs.picture(changed)), (added.id, 'Other name', '', 'chosen', PIXEL))
        programs.favorite([changed.key], True)
        self.assertTrue(Programs(self.root).get(changed.key).favorite)
        programs.remove(changed.key)
        self.assertEqual((self.kept()['programs'], list((self.root / 'front-end-other').iterdir())), ([], []))

    def test_a_file_that_does_not_read_is_refused_whole_and_put_aside(self):
        for text in ('', '{"format": 1, "programs": [', '[]', '{"format": 1}', '{"format": "1", "programs": []}', '{"programs": []}', '[' * 100000):
            programs = self.write(text)
            self.assertEqual((programs.all(), programs.unreadable), ([], True), text[:40])
        programs.save(Choice('One', 'file', PATH), 'One')
        self.assertEqual(len(Programs(self.root).all()), 1)
        aside, = (self.root / 'settings').glob('front-end-other.unreadable-*.json')
        self.assertEqual(aside.read_text(encoding='utf-8'), '[' * 100000, 'the player\'s file is not lost')
        # and a second one never takes its place
        self.write('{')
        Programs(self.root).save(Choice('One', 'file', PATH), 'One')
        self.assertEqual(sorted(path.stat().st_size for path in (self.root / 'settings').glob('front-end-other.unreadable-*.json')), [1, 100000])

    def test_a_file_held_by_another_program_is_not_a_damaged_one(self):
        self.write({'format': 1, 'programs': [entry(1), entry(2), entry(3)]})
        with mock.patch('retrorecomp.other_programs.read_json', side_effect=PermissionError(13, 'held')):
            programs = Programs(self.root)
            self.assertEqual((programs.all(), programs.held, programs.unreadable), ([], True, False))
            for change in (lambda: programs.save(Choice('New', 'file', PATH), 'New'), lambda: programs.remove(f'other:{1:064x}'), lambda: programs.favorite([], True)):
                with self.assertRaisesRegex(Refused, 'other_not_kept'):
                    change()
        self.assertEqual((len(self.kept()['programs']), list(self.root.glob('*unreadable*'))), (3, []))
        programs.save(Choice('New', 'file', PATH), 'New')
        self.assertEqual([program.name for program in programs.all()], ['Game 1', 'Game 2', 'Game 3', 'New'])

    @unittest.skipUnless(WINDOWS, 'Windows')
    def test_a_file_opened_without_sharing_is_waited_for(self):
        self.write({'format': 1, 'programs': [entry(1)]})
        import ctypes
        kernel = ctypes.WinDLL('kernel32')
        kernel.CreateFileW.restype = ctypes.c_void_p
        kernel.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
        held = kernel.CreateFileW(str(self.root / 'settings/front-end-other.json'), 0x80000000, 0, None, 3, 0, None)
        programs = Programs(self.root)
        self.assertTrue(programs.held)
        kernel.CloseHandle(ctypes.c_void_p(held))
        programs.read()
        self.assertEqual(([program.name for program in programs.all()], programs.held), (['Game 1'], False))

    def test_two_windows_on_one_folder_keep_what_the_other_added(self):
        one, two = Programs(self.root), Programs(self.root)
        one.save(Choice('A', 'file', PATH), 'from A')
        two.save(Choice('B', 'file', PATH), 'from B')
        self.assertEqual([program.name for program in Programs(self.root).all()], ['from A', 'from B'])

    def test_another_program_without_an_icon_does_not_keep_the_first_ones(self):
        programs = Programs(self.root)
        added = programs.save(Choice('One', 'file', PATH), 'One', icon=PIXEL)
        programs.save(Choice('One', 'file', PATH), 'One', identity=added.id)
        self.assertEqual(programs.icon(added), PIXEL, 'the same program')
        programs.save(Choice('Two', 'file', PATH), 'Two', icon=b'', identity=added.id)
        self.assertIsNone(programs.icon(added))

    def test_a_later_format_is_never_written_over(self):
        programs = self.write({'format': 2, 'programs': [entry()]})
        self.assertEqual(programs.all(), [])
        with self.assertRaisesRegex(Refused, 'other_newer'):
            programs.save(Choice('One', 'file', PATH), 'One')
        self.assertEqual(self.kept()['format'], 2)

    def test_an_entry_that_breaks_a_rule_is_not_shown_and_stays_as_it_is(self):
        relative = 'one.exe' if WINDOWS else 'one'
        broken = [entry(2, target=relative), entry(3, target=''), entry(4, target=PATH + '\n'), entry(5, id='../../x'), entry(6, name=''), entry(7, name=3),
                  entry(8, picture='C:/other.png'), entry(9, folder=relative), entry(10, kind='link', target='https://example.org'), entry(11, added='now'),
                  entry(12, arguments=['a']), entry(13, kind='script'), 'text', None]
        if WINDOWS:
            broken += [entry(14, target=r'C:\Games\readme.txt'), entry(15, target=r'\\?\C:\a.exe'), entry(16, target=r'C:\a" & calc.exe'), entry(17, target=r'\a.exe')]
        others = [entry(20, platform='android', kind='app', target='a70.example.game', activity='a.b.Main'), entry(21, platform='macos')]
        programs = self.write({'format': 1, 'programs': [entry(1), *broken, *others], 'later': {'x': 1}})
        self.assertEqual([program.name for program in programs.all()], ['Game 1'])
        programs.favorite([f'other:{1:064x}'], True)
        kept = self.kept()
        self.assertEqual((kept['programs'][1:], kept['later']), ([*broken, *others], {'x': 1}))

    def test_only_a_launchers_address_is_taken_and_never_a_web_page(self):
        good = ('steam://rungameid/440', 'steam://run/440/', 'com.epicgames.launcher://apps/ab12%3Acd%3AGame?action=launch&silent=true', 'uplay://launch/123/0',
                'origin2://game/launch?offerIds=OFB-EAST:1', 'origin2://game/launch/?offerIds=OFB-EAST:1,2&autoDownload=1', 'link2ea://launchgame/1182480?platform=steam&theme=x',
                'battlenet://WTCG')
        bad = ('https://example.org', 'http://example.org/steam://rungameid/1', 'steam://uninstall/440', 'steam://openurl/https://example.org', 'steam://run/440//--evil/',
               'file:///C:/x.exe', 'javascript:alert(1)', 'com.epicgames.launcher://apps/x?action=uninstall', 'origin2://game/launch?offerIds=1&cmdParams=-evil', 'link2ea://launchgame/1?cmdParams=-evil',
               'link2ea://launchgame/1&cmdParams=-evil', 'steam://rungameid/440\nhttps://example.org', 'ms-settings:', '', None)
        self.assertEqual([link for link in good if not other_programs.link_allowed(link)], [])
        self.assertEqual([link for link in bad if other_programs.link_allowed(link)], [])
        shown = other_programs.read_entry(entry(kind='link', target=good[0]))
        self.assertEqual(shown is not None, WINDOWS, 'on Windows only')

    def test_nothing_else_writes_or_reads_it(self):
        """A path to run comes from the player's own choice: no bundle, shared file, match, report or request knows this list."""
        root = Path(other_programs.__file__).parent
        named = {path.name for path in root.rglob('*.py') if 'other_programs' in path.read_text(encoding='utf-8') or 'front-end-other' in path.read_text(encoding='utf-8')}
        self.assertEqual(named - {'stamp_inputs.py', 'data_places.py'}, {'other_programs.py', 'other_shortcuts.py', 'other_start.py', 'ui_bridge_programs.py', 'ui_bridge_front_end.py'})
        saves = {path.name for path in root.rglob('*.py') if '.save(' in path.read_text(encoding='utf-8') and 'other_shortcuts.read' in path.read_text(encoding='utf-8')}
        self.assertEqual(saves, {'ui_bridge_programs.py'})


class ShortcutTests(Case):
    def test_a_file_that_is_no_program_is_refused(self):
        text = self.root / 'read me.txt'
        text.write_text('x')
        for path in (text, self.root, self.root / 'none.exe', 'relative.exe'):
            with self.assertRaises(Refused):
                other_shortcuts.read(path)

    @unittest.skipUnless(WINDOWS, 'Windows')
    def test_a_windows_program_gives_its_name_and_its_icon(self):
        choice = other_shortcuts.read(sys.executable)
        self.assertEqual((choice.name, choice.kind, choice.target), ('python', 'file', sys.executable))
        from io import BytesIO
        from PIL import Image
        image = Image.open(BytesIO(choice.icon))
        self.assertEqual((image.size, image.mode), ((256, 256), 'RGBA'))
        self.assertEqual(image.getpixel((0, 0))[3], 0, 'clear around it')
        self.assertGreater(sum(1 for alpha in image.getchannel('A').tobytes() if alpha > 200), 5000)

    @unittest.skipUnless(WINDOWS, 'Windows')
    def test_a_windows_shortcut_is_read_once(self):
        def shortcut(name, target, words='', folder=''):
            link, file = other_shortcuts.shell_link()
            from retrorecomp.native_dialog import _method, _release
            import ctypes
            for slot, text in ((20, target), (11, words), (9, folder)):
                if text:
                    self.assertEqual(_method(link, slot, ctypes.c_wchar_p)(text), 0)
            path = self.root / name
            self.assertEqual(_method(file, 6, ctypes.c_wchar_p, ctypes.c_int)(str(path), 1), 0)
            _release(file), _release(link)
            return path
        choice = other_shortcuts.read(shortcut('My game.lnk', sys.executable, '-c "print(1)"', str(self.root)))
        self.assertEqual((choice.name, choice.target.lower(), choice.arguments, choice.folder), ('My game', sys.executable.lower(), '-c "print(1)"', str(self.root)))
        self.assertTrue(choice.icon)
        # Windows replaces %NAME%, and nothing else of the text
        odd = self.root / 'Ca$$h $HOME' / 'game.exe'
        odd.parent.mkdir()
        odd.write_bytes(b'MZ')
        said = '--rate 50%% --money $$5 --who $USERNAME ${PATH} 100% --at %SystemRoot%'
        choice = other_shortcuts.read(shortcut('Odd.lnk', str(odd), said, str(odd.parent)))
        self.assertEqual((choice.target, choice.folder), (str(odd), str(odd.parent)))
        self.assertEqual(choice.arguments.lower(), said.replace('%SystemRoot%', os.environ['SystemRoot']).lower())
        gone = shortcut('Gone.lnk', str(self.root / 'gone.exe'))
        with self.assertRaisesRegex(Refused, 'other_no_file'):
            other_shortcuts.read(gone)
        (self.root / 'a.txt').write_text('x')
        with self.assertRaisesRegex(Refused, 'other_not_program'):
            other_shortcuts.read(shortcut('Text.lnk', str(self.root / 'a.txt')))

    @unittest.skipUnless(WINDOWS, 'Windows')
    def test_an_internet_shortcut_is_taken_for_a_launcher_only(self):
        def url(address):
            path = self.root / 'Half-Life 2.url'
            path.write_text(f'[{{000214A0-0000-0000-C000-000000000046}}]\nProp3=19,0\n[InternetShortcut]\nIDList=\nIconIndex=0\nURL={address}\nIconFile={sys.executable}\n')
            return path
        choice = other_shortcuts.read(url('steam://rungameid/220'))
        self.assertEqual((choice.name, choice.kind, choice.target, bool(choice.icon)), ('Half-Life 2', 'link', 'steam://rungameid/220', True))
        for address in ('https://store.steampowered.com/app/220', 'steam://uninstall/220', ''):
            with self.assertRaisesRegex(Refused, 'other_not_launcher'):
                other_shortcuts.read(url(address))

    def test_a_text_cut_in_the_middle_of_a_letter_is_only_refused(self):
        for text in ('[InternetShortcut]\nURL=https://example.org\n', '[Desktop Entry]\nType=Application\nExec=\n'):
            for name in ('a.url', 'a.desktop'):
                path = self.root / name
                path.write_bytes(text.encode('utf-16')[:-1])
                with self.assertRaises(Refused):
                    (other_shortcuts._windows if name == 'a.url' else other_shortcuts.read_desktop)(path)

    def test_an_icon_beyond_the_bounds_or_of_another_kind_is_not_read(self):
        from io import BytesIO
        from PIL import Image
        eps = BytesIO()
        Image.new('RGB', (4, 4)).save(eps, format='EPS')
        wide = BytesIO()
        Image.new('1', (17000, 1000)).save(wide, format='PNG')
        self.assertEqual([other_shortcuts.image_png(payload, 64) for payload in (eps.getvalue(), wide.getvalue(), PIXEL[:40], b'')], [None] * 4)
        self.assertTrue(other_shortcuts.image_png(PIXEL, 64))
        (self.root / 'big.png').write_bytes(PIXEL + bytes(other_shortcuts.MOST_BYTES))
        with mock.patch.object(Path, 'read_bytes', side_effect=AssertionError('read')):
            self.assertIsNone(other_shortcuts.desktop_icon((self.root / 'big.png').as_posix() if not WINDOWS else '/none', roots=[]))

    @unittest.skipIf(WINDOWS, 'Linux')
    def test_a_linux_program_needs_the_right_to_run(self):
        image = self.root / 'Game.AppImage'
        image.write_bytes(b'\x7fELF')
        with self.assertRaisesRegex(Refused, 'other_no_right'):
            other_shortcuts.read(image)
        image.chmod(0o755)
        choice = other_shortcuts.read(image)
        self.assertEqual((choice.name, choice.target, choice.icon), ('Game', str(image), None))
        text = self.root / 'README'
        text.write_text('read me')
        text.chmod(0o755)                   # as every file of a Windows disk is
        with self.assertRaisesRegex(Refused, 'other_not_program'):
            other_shortcuts.read(text)

    @unittest.skipIf(WINDOWS, 'Linux')
    def test_a_desktop_file_is_read_once(self):
        (self.root / 'icon.png').write_bytes(PIXEL)
        path = self.root / 'org.game.desktop'

        def write(line, more=''):
            path.write_text(f'[Desktop Entry]\nType=Application\nName=My game\nExec={line}\nPath={self.root}\nIcon={self.root}/icon.png\n{more}[Desktop Action x]\nExec=false\n')
            return path
        choice = other_shortcuts.read(write('env A=1 "/opt/my game/run" --name "a b" %U --icon %i 100%%'))
        self.assertEqual((choice.name, Path(choice.target).name, choice.folder), ('My game', 'env', str(self.root)))
        self.assertEqual(shlex.split(choice.arguments), ['A=1', '/opt/my game/run', '--name', 'a b', '--icon', '100%'])
        self.assertTrue(choice.icon)
        for line, more in (('no-such-program-here', ''), ('env "a', ''), ('', ''), ('env', 'Terminal=true\n')):
            with self.assertRaisesRegex(Refused, 'other_not_program'):
                other_shortcuts.read(write(line, more))


class StartTests(Case):
    """Real programs, without a window."""

    def program(self, code, **more):
        script = self.root / f'{len(list(self.root.iterdir()))}.py'
        script.write_text('import os, subprocess, sys, time\n' + code, encoding='utf-8')
        return other_programs.Program(**{'id': '1' * 64, 'name': 'x', 'kind': 'file', 'target': PYTHON, 'arguments': arguments(str(script)), 'folder': str(self.root),
                                         **more})

    def wait(self, follow, most=20.0):
        began = time.monotonic()
        while not follow.ended():
            self.assertLess(time.monotonic() - began, most)
            time.sleep(0.05)
        return time.monotonic() - began

    def test_a_program_runs_in_its_folder_without_our_own_variables(self):
        with mock.patch.dict(os.environ, {'RETRO_RECOMP_DATA_DIR': 'x', '_MEIPASS2': 'x', '_PYI_ARCHIVE_FILE': 'x', 'KEPT': 'yes'}):
            follow = other_start.start(self.program('open("said.txt", "w").write(repr((os.getcwd(), sorted(k for k in os.environ if k in '
                                                    '("RETRO_RECOMP_DATA_DIR", "_MEIPASS2", "_PYI_ARCHIVE_FILE", "KEPT")))))'))
        self.wait(follow)
        folder, names = eval((self.root / 'said.txt').read_text())
        self.assertEqual((os.path.realpath(folder).lower(), names), (os.path.realpath(self.root).lower(), ['KEPT']))

    def test_our_build_tools_are_not_given_to_it(self):
        from retrorecomp.toolchain import tools_directory
        tools, own = tools_directory(), str(self.root / 'their tools')
        given = {'Path' if WINDOWS else 'PATH': os.pathsep.join([str(tools / 'llvm-mingw/bin'), own, str(tools / 'cmake/bin'), str(tools) + ' of mine']), 'PYTHONIOENCODING': 'utf-8',
                 'ZIG_GLOBAL_CACHE_DIR': str(tools / 'zig'), 'RETRO_RECOMP_ANVIL_PROGRAM': 'x', 'HOME': 'h'}
        self.assertEqual(other_start.environment(given), {'Path' if WINDOWS else 'PATH': os.pathsep.join([own, str(tools) + ' of mine']), 'HOME': 'h'})

    @unittest.skipUnless(WINDOWS, 'Windows')
    def test_a_program_left_running_keeps_no_handle(self):
        stop = self.root / 'stop'
        self.addCleanup(stop.touch)
        follow = other_start.start(self.program(f'while not os.path.exists({str(stop)!r}): time.sleep(0.05)'))
        self.assertTrue(follow.job)
        follow.leave()
        self.assertIsNone(follow.job)
        self.assertIsNone(follow.process.poll(), 'it runs on')
        stop.touch()
        follow.process.wait(20)

    def test_a_launcher_that_leaves_before_its_game_is_followed_to_the_games_end(self):
        """The launcher ends at once; its game, which has a session of its own on Linux, goes on until it is told to end."""
        stop = self.root / 'stop'
        game = f'import os, time\nopen({str(self.root / "began")!r}, "w").close()\nwhile not os.path.exists({str(stop)!r}): time.sleep(0.05)'
        extra = 'creationflags=0x8' if WINDOWS else 'start_new_session=True'
        follow = other_start.start(self.program(f'subprocess.Popen([sys.executable, "-c", {game!r}], {extra})'))
        self.addCleanup(stop.touch)
        deadline = time.monotonic() + 20
        while not (self.root / 'began').exists() or follow.process.poll() is None:
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.05)
        for _ in range(10):
            self.assertFalse(follow.ended(), 'the launcher left, the game runs')
            time.sleep(0.05)
        stop.touch()
        self.wait(follow)

    def test_a_program_that_hands_over_to_one_already_running_has_ended(self):
        stop = self.root / 'stop'
        already = subprocess.Popen([PYTHON, '-c', f'import os, time\nwhile not os.path.exists({str(stop)!r}): time.sleep(0.05)'])
        try:
            self.wait(other_start.start(self.program('open("asked", "w").close()')))
            self.assertTrue((self.root / 'asked').exists())
            self.assertIsNone(already.poll())
        finally:
            stop.touch()
            already.wait(20)

    def test_one_that_is_gone_or_cannot_be_started_says_so(self):
        with self.assertRaisesRegex(Refused, 'other_gone'):
            other_start.start(self.program('', target=str(self.root / ('none.exe' if WINDOWS else 'none'))))
        broken = self.root / ('broken.exe' if WINDOWS else 'broken')
        broken.write_bytes(b'not a program')
        broken.chmod(0o755)
        with self.assertRaisesRegex(Refused, 'other_start_failed'):
            other_start.start(self.program('', target=str(broken), arguments=''))
        with self.assertRaisesRegex(Refused, 'other_start_failed'):
            other_start.start(self.program('', target='relative.exe'))

    @unittest.skipUnless(WINDOWS, 'Windows')
    def test_administrator_rights_are_asked_by_windows(self):
        program = self.program('')
        refused = OSError(22, 'elevation', None, other_start.ELEVATION_REQUIRED)
        with mock.patch('subprocess.Popen', side_effect=refused), mock.patch.object(other_start, '_shell_execute', return_value=0) as asked:
            free = []
            asked.side_effect = lambda request: free.append(other_start._starting.acquire(blocking=False) and other_start._starting.release() is None) or 0
            follow = other_start.start(program, 1234)
            request = asked.call_args.args[0]
            self.assertEqual((request.window, free), (1234, [True]), 'over our window, and nothing of ours held while Windows waits for the player')
            self.assertEqual((request.file, request.parameters, request.directory, request.verb), (program.target, program.arguments, str(self.root), None))
            self.assertTrue(follow.ended(), 'Windows gave no process to follow')
        with mock.patch('subprocess.Popen', side_effect=refused), mock.patch.object(other_start, '_shell_execute', return_value=other_start.CANCELLED), \
                self.assertRaises(other_start.Cancelled):
            other_start.start(program)

    @unittest.skipUnless(WINDOWS, 'Windows')
    def test_a_batch_file_goes_through_cmd_and_keeps_its_words(self):
        folder = self.root / 'a & b (1) %OS% x%CD%y'
        folder.mkdir()
        batch = folder / 'go now.bat'
        batch.write_text('@echo off\r\necho %~1>"%~dp0said.txt"\r\n')
        hidden = subprocess.STARTUPINFO(dwFlags=subprocess.STARTF_USESHOWWINDOW, wShowWindow=0)
        with mock.patch.object(other_start, '_shown', return_value=hidden):
            self.wait(other_start.start(self.program('', target=str(batch), arguments='"two words"', folder='')))
        self.assertEqual((folder / 'said.txt').read_text().strip(), 'two words')

    def test_no_test_run_ever_reaches_a_launcher_or_the_administrator_question(self):
        for reach in (lambda: other_start.link_opener(NOWHERE), lambda: other_start.open_link(NOWHERE), lambda: other_start._shell_execute(None)):
            with mock.patch('subprocess.Popen', side_effect=AssertionError('started')), self.assertRaisesRegex(RuntimeError, 'A test run never reaches'):
                reach()
        # nor a converter started by a test or a probe, which does not know it is one
        ask = f'from retrorecomp import other_start\ntry: other_start.link_opener({NOWHERE!r})\nexcept Exception as error: print(type(error).__name__)'
        root = Path(other_start.__file__).parents[1]
        said = subprocess.run([sys.executable, '-B', '-c', ask], cwd=root, env={**os.environ, 'RETRO_RECOMP_SINGLE_INSTANCE': '0', 'RETRO_RECOMP_TESTING': ''}, text=True,
                              capture_output=True, creationflags=0x08000000 if WINDOWS else 0)
        self.assertEqual(said.stdout.strip(), 'RuntimeError', said.stderr)
        # and every way out of these modules passes by that guard
        text = ''.join((root / 'retrorecomp' / f'{name}.py').read_text(encoding='utf-8') for name in ('other_programs', 'other_shortcuts', 'other_start', 'ui_bridge_programs'))
        self.assertEqual([word for word in ('startfile', 'webbrowser', 'xdg-open', 'ShellExecuteW', 'os.system') if word in text], [])
        self.assertEqual((text.count('ShellExecuteExW('), text.count('FileProtocolHandler'), text.count("outside('")), (1, 1, 2))

    @unittest.skipUnless(WINDOWS, 'Windows')
    def test_a_launchers_address_is_opened_by_the_system_alone(self):
        """The system's opener is an authored program here, and the address one that no PC knows."""
        import re
        opened = self.root / 'opened.txt'
        script = self.root / 'opener.py'
        script.write_text('import ctypes, os, sys\nkernel = ctypes.windll.kernel32\nroom = ctypes.create_unicode_buffer(999)\nkernel.GetDllDirectoryW(999, room)\n'
                          'kernel.GetCurrentProcess.restype = ctypes.c_void_p\nkernel.GetPriorityClass.argtypes = [ctypes.c_void_p]\n'
                          'said = repr((sys.argv[1:], room.value, kernel.GetPriorityClass(kernel.GetCurrentProcess()), [k for k in os.environ if k.startswith(("RETRO_", "_PYI_"))]))\n'
                          f'open({str(opened) + ".part"!r}, "w").write(said)\nos.replace({str(opened) + ".part"!r}, {str(opened)!r})')
        link = self.program('', kind='link', target=NOWHERE)
        kernel = other_start._kernel()
        self.addCleanup(kernel.SetDllDirectoryW, None)
        with mock.patch.object(other_programs, 'LINKS', (re.compile(re.escape(NOWHERE)),)), mock.patch.object(sys, '_MEIPASS', str(self.root), create=True), \
                mock.patch.object(other_start, 'link_opener', return_value=(PYTHON, f'"{script}"')), mock.patch('retrorecomp.run_priority.player_flags', return_value=0x4000), \
                mock.patch.dict(os.environ, {'_PYI_ARCHIVE_FILE': 'x'}):
            kernel.SetDllDirectoryW(str(self.root))         # as the packaged program has it
            self.assertTrue(other_start.start(link).ended())
            with self.assertRaises(Refused):
                other_start.start(self.program('', kind='link', target='https://example.org'))
            deadline = time.monotonic() + 20
            while not opened.exists():
                self.assertLess(time.monotonic(), deadline)
                time.sleep(0.02)
            self.assertEqual(eval(opened.read_text()), ([NOWHERE], '', 0x4000, []), 'the address, none of our libraries, the priority of a program, none of our variables')
            with mock.patch.object(other_start, 'link_opener', side_effect=FileNotFoundError), self.assertRaisesRegex(Refused, 'other_no_launcher'):
                other_start.start(link)


class Bridge(ui_bridge_programs.ProgramServices):
    def __init__(self, root):
        self.events, self.game_process, self.saved, self.marked = [], None, {}, []
        self.channel = SimpleNamespace(event=lambda name, **fields: self.events.append((name, fields)))
        self.tr = lambda key, **values: key
        self.programs_setup()
        self.programs_file = Programs(root)

    def played_memory(self):
        return SimpleNamespace(mark_played=self.marked.append)


class ServiceTests(Case):
    def setUp(self):
        super().setUp()
        self.bridge = Bridge(self.root)
        self.program = self.root / ('game.exe' if WINDOWS else 'game')
        self.program.write_bytes(b'#!/bin/sh\n')
        self.program.chmod(0o755)

    def add(self):
        shown = self.bridge.op_program_read(str(self.program))
        self.assertEqual((shown['key'], shown['program'], shown['name'], shown['picture']), (None, str(self.program), 'game', None))
        return self.bridge.op_program_save(shown['draft'], 'My game')['key']

    def told(self, name, most=10.0):
        began = time.monotonic()
        while not (found := [fields for event, fields in self.bridge.events if event == name]):
            self.assertLess(time.monotonic() - began, most, name)
            time.sleep(0.02)
        return found[-1]

    def test_the_card_works_on_what_the_player_chose(self):
        key = self.add()
        listed, = self.bridge.op_programs()['programs']
        self.assertEqual((listed['key'], listed['title'], listed['file'], listed['system'], listed['status'], listed['favorite']),
                         (key, 'My game', self.program.name, 'other', 'covered', False))
        with self.assertRaisesRegex(ValueError, 'other_not_kept'):
            self.bridge.op_program_save(99, 'x')            # no such card: nothing can be saved by its words alone
        picture = self.root / 'box.png'
        picture.write_bytes(PIXEL)
        card = self.bridge.op_program_edit(key)
        card = self.bridge.op_program_picture(card['draft'], str(picture))
        self.assertTrue(Path(card['picture']).is_file())
        self.assertEqual(self.bridge.op_program_save(card['draft'], 'Renamed')['key'], key)
        self.assertEqual((self.bridge.program_picture(key), self.bridge.program(key).name), (PIXEL, 'Renamed'))
        text = self.root / 'a.txt'
        text.write_text('x')
        with self.assertRaisesRegex(ValueError, 'cover_ask_refused_image'):
            self.bridge.op_program_picture(self.bridge.op_program_edit(key)['draft'], str(text))
        self.bridge.op_program_remove(key)
        self.assertEqual((self.bridge.op_programs()['programs'], self.program.exists()), ([], True), 'the program itself stays')

    def test_a_dropped_picture_stays_when_the_player_deletes_its_file(self):
        """Arthur, 28 December 2026: the player drops an image of the desktop on the card, then deletes it."""
        dropped = self.root / 'desktop' / 'box.png'
        dropped.parent.mkdir()
        dropped.write_bytes(PIXEL)
        draft = self.bridge.op_program_read(str(self.program))['draft']
        self.bridge.op_program_picture(draft, str(dropped))
        dropped.unlink()                                        # even before « Add »
        key = self.bridge.op_program_save(draft, 'My game')['key']
        again = Bridge(self.root)                               # the window opened again: only what is on the disk
        self.assertEqual([row['key'] for row in again.op_programs()['programs']], [key])
        self.assertEqual(again.program_picture(key), PIXEL)
        self.assertTrue(Path(again.op_program_edit(key)['picture']).is_file())
        kept = json.loads((self.root / 'settings/front-end-other.json').read_text(encoding='utf-8'))['programs'][0]
        self.assertNotIn(str(dropped.parent), json.dumps(kept), 'never a path to the player\'s own picture')

    def test_nothing_goes_online_for_a_program(self):
        with mock.patch('urllib.request.urlopen', side_effect=AssertionError('online')), mock.patch('socket.create_connection', side_effect=AssertionError('online')):
            key = self.add()
            self.bridge.op_program_edit(key)
            self.bridge.op_programs()
        self.assertFalse(hasattr(self.bridge, 'op_program_cover'))

    def test_one_that_is_gone_stays_and_can_be_found_again(self):
        key = self.add()
        self.program.unlink()
        self.bridge.events.clear()
        self.bridge.op_programs()
        self.told('programs_changed')
        self.assertEqual(self.bridge.op_programs()['programs'][0]['status'], 'missing')
        with self.assertRaisesRegex(ValueError, 'other_gone'):
            self.bridge.op_program_start(key)
        moved = self.root / 'moved' / self.program.name
        moved.parent.mkdir()
        moved.write_bytes(b'#!/bin/sh\n')
        moved.chmod(0o755)
        self.bridge.op_program_find(key, str(moved))
        listed, = self.bridge.op_programs()['programs']
        self.assertEqual((listed['key'], listed['title'], listed['executable'], listed['status']), (key, 'My game', str(moved), 'covered'))

    def test_a_drive_that_sleeps_keeps_nobody_waiting(self):
        key, awake = self.add(), threading.Event()
        self.addCleanup(awake.set)
        self.bridge.programs_presence.wait = 0.2

        def slow(paths):
            awake.wait(20)
            return {path: game_presence.THERE for path in paths}
        with mock.patch.object(game_presence, 'look', side_effect=slow):
            self.bridge.events.clear()
            began = time.monotonic()
            self.assertEqual(self.bridge.op_programs()['programs'][0]['status'], 'covered')
            self.assertLess(time.monotonic() - began, 0.2)
            self.told('programs_changed')
            self.assertIn(key, self.bridge.programs_away, 'silent for long: not found, until it answers')
            self.bridge.events.clear()
            awake.set()
            self.told('programs_changed')
            self.assertNotIn(key, self.bridge.programs_away)

    def test_its_end_is_told_and_the_player_who_is_back_need_not_wait_for_it(self):
        key = self.add()
        for how in ('it ends', 'the player is back'):
            over = threading.Event()
            left = []
            follow = SimpleNamespace(ended=over.is_set, followed=True, leave=lambda: left.append(1))
            self.bridge.events.clear()
            with mock.patch.object(other_start, 'start', return_value=follow), mock.patch.object(ui_bridge_programs, 'LEAST_HELD', 0.3), \
                    mock.patch.object(ui_bridge_programs, 'ASKED_EVERY', 0.02):
                began = time.monotonic()
                self.assertEqual(self.bridge.op_program_start(key), {'started': True, 'followed': True})
                self.assertEqual(self.bridge.op_program_start(key), {'started': False}, 'one at a time')
                over.set() if how == 'it ends' else self.bridge.op_program_left()
                self.assertEqual((self.told('played'), left), ({'key': key}, [1]), how)
                self.assertGreaterEqual(time.monotonic() - began, 0.29, 'its window is on its way: never at once')
        self.assertEqual([program.key for program in self.bridge.marked], [key, key])
        self.bridge.game_process = SimpleNamespace(poll=lambda: None)
        self.assertEqual(self.bridge.op_program_start(key), {'started': False}, 'a game of ours runs')

    def test_nothing_else_starts_while_windows_asks_about_one(self):
        from retrorecomp.ui_bridge_games import GamesServices
        key, asking, answered = self.add(), threading.Event(), threading.Event()
        self.addCleanup(answered.set)

        def ask(program, owner):
            self.assertEqual(owner, 77)
            asking.set()
            answered.wait(20)
            raise other_start.Cancelled
        self.bridge.bundles, self.bridge.game = {}, lambda key: SimpleNamespace(target='x', status='covered')
        with mock.patch.object(other_start, 'start', side_effect=ask):
            thread = threading.Thread(target=self.bridge.op_program_start, args=(key, 77))
            thread.start()
            self.assertTrue(asking.wait(20))
            self.assertEqual(GamesServices.op_play(self.bridge, '/game'), {'started': False})
            self.assertEqual(self.bridge.op_program_start(key, 77), {'started': False})
            answered.set()
            thread.join(20)
        self.assertIsNone(self.bridge.program_running, 'refused by the player: the next start is free')

    def test_a_damaged_picture_stops_no_other_cover(self):
        from retrorecomp.ui_bridge_front_end import FrontEndServices
        import struct
        import zlib

        class Wall(Bridge, FrontEndServices):
            compiled_inventory = SimpleNamespace(games={})
        wall = Wall(self.root)
        wall.front_end_setup()
        self.addCleanup(lambda: (wall.wall_stop.set(), wall.op_wall_covers([])))
        programs = wall.programs()
        keys = [programs.save(Choice(name, 'file', PATH), name, PIXEL, PIXEL).key for name in 'abc']
        chunk = lambda kind, data: struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
        huge = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 20000, 20000, 8, 6, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(b'x')) + chunk(b'IEND', b'')
        for damaged in (huge, PIXEL[:40] + b'\xff' * 10 + PIXEL[50:], b'x'):
            programs.picture_path(programs.get(keys[1]).id).write_bytes(damaged)
            wall.events.clear()
            wall.op_wall_covers(keys)
            deadline = time.monotonic() + 10
            while len(wall.events) < 3 and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertEqual([(fields['key'], bool(fields['path'])) for _, fields in wall.events], [(keys[0], True), (keys[1], False), (keys[2], True)])
        programs.icon_path(programs.get(keys[1]).id).write_bytes(huge)
        self.assertIsNone(Wall.op_wall_icon(wall, keys[1])['path'])

    def test_a_list_that_is_held_is_waited_for_once_and_told_once(self):
        self.add()
        free = threading.Event()
        real = other_programs.read_json

        def read(*arguments):
            if not free.is_set():
                raise PermissionError(13, 'held')
            return real(*arguments)
        with mock.patch('retrorecomp.other_programs.read_json', side_effect=read), mock.patch.object(ui_bridge_programs, 'ASKED_AGAIN', 0.05):
            self.bridge.programs_file = Programs(self.root)
            self.bridge.events.clear()
            began = time.monotonic()
            for _ in range(5):
                self.assertEqual(self.bridge.op_programs()['programs'], [])
            self.assertLess(time.monotonic() - began, 0.15, 'the window never waits for it')
            self.assertEqual(sum(thread.name == 'retro-recomp-programs-held' for thread in threading.enumerate()), 1)
            time.sleep(0.6)
            self.assertEqual(self.bridge.events, [], 'nothing changed: the wall is left alone')
            free.set()
            self.told('programs_changed')
            self.assertEqual(len(self.bridge.op_programs()['programs']), 1)
            time.sleep(0.3)
            self.assertEqual([name for name, _ in self.bridge.events], ['programs_changed'])

    def test_a_refused_start_leaves_the_next_one_free(self):
        key = self.add()
        for failure in (other_start.Cancelled(), Refused('other_start_failed'), RuntimeError('x')):
            with mock.patch.object(other_start, 'start', side_effect=failure):
                try:
                    self.assertEqual(self.bridge.op_program_start(key), {'started': False})
                except (ValueError, RuntimeError):
                    pass
            self.assertIsNone(self.bridge.program_running)


if __name__ == '__main__':
    unittest.main()
