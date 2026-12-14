"""Files fetched one by one from a pinned revision (retrorecomp/pinned_files.py), with no network."""
import errno
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from retrorecomp import pinned_files, sh2_core, sys32_mame, updater

DATA = {'a.bin': b'first', 'sub/b.bin': b'second'}
FILES = {name: (len(data), hashlib.sha256(data).hexdigest()) for name, data in DATA.items()}


class PinnedFileTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name) / 'pin'
        self.said = []
        self.asked = []

    def fetch(self, served=DATA, error=None, **more):
        def download(url, destination, size, digest, limit, mismatch, **options):
            name = url.removeprefix('https://pin/')
            self.asked.append(name)
            if error:
                raise error
            if hashlib.sha256(served[name]).hexdigest() != digest:
                raise ValueError(mismatch)
            destination.write_bytes(served[name])

        with patch.object(updater, 'download_pinned', download):
            return pinned_files.fetch(self.folder, 'https://pin/', FILES, emit=self.said.append, announce='Fetching.',
                                      offline='Not fetched ({cause}): try again once online.', mismatch='{name}: not it.', **more)

    def test_the_missing_files_only_and_nothing_once_they_are_there(self):
        self.assertEqual(self.fetch(), self.folder)
        self.assertEqual((self.asked, self.said), (['a.bin', 'sub/b.bin'], ['Fetching.']))
        self.assertEqual((self.folder / 'sub' / 'b.bin').read_bytes(), b'second')
        self.fetch(error=AssertionError('nothing to fetch'))
        self.assertEqual(len(self.said), 1)
        (self.folder / 'a.bin').write_bytes(b'other')
        self.fetch()
        self.assertEqual(self.asked[2:], ['a.bin'])

    def test_offline_and_wrong_bytes_are_said_in_the_player_s_words_and_leave_nothing(self):
        with self.assertRaisesRegex(ValueError, r'Not fetched \(UpdateConnectionError\): try again once online\.'):
            self.fetch(error=updater.UpdateConnectionError('offline'))
        with self.assertRaisesRegex(ValueError, r'^a\.bin: not it\. Nothing of it was kept: try again later\.$'):
            self.fetch(served={**DATA, 'a.bin': b'wrong'})
        with self.assertRaisesRegex(ValueError, r'^a\.bin: not it\. \(refused\) Nothing of it was kept.*Choose your own\.$'):
            self.fetch(problem=lambda name, data: 'refused', instead=' Choose your own.')
        self.assertEqual(self.left(), [])

    def left(self):
        return [path.name for path in self.folder.rglob('*') if path.is_file() and path.name != 'entry.lock']

    def test_a_full_disk_is_not_told_as_being_offline(self):
        full = OSError(errno.ENOSPC, 'No space left on device')
        with self.assertRaisesRegex(ValueError, r'^Could not write .*a\.bin: No space left on device\. Free some disk space'):
            self.fetch(error=full)
        self.assertEqual(self.left(), [])

    def test_the_32x_and_system_32_say_they_need_the_network(self):
        for module, words in ((sh2_core, 'SH-2 core of the 32X'), (sys32_mame, 'V60 and V25 cores')):
            with self.subTest(words), patch.object(module, 'directory', return_value=self.folder / words[:2]), \
                    patch.object(updater, 'download_pinned', side_effect=updater.UpdateConnectionError('offline')):
                with self.assertRaisesRegex(ValueError, words + '.*try again once online'):
                    module.fetch(emit=self.said.append)


if __name__ == '__main__':
    unittest.main()
