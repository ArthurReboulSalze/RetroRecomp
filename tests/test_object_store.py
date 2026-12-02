"""The compiled-code cache (retrorecomp/object_store.py): what a build inherits, the player's cap, the recorded compiler
profiles, the pinned ccache, and the key of a Mega Drive or Super Nintendo profile. No ROM, no network."""
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from retrorecomp import console16_optimization, core_budget, object_store, updater
from retrorecomp.stamp_inputs import INTERFACE_MODULES
from tools.gui_patching import keep_windows_invisible
keep_windows_invisible()      # OptionsRow maps real windows: transparent, Arthur works at this PC


class Scratch(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix='object-store-test-'))
        self.addCleanup(shutil.rmtree, self.folder, True)
        patcher = patch.object(object_store, 'store_directory', return_value=self.folder / 'store')
        patcher.start()
        self.addCleanup(patcher.stop)

    def enabled(self, gb=5):
        """The cache on for this test (a test run has it off), with `gb` as the player's cap."""
        stack = patch.dict(os.environ, {object_store.VARIABLE: '1'})
        stack.start()
        self.addCleanup(stack.stop)
        preferences = patch('retrorecomp.paths.load_preferences', return_value={object_store.PREFERENCE_SIZE: gb})
        preferences.start()
        self.addCleanup(preferences.stop)


class SettingsAndEnvironment(Scratch):
    def test_defaults_and_odd_values_give_5_gb_on(self):
        with patch.dict(os.environ, {object_store.VARIABLE: '1'}):
            self.assertEqual(object_store.settings({}), {'enabled': True, 'gb': 5})
            for odd in (0, -3, 'ten', True, None, 0.5):
                self.assertEqual(object_store.settings({object_store.PREFERENCE_SIZE: odd})['gb'], 5, odd)
            # No low upper limit: the player's choice, whatever its size.
            self.assertEqual(object_store.settings({object_store.PREFERENCE_SIZE: 30})['gb'], 30)
            self.assertEqual(object_store.settings({object_store.PREFERENCE_SIZE: 4000})['gb'], 4000)
            self.assertFalse(object_store.settings({object_store.PREFERENCE_ENABLED: False})['enabled'])

    def test_a_test_run_and_the_switch_turn_it_off(self):
        self.assertFalse(object_store.settings({})['enabled'])          # this is a test run
        with patch.dict(os.environ, {object_store.VARIABLE: '0'}), \
                patch.object(object_store, '_testing', return_value=False):
            self.assertFalse(object_store.settings({})['enabled'])

    def test_without_ccache_a_build_gets_no_launcher(self):
        with patch.object(object_store, 'executable', return_value=None):
            self.assertEqual(object_store.environment({'enabled': True, 'gb': 5}), {})

    def test_the_build_environment_goes_through_ccache_in_preprocessor_mode(self):
        program = self.folder / 'tools/ccache/ccache.exe'
        values = object_store.environment({'enabled': True, 'gb': 5}, program)
        self.assertEqual(values['CMAKE_C_COMPILER_LAUNCHER'], program.as_posix())
        self.assertEqual(values['CMAKE_CXX_COMPILER_LAUNCHER'], program.as_posix())
        self.assertEqual(Path(values['CCACHE_DIR']), self.folder / 'store/objects')
        self.assertEqual(Path(values['CCACHE_CONFIGPATH']), self.folder / 'store/ccache.conf')
        self.assertEqual((values['CCACHE_NODIRECT'], values['CCACHE_COMPILERCHECK']), ('1', 'content'))
        # The objects keep under 90 % of the player's cap (ccache evicts the oldest first); profiles and margin take the rest.
        self.assertEqual(values['CCACHE_MAXSIZE'], f'{int(5 * 1024 ** 3 * 0.9) >> 20}Mi')
        self.assertNotIn('CCACHE_DISABLE', values)

    def test_off_keeps_the_launcher_and_disables_ccache(self):
        """CMake records the launcher in every folder it configures: « off » must never leave one pointing nowhere."""
        program = self.folder / 'ccache.exe'
        values = object_store.environment({'enabled': False, 'gb': 5}, program)
        self.assertEqual(values['CMAKE_C_COMPILER_LAUNCHER'], program.as_posix())
        self.assertEqual(values['CCACHE_DISABLE'], '1')

    def test_activate_sets_and_clears_the_variables(self):
        program = self.folder / 'ccache.exe'
        target = {'CCACHE_DISABLE': '1', 'CMAKE_C_COMPILER_LAUNCHER': 'old', 'OTHER': 'kept'}
        with patch.object(object_store, 'executable', return_value=program), \
                patch.object(object_store, 'settings', return_value={'enabled': True, 'gb': 7}):
            object_store.activate(target)
        self.assertEqual(target['CMAKE_C_COMPILER_LAUNCHER'], program.as_posix())
        self.assertNotIn('CCACHE_DISABLE', target)
        self.assertEqual(target['OTHER'], 'kept')
        with patch.object(object_store, 'executable', return_value=None):
            object_store.activate(target)
        self.assertNotIn('CMAKE_C_COMPILER_LAUNCHER', target)
        self.assertNotIn('CCACHE_DIR', target)

    def test_a_test_run_leaves_the_process_alone(self):
        before = dict(os.environ)
        with patch.object(object_store, 'executable', return_value=self.folder / 'ccache.exe'):
            self.assertEqual(object_store.activate(), {})
        self.assertEqual(dict(os.environ), before)

    def test_every_conversion_start_activates_the_cache(self):
        with patch.object(object_store, 'activate') as activate:
            core_budget.enter()
            core_budget.leave()
        activate.assert_called_once_with()

    def test_a_cap_larger_than_the_disk_is_a_warning(self):
        with patch.object(object_store, 'free_bytes', return_value=3 * 1024 ** 3), \
                patch.object(object_store, 'usage', return_value=1024 ** 3):
            self.assertFalse(object_store.larger_than_disk(4))
            self.assertTrue(object_store.larger_than_disk(5))
            self.assertTrue(object_store.larger_than_disk(30))
        with patch.object(object_store, 'free_bytes', return_value=None):
            self.assertFalse(object_store.larger_than_disk(30))

    def test_disk_space_never_takes_the_cache_for_a_game_project(self):
        from retrorecomp.build_cleanup import classify
        for parts in (('object-store',), ('object-store', 'objects'), ('object-store', 'profiles'),
                      ('object-store', 'objects', 'a', 'b')):
            self.assertIsNone(classify(parts), parts)

    def test_the_modules_are_hashed_by_no_stamp(self):
        self.assertLessEqual({'object_store', 'gui_object_store'}, INTERFACE_MODULES)


