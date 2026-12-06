"""The Commodore Amiga profile recognises a WHDLoad install and refuses the rest, on a synthetic archive written by the test
(authored words, no game, no ROM, no Kickstart). Nothing here reads or writes the converter's settings."""
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from retrorecomp import amiga
from retrorecomp.core import ConversionError
from retrorecomp.systems import ConsoleMismatchError, UnsupportedConsoleError, get_profile, profile_for_path
from tests.test_amiga_lha import level0, level1, level2
from tests.test_amiga_whdload import hunk_file, slave_code


def install(*slaves, data=(('Game/data/Disk.1', b'\x01' * 64),), kick=None):
    """An archive of an install: each slave is a hunk file with a `WHDLOADS` header, then the data files."""
    blob = b''.join(level1(name, hunk_file(slave_code(kick=kick))) for name in slaves)
    return blob + b''.join(level1(name, content) for name, content in data) + b'\x00'


class ProfileTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        available = patch('retrorecomp.amiga.converter_available', return_value=True)
        available.start()
        self.addCleanup(available.stop)

    def write(self, blob, name='Synthetic.lha'):
        path = self.folder / name
        path.write_bytes(blob)
        return path

    def test_the_profile_says_what_it_is(self):
        profile = get_profile('amiga')
        self.assertEqual((profile.name, profile.status, profile.linux, profile.developer_only),
                         ('Commodore Amiga', 'supported', 'witnessed', False))   # the owner's G14 of 14 November 2026
        self.assertEqual(profile.extensions, ('.lha',))
        self.assertEqual([cpu.arch for cpu in profile.cpus], ['m68000'])
        a1200 = get_profile('a1200')
        self.assertEqual((a1200.name, a1200.status, a1200.linux, a1200.developer_only),
                         ('Commodore Amiga 1200', 'supported', 'witnessed', False))   # the owner's G14 of 16 November 2026

    def test_an_install_with_one_slave_is_the_amigas(self):
        path = self.write(install('Game/Game.Slave'))
        self.assertIs(profile_for_path(path), get_profile('amiga'))
        self.assertIs(profile_for_path(path, 'amiga'), get_profile('amiga'))
        self.assertEqual(amiga.slave_member(path), 'Game/Game.Slave')

    def test_another_header_level_and_the_extension_case_do_not_matter(self):
        for name, blob in (('level0.LHA', level0('Game.Slave', hunk_file(slave_code())) + b'\x00'),
                           ('level2.lha', level2('Game.Slave', hunk_file(slave_code()), 'Game') + b'\x00')):
            with self.subTest(name):
                self.assertIs(profile_for_path(self.write(blob, name)), get_profile('amiga'))

    def test_choosing_another_console_is_a_mismatch(self):
        path = self.write(install('Game/Game.Slave'))
        with self.assertRaises(ConsoleMismatchError) as caught:
            profile_for_path(path, 'x68')
        self.assertEqual(caught.exception.detected_system, 'amiga')

    def test_the_input_carries_the_identity_of_the_archive(self):
        blob = install('Game/Game.Slave')
        path = self.write(blob)
        read = get_profile('amiga').read_rom(path)
        self.assertEqual(read.sha256, hashlib.sha256(blob).hexdigest())
        self.assertEqual((read.size, read.title, read.slave_path), (len(blob), 'Synthetic Game', 'Game/Game.Slave'))
        self.assertEqual((read.slave_version, read.kickemu, read.base_mem, read.exp_mem), (17, False, 0x80000, 0x1000))
        self.assertEqual(read.game_key, read.sha256)
        self.assertEqual(read.data(), blob)
        self.assertEqual(read.metadata()['format'], 'whdload-lha')
        self.assertEqual(read.metadata()['slave'], 'Game/Game.Slave')

    def test_an_install_that_wants_a_kickstart_is_read_and_flagged(self):
        read = amiga.read_input(self.write(install('Game/Game.Slave', kick=('kick34005.A500',))))
        self.assertTrue(read.kickemu)

    def test_the_archive_is_checked_again_when_its_bytes_are_asked_for(self):
        path = self.write(install('Game/Game.Slave'))
        read = amiga.read_input(path)
        path.write_bytes(install('Game/Game.Slave', data=(('Game/data/Disk.1', b'\x02' * 64),)))
        with self.assertRaises(ConversionError):
            read.data()

    def test_an_archive_without_a_slave_is_not_an_amiga_install(self):
        path = self.write(install(data=(('Game/data/Disk.1', b'\x01' * 64), ('Game/ReadMe', b'text'))))
        self.assertIsNone(amiga.slave_member(path))
        with self.assertRaisesRegex(UnsupportedConsoleError, 'no WHDLoad slave'):
            profile_for_path(path)

    def test_two_slaves_are_refused_not_guessed(self):
        path = self.write(install('Game/One.Slave', 'Game/Two.Slave'))
        self.assertIsNone(amiga.slave_member(path))
        self.assertEqual(amiga.slave_members(path), ['Game/One.Slave', 'Game/Two.Slave'])
        with self.assertRaises(UnsupportedConsoleError):
            profile_for_path(path)
        with self.assertRaises(ConversionError):
            amiga.read_input(path)

    def test_the_game_slave_beside_its_intro_editor_or_helper_is_chosen_as_the_conversion_chooses(self):
        # The detection used to refuse every archive with two slaves while the install itself chose the game's: 25 archives of
        # a player's library (an Intro, an editor, a save-disk maker beside the game) were refused before the conversion ran.
        for helper in ('Game/Intro.Slave', 'Game/GameEditor.Slave', 'Game/getsavedisk.slave'):
            with self.subTest(helper):
                path = self.write(install(helper, 'Game/Game.Slave'))
                self.assertEqual(amiga.slave_member(path), 'Game/Game.Slave')
                self.assertIs(profile_for_path(path), get_profile('amiga'))
                self.assertEqual(amiga.read_input(path).slave_path, 'Game/Game.Slave')

    def test_the_same_slave_also_kept_in_the_data_folder_takes_the_one_in_the_install_folder(self):
        path = self.write(install('Game/data/Game.slave', 'Game/Game.Slave'))
        self.assertEqual(amiga.slave_member(path), 'Game/Game.Slave')
        self.assertIs(profile_for_path(path), get_profile('amiga'))
        self.assertEqual(amiga.read_input(path).slave_path, 'Game/Game.Slave')

    def test_two_slaves_named_as_the_folder_and_not_one_file_at_its_top_are_refused_not_guessed(self):
        for names in (('Game/a/Game.slave', 'Game/b/Game.slave'), ('Game/Game.Slave', 'Game/NTSC/Game.Slave')):
            with self.subTest(names):
                blob = (level1(names[0], hunk_file(slave_code())) + level1(names[1], hunk_file(slave_code(kick=None, version=16)))
                        + level1('Game/data/Disk.1', b'\x01' * 64) + b'\x00')
                path = self.write(blob)
                self.assertIsNone(amiga.slave_member(path))
                with self.assertRaisesRegex(UnsupportedConsoleError, 'holds several WHDLoad slaves'):
                    profile_for_path(path)
                with self.assertRaises(ConversionError):
                    amiga.read_input(path)

    def test_a_collection_of_games_is_refused_not_guessed(self):
        # A game and its data disk, or a series in one archive: no slave is named as the install's folder.
        path = self.write(install('Pack/Populous.Slave', 'Pack/Challenge.Slave'))
        self.assertIsNone(amiga.slave_member(path))
        with self.assertRaisesRegex(UnsupportedConsoleError, 'holds several WHDLoad slaves'):
            profile_for_path(path)
        with self.assertRaises(ConversionError):
            amiga.read_input(path)

    def test_the_game_is_found_however_the_install_is_packed(self):
        # A player's 3DPool and Bart archives (Discord, 4 December 2026) were refused: the rule asked only the archive's first
        # folder. The same install inside another folder, with its release in the folder's name or at the archive's root is chosen.
        for folder, archive in (('Games/Game', 'Synthetic.lha'), ('Game_v1.2_0621', 'Synthetic.lha'), ('Game (2 Disk)', 'Synthetic.lha'),
                                ('', 'Game.lha'), ('', 'Game_v1.2_0621.lha'), ('', 'Game (AGA).lha')):
            with self.subTest(folder=folder, archive=archive):
                prefix = folder + '/' if folder else ''
                path = self.write(install(prefix + 'Intro.Slave', prefix + 'Game.Slave', data=((prefix + 'data/Disk.1', b'\x01' * 64),)),
                                  archive)
                self.assertEqual(amiga.slave_member(path), prefix + 'Game.Slave')
                self.assertIs(profile_for_path(path), get_profile('amiga'))
                self.assertEqual(amiga.read_input(path).slave_path, prefix + 'Game.Slave')
                path.unlink()

    def test_a_collection_stays_refused_in_any_packing(self):
        for names, archive in ((('Games/Pack/One.Slave', 'Games/Pack/Two.Slave'), 'Synthetic.lha'),
                               (('One.Slave', 'Two.Slave'), 'Pack.lha'),
                               (('Games/One/One.Slave', 'Games/Two/Two.Slave'), 'Games.lha'),   # each named after its own folder
                               (('Vroom&DataDisk/Vroom.Slave', 'Vroom&DataDisk/DataDisk.Slave'), 'Vroom (Data Disks).lha')):
                               # a game and its data disk: the archive's name never settles a folder that names no slave
            with self.subTest(names):
                path = self.write(install(*names), archive)
                self.assertIsNone(amiga.slave_member(path))
                with self.assertRaises(UnsupportedConsoleError):
                    profile_for_path(path)
                path.unlink()

    def test_every_archive_chosen_before_keeps_its_slave(self):
        # The archive's first folder is asked first: a slave named as a folder deeper down does not make it two.
        path = self.write(install('Game/Game.Slave', 'Game/Tools/Tools.Slave'))
        self.assertEqual(amiga.slave_member(path), 'Game/Game.Slave')

    def test_an_archive_of_several_games_names_the_amiga_and_says_why_in_its_row(self):
        from retrorecomp.batch import identify
        path = self.write(install('Pack/Populous.Slave', 'Pack/Challenge.Slave'))
        with self.assertRaises(UnsupportedConsoleError) as caught:
            profile_for_path(path)
        self.assertEqual((caught.exception.detected_system, caught.exception.refusal), ('amiga', 'amiga_several_games'))
        item = identify(path)
        self.assertEqual((item.system, item.refusal, item.unknown), ('amiga', 'amiga_several_games', False))
        self.assertIn('holds several WHDLoad slaves', item.error)
        a1200 = self.folder / 'amiga1200'
        a1200.mkdir()
        moved = a1200 / path.name
        path.replace(moved)
        self.assertEqual(identify(moved).system, 'a1200')
        # An archive with no slave at all may be another machine's: it stays « Unknown console ».
        other = self.write(install(data=(('Game/ReadMe', b'text'),)), 'Other.lha')
        self.assertEqual((identify(other).system, identify(other).unknown), ('', True))

    def test_the_refusal_says_several_slaves_and_is_translated(self):
        # Archives that hold several games were refused with "holds no WHDLoad slave".
        from retrorecomp.i18n import STRINGS, log_text
        self.assertEqual(amiga.SEVERAL_SLAVES, STRINGS['amiga_several_slaves'][0])
        path = self.write(install('Game/One.Slave', 'Game/Two.Slave'))
        with self.assertRaises(UnsupportedConsoleError) as caught:
            profile_for_path(path)
        message = str(caught.exception)
        self.assertIn('holds several WHDLoad slaves (One.Slave, Two.Slave): one install per archive is expected.', message)
        self.assertNotIn('no WHDLoad slave', message)
        for language in ('en', 'fr', 'de', 'es', 'it', 'ja', 'ru', 'zh'):
            with self.subTest(language):
                shown = log_text(message, language)
                self.assertTrue(shown.startswith(path.name), shown)
                self.assertIn('One.Slave, Two.Slave', shown)
                self.assertNotIn('{log}', shown)
                if language != 'en':
                    self.assertNotIn('holds several', shown)

    def test_a_long_list_of_slaves_is_shortened(self):
        path = self.write(install(*(f'Game/S{n}.Slave' for n in range(5))))
        with self.assertRaises(UnsupportedConsoleError) as caught:
            profile_for_path(path)
        self.assertIn('(S0.Slave, S1.Slave, S2.Slave, …)', str(caught.exception))

    def test_a_file_that_is_not_an_archive_is_refused(self):
        path = self.write(b'not an LHA archive at all')
        self.assertIsNone(amiga.slave_member(path))
        with self.assertRaises(UnsupportedConsoleError):
            profile_for_path(path)

    def test_an_installation_without_the_amiga_files_refuses_the_extension(self):
        path = self.write(install('Game/Game.Slave'))
        with patch('retrorecomp.amiga.converter_available', return_value=False):
            with self.assertRaisesRegex(UnsupportedConsoleError, 'unavailable'):
                profile_for_path(path)


