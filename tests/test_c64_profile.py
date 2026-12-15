"""The Commodore 64's profile: which files are its own, and what makes a conversion a different one. No ROM, no game."""
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest import mock
import zipfile

from retrorecomp import c64_firmware
from retrorecomp.systems import ConsoleMismatchError, get_profile, profile_for_path
from retrorecomp.systems.commodore_64 import FIRMWARE_OPTIONS

DISK = bytes(174848)


class ProfileTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.folder = Path(scratch.name)
        self.profile = get_profile('c64')

    def put(self, name, data):
        path = self.folder / name
        path.write_bytes(data)
        return path

    def test_its_disks_alone_zipped_and_listed(self):
        disk = self.put('Game.d64', DISK)
        with zipfile.ZipFile(self.folder / 'Game.zip', 'w') as bundle:
            bundle.writestr('Game (Disk 1).d64', DISK)
        playlist = self.put('Game.m3u', b'Game.d64\n')
        for path in (disk, self.folder / 'Game.zip', playlist):
            self.assertIs(profile_for_path(path), self.profile, path.name)

    def test_its_programs_and_not_an_atari_st_program(self):
        basic = self.put('Game.prg', bytes((1, 8)) + bytes(50))
        self.assertIs(profile_for_path(basic), self.profile)
        self.assertIsNone(self.profile.identify_path(self.put('Atari.prg', b'\x60\x1a' + bytes(200)), '.prg', None))
        self.assertIsNone(self.profile.identify_path(self.put('Empty.prg', b'\x01'), '.prg', None))
        self.assertIsNone(self.profile.identify_path(self.put('Tape.t64', bytes(300)), '.t64', None))
        self.assertIn('.prg', self.profile.extensions)
        self.assertIn('.t64', self.profile.extensions)

    def test_a_zip_of_something_else_is_not_claimed(self):
        with zipfile.ZipFile(self.folder / 'Other.zip', 'w') as bundle:
            bundle.writestr('Game.d64', DISK)
            bundle.writestr('readme.txt', b'x')
        self.assertIsNone(self.profile.identify_path(self.folder / 'Other.zip', '.zip', None))

    def test_another_machine_chosen_is_said(self):
        with self.assertRaises(ConsoleMismatchError):
            self.profile.identify_path(self.put('Game.d64', DISK), '.d64', 'atarist')

    def test_a_rom_or_a_start_command_changes_the_request_and_a_path_does_not(self):
        rom, other = self.put('a.rom', b'\1' * 8192), self.put('b.rom', b'\2' * 8192)
        twin = self.put('c.rom', b'\1' * 8192)
        table = {hashlib.sha1(path.read_bytes()).hexdigest(): ('c64_kernal', path.name, 0) for path in (rom, other)}
        item = mock.Mock(path=self.put('Game.d64', DISK))

        def identity(**options):
            settings = {name: options.get(name) for name in FIRMWARE_OPTIONS}
            self.profile.request_identity(item, options, settings)
            return settings
        with mock.patch.object(c64_firmware, 'DIGESTS', table):
            first = identity(c64_kernal=str(rom))
            self.assertEqual(first, identity(c64_kernal=str(twin)))
            self.assertNotEqual(first, identity(c64_kernal=str(other)))
            self.assertNotIn(str(self.folder), repr(first))
            self.put('Game.start.txt', b'load"other",8,1')
            self.assertNotEqual(first, identity(c64_kernal=str(rom)))

    def test_the_report_says_what_a_play_leaves(self):
        """Without this section the batch writes no receipt, and the game is converted again every time (seen on 13 December 2026)."""
        import inspect
        from retrorecomp import c64_conversion
        self.assertIn("'runtime_feedback': feedback", inspect.getsource(c64_conversion.convert))


if __name__ == '__main__':
    unittest.main()
