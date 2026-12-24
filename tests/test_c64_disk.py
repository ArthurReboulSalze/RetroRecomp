"""The Commodore 64 disk reader (retrorecomp/c64_disk.py) on images built here: a D64 of every size, a G64 whose GCR track is written
by the test (starting at an arbitrary bit, a sector running round its end), ZIPs, M3Us and numbered files. No game, no disk of anyone."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import tempfile
import unittest
import zipfile

from retrorecomp import c64_disk, disk_playlist, recovered

GCR = (0x0A, 0x0B, 0x12, 0x13, 0x0E, 0x0F, 0x16, 0x17, 0x09, 0x19, 0x1A, 0x1B, 0x0D, 0x1D, 0x1E, 0x15)
CHAIN = (1, 4, 7, 10, 13, 16, 2, 5, 8, 11, 14, 17, 3, 6, 9, 12, 15, 18)
PRG, SEQ, DEL, USR = 0x82, 0x81, 0x80, 0x83
SIZES = {174848: 35, 175531: 35, 196608: 40, 197376: 40, 205312: 42, 206114: 42}


def per_track(track: int) -> int:
    return 21 if track <= 17 else 19 if track <= 24 else 18 if track <= 30 else 17


def offset(track: int, sector: int) -> int:
    return (sum(per_track(t) for t in range(1, track)) + sector) * 256


def padded(name: bytes) -> bytes:
    return name.ljust(16, b'\xa0')


def d64(entries=(), size: int = 174848, title: bytes = b'TEST DISK', loop: bool = False, marker: int = 0) -> bytes:
    """A D64 whose directory holds `entries` = ((type byte, name bytes, blocks), ...), eight to a sector along CHAIN; `marker`
    is written in the first byte of track 1 sector 0 so that two images differ."""
    image = bytearray(size)
    image[offset(1, 0)] = marker
    bam = offset(18, 0)
    image[bam:bam + 2] = bytes((18, 1))
    image[bam + 0x90:bam + 0xA0] = padded(title)
    groups = [entries[i:i + 8] for i in range(0, len(entries), 8)] or [()]
    for index, group in enumerate(groups):
        base = offset(18, CHAIN[index])
        for slot, (kind, name, blocks) in enumerate(group):
            raw = bytearray(32)
            raw[2] = kind
            raw[3:5] = bytes((17, 0))
            raw[5:21] = padded(name)
            raw[30:32] = blocks.to_bytes(2, 'little')
            image[base + slot * 32:base + slot * 32 + 32] = raw
        last = index == len(groups) - 1
        link = (18, CHAIN[0] if loop else 0) if last else (18, CHAIN[index + 1])
        image[base:base + 2] = bytes((0, 0xFF)) if last and not loop else bytes(link)
    return bytes(image)


# ---- the G64, written here: GCR, syncs, and a track that starts anywhere ----

def gcr(data: bytes) -> str:
    return ''.join(format(GCR[b >> 4], '05b') + format(GCR[b & 15], '05b') for b in data)


def track_bits(image: bytes, track: int, cut: int, flip_data_of: int | None = None) -> bytes:
    bits = ''
    for s in range(per_track(track)):
        data = image[offset(track, s):offset(track, s) + 256]
        check = 0
        for value in data:
            check ^= value
        header = bytes((8, s ^ track ^ 0x42 ^ 0x41, s, track, 0x42, 0x41, 15, 15))
        block = bytes((7,)) + data + bytes((check, 0, 0))
        encoded = gcr(block)
        if s == flip_data_of:
            encoded = encoded[:1000] + ('1' if encoded[1000] == '0' else '0') + encoded[1001:]
        bits += '1' * 40 + gcr(header) + '01010101' * 9 + '1' * 40 + encoded + '01010101' * 8
    total = 7692 * 8
    assert len(bits) <= total
    bits += ('01' * total)[:total - len(bits)]
    bits = bits[cut:] + bits[:cut]
    return int(bits, 2).to_bytes(7692, 'big')


def g64(image: bytes, tracks=(18,), cut: int = 0, flip_data_of: int | None = None) -> bytes:
    head = bytearray(b'GCR-1541' + bytes((0, 84)) + (7692).to_bytes(2, 'little') + bytes(84 * 8))
    body = b''
    for track in tracks:
        head[12 + 4 * (track - 1) * 2:16 + 4 * (track - 1) * 2] = (len(head) + len(body)).to_bytes(4, 'little')
        body += (7692).to_bytes(2, 'little') + track_bits(image, track, cut, flip_data_of)
    return bytes(head) + body


class Workspace(unittest.TestCase):
    def setUp(self):
        self._folder = tempfile.TemporaryDirectory()
        self.addCleanup(self._folder.cleanup)
        self.folder = Path(self._folder.name)

    def put(self, name: str, data: bytes, folder: Path | None = None) -> Path:
        target = (folder or self.folder) / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return target

    def text(self, name: str, text: str) -> Path:
        path = self.folder / name
        path.write_text(text, encoding='utf-8')
        return path


GAME = ((DEL, b'-' * 16, 0), (PRG, b'LOADER', 3), (PRG, b'GAME', 40))


class Sizes(Workspace):
    def test_every_size(self):
        for size, tracks in SIZES.items():
            image = d64(GAME, size, marker=7)
            self.assertEqual(c64_disk.sector(image, 1, 0)[0], 7)
            last = c64_disk.sector(image, tracks, per_track(tracks) - 1)
            self.assertEqual(len(last), 256)
            self.assertEqual(c64_disk.directory(image, '.d64').name, 'TEST DISK')
            read = c64_disk.read_input(self.put(f'g{size}.d64', image))
            self.assertEqual(read.disks[0].format, 'd64')
            self.assertEqual(read.disks[0].size, size)

    def test_sectors_per_track(self):
        self.assertEqual([per_track(t) for t in (1, 17, 18, 24, 25, 30, 31, 42)], [21, 21, 19, 19, 18, 18, 17, 17])
        self.assertEqual([c64_disk.sectors_in_track(t) for t in (1, 17, 18, 24, 25, 30, 31, 42)], [21, 21, 19, 19, 18, 18, 17, 17])

    def test_sector_offsets_match_the_layout(self):
        image = bytearray(174848)
        for track, number in ((1, 0), (17, 20), (18, 0), (25, 3), (31, 16), (35, 16)):
            image[offset(track, number)] = 0xA5
            self.assertEqual(c64_disk.sector(bytes(image), track, number)[0], 0xA5)

    def test_sector_outside_the_disk(self):
        image = d64()
        for track, number in ((0, 0), (36, 0), (18, 19), (1, 21), (35, 17)):
            with self.assertRaises(ValueError):
                c64_disk.sector(image, track, number)
        with self.assertRaises(ValueError):
            c64_disk.sector(image[:-1], 1, 0)

    def test_a_40_track_disk_has_track_40(self):
        self.assertEqual(len(c64_disk.sector(d64(size=196608), 40, 16)), 256)
        with self.assertRaises(ValueError):
            c64_disk.sector(d64(size=174848), 40, 0)

    def test_wrong_files_are_refused_with_their_name(self):
        for name, data in (('short.d64', bytes(1000)), ('plus.d64', bytes(174849)), ('text.txt', b'x'), ('bad.g64', b'GCR-1542' + bytes(100))):
            path = self.put(name, data)
            with self.assertRaises(ValueError) as caught:
                c64_disk.read_input(path)
            self.assertIn(name, str(caught.exception))
        self.assertFalse(c64_disk.looks_like_d64(self.folder / 'short.d64'))
        self.assertFalse(c64_disk.looks_like_g64(self.folder / 'bad.g64'))
        self.assertFalse(c64_disk.looks_like_d64(self.folder / 'missing.d64'))

    def test_too_large_is_refused_unread(self):
        path = self.put('big.d64', bytes(c64_disk.MAX_D64 + 1))
        with self.assertRaises(ValueError):
            c64_disk.read_input(path)
        path = self.put('big.g64', b'GCR-1541' + bytes(c64_disk.MAX_G64))
        with self.assertRaises(ValueError):
            c64_disk.read_input(path)

    def test_looks_like(self):
        self.assertTrue(c64_disk.looks_like_d64(self.put('a.d64', d64())))
        self.assertTrue(c64_disk.looks_like_g64(self.put('a.g64', g64(d64(GAME)))))
        self.assertFalse(c64_disk.looks_like_d64(self.folder / 'a.g64'))


class Directory(Workspace):
    def entries(self, entries, suffix='.d64'):
        return c64_disk.directory(d64(entries), suffix).entries

    def test_entries_and_types(self):
        listing = c64_disk.directory(d64(((PRG, b'ONE', 5), (SEQ, b'TWO', 6), (DEL, b'THREE', 0), (USR, b'FOUR', 1), (0x84, b'FIVE', 2),
                                          (PRG & 0x7F, b'SIX', 9), (0, b'GONE', 4), (0x87, b'BAD', 1))), '.d64')
        self.assertEqual([(e.type, e.closed, e.raw, e.blocks) for e in listing.entries],
                         [('PRG', True, b'ONE', 5), ('SEQ', True, b'TWO', 6), ('DEL', True, b'THREE', 0), ('USR', True, b'FOUR', 1),
                          ('REL', True, b'FIVE', 2), ('PRG', False, b'SIX', 9)])

    def test_name_padding_is_removed_and_inner_a0_kept(self):
        listing = c64_disk.directory(d64(((PRG, b'A\xa0B', 1),), title=b'MY \xa0 DISK'), '.d64')
        self.assertEqual(listing.entries[0].raw, b'A\xa0B')
        self.assertEqual(listing.name, 'MY ? DISK')

    def test_more_than_eight_entries_follow_the_chain(self):
        many = tuple((PRG, f'F{n:02}'.encode(), 1) for n in range(20))
        self.assertEqual([e.raw for e in self.entries(many)], [f'F{n:02}'.encode() for n in range(20)])

    def test_looping_chain_stops(self):
        image = d64(((PRG, b'ONE', 1),) * 9, loop=True)
        listing = c64_disk.directory(image, '.d64')
        self.assertEqual(len(listing.entries), 9 + 0)      # two sectors read once each: 8 + 1, never again
        self.assertEqual(c64_disk.start_program(listing).command, 'load"one",8,1')

    def test_chain_leaving_track_18_stops(self):
        image = bytearray(d64(((PRG, b'ONE', 1),)))
        base = offset(18, 1)
        image[base:base + 2] = bytes((17, 0))
        self.assertEqual(len(c64_disk.directory(bytes(image), '.d64').entries), 1)
        image[base:base + 2] = bytes((18, 99))
        self.assertEqual(len(c64_disk.directory(bytes(image), '.d64').entries), 1)

    def test_a_chain_is_at_most_18_sectors(self):
        image = bytearray(d64())
        for sector_number in range(1, 19):
            base = offset(18, sector_number)
            image[base:base + 2] = bytes((18, sector_number % 18 + 1))
            image[base + 2] = PRG
            image[base + 5:base + 8] = b'ABC'
        self.assertEqual(len(c64_disk.directory(bytes(image), '.d64').entries), 18)

    def test_damaged_directory_never_raises(self):
        for image in (bytes(174848), b'', b'\xff' * 174848, b'\x12' * 10, bytes(range(256)) * 683):
            listing = c64_disk.directory(image, '.d64')
            self.assertIsInstance(listing.entries, tuple)
            self.assertTrue(c64_disk.start_program(listing).command)
        self.assertEqual(c64_disk.directory(b'junk' * 100, '.g64').entries, ())
        with self.assertRaises(ValueError):
            c64_disk.directory(d64(), '.zip')


class StartProgram(Workspace):
    def start(self, entries):
        return c64_disk.start_program(c64_disk.directory(d64(entries), '.d64'))

    def test_del_separators_come_first(self):
        start = self.start(((DEL, b'-' * 16, 0), (DEL, b'*** CRACKED ***', 0), (PRG, b'GAME', 40), (PRG, b'OTHER', 3)))
        self.assertEqual(start.command, 'load"game",8,1')
        self.assertEqual(start.program, 'GAME')

    def test_the_first_program_not_the_biggest_or_a_wildcard(self):
        self.assertEqual(self.start(((PRG, b'MENU', 1), (PRG, b'GAME', 90))).command, 'load"menu",8,1')

    def test_unclosed_and_other_types_are_skipped(self):
        start = self.start(((SEQ, b'DATA', 1), (PRG & 0x7F, b'SPLAT', 1), (USR, b'USER', 1), (PRG, b'REAL', 1)))
        self.assertEqual(start.command, 'load"real",8,1')

    def test_typed_characters(self):
        name = b"A" + b"b" + b" 1+-!#$%&'().;<>@[]=/"
        self.assertEqual(c64_disk.typed_name(name), "a?" + " 1+-!#$%&'().;<>@[]=/")
        self.assertEqual(c64_disk.typed_name(b'A,B:C"D*E?F'), 'a?b?c?d?e?f')
        self.assertEqual(c64_disk.typed_name(b'\xc1\x5c\x5e\x5f\x7c'), '?????')
        self.assertEqual(self.start(((PRG, b'MR.X,2', 1),)).command, 'load"mr.x?2",8,1')

    def test_a_name_with_no_typeable_character_is_skipped(self):
        start = self.start(((PRG, b'\xc1\xc2', 1), (PRG, b'\xa0', 1), (PRG, b'OK', 1)))
        self.assertEqual(start.command, 'load"ok",8,1')
        self.assertEqual(self.start(((PRG, b'\xc1\xc2', 1),)).command, 'load"*",8,1')

    def test_ambiguous_pattern_is_skipped_for_the_next_program(self):
        start = self.start(((SEQ, b'GAME', 1), (PRG, b'GAME', 1), (PRG, b'LOADER', 1)))
        self.assertEqual(start.command, 'load"loader",8,1')
        self.assertIn('GAME', start.reason)
        self.assertIn('earlier', start.reason)

    def test_wildcard_in_the_pattern_matches_an_earlier_entry(self):
        start = self.start(((DEL, b'AXB', 0), (PRG, b'A,B', 1), (PRG, b'ZED', 1)))
        self.assertEqual(c64_disk.typed_name(b'A,B'), 'a?b')
        self.assertEqual(start.command, 'load"zed",8,1')

    def test_a_longer_or_shorter_name_does_not_match(self):
        self.assertEqual(self.start(((DEL, b'GAMES', 0), (PRG, b'GAME', 1))).command, 'load"game",8,1')
        self.assertEqual(self.start(((DEL, b'GAME', 0), (PRG, b'GAMES', 1))).command, 'load"games",8,1')

    def test_an_unclosed_earlier_entry_still_matches(self):
        self.assertEqual(self.start(((PRG & 0x7F, b'GAME', 1), (PRG, b'GAME', 1), (PRG, b'B', 1))).command, 'load"b",8,1')

    def test_a_scratched_entry_does_not_count(self):
        self.assertEqual(self.start(((0, b'GAME', 1), (PRG, b'GAME', 1))).command, 'load"game",8,1')

    def test_a_later_entry_never_makes_a_name_ambiguous(self):
        self.assertEqual(self.start(((PRG, b'GAME', 1), (SEQ, b'GAME', 1))).command, 'load"game",8,1')

    def test_every_program_ambiguous_falls_back_on_the_wildcard(self):
        start = self.start(((DEL, b'AB', 0), (PRG, b'AB', 1), (PRG, b'A,', 1)))
        self.assertEqual(start.command, 'load"*",8,1')
        self.assertEqual(start.program, '')
        self.assertIn('earlier', start.reason)

    def test_no_program_at_all(self):
        for entries in ((), ((SEQ, b'DATA', 1), (DEL, b'--', 0)), ((PRG & 0x7F, b'SPLAT', 1),)):
            start = self.start(entries)
            self.assertEqual(start.command, 'load"*",8,1')
            self.assertIn('no closed PRG', start.reason)

    def test_the_whole_command(self):
        self.assertEqual(self.start(((PRG, b'GAME', 1),)).command, 'load"game",8,1')


class GcrTracks(Workspace):
    def image(self):
        return d64(((DEL, b'-' * 16, 0), (PRG, b'LOADER', 3), (PRG, b'GAME', 40)) + ((SEQ, b'DATA', 1),) * 9, title=b'GCR DISK',
                   marker=0x33)

    def test_every_sector_of_a_track_in_any_rotation(self):
        plain = self.image()
        for cut in (0, 1, 3, 2896 + 192 + 1003, 2896 * 4 + 10, 2896 * 18 + 2500, 7692 * 8 - 5):
            track = c64_disk.g64_track(g64(plain, cut=cut), 18)
            self.assertEqual(sorted(track), list(range(19)), cut)
            for number, data in track.items():
                self.assertEqual(data, plain[offset(18, number):offset(18, number) + 256], (cut, number))

    def test_a_sector_wrapping_the_end_of_the_track(self):
        plain = self.image()
        image = g64(plain, cut=2896 + 192 + 1003)       # the data block of sector 1 starts before the cut and ends after it
        self.assertEqual(c64_disk.g64_sector(image, 18, 1), plain[offset(18, 1):offset(18, 1) + 256])
        image = g64(plain, cut=2896 * 18 + 2000)         # the last sector's header is before the cut and its data wraps
        self.assertEqual(c64_disk.g64_sector(image, 18, 18), plain[offset(18, 18):offset(18, 18) + 256])

    def test_g64_directory_equals_the_d64_one(self):
        plain = self.image()
        wanted = c64_disk.directory(plain, '.d64')
        for cut in (0, 4088 + 1, 2896 * 4 + 10, 12345):
            found = c64_disk.directory(g64(plain, cut=cut), '.g64')
            self.assertEqual(found, wanted, cut)
            self.assertEqual(c64_disk.start_program(found), c64_disk.start_program(wanted))
        self.assertEqual(wanted.name, 'GCR DISK')
        self.assertEqual(len(wanted.entries), 12)

    def test_a_bad_checksum_gives_none(self):
        plain = self.image()
        image = g64(plain, flip_data_of=1)
        self.assertIsNone(c64_disk.g64_sector(image, 18, 1))
        self.assertIsNotNone(c64_disk.g64_sector(image, 18, 0))
        self.assertEqual(c64_disk.directory(image, '.g64').entries, ())         # the chain starts at the damaged sector

    def test_a_track_that_is_not_there(self):
        image = g64(self.image())
        for track in (1, 17, 19, 99, 0):
            self.assertIsNone(c64_disk.g64_sector(image, track, 0))
        self.assertIsNone(c64_disk.g64_sector(image, 18, 19))

    def test_other_tracks_decode_with_their_own_sector_count(self):
        plain = self.image()
        image = g64(plain, tracks=(1, 18, 31), cut=99)
        self.assertEqual(sorted(c64_disk.g64_track(image, 1)), list(range(21)))
        self.assertEqual(sorted(c64_disk.g64_track(image, 31)), list(range(17)))

    def test_read_input_of_a_g64(self):
        plain = self.image()
        read = c64_disk.read_input(self.put('Game.g64', g64(plain, cut=777)))
        self.assertEqual(read.disks[0].format, 'g64')
        self.assertEqual(read.start.command, 'load"loader",8,1')
        self.assertEqual(read.sha256, hashlib.sha256((self.folder / 'Game.g64').read_bytes()).hexdigest())
        self.assertEqual(read.metadata()['format'], 'c64-disk')


class Identity(Workspace):
    def disks(self):
        return [d64(GAME, title=name, marker=n) for n, name in enumerate((b'ONE', b'TWO', b'THREE'), 1)]

    def digests(self, images):
        return [hashlib.sha256(image).hexdigest() for image in images]

    def zipped(self, name, members):
        path = self.folder / name
        with zipfile.ZipFile(path, 'w') as bundle:
            for member, data in members:
                bundle.writestr(member, data)
        return path

    def test_a_single_image_is_its_sha256(self):
        image = d64(GAME)
        read = c64_disk.read_input(self.put('Game.d64', image))
        self.assertEqual(read.sha256, hashlib.sha256(image).hexdigest())
        self.assertEqual(read.game_key, read.sha256)
        self.assertEqual(read.title, 'Game')
        self.assertEqual(read.metadata()['format'], 'c64-disk')

    def test_a_zip_and_a_playlist_give_one_identity(self):
        one, two, three = self.disks()
        wanted = hashlib.sha256(('c64-disk-set-v1\0' + '\0'.join(self.digests([one, two, three]))).encode('ascii')).hexdigest()
        self.assertEqual(c64_disk.disk_set_identity(self.digests([one, two, three])), wanted)
        archive = c64_disk.read_input(self.zipped('Game.zip', [('Disk 10.d64', three), ('Disk 2.d64', two), ('Disk 1.d64', one)]))
        for n in range(3):
            self.put(f'part{n}.d64', (one, two, three)[n], self.folder / 'm')
        playlist = self.text('Game.m3u', '#EXTM3U\nm/part0.d64\n\nm/part1.d64\nm/part2.d64\n')
        listed = c64_disk.read_input(playlist)
        self.assertEqual({archive.sha256, listed.sha256}, {wanted})
        self.assertNotEqual(archive.sha256, hashlib.sha256((self.folder / 'Game.zip').read_bytes()).hexdigest())
        self.assertEqual([d.sha256 for d in archive.disks], self.digests([one, two, three]))      # natural order: 2 before 10
        self.assertEqual(archive.metadata()['format'], 'c64-zip')
        self.assertEqual(listed.metadata()['format'], 'c64-set')
        self.assertEqual(archive.title, 'Game')

    def test_one_disk_in_a_zip_or_a_playlist_is_the_single_image(self):
        image = d64(GAME)
        self.assertEqual(c64_disk.read_input(self.zipped('A.zip', [('x.d64', image)])).sha256, hashlib.sha256(image).hexdigest())
        self.put('a.d64', image)
        self.assertEqual(c64_disk.read_input(self.text('a.m3u', 'a.d64\n')).sha256, hashlib.sha256(image).hexdigest())

    def test_a_mix_of_d64_and_g64(self):
        plain = d64(GAME)
        mixed = [g64(plain), plain]
        self.put('x.g64', mixed[0])
        self.put('y.d64', mixed[1])
        read = c64_disk.read_input(self.text('mix.m3u', 'x.g64\ny.d64\n'))
        self.assertEqual([d.format for d in read.disks], ['g64', 'd64'])
        self.assertEqual(read.sha256, c64_disk.disk_set_identity(self.digests(mixed)))
        self.assertEqual(read.start.command, 'load"loader",8,1')

    def test_zip_with_anything_else_is_refused(self):
        image = d64(GAME)
        for name, members in (('other.zip', [('a.d64', image), ('readme.txt', b'x')]), ('nested.zip', [('dir/a.d64', image)]),
                              ('empty.zip', []), ('nine.zip', [(f'{n}.d64', d64(marker=n)) for n in range(9)]),
                              ('wrong.zip', [('a.d64', b'x' * 10)]), ('prg.zip', [('a.prg', image)])):
            path = self.zipped(name, members)
            if name != 'wrong.zip':
                self.assertIsNone(c64_disk.zip_members(path), name)
            with self.assertRaises(ValueError) as caught:
                c64_disk.read_input(path)
            self.assertIn(name, str(caught.exception))
        (self.folder / 'bad.zip').write_bytes(b'not a zip')
        self.assertIsNone(c64_disk.zip_members(self.folder / 'bad.zip'))

    def test_zip_members_natural_order(self):
        path = self.zipped('n.zip', [(f'Disk {n}.d64', d64(marker=n)) for n in (10, 2, 1, 3)])
        self.assertEqual(c64_disk.zip_members(path), ['Disk 1.d64', 'Disk 2.d64', 'Disk 3.d64', 'Disk 10.d64'])

    def test_a_zip_member_larger_than_a_disk_is_refused(self):
        path = self.zipped('big.zip', [('a.d64', bytes(c64_disk.MAX_D64 + 1))])
        with self.assertRaises(ValueError):
            c64_disk.read_input(path)

    def test_playlist_refusals(self):
        image = d64(GAME)
        for n in range(9):
            self.put(f'd{n}.d64', d64(marker=n))
        self.put('a.d64', image)
        self.put('readme.txt', b'x')
        for name, text in (('url.m3u', 'http://example.com/a.d64\n'), ('url2.m3u', 'a.d64\nftp://x/a.d64\n'), ('nul.m3u', 'a\x00.d64\n'),
                           ('dup.m3u', 'a.d64\na.d64\n'), ('none.m3u', '# nothing\n'), ('other.m3u', 'a.d64\nreadme.txt\n'),
                           ('nine.m3u', ''.join(f'd{n}.d64\n' for n in range(9))), ('gone.m3u', 'missing.d64\n')):
            with self.assertRaises(ValueError, msg=name) as caught:
                c64_disk.read_input(self.text(name, text))
            self.assertTrue(name in str(caught.exception) or 'missing.d64' in str(caught.exception))
        self.assertEqual(len(c64_disk.read_input(self.text('eight.m3u', ''.join(f'd{n}.d64\n' for n in range(8)))).disks), 8)
        big = self.folder / 'big.m3u'
        big.write_text('# ' + 'x' * disk_playlist.MAX_PLAYLIST_BYTES + '\na.d64\n')
        with self.assertRaises(ValueError):
            c64_disk.read_input(big)

    def test_disk_data_is_checked_again(self):
        one, two, _ = self.disks()
        self.put('a.d64', one)
        self.put('b.d64', two)
        playlist = self.text('s.m3u', 'a.d64\nb.d64\n')
        read = c64_disk.read_input(playlist)
        self.assertEqual(read.disk_data(), [one, two])
        self.put('b.d64', d64(GAME, marker=99))
        with self.assertRaises(ValueError) as caught:
            read.disk_data()
        self.assertIn('b.d64', str(caught.exception))
        archive = c64_disk.read_input(self.zipped('z.zip', [('1.d64', one), ('2.d64', two)]))
        self.assertEqual(archive.disk_data(), [one, two])
        self.zipped('z.zip', [('1.d64', one), ('2.d64', d64(marker=5))])
        with self.assertRaises(ValueError):
            archive.disk_data()
        single = c64_disk.read_input(self.put('only.d64', one))
        self.assertEqual(single.disk_data(), [one])

    def test_a_claim_keeps_the_games_identity(self):
        image = d64(GAME)
        path = self.put('rebuilt.d64', image)
        digest = hashlib.sha256(image).hexdigest()
        recovered.claim(path, recovered.Claim(digest, 'f' * 64))
        try:
            read = c64_disk.read_input(path)
            self.assertEqual(read.game_key, 'f' * 64)
            self.assertEqual(read.content_sha256, digest)
            self.assertEqual(read.disk_data(), [image])
        finally:
            recovered.forget(self.folder)


class StartFile(Workspace):
    def test_the_players_file_wins(self):
        path = self.put('Game.d64', d64(GAME))
        self.assertIsNone(c64_disk.player_start(path))
        self.text('Game.start.txt', '﻿LOAD"MYPROG",8,1\r\n')
        self.assertEqual(c64_disk.player_start(path), 'load"myprog",8,1')
        read = c64_disk.read_input(path)
        self.assertEqual(read.start.command, 'load"myprog",8,1')
        self.assertIn('start.txt', read.start.reason)
        self.assertEqual(read.metadata()['start']['command'], 'load"myprog",8,1')

    def test_the_extension_is_the_cpc_one(self):
        from retrorecomp import cpc_disk
        self.assertEqual(c64_disk.START_FILE, cpc_disk.START_FILE)

    def test_forms(self):
        path = self.put('Game.d64', d64(GAME))
        for text, wanted in (('load"X"', 'load"x",8,1'), ('LOAD "X",8', 'load"x",8,1'), ('X', 'load"x",8,1'), ('load"*",8,1', 'load"*",8,1'),
                             ('load"a b?",8,1', 'load"a b?",8,1')):
            self.text('Game.start.txt', text)
            self.assertEqual(c64_disk.player_start(path), wanted, text)

    def test_wrong_files_are_refused(self):
        path = self.put('Game.d64', d64(GAME))
        for text in ('load"A"\nload"B"', '', '   \n', 'load"' + 'A' * 17 + '"', 'a"b', 'x' * 201, 'load"é",8,1'):
            self.text('Game.start.txt', text)
            with self.assertRaises(ValueError, msg=text) as caught:
                c64_disk.player_start(path)
            self.assertIn('Game.start.txt', str(caught.exception))
        (self.folder / 'Game.start.txt').write_bytes(b'\xff\xfe')
        with self.assertRaises(ValueError):
            c64_disk.player_start(path)

    def test_a_set_takes_the_file_beside_the_playlist_first_then_disk_one(self):
        self.put('a.d64', d64(GAME, marker=1))
        self.put('b.d64', d64(GAME, marker=2))
        playlist = self.text('s.m3u', 'a.d64\nb.d64\n')
        self.assertEqual(c64_disk.read_input(playlist).start.command, 'load"loader",8,1')
        self.text('a.start.txt', 'load"first"')
        self.assertEqual(c64_disk.read_input(playlist).start.command, 'load"first",8,1')
        self.text('s.start.txt', 'load"beside"')
        self.assertEqual(c64_disk.read_input(playlist).start.command, 'load"beside",8,1')

    def test_a_zip_and_siblings(self):
        image = d64(GAME)
        archive = self.folder / 'Z.zip'
        with zipfile.ZipFile(archive, 'w') as bundle:
            bundle.writestr('a.d64', image)
        self.text('Z.start.txt', 'load"zed"')
        self.assertEqual(c64_disk.read_input(archive).start.command, 'load"zed",8,1')
        self.put('G Disk 1.d64', image)
        self.put('G Disk 2.d64', d64(marker=2))
        self.text('G Disk 1.start.txt', 'load"gee"')
        self.assertEqual(c64_disk.read_input(self.folder / 'G Disk 1.d64').start.command, 'load"gee",8,1')


class Paths(Workspace):
    def test_the_rule_applies_to_the_first_disk_of_a_set(self):
        self.put('a.d64', d64(((DEL, b'--', 0), (PRG, b'BOOT', 1))))
        self.put('b.d64', d64(((PRG, b'OTHER', 1),)))
        self.assertEqual(c64_disk.read_input(self.text('s.m3u', 'a.d64\nb.d64\n')).start.command, 'load"boot",8,1')

    def test_unknown_suffix_and_missing_file(self):
        for name, data in (('x.prg', b'da'), ('x.t64', b'data'), ('x', b'data')):
            with self.assertRaises(ValueError):
                c64_disk.read_input(self.put(name, data))
        with self.assertRaises(ValueError) as caught:
            c64_disk.read_input(self.folder / 'nothing.d64')
        self.assertIn('nothing.d64', str(caught.exception))

    def test_the_source_files_are_left_alone(self):
        path = self.put('Game.d64', d64(GAME))
        before = (path.read_bytes(), os.stat(path).st_mtime_ns)
        c64_disk.read_input(path)
        self.assertEqual((path.read_bytes(), os.stat(path).st_mtime_ns), before)
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()), ['Game.d64'])


def follow(image: bytes, name: bytes) -> bytes:
    """The bytes of a file of a D64, read as a 1541 does: from its directory entry along the sector chain."""
    for entry in c64_disk.directory(image, '.d64').entries:
        if entry.raw == name:
            break
    else:
        raise AssertionError(f'{name!r} is not in the directory')
    track, number = None, None
    for sector_number in c64_disk.DIRECTORY_SECTORS:
        data = c64_disk.sector(image, 18, sector_number)
        for slot in range(8):
            raw = data[slot * 32:slot * 32 + 32]
            if raw[2] == 0x82 and bytes(raw[5:21]).rstrip(b'\xa0') == name:
                track, number = raw[3], raw[4]
                break
        if track:
            break
    out = bytearray()
    for _ in range(700):
        data = c64_disk.sector(image, track, number)
        if data[0] == 0:
            out += data[2:data[1] + 1]
            return bytes(out)
        out += data[2:]
        track, number = data[0], data[1]
    raise AssertionError('a chain that never ends')


def t64(entries, capacity: int | None = None, tail: bytes = b'') -> bytes:
    """A T64: entries = ((name, start, end, data, type byte), ...), their data one after the other."""
    capacity = capacity or max(len(entries), 1)
    head = bytearray(b'C64S tape image file'.ljust(32, b'\0') + bytes((0, 1)) + capacity.to_bytes(2, 'little') + len(entries).to_bytes(2, 'little')
                     + bytes(2) + b'TAPE'.ljust(24, b' '))
    table = bytearray(32 * capacity)
    at = 0x40 + 32 * capacity
    body = bytearray()
    for index, (name, start, end, data, kind) in enumerate(entries):
        raw = bytearray(32)
        raw[0], raw[1] = kind, 0x82
        raw[2:4], raw[4:6] = start.to_bytes(2, 'little'), end.to_bytes(2, 'little')
        raw[8:12] = (at + len(body)).to_bytes(4, 'little')
        raw[16:32] = name.ljust(16, b' ')
        table[index * 32:index * 32 + 32] = raw
        body += data
    return bytes(head + table + body + tail)


BASIC_PROGRAM = bytes((1, 8)) + b'\x0b\x08\x0a\x00\x9e2061\x00\x00\x00' + bytes(range(256)) * 3


class Programs(Workspace):
    """A .prg or .t64 is put on a one-disk D64 built here; the file's own digest is the game's identity."""

    def test_a_basic_program_starts_like_a_disk_with_a_name(self):
        image, start = c64_disk.program_disk(BASIC_PROGRAM, '.prg', 'Bubble Bobble (1987)(Firebird)')
        self.assertEqual(len(image), 174848)
        self.assertEqual(follow(image, b'BUBBLE BOBBLE'), BASIC_PROGRAM)
        self.assertEqual((start.command, start.program), ('load"bubble bobble",8,1', 'BUBBLE BOBBLE'))
        self.assertEqual(c64_disk.directory(image, '.d64').name, 'BUBBLE BOBBLE')

    def test_the_disk_is_the_same_every_time(self):
        self.assertEqual(c64_disk.program_disk(BASIC_PROGRAM, '.prg', 'a')[0], c64_disk.program_disk(BASIC_PROGRAM, '.prg', 'a')[0])

    def test_the_bam_counts_the_free_sectors_of_every_track(self):
        image, _ = c64_disk.program_disk(BASIC_PROGRAM, '.prg', 'a')
        bam = c64_disk.sector(image, 18, 0)
        self.assertEqual(bam[:4], bytes((18, 1, 0x41, 0)))
        free = sum(bam[4 * track] for track in range(1, 36))
        used = -(-len(BASIC_PROGRAM) // 254) + 2                      # the program's blocks, the BAM and the directory
        self.assertEqual(free, 683 - used)
        for track in range(1, 36):
            mask = int.from_bytes(bam[4 * track + 1:4 * track + 4], 'little')
            self.assertEqual(bin(mask).count('1'), bam[4 * track], track)

    def test_machine_code_is_loaded_and_called_by_a_basic_boot_program(self):
        code = bytes((0x00, 0xC0)) + bytes((0x60,)) * 1000
        image, start = c64_disk.program_disk(code, '.prg', 'ml')
        self.assertEqual(start.command, 'load"retro-recomp run",8,1')
        self.assertIn('SYS 49152', start.reason)
        boot = follow(image, b'RETRO-RECOMP RUN')
        self.assertEqual(boot[:2], b'\x01\x08')
        end = boot.index(b'\0', 6)
        self.assertEqual(boot[4:6], (10).to_bytes(2, 'little'))
        self.assertEqual(boot[6:end], bytes((0x8B, 0x41, 0xB2, 0x30, 0xA7, 0x41, 0xB2, 0x31, 0x3A, 0x93, 0x22)) + b'ML' + b'",8,1')
        second = boot[end + 1:]
        self.assertEqual(second[2:4], (20).to_bytes(2, 'little'))
        self.assertEqual(second[4:second.index(b'\0', 4)], bytes((0x9E,)) + b'49152')
        # The links of the two lines point at the next line and at the program's two zero bytes.
        at = int.from_bytes(boot[2:4], 'little') - 0x0801 + 2
        self.assertEqual(boot[at - 1], 0)
        self.assertEqual(boot[at + 2:at + 4], (20).to_bytes(2, 'little'))
        self.assertEqual(int.from_bytes(second[:2], 'little') - 0x0801 + 2, len(boot) - 2)
        self.assertEqual(boot[-2:], b'\0\0')
        self.assertEqual(follow(image, b'ML'), code)

    def test_names_are_typeable_and_never_empty(self):
        self.assertEqual(c64_disk.program_name('Bubble_Bobble [v2] é'), b'BUBBLE BOBBLE [V2]'[:16])
        self.assertEqual(c64_disk.program_name('éé'), b'PROGRAM')
        self.assertEqual(len(c64_disk.program_name('x' * 40)), 16)

    def test_bad_programs_are_refused(self):
        for data, word in ((b'\x01\x08', 'bytes'), (b'\x60\x1a' + bytes(100), 'Atari ST'), (bytes((0xFF, 0xFF)) + bytes(10), '64 KiB'),
                           (bytes(65539), 'bytes')):
            with self.subTest(len(data)), self.assertRaisesRegex(ValueError, word):
                c64_disk.program_disk(data, '.prg', 'x')

    def test_a_t64_puts_every_program_on_the_disk_and_starts_the_first(self):
        first, second = bytes(range(200)), bytes(reverse for reverse in range(255, 0, -1)) * 2
        data = t64(((b'GAME', 0x0801, 0x0801 + len(first), first, 1), (b'LEVEL 2', 0x4000, 0x4000 + len(second), second, 1)))
        image, start = c64_disk.program_disk(data, '.t64', 'tape')
        self.assertEqual(follow(image, b'GAME'), (0x0801).to_bytes(2, 'little') + first)
        self.assertEqual(follow(image, b'LEVEL 2'), (0x4000).to_bytes(2, 'little') + second)
        self.assertEqual(start.command, 'load"game",8,1')
        self.assertIn('first of 2', start.reason)

    def test_a_t64_with_wrong_end_addresses_is_cut_at_the_next_file_or_the_end(self):
        first, second = bytes(range(100)), bytes(range(50))
        data = t64(((b'ONE', 0x0801, 0x0801, first, 1), (b'TWO', 0x0801, 0xFFFF, second, 1), (b'FREE', 0, 0, b'', 0)))
        image, _ = c64_disk.program_disk(data, '.t64', 'tape')
        self.assertEqual(follow(image, b'ONE'), b'\x01\x08' + first)           # an end below the start: up to the next file
        self.assertEqual(follow(image, b'TWO'), b'\x01\x08' + second)          # an end past the file: up to its end
        self.assertEqual([entry.name for entry in c64_disk.directory(image, '.d64').entries], ['ONE', 'TWO'])

    def test_a_t64_without_a_program_or_a_signature_is_refused(self):
        with self.assertRaisesRegex(ValueError, 'no program'):
            c64_disk.program_disk(t64(((b'X', 0, 0, b'', 0),)), '.t64', 't')
        with self.assertRaisesRegex(ValueError, 'signature'):
            c64_disk.program_disk(bytes(200), '.t64', 't')

    def test_programs_that_do_not_fit_one_disk_are_refused(self):
        entries = tuple((b'P%d' % n, 0x1000, 0x1000 + 60000, bytes(60000), 1) for n in range(4))
        with self.assertRaisesRegex(ValueError, 'do not fit'):
            c64_disk.program_disk(t64(entries), '.t64', 't')

    def test_read_input_gives_the_file_its_own_identity(self):
        path = self.put('Bubble Bobble.prg', BASIC_PROGRAM)
        read = c64_disk.read_input(path)
        self.assertEqual(read.sha256, hashlib.sha256(BASIC_PROGRAM).hexdigest())
        self.assertEqual(read.game_key, read.sha256)
        self.assertEqual(read.size, len(BASIC_PROGRAM))
        self.assertEqual(len(read.disks), 1)
        self.assertEqual((read.disks[0].format, read.disks[0].name), ('d64', 'Bubble Bobble.d64'))
        self.assertEqual(read.start.command, 'load"bubble bobble",8,1')
        self.assertEqual(read.metadata()['format'], 'c64-program')
        self.assertEqual(hashlib.sha256(read.disk_data()[0]).hexdigest(), read.disks[0].sha256)
        self.assertEqual(read.title, 'Bubble Bobble')

    def test_the_players_start_file_wins_and_a_changed_file_is_noticed(self):
        path = self.put('Game.prg', BASIC_PROGRAM)
        self.put('Game.start.txt', b'load"other",8,1\n')
        self.assertEqual(c64_disk.read_input(path).start.command, 'load"other",8,1')
        read = c64_disk.read_input(path)
        path.write_bytes(BASIC_PROGRAM + b'\0')
        with self.assertRaisesRegex(ValueError, 'changed'):
            read.disk_data()

    def test_looks_like_program(self):
        self.assertTrue(c64_disk.looks_like_program(self.put('a.prg', BASIC_PROGRAM)))
        self.assertTrue(c64_disk.looks_like_program(self.put('a.t64', t64(((b'A', 0x0801, 0x0900, bytes(255), 1),)))))
        self.assertFalse(c64_disk.looks_like_program(self.put('st.prg', b'\x60\x1a' + bytes(100))))
        self.assertFalse(c64_disk.looks_like_program(self.put('x.d64', BASIC_PROGRAM)))
        self.assertFalse(c64_disk.looks_like_program(self.folder / 'missing.prg'))

    def test_a_rebuilt_disk_of_a_program_keeps_the_programs_identity_by_a_claim(self):
        path = self.put('Game.prg', BASIC_PROGRAM)
        read = c64_disk.read_input(path)
        rebuilt = self.put('Game rebuilt.d64', read.disk_data()[0])
        digest = hashlib.sha256(rebuilt.read_bytes()).hexdigest()
        self.assertNotEqual(c64_disk.read_input(rebuilt).sha256, read.sha256)
        recovered.claim(rebuilt, recovered.Claim(digest, read.sha256))
        self.addCleanup(recovered.forget, self.folder)
        self.assertEqual(c64_disk.read_input(rebuilt).sha256, read.sha256)
        self.assertEqual(c64_disk.read_input(rebuilt).start.command, read.start.command)


class Standard(Workspace):
    def test_a_name_that_says_american_or_japanese_is_ntsc_and_every_other_is_pal(self):
        for name in ('Game (USA).d64', 'Game (U).prg', 'Game NTSC.t64', 'Game (Japan).d64', 'game (usa).g64'):
            with self.subTest(name):
                self.assertEqual(c64_disk.video_standard(name)[0], 'ntsc')
        for name in ('Game.d64', 'Game (Europe).d64', 'Game (PAL).prg', 'Bruce Lee (1984)(Datasoft).d64'):
            with self.subTest(name):
                self.assertEqual(c64_disk.video_standard(name), ('pal', 'the default for a Commodore 64 disk'))


if __name__ == '__main__':
    unittest.main()