class RecordedProfiles(Scratch):
    KEY = hashlib.sha256(b'game code').hexdigest()

    def profile(self, data=b'profile'):
        path = self.folder / 'measured.profdata'
        path.write_bytes(data)
        return path

    def test_a_recorded_profile_comes_back_under_its_key_only(self):
        self.enabled()
        self.assertIsNone(object_store.recorded_profile(self.KEY))
        stored = object_store.record_profile(self.KEY, self.profile(b'measured'))
        self.assertEqual(object_store.recorded_profile(self.KEY), stored)
        self.assertEqual(stored.read_bytes(), b'measured')
        self.assertIsNone(object_store.recorded_profile(hashlib.sha256(b'other code').hexdigest()))
        with self.assertRaises(ValueError):
            object_store.recorded_profile('../escape')

    def test_with_the_cache_off_nothing_is_kept_or_given(self):
        stored = object_store.record_profile(self.KEY, self.profile())            # a test run: off
        self.assertIsNone(stored)
        self.assertFalse((self.folder / 'store').exists())

    def test_the_oldest_profiles_go_first_beyond_their_share(self):
        self.enabled(gb=1)
        share = int(object_store.cap_bytes(1) * object_store.PROFILE_SHARE)
        big = share // 3 + 1
        keys = [hashlib.sha256(bytes([n])).hexdigest() for n in range(4)]
        for number, key in enumerate(keys):
            path = object_store.record_profile(key, self.profile(bytes(big)))
            os.utime(path, (time.time() - 100 + number, time.time() - 100 + number))
        left = sorted(p.stem for p in (self.folder / 'store/profiles').glob('*.profdata'))
        self.assertNotIn(keys[0], left)
        self.assertIn(keys[3], left)
        self.assertLessEqual(sum(p.stat().st_size for p in (self.folder / 'store/profiles').glob('*')), share)

    def test_clear_removes_objects_and_profiles(self):
        self.enabled()
        object_store.record_profile(self.KEY, self.profile())
        (self.folder / 'store/objects/a').mkdir(parents=True)
        (self.folder / 'store/objects/a/object').write_bytes(bytes(1000))
        with patch.object(object_store, 'executable', return_value=None):
            freed = object_store.clear()
        self.assertGreaterEqual(freed, 1000)
        self.assertFalse((self.folder / 'store/profiles').exists())
        self.assertFalse((self.folder / 'store/objects').exists())


