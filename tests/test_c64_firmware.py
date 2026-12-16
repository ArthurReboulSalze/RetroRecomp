"""The Commodore 64 firmware recogniser (retrorecomp/c64_firmware.py) on made-up bytes: the digest tables are patched with the SHA-1 of
the test's own files, so no ROM and no byte of one is needed."""
from __future__ import annotations

import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from retrorecomp import c64_firmware

KERNAL = b'K' * 8192
BASIC = b'B' * 8192
CHARS = b'C' * 4096
DANISH = b'D' * 4096
LOW = b'L' * 8192
HIGH = b'H' * 8192
DRIVE_II = b'I' * 16384


REAL_DIGESTS = dict(c64_firmware.DIGESTS)         # the tables as written, before any test patches them
REAL_HALVES = dict(c64_firmware.HALVES)


def sha1(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()


TABLE = {
    sha1(KERNAL): ('c64_kernal', 'made-up KERNAL', 0),
    sha1(BASIC): ('c64_basic', 'made-up BASIC', 0),
    sha1(CHARS): ('c64_chars', 'made-up characters', 0),
    sha1(DANISH): ('c64_chars', 'made-up Danish (national: some letters differ)', 1),
    sha1(LOW + HIGH): ('c64_drive', 'made-up 1541', 0),
    sha1(DRIVE_II): ('c64_drive', 'made-up 1541-II', 1),
}
HALVES = {sha1(LOW): ('low ($C000)', 0), sha1(HIGH): ('high ($E000)', 1)}


class Folder(unittest.TestCase):
    def setUp(self):
        self._folder = tempfile.TemporaryDirectory()
        self.addCleanup(self._folder.cleanup)
        self.folder = Path(self._folder.name)
        for patcher in (mock.patch.dict(c64_firmware.DIGESTS, TABLE, clear=True), mock.patch.dict(c64_firmware.HALVES, HALVES, clear=True)):
            patcher.start()
            self.addCleanup(patcher.stop)
        c64_firmware._folder_halves.cache_clear()
        self.addCleanup(c64_firmware._folder_halves.cache_clear)

    def put(self, name: str, data: bytes, folder: Path | None = None) -> Path:
        path = (folder or self.folder) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path


class Identify(Folder):
    def test_each_file_by_content_not_name(self):
        for data, option in ((KERNAL, 'c64_kernal'), (BASIC, 'c64_basic'), (CHARS, 'c64_chars'), (DRIVE_II, 'c64_drive')):
            found = c64_firmware.identify(self.put('whatever.bin', data))
            self.assertEqual((found.option, found.data, found.sha256), (option, data, hashlib.sha256(data).hexdigest()))
        self.assertEqual(c64_firmware.identify(self.put('kernal.rom', BASIC)).option, 'c64_basic')

    def test_unknown_or_damaged_files_are_not_used(self):
        for name, data in (('a', b'X' * 8192), ('b', KERNAL[:-1]), ('c', KERNAL + b'\0'), ('d', b''), ('e', b'Z' * 4096), ('f', b'Y' * 16384),
                           ('g', bytes(8192))):
            self.assertIsNone(c64_firmware.identify(self.put(name, data)), name)
        self.assertEqual(c64_firmware.identify_all(self.put('h', b'X' * 8191)), [])
        self.assertIsNone(c64_firmware.identify(self.folder / 'missing'))
        self.assertIsNone(c64_firmware.identify(self.folder))

    def test_a_flipped_byte_is_refused(self):
        self.assertIsNone(c64_firmware.identify(self.put('k', KERNAL[:-1] + b'L')))

    def test_the_real_tables_are_well_formed(self):
        real = type('Real', (), {'DIGESTS': REAL_DIGESTS, 'HALVES': REAL_HALVES, 'OPTIONS': c64_firmware.OPTIONS})
        self.assertEqual(len(real.DIGESTS), 6)
        self.assertTrue(all(len(k) == 40 and set(k) <= set('0123456789abcdef') for k in [*real.DIGESTS, *real.HALVES]))
        self.assertEqual({v[0] for v in real.DIGESTS.values()}, set(real.OPTIONS))
        self.assertEqual(sorted(v[1] for v in real.HALVES.values()), [0, 1])
        self.assertEqual(real.DIGESTS['1d503e56df85a62fee696e7618dc5b4e781df1bb'][0], 'c64_kernal')
        self.assertEqual(real.DIGESTS['41b2ee311b022980144cf8abbf74c00494f34265'][2], 1)
        self.assertIn('national', real.DIGESTS['41b2ee311b022980144cf8abbf74c00494f34265'][1])


class National(Folder):
    def test_named_with_a_lower_rank(self):
        found = c64_firmware.identify(self.put('chargen-danish.rom', DANISH))
        self.assertEqual((found.option, found.rank, found.national), ('c64_chars', 1, True))
        self.assertIn('some letters differ', found.label)
        self.assertFalse(c64_firmware.identify(self.put('std.bin', CHARS)).national)

    def test_used_only_when_the_player_gives_that_file(self):
        self.put('std.bin', CHARS)
        danish = self.put('danish.bin', DANISH)
        self.assertEqual(c64_firmware.own_firmware('c64_chars', danish).data, DANISH)
        self.put('k.rom', KERNAL)
        self.put('b.rom', BASIC)
        self.put('d.bin', DRIVE_II)
        self.assertEqual(c64_firmware.firmware_set(self.folder)['c64_chars'].data, CHARS)
        only = self.folder / 'only'
        for name, data in (('k.rom', KERNAL), ('b.rom', BASIC), ('dan.bin', DANISH), ('d.bin', DRIVE_II)):
            self.put(name, data, only)
        with self.assertRaises(ValueError) as caught:
            c64_firmware.firmware_set(only)
        self.assertIn('character ROM', str(caught.exception))
        found = c64_firmware.firmware_set({'c64_kernal': only / 'k.rom', 'c64_basic': only / 'b.rom', 'c64_chars': only / 'dan.bin',
                                           'c64_drive': only / 'd.bin'})
        self.assertTrue(found['c64_chars'].national)


class Halves(Folder):
    def test_given_the_low_half_the_high_one_is_found_by_content(self):
        low = self.put('a.bin', LOW)
        self.put('zz.bin', HIGH)
        for decoy in range(5):
            self.put(f'decoy{decoy}.bin', bytes([decoy]) * 8192)
        found = c64_firmware.identify(low)
        self.assertEqual((found.option, found.rank, found.data), ('c64_drive', 0, LOW + HIGH))
        self.assertEqual(found.sha256, hashlib.sha256(LOW + HIGH).hexdigest())
        self.assertIn('a.bin', found.label)
        self.assertIn('zz.bin', found.label)

    def test_given_the_high_half_the_low_half_still_comes_first(self):
        self.put('first.bin', HIGH)
        found = c64_firmware.identify(self.folder / 'first.bin')
        self.assertIsNone(found)               # no other half beside it
        self.put('last.bin', LOW)
        c64_firmware._folder_halves.cache_clear()
        self.assertEqual(c64_firmware.identify(self.folder / 'first.bin').data, LOW + HIGH)

    def test_two_lows_or_two_highs_do_not_make_a_drive(self):
        low = self.put('a.bin', LOW)
        self.put('b.bin', LOW[:-1] + b'x')
        self.put('c.bin', LOW)
        self.assertIsNone(c64_firmware.identify(low))

    def test_the_halves_must_be_in_the_same_folder(self):
        low = self.put('a.bin', LOW)
        self.put('b.bin', HIGH, self.folder / 'elsewhere')
        self.assertIsNone(c64_firmware.identify(low))

    def test_a_joined_pair_that_is_not_in_the_table_still_answers_with_its_own_label(self):
        with mock.patch.dict(c64_firmware.DIGESTS, {k: v for k, v in TABLE.items() if v[0] != 'c64_drive'}, clear=True):
            low = self.put('a.bin', LOW)
            self.put('b.bin', HIGH)
            found = c64_firmware.identify(low)
            self.assertEqual((found.option, found.data), ('c64_drive', LOW + HIGH))

    def test_the_sixteen_kb_files_are_whole(self):
        found = c64_firmware.identify(self.put('whole.bin', LOW + HIGH))
        self.assertEqual((found.option, found.rank, len(found.data)), ('c64_drive', 0, 16384))
        self.assertEqual(c64_firmware.identify(self.put('two.bin', DRIVE_II)).rank, 1)


class C64C(Folder):
    def test_one_file_answers_both_options(self):
        path = self.put('251913-01.bin', BASIC + KERNAL)
        found = {f.option: f for f in c64_firmware.identify_all(path)}
        self.assertEqual(set(found), {'c64_basic', 'c64_kernal'})
        self.assertEqual(found['c64_basic'].data, BASIC)
        self.assertEqual(found['c64_kernal'].data, KERNAL)
        self.assertIn('C64C', found['c64_kernal'].label)
        self.assertEqual(c64_firmware.own_firmware('c64_kernal', path).data, KERNAL)
        self.assertEqual(c64_firmware.own_firmware('c64_basic', path).data, BASIC)
        self.assertIsNotNone(c64_firmware.identify(path))

    def test_the_order_matters_and_both_halves_must_be_known(self):
        for name, data in (('swapped', KERNAL + BASIC), ('half', BASIC + b'x' * 8192), ('other', b'x' * 8192 + KERNAL),
                           ('twice', BASIC + BASIC), ('chars', CHARS + CHARS + CHARS + CHARS)):
            self.assertEqual(c64_firmware.identify_all(self.put(name, data)), [], name)

    def test_the_set_can_use_one_file_for_two_options(self):
        c64c = self.put('rom.bin', BASIC + KERNAL)
        found = c64_firmware.firmware_set({'c64_kernal': c64c, 'c64_basic': c64c, 'c64_chars': self.put('c.bin', CHARS),
                                           'c64_drive': self.put('d.bin', DRIVE_II)})
        self.assertEqual([f.option for f in found.values()], list(c64_firmware.OPTIONS))
        self.assertEqual(found['c64_kernal'].data, KERNAL)
        self.assertEqual(c64_firmware.firmware_set(self.folder)['c64_basic'].data, BASIC)


class Own(Folder):
    def test_empty_field_and_wrong_option(self):
        with self.assertRaises(ValueError) as caught:
            c64_firmware.own_firmware('c64_kernal', '')
        self.assertIn('KERNAL', str(caught.exception))
        with self.assertRaises(ValueError):
            c64_firmware.own_firmware('c64_nothing', 'x')

    def test_a_file_for_another_option_says_what_it_is(self):
        with self.assertRaises(ValueError) as caught:
            c64_firmware.own_firmware('c64_kernal', self.put('basic.rom', BASIC))
        self.assertIn('made-up BASIC', str(caught.exception))
        self.assertIn('basic.rom', str(caught.exception))
        with self.assertRaises(ValueError) as caught:
            c64_firmware.own_firmware('c64_chars', self.put('junk.bin', b'J' * 4096))
        self.assertIn('junk.bin', str(caught.exception))
        self.assertIn('4 KiB', str(caught.exception))
        with self.assertRaises(ValueError):
            c64_firmware.own_firmware('c64_drive', self.folder / 'gone.bin')

    def test_the_right_file(self):
        self.assertEqual(c64_firmware.own_firmware('c64_basic', self.put('b', BASIC)).label, 'made-up BASIC')


class WholeSet(Folder):
    def files(self):
        return {'c64_kernal': self.put('k', KERNAL), 'c64_basic': self.put('b', BASIC), 'c64_chars': self.put('c', CHARS),
                'c64_drive': self.put('d', LOW + HIGH)}

    def test_four_firmware(self):
        found = c64_firmware.firmware_set(self.files())
        self.assertEqual(list(found), list(c64_firmware.OPTIONS))
        self.assertEqual([f.data for f in found.values()], [KERNAL, BASIC, CHARS, LOW + HIGH])

    def test_each_missing_one_is_named(self):
        files = self.files()
        files['c64_kernal'] = None
        del files['c64_drive']
        with self.assertRaises(ValueError) as caught:
            c64_firmware.firmware_set(files)
        message = str(caught.exception)
        self.assertIn('KERNAL', message)
        self.assertIn('1541', message)
        self.assertNotIn('BASIC ROM', message)
        with self.assertRaises(ValueError) as caught:
            c64_firmware.firmware_set({})
        self.assertEqual(sum(word in str(caught.exception) for word in ('KERNAL', 'BASIC', 'character', '1541')), 4)

    def test_a_wrong_file_is_named_with_its_file(self):
        files = self.files()
        files['c64_chars'] = self.put('oops.bin', b'O' * 4096)
        with self.assertRaises(ValueError) as caught:
            c64_firmware.firmware_set(files)
        self.assertIn('oops.bin', str(caught.exception))

    def test_a_folder(self):
        for name, data in (('x1', KERNAL), ('x2', BASIC), ('x3', CHARS), ('x4', LOW), ('x5', HIGH), ('x6', b'unrelated'), ('x7', DRIVE_II)):
            self.put(name, data)
        found = c64_firmware.firmware_set(self.folder)
        self.assertEqual(found['c64_drive'].rank, 0)       # the best rank wins
        self.assertEqual(found['c64_drive'].data, LOW + HIGH)
        with self.assertRaises(ValueError) as caught:
            c64_firmware.firmware_set(self.folder / 'nothing')
        self.assertIn('nothing', str(caught.exception))


class SearchShape(Folder):
    def test_a_check_for_firmware_search_can_be_written_from_identify_all(self):
        """firmware_search wants a list of (option, label, (rank,), sha256) a file; a C64C file gives two."""
        def check(path):
            return [(f.option, f.label, (f.rank,), f.sha256) for f in c64_firmware.identify_all(path)]
        self.assertEqual(len(check(self.put('a', BASIC + KERNAL))), 2)
        self.assertEqual(check(self.put('b', KERNAL))[0][:3], ('c64_kernal', 'made-up KERNAL', (0,)))
        self.assertEqual(check(self.put('c', b'?' * 8192)), [])


if __name__ == '__main__':
    unittest.main()
