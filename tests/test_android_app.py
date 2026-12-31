"""The Android app's own file (android_app.py) and the window's three requests about it (ui_bridge_phone.py): from a local file alone, never the
network, in a folder of the test's own."""
import hashlib
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from retrorecomp import __version__, android_app, android_kit, updater
from tests.bridge_host import bridge, events

DATA = b'an authored file, not an app'


class AppFolder(unittest.TestCase):
    """A data folder and a local file that stands for the app; the phone's games can be made. A download would fail the test."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.source = self.root / 'trial.apk'
        self.source.write_bytes(DATA)
        for target in (patch.dict(os.environ, {'RETRO_RECOMP_DATA_DIR': str(self.root / 'datas'), android_app.FILE_VARIABLE: str(self.source)}),
                       patch.object(android_kit, 'available', return_value=True),
                       patch.object(updater, '_open_release_url', side_effect=AssertionError('the network'))):
            target.start()
            self.addCleanup(target.stop)
        self.place = self.root / 'datas/android-app' / android_app.NAME


class FileTests(AppFolder):
    def test_it_can_be_had_only_when_it_is_published_or_named_and_its_games_can_be_made(self):
        self.assertTrue(android_app.available())
        with patch.object(android_kit, 'available', return_value=False):
            self.assertFalse(android_app.available())
        with patch.object(android_app, 'SHA256', ''), patch.dict(os.environ, {android_app.FILE_VARIABLE: str(self.root / 'none.apk')}):
            self.assertFalse(android_app.available(), 'a name without a file')
        os.environ.pop(android_app.FILE_VARIABLE)
        self.assertTrue(android_app.available(), 'published with 1.20.0')
        with patch.object(android_app, 'SHA256', 'a' * 64):
            self.assertTrue(android_app.available())
        with patch.object(android_app, 'SHA256', ''), self.assertRaises(updater.ToolInstallError):
            android_app.get()

    def test_a_published_app_has_its_hash_and_its_size(self):
        self.assertEqual(bool(android_app.SHA256), bool(android_app.BYTES))

    def test_its_address_is_this_converters_own_release(self):
        self.assertEqual(android_app.address(), f'https://github.com/{updater.REPOSITORY}/releases/download/v{__version__}/{android_app.NAME}')

    def test_the_local_file_is_copied_alone_in_its_folder(self):
        told = []
        self.assertFalse(android_app.here())
        self.assertEqual(android_app.get(lambda done, total: told.append((done, total))), self.place)
        self.assertEqual((self.place.read_bytes(), [path.name for path in self.place.parent.iterdir()], told), (DATA, [android_app.NAME], [(len(DATA), len(DATA))]))
        self.assertTrue(android_app.here())
        told.clear()
        self.assertEqual((android_app.get(lambda *how: told.append(how)), told), (self.place, []), 'it is there: nothing is copied again')

    def test_a_local_file_that_changes_while_it_is_read_is_not_taken(self):
        import hashlib
        measured = (len(DATA), hashlib.sha256(DATA).hexdigest())
        with patch.object(android_app, 'wanted', return_value=measured):
            self.source.write_bytes(DATA + b'built again meanwhile')
            with self.assertRaises(updater.ToolInstallError):
                android_app.get()
        self.assertEqual(list(self.place.parent.iterdir()), [], 'neither the app nor a part of it is left')

    def test_another_one_in_its_place_is_not_it_and_is_replaced(self):
        self.place.parent.mkdir(parents=True)
        self.place.write_bytes(DATA[::-1])
        self.assertFalse(android_app.here())
        with self.assertRaises(InterruptedError):
            android_app.get(stopped=lambda: True)
        self.assertEqual(self.place.read_bytes(), DATA[::-1], 'stopped: the older one stays')
        android_app.get()
        self.assertEqual(self.place.read_bytes(), DATA)

    def test_the_published_one_goes_through_the_pinned_download(self):
        os.environ.pop(android_app.FILE_VARIABLE)

        def download(url, part, size, digest, limit, mismatch, *, stopped, progress):
            self.assertEqual((url, size, digest, limit >= size, stopped()), (android_app.address(), len(DATA), hashlib.sha256(DATA).hexdigest(), True, False))
            part.write_bytes(DATA[:9])
            if self.breaks:
                raise ValueError(mismatch)
            progress(9)
            part.write_bytes(DATA)
        told = []
        with patch.object(android_app, 'SHA256', hashlib.sha256(DATA).hexdigest()), patch.object(android_app, 'BYTES', len(DATA)), patch.object(updater, 'download_pinned', download):
            self.breaks = True
            with self.assertRaises(ValueError):
                android_app.get()
            self.assertEqual(list(self.place.parent.iterdir()), [], 'nothing of it stays')
            self.breaks = False
            self.assertEqual(android_app.get(lambda *how: told.append(how)), self.place)
            self.assertTrue(android_app.here())
        self.assertEqual(told, [(9, len(DATA))])


class BridgeTests(AppFolder):
    def setUp(self):
        super().setUp()
        self.owner = bridge(phone_stop=threading.Event())

    def test_the_window_is_told_whether_it_can_be_had(self):
        source = (Path(__file__).resolve().parents[1] / 'retrorecomp/ui_bridge.py').read_text(encoding='utf-8')
        self.assertIn("'phone_app': android_app.available()", source)
        self.assertIn("'phone_app_address': android_app.address() if android_app.available() else ''", source)
        self.assertEqual(self.owner.op_phone_app(), {'available': True, 'here': False, 'file': str(self.place), 'bytes': len(DATA)})
        os.environ.pop(android_app.FILE_VARIABLE)
        with patch.object(android_app, 'SHA256', ''):
            self.assertEqual(self.owner.op_phone_app(), {'available': False, 'here': False, 'file': '', 'bytes': 0})

    def test_it_is_fetched_and_the_window_hears_how_far(self):
        self.assertEqual(self.owner.op_phone_app_get(1), {'file': str(self.place)})
        self.assertEqual(events(self.owner, 'phone_app'), [{'number': 1, 'done': len(DATA), 'total': len(DATA)}])
        self.assertTrue(self.owner.op_phone_app()['here'])
        self.assertTrue(getattr(self.owner.op_phone_app_get, 'background', False), 'the requests behind it do not wait')

    def test_what_is_stopped_ends_and_the_next_one_goes_on(self):
        self.owner.op_phone_app_stop(1)             # it may come before its download has begun
        self.assertEqual(self.owner.op_phone_app_get(1), {'cancelled': True})
        self.assertFalse(self.place.exists())
        self.assertEqual(self.owner.op_phone_app_get(2), {'file': str(self.place)})
        self.owner.phone_stop.set()                 # the window closes
        self.place.unlink()
        self.assertEqual(self.owner.op_phone_app_get(3), {'cancelled': True})
        self.assertEqual(self.owner.lines, [])

    def test_a_failure_is_said_and_its_reason_logged(self):
        with patch.object(android_app, 'get', side_effect=updater.UpdateConnectionError()):
            self.assertEqual(self.owner.op_phone_app_get(1), {'said': 'setup_phone_failed'})
        with patch.object(android_app, 'get', side_effect=OSError('No space left on device')):
            self.assertEqual(self.owner.op_phone_app_get(2), {'said': 'setup_phone_failed'})
        self.assertEqual(self.owner.lines, ['Android app: UpdateConnectionError', 'Android app: No space left on device'])


if __name__ == '__main__':
    unittest.main()