class PinnedTool(Scratch):
    def test_only_the_pinned_version_counts_as_installed(self):
        tools = self.folder / 'tools'
        with patch('retrorecomp.toolchain.tools_directory', return_value=tools), \
                patch.object(object_store.os, 'name', 'nt'):
            (tools / 'ccache').mkdir(parents=True)
            (tools / 'ccache/ccache.exe').write_bytes(b'x')
            self.assertIsNone(object_store.executable())
            stamp = tools / 'ccache' / object_store.STAMP
            stamp.write_text(json.dumps({'version': '4.0', 'sha256': object_store.CCACHE_SHA256}), encoding='utf-8')
            self.assertIsNone(object_store.executable())
            stamp.write_text(json.dumps({'version': object_store.CCACHE_VERSION, 'sha256': object_store.CCACHE_SHA256}),
                             encoding='utf-8')
            self.assertEqual(object_store.executable(), tools / 'ccache/ccache.exe')
        with patch.object(object_store.os, 'name', 'posix'):
            self.assertIsNone(object_store.executable())          # not pinned on Linux yet

    def test_a_download_that_is_not_the_pinned_archive_is_refused(self):
        tools = self.folder / 'tools'

        def fake_download(url, destination, progress, *, limit, label):
            self.assertEqual(url, object_store.CCACHE_URL)
            with zipfile.ZipFile(destination, 'w') as archive:
                archive.writestr('ccache-x/ccache.exe', b'not the pinned program')

        with patch('retrorecomp.updater.tools_directory', return_value=tools), \
                patch('retrorecomp.toolchain.tools_directory', return_value=tools), \
                patch.object(object_store, 'executable', return_value=None), \
                patch.object(updater, '_download', side_effect=fake_download):
            with self.assertRaises(updater.ToolInstallError):
                updater.install_object_store(lambda *args: None)
        self.assertFalse((tools / 'ccache').exists())

    def test_the_pin_is_a_version_a_url_and_a_digest(self):
        self.assertIn(f'/v{object_store.CCACHE_VERSION}/', object_store.CCACHE_URL)
        self.assertTrue(object_store.CCACHE_URL.startswith('https://github.com/ccache/ccache/releases/download/'))
        self.assertRegex(object_store.CCACHE_SHA256, '^[0-9a-f]{64}$')
        self.assertGreater(object_store.CCACHE_BYTES, 1_000_000)


