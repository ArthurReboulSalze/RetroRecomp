"""Where the converter keeps its own files, and the move from the root of `datas` (data_places.py, 1.20.0). A player's settings, account,
queue and list of games go through it whole, whatever stops it."""
import ast
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from retrorecomp import data_places, online_account, online_board, paths, queue_state
from retrorecomp.compiled_games import Inventory
from retrorecomp.data_places import FRAMES, ONLINE, PLACES, PORTRAITS, ROOT, SETTINGS

SOURCES = Path(__file__).resolve().parents[1]
SHA = 'ab' * 32


def tree(folder) -> dict:
    return {path.relative_to(folder).as_posix(): path.read_bytes() for path in Path(folder).rglob('*') if path.is_file()}


def link_folder(case, link, target):
    if os.name == 'nt':
        import _winapi
        _winapi.CreateJunction(str(target), str(link))
        case.addCleanup(os.rmdir, link)
    else:
        link.symlink_to(target, target_is_directory=True)


class PlacesCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.data = Path(temporary.name).resolve() / 'datas'
        self.data.mkdir()
        switch = patch.dict(os.environ, {paths.DATA_DIRECTORY_VARIABLE: str(self.data)})
        switch.start()
        self.addCleanup(switch.stop)

    def put(self, name, text='{}'):
        path = self.data / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')
        return path

    def old_folder(self) -> dict:
        """A data folder as 1.15.6 leaves it, with what is not ours in it: what each file must be found as afterwards."""
        self.put('BoxArt/nes/a.png', 'cover')
        self.put('front-end-other/ab.png', 'a picture that stays')
        for name in ('compiled-games.avant-20261120-2006.json', 'account-levels.json', 'notes.txt', 'cover-sources.json', 'cdi-video.json'):
            self.put(name, f'stays: {name}')
        after = tree(self.data)
        for name, folder in {**PLACES, 'board-portrait-g-15a73aae.png': PORTRAITS, 'board-portrait-one': PORTRAITS, 'shop-frame-0c.webp': FRAMES,
                             'shared-board-all.json': ONLINE, 'shared-board-month.json': ONLINE, 'game-names.json.bad2': SETTINGS,
                             'queue-20261220-101112.unread': SETTINGS, 'front-end-other.unreadable-20261220-101112.json': SETTINGS}.items():
            if folder:
                self.put(name, f'moves: {name}')
                after[f'{folder}/{name}'] = f'moves: {name}'.encode()
        return after


