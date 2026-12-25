"""Amiga CD32 discs, on authored discs: no game byte and no byte of Commodore's trademark file is in this repository.

An authored disc holds an ISO 9660 volume descriptor with the mastering tool's options, and a sentence of ours that names the owner and the
year in place of the trademark file. It is written as an ISO, as CUE sheets (one BIN or one per track) and as an uncompressed CHD.
"""
from __future__ import annotations

import hashlib
import shutil
import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from retrorecomp import amiga_cd32, amiga_cd32_disc, amiga_cd32_rom, psx_disc
from retrorecomp.core import ConversionError
from retrorecomp.systems import ConsoleMismatchError, UnsupportedConsoleError, profile_for_path
from retrorecomp.systems.amiga_cd32 import AMIGA_CD32
from retrorecomp.systems.amiga_cdtv import AMIGA_CDTV
from retrorecomp.systems.registry import in_development

SECTOR, FRAME = 2352, 2448
DATA_SECTORS, AUDIO_SECTORS = 40, 12
NOTICE = b'Authored notice standing for the one of 1993 by Commodore, for a test.'


def options(sector: int = 21, size: int = 2048) -> bytes:
    return b'\0' + b'FS\0\0' + b'TM' + struct.pack('>HII', 20, size, sector) + bytes(12)


def root_directory(names) -> bytes:
    """An ISO 9660 directory of files that hold nothing: the places of the names only."""
    records = b''
    for name in (b'\0', b'\1', *names):
        size = 33 + len(name) + (len(name) + 1) % 2
        records += (bytes([size]) + bytes(31) + bytes([len(name)]) + name).ljust(size, b'\0')
    return records.ljust(2048, b'\0')


def user_sectors(system: bytes = b'CDTV', notice: bytes = NOTICE, use: bytes | None = None, root=(b'GAME.;1',)) -> list[bytes]:
    sectors = [bytes([n]) * 2048 for n in range(DATA_SECTORS)]
    pvd = bytearray(2048)
    pvd[0], pvd[1:6], pvd[6] = 1, b'CD001', 1
    pvd[8:40] = system.ljust(32)
    pvd[40:72] = b'AuthoredDisc'.ljust(32, b'\0')
    pvd[156:190] = b'\x22\0' + struct.pack('<I', 19) + struct.pack('>I', 19) + struct.pack('<I', 2048) + struct.pack('>I', 2048) + bytes(16)
    pvd[318:446] = b'Nobody'.ljust(128)
    use = options() if use is None else use
    pvd[883:883 + len(use)] = use
    sectors[16] = bytes(pvd)
    sectors[19] = root_directory(root)
    sectors[21] = notice.ljust(2048, b'\0')
    return sectors


