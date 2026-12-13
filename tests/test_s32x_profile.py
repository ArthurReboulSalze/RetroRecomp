"""Sega 32X (in development): the cartridge reader and the profile. Synthetic images only: no ROM, no firmware."""
import tempfile
import unittest
import zipfile
from pathlib import Path

from retrorecomp import build_cleanup, s32x, s32x_build, simulation_identity
from retrorecomp.core import ConversionError
from unittest.mock import patch

from retrorecomp.systems import ConsoleMismatchError, UnsupportedConsoleError, get_profile, profile_for_path
from retrorecomp.systems.registry import listed_profiles

SIZE = 0x80000


def image(*, size=SIZE, console=b'SEGA 32X', region=b'JUE', name=b'MARS CHECK MODE', words=None) -> bytearray:
    """A cartridge made of headers and zeros."""
    data = bytearray(size)
    data[0x100:0x110] = console.ljust(16)
    data[0x120:0x150] = b'AUTHORED TEST'.ljust(48)
    data[0x1F0:0x1F3] = region.ljust(3)
    data[0x3C0:0x3D0] = name.ljust(16)
    values = words or (0, 0x10000, 0, 0x2000, 0x06000140, 0x06000144, 0x06000000, 0x06000080)
    for index, value in enumerate(values):
        data[0x3D0 + 4 * index:0x3D4 + 4 * index] = value.to_bytes(4, 'big')
    return data


def words(**changes):
    names = ('version', 'source', 'destination', 'length', 'master', 'slave', 'master_vbr', 'slave_vbr')
    values = dict(zip(names, (0, 0x10000, 0, 0x2000, 0x06000140, 0x06000144, 0x06000000, 0x06000080)))
    values.update(changes)
    return tuple(values[name] for name in names)


class ModuleHeaderTests(unittest.TestCase):
    def test_the_fields_are_read(self):
        header = s32x.module_header(bytes(image()))
        self.assertEqual((header.name, header.source, header.destination, header.length), ('MARS CHECK MODE', 0x10000, 0, 0x2000))
        self.assertEqual(header.entries(), (0x06000140, 0x06000144))
        self.assertTrue(header.image_in_cartridge(SIZE))

    def test_the_name_and_the_console_field_are_not_the_test(self):
        # One cartridge writes its title in front of the header, another says "SEGA MEGA DRIVE".
        self.assertTrue(s32x.is_32x(bytes(image(name=b'A GAME TITLE'))))
        self.assertTrue(s32x.is_32x(bytes(image(console=b'SEGA MEGA DRIVE'))))

    def test_entries_may_be_in_the_cartridge(self):
        self.assertIsNotNone(s32x.module_header(bytes(image(words=words(master=0x02006010, slave=0x02006000)))))

    def test_impossible_addresses_are_refused(self):
        bad = dict(odd_entry=words(master=0x06000141), entry_outside=words(slave=0x06040000), entry_past_the_rom=words(master=0x02000000 + SIZE),
                   entry_zero=words(master=0), vbr_unaligned=words(master_vbr=0x06000002), image_too_long=words(length=0x40002),
                   image_past_sdram=words(destination=0x3F000, length=0x2000))
        for label, values in bad.items():
            with self.subTest(label):
                self.assertIsNone(s32x.module_header(bytes(image(words=values))))

    def test_a_copy_from_outside_the_cartridge_is_said(self):
        header = s32x.module_header(bytes(image(words=words(source=0x06000000, length=4))))
        self.assertFalse(header.image_in_cartridge(SIZE))

    def test_a_plain_mega_drive_image_and_a_short_one_are_not_a_32x(self):
        plain = bytearray(SIZE)
        plain[0x100:0x110] = b'SEGA MEGA DRIVE '
        self.assertFalse(s32x.is_32x(bytes(plain)))
        self.assertFalse(s32x.is_32x(bytes(image())[:0x700]))


class ReaderTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def write(self, data, name='Game.32x'):
        path = self.folder / name
        path.write_bytes(data)
        return path

    def test_a_cartridge_and_its_zip_are_the_same(self):
        data = bytes(image())
        plain = s32x.read_32x_rom(self.write(data))
        self.assertEqual((plain.system_id, plain.title, plain.standard), ('s32x', 'AUTHORED TEST', 'ntsc'))
        archive = self.folder / 'Game.zip'
        with zipfile.ZipFile(archive, 'w') as target:
            target.writestr('Game.32x', data)
        self.assertEqual(s32x.read_32x_rom(archive).sha256, plain.sha256)

    def test_the_standard_comes_from_the_header(self):
        for region, standard in ((b'A', 'pal'), (b'4', 'ntsc'), (b'JU', 'ntsc'), (b'F', 'ntsc'), (b'E', 'pal')):
            with self.subTest(region):
                self.assertEqual(s32x.read_32x_rom(self.write(bytes(image(region=region)))).standard, standard)

    def test_a_lone_e_is_europe_but_on_the_one_cartridge_of_two_regions(self):
        data = image(region=b'E')
        data[0x180:0x18e] = b'GM MK-84509-00'
        self.assertEqual((s32x.regions(bytes(data)), s32x.read_32x_rom(self.write(bytes(data))).standard), (0xE, 'ntsc'))
        self.assertEqual(s32x.regions(bytes(image(region=b'E'))), 8)

    def test_the_serial_memory_of_two_cartridges_is_known_and_no_other(self):
        for product, chip in ((b'GM T-8104B -00', ('24C04', 512)), (b'GM T-8102B -00', ('X24C02', 256)), (b'GM T-9999B -00', (None, 0))):
            data = image()
            data[0x180:0x18e] = product
            data[0x1b0:0x1bc] = b'RA\xe8\x40' + (0x200001).to_bytes(4, 'big') * 2
            memory = s32x.save_memory(s32x.read_32x_rom(self.write(bytes(data))))
            with self.subTest(product):
                self.assertEqual((memory['kind'], memory['chip'], memory['bytes'], memory['implemented']), ('eeprom', *chip, chip[0] is not None))
            if chip[0]:
                self.assertIn(memory['chip'], s32x_build.EEPROM_KINDS)
                self.assertIn(memory['wiring'], s32x_build.EEPROM_WIRINGS)

    def test_a_file_without_the_headers_or_too_large_is_refused(self):
        with self.assertRaises(ConversionError):
            s32x.read_32x_rom(self.write(bytes(SIZE)))
        with self.assertRaises(ConversionError):
            s32x.read_32x_rom(self.write(bytes(image(size=s32x.MAX_BYTES + 0x20000))))

    def test_the_file_is_not_changed(self):
        path = self.write(bytes(image()))
        before = (path.read_bytes(), path.stat().st_mtime_ns)
        s32x.read_32x_rom(path)
        self.assertEqual((path.read_bytes(), path.stat().st_mtime_ns), before)


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.profile = get_profile('s32x')

    def test_it_is_in_development_and_offered_nowhere(self):
        self.assertEqual((self.profile.status, self.profile.linux), ('experimental', 'pending'))
        self.assertTrue(self.profile.developer_only)
        self.assertFalse(self.profile.available())
        self.assertNotIn('s32x', [profile.id for profile in listed_profiles()])
        self.assertEqual(self.profile.feedback_kinds, frozenset())

    def test_a_file_without_a_module_header_is_not_converted(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'Game.32x'
            path.write_bytes(bytes(0x8000))
            with self.assertRaises(ConversionError):
                self.profile.convert(path, output=folder)

    def test_four_processors_four_counters(self):
        self.assertEqual([(cpu.arch, cpu.role) for cpu in self.profile.cpus],
                         [('m68000', 'main'), ('sh2', 'sub'), ('sh2', 'sub2'), ('z80', 'sound')])

    def test_a_match_compares_the_generated_code_of_a_real_build_folder(self):
        """`build_cleanup.report_project` gives s32x/<sha12>; the generated files are in its `project`. Without them the lobby would have nothing to compare."""
        files = ('steps/md_step_part0.c', 'generated/game_layout.c', 'md_z80_generated.c', 'md_step_semantics.h', 'm68000_state_helpers.h', 'retro_md_game.h', 'sh2/runs0.c', 'sh2/install.c',
                 's32x_game.h')
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / 'build'
            project = root / 's32x' / ('0' * 12) / 'project'
            for name in files:
                (project / name).parent.mkdir(parents=True, exist_ok=True)
                (project / name).write_text(name, encoding='ascii')
            with patch('retrorecomp.build_cleanup.build_root', return_value=root):
                found = build_cleanup.report_project('s32x', {'build_directory': str(project)})
            self.assertEqual(found, project.parent)
            self.assertEqual([name for name, _ in simulation_identity.source_entries(found, self.profile.simulation_sources)], sorted('project/' + name for name in files))

    def test_a_match_plays_the_delay_tier_and_seats_four_for_a_multitap_game(self):
        profile = self.profile
        self.assertEqual((profile.netplay_session, profile.netplay_rollback, profile.netplay_seats, profile.netplay_seats_ceiling, profile.netplay_portable), (True, False, 4, True, False))

    def test_a_32x_file_is_refused_with_its_reason(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'Game.32x'
            path.write_bytes(bytes(image()))
            with self.assertRaisesRegex(UnsupportedConsoleError, 'Unknown console'):       # nothing is announced to a player
                profile_for_path(path)
            with self.assertRaisesRegex(UnsupportedConsoleError, 'in development'):
                profile_for_path(path, 's32x')
            with patch.object(type(self.profile), 'available', return_value=True), self.assertRaises(ConsoleMismatchError):
                profile_for_path(path, 'snes')


if __name__ == '__main__':
    unittest.main()
