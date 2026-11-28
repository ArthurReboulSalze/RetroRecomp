"""Reviewed Master System / Game Gear dumps (retrorecomp/sega_dumps.py): the review wins over the header's region nibble.
No ROM: the dumps here are authored bytes with a 'TMR SEGA' header, reviewed for the test only."""
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from retrorecomp import core, sega_dumps
from retrorecomp.systems import ConsoleMismatchError, profile_for_path


def authored(region: int) -> bytes:
    data = bytearray(32768)
    data[0x7FF0:0x7FF8] = b'TMR SEGA'
    data[0x7FFF] = region << 4 | 0x0C
    return bytes(data)


class SegaDumpTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.data = authored(7)                      # a Game Gear nibble
        self.path = self.root / 'game.sms'
        self.path.write_bytes(self.data)

    def reviewed(self, console):
        return patch.dict(sega_dumps.CONSOLE, {hashlib.sha256(self.data).hexdigest(): {'console': console, 'why': 'test'}})

    def test_an_unreviewed_dump_follows_its_header(self):
        self.assertEqual(profile_for_path(self.path).id, 'gg')
        with self.assertRaises(core.ConversionError):
            core._read_rom(self.path, 'sms')

    def test_a_reviewed_dump_takes_the_reviewed_console_and_keeps_its_nibble(self):
        with self.reviewed('sms'):
            self.assertEqual(profile_for_path(self.path).id, 'sms')
            rom = core._read_rom(self.path, 'sms')
            self.assertEqual((rom.system_id, rom.region), ('sms', 7))
            with self.assertRaises(core.ConversionError):
                core._read_rom(self.path, 'gg')
            with self.assertRaises(ConsoleMismatchError):
                profile_for_path(self.path, 'gg')

    def test_the_review_holds_inside_a_zip_and_with_a_copier_header(self):
        archive = self.root / 'game.zip'
        with zipfile.ZipFile(archive, 'w') as out:
            out.writestr('game.sms', bytes(512) + self.data)
        with self.reviewed('sms'):
            self.assertEqual(profile_for_path(archive).id, 'sms')
            self.assertEqual(core._read_rom(archive, 'sms').system_id, 'sms')

    def test_every_entry_names_one_of_the_two_consoles(self):
        for sha256, entry in sega_dumps.CONSOLE.items():
            self.assertRegex(sha256, r'^[0-9a-f]{64}$')
            self.assertIn(entry['console'], ('sms', 'gg'))
            self.assertTrue(entry['why'])


if __name__ == '__main__':
    unittest.main()