class MoveTests(PlacesCase):
    def test_every_file_goes_to_its_place_once_and_nothing_else_moves(self):
        after = self.old_folder()
        portrait = self.data / 'board-portrait-one'
        os.utime(portrait, (1_000_000, 1_000_000))
        report = data_places.settle(self.data)
        self.assertEqual(tree(self.data), after)
        self.assertEqual((report.held, report.double), ([], {}))
        self.assertEqual((self.data / PORTRAITS / 'board-portrait-one').stat().st_mtime, 1_000_000, 'the oldest pictures are still the oldest')
        self.assertIn('moved into settings and online', report.lines()[0])
        self.assertEqual(data_places.settle(self.data).lines(), [], 'the next start has nothing to do nor to say')
        self.assertEqual(data_places.loose(self.data), [])

    def test_an_empty_or_missing_folder_gets_nothing(self):
        data_places.settle(self.data)
        data_places.settle(self.data / 'none')
        self.assertEqual(list(self.data.iterdir()), [])

    def test_a_file_that_will_not_move_is_read_and_written_where_it_is(self):
        self.put('Retro-Recomp.json', '{"language": "fr", "jobs": 3}')
        self.put('queue.json', 'q')
        rename = data_places._rename

        def refuses(old, new):
            if Path(old).name == 'Retro-Recomp.json':
                raise PermissionError(13, 'Accès refusé')
            rename(old, new)
        with patch.object(data_places, '_rename', refuses):
            report = data_places.settle(self.data)
        self.assertEqual((report.moved, [name for name, _ in report.held]), (['queue.json'], ['Retro-Recomp.json']))
        self.assertIn('access refused', report.lines()[1])
        self.assertEqual(paths.load_preferences(), {'language': 'fr', 'jobs': 3})
        paths.update_preferences(paths.preferences_set({'jobs': 5}))
        self.assertEqual(json.loads((self.data / 'Retro-Recomp.json').read_text(encoding='utf-8')), {'language': 'fr', 'jobs': 5})
        self.assertFalse((self.data / SETTINGS / 'Retro-Recomp.json').exists(), 'never a second living file')
        data_places.settle(self.data)                   # the next start
        self.assertFalse((self.data / 'Retro-Recomp.json').exists())
        self.assertEqual(paths.load_preferences(), {'language': 'fr', 'jobs': 5})
        paths.update_preferences(paths.preferences_set({'jobs': 6}))
        self.assertEqual([path for path in self.data.iterdir() if path.is_file()], [])

    @unittest.skipUnless(os.name == 'nt', "Windows' own locks")
    def test_a_file_another_program_holds_stays_whole(self):
        import ctypes
        from ctypes import wintypes
        path = self.put('compiled-games.json', '{"schema": 1, "games": []}')
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.CreateFileW.restype = wintypes.HANDLE
        kernel.CreateFileW.argtypes = [ctypes.c_wchar_p, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        held = kernel.CreateFileW(str(path), 0x80000000, 1, None, 3, 0, None)       # shared for reading: an antivirus, a backup
        self.assertNotIn(held, (None, wintypes.HANDLE(-1).value))
        try:
            report = data_places.settle(self.data)
            self.assertEqual(report.held, [('compiled-games.json', 'another program holds it')])
            self.assertEqual(data_places.file('compiled-games.json'), path)
        finally:
            kernel.CloseHandle(held)
        self.assertEqual(data_places.settle(self.data).moved, ['compiled-games.json'])

    @unittest.skipIf(os.name == 'nt' or getattr(os, 'geteuid', lambda: 0)() == 0, 'folder rights of POSIX, not for root')
    def test_a_read_only_folder_is_read_as_it_is(self):
        self.put('Retro-Recomp.json', '{"jobs": 3}')
        self.data.chmod(0o500)
        self.addCleanup(self.data.chmod, 0o700)
        report = data_places.settle(self.data)
        self.assertEqual(report.held, [('Retro-Recomp.json', 'access refused')])
        self.assertEqual(paths.load_preferences(), {'jobs': 3})

    def test_nothing_is_written_over(self):
        self.put('queue.json', 'older')
        self.put(f'{SETTINGS}/queue.json', 'newer')
        report = data_places.settle(self.data)
        self.assertEqual(list(report.double), ['queue.json'])
        self.assertIn('Twice', report.lines()[0])
        self.assertEqual(tree(self.data), {'queue.json': b'older', f'{SETTINGS}/queue.json': b'newer'})
        self.assertEqual(data_places.file('queue.json').read_text(encoding='utf-8'), 'newer')

    def test_a_stop_in_the_middle_goes_on_at_the_next_start(self):
        after = self.old_folder()
        rename, left = data_places._rename, [5]

        def stops(old, new):
            if not left[0]:
                raise KeyboardInterrupt
            left[0] -= 1
            rename(old, new)
        with patch.object(data_places, '_rename', stops), self.assertRaises(KeyboardInterrupt):
            data_places.settle(self.data)
        for place in after:                             # each file is found meanwhile, wherever it is
            name = place.rsplit('/', 1)[-1]
            if data_places.place(name):
                self.assertEqual(data_places.file(name).read_bytes(), after[place])
        data_places.settle(self.data)
        self.assertEqual(tree(self.data), after)

    def test_two_starts_at_the_same_moment_share_the_work(self):
        after = self.old_folder()
        code = ('import json, sys; from retrorecomp import data_places; sys.stdin.read(1); r = data_places.settle(sys.argv[1]); '
                'print(json.dumps([r.moved, r.held, r.double]))')
        starts = [subprocess.Popen([sys.executable, '-B', '-c', code, str(self.data)], cwd=SOURCES, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   text=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)) for _ in range(3)]
        for start in starts:
            start.stdin.write('g')
            start.stdin.flush()
        said = [json.loads(start.communicate(timeout=60)[0]) for start in starts]
        self.assertEqual(tree(self.data), after, 'each file whole, in its place')
        self.assertEqual([rest for _, *rest in said], [[[], {}]] * 3)
        # by one start at least: on Windows two renames of one file at the same moment may both succeed
        self.assertEqual({name for moved, *_ in said for name in moved}, {name.rsplit('/', 1)[-1] for name, text in after.items() if b'moves' in text})

    def test_a_file_made_in_its_place_at_the_last_moment_is_not_written_over(self):
        self.put('queue.json', 'older')
        rename = data_places._rename

        def late(old, new):
            new.write_text('newer', encoding='utf-8')
            rename(old, new)
        if sys.platform.startswith('linux'):
            try:                                        # a file system without the call falls back on the look before (`_rename`)
                self.put('a', 'a'), self.put('b', 'b')
                rename(self.data / 'a', self.data / 'b')
                self.skipTest('this file system cannot refuse')
            except FileExistsError:
                (self.data / 'a').unlink(), (self.data / 'b').unlink()
        with patch.object(data_places, '_rename', late):
            self.assertEqual(list(data_places.settle(self.data).double), ['queue.json'])
        self.assertEqual(tree(self.data), {'queue.json': b'older', f'{SETTINGS}/queue.json': b'newer'})

    def test_a_link_stays_where_it_is(self):
        elsewhere = self.data.parent / 'elsewhere'
        elsewhere.mkdir()
        (elsewhere / 'kept.json').write_text('{"jobs": 4}', encoding='utf-8')
        try:
            (self.data / 'Retro-Recomp.json').symlink_to(Path('..') / 'elsewhere' / 'kept.json')
        except OSError:
            self.skipTest('no right to make a link')
        self.assertEqual(data_places.settle(self.data).held, [('Retro-Recomp.json', 'a link')])
        self.assertEqual(paths.load_preferences(), {'jobs': 4})

    def test_a_data_folder_that_is_a_link_is_tidied_where_it_really_is(self):
        after = self.old_folder()
        link = self.data.parent / 'linked'
        link_folder(self, link, self.data)
        self.assertEqual(data_places.settle(link).held, [])
        self.assertEqual(tree(self.data), after)

    def test_a_place_on_another_disk_leaves_the_files_at_the_root(self):
        import errno
        self.put('account.json', 'a')
        with patch.object(data_places, '_rename', side_effect=OSError(errno.EXDEV, 'x')):
            self.assertEqual(data_places.settle(self.data).held, [('account.json', 'another disk')])
        self.assertEqual(data_places.file('account.json'), self.data / 'account.json')

    def test_a_file_named_as_the_folder_costs_nothing(self):
        self.put(SETTINGS, 'mine')
        self.put('queue.json', 'q')
        report = data_places.settle(self.data)
        self.assertEqual(report.held, [('queue.json', 'its folder cannot be made')])
        self.assertEqual(data_places.file('queue.json'), self.data / 'queue.json')

    def test_a_damaged_file_moves_as_it_is_and_is_still_refused(self):
        self.put('Retro-Recomp.json', '{"language": ')
        self.put('queue.json', '{"rows": ')
        data_places.settle(self.data)
        with self.assertRaises(paths.PreferencesUnreadable) as caught:
            paths.save_preferences({'language': 'de'})
        self.assertEqual(caught.exception.path, self.data / SETTINGS / 'Retro-Recomp.json')
        self.assertEqual(caught.exception.path.read_text(encoding='utf-8'), '{"language": ')
        self.assertTrue(queue_state.read_queue(data_places.file('queue.json')).damaged)

    def test_preferences_moved_between_the_look_and_the_read_are_not_taken_for_none(self):
        self.put('Retro-Recomp.json', '{"jobs": 3}')
        read, moved = Path.read_text, []

        def late(path, *args, **kwargs):
            if not moved:
                moved.append(data_places.settle(self.data))
            return read(path, *args, **kwargs)
        with patch.object(Path, 'read_text', late):
            self.assertEqual(paths.read_preferences(), {'jobs': 3})


