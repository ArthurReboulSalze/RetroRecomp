"""An Amiga install read from a hard-disk image (.hdf) the same way as from its LHA archive, on files written by the test itself
(no game, no ROM)."""
import hashlib
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from retrorecomp import amiga, amiga_hdf, amiga_media, amiga_whdload
from retrorecomp.core import ConversionError
from retrorecomp.systems import UnsupportedConsoleError, get_profile, profile_for_path
from tests.test_amiga_hdf import Volume
from tests.test_amiga_lha import level1
from tests.test_amiga_whdload import hunk_file, slave_code


def icon(*tooltypes):
    """The strings of an icon in icon.library's framing (32-bit length, the text, a NUL), after a header of zeros."""
    texts = [text.encode('latin-1') + b'\0' for text in ('WHDLoad',) + tooltypes]
    return bytes(78) + b''.join(struct.pack('>I', len(text)) + text for text in texts)


SLAVE = hunk_file(slave_code())


def volume(name='Superfrog', slave=SLAVE, files=(), dos=b'DOS\x00'):
    v = Volume(name, blocks=600, dos=dos)
    v.add('game.slave', slave)
    v.add('data/Disk.1', b'\x01' * 64)
    for path, data in files:
        v.add(path, data)
    return v.image()


class MediaTests(unittest.TestCase):
    def test_the_reader_is_chosen_from_the_bytes(self):
        self.assertEqual(amiga_media.kind(volume()), 'hdf')
        archive = level1('Game/Game.Slave', SLAVE) + b'\x00'
        self.assertEqual(amiga_media.kind(archive), 'lha')
        (member,) = amiga_media.members(archive)
        self.assertEqual(amiga_media.extract(archive, member), SLAVE)

    def test_the_launcher_slave_takes_back_the_name_its_icon_gives(self):
        blob = volume(files=(('Superfrog.info', icon('SLAVE=Superfrog.Slave', 'CUSTOM1=3')), ('ReadMe.info', icon())))
        names = [m.name for m in amiga_media.members(blob)]
        self.assertIn('Superfrog/Superfrog.Slave', names)
        self.assertNotIn('Superfrog/game.slave', names)
        slave = next(m for m in amiga_media.members(blob) if m.name == 'Superfrog/Superfrog.Slave')
        self.assertEqual(amiga_media.extract(blob, slave), SLAVE)
        install = amiga_whdload.install(blob)
        self.assertEqual((install.slave_path, install.data_dir, sorted(install.files)),
                         ('Superfrog/Superfrog.Slave', 'Superfrog/data', ['Disk.1']))
        self.assertEqual(amiga_whdload.custom_options(blob, install), (3, 0, 0, 0, 0))

    def test_the_intro_named_game_slave_lets_the_install_s_own_slave_be_chosen(self):
        # 3D Pool, Lemmings 2, Walker: the launcher's slave is the intro, the game's own slave keeps its name.
        intro = hunk_file(slave_code(version=10))
        blob = volume('Pool', slave=intro, files=(('Pool.Slave', SLAVE), ('Pool.info', icon('SLAVE=Pool.Slave')),
                                                  ('Intro.info', icon('SLAVE=Intro.Slave'))))
        self.assertEqual(sorted(m.name for m in amiga_media.members(blob) if m.name.lower().endswith('.slave')),
                         ['Pool/Intro.Slave', 'Pool/Pool.Slave'])
        self.assertEqual(amiga_whdload.install(blob).slave_path, 'Pool/Pool.Slave')

    def test_one_name_written_in_two_cases_gives_the_same_name_at_every_read(self):
        blob = volume(files=(('B.info', icon('SLAVE=Superfrog.slave')), ('A.info', icon('SLAVE=Superfrog.Slave'))))
        self.assertIn('Superfrog/Superfrog.Slave', [m.name for m in amiga_media.members(blob)])

    def test_without_a_single_missing_name_the_launcher_slave_keeps_its_name(self):
        for files in ((), (('A.info', icon('SLAVE=A.Slave')), ('B.info', icon('SLAVE=B.Slave'))),
                      (('X.info', icon('SLAVE=Dir/X.Slave')),)):
            with self.subTest(files=[name for name, _ in files]):
                names = [m.name for m in amiga_media.members(volume(files=files))]
                self.assertIn('Superfrog/game.slave', names)


class HdfInputTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        available = patch('retrorecomp.amiga.converter_available', return_value=True)
        available.start()
        self.addCleanup(available.stop)

    def write(self, blob, name='Superfrog_v1.0.hdf'):
        path = self.folder / name
        path.write_bytes(blob)
        return path

    def test_an_hdf_holding_an_install_is_the_amigas_with_the_identity_of_the_file(self):
        blob = volume(files=(('Superfrog.info', icon('SLAVE=Superfrog.Slave')),))
        path = self.write(blob)
        self.assertIs(profile_for_path(path), get_profile('amiga'))
        read = get_profile('amiga').read_rom(path)
        self.assertEqual(read.sha256, hashlib.sha256(blob).hexdigest())
        self.assertEqual((read.slave_path, read.title), ('Superfrog/Superfrog.Slave', 'Synthetic Game'))
        self.assertEqual(read.metadata()['format'], 'whdload-hdf')
        self.assertEqual(read.data(), blob)

    def test_an_hdf_the_reader_refuses_says_why(self):
        for blob, reason in ((volume(dos=b'DOS\x01'), 'FFS'), (b'RDSK' + bytes(4096), 'RDB')):
            with self.subTest(reason):
                path = self.write(blob)
                with self.assertRaisesRegex(UnsupportedConsoleError, reason):
                    profile_for_path(path)
                with self.assertRaisesRegex(ConversionError, reason):
                    amiga.read_input(path)

    def test_a_damaged_block_refuses_the_image_with_the_file_name(self):
        blob = bytearray(volume())
        v = Volume('Superfrog', blocks=600)
        v.add('game.slave', SLAVE)
        header = v.add('data/Disk.1', b'\x01' * 64)
        blob[v.headers[header][4][0] * 512 + 40] ^= 4
        path = self.write(bytes(blob))
        with self.assertRaisesRegex(UnsupportedConsoleError, 'data block .* of data/Disk.1'):
            profile_for_path(path)

    def test_a_whole_hard_disk_is_refused_by_its_size_and_never_read(self):
        path = self.folder / 'Workbench.hdf'
        path.write_bytes(volume())
        with patch.object(amiga, 'MAX_ARCHIVE_BYTES', path.stat().st_size - 1), \
                patch.object(Path, 'read_bytes', side_effect=AssertionError('read whole')):
            self.assertIsNone(amiga.slave_member(path))
            self.assertEqual(amiga.variants(path), [])
            self.assertIn('Workbench.hdf is larger than an Amiga floppy install', amiga.no_install_reason(path))

    def test_an_hdf_without_a_slave_is_refused_as_no_install(self):
        v = Volume('Empty', blocks=200)
        v.add('s/startup-sequence', b'Game\n')
        with self.assertRaisesRegex(UnsupportedConsoleError, 'holds no WHDLoad slave'):
            profile_for_path(self.write(v.image()))


if __name__ == '__main__':
    unittest.main()
