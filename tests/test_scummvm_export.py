"""The adventure export (retrorecomp/scummvm_export.py, scummvm_build.py) on authored data only: no game, no ScummVM run."""
import os
import tempfile
import unittest
from pathlib import Path

from retrorecomp import scummvm_build, scummvm_export as sx
from tools.gui_patching import keep_windows_invisible
keep_windows_invisible()      # this module maps real windows: transparent, Arthur works at this PC


class PackFormat(unittest.TestCase):
    def test_pack_round_trip_is_byte_exact(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            program = root / 'program.bin'
            program.write_bytes(b'MZ' + bytes(range(256)) * 4)
            game = root / 'game'
            (game / 'sub').mkdir(parents=True)
            (game / 'A.DAT').write_bytes(bytes(range(200)))
            (game / 'sub' / 'b.bin').write_bytes(b'\x00\xff' * 1000)
            (game / 'empty.txt').write_bytes(b'')
            (game / 'stub.scummvm').write_bytes(b'')
            out = root / 'out' / 'Game.exe'
            files, data = sx.write_pack(program, game, out, sx.manifest_text('target', 'Name', '0123456789ab'),
                                        extra=(('.rr/selftest.bin', bytes(range(256))),))
            self.assertEqual((files, data), (3, 200 + 2000))
            blob = out.read_bytes()
            self.assertTrue(blob.startswith(program.read_bytes()))
            index = {name: (start, size) for name, start, size in sx.read_pack_index(out)}
            self.assertEqual(sorted(index), ['.rr/launch.ini', '.rr/selftest.bin', 'A.DAT', 'empty.txt', 'sub/b.bin'])
            for name, path in (('A.DAT', game / 'A.DAT'), ('sub/b.bin', game / 'sub' / 'b.bin')):
                start, size = index[name]
                self.assertEqual(blob[start:start + size], path.read_bytes())
            start, size = index['.rr/launch.ini']
            self.assertIn(b'target=target\nname=Name\nid=0123456789ab\n', blob[start:start + size])
            self.assertFalse(out.with_name('Game.exe.part').exists())

    def test_an_exe_without_pack_has_no_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            plain = Path(tmp) / 'plain.exe'
            plain.write_bytes(b'MZ' + b'\0' * 100)
            self.assertEqual(sx.read_pack_index(plain), [])


class Names(unittest.TestCase):
    def test_titles_follow_the_export_convention(self):
        self.assertEqual(sx.exe_title('The Example Game'), 'Example Game, The')
        self.assertEqual(sx.exe_title('Example II: The Subtitle'), 'Example II - The Subtitle')
        self.assertEqual(sx.exe_title('Odd <name>?'), 'Odd name')
        self.assertEqual(sx.datas_name("Example's Game: Part 2!"), 'Example_s_Game_Part_2')

    def test_id_depends_on_names_and_sizes_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            game = Path(tmp)
            (game / 'x.dat').write_bytes(b'abc')
            first = sx.folder_id(game)
            (game / 'x.dat').write_bytes(b'xyz')            # same size, other bytes
            self.assertEqual(sx.folder_id(game), first)
            (game / 'x.dat').write_bytes(b'abcd')
            self.assertNotEqual(sx.folder_id(game), first)
            self.assertRegex(first, r'^[0-9a-f]{12}$')


class Detection(unittest.TestCase):
    # ScummVM prints the paths of the platform it runs on (a drive and backslashes on Windows, a rooted path on Linux),
    # with a trailing separator on Windows: the fake output is built from the native form of one base folder.
    BASE = Path(os.path.abspath(os.sep + 'games'))
    OUTPUT = ('GameID     Description     Full Path\n'
              '---------- --------------- ---------\n'
              f'eng1:gamea                     Game A (CD/DOS/French)                  {BASE / "a"}{os.sep}\n'
              f'eng1:gamea                     Game A (DOS/German)                     {BASE / "a"}{os.sep}\n'
              f'eng2:gameb                     Game B: Sub (Windows/English)           {BASE / "a" / "sub"}{os.sep}\n'
              f'eng3:gamec                     Game Part V: The End (DOS/French) {BASE / "c"}{os.sep}\n')

    def test_a_colon_in_the_title_is_not_a_drive(self):
        found = sx.parse_detection(self.OUTPUT, self.BASE / 'c')
        self.assertEqual([(c.gameid, c.title, c.language) for c in found], [('gamec', 'Game Part V: The End', 'French')])

    def test_candidates_of_the_folder_only(self):
        found = sx.parse_detection(self.OUTPUT, self.BASE / 'a')
        self.assertEqual([(c.engine, c.gameid, c.language, c.platform) for c in found],
                         [('eng1', 'gamea', 'French', 'CD/DOS'), ('eng1', 'gamea', 'German', 'DOS')])
        self.assertEqual(found[0].title, 'Game A')


class ToolsMissing(unittest.TestCase):
    """Without the build tools (and no runtime built yet) nothing starts a build: discovery and the interface say why."""

    def folder(self, tmp):
        game = Path(tmp) / 'Some Game'
        game.mkdir()
        (game / 'DATA.001').write_bytes(b'x' * 64)         # passes the cheap pre-filter, so detection is asked for
        return game

    def refuse(self):
        from unittest import mock
        return mock.patch.object(sx, '_detect_runtime', side_effect=scummvm_build.ScummvmToolsMissing('tools are missing'))

    def test_discovery_refuses_with_a_sentence_instead_of_raising(self):
        from retrorecomp.systems import registry
        sx._DETECTED.clear()
        with tempfile.TemporaryDirectory() as tmp, self.refuse():
            game = self.folder(tmp)
            unavailable = []
            self.assertEqual(registry.discover_folders(Path(tmp), unavailable), [])
            self.assertEqual([exc.key for exc in unavailable], ['scummvm_tools_missing'])
            self.assertEqual(registry.discover_folders(Path(tmp)), [])      # a caller that gives no list is spared too
            del game

    def test_a_folder_given_directly_becomes_an_error_on_its_item(self):
        from retrorecomp.batch import identify
        sx._DETECTED.clear()
        with tempfile.TemporaryDirectory() as tmp, self.refuse():
            item = identify(self.folder(tmp), 'scummvm')
            self.assertIn('tools are missing', item.error)

    def test_the_window_logs_the_sentence_once(self):
        from types import SimpleNamespace
        from retrorecomp.gui_queue import QueueMixin
        sx._DETECTED.clear()
        window = SimpleNamespace(tr=lambda key, **values: key)
        with tempfile.TemporaryDirectory() as tmp, self.refuse():
            self.folder(tmp)
            files, logs = QueueMixin._expand_paths(window, [Path(tmp)])
            self.assertEqual(files, [])
            self.assertEqual(logs, ['scummvm_tools_missing'])

    def test_the_sentence_exists_in_every_language(self):
        from retrorecomp.i18n import LANGUAGES, catalog, tr
        for code in LANGUAGES:
            self.assertNotEqual(tr('scummvm_tools_missing', code), 'scummvm_tools_missing', code)
        self.assertTrue(all(catalog(code)['ui'].get('scummvm_tools_missing') for code in LANGUAGES[2:]))


class WindowFolderImport(unittest.TestCase):
    """The window's folder import (gui_queue: choose_directory -> import_paths -> _expand_paths -> identify) on authored
    folders, with ScummVM's detection replaced by a fake that recognises a folder holding GAME.DAT. A game folder that
    also holds `.bin` files was the case that left the window empty (the `.bin` data was queued as cartridges)."""

    def setUp(self):
        from unittest import mock
        sx._DETECTED.clear()
        candidate = sx.Candidate('eng1', 'gamea', 'Game A (DOS/English)', 'Game A', 'English', 'DOS')
        self.patches = [
            mock.patch.object(sx, '_detect_runtime', return_value=Path('fake-runtime')),
            mock.patch.object(sx, 'detect', side_effect=lambda folder, runtime: [candidate]
                              if (Path(folder) / 'GAME.DAT').is_file() else [])]
        for patcher in self.patches:
            patcher.start()
        self.addCleanup(lambda: [patcher.stop() for patcher in self.patches])
        self.addCleanup(sx._DETECTED.clear)

    def games(self, tmp, with_bin=True):
        """Authored folders: `Game A` (a game whose data has .bin files), `Other` (a plain cartridge dump beside it)."""
        root = Path(tmp)
        game = root / 'Game A'
        game.mkdir()
        (game / 'GAME.DAT').write_bytes(b'x' * 64)
        if with_bin:
            (game / 'LEVEL1.BIN').write_bytes(b'\1' * 64)
            (game / 'LEVEL2.BIN').write_bytes(b'\2' * 64)
        return root, game

    def expand(self, paths):
        from types import SimpleNamespace
        from retrorecomp.gui_queue import QueueMixin
        window = SimpleNamespace(tr=lambda key, **values: key)
        return QueueMixin._expand_paths(window, paths)

    def prepare(self, path, mode):
        from types import SimpleNamespace
        from retrorecomp.gui_queue import QueueMixin
        # The window's title lookup (gui_titles) is not this test's subject: the fake window has it, doing nothing.
        window = SimpleNamespace(readable_title=lambda item, has_export: None)
        return QueueMixin._prepare_path(window, path, mode, Path('Games'))

    def test_the_data_files_of_a_game_folder_are_not_queued_as_cartridges(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, game = self.games(tmp)
            for given in (game, root):               # the folder that is the game, and its parent
                files, logs = self.expand([given])
                self.assertEqual([Path(path) for path in files], [game], given)
                self.assertEqual(logs, [])

    def test_both_system_modes_give_the_game_one_row_and_no_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, game = self.games(tmp)
            files, _ = self.expand([root])
            for mode in ('auto', 'scummvm'):
                rows = [self.prepare(path, mode) for path in files]
                self.assertEqual([(row['item'].system, row['item'].title, row['status']) for row in rows],
                                 [('scummvm', 'Game A', 'waiting')], mode)

    def test_a_loose_file_in_the_adventure_mode_is_an_item_error_not_a_dead_scan(self):
        # "Adventure (ScummVM)" hands every queued file to the profile: an adventure is a folder, never a file.
        with tempfile.TemporaryDirectory() as tmp:
            loose = Path(tmp) / 'LOOSE.BIN'
            loose.write_bytes(b'\3' * 64)
            row = self.prepare(loose, 'scummvm')
            self.assertEqual(row['status'], 'invalid')
            self.assertIn('is a folder', row['item'].error)

    def test_a_folder_scummvm_does_not_recognise_is_an_item_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, game = self.games(tmp)
            (game / 'GAME.DAT').unlink()
            row = self.prepare(game, 'scummvm')
            self.assertIn(row['status'], ('invalid', 'unrecognized'))      # a row with its reason, in the queue
            self.assertTrue(row['item'].error)

    def test_whatever_the_reader_raises_the_scan_goes_on(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            root, game = self.games(tmp)
            with mock.patch('retrorecomp.gui_queue.identify_all', side_effect=RuntimeError('boom')):
                row = self.prepare(game, 'auto')
            self.assertEqual(row['status'], 'invalid')
            self.assertIn('boom', row['item'].error)

    def test_a_detection_that_fails_to_build_is_a_sentence_not_a_traceback(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            self.games(tmp, with_bin=False)
            sx._DETECTED.clear()
            with mock.patch.object(sx, '_detect_runtime', side_effect=scummvm_build.ScummvmBuildError('cmake failed')):
                files, logs = self.expand([Path(tmp)])
                self.assertEqual((files, logs), ([], ['scummvm_detect_failed']))
                self.assertEqual(self.prepare(Path(tmp) / 'Game A', 'auto')['status'], 'invalid')

    def test_a_folder_that_adds_nothing_says_so(self):
        # What the player saw ("no ROM found") with a folder ScummVM does not recognise: now a sentence says why.
        with tempfile.TemporaryDirectory() as tmp:
            root, game = self.games(tmp, with_bin=False)
            (game / 'GAME.DAT').unlink()
            files, logs = self.expand([game])
            self.assertEqual([Path(path) for path in files], [])
            self.assertEqual(logs, ['import_folder_empty'])
            files, logs = self.expand([root])                       # the parent holds nothing recognised either
            self.assertIn('import_folder_empty', logs)

    def test_a_folder_with_a_game_does_not_say_it_is_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, game = self.games(tmp)
            self.assertNotIn('import_folder_empty', self.expand([game])[1])

    def test_the_empty_folder_sentence_exists_in_every_language(self):
        from retrorecomp.i18n import LANGUAGES, catalog, tr
        for code in LANGUAGES:
            self.assertIn('Game', tr('import_folder_empty', code, folder='Game'), code)
        self.assertTrue(all(catalog(code)['ui'].get('import_folder_empty') for code in LANGUAGES[2:]))

    def test_the_command_line_discovers_the_same_games(self):
        from retrorecomp.systems.registry import discover_games
        with tempfile.TemporaryDirectory() as tmp:
            root, game = self.games(tmp)
            (root / 'cartridge.sms').write_bytes(bytes(8192))
            roms, folders = discover_games(root)
            self.assertEqual(folders, [game])
            self.assertEqual([Path(rom).name for rom in roms], ['cartridge.sms'])

    def test_the_failure_sentence_exists_in_every_language(self):
        from retrorecomp.i18n import LANGUAGES, catalog, tr
        for code in LANGUAGES:
            self.assertNotEqual(tr('scummvm_detect_failed', code), 'scummvm_detect_failed', code)
        self.assertTrue(all(catalog(code)['ui'].get('scummvm_detect_failed') for code in LANGUAGES[2:]))
        for code in LANGUAGES[:2]:
            self.assertNotEqual(tr('scummvm_preparing', code), 'scummvm_preparing', code)
        self.assertTrue(all(catalog(code)['ui'].get('scummvm_preparing') for code in LANGUAGES[2:]))

    def test_the_scan_says_when_the_detection_has_to_be_built(self):
        from types import SimpleNamespace
        from unittest import mock
        from retrorecomp.gui_queue import QueueMixin
        window = SimpleNamespace(tr=lambda key, **values: key)

        def building(started=None, emit=None):
            started()
            return Path('fake-runtime')

        with tempfile.TemporaryDirectory() as tmp:
            _root, game = self.games(tmp)
            said = []
            with mock.patch.object(sx, '_detect_runtime', side_effect=building):
                files, _logs = QueueMixin._expand_paths(window, [game], notice=said.append)
            self.assertEqual((files, said), ([game], ['scummvm_preparing']))
            # A runtime already built: nothing to say.
            sx._DETECTED.clear()
            said = []
            files, _logs = QueueMixin._expand_paths(window, [game], notice=said.append)
            self.assertEqual((files, said), ([game], []))


class PackagedExe(unittest.TestCase):
    """A packaged exe runs its modules from a temporary folder removed when it closes (PyInstaller's _MEIPASS). A root read
    from __file__ put .deps there: every first drop of a folder cloned and compiled ScummVM again in that folder, in silence."""

    SIMULATION = (
        'import json, sys\n'
        'sys.frozen, sys._MEIPASS, sys.executable = True, sys.argv[1], sys.argv[2]\n'
        'from retrorecomp import scummvm_build as build\n'
        'print(json.dumps([str(build.deps_directory()), str(build.runtime_path("detect")), str(build.PATCH_DIRECTORY)]))\n')

    def paths_of(self, unpacked, exe):
        import json
        import subprocess
        import sys
        repository = Path(__file__).resolve().parents[1]
        output = subprocess.run([sys.executable, '-B', '-c', self.SIMULATION, str(unpacked), str(exe)], cwd=repository,
                                capture_output=True, text=True, check=True).stdout
        return [Path(item) for item in json.loads(output)]

    def test_the_build_lives_beside_the_exe_and_the_patches_inside_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            unpacked = base / 'unpacked'
            deps, runtime, patches = self.paths_of(unpacked, base / 'Games' / 'Retro-Recomp.exe')
            self.assertEqual(deps, base / 'Games' / '.deps')
            self.assertEqual(runtime.parents[2], deps)
            self.assertEqual(patches, unpacked / 'native' / 'scummvm' / 'patches')

    def test_an_exe_in_export_uses_the_deps_of_its_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp).resolve()
            (project / 'retrorecomp').mkdir()
            (project / 'RetroRecomp.py').touch()
            (project / 'retrorecomp' / 'core.py').touch()
            deps, _runtime, _patches = self.paths_of(project / 'unpacked', project / 'Export' / 'Retro-Recomp.exe')
            self.assertEqual(deps, project / '.deps')

    def test_no_module_of_the_exe_reads_a_folder_from_its_own_file(self):
        """Each exception says why it is safe; a new module takes its root from retrorecomp.paths."""
        allowed = {'paths.py',       # the one place that decides, and only outside a packaged exe
                   'core.py',        # hashes the __file__ of modules, never a folder to work in
                   'publishing.py',  # the branch that runs from the sources
                   'upstreams.py'}   # read by tools/check_upstreams.py, from the sources
        package = Path(__file__).resolve().parents[1] / 'retrorecomp'
        found = {source.name for source in package.rglob('*.py') if '__file__' in source.read_text(encoding='utf-8')}
        self.assertEqual(found - allowed, set())


class FirstBuild(unittest.TestCase):
    """A first use of the detection family, with every build step replaced: what it leaves and what it says."""

    def setUp(self):
        from unittest import mock
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.steps = []

        def prepare(log, emit):
            tree = scummvm_build.scummvm_checkout()
            (tree / 'engines' / 'sci').mkdir(parents=True)
            (tree / 'engines' / 'sci' / 'metaengine.cpp').write_text('fallbackDetectExtern', encoding='utf-8')
            (tree / 'dists').mkdir()
            return tree

        def run(command, cwd, log, timeout=3600):
            self.steps.append(Path(str(command[0])).name)
            if Path(str(command[0])).name.endswith('strip'):
                Path(command[2]).write_bytes(b'runtime')
            return ''

        from retrorecomp import core
        for patcher in (mock.patch.object(scummvm_build, 'ROOT', self.root), mock.patch.object(core, 'ROOT', self.root),
                        mock.patch.object(scummvm_build, '_require_portable_tools'),
                        mock.patch.object(scummvm_build, 'prepare_sources', side_effect=prepare),
                        mock.patch.object(scummvm_build, '_build_freetype', return_value=self.root),
                        mock.patch.object(scummvm_build, '_ensure_sdl'),
                        mock.patch.object(scummvm_build, '_host_tool', return_value=Path('create_project')),
                        mock.patch.object(scummvm_build, '_sdl_shim', return_value=self.root),
                        mock.patch.object(scummvm_build, 'collect_data', return_value=[]),
                        mock.patch.object(scummvm_build, '_run', side_effect=run),
                        mock.patch.object(core, 'toolchain', return_value=('cmake', 'Ninja'))):
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_the_first_runtime_is_not_stale_at_once_and_it_is_announced_once(self):
        started = []
        family = scummvm_build.DETECT_FAMILY
        out = scummvm_build.build_runtime(family, lambda text: None, started=lambda: started.append(1))
        self.assertEqual(started, [1])
        self.assertTrue(out.is_file())
        self.steps.clear()
        self.assertEqual(scummvm_build.build_runtime(family, lambda text: None, started=lambda: started.append(1)), out)
        self.assertEqual((self.steps, started), ([], [1]), 'a second build, or a sentence with nothing being built')

    def test_nothing_is_announced_without_the_tools(self):
        from unittest import mock
        started = []
        with mock.patch.object(scummvm_build, '_require_portable_tools', side_effect=scummvm_build.ScummvmToolsMissing('no')):
            with self.assertRaises(scummvm_build.ScummvmToolsMissing):
                scummvm_build.build_runtime(scummvm_build.DETECT_FAMILY, lambda text: None, started=lambda: started.append(1))
        self.assertEqual(started, [])


class InterruptedClone(unittest.TestCase):
    def test_a_window_closed_during_the_download_leaves_no_checkout(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            place = Path(tmp).resolve() / 'scummvm'
            log = Path(tmp).resolve() / 'log'
            attempts = []

            def run(command, cwd, log, timeout=3600):
                if 'clone' not in command:
                    return 'wanted\n'
                target = Path(command[-1])
                self.assertFalse(target.exists(), 'the earlier partial clone was not removed')
                (target / '.git').mkdir(parents=True)
                pack = target / '.git' / 'pack'
                pack.write_bytes(b'')
                pack.chmod(0o444)       # git leaves its pack files read-only
                attempts.append(target)
                if len(attempts) == 1:
                    raise KeyboardInterrupt('the process stops here')
                return ''

            with mock.patch.object(scummvm_build, '_run', side_effect=run):
                with self.assertRaises(KeyboardInterrupt):
                    scummvm_build._checkout(place, 'url', 'tag', 'wanted', log, lambda text: None)
                self.assertFalse(place.exists())      # the next start does not mistake it for a checkout
                scummvm_build._checkout(place, 'url', 'tag', 'wanted', log, lambda text: None)
            self.assertTrue((place / '.git').is_dir())
            self.assertEqual(attempts[0], attempts[1])
            self.assertFalse(attempts[0].exists())
            (place / '.git' / 'pack').chmod(0o666)    # the temporary folder can be removed


class ReconfiguredFolder(unittest.TestCase):
    """A build folder made with the compiler at another place: CMake deletes its cache, loses the -D values of the command line and
    stops on find_package(SDL2) (what Sam & Max met in the packaged exe, once the runtime of its family was stale)."""

    def setUp(self):
        from unittest import mock
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name).resolve()
        self.build, self.log = base / 'scumm' / 'build', base / 'scumm.log'
        self.compiler = 'A/clang'
        self.fail = False

        def run(command, cwd, log, timeout=3600):
            self.build.mkdir(parents=True, exist_ok=True)
            (self.build / 'CMakeCache.txt').write_text('cache', encoding='utf-8')
            if self.fail:
                raise scummvm_build.ScummvmBuildError('configure failed')
            return ''

        for patcher in (mock.patch.object(scummvm_build, '_run', side_effect=run),
                        mock.patch.object(scummvm_build.shutil, 'which', side_effect=lambda name, path=None: self.compiler)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def configure(self, flag='-DSDL2_DIR=x'):
        scummvm_build._configure('cmake', Path('cfg'), self.build, 'Ninja', [flag], Path('.'), self.log)

    def objects(self):
        place = self.build / 'CMakeFiles' / 'game.obj'
        place.parent.mkdir(parents=True, exist_ok=True)
        place.touch()
        return place

    def test_the_same_command_and_compiler_keep_the_objects(self):
        self.configure()
        objects = self.objects()
        self.configure()
        self.assertTrue(objects.exists())

    def test_a_compiler_elsewhere_starts_from_a_new_folder(self):
        self.configure()
        objects = self.objects()
        self.compiler = 'B/clang'
        self.configure()
        self.assertFalse(objects.exists())
        self.assertTrue((self.build / 'CMakeCache.txt').exists())

    def test_another_command_starts_from_a_new_folder(self):
        self.configure()
        objects = self.objects()
        self.configure('-DSDL2_DIR=moved')
        self.assertFalse(objects.exists())

    def test_a_folder_from_an_earlier_version_starts_again(self):
        objects = self.objects()
        self.configure()
        self.assertFalse(objects.exists())

    def test_nothing_goes_on_from_a_configure_that_failed(self):
        self.configure()
        self.fail = True
        with self.assertRaises(scummvm_build.ScummvmBuildError):
            self.configure()
        self.fail = False
        objects = self.objects()
        self.configure()
        self.assertFalse(objects.exists())


class WhatThePlayerReads(unittest.TestCase):
    """What is missing and what to do, never a tool's own failure; the raw output stays in the log."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.log = Path(self.temp.name).resolve() / 'family.log'

    def test_a_tool_that_fails_is_a_sentence_and_its_output_is_in_the_log(self):
        import sys
        with self.assertRaises(scummvm_build.ScummvmBuildError) as caught:
            scummvm_build._run([sys.executable, '-c', 'print("raw output"); raise SystemExit(3)'], self.log.parent, self.log)
        self.assertEqual(str(caught.exception), scummvm_build.BUILD_FAILED.format(log=self.log))
        self.assertIn('raw output', self.log.read_text(encoding='utf-8'))

    def test_a_missing_program_is_a_missing_tool_not_a_crash(self):
        with self.assertRaises(scummvm_build.ScummvmToolsMissing) as caught:
            scummvm_build._run(['no-such-program-of-retro-recomp'], self.log.parent, self.log)
        self.assertIn('no-such-program-of-retro-recomp is missing', str(caught.exception))

    def test_a_clone_that_fails_says_to_check_the_connection(self):
        from unittest import mock
        place = self.log.parent / 'scummvm'
        with mock.patch.object(scummvm_build, '_run', side_effect=scummvm_build.ScummvmBuildError('git')):
            with self.assertRaises(scummvm_build.ScummvmDownloadFailed) as caught:
                scummvm_build._checkout(place, 'url', 'tag', 'wanted', self.log, lambda text: None)
        self.assertEqual(str(caught.exception), scummvm_build.DOWNLOAD_FAILED.format(log=self.log))
        self.assertEqual(caught.exception.key, 'scummvm_detect_offline')
        self.assertFalse(place.exists())

    def sdl(self, follow=None, build=None):
        from unittest import mock
        from retrorecomp import core
        with mock.patch.object(core, 'toolchain', return_value=('cmake', 'Ninja')), \
                mock.patch.object(core, 'follow_pin', side_effect=follow), mock.patch.object(core, 'ensure_sdl', side_effect=build), \
                mock.patch('retrorecomp.platforms.sdl_install', return_value=self.log.parent):
            scummvm_build._ensure_sdl(self.log, lambda text: None)

    def test_the_sdl_of_a_first_use_says_the_same(self):
        from retrorecomp.core import ConversionError, StopRequested
        for text in ('Commande interrompue (128).\nfatal: unable to access', 'Impossible de récupérer la version épinglée de SDL'):
            with self.assertRaises(scummvm_build.ScummvmDownloadFailed):
                self.sdl(follow=ConversionError(text))
        with self.assertRaises(scummvm_build.ScummvmBuildError) as caught:
            self.sdl(build=ConversionError('Commande interrompue (1).\nCMake Error'))
        self.assertEqual(str(caught.exception), scummvm_build.BUILD_FAILED.format(log=self.log))
        with self.assertRaises(StopRequested):       # Stop stays Stop
            self.sdl(build=StopRequested('stop'))

    def test_a_folder_it_refuses_to_touch_keeps_its_own_sentence(self):
        from retrorecomp.core import ConversionError
        text = 'Le dossier SDL contient des modifications locales : il n’est ni utilisé ni remplacé.'
        with self.assertRaises(scummvm_build.ScummvmBuildError) as caught:
            self.sdl(follow=ConversionError(text))
        self.assertEqual(str(caught.exception), text)
        self.assertNotIsInstance(caught.exception, scummvm_build.ScummvmDownloadFailed)

    def test_the_window_shows_them_in_each_language_after_the_title(self):
        from retrorecomp.i18n import LANGUAGES, STRINGS, log_text, tr
        self.assertEqual(scummvm_build.DOWNLOAD_FAILED, STRINGS['scummvm_download_failed'][0])
        self.assertEqual(scummvm_build.BUILD_FAILED, STRINGS['scummvm_build_failed'][0])
        for sentence, key in ((scummvm_build.DOWNLOAD_FAILED, 'scummvm_download_failed'),
                              (scummvm_build.BUILD_FAILED, 'scummvm_build_failed')):
            for code in LANGUAGES:
                self.assertEqual(log_text('Sam : ' + sentence.format(log=r'C:\d\f.log'), code),
                                 'Sam : ' + tr(key, code, log=r'C:\d\f.log'), code)

    def test_a_scan_stopped_by_the_network_says_so(self):
        from unittest import mock
        from retrorecomp.i18n import LANGUAGES, catalog, tr
        from retrorecomp.systems.scummvm import SCUMMVM
        from retrorecomp.systems.registry import FolderDiscoveryUnavailable
        for code in LANGUAGES[:2]:
            self.assertNotEqual(tr('scummvm_detect_offline', code), 'scummvm_detect_offline')
        self.assertTrue(all(catalog(code)['ui'].get('scummvm_detect_offline') for code in LANGUAGES[2:]))
        with mock.patch.object(sx, 'find_game_folders', side_effect=scummvm_build.ScummvmDownloadFailed('no network')):
            with self.assertRaises(FolderDiscoveryUnavailable) as caught:
                SCUMMVM.find_folders(self.log.parent)
        self.assertEqual(caught.exception.key, 'scummvm_detect_offline')

    def test_a_conversion_that_builds_the_detection_says_so_in_its_log(self):
        from unittest import mock
        sx._DETECTED.clear()
        self.addCleanup(sx._DETECTED.clear)
        said = []

        def build(family, emit, started=None):
            emit('Compilation de ScummVM (detect)…')
            return Path('fake-runtime')

        with mock.patch.object(scummvm_build, 'build_runtime', side_effect=build), mock.patch.object(sx, 'detect', return_value=[]):
            sx.candidates_of(self.log.parent, emit=said.append)
        self.assertEqual(said, ['Compilation de ScummVM (detect)…'])

    @unittest.skipUnless(os.name == 'nt', 'the portable tools are the Windows route')
    def test_without_git_nothing_starts(self):
        from unittest import mock
        from retrorecomp import toolchain
        with mock.patch.object(toolchain, 'select', return_value=mock.Mock(kind=toolchain.LLVM)), \
                mock.patch.object(toolchain, 'portable_installed', return_value=True), \
                mock.patch.object(scummvm_build.shutil, 'which', return_value=None):
            with self.assertRaises(scummvm_build.ScummvmToolsMissing):
                scummvm_build._require_portable_tools()


class Pack(unittest.TestCase):
    def test_a_pack_already_there_builds_nothing(self):
        from unittest import mock
        # hermetic: the checks of what is built and the builds are fakes, nothing is read from .deps, downloaded or compiled
        with mock.patch.object(scummvm_build, 'runtime_current', return_value=True), \
                mock.patch.object(scummvm_build, 'codecs_current', return_value=True), \
                mock.patch.object(scummvm_build, 'build_codecs') as codecs, \
                mock.patch.object(scummvm_build, 'build_runtime') as build:
            self.assertFalse(scummvm_build.prepare_pack(lambda text: None))
        build.assert_not_called()
        codecs.assert_not_called()

    def test_a_pack_absent_is_the_detection_runtime_built(self):
        from unittest import mock
        emit = lambda text: None
        with mock.patch.object(scummvm_build, 'runtime_current', return_value=False), \
                mock.patch.object(scummvm_build, 'codecs_current', return_value=False), \
                mock.patch.object(scummvm_build, 'build_codecs') as codecs, \
                mock.patch.object(scummvm_build, 'build_runtime') as build:
            self.assertTrue(scummvm_build.prepare_pack(emit))
        build.assert_called_once_with(scummvm_build.DETECT_FAMILY, emit)
        codecs.assert_called_once_with(emit)

    def test_a_missing_decoder_alone_makes_the_pack_build_the_decoders_only(self):
        from unittest import mock
        emit = lambda text: None
        with mock.patch.object(scummvm_build, 'runtime_current', return_value=True), \
                mock.patch.object(scummvm_build, 'codecs_current', return_value=False), \
                mock.patch.object(scummvm_build, 'build_codecs') as codecs, \
                mock.patch.object(scummvm_build, 'build_runtime') as build:
            self.assertTrue(scummvm_build.prepare_pack(emit))
        codecs.assert_called_once_with(emit)
        build.assert_not_called()

    def test_its_steps_and_results_are_interface_strings(self):
        from unittest import mock
        from retrorecomp.i18n import STRINGS
        from retrorecomp.systems.scummvm import SCUMMVM
        steps = []

        def prepare(emit):
            for text in ('Téléchargement de scummvm v2026.4.0…', 'Téléchargement de SDL…', 'Application du correctif Retro-Recomp à ScummVM…',
                         'Compilation de FreeType…', 'Mise à jour de SDL vers la version épinglée…',
                         'Compilation de SDL2 statique (première utilisation)…', 'Préparation de ScummVM (detect)…',
                         'Téléchargement de libmad-0.15.1b…', 'Compilation des décodeurs audio…'):
                emit(text)
            return True

        with mock.patch.object(scummvm_build, 'prepare_pack', side_effect=prepare):
            result = SCUMMVM.run_option_action('scummvm_pack', lambda key, **values: steps.append((key, values)))
        self.assertEqual(result, 'scummvm_pack_done')
        self.assertEqual(steps, [('tools_step_download', {'name': 'scummvm'}), ('tools_step_download', {'name': 'SDL'}),
                                 ('scummvm_pack_compile', {}), ('scummvm_pack_compile', {}), ('deps_step_sdl_update', {}),
                                 ('deps_step_sdl', {}), ('scummvm_pack_compile', {}), ('tools_step_download', {'name': 'libmad-0.15.1b'}),
                                 ('scummvm_pack_compile', {})])
        for key, _values in steps:
            self.assertIn(key, STRINGS)
        with mock.patch.object(scummvm_build, 'prepare_pack', return_value=False):
            self.assertEqual(SCUMMVM.run_option_action('scummvm_pack', lambda key, **values: None), 'scummvm_pack_ready')

    def test_the_build_steps_of_the_decoders_have_an_english_line(self):
        from retrorecomp.i18n import log_text
        self.assertEqual(log_text('Compilation des décodeurs audio…', 'en'), 'Compiling the audio decoders…')
        self.assertEqual(log_text('Téléchargement de libmad-0.15.1b…', 'en'), 'Downloading libmad-0.15.1b…')
        self.assertEqual(log_text('Compilation des décodeurs audio…', 'fr'), 'Compilation des décodeurs audio…')

    def test_the_scope_note_says_what_is_decoded(self):
        from retrorecomp.systems.scummvm import SCUMMVM
        self.assertNotIn('not supported yet', SCUMMVM.scope_note)
        self.assertIn('Ogg Vorbis, FLAC and MP3 are decoded', SCUMMVM.scope_note)

    def test_the_shared_pieces_with_no_network_are_a_sentence(self):
        from retrorecomp.gui_updates import shared_pieces_unreachable
        from retrorecomp.i18n import LANGUAGES, catalog
        self.assertTrue(shared_pieces_unreachable("Commande interrompue (128).\nfatal: unable to access 'https://...'"))
        self.assertTrue(shared_pieces_unreachable('Impossible de récupérer la version épinglée de SDL'))
        self.assertFalse(shared_pieces_unreachable('Commande interrompue (1).\nCMake Error'))
        self.assertFalse(shared_pieces_unreachable('Git: download failed (timed out).'))
        self.assertTrue(all(catalog(code)['ui'].get('deps_download_failed') for code in LANGUAGES[2:]))

    def test_the_strings_of_the_button_exist_in_every_language(self):
        from retrorecomp.i18n import LANGUAGES, catalog
        names = ('scummvm_pack', 'scummvm_pack_note', 'scummvm_pack_button', 'scummvm_pack_working', 'scummvm_pack_compile',
                 'scummvm_pack_done', 'scummvm_pack_ready', 'tip_scummvm_pack', 'scummvm_download_failed', 'scummvm_build_failed')
        for code in LANGUAGES[2:]:
            for name in names:
                self.assertTrue(catalog(code)['ui'].get(name), (code, name))


@unittest.skipUnless(os.name == 'nt', 'a real window, as in test_dropfiles')
class PackButton(unittest.TestCase):
    """The button in a real window: Options, Consoles, Adventure (ScummVM). Nothing runs but its worker."""

    def setUp(self):
        import tkinter as tk
        from unittest import mock
        from retrorecomp.gui import Application
        from tools.gui_patching import keep_window_data_in, patch_gui
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        folder = Path(self.temp.name).resolve()
        self.root = tk.Tk()
        self.root.withdraw()
        keep_window_data_in(self, folder / 'datas')    # never the player's real Export/datas
        with patch_gui('load_preferences', return_value={}), patch_gui('preferred_games_root', return_value=(folder / 'exports', False)):
            self.app = Application(self.root)
        self.addCleanup(self.close_window)
        self.app.save_preferences = mock.Mock()
        self.app.ensure_build_tools = mock.Mock(return_value=True)
        self.app.show_options()
        ids = [system for system, _, _ in self.app.options_console_pages]
        self.app.show_console_page(ids.index('scummvm'))
        self.root.update()
        self.button, self.bar, self.status = self.app.option_action_rows['scummvm_pack']

    def close_window(self):
        def widgets(parent):
            yield parent
            for child in parent.winfo_children():
                yield from widgets(child)
        owners = {name: widget for widget in widgets(self.root) for name in (widget._tclCommands or [])}
        for job in self.root.tk.call('after', 'info'):
            owners.get(self.root.tk.call('after', 'info', job)[0], self.root).after_cancel(job)
        self.root.destroy()

    def pump(self, until, seconds=20):
        import time
        deadline = time.monotonic() + seconds
        while not until() and time.monotonic() < deadline:
            self.root.update()
            time.sleep(0.01)
        self.root.update()
        self.assertTrue(until(), self.status.get())

    def phase(self):
        return self.app.option_actions.get('scummvm_pack', {}).get('phase')

    def log(self):
        self.app.drain()
        return self.app.log.get('1.0', 'end')

    def test_the_page_offers_the_button_and_says_nothing_before_it_is_used(self):
        self.assertEqual(self.button.cget('text'), self.app.tr('scummvm_pack_button'))
        self.assertEqual(self.status.get(), '')
        self.assertFalse(self.bar.winfo_ismapped())

    def test_it_runs_off_the_window_and_shows_each_step_then_the_result(self):
        import threading
        from unittest import mock
        release = threading.Event()
        self.addCleanup(release.set)

        def prepare(emit):
            emit('Téléchargement de scummvm v2026.4.0…')
            release.wait(20)
            return True

        with mock.patch.object(scummvm_build, 'prepare_pack', side_effect=prepare):
            self.button.invoke()
            downloading = self.app.tr('tools_step_download', name='scummvm')
            self.pump(lambda: self.status.get() == downloading)     # the window is being pumped while the worker waits
            self.assertEqual(str(self.button.cget('state')), 'disabled')
            self.assertEqual(self.phase(), 'working')
            self.button.invoke()                                    # a second click starts nothing
            self.app.set_controls(True)                             # nor does the end of something else enable the button
            self.assertEqual(str(self.button.cget('state')), 'disabled')
            self.assertIn(downloading, self.log())
            release.set()
            self.pump(lambda: self.phase() == 'done')
            self.pump(lambda: self.status.get() == self.app.tr('scummvm_pack_done'))
        self.assertEqual(str(self.button.cget('state')), 'normal')
        self.assertFalse(self.bar.winfo_ismapped())
        self.assertIn(self.app.tr('scummvm_pack_done'), self.log())

    def test_it_says_when_the_pack_is_already_there(self):
        from unittest import mock
        with mock.patch.object(scummvm_build, 'prepare_pack', return_value=False):
            self.button.invoke()
            self.pump(lambda: self.status.get() == self.app.tr('scummvm_pack_ready'))
        self.assertEqual(str(self.button.cget('state')), 'normal')

    def test_with_no_network_it_says_what_to_do_and_can_be_used_again(self):
        from unittest import mock
        failure = scummvm_build.ScummvmDownloadFailed(scummvm_build.DOWNLOAD_FAILED.format(log='family.log'))
        with mock.patch.object(scummvm_build, 'prepare_pack', side_effect=failure):
            self.button.invoke()
            self.pump(lambda: self.status.get() == self.app.tr('scummvm_download_failed', log='family.log'))
        self.assertEqual(str(self.button.cget('state')), 'normal')
        self.assertIn(self.app.tr('scummvm_download_failed', log='family.log'), self.log())
        with mock.patch.object(scummvm_build, 'prepare_pack', return_value=False):
            self.button.invoke()
            self.pump(lambda: self.status.get() == self.app.tr('scummvm_pack_ready'))

    def test_the_build_tools_come_first(self):
        from unittest import mock
        self.app.ensure_build_tools.return_value = False
        with mock.patch.object(scummvm_build, 'prepare_pack', return_value=False) as prepare:
            self.button.invoke()
            self.root.update()
            prepare.assert_not_called()
            self.assertIsNone(self.phase())
            retry = self.app.ensure_build_tools.call_args.args[0]    # the tools are installed: the window calls it again
            self.app.ensure_build_tools.return_value = True
            retry()
            self.pump(lambda: self.phase() == 'done')
        prepare.assert_called_once()

    def test_it_follows_the_language_and_a_reopened_page(self):
        from unittest import mock
        with mock.patch.object(scummvm_build, 'prepare_pack', return_value=False):
            self.button.invoke()
            self.pump(lambda: self.phase() == 'done')
        self.app.language = 'fr'
        self.app.render_option_actions()
        self.assertEqual(self.status.get(), self.app.tr('scummvm_pack_ready'))
        self.app.close_options()
        self.app.show_options()
        self.root.update()
        status = self.app.option_action_rows['scummvm_pack'][2]
        self.assertEqual(status.get(), self.app.tr('scummvm_pack_ready'))


class Theme(unittest.TestCase):
    """Patch 0003: every ScummVM menu in Retro-Recomp's colours, from the zip of the default theme made again at build time."""

    def setUp(self):
        self.patch = (scummvm_build.PATCH_DIRECTORY / '0003-retrorecomp-theme-colours.patch').read_text(encoding='utf-8')

    def test_only_colours_change_and_no_file_is_added(self):
        files = [line.split(' b/')[-1] for line in self.patch.splitlines() if line.startswith('diff --git')]
        self.assertEqual(files, [f'gui/themes/scummremastered/{name}' for name in
                                 ('checkbox.svg', 'checkbox_empty.svg', 'radiobutton.svg', 'radiobutton_empty.svg', 'remastered_gfx.stx')])
        self.assertNotIn('new file', self.patch)
        self.assertNotIn('.ttf', self.patch)
        for line in self.patch.splitlines():
            if line.startswith('+') and not line.startswith('+++') and not line.lstrip('+').startswith('<svg'):
                self.assertRegex(line, r"(rgb|color|fg_color|bg_color|gradient_start|gradient_end) = '")

    def test_the_colours_are_those_of_the_interface(self):
        from retrorecomp.branding import COLORS
        for name in ('background', 'header', 'button', 'gold', 'text'):
            value = COLORS[name].lstrip('#')
            rgb = ', '.join(str(int(value[at:at + 2], 16)) for at in (0, 2, 4))
            self.assertIn(rgb, self.patch, name)

    def test_the_zip_is_made_from_the_folder_and_those_it_names(self):
        import zipfile
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp).resolve()
            themes = tree / 'gui' / 'themes'
            folder, common = themes / scummvm_build.THEME, themes / 'common'
            folder.mkdir(parents=True)
            common.mkdir()
            (folder / 'THEMERC').write_text('[SCUMMVM_STX0.9.24:Name:Author]\n%using ../common\n', encoding='utf-8')
            (folder / 'colours.stx').write_text('recoloured', encoding='utf-8')
            (folder / '.hidden.stx').write_text('x', encoding='utf-8')
            (folder / 'notes.txt').write_text('x', encoding='utf-8')
            (common / 'layout.stx').write_text('layout', encoding='utf-8')
            (common / 'colours.stx').write_text('the theme\'s own wins', encoding='utf-8')
            scummvm_build._pack_theme(tree)
            first = folder.with_suffix('.zip').read_bytes()
            with zipfile.ZipFile(folder.with_suffix('.zip')) as package:
                self.assertEqual(package.namelist(), ['THEMERC', 'colours.stx', 'layout.stx'])
                self.assertEqual(package.read('colours.stx'), b'recoloured')
            scummvm_build._pack_theme(tree)
            self.assertEqual(folder.with_suffix('.zip').read_bytes(), first)


class FakeDetection(unittest.TestCase):
    """ScummVM's detection replaced: a folder holding GAME.DAT is game A, one holding OTHER.DAT is game B."""

    def setUp(self):
        from unittest import mock
        self.launches = []

        def detect(folder, runtime):
            self.launches.append(Path(folder))
            return [sx.Candidate('eng1', ident, title + ' (DOS/English)', title, 'English', 'DOS')
                    for name, ident, title in (('GAME.DAT', 'gamea', 'Game A'), ('OTHER.DAT', 'gameb', 'Game B'))
                    if (Path(folder) / name).is_file()]

        for patcher in (mock.patch.object(sx, '_detect_runtime', return_value=Path('fake-runtime')),
                        mock.patch.object(sx, 'detect', side_effect=detect)):
            patcher.start()
            self.addCleanup(patcher.stop)
        for cache in (sx._DETECTED, sx._ARCHIVES):
            cache.clear()
            self.addCleanup(cache.clear)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()

    def folder(self, name, files):
        place = self.root / name
        for relative, size in files.items():
            target = place / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b'x' * size)
        return place

    def zipped(self, name, files, method=None):
        import zipfile
        out = self.root / name
        out.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED if method is None else method) as package:
            for relative, size in files.items():
                package.writestr(relative, b'x' * size)
        return out


GAME = {'GAME.DAT': 64, 'LEVEL1.BIN': 70000, 'VOICE.DAT': 100}


class ArchiveInput(FakeDetection):
    def identify(self, path, mode=None):
        from retrorecomp.batch import identify
        return identify(path, mode)

    def test_a_zip_is_the_game_of_its_folder_wherever_the_folder_is_inside(self):
        from retrorecomp.systems.scummvm import SCUMMVM
        folder = self.identify(self.folder('Game A', GAME))
        for name, prefix in (('root.zip', ''), ('sub.zip', 'Game A/'), ('deep.zip', 'Games/PC/Game A/')):
            archive = self.zipped(name, {prefix + relative: size for relative, size in GAME.items()})
            for mode in (None, 'scummvm'):
                item = self.identify(archive, mode)
                self.assertEqual((item.system, item.error, item.title), ('scummvm', '', 'Game A'), (name, mode))
                self.assertEqual((item.sha256, item.size), (folder.sha256, folder.size), name)
            self.assertEqual(item.path, archive)
            self.assertIs(SCUMMVM.identify_path(archive, '.zip', None), SCUMMVM)
        left = sx.unpack_game(self.root / 'deep.zip', self.root / 'out')
        self.assertEqual(sorted(p.name for p in left.iterdir()), sorted(GAME))

    def test_store_launchers_and_mac_leftovers_do_not_hide_it(self):
        files = {'Game A/' + name: size for name, size in GAME.items()}
        files.update({'__MACOSX/Game A/._GAME.DAT': 10, 'Game A/Game A.scummvm': 0, 'dosbox.conf': 10})
        item = self.identify(self.zipped('store.zip', files))
        self.assertEqual(item.system, 'scummvm', item.error)

    def test_two_games_in_one_zip_say_what_to_do(self):
        archive = self.zipped('two.zip', {'A/GAME.DAT': 10, 'A/x.dat': 5, 'B/OTHER.DAT': 10, 'B/y.dat': 5})
        item = self.identify(archive)
        self.assertIn('holds 2 games (Game A, Game B): unpack it and add the folder', item.error)

    def test_a_zip_scummvm_does_not_know_keeps_the_answer_it_had(self):
        item = self.identify(self.zipped('unknown.zip', {'SOME.EXE': 10, 'DATA.PAK': 10}))
        self.assertTrue(item.unknown)
        self.assertEqual(len(self.launches), 1)
        self.assertEqual(list((Path(__file__).resolve().parents[1] / '.build' / 'scummvm-input').glob('tmp*')), [],
                         'an unpacked copy stayed')

    def test_zips_of_cartridges_are_never_unpacked(self):
        cases = {'cartridge.zip': {'game.nes': 40000, 'readme.txt': 5},
                 'cartridge and data.zip': {'game.sfc': 40000, 'extra.dat': 100, 'more.dat': 100},
                 'one dump and a note.zip': {'game.bin': 300000, 'info.diz': 200, 'scene.nfo': 10},
                 'roms only.zip': {'a.bin': 10, 'b.rom': 10},
                 'one file.zip': {'GAME.DAT': 10}}
        for name, files in cases.items():
            self.assertIsNone(sx.archive_members(self.zipped(name, files)), name)
        self.assertEqual(self.launches, [])

    def test_a_game_of_one_large_file_and_a_small_one_is_looked_at(self):
        archive = self.zipped('sky.zip', {'sky.dnr': 100, 'sky.dsk': 300000})
        self.assertIsNotNone(sx.archive_members(archive))

    def test_a_set_of_chip_dumps_is_never_unpacked(self):
        chips = self.zipped('arcade.zip', {'ae100.al1': 4096, 'ae101.bl1': 4096, 'ae102.cl1': 2048, '6129.d5': 512, 'a.pal': 260})
        self.assertIsNone(sx.archive_members(chips))
        bios = self.zipped('bios.zip', {'sp-s2.sp1': 131072, 'sm1.sm1': 131072})
        self.assertIsNone(sx.archive_members(bios))
        self.assertEqual(self.launches, [])

    def test_a_story_known_by_its_extension_alone_is_not_taken_from_a_zip(self):
        from unittest import mock
        story = sx.Candidate('glk', 'zcode', 'Unknown Z-code game', 'Unknown Z-code game')
        with mock.patch.object(sx, 'detect', return_value=[story]):
            item = self.identify(self.zipped('story.zip', {'story.z5': 1000, 'story.dat': 500}))
        self.assertNotEqual(item.system, 'scummvm')

    def test_unsafe_or_unreadable_zips_are_left_alone(self):
        for name, files in {'up.zip': {'../GAME.DAT': 1, 'b.dat': 1}, 'absolute.zip': {'/GAME.DAT': 1, 'b.dat': 1},
                            'drive.zip': {'C:/GAME.DAT': 1, 'b.dat': 1}}.items():
            self.assertIsNone(sx.archive_members(self.zipped(name, files)), name)
        broken = self.root / 'broken.zip'
        broken.write_bytes(b'PK\x03\x04 not a zip')
        self.assertIsNone(sx.archive_members(broken))
        self.assertEqual(self.launches, [])

    def test_a_romset_another_machine_claims_is_its_own(self):
        from unittest import mock
        from retrorecomp.systems.neogeo import NEOGEO
        from retrorecomp.systems.scummvm import SCUMMVM
        archive = self.zipped('set.zip', {'GAME.DAT': 10, '201-p1.p1': 10})
        with mock.patch.object(type(NEOGEO), 'identify_path', return_value=NEOGEO):
            self.assertIsNone(SCUMMVM.identify_path(archive, '.zip', None))
            SCUMMVM.look_ahead(archive, None)
        self.assertEqual(self.launches, [])

    def test_without_the_tools_a_zip_keeps_its_answer_and_the_scan_says_why(self):
        from unittest import mock
        from retrorecomp.systems.scummvm import SCUMMVM
        missing = scummvm_build.ScummvmToolsMissing('the build tools are missing')
        game = self.zipped('game.zip', {**GAME, 'MUSIC.DAT': 200000})
        dump = self.zipped('dump.zip', {'game.bin': 300000, 'tool.exe': 1000})
        with mock.patch.object(sx, '_detect_runtime', side_effect=missing):
            said = []
            for archive in (game, dump):
                self.assertIsNone(SCUMMVM.identify_path(archive, '.zip', None))
                SCUMMVM.look_ahead(archive, said.append)
        self.assertEqual(said, ['scummvm_tools_missing'])       # once, for the zip that may hold a game

    def test_its_cover_does_not_come_from_the_folder_of_archives(self):
        from unittest import mock
        from retrorecomp.systems.scummvm import SCUMMVM
        archive = self.zipped('game.zip', GAME)
        item = self.identify(archive)
        with mock.patch.object(sx, 'folder_cover', return_value=Path('cover.png')) as cover:
            SCUMMVM.request_identity(item, {'online_cover': False}, {})
        self.assertEqual(item.cover, Path('cover.png'))
        self.assertNotEqual(Path(cover.call_args.args[1]), archive.parent)


def adventure_cd(files, joliet=False, system=b''):
    """The 2,048-byte sectors of an authored data CD: ISO 9660 (and Joliet when asked) over `files` {path with '/': bytes},
    one level of folders."""
    from tests.test_psx_disc import USER, dir_record
    trees = []
    folders = sorted({name.split('/')[0] for name in files if '/' in name})
    next_sector = [40]
    sectors = {}

    def place(data):
        first = next_sector[0]
        for i in range(0, max(len(data), 1), USER):
            sectors[next_sector[0]] = data[i:i + USER]
            next_sector[0] += 1
        return first

    placed = {name: (place(data), len(data)) for name, data in files.items()}

    def record(name, lba, size, directory, wide):
        if not wide:
            return dir_record(name if directory else name + ';1', lba, size, directory)
        encoded = name.encode('utf-16-be')
        head = bytearray(dir_record('x' * len(encoded), lba, size, directory))
        head[33:33 + len(encoded)] = encoded
        return bytes(head)

    def directory(prefix, wide):
        records = [dir_record('\0', 30, USER, True), dir_record('\1', 30, USER, True)]
        for name, (lba, size) in placed.items():
            if name.startswith(prefix) and '/' not in name[len(prefix):]:
                shown = name[len(prefix):]
                records.append(record(shown if wide else shown.upper()[-12:], lba, size, False, wide))
        if not prefix:
            for folder in folders:
                data = directory(folder + '/', wide)
                records.append(record(folder if wide else folder.upper()[:8], place(data), len(data), True, wide))
        out = b''
        for item in records:        # a record never crosses a sector
            if len(out) % USER + len(item) > USER:
                out = out.ljust((len(out) // USER + 1) * USER, b'\0')
            out += item
        return out.ljust((len(out) + USER - 1) // USER * USER, b'\0')

    for descriptor, (kind, wide) in enumerate(((1, False), (2, True)) if joliet else ((1, False),)):
        top = directory('', wide)
        lba = place(top)
        volume = bytearray(USER)
        volume[0], volume[1:6] = kind, b'CD001'
        volume[8:8 + len(system)] = system
        if wide:
            volume[88:91] = b'%/E'
        volume[156:190] = dir_record('\0', lba, len(top), True)
        sectors[16 + descriptor] = bytes(volume)
    end = bytearray(USER)
    end[0], end[1:6] = 255, b'CD001'
    sectors[16 + (2 if joliet else 1)] = bytes(end)
    return [sectors.get(i, b'').ljust(USER, b'\0') for i in range(next_sector[0] + 4)]


CD_GAME = {'GAME.DAT': b'g' * 64, 'LEVEL1.BIN': b'l' * 70000, 'VOICE.DAT': b'v' * 100}


class DiscImageInput(FakeDetection):
    """A PC CD of an adventure (ISO, BIN and CUE), on authored images."""

    def identify(self, path, mode=None):
        from retrorecomp.batch import identify
        return identify(path, mode)

    def iso(self, name, files, **options):
        out = self.root / name
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b''.join(adventure_cd(files, **options)))
        return out

    def cue(self, name, files, audio=(30, 20)):
        """Mode 1/2352 data in one BIN, then audio tracks in the same file."""
        from tests.test_psx_disc import SECTOR, audio_track, bcd, msf
        from retrorecomp import psx_disc
        user = adventure_cd(files)
        data = b''
        for lba, sector in enumerate(user):
            m, s, f = msf(lba)
            data += (psx_disc.SYNC + bytes((bcd(m), bcd(s), bcd(f), 1)) + sector).ljust(SECTOR, b'\0')
        sheet = f'FILE "{name}.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n'
        at = len(user)
        for number, frames in enumerate(audio, 2):
            sheet += f'  TRACK {number:02d} AUDIO\n    INDEX 01 {at // 4500:02d}:{at // 75 % 60:02d}:{at % 75:02d}\n'
            data += audio_track(frames)
            at += frames
        (self.root / f'{name}.bin').write_bytes(data)
        (self.root / f'{name}.cue').write_text(sheet, encoding='ascii')
        return self.root / f'{name}.cue'

    def test_an_iso_is_the_game_of_its_folder(self):
        from retrorecomp.systems.scummvm import SCUMMVM
        folder = self.identify(self.folder('Game A', GAME))
        for name, prefix in (('root.iso', ''), ('sub.iso', 'GAMEA/')):
            image = self.iso(name, {prefix + relative: data for relative, data in CD_GAME.items()})
            for mode in (None, 'scummvm'):
                item = self.identify(image, mode)
                self.assertEqual((item.system, item.error, item.title), ('scummvm', '', 'Game A'), (name, mode))
                self.assertEqual((item.sha256, item.size), (folder.sha256, folder.size), name)
            self.assertIs(SCUMMVM.identify_path(image, '.iso', None), SCUMMVM)
            self.assertTrue(SCUMMVM.slow_to_identify(image))
        left = sx.unpack_game(self.root / 'sub.iso', self.root / 'out')
        self.assertEqual({p.name: p.read_bytes() for p in left.iterdir()}, CD_GAME)

    def test_the_audio_tracks_become_the_files_scummvm_plays(self):
        import wave
        from tests.test_psx_disc import SECTOR, audio_track
        sheet = self.cue('Game', CD_GAME)
        item = self.identify(sheet)
        self.assertEqual((item.system, item.error, item.title), ('scummvm', '', 'Game A'))
        left = sx.unpack_game(sheet, self.root / 'out')
        # ScummVM's track N is the CD's track N+1: the first audio track, CD track 2, is track1.
        self.assertEqual(sorted(p.name for p in left.iterdir()), sorted([*CD_GAME, 'track1.wav', 'track2.wav']))
        for name, frames in (('track1.wav', 30), ('track2.wav', 20)):
            with wave.open(str(left / name), 'rb') as sound:
                self.assertEqual((sound.getnchannels(), sound.getsampwidth(), sound.getframerate()), (2, 2, 44100))
                self.assertEqual(sound.readframes(sound.getnframes()), audio_track(frames))
            self.assertEqual((left / name).stat().st_size, 44 + frames * SECTOR)
        self.assertEqual(item.size, sum(p.stat().st_size for p in left.iterdir()))

    def test_a_track_the_disc_already_holds_as_a_file_is_not_written(self):
        sheet = self.cue('Game', {**CD_GAME, 'TRACK01.OGG': b'o' * 20})
        left = sx.unpack_game(sheet, self.root / 'out')
        self.assertEqual(sorted(p.name for p in left.iterdir() if p.name.lower().startswith('track')),
                         ['TRACK01.OGG', 'track2.wav'])

    def test_the_long_names_of_a_windows_cd_are_kept(self):
        files = {'GAME.DAT': b'g' * 10, 'A long file name.resource': b'r' * 3000, 'Speech files/line one.voc': b's' * 10}
        left = sx.unpack_game(self.iso('joliet.iso', files, joliet=True), self.root / 'out')
        self.assertEqual({p.relative_to(left).as_posix(): p.read_bytes() for p in left.rglob('*') if p.is_file()}, files)

    def test_a_directory_longer_than_one_reading_is_whole(self):
        files = {f'F{n:05d}.DAT': bytes((n & 0xff,)) for n in range(3500)}
        members, _audio = sx.scummvm_disc.listing(self.iso('many.iso', files))
        self.assertEqual(len(members), len(files))

    def test_a_disc_without_a_game_is_refused_with_the_reason(self):
        item = self.identify(self.iso('other.iso', {'SETUP.EXE': b'x' * 10, 'DATA.PAK': b'x' * 10}))
        self.assertTrue(item.unknown)
        self.assertIn('ScummVM recognises no adventure game on it', item.error)
        self.assertEqual(len(self.launches), 1)
        broken = self.root / 'noise.iso'
        broken.write_bytes(bytes(40 * 2048))
        item = self.identify(broken)
        self.assertIn('noise.iso cannot be read as a CD image (no ISO 9660 volume descriptor', item.error)
        sheet = self.root / 'lost.cue'
        sheet.write_text('FILE "lost.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n', encoding='ascii')
        self.assertIn('lost.cue cannot be read as a CD image (lost.bin is missing)', self.identify(sheet).error)
        self.assertEqual(len(self.launches), 1)
        self.assertEqual(list((Path(__file__).resolve().parents[1] / '.build' / 'scummvm-input').glob('tmp*')), [])

    def test_the_bin_of_a_sheet_says_which_file_to_convert(self):
        self.cue('Game', CD_GAME)
        item = self.identify(self.root / 'Game.bin')
        self.assertIn('Game.bin is a file of Game.cue: convert the sheet.', item.error)

    def test_the_discs_of_the_other_machines_stay_theirs(self):
        from unittest import mock
        from retrorecomp.systems.pc_engine_cd import PC_ENGINE_CD
        from retrorecomp.systems.psx import PLAYSTATION
        from retrorecomp.systems.scummvm import SCUMMVM
        image = self.iso('disc.iso', CD_GAME)
        for machine in (PLAYSTATION, PC_ENGINE_CD):
            with mock.patch.object(type(machine), 'identify_path', return_value=machine):
                self.assertIsNone(SCUMMVM.identify_path(image, '.iso', None))
                SCUMMVM.look_ahead(image, None)
        self.assertEqual(self.launches, [])

    def test_without_the_tools_a_disc_keeps_its_answer_and_the_scan_says_why(self):
        from unittest import mock
        from retrorecomp.systems.scummvm import SCUMMVM
        image = self.iso('disc.iso', CD_GAME)
        said = []
        with mock.patch.object(sx, '_detect_runtime', side_effect=scummvm_build.ScummvmToolsMissing('no tools')):
            self.assertIsNone(SCUMMVM.identify_path(image, '.iso', None))
            SCUMMVM.look_ahead(image, said.append)
        self.assertEqual(said, ['scummvm_tools_missing'])


class ReconvertSource(FakeDetection):
    def test_a_game_folder_and_a_zip_are_found_again(self):
        from retrorecomp.rom_sources import RomSources
        folder = self.folder('Game A', GAME)
        archive = self.zipped('game.zip', GAME)
        identity = sx.read_folder(folder).sha256
        sources = RomSources(self.root)
        self.assertEqual(sources.identify(folder, 'scummvm'), identity)
        self.assertEqual(sources.identify(archive, 'scummvm'), identity)
        (folder / 'VOICE.DAT').write_bytes(b'x' * 101)      # the files changed: no longer the same game
        self.assertNotEqual(sources.identify(folder, 'scummvm'), identity)
        self.assertEqual(sources.identify(folder, 'nes'), '')


class WindowNotes(FakeDetection):
    def expand(self, path):
        from types import SimpleNamespace
        from retrorecomp.gui_queue import QueueMixin
        window = SimpleNamespace(tr=lambda key, **values: (key, values))
        suspects = []
        files, logs = QueueMixin._expand_paths(window, [path], suspects=suspects)
        return files, logs, suspects

    def test_a_cartridge_inside_a_game_folder_is_said(self):
        place = self.folder('Mixed', {**GAME, 'extra/game.nes': 40000})
        files, logs, suspects = self.expand(place)
        self.assertEqual((files, suspects), ([place], []))
        self.assertEqual(logs, [('adventure_data_kept', {'folder': 'Mixed', 'names': 'game.nes'})])

    def test_an_unrecognised_folder_with_files_of_other_machines_is_reported(self):
        place = self.folder('Unknown', {'ADV.EXE': 10, 'DISK1.DSK': 500, 'DATA.BIN': 100})
        files, logs, suspects = self.expand(place)
        self.assertEqual(sorted(f.name for f in files), ['DATA.BIN', 'DISK1.DSK'])
        self.assertEqual([(note, name, sorted(r.name for r in roms)) for note, name, roms in suspects],
                         [('adventure_not_recognised', 'Unknown', ['DATA.BIN', 'DISK1.DSK'])])

    def test_a_folder_of_roms_only_is_never_suspect(self):
        _files, _logs, suspects = self.expand(self.folder('Roms', {'a.nes': 40000, 'b.bin': 100, 'cover.png': 5}))
        self.assertEqual(suspects, [])

    def test_7z_and_rar_are_said_to_be_unopened(self):
        for name in ('Game.7z', 'Game.rar'):
            place = self.root / name
            place.write_bytes(b'x')
            _files, logs, _suspects = self.expand(place)
            self.assertEqual(logs, [('archive_unopened', {'name': name})])

    def test_only_a_zip_that_may_hold_a_game_is_read_off_the_window(self):
        from retrorecomp.systems.scummvm import SCUMMVM
        self.assertTrue(SCUMMVM.slow_to_identify(self.zipped('game.zip', GAME)))
        self.assertFalse(SCUMMVM.slow_to_identify(self.zipped('cart.zip', {'game.nes': 40000, 'a.txt': 1})))
        self.assertFalse(SCUMMVM.slow_to_identify(self.folder('Folder', GAME)))

    def test_the_sentences_are_in_every_language(self):
        from retrorecomp.i18n import LANGUAGES, STRINGS, catalog
        for name in ('adventure_data_kept', 'adventure_not_recognised', 'archive_unopened'):
            self.assertIn(name, STRINGS)
            self.assertTrue(all(catalog(code)['ui'].get(name) for code in LANGUAGES[2:]), name)


class CustomSettings(unittest.TestCase):
    """Patch 0005 (docs/HOST_KIT.md D36): the name check is the host kit's own function, cut from its source at build time."""

    def setUp(self):
        self.patch = (scummvm_build.PATCH_DIRECTORY / '0005-retrorecomp-game-profiles.patch').read_text(encoding='utf-8')

    def test_the_name_check_is_cut_from_the_kit_and_not_copied(self):
        excerpt = scummvm_build.kit_excerpt().decode('utf-8')
        source = (Path(__file__).resolve().parents[1] / scummvm_build.KIT_EXCERPT_SOURCE).read_text(encoding='utf-8')
        body = excerpt.split('\n', 1)[1]
        self.assertTrue(body.startswith('bool rrhk_profile_name_ok(const wchar_t *name) {'))
        self.assertIn(body, source)
        self.assertTrue(body.endswith('\n}\n'))
        self.assertNotIn('bool rrhk_profile_name_ok(', self.patch)
        self.assertIn('#include "kit/rr_profile_name.inc"', self.patch)

    def test_the_kit_excerpt_is_written_into_the_tree_and_counts_in_the_runtime_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            scummvm_build.copy_kit(tree)
            self.assertEqual((tree / scummvm_build.KIT_EXCERPT_TARGET).read_bytes(), scummvm_build.kit_excerpt())
        from unittest import mock
        before = scummvm_build.kit_digest()
        with mock.patch.object(scummvm_build, 'kit_excerpt', return_value=b'other'):
            self.assertNotEqual(scummvm_build.kit_digest(), before)

    def test_it_answers_the_kits_vectors(self):
        import shutil
        import subprocess
        from retrorecomp.toolchain import tools_directory
        compiler = tools_directory() / 'llvm-mingw' / 'bin' / 'clang.exe' if os.name == 'nt' else shutil.which('cc')
        if not compiler or not Path(compiler).is_file():
            self.skipTest('no C compiler of the converter here')
        checks = (Path(__file__).resolve().parents[1] / 'tools/hostkit_profiles/checks.c').read_text(encoding='utf-8')
        lists = {}
        for kind in ('refused', 'accepted'):
            start = checks.index(f'static const wchar_t *const {kind}[] = {{')
            lists[kind] = checks[start:checks.index('};', start) + 2]
        program = ('#include <stdbool.h>\n#include <stdio.h>\n#include <wchar.h>\n#include <wctype.h>\n'
                   + scummvm_build.kit_excerpt().decode('utf-8') + lists['refused'] + '\n' + lists['accepted'] +
                   '\nint main(void) {\n  int wrong = 0;\n'
                   '  for (size_t i = 0; i < sizeof refused / sizeof *refused; ++i) wrong += rrhk_profile_name_ok(refused[i]);\n'
                   '  for (size_t i = 0; i < sizeof accepted / sizeof *accepted; ++i) wrong += !rrhk_profile_name_ok(accepted[i]);\n'
                   '  printf("%d %d %d", wrong, (int)(sizeof refused / sizeof *refused), (int)(sizeof accepted / sizeof *accepted));\n'
                   '  return 0;\n}\n')
        with tempfile.TemporaryDirectory() as tmp:
            source, binary = Path(tmp) / 'names.c', Path(tmp) / ('names.exe' if os.name == 'nt' else 'names')
            source.write_text(program, encoding='utf-8')
            built = subprocess.run([str(compiler), '-std=c11', *(['-static'] if os.name == 'nt' else []), '-o', str(binary), str(source)],
                                   capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            wrong, refused, accepted = map(int, subprocess.run([str(binary)], capture_output=True, text=True).stdout.split())
        self.assertEqual(wrong, 0)
        self.assertGreater(refused, 25)
        self.assertGreater(accepted, 8)

    def test_the_patch_keeps_the_base_file_out_of_a_profile_run(self):
        added = '\n'.join(line[1:] for line in self.patch.splitlines() if line.startswith('+'))
        self.assertIn('i < ARRAYSIZE(kSharedKeys) && !profile', added)                     # no sync back to Retro-Recomp.ini
        self.assertIn('g_profile != RRPROFILE_ACTIVE && !getenv("RR_TEST_SKIP_SYNC_IN")', added)      # nor in from it
        self.assertIn('packedProfileApply();', added)
        self.assertIn('packedProfileCapture();', added)
        self.assertIn('restoreGameIni(config);', added)
        for word in ('Custom settings', 'Custom settings not found: default settings', 'Config unavailable'):
            self.assertIn(f'"{word}"', added)


class SettingsSwitchInGame(unittest.TestCase):
    """Patch 0005 (docs/HOST_KIT.md D36, amended 3 December 2026): the profile's header `enabled`, the lookup by the executable's own
    name, the switch and the first copy. rr-profile.c is taken out of the patch, built with the kit's two excerpts and driven by a
    small program (no ScummVM, no ROM): the vectors are the kit's own (tools/hostkit_profiles/checks.c, copy vectors 1 to 4)."""

    DRIVER = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "rr-profile.h"
int main(int argc, char **argv) {
    /* argv[1]: datas folder; then actions: resolve, on <base file>, off, quiet-on <base file> */
    int state = rrProfileResolve(argv[1]);
    for (int i = 2; i < argc; ++i) {
        if (!strcmp(argv[i], "resolve")) printf("resolve %d offered %d\n", rrProfileState(), rrProfileOffered());
        else if (!strcmp(argv[i], "on")) printf("on %d state %d\n", rrProfileSwitch(1, argv[++i]), rrProfileState());
        else if (!strcmp(argv[i], "off")) printf("off %d state %d\n", rrProfileSwitch(0, NULL), rrProfileState());
    }
    printf("first %d\n", state);
    return 0;
}
"""

    CRLF = (b"; kept comment\r\n[Interface]\r\nlanguage=de\r\nstart_help=1\r\n\r\n[Prof.Gamepad.Player1]\r\ndevice=auto\r\n"
            b"name=Pad\r\n; this section goes whole\r\n\r\n[Prof.Options]\r\naudio_device=Base speakers\r\naudio_volume=70\r\n"
            b"[Mice]\r\nleft=1\r\n[Prof.Keyboard.Player1]\r\n  Fire = 4\r\n[NeoGeo.Runtime]\r\naes=1\r\nenhanced=0\r\n")
    LF = b"[Wheel.0300]\nsteer=1\n[Prof.Video]\nfilter=2\n[FallbackRecording]\non=1\n[LightGun]\nborder=1\n"
    UTF16 = '\ufeff[Interface]\r\nlanguage=fr\r\nstart_help=0\r\n[Prof.Options]\r\naudio_device=Casque \u00e9\r\n'.encode('utf-16-le')

    @classmethod
    def setUpClass(cls):
        import shutil
        import subprocess
        from retrorecomp.toolchain import tools_directory
        cls.work = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.work, True)
        compiler = tools_directory() / 'llvm-mingw' / 'bin' / 'clang.exe' if os.name == 'nt' else shutil.which('cc')
        if not compiler or not Path(compiler).is_file():
            raise unittest.SkipTest('no C compiler of the converter here')
        patch = (scummvm_build.PATCH_DIRECTORY / '0005-retrorecomp-game-profiles.patch').read_text(encoding='utf-8')
        sources = cls.work / 'src'
        (sources / 'kit').mkdir(parents=True)
        for name in ('rr-profile.c', 'rr-profile.h'):
            (sources / name).write_text(cls.new_file(patch, 'backends/fs/packed/' + name), encoding='utf-8', newline='\n')
        (sources / 'kit' / 'rr_profile_name.inc').write_bytes(scummvm_build.kit_excerpt())
        (sources / 'kit' / 'rr_profile_copy.inc').write_bytes(scummvm_build.kit_copy_excerpt())
        (sources / 'driver.c').write_text(cls.DRIVER, encoding='utf-8')
        cls.game = cls.work / 'game' / ('Test Game.exe' if os.name == 'nt' else 'Test Game')
        cls.game.parent.mkdir()
        built = subprocess.run([str(compiler), '-std=c11', '-Wall', '-Wno-unused-function', *(['-static'] if os.name == 'nt' else []),
                                '-o', str(cls.game), str(sources / 'driver.c'), str(sources / 'rr-profile.c')],
                               capture_output=True, text=True)
        if built.returncode:
            raise AssertionError(built.stderr)
        cls.datas = cls.game.parent / 'datas'

    @staticmethod
    def new_file(patch: str, name: str) -> str:
        """The text of a file the patch creates."""
        start = patch.index(f'+++ b/{name}\n')
        start = patch.index('\n@@', start) + 1
        start = patch.index('\n', start) + 1
        end = patch.find('\ndiff --git', start)
        block = patch[start:end if end >= 0 else len(patch)]
        return '\n'.join(line[1:] for line in block.split('\n') if line.startswith('+')) + '\n'

    def setUp(self):
        import shutil
        shutil.rmtree(self.datas, ignore_errors=True)
        (self.datas / 'profiles').mkdir(parents=True)
        self.own = self.datas / 'profiles' / 'Test Game.ini'
        self.base = self.datas / 'Retro-Recomp.ini'

    def run_driver(self, *actions, variable=None, shared=None, session=False) -> list:
        import subprocess
        env = {key: value for key, value in os.environ.items()
               if key not in ('RETRO_RECOMP_SETTINGS', 'RETRO_RECOMP_SETTINGS_SHARED', 'RETRORECOMP_NETPLAY_PIPE')}
        if variable is not None:
            env['RETRO_RECOMP_SETTINGS'] = variable
        if shared is not None:
            env['RETRO_RECOMP_SETTINGS_SHARED'] = shared
        if session:
            env['RETRORECOMP_NETPLAY_PIPE'] = 'pipe'
        result = subprocess.run([str(self.game), str(self.datas), *map(str, actions)], capture_output=True, text=True, env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.splitlines()

    def state(self, **kwargs) -> int:
        return int(self.run_driver(**kwargs)[-1].split()[1])

    # -- the lookup by the executable's own name, the header and the variable ------------------------------------------------

    def test_a_game_with_no_profile_uses_the_base_file_and_offers_the_row(self):
        self.assertEqual(self.run_driver('resolve'), ['resolve 0 offered 1', 'first 0'])

    def test_its_own_profile_is_used_only_when_the_header_says_enabled_1(self):
        for text, wanted in ((b'[Retro-Recomp.Profile]\nschema=1\nenabled=1\n[Adventure]\nmute=true\n', 1),
                             (b'[Retro-Recomp.Profile]\r\nenabled=0\r\n', 0),
                             (b'[Retro-Recomp.Profile]\nschema=1\n', 0),
                             (b'[Adventure]\nenabled=1\n', 0),
                             (b'[retro-recomp.PROFILE]\nENABLED = 1 \n', 1),
                             (b'\xef\xbb\xbf[Retro-Recomp.Profile]\nenabled=1\n', 1),
                             ('\ufeff[Retro-Recomp.Profile]\r\nenabled=1\r\n'.encode('utf-16-le'), 1),
                             (b'[Retro-Recomp.Profile]\nenabled=2\n', 0),
                             (b'[Retro-Recomp.Profile]\nenabled=\n', 0)):
            self.own.write_bytes(text)
            self.assertEqual(self.state(), wanted, text)

    def test_the_launch_that_asks_for_the_console_settings_ignores_the_profile(self):
        self.own.write_bytes(b'[Retro-Recomp.Profile]\nenabled=1\n')
        self.assertEqual(self.state(shared='1'), 0)
        self.assertEqual(self.state(shared=''), 1)

    def test_the_variable_wins_over_the_header_and_keeps_its_old_answers(self):
        (self.datas / 'profiles' / 'Other.ini').write_bytes(b'[Retro-Recomp.Profile]\nenabled=0\n')
        self.assertEqual(self.state(variable='Other.ini'), 1)             # on, whatever its header says (D36 unchanged)
        self.assertEqual(self.state(variable='Nope.ini'), 2)              # not found
        for refused in ('CON.ini', '..\\x', 'a/b', 'C:x'):
            self.assertEqual(self.state(variable=refused), 3, refused)

    def test_a_session_reads_no_profile_and_offers_no_row(self):
        self.own.write_bytes(b'[Retro-Recomp.Profile]\nenabled=1\n')
        self.assertEqual(self.run_driver('resolve', session=True), ['resolve 0 offered 0', 'first 0'])
        self.assertEqual(self.state(session=True, variable='Test Game.ini'), 4)

    # -- the switch ----------------------------------------------------------------------------------------------------------

    def expected_copy(self, base: bytes) -> bytes:
        from retrorecomp import game_profiles
        text, encoding = game_profiles._decode(base)
        newline = '\r\n' if '\r\n' in text or (not text and os.name == 'nt') else '\n'
        header = newline.join(('[Retro-Recomp.Profile]', 'schema=1', 'enabled=1', 'created_by=game', '')) + newline
        return (header + game_profiles.strip_base_only(text)).encode(encoding)

    def test_switched_on_it_makes_the_converters_copy_of_the_base_file_and_uses_it(self):
        for number, base in enumerate((self.CRLF, self.LF, b'', self.UTF16)):
            self.own.unlink(missing_ok=True)
            self.base.write_bytes(base)
            self.assertEqual(self.run_driver('on', self.base, 'resolve')[:2], ['on 1 state 1', 'resolve 1 offered 1'], number)
            self.assertEqual(self.own.read_bytes(), self.expected_copy(base), number)
            self.assertEqual(self.state(), 1)                              # a start without a variable now uses it
            self.assertFalse((self.datas / 'profiles' / 'Test Game.ini.tmp').exists())

    def test_the_profile_is_made_where_there_was_no_datas_folder(self):
        import shutil
        shutil.rmtree(self.datas)
        self.assertEqual(self.run_driver('on', self.base)[0], 'on 1 state 1')
        self.assertEqual(self.own.read_bytes(), self.expected_copy(b''))

    def test_switched_off_only_the_header_line_changes_and_the_profile_stays(self):
        for body in (self.CRLF, self.LF, self.UTF16):
            self.base.write_bytes(body)
            self.own.unlink(missing_ok=True)
            self.run_driver('on', self.base)
            made = self.own.read_bytes()
            self.assertEqual(self.run_driver('off', 'resolve')[:2], ['off 1 state 0', 'resolve 0 offered 1'])
            left = self.own.read_bytes()
            if body == self.UTF16:
                self.assertTrue(left.startswith(b'\xff\xfe'))
                self.assertEqual(left.decode('utf-16'), made.decode('utf-16').replace('enabled=1', 'enabled=0'))
            else:
                self.assertEqual(left, made.replace(b'enabled=1', b'enabled=0'))
            self.assertEqual(self.state(), 0)
            self.assertEqual(self.run_driver('on', self.base)[0], 'on 1 state 1')      # used as it was left
            self.assertEqual(self.own.read_bytes(), made)

    def test_a_header_without_the_key_or_the_section_gets_it(self):
        self.own.write_bytes(b'[Retro-Recomp.Profile]\r\nschema=1\r\n[Adventure]\r\nmute=true\r\n')
        self.run_driver('on', self.base)
        self.assertEqual(self.own.read_bytes(), b'[Retro-Recomp.Profile]\r\nenabled=1\r\nschema=1\r\n[Adventure]\r\nmute=true\r\n')
        self.own.write_bytes(b'[Adventure]\nmute=true\n')
        self.run_driver('on', self.base)
        self.assertEqual(self.own.read_bytes(), b'[Retro-Recomp.Profile]\nenabled=1\n[Adventure]\nmute=true\n')
        self.own.write_bytes(b'[Retro-Recomp.Profile]')                              # no line end at the end of the file
        self.run_driver('on', self.base)
        self.assertEqual(self.own.read_bytes(), b'[Retro-Recomp.Profile]\nenabled=1\n')

    def test_the_switch_turns_the_profile_the_variable_names(self):
        named = self.datas / 'profiles' / 'Other.ini'
        named.write_bytes(b'[Retro-Recomp.Profile]\nenabled=1\n[Adventure]\nmute=true\n')
        self.assertEqual(self.run_driver('off', variable='Other.ini')[0], 'off 1 state 0')
        self.assertEqual(named.read_bytes(), b'[Retro-Recomp.Profile]\nenabled=0\n[Adventure]\nmute=true\n')
        self.assertFalse(self.own.exists())
        self.assertEqual(self.run_driver('on', self.base, variable='Other.ini')[0], 'on 1 state 1')
        self.assertIn(b'enabled=1', named.read_bytes())
        self.assertFalse(self.own.exists())

    def test_nothing_changes_in_a_session_or_when_the_folder_cannot_be_made(self):
        self.assertEqual(self.run_driver('on', self.base, session=True)[0], 'on 0 state 0')
        self.assertFalse(self.own.exists())
        import shutil
        shutil.rmtree(self.datas / 'profiles')
        (self.datas / 'profiles').write_bytes(b'a file where the folder should be')
        self.assertEqual(self.run_driver('on', self.base)[0], 'on 0 state 0')
        self.assertEqual(self.state(), 0)

    def test_the_patch_applies_the_switch_at_once_and_closes_the_page(self):
        patch = (scummvm_build.PATCH_DIRECTORY / '0005-retrorecomp-game-profiles.patch').read_text(encoding='utf-8')
        row = (scummvm_build.PATCH_DIRECTORY / '0008-retrorecomp-settings-switch-row.patch').read_text(encoding='utf-8')
        for word in ('bool packedProfileSwitch(bool on)', 'void packedApplySettings()', 'rrProfileSwitch(1, g_commonIni.c_str())',
                     'packedProfileCapture();            // what was changed since the switch is in the profile'):
            self.assertIn(word, patch)
        for word in ('"RetroRecompOptions.Profile"', '"Settings:"', '"R\\xC3\\xA9glages :"', '"This game now keeps its own settings"',
                     'packedProfileSwitch(on)', 'dialog->close();'):
            self.assertIn(word, row)

    def test_the_first_copy_of_a_profile_is_cut_from_the_kit_and_not_copied(self):
        patch = (scummvm_build.PATCH_DIRECTORY / '0005-retrorecomp-game-profiles.patch').read_text(encoding='utf-8')
        source = (Path(__file__).resolve().parents[1] / scummvm_build.KIT_COPY_SOURCE).read_text(encoding='utf-8')
        body = scummvm_build.kit_copy_excerpt().decode('utf-8').split('\n', 1)[1]
        self.assertTrue(body.startswith('static unsigned unit_lower('))
        self.assertTrue(body.rstrip('\n') in source)
        self.assertIn('static unsigned char *profile_bytes(', body)
        self.assertNotIn('static unsigned char *profile_bytes(', patch)
        self.assertIn('#include "kit/rr_profile_copy.inc"', patch)
        with tempfile.TemporaryDirectory() as tmp:
            scummvm_build.copy_kit(Path(tmp))
            self.assertEqual((Path(tmp) / scummvm_build.KIT_COPY_TARGET).read_bytes(), scummvm_build.kit_copy_excerpt())
        from unittest import mock
        before = scummvm_build.kit_digest()
        with mock.patch.object(scummvm_build, 'kit_copy_excerpt', return_value=b'other'):
            self.assertNotEqual(scummvm_build.kit_digest(), before)


class LibmadSecurityPatches(unittest.TestCase):
    """Debian's two libmad security fixes (CVE-2017-8372, -8373, -8374), carried in native/scummvm/libmad and pinned by hash: they
    apply to the pinned tarball, leave it untouched, and the patched decoder gives authored MP3 frames the same samples as before."""

    def test_the_carried_patches_are_the_pinned_ones(self):
        import hashlib
        self.assertEqual(sorted(p.name for p in scummvm_build.LIBMAD_PATCH_DIRECTORY.iterdir()),
                         sorted(name for name, _, _ in scummvm_build.LIBMAD_PATCHES))
        for name, size, digest in scummvm_build.LIBMAD_PATCHES:
            data = (scummvm_build.LIBMAD_PATCH_DIRECTORY / name).read_bytes()
            self.assertEqual((len(data), hashlib.sha256(data).hexdigest()), (size, digest), name)
        self.assertEqual(scummvm_build.codec_identity()['libmad_patches'], [d for _, _, d in scummvm_build.LIBMAD_PATCHES])

    def test_the_applier_is_exact_and_refuses_what_does_not_match(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / 'a.c').write_bytes(b'one\ntwo\nthree\nfour\n')
            diff = b'--- x.orig/a.c\n+++ x/a.c\n@@ -2,2 +2,3 @@\n two\n-three\n+3\n+3b\n four\n'
            self.assertEqual(scummvm_build.apply_unified_diff(folder, diff), ['a.c'])
            self.assertEqual((folder / 'a.c').read_bytes(), b'one\ntwo\n3\n3b\nfour\n')
            with self.assertRaises(scummvm_build.ScummvmBuildError):
                scummvm_build.apply_unified_diff(folder, diff)          # 'three' is gone: no fuzz

    @staticmethod
    def _frames() -> bytes:
        """MPEG-1 frames written here, mono, 48 kHz: first a Layer III frame asking for 100 bytes of a reservoir the stream does not
        have yet (an error both builds must report the same way), then four Layer I frames with sound (8 sub-bands at 4 bits, varied
        samples and scale factors), one Layer II and two Layer III frames of silence."""
        def bits(fields):
            value, count = 0, 0
            for width, field in fields:
                value, count = (value << width) | field, count + width
            return value.to_bytes((count + 7) // 8, 'big') if count % 8 == 0 else (value << (8 - count % 8)).to_bytes((count + 7) // 8, 'big')

        layer3 = bits([(12, 0xFFF), (1, 1), (2, 1), (1, 1), (4, 9), (2, 1), (1, 0), (1, 0), (2, 3), (2, 0), (1, 0), (1, 0), (2, 0)])
        out = (layer3 + bits([(9, 100), (7, 0)])).ljust(384, b'\0')                     # 144 * 128000 / 48000 bytes
        seed = 12345
        for frame in range(4):
            fields = [(12, 0xFFF), (1, 1), (2, 3), (1, 1), (4, 4), (2, 1), (1, 0), (1, 0), (2, 3), (2, 0), (1, 0), (1, 0), (2, 0)]
            fields += [(4, 3 if sb < 8 else 0) for sb in range(32)]
            fields += [(6, 8 + 3 * sb + frame) for sb in range(8)]
            for _ in range(12):
                for _ in range(8):
                    seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
                    fields.append((4, (seed >> 16) % 15))
            out += bits(fields).ljust(128, b'\0')                                       # 12 * 128000 / 48000 * 4 bytes
        layer2 = bits([(12, 0xFFF), (1, 1), (2, 2), (1, 1), (4, 8), (2, 1), (1, 0), (1, 0), (2, 3), (2, 0), (1, 0), (1, 0), (2, 0)])
        out += layer2.ljust(384, b'\0')
        out += layer3.ljust(384, b'\0') * 2
        return out + b'\0' * 8                                                           # MAD_BUFFER_GUARD

    PROGRAM = r"""#include <stdio.h>
#include "mad.h"
int main(int argc, char **argv) {
  static unsigned char data[65536];
  FILE *in = fopen(argv[1], "rb");
  size_t size = fread(data, 1, sizeof data, in);
  fclose(in);
  struct mad_stream stream; struct mad_frame frame; struct mad_synth synth;
  mad_stream_init(&stream); mad_frame_init(&frame); mad_synth_init(&synth);
  mad_stream_buffer(&stream, data, size);
  unsigned long long hash = 1469598103934665603ULL;
  int frames = 0, nonzero = 0;
  for (int k = 0; k < 64; k++) {
    if (mad_frame_decode(&frame, &stream)) {
      printf("E%04x ", stream.error);
      if (!MAD_RECOVERABLE(stream.error)) break;
      continue;
    }
    frames++;
    mad_synth_frame(&synth, &frame);
    for (int c = 0; c < synth.pcm.channels; c++)
      for (int i = 0; i < synth.pcm.length; i++) {
        long v = synth.pcm.samples[c][i];
        nonzero += v != 0;
        hash = (hash ^ (unsigned long long)v) * 1099511628211ULL;
      }
  }
  printf("| %d %d %016llx\n", frames, nonzero, hash);
  return 0;
}
"""

    def _decode(self, compiler, source: Path, work: Path, stream: Path) -> str:
        import platform
        import subprocess
        work.mkdir()
        (work / 'mad.h').write_text(scummvm_build._rewrite_mad_header((source / 'mad.h').read_text(encoding='utf-8')), encoding='utf-8')
        (work / 'config.h').write_text(scummvm_build._MAD_CONFIG, encoding='utf-8')
        (work / 'main.c').write_text(self.PROGRAM, encoding='utf-8')
        fpm = '-DFPM_64BIT' if platform.machine().lower() in ('amd64', 'x86_64', 'arm64', 'aarch64') else '-DFPM_DEFAULT'
        binary = work / ('decode.exe' if os.name == 'nt' else 'decode')
        built = subprocess.run([str(compiler), '-O2', '-DHAVE_CONFIG_H', '-DNDEBUG', fpm, '-w', *(['-static'] if os.name == 'nt' else []),
                                '-I', str(work), '-I', str(source), '-o', str(binary), str(work / 'main.c'),
                                *(str(source / (name + '.c')) for name in scummvm_build._MAD_SOURCES)], capture_output=True, text=True)
        self.assertEqual(built.returncode, 0, built.stderr[-2000:])
        return subprocess.run([str(binary), str(stream)], capture_output=True, text=True, check=True).stdout.strip()

    def test_the_patched_decoder_gives_the_same_samples(self):
        import shutil
        from retrorecomp.toolchain import tools_directory
        compiler = tools_directory() / 'llvm-mingw' / 'bin' / 'clang.exe' if os.name == 'nt' else shutil.which('cc')
        if not compiler or not Path(compiler).is_file():
            self.skipTest('no C compiler of the converter here')
        source = scummvm_build.deps_directory() / scummvm_build.LIBMAD_FOLDER
        try:
            pinned = (source / '.retrorecomp-sha256').read_text(encoding='utf-8').strip() == scummvm_build.LIBMAD_SHA256
        except OSError:
            pinned = False
        if not pinned:
            self.skipTest('the pinned libmad tarball is not unpacked in .deps')
        before = {name: (source / name).read_bytes() for name in ('bit.c', 'frame.c', 'layer12.c', 'layer3.c')}
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            stream = tmp / 'frames.mp3'
            stream.write_bytes(self._frames())
            patched = scummvm_build.patched_libmad(source, tmp / 'patched')
            self.assertNotEqual((patched / 'layer3.c').read_bytes(), before['layer3.c'])
            original = self._decode(compiler, source, tmp / 'plain', stream)
            fixed = self._decode(compiler, patched, tmp / 'fixed', stream)
        self.assertEqual({name: (source / name).read_bytes() for name in before}, before)       # the tarball's files are untouched
        self.assertEqual(fixed, original)
        frames, nonzero = map(int, original.split('|')[1].split()[:2])
        self.assertEqual(frames, 7)                                    # 4 Layer I, 1 Layer II, 2 Layer III; the last one is refused
        self.assertGreater(nonzero, 1000)
        self.assertIn('E0235', original)                               # MAD_ERROR_BADDATAPTR for the missing reservoir


class ScreenEffectRow(unittest.TestCase):
    """Patch 0006: the screen effect row of the Retro-Recomp page, the same list and the same code as Ctrl+F3 (checked headless with
    a real runtime, 28 November 2026; here, the text of the patch)."""

    def setUp(self):
        patch = (scummvm_build.PATCH_DIRECTORY / '0006-retrorecomp-screen-effect-row.patch').read_text(encoding='utf-8')
        self.added = '\n'.join(line[1:] for line in patch.splitlines() if line.startswith('+'))

    def test_the_row_and_ctrl_f3_use_one_list_and_one_way_to_apply(self):
        self.assertIn('_lookPopUp->appendEntry(pick(kPictureEffects[i].name), i);', self.added)
        self.assertEqual(self.added.count('applyEffect(look);'), 1)                      # the row, on OK
        self.assertEqual(self.added.count('applyEffect(index);'), 1)                     # Ctrl+F3
        self.assertIn('g_openPage->showEffect(index);', self.added)                      # an open page follows the key

    def test_the_crt_style_is_greyed_without_a_crt_effect(self):
        self.assertIn('kPictureEffects[look].crt != 0', self.added)
        self.assertIn('_crtStylePopUp->setEnabled(crt);', self.added)

    def test_the_new_label_exists_in_the_five_languages_and_the_stretch_modes_are_translated(self):
        for label in ('Screen effect:', "Effet d'écran :", 'Bildeffekt:', 'Efecto visual:', 'Effetto video:'):
            self.assertIn(f'"{label}"', self.added)
        self.assertIn('_(modes->description)', self.added)


class CrtLight(unittest.TestCase):
    """Patch 0007: the kit's fourth CRT style, Light (number 3), accepted wherever the patches checked three styles."""

    def test_the_light_style_is_offered_kept_and_named_as_the_kit_does(self):
        import json
        import re
        from retrorecomp.paths import ASSETS
        patch = (scummvm_build.PATCH_DIRECTORY / '0007-retrorecomp-crt-light.patch').read_text(encoding='utf-8')
        added = '\n'.join(line[1:] for line in patch.splitlines() if line.startswith('+'))
        self.assertEqual(added.count('< 4'), 3)                        # read from the settings, set, saved by the page
        self.assertIn('_crtStylePopUp->appendEntry(text(kStyleLight), 3);', added)
        styles = int(re.search(r'RRCRT_STYLES = (\d+)', added).group(1))
        kit = (ASSETS / 'native' / 'scanlines.h').read_text(encoding='utf-8')
        self.assertEqual(styles, int(re.search(r'#define RR_CRT_STYLES (\d+)', kit).group(1)))
        for language, text in (('fr', 'L\\xC3\\xA9" "ger'), ('de', 'Leicht'), ('es', 'Ligero'), ('it', 'Leggero')):
            catalogue = json.loads((ASSETS / 'assets' / 'locales' / f'{language}.json').read_text(encoding='utf-8'))
            self.assertIn(f'"{text}"', added)
            self.assertEqual(catalogue['runtime']['Light'], text if language != 'fr' else 'L\u00e9ger')


class F3Looks(unittest.TestCase):
    """Patch 0009: the kit's F3 order (G8 and G9): the effects, the light scanlines drawn by the kit, Ctrl+F3 walking the kit's looks."""

    def setUp(self):
        patch = (scummvm_build.PATCH_DIRECTORY / '0009-retrorecomp-f3-looks.patch').read_text(encoding='utf-8')
        self.added = '\n'.join(line[1:] for line in patch.splitlines() if line.startswith('+'))

    def test_the_effects_are_in_the_kits_order(self):
        import re
        scalers = re.findall(r'^\t\{"(\w+)",\s+\{"([^"]+)"', self.added, re.M)
        self.assertEqual(scalers, [('normal', 'Sharp pixels'), ('advmame', 'Scale2x'), ('hq', 'HQ2x'), ('normal', 'Light scanlines'),
                                   ('normal', 'Strong scanlines'), ('normal', 'CRT flat'), ('normal', 'CRT curved')])

    def test_ctrl_f3_walks_the_kits_looks(self):
        import re
        from retrorecomp.paths import ASSETS
        menu = (ASSETS / 'native' / 'retro_menu.h').read_text(encoding='utf-8')
        kit = re.findall(r'\{(\d), (-?\d)\}', menu[menu.index('looks[RR_MENU_LOOKS][2]'):menu.index('return looks')])
        effects = {'kEffectSharp': '0', 'kEffectScale2x': '2', 'kEffectHq2x': '1', 'kEffectLightScanlines': '7',
                   'kEffectStrongScanlines': '3', 'kEffectCrtFlat': '4', 'kEffectCrtCurved': '5'}   # the kit's filter numbers
        table = self.added[self.added.index('kLooks[] = {'):]
        table = table[:table.index('};')]
        for later in sorted(scummvm_build.PATCH_DIRECTORY.glob('*.patch')):     # a later patch's lines of the table (0010)
            if later.name[:4] <= '0009':
                continue
            lines = later.read_text(encoding='utf-8').splitlines()
            removed = [line[1:] for line in lines if line.startswith('-\t{kEffect')]
            added = [line[1:] for line in lines if line.startswith('+\t{kEffect')]
            for old, new in zip(removed, added):
                table = table.replace(old, new)
        looks = [(effects[e], s) for e, s in re.findall(r'\{(kEffect\w+), (-?\d)\}', table)]
        self.assertEqual(looks, [look for look in kit if look[0] != '6'])         # the same looks, without the LCD
        self.assertIn('rr_scanlines_draw_at(renderer, &g_scanlines, dst, rows, light ? RR_SCANLINES_LIGHT : RR_SCANLINES_STRONG);', self.added)
        self.assertIn('rrCrtScanlines(_renderer, &viewport, _videoMode.screenHeight, packedScanlinesLight());', self.added)
        self.assertIn('rememberKey("rr_scanlines_light", effect.scanlines == 2 ? "true" : "false");', self.added)
        self.assertIn('rememberKey("rr_crt_style", Common::String::format("%d", next));', self.added)
        # shared through datas/Retro-Recomp.ini and custom settings like the other keys, read again when the settings switch
        self.assertIn('"rr_scanlines", "rr_scanlines_light", "rr_crt", "rr_crt_style"};', self.added)
        self.assertIn('g_scanlines = g_scanlinesLight = -1;', self.added)
        # leaving « This game »: a shared key in neither the shared file nor the game's own lines goes back to ScummVM's default
        # (the review of 6 December 2026: a light-scanlines choice made in a profile no longer leaks into the shared settings)
        self.assertIn('restored.push_back(key);', self.added)
        self.assertIn('ConfMan.removeKey(kSharedKeys[i], Common::ConfigManager::kApplicationDomain);', self.added)


class PatchLineEndings(unittest.TestCase):
    """The series is applied with `git apply` to ScummVM's own sources, whose files hold LF only (on Linux as they are cloned, on
    Windows after git's conversion of a CRLF checkout). A patch written from a Windows checkout kept CR in some context lines
    (0004, backends/module.mk) and git refused it on Linux: 1.10.0 to 1.12.1 could not build an adventure there. The files are read
    as bytes: reading as text turns CRLF into LF and hides the fault."""

    def folders(self):
        folders = [scummvm_build.PATCH_DIRECTORY]
        libmad = getattr(scummvm_build, 'LIBMAD_PATCH_DIRECTORY', None)
        return folders + ([libmad] if libmad and libmad.is_dir() else [])

    def test_no_patch_holds_a_carriage_return(self):
        checked = 0
        for folder in self.folders():
            for path in sorted(p for p in folder.iterdir() if p.suffix in ('.patch', '.diff')):
                self.assertNotIn(b'\r', path.read_bytes(), path.name + ' holds a CR (a file it creates would be CRLF, a context line would not match)')
                checked += 1
        self.assertGreaterEqual(checked, 7)

    def test_no_file_the_series_touches_holds_a_carriage_return_upstream(self):
        import re
        import subprocess
        tree = scummvm_build.scummvm_checkout()
        if not (tree / '.git').exists():
            self.skipTest('no ScummVM checkout in .deps')
        names = set()
        for path in scummvm_build.PATCH_DIRECTORY.glob('*.patch'):
            names.update(re.findall(r'^diff --git a/(\S+) b/', path.read_text(encoding='utf-8'), re.M))
        self.assertGreater(len(names), 20)
        for name in sorted(names):
            blob = subprocess.run(['git', '-C', str(tree), 'show', f'{scummvm_build.SCUMMVM_REV}:{name}'], capture_output=True)
            if blob.returncode == 0:           # a file the series creates has no blob
                self.assertNotIn(b'\r', blob.stdout, name + ' holds CR upstream: its patches may need them')


class StyleOrder(unittest.TestCase):
    """Patch 0010 (Arthur, 7 December 2026): the page's CRT style list, and Ctrl+F3's looks, in the order the kit's F3 and « CRT
    style » row walk the styles: Light, Soft, Sharp, Arcade, read from the kit's looks table; the tags stay the stored numbers."""

    def test_the_list_follows_the_kits_looks(self):
        import re
        from retrorecomp.paths import ASSETS
        menu = (ASSETS / 'native' / 'retro_menu.h').read_text(encoding='utf-8')
        kit = re.findall(r'\{(\d), (-?\d)\}', menu[menu.index('looks[RR_MENU_LOOKS][2]'):menu.index('return looks')])
        order = []
        for _, style in kit:
            if style != '-1' and style not in order:
                order.append(style)
        self.assertEqual(order, ['3', '0', '1', '2'])          # Light, Soft, Sharp, Arcade
        patch = (scummvm_build.PATCH_DIRECTORY / '0010-retrorecomp-style-order.patch').read_text(encoding='utf-8')
        names = {'0': 'Soft', '1': 'Sharp', '2': 'Arcade', '3': 'Light'}
        lines = [line[1:] for line in patch.splitlines() if line[:1] in ' +' and 'appendEntry(text(kStyle' in line]
        self.assertEqual(re.findall(r'kStyle(\w+)\), (\d)', '\n'.join(lines)), [(names[s], s) for s in order])


class OptionsPage(unittest.TestCase):
    """Patch 0002: the Retro-Recomp page of the in-game options and the settings shared through datas/Retro-Recomp.ini
    (checked headless with the real runtime: .build/scummvm-step2/ui_cases.py; here, the text of the patch)."""

    def setUp(self):
        self.patch = (scummvm_build.PATCH_DIRECTORY / '0002-retrorecomp-options-page.patch').read_text(encoding='utf-8')

    def test_the_series_has_both_patches_in_order(self):
        names = sorted(path.name for path in scummvm_build.PATCH_DIRECTORY.glob('*.patch'))
        self.assertEqual(names, ['0001-retrorecomp-pack-launch-nodialog.patch', '0002-retrorecomp-options-page.patch',
                                 '0003-retrorecomp-theme-colours.patch', '0004-retrorecomp-crt-looks.patch',
                                 '0005-retrorecomp-game-profiles.patch', '0006-retrorecomp-screen-effect-row.patch',
                                 '0007-retrorecomp-crt-light.patch',
                                 '0008-retrorecomp-settings-switch-row.patch', '0009-retrorecomp-f3-looks.patch',
                                 '0010-retrorecomp-style-order.patch'])

    def test_the_page_replaces_the_backend_tab_of_a_packed_exe_only(self):
        self.assertIn('packedModeActive() ? retroRecompOptionsTabTitle()', self.patch)
        self.assertIn('if (!packedModeActive())\n+\t\treturn nullptr;', self.patch)

    def test_the_settings_are_shared_both_ways(self):
        for key in ('fullscreen', 'stretch_mode', 'aspect_ratio', 'music_volume', 'sfx_volume', 'speech_volume', 'mute'):
            self.assertIn(f'"{key}"', self.patch)
        self.assertIn('void packedSyncSettings()', self.patch)
        self.assertIn('packedSyncSettings();', self.patch)

    def test_every_text_of_the_page_has_the_five_languages(self):
        rows = [line for line in self.patch.splitlines() if line.startswith('+\t/* k') and '*/' in line]
        self.assertGreaterEqual(len(rows), 10)
        for row in rows:
            if row.rstrip().endswith('},'):
                self.assertEqual(row.count('", "') + 1, 5, row)

    def test_the_menu_key_is_hinted_at_the_start_in_five_languages(self):
        # ticked on the main thread only (a timer thread crashed some quits), at every event poll and every delay
        self.assertIn('g_system->displayMessageOnOSD(retroRecompMenuHint())', self.patch)
        self.assertIn('packedMainThreadTick(true);', self.patch)
        self.assertIn('packedMainThreadTick();      // Retro-Recomp: the menu hint also appears while an engine waits', self.patch)
        self.assertNotIn('installTimerProc(hintDriver', self.patch)
        for text in ('"Help: Ctrl+F1 · Menu: Ctrl+F2"', '"Aide : Ctrl+F1 · Menu : Ctrl+F2"', '"Hilfe: Strg+F1 · Menü: Strg+F2"',
                     '"Ayuda: Ctrl+F1 · Menú: Ctrl+F2"', '"Aiuto: Ctrl+F1 · Menu: Ctrl+F2"'):
            self.assertIn(text, self.patch)
        # shown for three seconds, once, from the first poll of the engine (an OSD message lasts about two seconds)
        self.assertIn('g_hintBurst = 3;', self.patch)
        self.assertNotIn('g_hintMouse', self.patch)

    def test_the_help_tab_lists_the_shortcuts_in_five_languages(self):
        self.assertIn('retroRecompHelpTabTitle()', self.patch)
        for number in range(1, 12):
            self.assertIn(f'/* kHelp{number} ', self.patch)
        for shortcut in ('Ctrl+F1', 'Ctrl+F2', 'Ctrl+F5', 'Alt+Enter', 'Ctrl+F4', 'Ctrl+F3', 'Ctrl+U', 'Alt+F4', 'Alt+S'):
            self.assertIn(shortcut, self.patch)
        self.assertIn('static const int kLines = 11;', self.patch)

    def test_ctrl_f1_and_ctrl_f2_open_the_options_dialog_on_their_tab(self):
        self.assertIn('addDefaultInputMapping("C+F1")', self.patch)
        self.assertIn('addDefaultInputMapping("C+F2")', self.patch)
        self.assertIn('retroRecompRequestOptions(1);', self.patch)      # Ctrl+F1: the Help
        self.assertIn('retroRecompRequestOptions(0);', self.patch)      # Ctrl+F2: the Retro-Recomp page
        self.assertIn('retroRecompTakeOptionsRequest(rrTab)', self.patch)
        self.assertIn('configDialog.selectRetroRecompTab(rrTab);', self.patch)
        self.assertNotIn('"C+F5"', self.patch)       # Ctrl+F5 stays ScummVM's own menu

    def test_the_osd_uses_retro_recomps_palette_in_a_packed_exe(self):
        from retrorecomp.branding import COLORS
        header, gold = COLORS['header'], COLORS['gold_hover']
        self.assertEqual((int(header[1:3], 16), int(header[3:5], 16), int(header[5:7], 16)), (24, 24, 24))
        self.assertEqual((int(gold[1:3], 16), int(gold[3:5], 16), int(gold[5:7], 16)), (239, 198, 79))
        self.assertIn('rrPalette ? 24 : 64', self.patch)
        self.assertIn('rrPalette ? 239 : 255', self.patch)
        self.assertIn('rrPalette ? 198 : 255', self.patch)
        self.assertIn('rrPalette ? 79 : 255', self.patch)

    def test_the_scanlines_are_the_host_kits_mask_drawn_after_the_scaling(self):
        # same arithmetic as native/scanlines.h's strong scanlines: 85/255 on the last third of every source row, nothing under
        # twice the rows (the kit's light ones, filter 7, are the same bands at RR_SCANLINES_LIGHT)
        scanlines = (scummvm_build.ROOT / 'native' / 'scanlines.h').read_text(encoding='utf-8')
        self.assertIn('#define RR_SCANLINES_STRONG 85', scanlines)
        self.assertIn('((uint64_t)top * (end - begin) + step / 2) / step', scanlines)
        self.assertIn('(85 * (end - begin) + step / 2) / step', self.patch)
        self.assertIn('(uint64)height < 2 * (uint64)sourceRows', self.patch)
        self.assertIn('rrDrawScanlines(_renderer, viewport, _videoMode.screenHeight);', self.patch)
        self.assertIn('packedScanlinesOn() && !_overlayVisible', self.patch)      # never over the menus
        self.assertNotIn('"tv"', self.patch)
        self.assertIn('{"Help", "Aide", "Hilfe", "Ayuda", "Aiuto"}', self.patch)

    def test_ctrl_f3_cycles_the_host_kit_filters_and_ctrl_f4_toggles_pixel_perfect(self):
        self.assertIn('addDefaultInputMapping("C+F3")', self.patch)
        self.assertIn('addDefaultInputMapping("C+F4")', self.patch)
        # the order of the host kit's F3: sharp pixels, xBR (HQ2x here), Scale2x, scanlines
        import re
        effects = re.findall(r'^\+\t\{"(normal|hq|advmame)",\s+\{"([^"]+)"', self.patch, re.M)
        self.assertEqual([(scaler, name) for scaler, name in effects],
                         [('normal', 'Sharp pixels'), ('hq', 'HQ2x'), ('advmame', 'Scale2x'), ('normal', 'Scanlines')])
        self.assertNotIn('xBR"', self.patch)      # no mention of xBR in what the player sees
        self.assertIn('"rr_scanlines"', self.patch)
        self.assertIn('"pixel-perfect"', self.patch)
        self.assertIn('ConfMan.flushToDisk();', self.patch)
        for key in ('"scaler"', '"scale_factor"'):
            self.assertIn(key, self.patch)

    def test_the_text_table_follows_the_order_of_its_enum(self):
        import re
        enum = re.search(r'\+\s+(kTitle,[^\n]*?), kTextCount', self.patch)
        self.assertIsNotNone(enum)
        names = [name.strip() for name in enum.group(1).split(',')]
        rows = list(dict.fromkeys(re.findall(r'^\+\t/\* (k\w+)\s*\*/\s+\{', self.patch, re.M)))     # one row may exist per platform
        self.assertEqual(rows, names)

    def test_screenshots_stay_in_the_games_folder(self):
        self.assertIn('"screenshotpath"', self.patch)


class NoModalWindow(unittest.TestCase):
    """The patch keeps every route to a modal window closed in a packed executable (checked headless on an invisible desktop
    with the real runtime; here, the text of the patch)."""

    def setUp(self):
        self.patch = (scummvm_build.PATCH_DIRECTORY / '0001-retrorecomp-pack-launch-nodialog.patch').read_text(encoding='utf-8')

    def test_the_native_message_box_is_closed(self):
        self.assertIn('if (packedModeActive() || getenv("RR_NO_DIALOGS"))', self.patch)

    def test_scummvms_own_error_window_goes_to_the_log(self):
        self.assertIn('logInsteadOfDialog', self.patch)
        self.assertIn('g_system->logMessage(LogMessageType::kError', self.patch)

    def test_a_failed_run_never_falls_back_to_the_launcher(self):
        self.assertIn('rrExitCode = 1;', self.patch)
        self.assertIn('return rrExitCode;', self.patch)
        self.assertIn('&& !packedModeActive())', self.patch)

    def test_a_crash_leaves_a_line_in_crash_log(self):
        self.assertIn('installCrashLog(gameDir + kNativeSep + "crash.log");', self.patch)
        self.assertIn('SetUnhandledExceptionFilter', self.patch)


class PackedData(unittest.TestCase):
    """Platforms without embedded resources (Linux) carry the engine data and the GUI themes in the pack."""

    def test_collect_data_follows_the_resource_lists_of_the_tree(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree, family = Path(tmp) / 'tree', Path(tmp) / 'family'
            (tree / 'gui/themes').mkdir(parents=True)
            (tree / 'dists/engine-data').mkdir(parents=True)
            for name in ('scummremastered.zip', 'gui-icons.dat', 'shaders.dat'):
                (tree / 'gui/themes' / name).write_bytes(b'x')
            (tree / 'dists/engine-data/alpha.dat').write_bytes(b'a')
            (tree / 'dists/engine-data/fonts.dat').write_bytes(b'f')
            (tree / 'dists/engine-data/core.dat').write_bytes(b'c')
            (tree / 'dists/engine-data/beta.dat').write_bytes(b'b')
            (tree / 'dists/engine-data/engine_data_core.mk').write_text(
                'DIST_FILES_LIST += dists/engine-data/core.dat\n', encoding='utf-8')
            (tree / 'dists/engine-data/engine_data.mk').write_text(
                'ifdef ENABLE_ALPHA\nDIST_FILES_LIST += dists/engine-data/alpha.dat\nendif\n'
                'ifdef ENABLE_BETA\nDIST_FILES_LIST += dists/engine-data/beta.dat\nendif\n'
                'ifdef USE_FREETYPE2\nDIST_FILES_LIST += dists/engine-data/fonts.dat\nendif\n'
                'ifdef ENABLE_ALPHA\nDIST_FILES_LIST += dists/engine-data/missing.dat\nendif\n', encoding='utf-8')
            self.assertEqual(scummvm_build.collect_data(tree, family, ('alpha',)),
                             ['alpha.dat', 'core.dat', 'fonts.dat', 'gui-icons.dat', 'scummremastered.zip'])

    def test_a_runtime_with_data_beside_it_packs_it_and_says_so(self):
        with tempfile.TemporaryDirectory() as tmp:
            runtime = Path(tmp) / 'scummvm-runtime'
            runtime.write_bytes(b'ELF')
            self.assertEqual(sx.data_members(runtime), ())
            (Path(tmp) / 'data').mkdir()
            (Path(tmp) / 'data' / 'lure.dat').write_bytes(b'LURE')
            self.assertEqual(sx.data_members(runtime), (('.rr/data/lure.dat', b'LURE'),))
        self.assertNotIn('data=1', sx.manifest_text('t', 'N', 'i'))
        self.assertTrue(sx.manifest_text('t', 'N', 'i', data=True).endswith('data=1\n'))


class SharedPreparation(unittest.TestCase):
    """batch._needs_shared: a batch of emulated games alone does not build the Z80 translator or the shared SDL2."""

    def items(self, *systems, **flags):
        from retrorecomp.batch import BatchItem
        return [BatchItem(Path(f'g{i}'), f'g{i}', system, **flags) for i, system in enumerate(systems)]

    def test_emulated_only_batch_skips_the_preparation(self):
        from retrorecomp.batch import _needs_shared
        items = self.items('scummvm', 'scummvm')
        self.assertFalse(_needs_shared(items, [0, 1]))

    def test_a_mixed_batch_or_an_empty_one_prepares(self):
        from retrorecomp.batch import _needs_shared
        items = self.items('scummvm', 'sms')
        self.assertTrue(_needs_shared(items, [0, 1]))
        self.assertFalse(_needs_shared(items, [0]))
        self.assertTrue(_needs_shared(items, []))            # nothing queued: as before

    def test_skipped_unknown_or_failed_items_do_not_count(self):
        from retrorecomp.batch import BatchItem, _needs_shared
        items = [BatchItem(Path('a'), 'a', 'scummvm'), BatchItem(Path('b'), 'b', 'sms', skipped=True),
                 BatchItem(Path('c'), 'c', 'nes', error='unreadable'), BatchItem(Path('d'), 'd', '', unknown=True)]
        self.assertFalse(_needs_shared(items, [0, 1, 2, 3]))


class RelativeFolder(unittest.TestCase):
    def test_a_relative_folder_matches_the_absolute_path_scummvm_prints(self):
        import os
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp).resolve()
            (parent / 'game').mkdir()
            line = f'eng1:gamea                     Game A (DOS/English)                  {parent / "game"}\n'
            before = os.getcwd()
            os.chdir(parent)
            try:
                with mock.patch.object(sx.subprocess, 'run', return_value=mock.Mock(stdout=line)):
                    found = sx.detect(Path('game'), Path('runtime'))
            finally:
                os.chdir(before)
            self.assertEqual([(c.gameid, c.language) for c in found], [('gamea', 'English')])


class Families(unittest.TestCase):
    def test_family_rule_is_generic(self):
        self.assertEqual(scummvm_build.family_for('anyengine'), 'anyengine')
        self.assertEqual(scummvm_build.engines_for('anyengine'), ('anyengine',))
        self.assertIn('scumm_7_8', scummvm_build.engines_for(scummvm_build.family_for('scumm')))
        self.assertTrue(scummvm_build.engines_for(scummvm_build.DETECT_FAMILY))

    def test_fallback_engines_are_read_from_the_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            for engine, text in (('alpha', 'ADDetectedGame fallbackDetectExtern(uint md5Bytes) const;'), ('beta', 'nothing')):
                (tree / 'engines' / engine).mkdir(parents=True)
                (tree / 'engines' / engine / 'metaengine.cpp').write_text(text, encoding='utf-8')
            self.assertEqual(scummvm_build.fallback_engines(tree), ('alpha',))

    def test_static_sdl_system_libraries_follow_its_pkg_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            prefix = Path(tmp)
            self.assertEqual(scummvm_build.static_system_libraries(prefix), ['m', 'dl', 'pthread'])     # no file: the default
            (prefix / 'lib' / 'pkgconfig').mkdir(parents=True)
            (prefix / 'lib' / 'pkgconfig' / 'sdl2.pc').write_text(
                'Libs: -L${libdir} -lSDL2\nLibs.private: -lm -ldl -lpthread -lrt -lm -Wl,--no-undefined\n', encoding='utf-8')
            self.assertEqual(scummvm_build.static_system_libraries(prefix), ['m', 'dl', 'pthread', 'rt'])

    def test_runtime_identity_names_the_pins(self):
        identity = scummvm_build.runtime_identity('scumm')
        self.assertEqual(identity['scummvm_commit'], scummvm_build.SCUMMVM_REV)
        self.assertEqual(identity['gui_languages'], ['en', 'fr', 'de', 'es', 'it'])
        self.assertRegex(identity['patch_sha256'], r'^[0-9a-f]{64}$')


class CrtLooks(unittest.TestCase):
    """Patch 0004: the host kit's CRT looks, the focus pause and the pads in the SDL graphics and events (checked with the real
    runtime, offscreen: .build/crt in the branch that made it; here, the text of the patch and the build script's own rules)."""

    def setUp(self):
        self.patch = (scummvm_build.PATCH_DIRECTORY / '0004-retrorecomp-crt-looks.patch').read_text(encoding='utf-8')

    def test_every_file_the_series_adds_is_in_a_folder_cleaned_before_it_is_applied_again(self):
        # prepare_sources cleans PATCH_ADDED_FOLDERS: a file a patch creates anywhere else would make a second application fail
        import re
        for patch in sorted(scummvm_build.PATCH_DIRECTORY.glob('*.patch')):
            text = patch.read_text(encoding='utf-8')
            for added in re.findall(r'^new file mode [0-9]+\n.*\n--- /dev/null\n\+\+\+ b/(\S+)', text, re.M):
                self.assertTrue(any(added.startswith(folder + '/') for folder in scummvm_build.PATCH_ADDED_FOLDERS), (patch.name, added))

    def test_the_patch_does_not_carry_the_kits_code(self):
        # one source: the build script puts native/ files beside rr-crt.c, so none of their text is in the patch
        for marker in ('rr_crt_beam_alpha', 'rrhk_crts_hlsl', 'rr_look_draw(renderer, &look', 'static const RrCrtStyle', 'D3DCompile'):
            self.assertNotIn(marker, self.patch)
        self.assertIn('#include "kit/rrhk_crt_shader.inc"', self.patch)
        self.assertIn('#include "kit/scanline_sdl.h"', self.patch)

    def test_the_kit_is_copied_beside_the_patched_tree_and_is_part_of_the_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            scummvm_build.copy_kit(tree)
            for name in scummvm_build.KIT_FILES:
                self.assertEqual((tree / scummvm_build.KIT_FOLDER / Path(name).name).read_bytes(), (scummvm_build.ASSETS / name).read_bytes())
            (tree / scummvm_build.KIT_FOLDER / 'scanlines.h').write_bytes(b'stale')
            scummvm_build.copy_kit(tree)            # a changed file is written again
            self.assertNotEqual((tree / scummvm_build.KIT_FOLDER / 'scanlines.h').read_bytes(), b'stale')
        identity = scummvm_build.runtime_identity('scumm')
        self.assertEqual(identity['kit_sha256'], scummvm_build.kit_digest())

    def test_the_look_is_off_by_default_and_never_over_the_menus(self):
        self.assertIn('if (_overlayVisible || !rrDrawCrt(screen, viewport))', self.patch)
        self.assertIn('g_crtKind = 0;', self.patch)
        self.assertIn('ConfMan.hasKey("rr_crt")', self.patch)

    def test_the_new_keys_are_shared_through_the_ini(self):
        self.assertIn('"rr_crt", "rr_crt_style"};', self.patch)

    def test_the_game_stops_while_its_window_is_not_in_use_and_never_from_a_timer_thread(self):
        self.assertIn('packedWindowFocus(false)', self.patch)
        self.assertIn('SDL_ThreadID() == g_mainThread', self.patch)           # the wait is on the main thread only
        self.assertIn('while (!focusIsBack())', self.patch)
        # one pass over the whole queue notes the events that end the wait and drops motion, buttons and the pointer's ENTER and LEAVE:
        # no peek of a fixed size, which a pile of them could push the events out of
        self.assertIn('SDL_FilterEvents(focusFilter, &back)', self.patch)
        self.assertIn('SDL_WINDOWEVENT_ENTER || event->window.event == SDL_WINDOWEVENT_LEAVE ? 0 : 1', self.patch)
        self.assertIn('case SDL_MOUSEMOTION:', self.patch)
        self.assertNotIn('SDL_PeepEvents(events', self.patch)
        # the absence is not time played (SCI's GetTime and the saves read the engine's play time)
        self.assertIn('const uint32 played = g_engine->getTotalPlayTime();', self.patch)
        self.assertIn('g_engine->setTotalPlayTime(played);', self.patch)
        self.assertNotIn('installTimerProc(focus', self.patch)

    def test_the_strings_are_the_kits_own_translations(self):
        import json
        from retrorecomp.paths import ASSETS
        names = {'fr': 'fr', 'de': 'de', 'es': 'es', 'it': 'it'}
        wanted = {'CRT flat': 'CRT flat', 'CRT curved': 'CRT curved', 'Soft': 'Soft', 'Sharp': 'Sharp'}
        for language in names:
            catalogue = json.loads((ASSETS / 'assets' / 'locales' / f'{language}.json').read_text(encoding='utf-8'))
            flat = catalogue['runtime'].get('CRT flat')
            self.assertTrue(flat, language)
            for key in wanted:
                text = catalogue['runtime'].get(key)
                self.assertTrue(text, (language, key))
                # the patch writes non-ASCII letters as UTF-8 escapes; compare the ASCII-only skeleton of each word
                if text.isascii():
                    self.assertIn('"' + text + '"', self.patch, (language, key))


class AudioDecoders(unittest.TestCase):
    """The Ogg Vorbis, FLAC and MP3 decoders of the runtime: pins, what each family gets, the libmad download's checks (no network)."""

    def test_the_families_have_the_decoders_and_the_detection_runtime_does_not(self):
        self.assertTrue(scummvm_build.decoders_for('scumm'))
        self.assertFalse(scummvm_build.decoders_for(scummvm_build.DETECT_FAMILY))
        for name in ('ogg', 'vorbis', 'flac', 'mad'):
            self.assertNotIn(name, scummvm_build.DISABLED_LIBRARIES)
            self.assertIn(name, scummvm_build.DECODER_LIBRARIES)
        self.assertEqual(scummvm_build.runtime_identity(scummvm_build.DETECT_FAMILY)['decoders'], {})
        self.assertEqual(scummvm_build.runtime_identity('scumm')['decoders'], scummvm_build.codec_identity())

    def test_every_pin_is_a_full_revision_or_a_digest(self):
        for revision in (scummvm_build.OGG_REV, scummvm_build.VORBIS_REV, scummvm_build.FLAC_REV):
            self.assertRegex(revision, r'^[0-9a-f]{40}$')
        self.assertRegex(scummvm_build.LIBMAD_SHA256, r'^[0-9a-f]{64}$')
        self.assertEqual(scummvm_build.LIBMAD_FOLDER, 'libmad-' + scummvm_build.LIBMAD_VERSION)

    def test_a_libmad_file_that_is_not_the_pinned_one_is_refused(self):
        import io
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            deps = Path(tmp)
            response = io.BytesIO(b'not the archive')
            response.__enter__ = lambda self: self
            response.__exit__ = lambda self, *args: False
            with mock.patch.object(scummvm_build, 'deps_directory', return_value=deps), \
                 mock.patch('urllib.request.urlopen', return_value=response):
                with self.assertRaises(scummvm_build.ScummvmBuildError) as caught:
                    scummvm_build._fetch_libmad(deps / 'log.txt', lambda text: None)
            self.assertIn('not the pinned one', str(caught.exception))
            self.assertFalse((deps / (scummvm_build.LIBMAD_FOLDER + '.tar.gz.partial')).exists())

    def test_a_network_failure_is_the_download_sentence(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            deps = Path(tmp)
            with mock.patch.object(scummvm_build, 'deps_directory', return_value=deps), \
                 mock.patch('urllib.request.urlopen', side_effect=OSError('offline')):
                with self.assertRaises(scummvm_build.ScummvmDownloadFailed):
                    scummvm_build._fetch_libmad(deps / 'log.txt', lambda text: None)

    def test_libmads_header_is_rewritten_for_the_compiler_and_the_cpu(self):
        shipped = ('# ifdef __cplusplus\nextern "C" {\n# endif\n\n# define FPM_INTEL\n\n\n\n# define SIZEOF_INT 4\n# define SIZEOF_LONG 4\n'
                   '# define SIZEOF_LONG_LONG 8\n\n')
        rewritten = scummvm_build._rewrite_mad_header(shipped)
        self.assertNotIn('FPM_INTEL', rewritten)
        self.assertIn('FPM_64BIT', rewritten)
        self.assertIn('# define SIZEOF_LONG __SIZEOF_LONG__', rewritten)
        with self.assertRaises(scummvm_build.ScummvmBuildError):
            scummvm_build._rewrite_mad_header('# define SOMETHING_ELSE\n')

    def test_the_decoders_are_in_the_notices_the_upstreams_and_the_source_archive(self):
        from retrorecomp import upstreams
        from retrorecomp.systems import get_profile
        self.assertIn('licenses/audio-decoders.md', get_profile('scummvm').notice_files)
        keys = {item.key for item in upstreams.MACHINE_UPSTREAMS['scummvm']}
        self.assertTrue({'libogg', 'libvorbis', 'flac', 'libmad'} <= keys)
        archive = (Path(__file__).resolve().parents[1] / 'tools' / 'build_scummvm_source_archive.py').read_text(encoding='utf-8')
        for name in ('OGG_REV', 'VORBIS_REV', 'FLAC_REV', 'LIBMAD_SHA256', 'KIT_FILES', '_pack_theme'):
            self.assertIn(name, archive)
        text = (Path(__file__).resolve().parents[1] / 'licenses' / 'audio-decoders.md').read_text(encoding='utf-8')
        for revision in (scummvm_build.OGG_REV, scummvm_build.VORBIS_REV, scummvm_build.FLAC_REV, scummvm_build.LIBMAD_SHA256):
            self.assertIn(revision, text)


if __name__ == '__main__':
    unittest.main()


class FolderClaimLook(unittest.TestCase):
    """`identify_path` on a folder: the look at the file names (find_game_folders' own function) comes before any detection, and a console
    chosen by the player other than Adventure starts none (a folder of Mega Drive ROMs once built the detection runtime on the NAS)."""

    def setUp(self):
        from unittest import mock
        sx._DETECTED.clear()
        self.addCleanup(sx._DETECTED.clear)
        self.runtime = mock.patch.object(sx, '_detect_runtime', side_effect=AssertionError('the detection runtime was built'))
        self.runtime.start()
        self.addCleanup(self.runtime.stop)

    def roms(self, tmp):
        folder = Path(tmp) / 'Mega Drive'
        folder.mkdir()
        for name in ('Sonic.md', 'Sonic.zip', 'Columns.zip', 'readme.txt', 'cover.png'):
            (folder / name).write_bytes(b'x' * 32)
        return folder

    def test_a_folder_of_rom_files_builds_nothing_with_a_console_chosen_or_automatic(self):
        from retrorecomp.systems import get_profile
        with tempfile.TemporaryDirectory() as tmp:
            folder = self.roms(tmp)
            for selected in ('md', 'snes', None, ''):
                self.assertIsNone(get_profile('scummvm').identify_path(folder, '', selected))

    def test_a_folder_that_may_hold_game_data_is_not_looked_into_when_another_console_is_chosen(self):
        from retrorecomp.systems import get_profile
        with tempfile.TemporaryDirectory() as tmp:
            game = Path(tmp) / 'Game'
            game.mkdir()
            (game / 'GAME.DAT').write_bytes(b'x' * 32)
            self.assertIsNone(get_profile('scummvm').identify_path(game, '', 'md'))
            self.assertIsNone(get_profile('scummvm').identify_path(game, '', 'cdi'))

    def test_an_adventure_folder_is_claimed_with_automatic_or_adventure_chosen(self):
        from unittest import mock
        from retrorecomp.systems import get_profile
        candidate = sx.Candidate('eng1', 'gamea', 'Game A (DOS/English)', 'Game A', 'English', 'DOS')
        with tempfile.TemporaryDirectory() as tmp:
            game = Path(tmp) / 'Game'
            game.mkdir()
            (game / 'GAME.DAT').write_bytes(b'x' * 32)
            (game / 'readme.txt').write_bytes(b'x')
            profile = get_profile('scummvm')
            for selected in (None, '', 'scummvm'):
                sx._DETECTED.clear()
                with mock.patch.object(sx, '_detect_runtime', return_value=Path('fake-runtime')), \
                        mock.patch.object(sx, 'detect', return_value=[candidate]):
                    self.assertIs(profile.identify_path(game, '', selected), profile)

    def test_the_look_is_the_one_find_game_folders_makes(self):
        from retrorecomp.systems.scummvm import folder_may_hold_a_game
        with tempfile.TemporaryDirectory() as tmp:
            roms = self.roms(tmp)
            self.assertFalse(folder_may_hold_a_game(roms))
            self.assertFalse(folder_may_hold_a_game(Path(tmp) / 'missing'))
            (roms / 'DATA.000').write_bytes(b'x')
            self.assertTrue(folder_may_hold_a_game(roms))
