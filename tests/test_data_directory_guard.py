"""A test run never writes the player's real Export/datas (account-player.json, shop-catalog.json, BoxArt/<system>/).

The resolver (paths.data_directory) gives a test process a scratch folder of its own; these tests call the real
writers with no patch at all and check where the files land. The positive control shows the check itself trips
when the resolver is made to hand out the real folder."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from retrorecomp import online, paths


def inside(path: Path, folder: Path) -> bool:
    return Path(path).resolve().is_relative_to(Path(folder).resolve())


def reaches_real_data(path: Path) -> bool:
    """The guard: True when `path` is in the player's real datas folder."""
    return inside(path, paths.real_data_directory())


class DataDirectoryGuard(unittest.TestCase):
    def test_this_run_is_a_test_run_with_a_scratch_folder(self):
        self.assertTrue(paths.running_tests())
        self.assertFalse(reaches_real_data(paths.data_directory()))
        self.assertTrue(paths.data_directory().is_dir())

    def test_environment_variable_wins(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {paths.DATA_DIRECTORY_VARIABLE: folder}):
            self.assertEqual(paths.data_directory(), Path(folder))
            self.assertEqual(paths.boxart_cache_directory('cpc'), Path(folder) / 'BoxArt' / 'cpc')

    def test_explicit_root_is_kept(self):
        self.assertEqual(paths.data_directory(Path('x')), Path('x') / 'datas')

    def test_account_caches_land_in_scratch(self):
        for path in (online._account_path(), online._player_path(), online._shop_path(), online._avatar_path()):
            self.assertFalse(reaches_real_data(path), path)
        online._write_bytes(online._player_path(), b'{}')
        online._write_bytes(online._shop_path(), b'{}')
        try:
            self.assertTrue(online._player_path().is_file())
            self.assertTrue(inside(online._shop_path(), paths.data_directory()))
        finally:
            online._player_path().unlink(missing_ok=True)
            online._shop_path().unlink(missing_ok=True)

    def test_cover_cache_lands_in_scratch_for_every_console(self):
        from retrorecomp.systems import ALL_PROFILES
        for profile in ALL_PROFILES:
            self.assertFalse(reaches_real_data(paths.boxart_cache_directory(profile.id)), profile.id)

    def test_cover_cache_write_follows_the_redirect(self):
        cache = paths.boxart_cache_directory('zxs')
        self.assertTrue(inside(cache, paths.data_directory()))
        self.assertFalse(reaches_real_data(cache))

    def test_positive_control_the_guard_catches_the_real_folder(self):
        """With the redirect off (not a test run, no variable) the resolver gives the real folder and the guard trips."""
        environment = {k: v for k, v in os.environ.items() if k != paths.DATA_DIRECTORY_VARIABLE}
        with patch.dict(os.environ, environment, clear=True), patch.object(paths, 'running_tests', return_value=False):
            self.assertTrue(reaches_real_data(online._player_path()))
            self.assertTrue(reaches_real_data(online._shop_path()))
            self.assertTrue(reaches_real_data(paths.boxart_cache_directory('coleco')))
        # and the check is not fooled by a scratch path beside it
        with tempfile.TemporaryDirectory() as folder:
            self.assertFalse(reaches_real_data(Path(folder) / 'datas' / 'shop-catalog.json'))


class LaunchersAndChildren(unittest.TestCase):
    """The leak of 16 December 2026: a run the command-line check did not recognise (`python -Bm unittest`, a runner script)
    wrote a batch journal and the window's preferences into the owner's Export/datas."""

    def test_a_bundle_of_short_flags_names_its_module(self):
        launched = paths._launched_as_module
        self.assertEqual(launched(['python', '-m', 'unittest', 'x']), 'unittest')
        self.assertEqual(launched(['python', '-Bm', 'unittest', 'x']), 'unittest')
        self.assertEqual(launched(['python', '-X', 'utf8', '-m', 'unittest']), 'unittest')      # an option's value is skipped
        self.assertEqual(launched(['python', '-W', 'error', '-Bm', 'pytest']), 'pytest')
        self.assertEqual(launched(['python', '-c', 'x', '-m', 'unittest']), '')
        self.assertEqual(launched(['python', '-B', '-Im', 'pytest.main']), 'pytest')
        self.assertEqual(launched(['python', 'tool.py', '-m', 'unittest']), '', 'after the script, -m is its own argument')
        self.assertEqual(launched(['python', '--mm', 'unittest']), '')
        self.assertEqual(launched(['python', '-c', 'print(1)']), '')

    def test_a_loaded_module_of_tests_makes_this_a_test_run_whatever_the_launcher(self):
        with patch.dict(os.environ, {paths._TEST_FLAG: ''}), patch.object(sys, 'orig_argv', ['python', '-c', 'x'], create=True), \
                patch.object(sys.modules['__main__'], '__file__', 'elsewhere.py', create=True):
            self.assertTrue(paths._tests_are_loaded())
            self.assertTrue(paths.running_tests())

    def child(self, code: str, *, variable: bool) -> str:
        """Run `code` in a python started from the repository root the way a bad launcher would: no test flag, a `-c` command line,
        and (variable=False) no scratch folder inherited. It imports a helper of tests/ first, as any test run does."""
        environment = {k: v for k, v in os.environ.items() if k not in (paths._TEST_FLAG, paths.DATA_DIRECTORY_VARIABLE)}
        if variable:
            environment[paths.DATA_DIRECTORY_VARIABLE] = str(paths.data_directory())
        done = subprocess.run([sys.executable, '-B', '-c', 'import tests.bridge_patching\n' + code], cwd=paths.ROOT, env=environment,
                              capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.strip()

    def test_an_unrecognised_launcher_with_tests_loaded_still_gets_a_scratch_folder(self):
        shown = self.child('from retrorecomp import paths; print(paths.data_directory())', variable=False)
        self.assertFalse(reaches_real_data(Path(shown)), shown)
        self.assertNotEqual(Path(shown), paths.data_directory(), 'a scratch folder of its own')

    def test_a_child_inherits_the_scratch_folder_of_its_parent(self):
        shown = self.child('from retrorecomp import paths; print(paths.data_directory())', variable=True)
        self.assertEqual(Path(shown), paths.data_directory())

    def test_the_scratch_folder_is_exported_before_any_question(self):
        """A child started before the parent ever asked for its datas folder must still inherit it."""
        self.assertEqual(os.environ.get(paths.DATA_DIRECTORY_VARIABLE), str(paths._TEST_SCRATCH[0]))

    def test_a_batch_journal_and_the_preferences_land_in_scratch(self):
        from retrorecomp import queue_state
        from retrorecomp.batch import BatchItem
        with tempfile.TemporaryDirectory() as folder:
            item = BatchItem(Path(folder) / 'a.sms', 'a', 'sms', 'a' * 64)
            journal = queue_state.BatchJournal.create(paths.data_directory() / 'pending-batches', [item], Path(folder))
            try:
                self.assertFalse(reaches_real_data(journal.path))
            finally:
                journal.close()
                queue_state.recover(paths.data_directory() / 'pending-batches')
        paths.update_preferences(lambda latest: dict(latest, output=str(paths.data_directory() / 'Games')))
        self.assertTrue((paths.data_directory() / 'settings' / 'Retro-Recomp.json').is_file())
        self.assertFalse(reaches_real_data(paths.data_directory() / 'settings' / 'Retro-Recomp.json'))


if __name__ == '__main__':
    unittest.main()
