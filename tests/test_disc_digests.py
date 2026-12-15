"""A disc's digest by several threads and remembered between scans (retrorecomp/disc_digests.py): always the first reader's value."""
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from retrorecomp import batch, disc_digests, psx_disc  # noqa: F401  (batch binds the digest)
from retrorecomp.core import ConversionError
from tests.test_psx_chd import SECTOR, ChdTwins, write_chd


class Digests(unittest.TestCase):
    def setUp(self):
        ChdTwins.setUp(self)
        patcher = patch.object(disc_digests, '_store', return_value=self.dir / 'datas' / disc_digests.NAME)
        patcher.start()
        self.addCleanup(patcher.stop)

    def of(self, path, compute=None):
        disc = psx_disc.open_disc(path)
        try:
            return (compute or psx_disc.Disc.digest)(disc)
        finally:
            disc.close()

    def test_the_shared_reader_answers_through_here(self):
        self.assertIs(psx_disc.Disc.digest, disc_digests.digest)

    def test_several_threads_give_the_first_readers_digest(self):
        try:
            disc_digests.ensure_tool()
        except (ConversionError, OSError) as error:
            raise unittest.SkipTest(f'the disc reader cannot be built here: {error}')
        long = self.dir / 'long.chd'            # more parts than slots, tracks that end inside a hunk
        write_chd(long, [('MODE2_RAW', self.data * 40, 0), ('AUDIO', os.urandom(SECTOR) * 1501, 0), ('AUDIO', self.gap + self.audio, 150)])
        for path in (self.chd, long):
            for count in (1, 2, 7):
                with patch.object(disc_digests, 'threads', return_value=count):
                    fast = self.of(path, disc_digests.fast_digest)
                self.assertIsNotNone(fast)
                self.assertEqual(fast, self.of(path, disc_digests._SLOW), (path.name, count))
        self.assertEqual(self.of(self.chd), self.of(self.dir / 'g.cue'), 'and the CUE sheet it was made from')
        whole = long.read_bytes()
        long.write_bytes(whole[:len(whole) // 2])
        self.assertIsNone(self.of(long, disc_digests.fast_digest), 'a truncated file is left to the first reader, which names the fault')

    def test_without_the_tool_the_first_reader_answers(self):
        with patch.object(disc_digests, 'ensure_tool', side_effect=ConversionError('no tools')), \
                patch.object(disc_digests, '_unavailable', False), patch.object(disc_digests, '_SLOW', return_value='s' * 64):
            self.assertEqual(self.of(self.chd), 's' * 64)
        self.assertIsNone(self.of(self.dir / 'g.cue', disc_digests.fast_digest), 'a BIN is read as it is')

    def test_a_scan_remembers_a_disc_until_one_of_its_files_changes(self):
        with patch.object(disc_digests, 'fast_digest', return_value=None), \
                patch.object(disc_digests, '_SLOW', side_effect=['a' * 64, 'b' * 64, 'c' * 64]) as computed:
            with disc_digests.remembered():
                self.assertEqual([self.of(self.dir / 'g.cue') for _ in range(2)], ['a' * 64] * 2)
                os.utime(self.dir / 'g.bin', ns=(1, 1))
                self.assertEqual(self.of(self.dir / 'g.cue'), 'b' * 64, 'its BIN file changed')
            self.assertEqual(self.of(self.dir / 'g.cue'), 'c' * 64, 'a conversion reads what it converts')
            self.assertEqual(computed.call_count, 3)

    def test_a_new_reader_forgets_what_the_old_one_remembered(self):
        with patch.object(disc_digests, 'fast_digest', return_value=None), \
                patch.object(disc_digests, '_SLOW', side_effect=['a' * 64, 'b' * 64]), disc_digests.remembered():
            self.assertEqual(self.of(self.chd), 'a' * 64)
            with patch.object(disc_digests, 'REVISION', disc_digests.REVISION + 1):
                self.assertEqual(self.of(self.chd), 'b' * 64)

    def test_stop_never_reads_the_disc_again_the_slow_way(self):
        from retrorecomp.core import StopRequested
        with patch.object(disc_digests, '_runs', return_value=[(0, 1, 0)]), \
                patch.object(disc_digests, 'ensure_tool', side_effect=StopRequested()), patch.object(disc_digests, '_SLOW') as slow:
            with self.assertRaises(StopRequested):
                self.of(self.chd)
        slow.assert_not_called()

    def test_a_conversion_never_builds_the_reader(self):
        with patch.object(disc_digests, '_runs', return_value=[(0, 1, 0)]), \
                patch('retrorecomp.platforms.build_executable', return_value=self.dir / 'absent.exe'), \
                patch.object(disc_digests, '_build') as build:
            self.assertIsNone(self.of(self.chd, disc_digests.fast_digest))
            build.assert_not_called()

    def test_a_damaged_store_costs_only_the_reading(self):
        store = disc_digests._store()
        store.parent.mkdir()
        store.write_text('[1, 2', encoding='utf-8')
        with patch.object(disc_digests, 'fast_digest', return_value=None), patch.object(disc_digests, '_SLOW', return_value='a' * 64), \
                disc_digests.remembered():
            self.assertEqual(self.of(self.chd), 'a' * 64)
            self.assertEqual(self.of(self.chd), 'a' * 64)


if __name__ == '__main__':
    unittest.main()