class ProfileKey(unittest.TestCase):
    """The key of a Mega Drive or Super Nintendo clang profile: the game-side files a build compiles, never the host."""

    def project(self):
        folder = Path(tempfile.mkdtemp(prefix='profile-key-'))
        self.addCleanup(shutil.rmtree, folder, True)
        files = {'CMakeLists.txt': 'add_executable(game main.c)\ntarget_compile_definitions(game PRIVATE [[RR_RECOMP_VERSION="1.11.2"]])\n'
                                   'target_compile_definitions(game PRIVATE [[RR_GAME_TITLE="Sonic"]] SDL_MAIN_HANDLED)\n'
                                   '  target_compile_options(game PRIVATE /W2 /MP12)\n',
                 'console16_main.c': 'int main(void){return 0;}\n', 'steps/md_step_part00.c': 'void step(void){}\n',
                 'cartridge.bin': 'ROM', 'retro_menu.c': 'menu', 'hostkit/shell/rrhk_menu.c': 'kit',
                 'build/CMakeFiles/x.c': 'build output', 'hardware-profile.profdata': 'profile', 'notes.txt': 'not a source'}
        for name, text in files.items():
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_text(text, encoding='utf-8')
        return folder

    def key(self, project):
        return console16_optimization.profile_key(project, 'md', 1800)

    def test_the_host_the_version_the_title_and_the_jobs_leave_the_key(self):
        project = self.project()
        first = self.key(project)
        (project / 'hostkit/shell/rrhk_menu.c').write_text('a new menu', encoding='utf-8')
        (project / 'retro_menu.c').write_text('a new label', encoding='utf-8')
        cmake = project / 'CMakeLists.txt'
        cmake.write_text(cmake.read_text(encoding='utf-8').replace('1.11.2', '1.12.0').replace('Sonic', 'Sonic 2')
                         .replace('/MP12', '/MP3'), encoding='utf-8')
        (project / 'build/CMakeFiles/x.c').write_text('another build', encoding='utf-8')
        (project / 'hardware-profile.profdata').write_text('another profile', encoding='utf-8')
        (project / 'notes.txt').write_text('changed', encoding='utf-8')
        self.assertEqual(self.key(project), first)

    def test_game_code_the_cartridge_the_engine_and_the_build_text_enter_the_key(self):
        for name, text in (('steps/md_step_part00.c', 'void step(void){int a;}\n'), ('cartridge.bin', 'MOR'),
                           ('console16_main.c', 'int main(void){return 1;}\n'), ('engine/runner/new.c', 'x'),
                           ('CMakeLists.txt', 'add_executable(game main.c other.c)\n')):
            with self.subTest(name=name):
                project = self.project()
                first = self.key(project)
                (project / name).parent.mkdir(parents=True, exist_ok=True)
                (project / name).write_text(text, encoding='utf-8')
                self.assertNotEqual(self.key(project), first)
        project = self.project()
        first = self.key(project)
        self.assertNotEqual(console16_optimization.profile_key(project, 'snes', 1800), first)
        self.assertNotEqual(console16_optimization.profile_key(project, 'md', 600), first)
        with patch('retrorecomp.toolchain.describe', return_value={'kind': 'llvm', 'compiler': 'llvm-mingw 20270101'}):
            self.assertNotEqual(self.key(project), first)


@unittest.skipUnless(os.name == 'nt', 'the pinned ccache is the Windows one')
class RealCcache(unittest.TestCase):
    """With the pinned ccache installed (datas/tools/ccache): the same C file compiled twice is one hit and the same object;
    a changed definition the file uses misses; one it does not use hits."""

    def test_hits_misses_and_identical_objects(self):
        from retrorecomp import toolchain
        program = object_store.executable()
        clang = toolchain.tools_directory() / 'llvm-mingw/bin/clang.exe'
        if program is None or not clang.is_file():
            self.skipTest('the pinned ccache and the portable compiler are not installed here')
        folder = Path(tempfile.mkdtemp(prefix='ccache-real-'))
        self.addCleanup(shutil.rmtree, folder, True)
        source = folder / 'game.c'
        source.write_text('#ifndef LABEL\n#define LABEL "x"\n#endif\nconst char *label(void){return LABEL;}\n'
                          'int twice(int v){return v*2;}\n', encoding='utf-8')
        env = dict(os.environ, CCACHE_DIR=str(folder / 'store'), CCACHE_NODIRECT='1', CCACHE_COMPILERCHECK='content',
                   CCACHE_CONFIGPATH=str(folder / 'ccache.conf'))
        env.pop('CCACHE_DISABLE', None)

        def compile_once(*defines, launcher=True):
            out = folder / 'game.o'
            out.unlink(missing_ok=True)
            command = [str(clang), '-O2', *defines, '-c', str(source), '-o', str(out)]
            subprocess.run([str(program), *command] if launcher else command, env=env, check=True, capture_output=True,
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            made = out.read_bytes()
            return made[:4] + made[8:]           # the COFF header's date, in seconds: two compilations may fall on either side of one

        def hits():
            shown = subprocess.run([str(program), '--print-stats'], env=env, capture_output=True, text=True,
                                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)).stdout
            stats = dict(line.split('\t', 1) for line in shown.splitlines() if '\t' in line)
            return int(stats.get('preprocessed_cache_hit', 0)), int(stats.get('cache_miss', 0))

        plain = compile_once(launcher=False)
        self.assertEqual(compile_once(), plain)
        self.assertEqual(hits(), (0, 1))
        self.assertEqual(compile_once(), plain)
        self.assertEqual(hits(), (1, 1))
        compile_once('-DUNUSED=1')                                   # a definition the file does not use: a hit
        self.assertEqual(hits(), (2, 1))
        self.assertNotEqual(compile_once('-DLABEL="y"'), plain)       # one it uses: a miss, another object
        self.assertEqual(hits(), (2, 2))