class StartTests(PlacesCase):
    def player(self, port):
        """This start as a player's, not a test's: the guard is asked, on a port of its own."""
        for target, value in (('retrorecomp.paths.running_tests', False), ('retrorecomp.window.instance_token', ('t', port))):
            patcher = patch(target, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_nothing_moves_under_an_open_converter(self):
        """An older version open on the same folder knows the root only. RETRO_RECOMP_DATA_DIR changes nothing to it (it is set here)."""
        self.put('queue.json', 'q')
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as other:
            other.bind(('127.0.0.1', 0))
            other.listen(1)
            port = other.getsockname()[1]
            self.player(port)
            report = data_places.at_start()
            self.assertEqual(report.waiting, port)
            self.assertIn('was not tidied this time', report.lines()[0])
            self.assertTrue((self.data / 'queue.json').is_file())
        self.assertEqual(data_places.at_start().moved, ['queue.json'])

    def test_a_port_the_system_keeps_for_itself_is_not_an_open_converter(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as free:
            free.bind(('127.0.0.1', 0))
            port = free.getsockname()[1]
        self.put('queue.json', 'q')
        self.player(port)
        bind = Mock(side_effect=PermissionError(13, 'reserved'))
        listener = Mock(__enter__=Mock(return_value=Mock(bind=bind)), __exit__=Mock(return_value=False))
        with patch('retrorecomp.window._listener', return_value=listener):
            self.assertEqual(data_places.at_start().moved, ['queue.json'])
        bind.assert_called_once()

    def test_a_window_opened_right_after_another_closed_has_its_port(self):
        """Linux keeps the port of the side that closed first for a minute: the guard then saw a converter that was gone, and the new window
        ran without the port."""
        from retrorecomp import window
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as free:
            free.bind(('127.0.0.1', 0))
            self.player(free.getsockname()[1])
        first = window.claim_instance()
        peer = socket.create_connection(first.getsockname())        # a second start
        served, _ = first.accept()
        served.close()
        peer.recv(1)
        peer.close()
        self.assertTrue(window.another_open(), 'a port listened on is refused, whatever the option')
        first.close()
        self.assertFalse(window.another_open())
        second = window.claim_instance()
        self.assertTrue(second)
        second.close()

    def test_an_older_version_that_writes_again_at_the_root_hides_nothing(self):
        self.put('Retro-Recomp.json', '{"language": "fr"}')
        data_places.at_start()
        self.put('Retro-Recomp.json', '{"jobs": 1}')            # it found no settings and wrote its own
        self.assertEqual(list(data_places.at_start().double), ['Retro-Recomp.json'])
        self.assertEqual(paths.load_preferences(), {'language': 'fr'})

    def test_the_log_says_a_lasting_thing_once(self):
        for name in ('queue.json', 'front-end.json'):
            self.put(f'{SETTINGS}/{name}', 'mine')
            self.put(name, 'by 1.15.6')
        os.utime(self.data / 'queue.json', (4_000_000_000, 4_000_000_000))
        os.utime(self.data / 'front-end.json', (1_000_000, 1_000_000))
        said = data_places.at_start().news(self.data)
        self.assertEqual(len(said), 1, 'one line for all of them')
        self.assertIn('Twice in the data folder: front-end.json, queue.json.', said[0])
        self.assertIn('More recent at the root: queue.json (', said[0])
        self.assertEqual(data_places.at_start().news(self.data), [])
        self.put('disc-digests.json')
        self.assertEqual(data_places.at_start().news(self.data), ['Data folder tidied: 1 file moved into settings and online.'])
        self.put('queue.json', 'by 1.15.6 again')
        self.assertEqual(len(data_places.at_start().news(self.data)), 1, 'it changed: said again')
        for name in ('queue.json', 'front-end.json'):
            (self.data / name).unlink()
        self.assertEqual(data_places.at_start().news(self.data), [])
        self.assertFalse(data_places.file(data_places.SAID).exists())

    def test_a_copy_left_for_ever_asks_nobody(self):
        """On a computer whose port is reserved, the question takes two seconds: once is enough."""
        self.put(f'{SETTINGS}/queue.json', 'mine')
        self.put('queue.json', 'by 1.15.6')
        self.player(1)
        with patch('retrorecomp.window.another_open', side_effect=AssertionError('asked')):
            self.assertEqual(list(data_places.at_start().double), ['queue.json'])
        self.put('front-end.json')
        with patch('retrorecomp.window.another_open', return_value=False) as asked:
            self.assertEqual(data_places.at_start().moved, ['front-end.json'])
        asked.assert_called_once()

    def test_a_link_at_the_root_beside_a_file_in_its_place_is_one_too_many(self):
        self.put(f'{SETTINGS}/queue.json', 'mine')
        (self.data / 'kept.json').write_text('elsewhere', encoding='utf-8')
        try:
            (self.data / 'queue.json').symlink_to('kept.json')
        except OSError:
            self.skipTest('no right to make a link')
        report = data_places.settle(self.data)
        self.assertEqual((list(report.double), report.held), (['queue.json'], []), 'the one in settings is used: not « used where it is »')

    def test_a_mark_no_reader_can_follow_is_said_again(self):
        self.put(f'{SETTINGS}/queue.json', 'mine')
        self.put('queue.json', 'by 1.15.6')
        self.put(f'{SETTINGS}/{data_places.SAID}', '[' * 200_000)
        self.assertEqual(len(data_places.at_start().news(self.data)), 1)
        self.assertEqual(data_places.at_start().news(self.data), [])

    def test_the_files_of_a_folder_that_does_not_move_are_said_in_one_line(self):
        self.old_folder()
        with patch.object(data_places, '_rename', side_effect=PermissionError(13, 'Accès refusé')):
            said = data_places.at_start().lines()
        self.assertEqual(len(said), 1)
        self.assertIn('Not moved yet in the data folder (access refused): ', said[0])

    def run_converter(self, *arguments, text=''):
        environment = {**os.environ, 'RETRO_RECOMP_SINGLE_INSTANCE': '0', 'PYTHONIOENCODING': 'utf-8', 'RETRO_RECOMP_TESTING': '1'}
        return subprocess.run([sys.executable, '-B', 'RetroRecomp.py', *arguments], cwd=SOURCES, env=environment, input=text, capture_output=True,
                              text=True, encoding='utf-8', timeout=180, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))

    def test_the_window_s_services_move_them_before_they_read(self):
        self.put('Retro-Recomp.json', '{"language": "de", "look_reset": 1}')
        self.put('window-start.json', '{"language": "de"}')
        done = self.run_converter('_bridge', text='{"id": 1, "op": "hello"}\n{"id": 2, "op": "quit"}\n')
        lines = [json.loads(line) for line in done.stdout.splitlines()]
        self.assertEqual(next(line for line in lines if line.get('re') == 1)['language'], 'de')
        self.assertTrue([line for line in lines if line.get('ev') == 'log' and 'Data folder tidied: 2 files' in line['lines'][0]], done.stderr[-2000:])
        self.assertEqual(data_places.loose(self.data), [])
        self.assertEqual([path.name for path in self.data.iterdir() if path.is_file()], [])

    def test_a_command_moves_them_and_the_doctor_only_says_so(self):
        self.put('Retro-Recomp.json', '{"language": "de"}')
        from retrorecomp import cli_doctor
        self.assertEqual(cli_doctor.loose_files(), ['Retro-Recomp.json'])
        # a command that reads the settings and no game: `games` would look through the real games folder, which the data folder does not move
        done = self.run_converter('folder-icons', '--json')
        self.assertEqual(json.loads(done.stdout)['command'], 'folder-icons')           # stdout stays the command's own
        self.assertIn('Data folder tidied', done.stderr)
        self.assertEqual(cli_doctor.loose_files(), [])


class KeptTests(PlacesCase):
    """What the player has, before and after."""

    def test_the_list_of_games_keeps_its_games_and_their_folders(self):
        exe = self.data.parent / 'Games' / 'NES' / 'One.exe'
        row = {'title': 'One', 'system': 'nes', 'identity': SHA, 'executable': str(exe), 'report': '', 'favorite': True}
        self.put('compiled-games.json', json.dumps({'schema': 1, 'base': str(self.data.parent), 'roots': [str(exe.parent)], 'games': [row]}))
        before = Inventory()
        self.assertEqual(len(before.games), 1)
        data_places.settle(self.data)
        after = Inventory()
        self.assertEqual((after.base, after.roots, after.snapshot()), (before.base, before.roots, before.snapshot()))
        self.assertFalse(after.relocation_pending, 'the list did not move with a converter folder')
        self.assertEqual(after.path, self.data / SETTINGS / 'compiled-games.json')
        after.gun_games(after.snapshot())
        self.assertTrue((self.data / SETTINGS / 'gun-games.json').is_file())
        after.save()
        self.assertEqual(Inventory().snapshot(), before.snapshot())

    def test_what_a_long_session_saves_follows_its_file(self):
        """Moved under an open window by a later start (a guard that was missed): what it saves is what the next start reads."""
        from retrorecomp import disc_digests, other_programs
        from retrorecomp.compiled_games import FolderCache
        from retrorecomp.credits_music import MusicSession
        from retrorecomp.front_end import Memory
        from retrorecomp.rom_sources import RomSources
        exe = self.data.parent / 'Games' / 'NES' / 'One.exe'
        row = {'title': 'One', 'system': 'nes', 'identity': SHA, 'executable': str(exe), 'report': ''}
        self.put('compiled-games.json', json.dumps({'schema': 1, 'base': str(self.data.parent), 'games': [row]}))
        for name in ('front-end.json', 'credits-player.json', 'game-folders.json', 'rom-index.json', 'disc-digests.json', 'gun-games.json'):
            self.put(name)
        self.put('front-end-other.json', '{"format": 1, "programs": []}')
        games, memory, music, folders, sources, programs = Inventory(), Memory(), MusicSession(), FolderCache(), RomSources(), other_programs.Programs()
        with patch.object(disc_digests, 'FLUSH_AFTER', 60), patch.object(disc_digests, 'revision', return_value='r'):
            disc_digests._write(disc_digests.NAME, 'r', 'a disc', {'files': [], 'digest': SHA})
            self.assertEqual(data_places.settle(self.data).held, [])
            disc_digests.flush()
        games.set_favorites(games.snapshot(), True)
        games.gun_games(games.snapshot())
        memory.mark_played(games.snapshot()[0], 1000.0)
        music.muted = True
        music.save()
        folders.save()
        programs._write([])
        self.assertEqual(sources.path, self.data / SETTINGS / 'rom-index.json')
        self.assertEqual(data_places.loose(self.data), [], 'nothing is written at the root any more')
        self.assertTrue(Inventory().snapshot()[0].favorite and MusicSession().muted and Memory().played)
        self.assertIn('a disc', json.loads(data_places.file('disc-digests.json').read_text(encoding='utf-8'))['discs'])

    def test_a_settings_folder_that_is_a_link_moves_no_game(self):
        exe = self.data.parent / 'Games' / 'NES' / 'One.exe'
        row = {'title': 'One', 'system': 'nes', 'identity': SHA, 'executable': str(exe), 'report': ''}
        synchronised = self.data.parent / 'cloud' / 'my converter'
        synchronised.mkdir(parents=True)
        link_folder(self, self.data / SETTINGS, synchronised)
        self.put('compiled-games.json', json.dumps({'schema': 1, 'base': str(self.data.parent), 'games': [row]}))
        for name in ('before', 'after'):
            games = Inventory()
            self.assertEqual((games.base, games.relocation_pending, [game.executable for game in games.snapshot()]),
                             (self.data.parent, False, [str(exe)]), name)
            data_places.settle(self.data)
        games.save()
        games.gun_games(games.snapshot())
        self.assertEqual(sorted(path.name for path in synchronised.iterdir()), ['compiled-games.json', 'gun-games.json'])
        self.assertEqual([game.executable for game in Inventory().snapshot()], [str(exe)])

    def test_a_data_folder_named_as_a_place_is_the_data_folder(self):
        for name in (SETTINGS, ONLINE):
            data = self.data.parent / name
            data.mkdir()
            (data / 'compiled-games.json').write_text('{}', encoding='utf-8')
            (data / 'account.json').write_text('{}', encoding='utf-8')
            with patch.dict(os.environ, {paths.DATA_DIRECTORY_VARIABLE: str(data)}):
                self.assertEqual(Inventory().base, data)
                online_account._save_account(None)
                self.assertFalse((data / 'account.json').exists())

    def test_a_converter_folder_moved_whole_still_gives_its_games(self):
        old, new = self.data.parent / 'old', self.data.parent / 'new'
        exe = old / 'Games' / 'NES' / 'One.exe'
        listed = {'schema': 1, 'base': str(old), 'games': [{'title': 'One', 'system': 'nes', 'identity': SHA, 'executable': str(exe), 'report': ''}]}
        path = new / 'datas' / SETTINGS / 'compiled-games.json'
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(listed), encoding='utf-8')
        self.assertEqual([game.executable for game in Inventory(path).snapshot()], [str(new / 'Games' / 'NES' / 'One.exe')])

    def test_the_pictures_of_the_podium_are_not_asked_for_again_and_their_number_stays_bounded(self):
        for number in range(6):
            os.utime(self.put(f'board-portrait-p{number}.webp', 'x'), (1_000_000 + number,) * 2)
        data_places.settle(self.data)
        for number in range(6, 10):
            os.utime(self.put(f'board-portrait-p{number}.webp', 'x'), (1_000_000 + number,) * 2)        # as if these had not moved
        online_board._prune_board_portraits(keep=6)
        left = data_places.family('board-portrait-', self.data)
        self.assertEqual(sorted(path.name for path in left), [f'board-portrait-p{number}.webp' for number in range(4, 10)])
        self.assertEqual(online_board._board_portrait_path(online_account.service_url() + '/avatars/p5.webp')[1], self.data / PORTRAITS / 'board-portrait-p5.webp')

    def test_a_sign_out_leaves_no_account_behind(self):
        for folder in ('', ONLINE + '/'):
            self.put(folder + 'account.json', '{"token": "rr1_x"}')
            self.put(folder + 'account-player.json')
        self.put('account-avatar.webp')
        online_account._save_account(None)
        self.assertEqual(tree(self.data), {})
        self.assertIsNone(online_account.account())