class AvailabilityTests(unittest.TestCase):
    def test_the_profile_is_offered_only_when_its_converter_files_are_installed(self):
        needed = ('native/amiga_machine/CMakeLists.txt', 'native/amiga_whdload/rr_resload.c',
                  'native/hostkit/adapters/rrhk_amiga.inc')
        with TemporaryDirectory() as folder, patch('retrorecomp.amiga.ASSETS', Path(folder)):
            self.assertFalse(amiga.converter_available())
            for name in needed:
                path = Path(folder, name)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('synthetic marker')
                self.assertEqual(amiga.converter_available(), name == needed[-1])


    def test_the_slave_name_is_cleaned_into_a_name_for_its_box(self):
        from retrorecomp.amiga import cover_title
        self.assertEqual(cover_title('-* S P E E D B A L L  2 *-'), 'SPEEDBALL 2')
        self.assertEqual(cover_title('--> Pinball Dreams <--'), 'Pinball Dreams')
        self.assertEqual(cover_title('Lotus Turbo Challenge II'), 'Lotus Turbo Challenge II')
        self.assertEqual(cover_title('Dungeon Master (V3.6)'), 'Dungeon Master (V3.6)')
        self.assertEqual(cover_title(''), '')


class PackagedConverterTests(unittest.TestCase):
    def test_a_conversion_needs_no_recompiler(self):
        # The instructions' lengths come from Moira: nothing of segagenesisrecomp is built or read, in a packaged converter or not.
        source = Path(amiga.__file__).with_name('amiga_conversion.py').read_text(encoding='utf-8')
        self.assertNotIn('build_decoder', source)
        self.assertNotIn('segagenesisrecomp', source)


if __name__ == '__main__':
    unittest.main()