if __name__ == '__main__':
    unittest.main()


@unittest.skipUnless(os.environ.get('DISPLAY') or os.name == 'nt', 'needs a Tk display (kept hidden)')
class OptionsRow(Scratch):
    """Options › Common › Disk space: the cache's line in the real widgets of a window never shown; preferences come from a
    dict and are never written."""

    def open(self, preferences):
        import tkinter as tk
        from retrorecomp.gui import Application
        from tests.test_compress_option import RealWindowTests
        from tools.gui_patching import patch_gui
        helper = RealWindowTests()
        helper.enterContext = self.enterContext
        helper.addCleanup = self.addCleanup
        helper.skipTest = self.skipTest
        root, window = RealWindowTests.open(helper, preferences)
        self.walk = RealWindowTests.walk
        return root, window, patch_gui

    def test_on_by_default_saved_with_the_preferences_and_any_size_allowed(self):
        _, window, _ = self.open({})
        self.assertTrue(window.object_store.get())
        saved = window.preferences()
        self.assertEqual((saved['object_store'], saved['object_store_gb']), (True, 5))
        _, window, _ = self.open({'object_store': False, 'object_store_gb': 40})
        self.assertFalse(window.object_store.get())
        self.assertEqual(window.preferences()['object_store_gb'], 40)
        window.object_store_gb.set('nonsense')
        self.assertEqual(window.preferences()['object_store_gb'], 5)

    def test_the_row_sits_in_disk_space_and_warns_when_the_disk_is_too_small(self):
        from tkinter import ttk
        root, window, patch_gui = self.open({})
        with patch.object(object_store, 'free_bytes', return_value=2 * 1024 ** 3), \
                patch.object(object_store, 'usage', return_value=0), \
                patch.object(object_store, 'supported', return_value=True):
            window.show_options()
            root.update_idletasks()
            boxes = [w for w in self.walk(window.options_panel) if isinstance(w, ttk.Checkbutton)
                     and w.cget('text') == window.tr('object_store_enabled')]
            self.assertEqual(len(boxes), 1)
            self.assertTrue(str(boxes[0]).startswith(str(window.disk_frame)))
            window.object_store_state = {'phase': 'measured', 'used': 0, 'free': 2 * 1024 ** 3, 'available': True}
            window.object_store_gb.set('1')
            window.render_object_store()
            self.assertNotIn(window.tr('object_store_too_large', size=window.size_text(2 * 1024 ** 3)),
                             window.object_store_status.get())
            window.object_store_gb.set('30')          # allowed, and said to be larger than the disk
            window.render_object_store()
            self.assertIn(window.tr('object_store_too_large', size=window.size_text(2 * 1024 ** 3)),
                          window.object_store_status.get())
            self.assertEqual(window.preferences()['object_store_gb'], 30)
