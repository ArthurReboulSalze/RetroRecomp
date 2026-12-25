"""The tracks of a Saturn image without its sheet (retrorecomp/saturn_tracks.py), on authored images: no game byte is in this repository."""
from __future__ import annotations

import shutil
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from retrorecomp import psx_disc, route_verdict, saturn, saturn_conversion, saturn_disc, saturn_tracks
from retrorecomp.core import ConversionError
from tests.test_saturn_disc import DATA_SECTORS, SECTOR, header, raw_sector, user_sectors

SOUND = b'\x11' * SECTOR
QUIET = bytes(SECTOR)


def image(folder: Path, audio: list, *, name='lone.bin', volume: int | None = None, ip: bytes | None = None) -> Path:
    """An image of the authored data track, then `audio`: (sector, count) pairs. `volume`: the whole disc's sectors as the disc says them
    (the image's own size when not given)."""
    sectors = user_sectors(ip or header())
    after = b''.join(sector * count for sector, count in audio)
    pvd = bytearray(sectors[16])
    pvd[80:84] = (DATA_SECTORS + len(after) // SECTOR if volume is None else volume).to_bytes(4, 'little')
    sectors[16] = bytes(pvd)
    path = folder / name
    path.write_bytes(b''.join(raw_sector(n, s) for n, s in enumerate(sectors)) + after)
    return path


class LostSheetTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix='saturn-tracks-'))
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)

    def tracks(self, path):
        disc = saturn_disc.open_disc(path)
        self.addCleanup(disc.close)
        return [(t.number, t.mode, t.start, t.length, t.pregap, t.stored_pregap) for t in disc.tracks]

    def test_the_pause_in_the_image(self):
        path = image(self.folder, [(QUIET, 150), (SOUND, 400), (QUIET, 150), (SOUND, 500)])
        self.assertEqual(self.tracks(path), [(1, 'MODE1/2352', 0, 40, 0, 0), (2, 'AUDIO', 190, 400, 150, 150), (3, 'AUDIO', 740, 500, 150, 150)])

    def test_the_pause_left_out_of_the_image(self):
        """The disc says it is two seconds longer than the image: every later track is two seconds further on the disc."""
        audio = [(SOUND, 400), (QUIET, 150), (SOUND, 500)]
        path = image(self.folder, audio, volume=DATA_SECTORS + 150 + 1050)
        self.assertEqual(self.tracks(path), [(1, 'MODE1/2352', 0, 40, 0, 0), (2, 'AUDIO', 190, 400, 150, 0), (3, 'AUDIO', 740, 500, 150, 150)])
        disc = saturn_disc.open_disc(path)
        self.addCleanup(disc.close)
        self.assertEqual(disc.raw(190), SOUND)               # track 2's first sector is the image's first one after the data
        self.assertEqual(disc.leadout, DATA_SECTORS + 150 + 1050)

    def test_a_click_between_two_silences_makes_no_track(self):
        path = image(self.folder, [(QUIET, 150), (SOUND, 400), (QUIET, 150), (SOUND, 4), (QUIET, 149), (SOUND, 500)])
        self.assertEqual([row[2] for row in self.tracks(path)], [0, 190, 40 + 150 + 400 + 150 + 4 + 149])

    def test_a_silence_shorter_than_two_seconds_or_at_the_end_makes_no_track(self):
        path = image(self.folder, [(QUIET, 150), (SOUND, 400), (QUIET, 100), (SOUND, 500), (QUIET, 200)])
        self.assertEqual(len(self.tracks(path)), 2)

    def test_the_rebuilt_disc_is_the_one_its_sheet_describes(self):
        """The same geometry and the same digest as with the real sheet; the sheet, once there, wins, whatever its name."""
        path = image(self.folder, [(QUIET, 150), (SOUND, 400), (QUIET, 150), (SOUND, 500)])
        alone = saturn.read_input(path)
        self.assertTrue(alone.identity.rebuilt)
        digest = alone.sha256
        (self.folder / 'another name.cue').write_text(
            'FILE "lone.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n'
            '  TRACK 02 AUDIO\n    INDEX 00 00:00:40\n    INDEX 01 00:02:40\n'
            '  TRACK 03 AUDIO\n    INDEX 00 00:07:65\n    INDEX 01 00:09:65\n', encoding='ascii')
        named = saturn.read_input(path)
        self.assertFalse(named.identity.rebuilt)
        self.assertEqual((named.identity.geometry, named.sha256), (alone.identity.geometry, digest))

    def test_a_wrong_guess_never_beats_the_sheet(self):
        """Two silences inside one piece of music: the sheet says one track, and one it is."""
        path = image(self.folder, [(QUIET, 150), (SOUND, 400), (QUIET, 150), (SOUND, 500)])
        self.assertEqual(len(self.tracks(path)), 3)
        path.with_suffix('.cue').write_text('FILE "lone.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n'
                                            '  TRACK 02 AUDIO\n    INDEX 00 00:00:40\n    INDEX 01 00:02:40\n', encoding='ascii')
        self.assertEqual(len(self.tracks(path)), 2)

    def test_nothing_is_written_beside_the_image(self):
        path = image(self.folder, [(QUIET, 150), (SOUND, 400)])
        before = path.read_bytes()
        saturn.read_input(path).metadata()
        self.assertEqual([p.name for p in self.folder.iterdir()], ['lone.bin'])
        self.assertEqual(path.read_bytes(), before)

    def test_an_image_of_data_alone_stays_as_it_was(self):
        self.assertFalse(saturn.read_input(image(self.folder, [])).identity.rebuilt)

    def test_a_size_that_leaves_the_music_out_is_made_up_for_by_the_silence_of_the_pause(self):
        path = image(self.folder, [(QUIET, 150), (SOUND, 400)], volume=DATA_SECTORS)
        self.assertEqual([row[2] for row in self.tracks(path)], [0, 190])

    def test_blank_sectors_after_the_data_are_no_music(self):
        for blank in (1, 150, 151, 1000):
            with self.subTest(blank):
                path = image(self.folder, [(QUIET, blank)], name=f'blank{blank}.bin')
                self.assertEqual([(row[0], row[3]) for row in self.tracks(path)], [(1, DATA_SECTORS + blank)])
                self.assertFalse(saturn.read_input(path).identity.rebuilt)

    def test_one_bad_sector_in_the_data_is_no_music(self):
        with unittest.mock.patch.object(saturn_tracks, 'SHORTEST', 2):              # every sector is looked at
            path = image(self.folder, [])
            data = bytearray(path.read_bytes())
            data[30 * SECTOR:31 * SECTOR] = SOUND
            path.write_bytes(bytes(data))
            self.assertFalse(saturn.read_input(path).identity.rebuilt)

    def test_a_sheet_that_cannot_be_read_is_never_replaced_by_a_guess(self):
        path = image(self.folder, [(QUIET, 150), (SOUND, 400)])
        track, sheet = '\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n', self.folder / 'Game.cue'
        cases = {'the image was renamed': ('FILE "Game.bin" BINARY' + track + 'FILE "Track 2.bin" BINARY' + track, 'Game.bin is missing'),
                 'one of its files is missing': ('FILE "lone.bin" BINARY' + track + 'FILE "Track 3.bin" BINARY' + track, 'Track 3.bin is missing'),
                 'a type that is not read': ('FILE "lone.bin" BINARY' + track + 'FILE "2.wav" WAVE' + track, 'FILE type WAVE'),
                 'a damaged time': ('FILE "lone.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:xx:00\n', 'Game.cue: ')}
        for name, (text, reason) in cases.items():
            with self.subTest(name):
                sheet.write_text(text, encoding='ascii')
                self.assertIn(reason, saturn.recognise(path))
                with self.assertRaisesRegex(ConversionError, reason):
                    saturn.read_input(path)
        good = ('FILE "lone.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n  TRACK 02 AUDIO\n    INDEX 01 00:02:40\n')
        for name, data in {'a good sheet with a byte-order mark': good.encode('utf-8-sig'), 'a good sheet in UTF-16': good.encode('utf-16'),
                           'a good sheet in UTF-16 without its mark': good.encode('utf-16-le'), 'an empty sheet': b''}.items():
            with self.subTest(name):
                sheet.write_bytes(data)
                self.assertIn('Game.cue: ', saturn.recognise(path))
                with self.assertRaisesRegex(ConversionError, 'Game.cue: '):
                    saturn.read_input(path)
        with self.subTest('the sheet of another game of the folder'):
            image(self.folder, [], name='other.bin')
            sheet.write_text('FILE "Elsewhere.bin" BINARY' + track + 'FILE "Track 2.bin" BINARY' + track, encoding='ascii')
            self.assertTrue(saturn.read_input(path).identity.rebuilt)
        with self.subTest('an empty sheet among several images'):
            sheet.write_bytes(b'')
            self.assertTrue(saturn.read_input(path).identity.rebuilt)
        with self.subTest('a marked sheet that names the image among several'):
            sheet.write_bytes(good.encode('utf-16'))
            self.assertRaises(ConversionError, saturn.read_input, path)

    def test_a_disc_of_another_region_is_told_so_and_not_searched(self):
        path = image(self.folder, [(QUIET, 150), (SOUND, 400)], ip=header(area='E'))
        with unittest.mock.patch.object(saturn_tracks, 'rebuild', side_effect=AssertionError('searched')):
            self.assertIn('another region', saturn.recognise(path))

    def refused(self, path):
        self.assertEqual(saturn.recognise(path), f'{path.name}: {saturn_tracks.LOST}')
        with self.assertRaises(ConversionError) as raised:
            saturn.read_input(path)
        self.assertEqual(str(raised.exception), f'{path.name}: {saturn_tracks.LOST}')

    def test_what_cannot_be_worked_out_is_refused_with_its_reason(self):
        data = raw_sector(0, bytes(2048))
        cases = {'data after the music': [(QUIET, 150), (SOUND, 400), (data, 1), (SOUND, 400)],
                 'more tracks than a disc holds': [(QUIET, 150), *[(SOUND, 300), (QUIET, 150)] * 99, (SOUND, 300)]}
        for name, audio in cases.items():
            with self.subTest(name):
                self.refused(image(self.folder, audio, name=name + '.bin'))
        with self.subTest('music without a silence for more than ten minutes'):
            with unittest.mock.patch.object(saturn_tracks, 'LONGEST', 1000):
                self.refused(image(self.folder, [(QUIET, 150), (SOUND, 1001)], name='long.bin'))
        for cut in (100, 200, 100_000):
            with self.subTest(f'an image cut by {cut} sectors'):
                audio = [(QUIET, 150), (SOUND, 400), (QUIET, 150), (SOUND, 500)]
                self.refused(image(self.folder, audio, name=f'cut{cut}.bin', volume=DATA_SECTORS + 1200 + cut))
        with self.subTest('an image cut by the length of the pause, which it holds'):
            self.refused(image(self.folder, [(QUIET, 150), (SOUND, 400)], name='cut150.bin', volume=DATA_SECTORS + 550 + 150))
        for volume in (0, DATA_SECTORS):
            with self.subTest('no pause, and a size that leaves the music out', volume=volume):
                self.refused(image(self.folder, [(SOUND, 400), (QUIET, 150), (SOUND, 500)], name=f'short{volume}.bin', volume=volume))
        with self.subTest('music, then data to the end'):
            self.refused(image(self.folder, [(QUIET, 150), (SOUND, 400), (QUIET, 150), (data, 10)], name='data last.bin'))
        with self.subTest('longer than a CD'):
            with unittest.mock.patch.object(saturn_tracks, 'MOST', 500):
                self.refused(image(self.folder, [(QUIET, 150), (SOUND, 400)], name='large.bin'))
        with self.subTest('the first track of a disc in several files'):
            self.refused(image(self.folder, [], name='first.bin', volume=100_000))

    def test_another_machines_image_is_never_searched(self):
        path = image(self.folder, [(QUIET, 150), (SOUND, 400)], ip=bytes(2048))
        with unittest.mock.patch.object(saturn_tracks, 'rebuild', side_effect=AssertionError('searched')):
            self.assertIsNone(saturn.recognise(path))

    def test_one_track_of_a_sheet_is_remembered_with_all_its_files(self):
        """The first track alone is read as its sheet's disc: another track written over must have it read again."""
        from retrorecomp import disc_digests
        path = image(self.folder, [], name='Game (Track 1).bin')
        (self.folder / 'Game (Track 2).bin').write_bytes(SOUND * 400)
        (self.folder / 'Game.cue').write_text('FILE "Game (Track 1).bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n'
                                              'FILE "Game (Track 2).bin" BINARY\n  TRACK 02 AUDIO\n    INDEX 01 00:00:00\n', encoding='ascii')
        self.assertIn(str(self.folder / 'Game (Track 2).bin'), [row[0] for row in disc_digests.input_files(path)])
        other = image(self.folder, [], name='other.bin')
        self.assertNotIn(str(self.folder / 'Game (Track 2).bin'), [row[0] for row in disc_digests.input_files(other)])

    def test_a_remembered_digest_follows_the_tracks(self):
        """A scan remembers a disc's digest by its files: the same image read another way must not get the other's."""
        from retrorecomp import disc_digests
        path = image(self.folder, [(QUIET, 150), (SOUND, 400)])
        plain, rebuilt = psx_disc.read_raw_image(path), saturn_disc.open_disc(path)
        self.addCleanup(plain.close)
        self.addCleanup(rebuilt.close)
        with disc_digests.remembered():
            first = disc_digests.digest(plain)
            self.assertNotEqual(disc_digests.digest(rebuilt), first)
            self.assertEqual(disc_digests.digest(plain), first)


