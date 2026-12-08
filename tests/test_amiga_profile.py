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

    def assert_several_games(self, path, slaves):
        """An archive of several games: no slave is guessed for it. It is the Amiga's, each slave one game (`amiga.variants`); read
        without naming one, it is refused with its reason."""
        self.assertIsNone(amiga.slave_member(path))
        self.assertIs(profile_for_path(path), get_profile('amiga'))
        self.assertEqual([key for key, _ in amiga.variants(path)], list(slaves))
        with self.assertRaisesRegex(UnsupportedConsoleError, 'holds several WHDLoad slaves'):
            get_profile('amiga').read_rom(path)
        with self.assertRaises(ConversionError):
            amiga.read_input(path)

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

    def test_a_cd32_install_runs_on_the_amiga_1200(self):
        # R22 (Arthur, 6 December 2026): WHDLoad installs of CD32 games, kept in a CD32 folder, are the A1200's, flag or not.
        for name in ('amigacd32', 'CD32', 'Amiga CD32'):
            with self.subTest(name):
                folder = self.folder / name
                folder.mkdir()
                path = folder / 'Game (CD32).lha'
                path.write_bytes(install('GameCD32/GameCD32.Slave'))
                self.assertIs(profile_for_path(path), get_profile('a1200'))
                self.assertIs(profile_for_path(path, 'amiga'), get_profile('amiga'))      # the console menu still decides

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

    def test_two_slaves_are_two_games_never_one_guessed(self):
        path = self.write(install('Game/One.Slave', 'Game/Two.Slave'))
        self.assertEqual(amiga.slave_members(path), ['Game/One.Slave', 'Game/Two.Slave'])
        self.assert_several_games(path, ('Game/One.Slave', 'Game/Two.Slave'))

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
                self.assert_several_games(path, names)
                # Two slaves of one name: their folders set the two games apart.
                self.assertEqual([title for _, title in amiga.variants(path)],
                                 ['Synthetic Game (' + names[0].split('/')[-2] + ')', 'Synthetic Game (' + names[1].split('/')[-2] + ')'])

    def test_a_collection_of_games_is_refused_not_guessed(self):
        # A game and its data disk, or a series in one archive: no slave is named as the install's folder.
        path = self.write(install('Pack/Populous.Slave', 'Pack/Challenge.Slave'))
        self.assert_several_games(path, ('Pack/Populous.Slave', 'Pack/Challenge.Slave'))

    def test_the_game_is_found_however_the_install_is_packed(self):
        # A player's 3DPool and Bart archives (Discord, 4 December 2026) were refused: the rule asked only the archive's first
        # folder. The same install inside another folder or with its release in the folder's name is chosen.
        for folder, archive in (('Games/Game', 'Synthetic.lha'), ('Game_v1.2_0621', 'Synthetic.lha'), ('Game (2 Disk)', 'Synthetic.lha')):
            with self.subTest(folder=folder, archive=archive):
                prefix = folder + '/' if folder else ''
                path = self.write(install(prefix + 'Intro.Slave', prefix + 'Game.Slave', data=((prefix + 'data/Disk.1', b'\x01' * 64),)),
                                  archive)
                self.assertEqual(amiga.slave_member(path), prefix + 'Game.Slave')
                self.assertIs(profile_for_path(path), get_profile('amiga'))
                self.assertEqual(amiga.read_input(path).slave_path, prefix + 'Game.Slave')
                path.unlink()

    def test_slaves_at_the_archives_root_are_several_games_whatever_its_name(self):
        # Review M5: the archive's file name decided « one game or several », so a renamed copy changed identity. It never decides.
        from retrorecomp.batch import identify_all
        found = []
        for archive in ('Game.lha', 'Game_v1.2_0621.lha', 'Game (AGA).lha', 'Copy of pool.lha'):
            with self.subTest(archive):
                path = self.write(install('Intro.Slave', 'Game.Slave', data=(('data/Disk.1', b'\x01' * 64),)), archive)
                self.assert_several_games(path, ('Intro.Slave', 'Game.Slave'))
                found.append([item.sha256 for item in identify_all(path)])
                path.unlink()
        self.assertEqual(len({tuple(identities) for identities in found}), 1)     # the same bytes, the same games, any name

    def test_a_collection_stays_refused_in_any_packing(self):
        for names, archive in ((('Games/Pack/One.Slave', 'Games/Pack/Two.Slave'), 'Synthetic.lha'),
                               (('One.Slave', 'Two.Slave'), 'Pack.lha'),
                               (('Games/One/One.Slave', 'Games/Two/Two.Slave'), 'Games.lha'),   # each named after its own folder
                               (('Vroom&DataDisk/Vroom.Slave', 'Vroom&DataDisk/DataDisk.Slave'), 'Vroom (Data Disks).lha')):
                               # a game and its data disk: the archive's name never settles a folder that names no slave
            with self.subTest(names):
                path = self.write(install(*names), archive)
                self.assert_several_games(path, names)
                path.unlink()

    def test_every_archive_chosen_before_keeps_its_slave(self):
        # The archive's first folder is asked first: a slave named as a folder deeper down does not make it two.
        path = self.write(install('Game/Game.Slave', 'Game/Tools/Tools.Slave'))
        self.assertEqual(amiga.slave_member(path), 'Game/Game.Slave')

    def test_an_archive_of_several_games_names_the_amiga_and_says_why_in_its_row(self):
        from retrorecomp.batch import identify
        path = self.write(install('Pack/Populous.Slave', 'Pack/Challenge.Slave'))
        with self.assertRaises(UnsupportedConsoleError) as caught:
            get_profile('amiga').read_rom(path)
        self.assertEqual((caught.exception.detected_system, caught.exception.refusal), ('amiga', 'amiga_several_games'))
        item = identify(path)        # read as one game (a caller that does not ask for its games): refused, with its reason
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
            get_profile('amiga').read_rom(path)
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
            get_profile('amiga').read_rom(path)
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



