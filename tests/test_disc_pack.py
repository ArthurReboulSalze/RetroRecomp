"""The neutral disc pack (retrorecomp/disc_pack.py) on discs the test builds itself: no commercial disc, no compiler.

The C reader of the same pack is checked by tools/disc_pack_selftest.py, which uses the discs of this file.
"""
from __future__ import annotations

import hashlib
import shutil
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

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


def noise(folder: Path) -> psx_disc.Disc:
    """Sectors no codec makes smaller, among others; a track that does not end with a whole block."""
    hard = b''.join(hashlib.sha256(bytes([n % 251, n // 251, 7])).digest() for n in range(16 * 2352 // 32))
    return sheet(folder, 'noise.cue', {'noise.bin': image(0, 8) + hard + image(60, 11)}, 'FILE "noise.bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n')


def mode1(folder: Path) -> psx_disc.Disc:
    """Two seconds of pregap left out, then raw Mode 1 sectors with their real EDC and parity; one of them has a byte of parity wrong."""
    from retrorecomp import cd_chd
    rows = []
    for number in range(19):
        head = SYNC + bytes([0, 2 + number // 75, (number % 75 // 10) << 4 | number % 75 % 10, 1])
        body = bytearray(head + bytes((number * 5 + n // 3) % 256 for n in range(2048)) + bytes(288))
        value = 0
        for byte in body[:2064]:
            value ^= byte
            for _ in range(8):
                value = value >> 1 ^ (0xD8018001 if value & 1 else 0)
        body[2064:2068] = value.to_bytes(4, 'little')
        cd_chd._ecc_generate(body)
        rows.append(body)
    rows[17][2100] ^= 1
    return sheet(folder, 'mode1.cue', {'mode1.bin': b''.join(rows)}, 'FILE "mode1.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n')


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

    def all_sectors(self, path: Path) -> list[bytes]:
        with disc_pack.Reader(path) as reader:
            return [reader.sectors(track, 0, track.sectors) for tracks, _ in reader.pack.discs for track in tracks]

    def test_a_pack_that_does_not_fit_on_the_disk_is_refused_before_it_is_written(self):
        disc = self.keep(mixed(self.folder))
        with mock.patch.object(shutil, 'disk_usage', return_value=SimpleNamespace(free=disc_pack.SPARE)), self.assertRaisesRegex(disc_pack.PackError, 'not enough free space'):
            disc_pack.write([disc], self.folder / 'full.pack')
        self.assertEqual([p.name for p in self.folder.glob('full.pack*')], [])

    def test_without_the_pinned_zstd_the_sectors_are_held_as_they_are(self):
        disc, path = self.keep(mixed(self.folder)), self.folder / 'out.pack'
        raw = disc_pack.write([disc], path)
        good = path.read_bytes()
        with mock.patch.object(disc_pack, 'can_compress', return_value=False):
            self.assertEqual(disc_pack.write([disc], path, compress=True), raw)
        self.assertEqual(path.read_bytes(), good)
        self.assertEqual(self.all_sectors(path), [image(0, 20), image(40, 12, mode=0), image(90, 5, mode=0)])


class ZstdChoiceTests(unittest.TestCase):
    setUp, keep = DiscPackTests.setUp, DiscPackTests.keep

    def test_a_library_that_is_absent_or_of_another_release_is_not_taken(self):
        self.assertIsNone(disc_pack._library_zstd(['rr-no-such-library.so']))

    def test_a_game_packed_without_zstd_says_so(self):
        disc, lines = self.keep(mixed(self.folder)), []
        with mock.patch.object(disc_pack, 'can_compress', return_value=False):
            held = disc_pack.write_for_game([disc], self.folder / 'out.pack', lines.append)
        self.assertEqual(held.version, disc_pack.VERSION)
        self.assertTrue(any('uncompressed' in line and '1.5.7' in line for line in lines), lines)


@unittest.skipUnless(disc_pack.can_compress(), 'neither this Python nor a libzstd of the pinned release compresses')
class CompressedPackTests(unittest.TestCase):
    setUp, keep, all_sectors = DiscPackTests.setUp, DiscPackTests.keep, DiscPackTests.all_sectors

    def both(self, *discs):
        raw, small = self.folder / 'raw.pack', self.folder / 'small.pack'
        return raw, disc_pack.write(discs, raw), small, disc_pack.write(discs, small, compress=True)

    def test_the_pinned_release_gives_the_pinned_bytes(self):
        """The same frame from Python 3.14's module (Windows) and from a libzstd loaded by ctypes (the Linux converter, 3.13): the hashes were taken on Windows."""
        block = b''.join(hashlib.sha256(struct.pack('<I', n // 7)).digest()[:16] + bytes([n % 5]) * 48 for n in range(292))
        held = disc_pack.zstd.compress(block, level=disc_pack.ZSTD_LEVEL)
        self.assertEqual(hashlib.sha256(held).hexdigest(), '4837faaf4fb597c36a620540a75ec5625159ba4c3b550112cd91f46ba61d6cab')
        self.assertEqual(disc_pack.zstd.decompress(held), block)

    def test_this_python_compresses_with_the_pinned_release(self):
        self.assertTrue(disc_pack.can_compress(), 'disc_pack.ZSTD_VERSION is not the zstd of the Python that builds Retro-Recomp')

    def test_every_sector_reads_back_and_the_tracks_are_those_of_the_raw_pack(self):
        raw, before, small, after = self.both(*(self.keep(make(self.folder)) for make in (mixed, ready, cooked, noise)))
        self.assertEqual((before.version, after.version), (1, 2))
        self.assertEqual(after.discs, before.discs)
        self.assertEqual(self.all_sectors(small), self.all_sectors(raw))
        self.assertEqual({codec for codec, _, _ in after.blocks}, {disc_pack.STORED, disc_pack.ZSTD})
        self.assertLess(small.stat().st_size, raw.stat().st_size)
        self.assertEqual(disc_pack.find(small), after)
        self.assertEqual(after.metadata()['sector_bytes'], before.sector_bytes)
        with disc_pack.Reader(small) as reader:                     # any place, through the blocks' edges
            track = reader.pack.discs[3][0][0]
            for first, count in ((0, 1), (7, 2), (23, 12), (34, 9), (35, 1)):
                with self.subTest(first=first):
                    self.assertEqual(reader.sectors(track, first, count), self.all_sectors(raw)[-1][2352 * first:2352 * (first + count)])

    def test_the_same_disc_gives_the_same_file_for_any_number_of_workers(self):
        disc, files = self.keep(noise(self.folder)), []
        for workers in (1, 1, 5):
            disc_pack.write([disc], self.folder / 'again.pack', compress=True, workers=workers)
            files.append((self.folder / 'again.pack').read_bytes())
        self.assertEqual(files, files[:1] * 3)

    def test_the_pack_follows_any_program_unchanged(self):
        _, _, small, alone = self.both(self.keep(mixed(self.folder)))
        program, game = self.folder / 'game.exe', self.folder / 'packed.exe'
        program.write_bytes(b'P' * 4099)
        self.assertEqual(disc_pack.attach(program, small, game).blocks, alone.blocks)
        self.assertEqual(game.read_bytes(), program.read_bytes() + small.read_bytes())
        self.assertEqual(self.all_sectors(game), self.all_sectors(small))

    def test_a_damaged_block_or_index_is_an_error(self):
        _, _, small, pack = self.both(self.keep(noise(self.folder)))
        good = small.read_bytes()
        starts, at = [], 0
        for _, held, _ in pack.blocks:
            starts.append(at)
            at += held
        for start in starts:
            data = bytearray(good)
            data[start + 9] ^= 1
            small.write_bytes(data)
            with self.subTest(start=start), self.assertRaisesRegex(disc_pack.PackError, 'damaged'):
                self.all_sectors(small)
        for at in (-66, -64 - 8 * len(pack.blocks) - 16):           # a check of the index, its first number
            data = bytearray(good)
            data[at] ^= 1
            small.write_bytes(data)
            with self.subTest(at=at), self.assertRaises(disc_pack.PackError):
                disc_pack.find(small)


if __name__ == '__main__':
    unittest.main()