class TableTests(unittest.TestCase):
    def test_a_name_without_a_place_is_refused(self):
        with self.assertRaises(KeyError):
            data_places.file('new-thing.json', Path('x'))

    def test_the_window_follows_the_same_table(self):
        source = (SOURCES / 'gui' / 'src' / 'local.rs').read_text(encoding='utf-8')
        named = dict(re.findall(r'pub const (\w+): &str = "([^"]+)";', source))
        self.assertEqual(named['SETTINGS_FOLDER'], SETTINGS)
        self.assertEqual({PLACES[named['START_FILE']], PLACES[named['PREFERENCES_FILE']]}, {SETTINGS})
        from retrorecomp import ui_bridge
        self.assertEqual(named['START_FILE'], ui_bridge.START_FILE)
        # no other file of the table is read there by its name
        for path in (SOURCES / 'gui' / 'src').rglob('*.rs'):
            text = re.sub(r'//.*', '', path.read_text(encoding='utf-8'))
            for name in PLACES:
                if name not in (named['START_FILE'], named['PREFERENCES_FILE']):
                    self.assertNotIn(f'"{name}"', text, path.name)

    def test_no_module_writes_at_the_root(self):
        """Every `<the data folder> / 'a file'` of the converter goes through data_places.file. A name with a suffix is a file here."""
        found = {}
        for path in [SOURCES / 'RetroRecomp.py', *(SOURCES / 'retrorecomp').rglob('*.py')]:
            text = path.read_text(encoding='utf-8')
            if 'data_directory' in text and path.name != 'paths.py' or path.name == 'data_places.py':
                for name in root_files(ast.parse(text)):
                    found.setdefault(name, set()).add(path.stem)
        allowed = {name for name, folder in PLACES.items() if folder == ROOT}
        self.assertEqual({name for name in found if name not in allowed}, set(), found)
        self.assertEqual(set(found), allowed, 'a file of the root that no module writes any more leaves the table')

    def test_the_check_above_sees_each_way_to_write_it(self):
        for text in ("data_directory() / 'a.json'", "N = 'a.json'\ndef f(d=None):\n return (d or data_directory()) / N", "def f():\n d = data_directory()\n return d / 'a.json'",
                     "def f(d=None):\n d = d or data_directory()\n return d / 'a.json'", "data_directory().joinpath('a.json')", "Path(data_directory(), 'a.json')",
                     "os.path.join(data_directory(), 'a.json')", "paths.data_directory() / f'{x}.json'"):
            self.assertTrue(root_files(ast.parse(text)), text)
        self.assertFalse(root_files(ast.parse("data_directory() / 'logs'\ndata_directory(output) / 'Retro-Recomp.ini'\ndata_directory() / 'logs' / 'a.json'")))