class SaidTests(unittest.TestCase):
    """The report says which tracks are sure and which are guessed, and the window's warning follows from it."""

    def listed(self, count, rebuilt=True):
        geometry = {'tracks': [[n, 'AUDIO' if n > 1 else 'MODE1/2352', n * 1000, 850, 150] for n in range(1, count + 1)], 'leadout': 0}
        return saturn_conversion.track_list(saturn_disc.DiscIdentity(None, None, geometry, 'bin', rebuilt))

    def test_the_report(self):
        found = self.listed(4)
        self.assertEqual((found['sure'], found['guessed'], found['starts']), ([1, 2], [3, 4], [1000, 2000, 3000, 4000]))
        self.assertEqual(self.listed(4, rebuilt=False), {'source': 'the disc image'})

    def test_the_warning(self):
        moving = [{'liveness': {'frames': 3600, 'nonblack_frames': 3450, 'last_picture_change_frame': 3500}}]
        for rows in ([], moving):
            self.assertEqual(route_verdict.verdict({'final_checks': rows, 'disc': {'track_list': self.listed(4)}})['kind'], 'tracks_guessed')
        self.assertEqual(route_verdict.verdict({'disc': {'track_list': self.listed(2)}})['kind'], 'tracks_guessed')     # « no other track » is a guess
        self.assertIsNone(route_verdict.verdict({'disc': {'track_list': self.listed(4, False)}}))
        black = [{'liveness': {'frames': 3600, 'nonblack_frames': 1}}]
        both = route_verdict.verdict({'final_checks': black, 'disc': {'track_list': self.listed(4)}})
        self.assertEqual((both['kind'], both['tracks_guessed']), ('black', True))
        self.assertEqual(len(set(route_verdict.sentences(both))), 2)                                # neither hides the other
        self.assertNotIn('tracks_guessed', route_verdict.verdict({'final_checks': black}))

    def test_the_words_are_the_ones_translated(self):
        from retrorecomp.i18n import STRINGS
        self.assertEqual(STRINGS['saturn_disc_tracks'][0], saturn_tracks.LOST)


if __name__ == '__main__':
    unittest.main()