def raw_sector(lba: int, user: bytes) -> bytes:
    minutes, rest = divmod(lba + 150, 75 * 60)
    seconds, frames = divmod(rest, 75)
    bcd = lambda v: (v // 10) << 4 | v % 10
    return psx_disc.SYNC + bytes([bcd(minutes), bcd(seconds), bcd(frames), 1]) + user + bytes(288)


AUDIO = bytes(range(1, 253)) * (SECTOR * AUDIO_SECTORS // 252)


def chd_bytes(tracks: list[tuple[str, list[bytes]]]) -> bytes:
    """An uncompressed version 5 CHD of these tracks (each a type and its frames' bytes), one hunk per eight frames."""
    data, records = b'', []
    for number, (kind, frames) in enumerate(tracks, 1):
        records.append(f'TRACK:{number} TYPE:{kind} SUBTYPE:NONE FRAMES:{len(frames)} PREGAP:0 PGTYPE:{kind} PGSUB:NONE POSTGAP:0\0'.encode())
        padded = frames + [b''] * (-len(frames) % 4)
        data += b''.join(frame.ljust(FRAME, b'\0') for frame in padded)
    hunk = FRAME * 8
    logical = len(data)
    data = data.ljust(-(-logical // hunk) * hunk, b'\0')
    map_offset = 124
    entries = len(data) // hunk
    first = -(-(map_offset + entries * 4) // hunk)
    meta_offset = first * hunk + len(data)
    header = (b'MComprHD' + struct.pack('>II', 124, 5) + bytes(16) + struct.pack('>QQQ', logical, map_offset, meta_offset)
              + struct.pack('>II', hunk, FRAME) + bytes(60))
    assert len(header) == 124
    table = b''.join(struct.pack('>I', first + n) for n in range(entries))
    meta, at = b'', meta_offset
    for index, record in enumerate(records):
        following = at + 16 + len(record) if index + 1 < len(records) else 0
        meta += struct.pack('>4sIQ', b'CHT2', 1 << 24 | len(record), following) + record
        at = following
    return (header + table).ljust(first * hunk, b'\0') + data + meta


class DiscCase(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix='cd32-disc-'))
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)

    def iso(self, name: str = 'disc', **fields) -> Path:
        path = self.folder / f'{name}.iso'
        path.write_bytes(b''.join(user_sectors(**fields)))
        return path

    def cue(self, name: str, split: bool, **fields) -> Path:
        data = b''.join(raw_sector(n, s) for n, s in enumerate(user_sectors(**fields)))
        path = self.folder / f'{name}.cue'
        if split:
            (self.folder / f'{name} 1.bin').write_bytes(data)
            (self.folder / f'{name} 2.bin').write_bytes(AUDIO)
            path.write_text(f'FILE "{name} 1.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n'
                            f'FILE "{name} 2.bin" BINARY\n  TRACK 02 AUDIO\n    INDEX 01 00:00:00\n', encoding='ascii')
        else:
            (self.folder / f'{name}.bin').write_bytes(data + AUDIO)
            path.write_text(f'FILE "{name}.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n'
                            f'  TRACK 02 AUDIO\n    INDEX 01 00:00:{DATA_SECTORS:02d}\n', encoding='ascii')
        return path

    def chd(self, name: str, raw: bool, audio: bool) -> Path:
        users = user_sectors()
        tracks = [('MODE1_RAW', [raw_sector(n, s) for n, s in enumerate(users)]) if raw else ('MODE1', users)]
        if audio:
            swapped = bytearray(AUDIO)
            swapped[0::2], swapped[1::2] = AUDIO[1::2], AUDIO[0::2]       # a CHD keeps CD audio big-endian
            tracks.append(('AUDIO', [bytes(swapped[n * SECTOR:(n + 1) * SECTOR]) for n in range(AUDIO_SECTORS)]))
        path = self.folder / f'{name}.chd'
        path.write_bytes(chd_bytes(tracks))
        return path


class ContainerTests(DiscCase):
    def test_every_container_is_recognised(self):
        paths = [self.iso(), self.cue('one', False), self.cue('two', True), self.chd('raw', True, True), self.chd('plain', False, False)]
        for path in (*paths, self.folder / 'two 1.bin'):
            with self.subTest(path.name):
                self.assertIs(amiga_cd32.recognise(path), True)
                self.assertEqual(amiga_cd32_disc.describe(path).title, 'AuthoredDisc')
                self.assertEqual(amiga_cd32.read_input(path).title, path.stem)      # the player's file names the game, not the mastering tool

    def test_a_zip_is_refused_with_what_to_do(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'Game.zip'
            path.write_bytes(b'PK\x05\x06' + bytes(18))
            with self.assertRaisesRegex(ConversionError, 'unpack it first'):
                amiga_cd32.read_input(path, 'cd32')

    def test_a_raw_chd_is_the_same_game_as_its_cue_and_bin(self):
        digests = {amiga_cd32.read_input(path).sha256 for path in (self.cue('one', False), self.cue('two', True), self.chd('raw', True, True))}
        self.assertEqual(len(digests), 1)

    def test_a_chd_of_plain_sectors_is_the_same_game_as_its_iso(self):
        path = self.chd('plain', False, False)
        self.assertEqual(amiga_cd32.read_input(path).sha256, amiga_cd32.read_input(self.iso()).sha256)
        disc = amiga_cd32_disc.open_disc(path)
        self.addCleanup(disc.close)
        self.assertEqual([disc.user(n) for n in range(DATA_SECTORS)], user_sectors())

    def test_the_input_counts_its_files_and_tracks(self):
        path = self.cue('two', True)
        game = amiga_cd32.read_input(path)
        self.assertEqual(game.size, (DATA_SECTORS + AUDIO_SECTORS) * SECTOR + path.stat().st_size)
        self.assertEqual((game.metadata()['tracks'], game.metadata()['audio_tracks'], game.metadata()['publisher']), (2, 1, 'Nobody'))


class RecognitionTests(DiscCase):
    def test_the_older_trademark_file_is_taken_and_the_doubt_kept(self):
        # Alien Breed 3D and Cannon Fodder, CD32 games, hold the CDTV's file: longer than a sector, of 1990.
        old = NOTICE.replace(b'1993', b'1990')
        path = self.iso('old', notice=old, use=options(size=3000))
        self.assertIs(amiga_cd32.recognise(path), True)
        self.assertEqual(amiga_cd32.read_input(path).metadata()['trademark'], 'cdtv')
        self.assertEqual(amiga_cd32.read_input(self.iso()).metadata()['trademark'], 'cd32')

    def test_a_trademark_file_whose_size_was_not_written_is_read_at_its_place(self):
        # Jim Power and Metro Siege: the file is there, the option gives its sector and a size of 0. The console starts them.
        path = self.iso('unsized', use=options(size=0))
        self.assertIs(amiga_cd32.recognise(path), True)
        self.assertEqual(amiga_cd32.read_input(path).metadata()['trademark'], 'cd32')

    def test_a_commodore_label_without_a_trademark_file_is_refused_with_its_reason(self):
        cases = {'somebody else': dict(notice=b'A notice of nobody, 1993'), 'no option': dict(use=b''),
                 'no size, no file': dict(notice=b'', use=options(size=0)), 'no place': dict(use=options(sector=0)),
                 'huge file': dict(use=options(size=1 << 30)),
                 'outside the disc': dict(use=options(sector=5000)), 'cut options': dict(use=b'\0TM\0\x14')}
        for name, fields in cases.items():
            with self.subTest(name):
                path = self.iso(name, **fields)
                self.assertIn('trademark', amiga_cd32.recognise(path))
                with self.assertRaises(ConversionError):
                    amiga_cd32.read_input(path)

    def test_a_cdtv_title_is_told_by_the_file_at_its_root(self):
        path = self.iso('cdtv', root=(b'C', b'CDTV.TM;1', b'S'))
        self.assertIsNone(amiga_cd32.recognise(path))
        self.assertIs(amiga_cd32.recognise(path, selected='cd32'), True)            # a CD32 plays it too, when the player asks
        self.assertIs(amiga_cd32.recognise(path, 'cdtv'), True)
        game = amiga_cd32.read_input(path, 'cdtv').metadata()
        self.assertEqual((game['system'], game['made_for'], game['trademark']), ('cdtv', 'cdtv', 'cd32'))
        self.assertIsNone(amiga_cd32.recognise(self.iso(), 'cdtv', 'cdtv'))        # a CDTV cannot run a CD32 game

    def test_a_cdtv_title_without_the_file_goes_to_the_cdtv_a_player_chose(self):
        # One of 26 CDTV titles seen has no CDTV.TM. Its older trademark file is a CD32 game's too (Cannon Fodder): only the player can tell.
        path = self.iso('doubt', notice=NOTICE.replace(b'1993', b'1990'))
        self.assertIs(profile_for_path(path), AMIGA_CD32)
        self.assertIs(profile_for_path(path, 'cdtv'), AMIGA_CDTV)
        self.assertIs(profile_for_path(path, 'cd32'), AMIGA_CD32)
        with self.assertRaisesRegex(ConsoleMismatchError, 'Detected Amiga CD32'):
            profile_for_path(self.iso('new'), 'cdtv')                   # the 1993 file is the CD32's own
        cdtv = self.iso('cdtv', root=(b'CDTV.TM;1',))
        self.assertEqual([profile_for_path(cdtv, system) for system in (None, 'cdtv', 'cd32')], [AMIGA_CDTV, AMIGA_CDTV, AMIGA_CD32])

    def test_the_other_name_of_the_system_needs_the_trademark_file(self):
        # The Case of the Cautious Condor and Mud Puddle, CDTV titles.
        path = self.iso('named', system=b'COMMODORE_AMIGA', root=(b'cdtv.tm',))
        self.assertIs(amiga_cd32.recognise(path, 'cdtv'), True)
        self.assertIsNone(amiga_cd32.recognise(self.iso('amiga', system=b'COMMODORE_AMIGA', use=b'', root=(b'CDTV.TM',)), 'cdtv'))

    def test_another_machines_disc_is_left_alone(self):
        self.assertIsNone(amiga_cd32.recognise(self.iso('psx', system=b'PLAYSTATION')))
        (self.folder / 'zero.iso').write_bytes(bytes(2048 * 30))
        (self.folder / 'card.bin').write_bytes(bytes(1000))
        (self.folder / 'bad.chd').write_bytes(b'MComprHD' + bytes(200))
        for name in ('zero.iso', 'card.bin', 'bad.chd', 'absent.iso', 'game.adf'):
            with self.subTest(name):
                self.assertIsNone(amiga_cd32.recognise(self.folder / name))


class ProfileTests(DiscCase):
    def test_the_machine_is_experimental_and_asks_for_the_consoles_roms(self):
        self.assertFalse(in_development(AMIGA_CD32))
        self.assertEqual((AMIGA_CD32.status, AMIGA_CD32.available()), ('experimental', True))
        self.assertIs(AMIGA_CD32.identify_path(self.iso(), '.iso', None), AMIGA_CD32)
        with self.assertRaisesRegex(ConversionError, 'Kickstart 3.1'):
            AMIGA_CD32.convert(self.iso(), cd32_roms=self.folder, output=self.folder / 'out')

    def test_the_identity_of_a_request_follows_the_roms(self):
        roms = {hashlib.sha1(data).hexdigest(): role for data, role in ((b'k' * amiga_cd32_rom.SIZE, 'kickstart'), (b'e' * amiga_cd32_rom.SIZE, 'extended'))}
        place = self.folder / 'roms'
        place.mkdir()
        (place / 'one.rom').write_bytes(b'k' * amiga_cd32_rom.SIZE + b'e' * amiga_cd32_rom.SIZE)
        with mock.patch.dict(amiga_cd32_rom.KNOWN, roms, clear=True), mock.patch.object(amiga_cd32_rom.amiga_kickstart, 'normalise', lambda data, key: (data, None)):
            found = amiga_cd32_rom.machine_identity(place, 'cd32')
            self.assertEqual({(system, role) for system, role, _ in amiga_cd32_rom.identify((place / 'one.rom').read_bytes())}, {('cd32', 'kickstart'), ('cd32', 'extended')})
        settings = {'cd32_roms': str(place)}
        AMIGA_CD32.request_identity(None, dict(settings), settings)
        self.assertEqual(set(settings), {'machine_identity'})
        self.assertNotEqual(settings['machine_identity'], found)

    def test_no_other_machine_takes_its_discs_once_it_is_offered(self):
        with mock.patch.object(type(AMIGA_CD32), 'available', lambda self: True):
            for path in (self.iso(), self.cue('one', False), self.chd('raw', True, True), self.chd('plain', False, False)):
                with self.subTest(path.name):
                    self.assertIs(profile_for_path(path), AMIGA_CD32)
            with self.assertRaisesRegex(UnsupportedConsoleError, 'trademark'):
                profile_for_path(self.iso('cdtv', use=b''))


if __name__ == '__main__':
    unittest.main()
