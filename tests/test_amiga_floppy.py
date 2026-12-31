"""An Amiga game on floppy disks: what is taken and what is refused with its reason, its routes and their disk changes, and the file that keeps what it writes
(native/amiga_machine/amiga_disksave.h, an authored C++ harness). Every disk is written by the test: no game, no Kickstart."""
from pathlib import Path
import subprocess
import tempfile
import unittest
import zipfile

from retrorecomp import amiga_conversion, amiga_floppy
from retrorecomp.core import ConversionError
from tests.test_amiga_disk import adf, boot_disk

ROOT = Path(__file__).resolve().parents[1]


class Folder(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='rr-amiga-floppy-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write(self, name, data=None):
        path = self.root / name
        path.write_bytes(boot_disk() if data is None else data)
        return path


class InputTests(Folder):
    def test_a_disk_of_one_is_the_game(self):
        path = self.write('North & South (1989)(Infogrames)(M5).adf')
        game = amiga_floppy.read_floppy(path)
        self.assertEqual((game.title, game.size, game.disk.format, game.slave_path), ('North & South', 901120, 'adf', ''))
        self.assertEqual(game.sha256, game.disk.sha256)             # an ADF's own SHA-256
        self.assertEqual(game.data(), path.read_bytes())
        path.write_bytes(adf())
        with self.assertRaisesRegex(ConversionError, 'changed'):
            game.data()

    def test_what_cannot_play_is_refused_with_its_reason(self):
        for name, data, reason in (('G (Disk 1 of 3).adf', None, amiga_floppy.SEVERAL.format(log=3)), ('G_Disk1of2.adf', None, amiga_floppy.SEVERAL.format(log=2)),
                                   ('G.adf', adf(), 'no boot block'),
                                   ('cut.adf', boot_disk()[:-512], 'converted'), ('G2.adf', b'DOS\0', 'converted')):
            with self.subTest(name):
                path = self.write(name, data)
                said = amiga_floppy.refusal(path)
                self.assertTrue(said.startswith(name + ' '), said)
                self.assertIn(reason, said)
                with self.assertRaises(ConversionError):
                    amiga_floppy.read_floppy(path)

    def test_one_disk_of_one_and_plain_numbers_are_taken(self):
        for name in ('G (Disk 1 of 1).adf', 'Speedball 2 v1.00 (1991).adf', '1943.adf'):
            self.assertEqual(amiga_floppy.refusal(self.write(name)), '', name)

    def test_the_title_leaves_out_the_dumps_words(self):
        for stem, title in (('Speedball 2 - Brutal Deluxe v1.00 (1991-01-07)(Image Works)', 'Speedball 2 - Brutal Deluxe'),
                            ('Populous (1989)(Electronic Arts)[h Dave Soft]', 'Populous'), ('Arkanoid_II', 'Arkanoid II'), ('(1989)', '(1989)')):
            self.assertEqual(amiga_floppy.title_of(stem), title)

    def test_the_players_install_names_the_disk_and_no_slave(self):
        game = amiga_floppy.read_floppy(self.write('G.adf'))
        found = amiga_conversion.extract_install(game, self.root / 'work')
        self.assertEqual((self.root / 'work/install.txt').read_text(encoding='utf-8'), 'disk disk1.adf\nntsc 0\n')
        self.assertEqual([disk.read_bytes() for disk in found['disks']], [boot_disk()])
        self.assertEqual(found['files'], {})

    def test_an_amiga_1200_game_names_its_machine_and_its_kickstart(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        game = amiga_floppy.read_floppy(self.write('G (AGA).adf'))
        amiga_conversion.extract_install(game, self.root / 'work', amiga_conversion.MODELS['a1200'])
        self.assertEqual((self.root / 'work/install.txt').read_text(encoding='utf-8'), 'disk disk1.adf\nmodel 1200\nntsc 0\n')
        images = [SimpleNamespace(version={'version': version, 'model': model}) for version, model in
                  (('34.005', 'A500'), ('40.063', 'A500/A600/A2000'), ('40.068', 'A4000'), ('40.068', 'A1200'))]
        for given, wanted in ((images, images[3]), (images[:3], images[1])):
            with patch('retrorecomp.paths.selected_bios_path', return_value=self.root), patch('retrorecomp.amiga_kickstart.identify', return_value=given):
                self.assertIs(amiga_floppy.kickstart('k', 'G', True), wanted)
        with patch('retrorecomp.paths.selected_bios_path', return_value=self.root), patch('retrorecomp.amiga_kickstart.identify', return_value=images[:1]):
            with self.assertRaisesRegex(ConversionError, 'Amiga 1200'):
                amiga_floppy.kickstart('k', 'G', True)

    def test_a_missing_kickstart_is_said_before_anything_is_built(self):
        with self.assertRaisesRegex(ConversionError, 'Options > Commodore Amiga'):
            amiga_floppy.kickstart(None, 'G')
        with self.assertRaisesRegex(ConversionError, 'Options > Commodore Amiga'):
            amiga_floppy.kickstart(str(self.root / 'gone.rom'), 'G')


class SetTests(Folder):
    """All the disks of a game, however they are given, are one game."""

    def disks(self, *names):
        return [self.write(name, boot_disk() if n == 0 else adf(seed=n + 2)) for n, name in enumerate(names)]

    def zipped(self, name, files, **others):
        path = self.root / name
        with zipfile.ZipFile(path, 'w') as bundle:
            for file in files:
                bundle.write(file, 'Game/' + file.name)
            for other, data in others.items():
                bundle.writestr(other.replace('_', '.'), data)
        return path

    def test_loose_disks_a_zip_and_a_playlist_are_one_game(self):
        from retrorecomp.batch import identify
        from retrorecomp.rom_sources import disk_sets
        one, two = self.disks('G v1.0 (1991)(P)(Disk 1 of 2).adf', 'G v1.0 (1991)(P)(Disk 2 of 2)[data].adf')
        sets = disk_sets([two, one], self.root / 'sets')
        self.assertEqual((sets.grouped, sets.incomplete, len(sets.paths)), (1, [], 1))
        listed = self.root / 'mine.m3u'
        listed.write_text(f'# mine\n{one.name}\n{two.name}\n', encoding='utf-8')
        archive = self.zipped('G.zip', [two, one], readme_txt='x')
        games = [amiga_floppy.read_floppy(path) for path in (sets.paths[0], listed, archive)]
        self.assertEqual(len({game.sha256 for game in games}), 1)
        for game in games:
            self.assertEqual([disk.image for disk in game.disks], [one.read_bytes(), two.read_bytes()])
            self.assertEqual((game.start, game.metadata()['disks']), (0, 2))
            game.data()
        for path in (sets.paths[0], listed, archive):
            for chosen in (None, 'amiga'):
                row = identify(path, chosen)
                self.assertEqual((row.system, row.error, row.sha256), ('amiga', '', games[0].sha256))
        two.write_bytes(adf(seed=9))
        with self.assertRaisesRegex(ConversionError, 'changed'):
            games[1].data()

    def test_packed_disks_in_a_container_are_the_same_disks(self):
        import gzip
        from retrorecomp.batch import identify
        plain = [('G (Disk 1 of 2)', boot_disk()), ('G (Disk 2 of 2)', adf(seed=5))]
        packed = [self.write(f'{name}{suffix}', gzip.compress(data, mtime=0)) for (name, data), suffix in zip(plain, ('.adz', '.adf.gz'))]
        alone = [self.zipped(f'{file.name}.zip', [file]) for file in packed]
        for name, files in (('files.m3u', packed), ('zips.m3u', alone), ('both.m3u', [packed[0], alone[1]])):
            self.write(name, ''.join(f'{file.name}\n' for file in files).encode())
        games = []
        for path in (self.zipped('G.zip', packed), *(self.root / name for name in ('files.m3u', 'zips.m3u', 'both.m3u'))):
            with self.subTest(path.name):
                game = amiga_floppy.read_floppy(path)
                self.assertEqual([disk.image for disk in game.disks], [data for _, data in plain])
                row = identify(path, None)
                self.assertEqual((row.system, row.error, row.sha256), ('amiga', '', game.sha256))
                game.data()
                games.append(game.sha256)
        self.assertEqual(len(set(games)), 1)
        self.zipped('two.zip', packed)
        self.assertFalse(amiga_floppy.is_floppy(self.write('sets.m3u', b'two.zip\n')))
        self.assertFalse(amiga_floppy.is_floppy(self.write('gone.m3u', b'gone.zip\n')))
        self.assertFalse(amiga_floppy.is_floppy(self.write('other.gz', gzip.compress(adf()))))

    def test_the_same_disk_is_the_same_game_in_every_format(self):
        import gzip
        from unittest.mock import patch
        from retrorecomp import amiga_dms
        one = self.write('G.adf')
        packed = self.write('G.adz', gzip.compress(one.read_bytes()))
        archive = self.write('G.dms', b'DMS!authored')
        with patch.object(amiga_dms, 'unpack', return_value=one.read_bytes()) as unpack:
            games = [amiga_floppy.read_floppy(path) for path in (one, packed, archive, archive)]
        self.assertEqual({game.sha256 for game in games}, {games[0].disk.sha256})
        self.assertEqual(unpack.call_count, 1)                      # an archive is unpacked once
        self.assertEqual([game.disk.format for game in games], ['adf', 'adz', 'dms', 'dms'])

    def test_both_cores_are_given_the_same_disks_whatever_the_container(self):
        """The machine never sees the player's file, only the folder `extract` writes: ADF, ADZ, DMS and their containers give the same one."""
        import gzip
        from retrorecomp import amiga_dms
        from tests.test_amiga_dms import archive, record
        images = [boot_disk(), adf(seed=5)]
        size = amiga_dms.CYLINDER_BYTES
        masher = archive([record(number, images[1][number * size:(number + 1) * size]) for number in range(80)])
        plain = [self.write(f'G (Disk {n} of 2).adf', image) for n, image in enumerate(images, 1)]
        packed = [self.write('G (Disk 1 of 2).adz', gzip.compress(images[0], mtime=0)), self.write('G (Disk 2 of 2).dms', masher)]
        alone = [self.zipped(f'{file.name}.zip', [file]) for file in packed]
        given = []
        for path in (self.zipped('plain.zip', plain), self.zipped('packed.zip', packed), self.write('files.m3u', ''.join(f'{file.name}\n' for file in packed).encode()),
                     self.write('zips.m3u', ''.join(f'{file.name}\n' for file in alone).encode())):
            folder = self.root / 'install'
            amiga_floppy.extract(amiga_floppy.read_floppy(path), folder, False)
            given.append({file.name: file.read_bytes() for file in folder.iterdir()})
        self.assertEqual([given[0]['disk1.adf'], given[0]['disk2.adf']], images)
        self.assertEqual(given[1:], given[:1] * 3)

    def test_a_zip_of_one_disk_is_that_disk(self):
        one, = self.disks('G.adf')
        self.assertEqual(amiga_floppy.read_floppy(self.zipped('G.zip', [one])).sha256, amiga_floppy.read_floppy(one).sha256)

    def test_another_machines_zip_and_playlist_are_left_to_it(self):
        one, = self.disks('G.adf')
        self.assertFalse(amiga_floppy.is_floppy(self.zipped('G.zip', [one], sound_bin='x')))
        self.assertFalse(amiga_floppy.is_floppy(self.write('broken.zip', b'PK')))
        self.assertFalse(amiga_floppy.is_floppy(self.write('other.m3u', b'a.adf\nb.d64\n')))
        self.assertFalse(amiga_floppy.is_floppy(self.write('empty.m3u', b'# nothing\n')))

    def test_a_damaged_zip_and_wrong_lists_are_refused_with_a_sentence(self):
        one, two, three = self.disks('G (Disk 1).adf', 'G (Disk 2).adf', 'G (Disk 3).adf')
        packed = self.root / 'P.zip'
        with zipfile.ZipFile(packed, 'w', zipfile.ZIP_DEFLATED) as bundle:
            for file in (one, two):
                bundle.write(file, file.name)
        whole = packed.read_bytes()
        for at in (60, 200, 700, len(whole) // 2):                  # in the packed bytes of a disk
            packed.write_bytes(whole[:at] + bytes(b ^ 0x55 for b in whole[at:at + 40]) + whole[at + 40:])
            self.assertIn('damaged', amiga_floppy.refusal(packed), at)
        self.write('of zips.m3u', b'P1.zip\n')
        packed.rename(self.root / 'P1.zip')
        self.assertFalse(amiga_floppy.is_floppy(self.root / 'of zips.m3u'))      # a ZIP of two disks in it
        for path, reason in ((self.zipped('gap.zip', [one, three]), 'it has 3 disks'), (self.write('gap.m3u', b'G (Disk 1).adf\nG (Disk 3).adf\n'), 'it has 3 disks'),
                             (self.write('twice.m3u', b'G (Disk 1).adf\nG (Disk 1).adf\n'), 'twice')):
            self.assertIn(reason, amiga_floppy.refusal(path), path.name)
        self.assertFalse(amiga_floppy.is_floppy(self.zipped('cartridge.zip', [one], game_md='x')))

    def test_sixteen_disks_are_one_game_and_seventeen_are_not(self):
        from retrorecomp.rom_sources import disk_sets
        header = (ROOT / 'native/amiga_machine/amiga_session.h').read_text(encoding='utf-8')
        self.assertIn(f'#define RR_AMIGA_MAX_DISKS {amiga_floppy.MAX_DISKS}\n', header)
        self.assertIn(f'DISKS = {amiga_floppy.MAX_DISKS},', (ROOT / 'native/amiga_machine/amiga_disk_wait.h').read_text(encoding='utf-8'))
        files = self.disks(*(f'G (Disk {n} of 16).adf' for n in range(1, 17)))
        sets = disk_sets(files, self.root / 'sets')
        self.assertEqual((len(sets.paths), sets.incomplete), (1, []))
        self.assertEqual(len(amiga_floppy.read_floppy(sets.paths[0]).disks), 16)
        many = self.disks(*(f'H (Disk {n}).adf' for n in range(1, 18)))
        self.assertIn('17 disks', amiga_floppy.refusal(self.zipped('H.zip', many)))

    def test_two_blank_disks_to_save_on_are_two_disks(self):
        one = self.write('G (Disk 1 of 3).adf')
        blank = [self.write(f'G (Disk {n} of 3).adf', bytes(901120)) for n in (2, 3)]
        self.assertEqual(len(amiga_floppy.read_floppy(self.zipped('G.zip', [one, *blank])).disks), 3)
        for file in blank:
            file.write_bytes(adf(seed=4))
        self.assertIn('twice', amiga_floppy.refusal(self.zipped('G2.zip', [one, *blank])))

    def test_a_zip_that_lies_about_its_size_is_read_no_further(self):
        import struct
        import tracemalloc
        bomb = self.root / 'bomb.zip'
        with zipfile.ZipFile(bomb, 'w', zipfile.ZIP_DEFLATED) as bundle:
            bundle.writestr('G.adf', bytes(100 << 20))
        raw = bytearray(bomb.read_bytes())
        at = raw.rindex(b'PK\x01\x02')
        struct.pack_into('<I', raw, at + 24, 901120)                # what the directory says it holds
        bomb.write_bytes(raw)
        tracemalloc.start()
        said = amiga_floppy.refusal(bomb)
        most = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        self.assertIn('converted', said)
        self.assertLess(most, 16 << 20)
        for method in (zipfile.ZIP_BZIP2, zipfile.ZIP_LZMA):        # unpacked without a bound by zipfile: not read
            path = self.root / f'packed{method}.zip'
            with zipfile.ZipFile(path, 'w', method) as bundle:
                bundle.writestr('G.adf', boot_disk())
            self.assertIn('damaged or locked', amiga_floppy.refusal(path))

    def test_disks_numbered_without_brackets_are_one_game_only_when_they_can_be_nothing_else(self):
        from retrorecomp.rom_sources import disk_sets
        def grouped(*names, starts=(0,)):
            for old in self.root.glob('*.adf'):
                old.unlink()
            files = [self.write(name, boot_disk() if n in starts else adf(seed=n + 2)) for n, name in enumerate(names)]
            found = disk_sets(files, self.root / 'sets')
            return len(found.paths), found
        for names in (('Q Disk 1.adf', 'Q Disk 2.adf'), ('Q_Disk1.adf', 'Q_Disk2.adf'), ('Q Disk A.adf', 'Q Disk B.adf'), ('Q-disk1of2.adf', 'Q-disk2of2.adf')):
            count, found = grouped(*names)
            self.assertEqual((count, found.incomplete), (1, []), names)
            self.assertEqual(len(amiga_floppy.read_floppy(found.paths[0]).disks), 2)
        for names, starts, rows in ((('Fish Disk 1.adf', 'Fish Disk 2.adf'), (0, 1), 2),               # a series: each one starts
                                    (('Q Disk 1.adf', 'Q Disk 3.adf'), (0,), 2), (('Q Disk 1.adf', 'R Disk 2.adf'), (0,), 2),
                                    (('Q Disk 2.adf', 'Q Disk 3.adf'), (), 2), (('Q Disk 1.adf', 'Q (Disk 2).adf'), (0,), 2),
                                    (('Q Disk 1.adf', 'Q Disk 2.adf'), (), 2)):
            self.assertEqual(grouped(*names, starts=starts)[0], rows, names)

    def test_loose_disks_go_to_the_machine_of_their_folder_or_the_one_chosen(self):
        from retrorecomp.batch import identify
        from retrorecomp.rom_sources import disk_sets
        for folder, wanted in (('amigacd32', 'a1200'), ('amiga1200', 'a1200'), ('amiga500', 'amiga')):
            place = self.root / folder
            place.mkdir()
            files = [place / f'Deep (Disk {n} of 2).adf' for n in (1, 2)]
            files[0].write_bytes(boot_disk())
            files[1].write_bytes(adf(seed=3))
            listed, = disk_sets(files, self.root / 'sets').paths
            self.assertEqual((identify(listed, None).system, identify(listed, None).error), (wanted, ''), folder)
            for chosen in ('amiga', 'a1200'):
                row = identify(listed, chosen)
                self.assertEqual((row.system, row.error), (chosen, ''), (folder, chosen))

    def test_what_is_not_a_whole_game_is_refused(self):
        one, two = self.disks('G (Disk 1 of 3).adf', 'G (Disk 2 of 3).adf')
        for path, reason in ((self.zipped('G.zip', [one, two]), 'it has 3 disks'), (self.write('G.m3u', b'G.adf\ngone.adf\n'), 'gone.adf is not there'),
                             (self.zipped('H.zip', self.disks('A.adf', 'B.adf')), 'not numbered'),
                             (self.zipped('I.zip', [self.write('I (Disk 1).adf', adf()), self.write('I (Disk 2).adf', adf(3))]), 'no boot block')):
            with self.subTest(path.name):
                if path.name == 'G.m3u':
                    self.write('G.adf')
                self.assertIn(reason, amiga_floppy.refusal(path))

    def test_the_machine_starts_with_the_disk_that_starts_the_game(self):
        names = ('G (Disk 1 of 2)(Story).adf', 'G (Disk 2 of 2)[bootable].adf')
        for first, second, start in ((boot_disk(), boot_disk()[:-1] + b'x', 1), (adf(), boot_disk(), 1), (boot_disk(), adf(), 0)):
            files = [self.write(name, data) for name, data in zip(names, (first, second))]
            game = amiga_floppy.read_floppy(self.zipped('G.zip', files))
            self.assertEqual(game.start, start)
            amiga_conversion.extract_install(game, self.root / 'work')
            self.assertEqual((self.root / 'work/install.txt').read_text(encoding='utf-8'),
                             'disk disk1.adf\ndisk disk2.adf\n' + ('start 1\n' if start else '') + 'ntsc 0\n')

    def test_a_dump_code_on_one_disk_does_not_split_the_set(self):
        from retrorecomp.rom_sources import disk_sets
        group = lambda *names: [Path(path).stem for path in disk_sets(self.disks(*names), self.root / 'sets').paths]
        self.assertEqual(group('A (Disk 1 of 2)[cr X].adf', 'A (Disk 2 of 2).adf'), ['A[cr X]'])
        self.assertEqual(sorted(group('B (Disk 1 of 2).adf', 'B (Disk 2 of 2).adf', 'B (Disk 1 of 2)[cr X].adf')), ['B', 'B[cr X]'])
        self.assertEqual(group('C (Disk 1 of 2)[intro].adf', 'C (Disk 2 of 2)[bootable].adf'), ['C'])


class RowTests(Folder):
    """How the queue shows a floppy image."""

    def test_a_disk_of_one_is_an_amiga_500_row(self):
        from retrorecomp.batch import identify
        path = self.write('Game (1989).adf')
        for chosen in (None, 'amiga'):
            row = identify(path, chosen)
            self.assertEqual((row.system, row.refusal, row.error, row.unknown), ('amiga', '', '', False))
        self.assertEqual(row.sha256, amiga_floppy.read_floppy(path).sha256)

    def test_a_refused_disk_stays_the_amigas_with_its_reason_translated(self):
        from retrorecomp import i18n
        from retrorecomp.batch import identify
        for name, data, key in (('G (Disk 2 of 2).adf', None, 'amiga_floppy_several'), ('G.adf', adf(), 'amiga_floppy_unread')):
            row = identify(self.write(name, data))
            self.assertEqual((row.system, row.refusal, row.unknown), ('amiga', 'ipf_amiga', False))
            self.assertIn(i18n.STRINGS[key][0].split('{')[0], row.error)
            for language in ('fr', 'it', 'ja'):
                self.assertIn(i18n.tr(key, language, log='').split(':')[0][:20], i18n.log_text(row.error, language))

    def test_an_aga_name_or_folder_is_the_amiga_1200s(self):
        from retrorecomp.batch import identify
        from retrorecomp.systems import ConsoleMismatchError, get_profile
        disk = self.write('G (1994)(Core)(AGA)[cr X].adf')
        archive = self.root / 'Game.zip'
        with zipfile.ZipFile(archive, 'w') as bundle:
            bundle.write(disk, disk.name)
        playlist = self.root / 'Game.m3u'
        playlist.write_text(disk.name + '\n', encoding='utf-8')
        folder = self.root / 'a1200'
        folder.mkdir()
        (folder / 'H.adf').write_bytes(boot_disk())
        for path in (disk, archive, playlist, folder / 'H.adf'):
            with self.subTest(path.name):
                row = identify(path)
                self.assertEqual((row.system, row.refusal, row.error), ('a1200', '', ''))
        plain = self.write('Plain.adf')
        self.assertEqual((identify(plain).system, identify(plain, 'a1200').system), ('amiga', 'a1200'))
        with self.assertRaises(ConsoleMismatchError):
            get_profile('amiga').identify_path(disk, '.adf', 'amiga')
        missing = identify(self.write('G (AGA)(Disk 1 of 2).adf'))
        self.assertEqual((missing.system, missing.refusal), ('a1200', 'ipf_amiga'))


class RouteTests(unittest.TestCase):
    def test_a_script_is_played_again_for_the_whole_route(self):
        script = lambda frames: [(10, 20, 'joy', 4, 1)]
        self.assertEqual(amiga_floppy.repeated(script, 9000),
                         [(start + 10, start + 20, 'joy', 4, 1) for start in (0, 3000, 6000)])
        self.assertEqual(len(amiga_floppy.repeated(script, 3001)), 2)

    @staticmethod
    def game(wanted, blocks=48, block=250):
        """An authored game: it loads for 2,000 frames, then waits for each disk of `wanted` in turn and loads for 1,000 frames from it."""
        runs = []

        def run(trials):
            answers = []
            for changes, frames in trials:
                runs.append(changes)
                cylinders = [12] * 8 + [0] * (blocks - 8)
                waiting, free = list(wanted), 2000
                for begin, _, _, disk, _ in changes:
                    if waiting and disk == waiting[0] and begin >= free:
                        waiting.pop(0)
                        free = begin + 1000
                        cylinders[begin // block:free // block] = [12] * 4
                answers.append({'block': block, 'cylinders': cylinders[:frames // block]})
            return answers
        return run, runs

    def test_the_disk_the_game_loads_from_is_the_one_put_in(self):
        for wanted, disks in (([1], 2), ([2, 1], 3), ([], 2)):
            run, _ = self.game(wanted)
            changes = amiga_floppy.plan_changes(run, disks, 0, 12000)
            self.assertEqual([event[3] for event in changes], wanted)
            self.assertTrue(all(kind == 'disk' and 2000 <= begin <= 12000 - amiga_floppy.LAST_CHANGE for begin, _, kind, _, _ in changes))

    def test_the_tries_are_bounded(self):
        run, runs = self.game([])
        amiga_floppy.plan_changes(run, 3, 0, 36000)
        self.assertLessEqual(len(runs), 1 + 2 * amiga_floppy.MOST_TRIES)

    def test_a_game_the_player_already_serves_is_not_planned(self):
        runs = []

        def run(trials):
            runs.extend(trials)
            return [{'block': 250, 'cylinders': [12] * 8 + [0] * 40, 'changed': [[2100, 1, 0]]} for _ in trials]
        self.assertEqual(amiga_floppy.plan_changes(run, 3, 0, 12000), [])
        self.assertEqual(len(runs), 1)

    def test_a_request_is_what_the_rest_of_the_route_does_not_show(self):
        rows = [(n, 0x1000 + n) for n in range(6000)]
        rows[3000:3400] = [(77, 0x2BEA2)] * 400
        self.assertEqual(amiga_floppy.cues_at(rows, 3200, 2, True), [('loop', 0x2BEA2, 2, 1), ('picture', 77, 2, 1)])
        rows[5500:5530] = [(77, 0x2BEA2)] * 30                              # the same picture and loop, long after: a menu
        self.assertEqual(amiga_floppy.cues_at(rows, 3200, 2, True), [])
        kickstart = [(n, 0xFC0F90) for n in range(3300)]
        self.assertEqual(amiga_floppy.cues_at(kickstart, 3200, 1, False), [])

    def test_cues_that_do_worse_are_not_kept(self):
        before = [(4000, 2)]
        for changed, refused, holds in (([[3950, 2, 1]], [3, 0], True), ([[3950, 1, 1]], [0, 0], False), ([[4400, 2, 1]], [0, 0], False),
                                        ([], [0, 0], False), ([[3950, 2, 1]], [0, 2], False)):
            self.assertEqual(amiga_floppy.cues_hold(before, {'changed': changed, 'refused': refused}), holds)


HARNESS = r'''// Authored harness for native/amiga_machine/amiga_disksave.h.
#include <cstdio>
#include "amiga_disksave.h"
#include "amiga_disk_wait.h"
using namespace rr_amiga_disksave;
static int failures = 0;
#define CHECK(x) do { if (!(x)) { std::printf("FAIL line %d: %s\n", __LINE__, #x); failures++; } } while (0)
// An AmigaDOS track: 11 sectors in MFM from `start` on, the first one sector `first`; the clock bits as the drive wants them.
static std::vector<uint8_t> encoded(const std::vector<uint8_t> &sectors, uint8_t track, size_t start, uint32_t first) {
    std::vector<uint8_t> out(12668, 0xAA);
    for (uint32_t n = 0; n < SECTORS; n++) {
        const uint32_t s = (first + n) % SECTORS;
        std::vector<uint8_t> bits(1088, 0);
        const auto split = [&](size_t at, const uint8_t *from, size_t size) {
            for (size_t k = 0; k < size; k++) { bits[at + k] = from[k] >> 1 & 0x55; bits[at + size + k] = from[k] & 0x55; }
        };
        const auto sum = [&](size_t at, size_t size, size_t into) {
            uint8_t total[4] = {};
            for (size_t k = 0; k < size; k++) total[k % 4] ^= bits[at + k];
            split(into, total, 4);
        };
        const uint8_t info[4] = {0xFF, track, (uint8_t)s, (uint8_t)(SECTORS - n)};
        split(8, info, 4);
        split(64, &sectors[s * SECTOR_BYTES], SECTOR_BYTES);
        sum(8, 40, 48);
        sum(64, 1024, 56);
        for (size_t k = 8; k < 1088; k++) {                                // a clock bit between two zeros
            const unsigned before = k > 8 ? bits[k - 1] & 1u : 1u, w = before << 8 | bits[k];
            bits[k] = (uint8_t)(bits[k] | (~(w >> 1 | w << 1) & 0xAA));
        }
        for (size_t k = 0; k < 4; k++) bits[k] = 0xAA;
        bits[4] = bits[6] = 0x44; bits[5] = bits[7] = 0x89;
        for (size_t k = 0; k < 1088; k++) out[(start + n * 1088 + k) % out.size()] = bits[k];
    }
    return out;
}
// A save file another program holds without sharing it, until the object goes.
#ifdef _WIN32
#include <windows.h>
struct Holder {
    HANDLE handle;
    explicit Holder(const std::filesystem::path &file) : handle(CreateFileW(file.c_str(), GENERIC_READ, 0, nullptr, OPEN_EXISTING, 0, nullptr)) {}
    ~Holder() { CloseHandle(handle); }
};
#else
struct Holder {                                                            // no such lock there: the file cannot be read
    std::filesystem::path file;
    explicit Holder(const std::filesystem::path &f) : file(f) { std::filesystem::permissions(file, std::filesystem::perms::none); }
    ~Holder() { std::filesystem::permissions(file, std::filesystem::perms::owner_all); }
};
#endif
static void saves(const std::filesystem::path &folder) {
    namespace fs = std::filesystem;
    const fs::path file = folder / "disk1.rrdisk";
    File first, second, back;
    unsigned tries = RR_SAVE_TRIES;
    first[3] = {false, std::vector<uint8_t>(SECTORS_BYTES, 1)};
    second[4] = {false, std::vector<uint8_t>(SECTORS_BYTES, 2)};
    const auto bytes = [](const fs::path &p) { return rr_amiga_savefile::read_file(p); };
    {   // the first run saves, the second one finds it
        Slot slot;
        CHECK(slot.start(file, 5, back, tries) == Start::NONE && slot.write(file, 5, first) && !slot.unsaved && !slot.refused);
        CHECK(slot.written == rr_amiga_savefile::digest_of(*bytes(file)));      // what the next start finds in the folder (Known)
        Slot next;
        CHECK(next.start(file, 5, back, tries) == Start::READ && back == first && !next.held);
    }
    const auto kept = bytes(file);
    bool locked = false;
    {   // held at the start, by a program that lets it go later: the run saves nothing over it and says so, and the next run has it all
        Slot slot;
        back.clear();
        {
            Holder holder(file);
            locked = !std::ifstream(file, std::ios::binary).is_open();     // (root reads everything on Linux)
            unsigned few = 2;
            if (locked) CHECK(few == 2 && slot.start(file, 5, back, few) == Start::HELD && back.empty() && slot.held && slot.refused == 1 && slot.write(file, 5, second) && slot.refused == 2 && few == 1);
        }
        if (locked) CHECK(slot.write(file, 5, second) && slot.refused == 3 && !slot.unsaved);
#ifdef _WIN32
        CHECK(locked);
#endif
        CHECK(bytes(file) == kept && !fs::exists(folder / "disk1.rrdisk.damaged") && !fs::exists(folder / "disk1.rrdisk.tmp"));
        Slot next;
        CHECK(next.start(file, 5, back, tries) == Start::READ && back == first && !next.refused);
    }
#ifdef _WIN32
    {   // held while the game plays: the write is tried again, and reaches the file once it is free
        Slot slot;
        CHECK(slot.start(file, 5, back, tries) == Start::READ);
        {
            Holder holder(file);
            CHECK(!slot.late() && !slot.write(file, 5, second) && slot.unsaved);
            CHECK(!slot.late() && !slot.write(file, 5, second) && slot.late() && !slot.late());     // told once, and not of a moment
        }
        CHECK(bytes(file) == kept && slot.write(file, 5, second) && !slot.unsaved && !slot.late());
        { Holder holder(file); CHECK(!slot.write(file, 5, second) && !slot.late() && slot.late()); }  // another time is told again
        CHECK(slot.write(file, 5, second) && !slot.late());
        Slot next;
        CHECK(next.start(file, 5, back, tries) == Start::READ && back == second);
    }
    {   // a damaged file that is held cannot be set aside: it is held
        auto bad = *bytes(file);
        bad[60] ^= 4;
        CHECK(rr_amiga_savefile::replace_file(folder / "disk2.rrdisk", bad));
        const HANDLE shared = CreateFileW((folder / "disk2.rrdisk").c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, 0, nullptr);
        Slot slot;
        unsigned few = 2;
        CHECK(slot.start(folder / "disk2.rrdisk", 5, back, few) == Start::HELD && slot.write(folder / "disk2.rrdisk", 5, first) && bytes(folder / "disk2.rrdisk") == bad);
        CloseHandle(shared);
    }
#endif
    {   // damaged files are set aside, a second one beside the first
        const std::vector<uint8_t> one{1, 2, 3}, two{4, 5};
        for (const auto &bad : {one, two}) {
            CHECK(rr_amiga_savefile::replace_file(folder / "disk3.rrdisk", bad));
            Slot slot;
            CHECK(slot.start(folder / "disk3.rrdisk", 5, back, tries) == Start::ASIDE && !slot.held && slot.write(folder / "disk3.rrdisk", 5, first));
        }
        CHECK(bytes(folder / "disk3.rrdisk.damaged") == one && bytes(folder / "disk3.rrdisk.damaged2") == two);
    }
}
int main(int, char **argv) {
    saves(argv[1]);
    File tracks, back;
    tracks[0] = {true, {1, 2, 3}};
    tracks[159] = {true, std::vector<uint8_t>(12668, 0xAA)};
    tracks[7] = {false, std::vector<uint8_t>(SECTORS_BYTES, 5)};
    const auto file = pack(0x1122334455667788ull, tracks);
    CHECK(unpack(file, 0x1122334455667788ull, back) && back == tracks);
    CHECK(unpack(pack(5, {}), 5, back) && back.empty());
    back = tracks;
    CHECK(!unpack(file, 1, back) && back == tracks);                       // another disk's
    for (size_t cut = 0; cut < 60; cut++) CHECK(!unpack(std::vector<uint8_t>(file.begin(), file.begin() + (ptrdiff_t)cut), 0x1122334455667788ull, back));
    for (size_t at = 0; at < file.size(); at += at < 80 ? 1 : 997) {       // one bit changed anywhere
        auto bad = file;
        bad[at] ^= 4;
        CHECK(!unpack(bad, 0x1122334455667788ull, back));
    }
    auto longer = file;
    longer.push_back(0);
    CHECK(!unpack(longer, 0x1122334455667788ull, back));
    // A right checksum over wrong counts: refused by the sizes themselves.
    File wrong;
    wrong[MAX_TRACKS] = {true, {1}};
    CHECK(!unpack(pack(5, wrong), 5, back));
    wrong.clear();
    wrong[1] = {true, std::vector<uint8_t>(MAX_TRACK_BYTES + 1)};
    CHECK(!unpack(pack(5, wrong), 5, back));
    wrong[1] = {false, std::vector<uint8_t>(512)};
    CHECK(!unpack(pack(5, wrong), 5, back));
    CHECK(back == tracks);
    {   // an AmigaDOS track is its sectors, in any order and from any place; anything more on it keeps it as MFM
        std::vector<uint8_t> sectors(SECTORS_BYTES), out;
        for (size_t n = 0; n < sectors.size(); n++) sectors[n] = (uint8_t)(n * 7 + n / 512 * 31);
        for (size_t start : {0u, 300u, 12000u}) {
            const auto mfm = encoded(sectors, 77, start, 3);
            CHECK(sectors_of(mfm, 77, out) && out == sectors);
            CHECK(!sectors_of(mfm, 78, out));                              // another track's header
        }
        const auto good = encoded(sectors, 77, 0, 0);
        for (size_t p : {4u, 9u, 20u, 52u, 60u, 500u}) {                   // the mark, the header, the label, the sums, the data
            auto bad = good;
            bad[2 * 1088 + p] ^= 1;
            CHECK(!sectors_of(bad, 77, out));
        }
        auto more = good;
        more[12300] = more[12302] = 0x44; more[12301] = more[12303] = 0x89;    // a mark in the gap
        CHECK(!sectors_of(more, 77, out) && !sectors_of(std::vector<uint8_t>(12668, 0xAA), 77, out) && !sectors_of({}, 77, out));
        more.assign(12668, 0x44);
        CHECK(!sectors_of(more, 77, out));
    }
    {   // what a game wrote on a disk it is tried with: the sectors that differ, not the place they were written at
        std::vector<std::vector<uint8_t>> disk;
        std::vector<uint8_t> sectors(SECTORS_BYTES, 9);
        for (uint8_t t = 0; t < 3; t++) disk.push_back(encoded(sectors, t, 0, 0));
        CHECK(sectors_written(disk, {}, {}) == 0);
        CHECK(sectors_written(disk, {}, {{1, encoded(sectors, 1, 700, 4)}}) == 0);
        auto score = sectors;
        score[6 * SECTOR_BYTES + 5] ^= 1; score[6 * SECTOR_BYTES + 80] ^= 1;
        const Tracks saved{{1, encoded(score, 1, 0, 0)}};
        CHECK(sectors_written(disk, {}, saved) == 1);
        CHECK(sectors_written(disk, saved, saved) == 0);                   // written in an earlier game
        CHECK(sectors_written(disk, saved, {}) == 1);                      // put back as it was
        CHECK(sectors_written(disk, saved, {{1, saved.at(1)}, {2, encoded(std::vector<uint8_t>(SECTORS_BYTES), 2, 0, 0)}}) == 11);
        CHECK(sectors_written(disk, {}, {{2, std::vector<uint8_t>(12668, 0xAA)}}) == -1);      // a track being formatted
    }
    using namespace rr_amiga_diskwait;
    std::vector<Cue> cues{{false, 0x2BEA2, 1, true, 0}, {true, 99, 1, false, 0}}, none;
    unsigned cue = 9;
    {   // a game that loads track after track asks nothing, nor does one that reads nothing
        Watch watch;
        for (uint64_t f = 0; f < 4000; f++) CHECK(watch.note(f, f % 20 < 12, (int)(f / 20 % 160), true, 0, 0, none, cue) == NONE);
        for (uint64_t f = 4000; f < 9000; f++) CHECK(watch.note(f, false, 5, false, 0, 0, none, cue) == NONE);
    }
    {   // a poll of two tracks is seen, and a refused trial makes the next one wait
        Watch watch;
        uint64_t first = 0, second = 0;
        for (uint64_t f = 1; f < 2000 && !second; f++)
            if (watch.note(f, f % 30 < 10, 2 + (int)(f / 30 % 2), true, 0, 0, none, cue) == POLL) { if (first) second = f; else { first = f; watch.refused(f, 2); } }
        CHECK(first >= Watch::SHORT && first < 300 && second >= first + Watch::PAUSE);
    }
    {   // a loop with the drive off, a picture that blinks; the watch goes through a quick state
        Watch watch, loaded;
        for (uint64_t f = 1; f < 50; f++) CHECK(watch.note(f, false, 0, false, 0x2BEA2, 0, cues, cue) == NONE);
        int64_t fields[Watch::ALL];
        watch.save(fields, cues);
        auto kept = cues;
        kept[0].hits = 0;
        CHECK(loaded.load(fields, 49, kept) && loaded.note(50, false, 0, false, 0x2BEA2, 0, kept, cue) == CUED && cue == 0);
        fields[4] = 5;
        CHECK(!loaded.load(fields, 49, kept));
        Watch blink;
        Wait seen = NONE;
        for (uint64_t f = 1; f <= 50; f++) seen = blink.note(f, false, 0, true, 0x2BEA2, f % 2 ? 99 : 1, cues, cue);
        CHECK(seen == CUED && cue == 1);
    }
    {   // a volume AmigaDOS looks for: named after its words, or after a return address of the Kickstart; not the names it keeps elsewhere
        std::vector<uint8_t> ram(4096);
        const auto put = [&](size_t at, const char *text, size_t size) { std::copy(text, text + size, ram.begin() + (ptrdiff_t)at); };
        put(200, "\4Pin2\0", 6);                                          // a disk it knows
        put(300, "xPin2:file\0", 11);                                      // a path
        put(400, "\0\0\x17\x9cPin2\0", 9);                                // a window's title
        put(500, "\0\xfa\x18\x14Pin2x\0", 10);                            // a longer name
        CHECK(!asked(ram.data(), ram.size(), "pin2") && !asked(ram.data(), ram.size(), ""));
        put(1000, "\0\xfa\x18\x14Pin2\0", 9);
        const int64_t first = asked(ram.data(), ram.size(), "pin2");
        put(2001, "insert volume\0PIN2\0in any drive\0", 32);
        const int64_t second = asked(ram.data(), ram.size(), "pin2");
        CHECK(first > 0 && second > 0 && first != second && asked(ram.data(), ram.size(), "pin3") == 0);
        Watch watch;
        CHECK(watch.worth(1, first) && !watch.worth(2, 0));
        for (unsigned n = 0; n < Watch::TWICE; n++) watch.unasked(10, 1);
        CHECK(!watch.worth(1, first) && watch.worth(1, second));          // a name in a new place is a new request
        unsigned looks = 0;
        Watch idle;
        for (uint64_t f = 1; f <= 200; f++) looks += idle.look(f, true);
        CHECK(looks == 3 && !idle.look(201, false));
    }
    {   // once a loading is over, on a still picture, each other disk is tried once
        Watch watch;
        unsigned trials = 0;
        for (uint64_t f = 1; f < 3000; f++) {
            const bool reads = f < 100 || (f > 2000 && f < 2050);
            watch.note(f, reads, (int)(f % 160), reads, 0, 0, none, cue);
            watch.look(f, !reads);
            if (watch.calm(f, reads || f < 400 ? f << 16 : 7 << 16) && !reads) { CHECK(f >= 400 + Watch::STILL); trials++; watch.unmoved(f, 3); }
        }
        CHECK(trials == 6);
    }
    std::printf("%s (%d failures)\n", failures ? "FAILED" : "OK", failures);
    return failures != 0;
}
'''


class SentenceTests(Folder):
    def test_every_refusal_is_said_in_the_players_language(self):
        import gzip
        import re
        from retrorecomp import amiga_disk, amiga_dms, i18n
        said = [amiga_floppy.refusal(self.write(name, data)) for name, data in (
            ('G (Disk 1 of 3).adf', None), ('a.adf', adf()), ('b.adf', boot_disk()[:-512]), ('c.adz', gzip.compress(boot_disk())[:-9]), ('d.adf', b'UAE-1ADF' + bytes(99)))]
        reasons = [reason for module in (amiga_disk, amiga_dms, amiga_floppy) for reason in
                   re.findall(r"(?:DiskError|DmsError|_unread)\((?:path, )?f?'([^']+)'", Path(module.__file__).read_text(encoding='utf-8'))]
        self.assertGreater(len(reasons), 20)
        said += [f'G.zip {amiga_floppy.UNREAD.format(log=reason)}' for reason in reasons]
        raised = {}
        for key, a1200 in (('amiga_floppy_kick_500', False), ('amiga_floppy_kick_1200', True)):
            with self.assertRaises(ConversionError) as caught:
                amiga_floppy.kickstart(None, 'G', a1200)
            raised[str(caught.exception)] = key
            self.assertEqual(str(caught.exception), f'G {i18n.RAISED_AS[key]}')
        said += raised
        for sentence in said:
            # The page of a machine is under « Machines » in Options: the sentence raised is older, the one shown says it.
            self.assertEqual(i18n.log_text(sentence, 'en'), f'G {i18n.tr(raised[sentence], "en")}' if sentence in raised else sentence)
            for language in ('fr', 'de', 'es', 'it', 'ja', 'ru', 'zh'):
                shown = i18n.log_text(sentence, language)
                self.assertNotEqual(shown, sentence)
                self.assertNotIn('converted', shown)
        self.assertIn('no boot block', said[1])
        self.assertIn(i18n.tr('amiga_disk_no_boot', 'fr'), i18n.log_text(said[1], 'fr'))
        self.assertIn('x.adf: ' + i18n.tr('amiga_disk_password', 'de'),
                      i18n.log_text('G.m3u ' + amiga_floppy.UNREAD.format(log='x.adf: the DMS archive is encrypted: it needs its password'), 'de'))
        self.assertIn('(a.adf, b.adf)', i18n.log_text('G.zip ' + amiga_floppy.UNREAD.format(log='the same disk is there twice (a.adf, b.adf)'), 'es'))

    def test_an_amiga_ipf_no_longer_says_that_disks_do_not_convert(self):
        from retrorecomp import atarist, i18n
        self.assertEqual(i18n.RAISED_AS['ipf_amiga_why'], atarist.AMIGA_IPF_SENTENCE)
        for language in ('en', 'fr', 'de', 'es', 'it', 'ja', 'ru', 'zh'):
            shown = i18n.log_text('G.ipf ' + atarist.AMIGA_IPF_SENTENCE, language)
            self.assertTrue(shown.startswith('G.ipf ') and '.adf' in shown, shown)


class StartNoticeTests(unittest.TestCase):
    NOTICE = 'Auto disk change; if not, Ctrl+Alt+Page Down'

    def test_it_fits_on_one_line_and_names_the_keys_as_the_other_texts_do(self):
        """The plate of a notice holds 232 units of the menu's grid, the same in the smallest window (rr_menu_plate, retro_menu.c)."""
        import re
        root = Path(__file__).resolve().parents[1]
        menu = (root / 'native/retro_menu.c').read_text(encoding='utf-8')
        glyph = int(re.search(r'enum \{ GW = (\d+)', menu)[1])
        room = int(re.search(r'if \(content > (\d+)\)', menu)[1])
        rows = [re.findall(r'"([^"]*)"', line) for line in (root / 'native/hostkit/words/amiga.inc').read_text(encoding='ascii').splitlines()]
        notice = next(row for row in rows if row and row[0] == self.NOTICE)
        by_hand = next(row for row in rows if row and row[0] == 'Ctrl+Alt+Page Down  Next disk')
        self.assertEqual((len(notice), len(set(notice))), (5, 5))
        for text, other in zip(notice, by_hand):
            self.assertLessEqual(len(text) * glyph, room, text)
            self.assertTrue(text.endswith(' ' + other.split('  ')[0]), text)
            self.assertNotIn(':', text)                      # a word before a colon would be drawn as a key

    def test_a_game_of_one_disk_never_shows_it(self):
        adapter = (Path(__file__).resolve().parents[1] / 'native/hostkit/adapters/rrhk_amiga.inc').read_text(encoding='utf-8')
        body = adapter[adapter.index('static void a_disks(void) {'):]
        self.assertEqual(adapter.count(self.NOTICE), 1)
        self.assertLess(body.index('count < 2) { want_eject = want_swap = false; return; }'), body.index(self.NOTICE))


class NoMultiplayerTests(unittest.TestCase):
    """A floppy game's report says it plays no match: the lobby gives the reason and never offers it."""
    SAID = {'session': False, 'reason': 'a game on floppy disks has no multiplayer match yet'}

    def test_the_lobby_reads_the_reason_and_lists_no_such_game(self):
        from retrorecomp.compiled_games import no_session
        from retrorecomp.netplay import lobby_check
        from tests.test_netplay_lobby import Scratch, report
        self.assertIn(self.SAID['reason'], (ROOT / 'retrorecomp/amiga_conversion.py').read_text(encoding='utf-8'))
        first, second = '1' * 64, '2' * 64
        plain, floppy = report(machine='amiga', rom=first), {**report(machine='amiga', rom=second), 'multiplayer': self.SAID}
        self.assertEqual(no_session(plain), '')
        self.assertIsNotNone(lobby_check.game_from_report(plain, 'G').game)
        said = lobby_check.game_from_report(floppy, 'G')
        self.assertEqual((said.game, said.reason), (None, self.SAID['reason']))
        mine = Scratch(self)
        mine.add(plain, machine='amiga', rom=first)
        mine.add(floppy, machine='amiga', rom=second)
        listed = repr(mine.library().hostable())
        self.assertIn('amiga', listed)
        self.assertNotIn(second[:32], listed)
        self.assertEqual(len(mine.library().hostable()), 1)


class SaveFileTests(Folder):
    def test_the_save_file_comes_back_whole_or_not_at_all(self):
        from retrorecomp.core import toolchain
        from retrorecomp.platforms import build_executable, cmake_target_args
        (self.root / 'harness.cpp').write_text(HARNESS, encoding='utf-8')
        (self.root / 'CMakeLists.txt').write_text(
            'cmake_minimum_required(VERSION 3.20)\nproject(DiskSaveChecks LANGUAGES CXX)\nset(CMAKE_CXX_STANDARD 20)\n'
            'add_executable(disksave-checks harness.cpp)\n'
            f'target_include_directories(disksave-checks PRIVATE "{(ROOT / "native/amiga_machine").as_posix()}")\n'
            'if(MSVC)\ntarget_compile_options(disksave-checks PRIVATE /W4 /WX /utf-8)\n'
            'else()\ntarget_compile_options(disksave-checks PRIVATE -Wall -Wextra -Werror)\nendif()\n', encoding='utf-8')
        cmake, generator = toolchain()
        build = self.root / 'build'
        for command in ([str(cmake), '-S', str(self.root), '-B', str(build), '-G', generator, *cmake_target_args()],
                        [str(cmake), '--build', str(build), '--config', 'Release']):
            built = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
        (self.root / 'saves').mkdir()
        result = subprocess.run([str(build_executable(build, 'disksave-checks')), str(self.root / 'saves')], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