class SeveralGamesTests(unittest.TestCase):
    """An archive of several games (« Bloodwych&ExtendedLevels.lha », B22 of the feedback register) gives one game per slave, each
    with its own identity, row, report and export; every way back to a game (reconversion, upgrade, the ROM lookup, multiplayer)
    finds it again from the identity its report recorded (docs/ARCHITECTURE.md, « Variants »)."""
    SLAVES = ('Pack/Populous.Slave', 'Pack/Challenge.Slave')

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        available = patch('retrorecomp.amiga.converter_available', return_value=True)
        available.start()
        self.addCleanup(available.stop)
        self.path = self.folder / 'Pack.lha'
        self.path.write_bytes(install(*self.SLAVES))
        self.archive = hashlib.sha256(self.path.read_bytes()).hexdigest()

    def identity(self, slave):
        return hashlib.sha256(f'{self.archive}:{slave}'.encode()).hexdigest()

    def test_each_game_is_its_own_row_with_its_own_identity_and_title(self):
        from retrorecomp.batch import identify_all
        items = identify_all(self.path)
        self.assertEqual([(i.system, i.variant, i.sha256, i.error) for i in items],
                         [('amiga', slave, self.identity(slave), '') for slave in self.SLAVES])
        self.assertEqual([i.title for i in items], ['Synthetic Game (Populous)', 'Synthetic Game (Challenge)'])
        self.assertEqual(len({i.key for i in items}), 2)          # two report folders, two exports
        source = amiga.read_input(self.path, self.SLAVES[1])
        self.assertEqual((source.sha256, source.game_key, source.slave_path), (self.identity(self.SLAVES[1]),) * 2 + (self.SLAVES[1],))
        self.assertEqual({key: source.metadata()[key] for key in ('sha256', 'variant', 'archive_sha256')},
                         {'sha256': self.identity(self.SLAVES[1]), 'variant': self.SLAVES[1], 'archive_sha256': self.archive})
        self.assertEqual(source.data(), self.path.read_bytes())    # the archive is checked by its own SHA-256
        self.path.write_bytes(self.path.read_bytes() + b'\0')
        with self.assertRaisesRegex(ConversionError, 'changed during the conversion'):
            source.data()
        with self.assertRaisesRegex(ConversionError, 'no game'):
            amiga.read_input(self.path, 'Pack/Other.Slave')

    def test_a_file_is_recognised_once_and_read_no_more_than_before(self):
        # Review H1 (6 Dec 2026): identify_all recognised every file twice. One recognition per file, for every machine; an
        # archive of one game is read 4 times, as by lead/wave3 3f9cffac (the two Amiga detections, then the reader).
        import pathlib
        from retrorecomp import batch
        cartridge = self.folder / 'Game.sms'
        cartridge.write_bytes(b'\0' * 0x7ff0 + b'TMR SEGA' + b'\0' * 8)
        one = self.folder / 'One.lha'
        one.write_bytes(install('Game/Intro.Slave', 'Game/Game.Slave'))
        reads, detections = [], []
        read_bytes, recognise = pathlib.Path.read_bytes, batch.profile_for_path

        def counted(self_path):
            reads.append(self_path.resolve())
            return read_bytes(self_path)

        def detect(*args, **kwargs):
            detections.append(args[0])
            return recognise(*args, **kwargs)
        with patch.object(pathlib.Path, 'read_bytes', counted), patch.object(batch, 'profile_for_path', detect):
            for path, rows, most in ((cartridge, 1, 1), (one, 1, 4), (self.path, 2, None)):
                with self.subTest(path.name):
                    reads.clear()
                    detections.clear()
                    self.assertEqual(len(batch.identify_all(path)), rows)
                    self.assertEqual(len(detections), 1)
                    if most is not None:
                        self.assertLessEqual(reads.count(path.resolve()), most)

    def test_each_game_of_an_archive_has_a_box_of_its_own(self):
        # Review M1: the saved box is keyed by the SHA-256 of the file the search reads; the games of one archive shared it.
        import json
        from types import SimpleNamespace
        from retrorecomp.amiga_conversion import cover_source
        from retrorecomp.artwork import _rom_key
        from retrorecomp.game_details import cover_input
        work = self.folder / 'work'
        stand_ins = [cover_source(amiga.read_input(self.path, slave), work / slave.split('/')[-1], title)
                     for slave, title in amiga.variants(self.path)]
        self.assertEqual([p.stem for p in stand_ins], [title for _, title in amiga.variants(self.path)])
        self.assertEqual(len({_rom_key(p) for p in stand_ins}), 2)
        self.assertNotIn(_rom_key(self.path), {_rom_key(p) for p in stand_ins})
        one = self.folder / 'One.lha'
        one.write_bytes(install('Game/Game.Slave'))
        self.assertEqual(cover_source(amiga.read_input(one), work, 'Game'), one)        # one game: the archive, as before
        report = self.folder / 'conversion-report.json'
        report.write_text(json.dumps({'source_rom': str(self.path), 'rom': {'variant': self.SLAVES[1], 'path': str(self.path)}}),
                          encoding='utf-8')
        found = cover_input(SimpleNamespace(source=str(self.path), report=str(report), title='Challenge Games'), self.folder)
        self.assertEqual((found.name, found.exists()), ('Challenge Games.rom', False))     # searched by its own title

    def test_an_archive_of_one_game_keeps_the_archive_identity(self):
        from retrorecomp.batch import identify_all
        one = self.folder / 'One.lha'
        one.write_bytes(install('Game/Intro.Slave', 'Game/Game.Slave'))
        (item,) = identify_all(one)
        self.assertEqual((item.variant, item.sha256), ('', hashlib.sha256(one.read_bytes()).hexdigest()))
        self.assertEqual(amiga.variants(one), [])
        self.assertNotIn('variant', amiga.read_input(one).metadata())

    def test_a_report_finds_its_game_again_reconversion_upgrade_and_rom_lookup(self):
        # What a report records: rom.sha256 (the game's identity) and source_rom. The collection's reconversion and upgrade
        # (gui_collection: identify with identity=game.identity) and the recipe mode (netplay_recipe.run_job: identity=the
        # recipe's rom_sha256) find the game by it; the ROM lookup (rom_sources) accepts the archive for each of its games.
        import json
        from types import SimpleNamespace
        from retrorecomp.batch import identify
        from retrorecomp.rom_sources import RomSources
        for slave in self.SLAVES:
            with self.subTest(slave):
                found = identify(self.path, 'amiga', identity=self.identity(slave))
                self.assertEqual((found.variant, found.sha256, found.error), (slave, self.identity(slave), ''))
                report = self.folder / 'conversion-report.json'
                report.write_text(json.dumps({'source_rom': str(self.path), 'rom': {'sha256': self.identity(slave)}}), encoding='utf-8')
                game = SimpleNamespace(system='amiga', identity=self.identity(slave), source='', report=str(report), title='Game')
                sources = RomSources(self.folder / 'index')
                self.assertTrue(sources.matches(self.path, game))
                self.assertEqual(sources.resolve([game], {})[0][1], self.path)
                self.assertTrue(RomSources(self.folder / 'index').matches(self.path, game))     # from the saved index
        stranger = identify(self.path, 'amiga', identity='0' * 64)       # no game of this archive: refused, never another game
        self.assertEqual((stranger.variant, stranger.refusal), ('', 'amiga_several_games'))
        self.assertTrue(stranger.error)

    def test_multiplayer_tells_the_games_of_one_archive_apart(self):
        # The lobby finds the guest's export by the machine and the dump the report recorded (rom.sha256, the game's identity).
        from retrorecomp.netplay import control, lobby_check
        from tests.test_netplay_lobby import Scratch, report
        first, second = (self.identity(slave) for slave in self.SLAVES)
        mine = Scratch(self)
        mine.add(report(machine='amiga', rom=second), machine='amiga', rom=second)
        picks = [lobby_check.game_from_report(report(machine='amiga', rom=rom), 'Game').game for rom in (first, second)]
        self.assertEqual([pick.rom for pick in picks], [bytes.fromhex(first), bytes.fromhex(second)])
        self.assertEqual(mine.library().check(picks[0]).status, control.CHECK_MISSING)      # the other game of the archive
        self.assertNotEqual(mine.library().check(picks[1]).status, control.CHECK_MISSING)

    def test_the_conversion_is_given_its_game(self):
        from retrorecomp.batch import convert_batch, identify_all
        seen = []

        def compiler(path, *, output, title, variant='', **options):
            seen.append((variant, title))
            output.mkdir(parents=True, exist_ok=True)
            exe = output / 'Game.exe'
            exe.write_bytes(b'MZ authored')
            (output / 'conversion-report.json').write_text('{"executable": "Game.exe", "rom": {"name": "Pack.lha"}, '
                                                            '"final_checks": [{"interpreter_percent": 0}]}', encoding='utf-8')
            return exe
        with patch('retrorecomp.systems.amiga.AmigaProfile.convert', side_effect=compiler):
            record = convert_batch(identify_all(self.path), self.folder / 'Games', emit=lambda _: None)
        self.assertEqual(sorted(seen), sorted((slave, title) for slave, title in amiga.variants(self.path)))
        self.assertEqual([game['sha256'] for game in record['games']], [self.identity(slave) for slave in self.SLAVES])
        self.assertEqual(record['succeeded'], 2)

    def test_the_kickstart_asked_for_is_the_chosen_games(self):
        from retrorecomp import amiga_kickstart
        both = self.folder / 'Kick.lha'
        both.write_bytes(level1('Pack/Plain.Slave', hunk_file(slave_code())) + level1('Pack/Kick.Slave', hunk_file(slave_code(kick=['34005.a500'])))
                         + level1('Pack/data/Disk.1', b'\x01' * 64) + b'\x00')
        self.assertIsNone(amiga_kickstart.kickstart_request(both))
        self.assertIsNone(amiga_kickstart.kickstart_request(both, 'Pack/Plain.Slave'))
        self.assertIsNotNone(amiga_kickstart.kickstart_request(both, 'Pack/Kick.Slave'))
        # Review M4: the window's check before a batch (check_conversion_firmware) stops the game that asks for one, with no Kickstart set.
        from unittest.mock import MagicMock
        from retrorecomp.batch import identify_all
        from retrorecomp.gui_conversion import ConversionMixin
        window = MagicMock(language='en')
        window.items = {str(n): item for n, item in enumerate(identify_all(both))}
        with patch('retrorecomp.paths.selected_bios_path', return_value=None):
            with self.assertRaises(ValueError):
                ConversionMixin.check_conversion_firmware(window, ['1'], {})            # Kick.Slave
            ConversionMixin.check_conversion_firmware(window, ['0'], {})                # Plain.Slave: no Kickstart asked

    def test_one_machine_per_archive_the_amiga_1200_when_a_game_asks_for_it(self):
        from retrorecomp.batch import identify_all
        aga = self.folder / 'Aga.lha'
        aga.write_bytes(level1('Pack/Plain.Slave', hunk_file(slave_code())) + level1('Pack/Aga.Slave', hunk_file(slave_code(flags=0x1002 | 1 << 5)))
                        + level1('Pack/data/Disk.1', b'\x01' * 64) + b'\x00')
        self.assertEqual([item.system for item in identify_all(aga)], ['a1200', 'a1200'])
        folder = self.folder / 'amiga1200'
        folder.mkdir()
        moved = folder / self.path.name
        self.path.replace(moved)
        self.assertEqual([(item.system, item.error) for item in identify_all(moved)], [('a1200', '')] * 2)
        self.assertEqual([item.system for item in identify_all(moved, 'amiga')], ['amiga', 'amiga'])

    def test_the_readable_title_lookup_leaves_each_game_its_own_name(self):
        # Review L5: the skip lives in readable_title itself, so every caller has it (the queue's, apply_titles).
        from retrorecomp.batch import identify_all
        from retrorecomp.gui_titles import TitlesMixin
        with patch('retrorecomp.game_titles.readable_title', side_effect=AssertionError('looked up')):
            for item in identify_all(self.path):
                TitlesMixin.readable_title(None, item, False)
                self.assertFalse(item.file_title)

    def test_the_window_adds_one_row_per_game(self):
        from types import SimpleNamespace
        from retrorecomp.gui_queue import QueueMixin
        window = SimpleNamespace(readable_title=lambda item, has_export: None)
        prepared = QueueMixin._prepare_path(window, self.path, 'auto', self.folder / 'Games')
        rows = QueueMixin._prepared_rows(prepared)
        self.assertEqual([(row['status'], row['item'].variant) for row in rows], [('waiting', slave) for slave in self.SLAVES])

    def test_a_restored_queue_tells_the_games_of_one_archive_apart(self):
        # Review M2: the recovered rows were matched by path: converting or removing one game marked the other done too.
        from unittest.mock import MagicMock
        from retrorecomp.batch import identify_all
        from retrorecomp.gui_conversion import BatchSide
        from retrorecomp.queue_state import BatchJournal, recover
        from retrorecomp.gui_queue import QueueMixin
        items = identify_all(self.path)
        BatchJournal.create(self.folder / 'queue', items, self.folder / 'Games').close()
        recovered = recover(self.folder / 'queue')
        self.addCleanup(recovered.close)
        side = BatchSide(MagicMock(), {'output': self.folder / 'Games'}, recovered, False, {})
        side.items = [items[0]]
        side.event('result', 0, {'status': 'success'})
        self.assertEqual(recovered.done, {'0': 'success'})            # the other game stays pending
        self.assertEqual([item.variant for item in recovered.pending_items()], [self.SLAVES[1]])
        window = MagicMock(busy=False, recovered_batch=recovered)
        window.items = {'b': items[1]}
        window.table.selection.return_value = ['b']
        QueueMixin.remove_selected(window)
        self.assertEqual(recovered.done, {'0': 'success', '1': 'removed'})

    def test_reloading_the_queue_keeps_each_games_choices_and_leaves_a_removed_game_out(self):
        # Review M3: reload_queue (another output folder) keyed the chosen cover and PAL/NTSC choice by path.
        from unittest.mock import MagicMock
        from retrorecomp.batch import identify_all
        from retrorecomp.gui_queue import QueueMixin
        first, second = identify_all(self.path)
        first.cover = self.folder / 'first.png'
        window = MagicMock(busy=False)
        window.items = {'b': second}             # the first game was removed from the list, the second has no cover chosen
        window.results, window.row_status = {}, {}
        window.table.selection.return_value = []
        added = iter(('r1', 'r2'))

        def add_paths(paths):
            for path in paths:
                for item in identify_all(path):
                    window.items[next(added)] = item
        window.add_paths.side_effect = add_paths
        QueueMixin.reload_queue(window)
        self.assertEqual([(item.variant, item.cover) for item in window.items.values()], [(self.SLAVES[1], None)])

    def test_a_refused_archive_of_several_slaves_says_so_in_its_row(self):
        # Review L1: when no slave of several can be read as a game, the row named « Unknown console »; it names the Amiga.
        from retrorecomp.batch import identify_all
        with patch('retrorecomp.amiga.variants', return_value=[]):
            (row,) = identify_all(self.path)
            (chosen,) = identify_all(self.path, 'a1200')       # second pass: « Amiga 1200 » chosen in the console menu
        self.assertEqual((row.system, row.refusal, row.unknown), ('amiga', 'amiga_several_games', False))
        self.assertEqual((chosen.system, chosen.refusal, chosen.unknown), ('a1200', 'amiga_several_games', False))

    def test_deleting_a_game_takes_the_shared_saves_only_with_the_last_game_of_its_archive(self):
        # Review L2: the files an install saves are the archive's, shared by its games (datas/games/amiga-<archive SHA>/saves).
        import json
        from types import SimpleNamespace
        from retrorecomp.game_removal import Plan, kept_saves, save_entries, share_out
        out = self.folder / 'Amiga'
        games = []
        for name, slave in zip(('A', 'B'), self.SLAVES):
            identity = self.identity(slave)
            (out / 'datas/reports' / name).mkdir(parents=True)
            report = out / 'datas/reports' / name / 'conversion-report.json'
            report.write_text(json.dumps({'executable': name + '.exe', 'rom': {'sha256': identity, 'variant': slave,
                                                                              'archive_sha256': self.archive}}), encoding='utf-8')
            (out / (name + '.exe')).write_bytes(b'MZ')
            (out / 'datas/games' / ('amiga-' + identity)).mkdir(parents=True)
            games.append(SimpleNamespace(executable=str(out / (name + '.exe')), identity=identity, report=str(report)))
        shared = out / 'datas/games' / ('amiga-' + self.archive)
        (shared / 'saves').mkdir(parents=True)
        self.assertEqual(save_entries(games[0]), [out / 'datas/games' / ('amiga-' + games[0].identity)])
        own = out / 'datas/games' / ('amiga-' + games[0].identity)
        self.assertEqual(kept_saves(games[0]), [shared])                # said in the dialog
        # Second pass F1: when in doubt the shared folder stays. The other game's exe renamed (its report still there), its
        # report unreadable, a report rebuilt by the scan (it does not say which file its game came from).
        (out / 'B.exe').rename(out / 'B renamed.exe')
        self.assertEqual(save_entries(games[0]), [own])
        report_b = Path(games[1].report)
        kept_text = report_b.read_text(encoding='utf-8')
        report_b.write_text('{broken', encoding='utf-8')
        self.assertEqual(save_entries(games[0]), [own])
        report_b.write_text(json.dumps({'rebuilt': True, 'executable': 'B renamed.exe', 'rom': {'sha256': games[1].identity}}),
                            encoding='utf-8')
        self.assertEqual(save_entries(games[0]), [own])
        report_b.write_text(kept_text, encoding='utf-8')
        # Both games deleted in one selection: the shared folder goes, once.
        leaving = {game.identity for game in games}
        plans = share_out([Plan(game, saves=save_entries(game, leaving)) for game in games])
        self.assertEqual([plan.saves for plan in plans],
                         [[own, shared], [out / 'datas/games' / ('amiga-' + games[1].identity)]])
        # The other game deleted (its report folder goes with it): the shared folder goes with this one.
        import shutil
        shutil.rmtree(report_b.parent)
        self.assertEqual(sorted(save_entries(games[0])), sorted([own, shared]))
        self.assertEqual(kept_saves(games[0]), [])

    def test_memory_lists_each_game_of_the_archive(self):
        # Second pass L4: `memory` kept the old sentence for an archive of several games (and failed on any Amiga archive).
        import json
        from tests.test_cli import run
        code, out, err = run('memory', self.path, '--json')
        self.assertEqual(code, 0, err)
        result = json.loads(out)['result']
        self.assertEqual([(game['variant'], game['sha256']) for game in result['games']],
                         [(slave, self.identity(slave)) for slave in self.SLAVES])

    def test_inspect_lists_each_game_of_the_archive(self):
        # Review L4: `inspect` answered with the refusal sentence « one install per archive is expected ».
        import json
        from tests.test_cli import run
        code, out, err = run('inspect', self.path, '--json')
        self.assertEqual(code, 0, err)
        games = json.loads(out)['result']['games']
        self.assertEqual([(game['variant'], game['sha256'], game['title']) for game in games],
                         [(slave, self.identity(slave), title) for slave, title in amiga.variants(self.path)])

    def test_a_queue_saved_before_the_variant_field_is_still_restored(self):
        import json
        from retrorecomp.batch import BatchItem, identify_all
        from retrorecomp.queue_state import BatchJournal, recover
        items = identify_all(self.path)
        journal = BatchJournal.create(self.folder / 'queue', items, self.folder / 'Games')
        journal.close()
        restored = recover(self.folder / 'queue')
        self.assertEqual([item.variant for item in restored.pending_items()], list(self.SLAVES))
        restored.close()
        definition = json.loads(journal.path.read_text())
        for row in definition['items']:
            del row['variant'], row['refusal']                          # as 1.14 wrote it
        journal.path.write_text(json.dumps(definition))
        restored = recover(self.folder / 'queue')
        self.assertEqual([item.variant for item in restored.pending_items()], ['', ''])
        restored.close()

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