def root_files(module: ast.Module) -> set:
    """The names of files a module makes from the converter's data folder (never from a games folder's: `data_directory(output)`)."""
    constants = {target.id: node.value.value for node in module.body if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant)
                 for target in node.targets if isinstance(target, ast.Name)}

    def is_call(node):
        return (isinstance(node, ast.Call) and not node.args and not node.keywords
                and getattr(node.func, 'id', getattr(node.func, 'attr', '')) in ('data_directory', 'real_data_directory'))

    def holds(node, known):
        if is_call(node) or isinstance(node, ast.Name) and node.id in known:
            return True
        if isinstance(node, ast.BoolOp):
            return any(holds(value, known) for value in node.values)
        if isinstance(node, ast.IfExp):
            return holds(node.body, known) or holds(node.orelse, known)
        return isinstance(node, ast.Call) and getattr(node.func, 'id', '') == 'Path' and len(node.args) == 1 and holds(node.args[0], known)

    def name(node):
        text = constants.get(node.id) if isinstance(node, ast.Name) else node.value if isinstance(node, ast.Constant) else None
        if isinstance(node, ast.JoinedStr) and isinstance(node.values[-1], ast.Constant):
            text = '*' + node.values[-1].value
        return text if isinstance(text, str) and re.search(r'\.[a-z]{2,5}$', text) else None
    found = set()
    for scope in [module, *(node for node in ast.walk(module) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)))]:
        known = {target.id for node in ast.walk(scope) if isinstance(node, ast.Assign) and holds(node.value, set()) for target in node.targets
                 if isinstance(target, ast.Name)} if scope is not module else set()
        for node in ast.walk(scope):
            if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div) and holds(node.left, known):
                found.add(name(node.right))
            elif isinstance(node, ast.Call):
                called, args = getattr(node.func, 'attr', getattr(node.func, 'id', '')), node.args
                if called == 'joinpath' and args and holds(node.func.value, known):
                    found.add(name(args[0]))
                elif called in ('join', 'Path') and len(args) == 2 and holds(args[0], known):
                    found.add(name(args[1]))
    return found - {None}


if __name__ == '__main__':
    unittest.main()
