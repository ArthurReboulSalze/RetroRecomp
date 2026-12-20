"""PlayStation discs kept as separate files are one game (rom_sources.disk_sets, the profile's `disk_set`): synthetic discs only."""
from pathlib import Path
import tempfile
import unittest
from unittest import mock
from zipfile import ZipFile

from retrorecomp import batch, psx, queue_import, rom_sources
from tests.test_psx_disc import raw_sector, user_sectors

EUROPE = b'          Licensed  by          Sony Computer Entertainment Euro pe   '
AMERICA = b'          Licensed  by          Sony Computer Entertainment Amer  ica '


def write_disc(folder: Path, name: str, number: int, licence: bytes = EUROPE, boot: str = 'SLES_123.45') -> Path:
    """A small PlayStation disc as a CUE sheet and its BIN; `number` makes the discs of one game differ."""
    user, _ = user_sectors(boot, licence)
    user[30] = bytes([number]) * 16
    (folder / f'{name}.bin').write_bytes(b''.join(raw_sector(lba, data) for lba, data in enumerate(user)))
    sheet = folder / f'{name}.cue'
    sheet.write_text(f'FILE "{name}.bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n', encoding='utf-8')
    return sheet


class SeparateDiscsTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.folder = self.root / 'roms'
        self.folder.mkdir()
        patcher = mock.patch.object(rom_sources, 'data_directory', return_value=self.root / 'datas')
        patcher.start()
        self.addCleanup(patcher.stop)
        available = mock.patch('retrorecomp.psx.converter_available', return_value=True)
        available.start()
        self.addCleanup(available.stop)

    def queue(self, paths):
        return queue_import.expand_paths(paths, lambda key, **values: (key, values))

    def discs(self, game: str, numbers=(1, 2), form='{game} (Disc {n})', **options) -> list:
        return [write_disc(self.folder, form.format(game=game, n=n), n, **options) for n in numbers]

    def test_two_discs_are_one_game_with_the_identity_of_their_playlist(self):
        first, second = self.discs('Quest (Europe)')
        files, logs = self.queue([second, first])
        self.assertEqual(len(files), 1)
        self.assertEqual((files[0].suffix, files[0].parent.parent.name), ('.m3u', 'psx-sets'))
        self.assertIn(('psx_set_queued', {'title': 'Quest (Europe)', 'count': 2}), logs)
        self.assertEqual(rom_sources.playlist_owner(files[0]), 'psx')
        row = batch.identify(files[0])
        self.assertEqual((row.system, row.error), ('psx', ''))
        own = self.folder / 'Quest.m3u'
        own.write_text(f'{first.name}\n{second.name}\n', encoding='utf-8')
        self.assertEqual(row.sha256, psx.read_input(own).sha256)          # the same discs in a player's own M3U: the same game
        self.assertNotEqual(row.sha256, psx.read_input(first).sha256)     # disc 1 alone is another game
        self.assertEqual(psx.read_input(files[0]).discs[1].region, 'pal')

    def test_the_names_players_give_their_discs(self):
        for form in ('{game} (Disc {n})', '{game} (Disc {n} of 2)', '{game} (CD {n})', '{game} (CD{n})', '{game} (Disque {n})',
                     '{game} ({n} of 2)', '{game} - Disc {n}', '{game} CD{n}', '{game}_disc{n}'):
            with self.subTest(form=form):
                for old in self.folder.iterdir():
                    old.unlink()
                discs = self.discs('Quest', form=form)
                files, _ = self.queue(discs)
                self.assertEqual([path.suffix for path in files], ['.m3u'])
                self.assertEqual(files[0].stem, 'Quest')

    def test_a_player_playlist_wins(self):
        discs = self.discs('Quest (Europe)')
        own = self.folder / 'Quest.m3u'
        own.write_text(''.join(f'{disc.name}\n' for disc in discs), encoding='utf-8')
        files, _ = self.queue([*discs, own])
        self.assertEqual(files, [own])
        self.assertEqual(batch.identify(own).system, 'psx')

    def test_two_regions_side_by_side_are_two_games(self):
        europe = self.discs('Quest (Europe)')
        america = self.discs('Quest (USA)', licence=AMERICA, boot='SLUS_123.45')
        files, _ = self.queue([*europe, *america])
        self.assertEqual(sorted(path.stem for path in files), ['Quest (Europe)', 'Quest (USA)'])
        self.assertEqual(len({batch.identify(path).sha256 for path in files}), 2)

    def test_one_disc_brings_the_others_and_a_missing_one_is_said(self):
        first, second = self.discs('Quest (Europe)')
        files, _ = self.queue([second])                                    # dropped alone: its folder holds the set
        self.assertEqual([path.suffix for path in files], ['.m3u'])
        second.unlink()
        lone = write_disc(self.folder, 'Quest (Europe) (Disc 1 of 2)', 1)
        first.unlink()
        files, logs = self.queue([lone])
        self.assertEqual(files, [lone])                                    # what is there is converted
        self.assertIn(('x68_set_incomplete', {'title': 'Quest (Europe)', 'missing': '2', 'total': 2}), logs)

    def test_discs_in_separate_zips(self):
        zipped = []
        for number in (1, 2):
            name = f'Quest (Europe) (Disc {number})'
            sheet = write_disc(self.folder, name, number)
            archive = self.folder / f'{name}.zip'
            with ZipFile(archive, 'w') as out:
                out.write(sheet, sheet.name)
                out.write(sheet.with_suffix('.bin'), sheet.with_suffix('.bin').name)
            sheet.unlink()
            sheet.with_suffix('.bin').unlink()
            zipped.append(archive)
        with mock.patch('retrorecomp.disc_zip._cache_root', return_value=self.root / 'unzipped'):
            files, _ = self.queue(zipped)
            self.assertEqual([path.suffix for path in files], ['.m3u'])
            item = psx.read_input(files[0])
            self.assertEqual(len(item.discs), 2)
            self.assertEqual(batch.identify(files[0]).system, 'psx')

    def test_a_set_with_a_disc_that_is_not_a_playstation_one_stays_apart(self):
        first = write_disc(self.folder, 'Quest (Disc 1)', 1)
        (self.folder / 'Quest (Disc 2).bin').write_bytes(bytes(2352 * 40))
        other = self.folder / 'Quest (Disc 2).cue'
        other.write_text('FILE "Quest (Disc 2).bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n', encoding='utf-8')
        files, logs = self.queue([first, other])
        self.assertEqual(files, [first, other])
        self.assertFalse([key for key, _ in logs if key.endswith('_set_queued')])

    def test_a_sheet_and_its_image_are_one_disc(self):
        """Review F2: « (Disc 1).cue » beside « (Disc 1).img » is one disc, the sheet (a CloneCD set too): the set groups."""
        discs = self.discs('Quest (Europe)')
        for disc in discs:
            disc.with_suffix('.bin').rename(disc.with_suffix('.img'))
            disc.write_text(disc.read_text(encoding='utf-8').replace('.bin', '.img'), encoding='utf-8')
        images = [disc.with_suffix('.img') for disc in discs]
        files, logs = self.queue([*discs, *images])
        self.assertEqual([path.suffix for path in files], ['.m3u'])
        self.assertEqual([Path(line).name for line in files[0].read_text(encoding='utf-8').splitlines() if not line.startswith('#')],
                         [disc.name for disc in discs])

    def test_a_players_playlist_of_a_zipped_and_a_loose_disc(self):
        """Review F3: the loose disc of a playlist that also names a ZIP is read where the playlist is."""
        first = write_disc(self.folder, 'Quest (Europe) (Disc 1)', 1)
        archive = self.folder / 'Quest (Europe) (Disc 1).zip'
        with ZipFile(archive, 'w') as out:
            out.write(first, first.name)
            out.write(first.with_suffix('.bin'), first.with_suffix('.bin').name)
        first.unlink(); first.with_suffix('.bin').unlink()
        second = write_disc(self.folder, 'Quest (Europe) (Disc 2)', 2)
        own = self.folder / 'Quest.m3u'
        own.write_text(f'{archive.name}\n{second.name}\n', encoding='utf-8')
        with mock.patch('retrorecomp.disc_zip._cache_root', return_value=self.root / 'unzipped'):
            self.assertIs(psx.recognise(own), True)
            self.assertEqual(len(psx.read_input(own).discs), 2)

    def test_a_damaged_disc_costs_its_set_never_the_drop(self):
        """Review F6: any error of a disc's reader leaves the set apart; the drop goes on."""
        discs = self.discs('Quest (Europe)')
        with mock.patch.object(psx.psx_disc, 'describe', side_effect=RuntimeError('damaged')):
            self.assertFalse(psx.claims_set(discs))

    def test_discs_of_two_regions_under_one_name_stay_apart(self):
        first = write_disc(self.folder, 'Quest (Disc 1)', 1)
        second = write_disc(self.folder, 'Quest (Disc 2)', 2, licence=AMERICA, boot='SLUS_123.45')
        files, _ = self.queue([first, second])
        self.assertEqual(files, [first, second])


if __name__ == '__main__':
    unittest.main()
