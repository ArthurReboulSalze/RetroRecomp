"""The neutral disc pack (retrorecomp/disc_pack.py) on discs the test builds itself: no commercial disc, no compiler.

The C reader of the same pack is checked by tools/disc_pack_selftest.py, which uses the discs of this file.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from retrorecomp import disc_pack, psx_disc  # noqa: E402

SYNC = b'\x00' + b'\xff' * 10 + b'\x00'


def sector(seed: int, size: int = 2352, mode: int = 2) -> bytes:
    """A recognisable sector; a raw data one has its sync and mode."""
    body = bytes((seed * 7 + n * 3) % 251 for n in range(size))
    return SYNC + bytes([0, 2, seed % 75, mode]) + body[16:] if size == 2352 and mode else body


def image(first: int, count: int, size: int = 2352, mode: int = 2) -> bytes:
    return b''.join(sector(first + n, size, mode) for n in range(count))


def sheet(folder: Path, name: str, files: dict[str, bytes], text: str) -> psx_disc.Disc:
    for file, data in files.items():
        (folder / file).write_bytes(data)
    (folder / name).write_text(text, encoding='utf-8')
    return psx_disc.read_cue(folder / name)


def mixed(folder: Path) -> psx_disc.Disc:
    """Data, then two CD audio tracks: one with a pregap the dump holds, one with a pregap it leaves out."""
    return sheet(folder, 'mixed.cue', {'mixed.bin': image(0, 20) + image(40, 12, mode=0), 'mixed2.bin': image(90, 5, mode=0)},
                 'FILE "mixed.bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n  TRACK 02 AUDIO\n    INDEX 00 00:00:20\n    INDEX 01 00:00:24\n'
                 'FILE "mixed2.bin" BINARY\n  TRACK 03 AUDIO\n    PREGAP 00:02:00\n    INDEX 01 00:00:00\n')


def ready(folder: Path, gap: int = 30, name: str = 'ready') -> psx_disc.Disc:
    """The program before index 01 of the first audio track, as a CD-i Ready dump has it."""
    return sheet(folder, f'{name}.cue', {f'{name}.bin': image(0, gap) + image(200, 8, mode=0)},
                 f'FILE "{name}.bin" BINARY\n  TRACK 01 AUDIO\n    INDEX 00 00:00:00\n    INDEX 01 {gap // 4500:02d}:{gap // 75:02d}:{gap % 75:02d}\n')


def cooked(folder: Path) -> psx_disc.Disc:
    return sheet(folder, 'cooked.cue', {'cooked.bin': image(0, 9, 2048, 0)}, 'FILE "cooked.bin" BINARY\n  TRACK 01 MODE1/2048\n    INDEX 01 00:00:00\n')


class DiscPackTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def keep(self, disc: psx_disc.Disc) -> psx_disc.Disc:
        self.addCleanup(disc.close)
        return disc

    def stored(self, path: Path, pack: disc_pack.Pack, disc: int, track: int) -> bytes:
        t = pack.discs[disc][0][track]
        with open(path, 'rb') as stream:
            stream.seek(pack.base + t.offset)
            return stream.read((t.start - t.stored + t.length) * t.sector_bytes)

    def test_every_stored_sector_is_kept_and_numbered_as_the_disc_counts_it(self):
        path = self.folder / 'out.pack'
        pack = disc_pack.write([self.keep(mixed(self.folder))], path)
        tracks, leadout = pack.discs[0]
        self.assertEqual([(t.number, t.kind, t.index0, t.stored, t.start, t.length) for t in tracks],
                         [(1, 2, 0, 0, 0, 20), (2, 0, 20, 20, 24, 8), (3, 0, 32, 182, 182, 5)])
        self.assertEqual((leadout, pack.base), (187, 0))
        self.assertEqual(self.stored(path, pack, 0, 0), image(0, 20))
        self.assertEqual(self.stored(path, pack, 0, 1), image(40, 12, mode=0))
        self.assertEqual(self.stored(path, pack, 0, 2), image(90, 5, mode=0))
        self.assertEqual(disc_pack.find(path), pack)

    def test_a_program_before_index_01_of_track_1_keeps_its_place_on_the_disc(self):
        for gap, first in ((30, 0), (150, -150), (400, 0)):
            with self.subTest(gap=gap):
                path = self.folder / f'{gap}.pack'
                pack = disc_pack.write([self.keep(ready(self.folder, gap, f'r{gap}'))], path)
                track = pack.discs[0][0][0]
                self.assertEqual((track.index0, track.stored, track.start), (first, first, first + gap))
                self.assertEqual(pack.discs[0][1], first + gap + 8)
                self.assertEqual(self.stored(path, pack, 0, 0)[:2352], sector(0))

    def test_the_pack_follows_any_program_unchanged(self):
        disc = self.keep(mixed(self.folder))
        alone = self.folder / 'alone.pack'
        disc_pack.write([disc], alone)
        for size in (1, 4099):
            program = self.folder / 'game.exe'
            program.write_bytes(b'P' * size)
            game = self.folder / 'packed.exe'
            pack = disc_pack.write([disc], game, program)
            self.assertEqual(pack.base, size)
            self.assertEqual(game.read_bytes(), program.read_bytes() + alone.read_bytes())
            again = self.folder / 'attached.exe'
            self.assertEqual(disc_pack.attach(program, alone, again), pack)
            self.assertEqual(again.read_bytes(), game.read_bytes())

    def test_several_discs_and_cooked_sectors(self):
        path = self.folder / 'two.pack'
        pack = disc_pack.write([self.keep(cooked(self.folder)), self.keep(ready(self.folder))], path)
        self.assertEqual([(len(tracks), tracks[0].kind, tracks[0].sector_bytes) for tracks, _ in pack.discs], [(1, 1, 2048), (1, 0, 2352)])
        self.assertEqual(self.stored(path, pack, 0, 0), image(0, 9, 2048, 0))
        self.assertEqual(self.stored(path, pack, 1, 0), image(0, 30) + image(200, 8, mode=0))
        with self.assertRaises(disc_pack.PackError):
            disc_pack.write([], path)

    def test_a_damaged_pack_is_an_error_and_another_file_holds_none(self):
        path = self.folder / 'p.pack'
        disc_pack.write([self.keep(cooked(self.folder))], path)
        good = path.read_bytes()
        self.assertIsNone(disc_pack.find(self.folder / 'cooked.bin'))
        path.write_bytes(good + b'x')
        self.assertIsNone(disc_pack.find(path))                       # something after the trailer: no pack is seen
        self.assertEqual(disc_pack.find(path, len(good)).base, 0)
        for at in (-64, -32, -24, -16, -12, -70):                     # digest, size, table place and size, version, the table itself
            data = bytearray(good)
            data[at] ^= 1
            path.write_bytes(data)
            with self.subTest(at=at), self.assertRaises(disc_pack.PackError):
                disc_pack.find(path)

    def test_an_interrupted_write_leaves_no_file(self):
        disc = self.keep(cooked(self.folder))
        (self.folder / 'cooked.bin').write_bytes(image(0, 4, 2048, 0))
        path = self.folder / 'cut.pack'
        with self.assertRaises(psx_disc.DiscError):
            disc_pack.write([disc], path)
        self.assertEqual([p.name for p in self.folder.glob('cut.pack*')], [])


if __name__ == '__main__':
    unittest.main()
