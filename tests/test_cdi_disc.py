"""The Philips CD-i's disc and player ROM readers on discs and ROMs the test builds itself (no commercial disc, no player ROM, no
engine, no compiler).

The same authored disc is built as a CUE sheet with its BIN file and as a CHD (version 5, uncompressed): both must give the same label,
the same files and the same identity. The player ROMs are authored blobs whose hashes are put in the table for the test.
"""
from __future__ import annotations

import hashlib
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from retrorecomp import cdi, cdi_conversion, cdi_disc, cdi_rom, core, firmware_search  # noqa: E402
from retrorecomp.systems import UnsupportedConsoleError, get_profile, profile_for_path, registry  # noqa: E402

FRAME, SECTOR, SYNC = 2448, 2352, b'\x00' + b'\xff' * 10 + b'\x00'
LABEL, PATH_TABLE, ROOT, FOLDER, GAME = 16, 18, 19, 21, 22
SECTORS = 24


def be32(value: int) -> bytes:
    return value.to_bytes(4, 'big')


def label(standard: bytes = b'CD-I ', system: bytes = b'CD-RTOS') -> bytes:
    data = bytearray(2048)
    data[0], data[1:6], data[6] = 1, standard, 1
    data[8:40] = system.ljust(32)
    data[40:72] = b'Authored disc'.ljust(32)
    data[148:152] = be32(PATH_TABLE)
    data[318:446] = b'Retro-Recomp tests'.ljust(128)
    data[574:702] = b'CMDS/cdi_game'.ljust(128)
    data[813:829] = b'2026120212000000'
    return bytes(data)


def record(name: bytes, start: int, size: int, folder: bool = False) -> bytes:
    """A directory record: the ISO 9660 fields with their big-endian halves, then the CD-i's own (owner, attributes, file number)."""
    body = bytearray(33)
    body[6:10], body[14:18], body[32] = be32(start), be32(size), len(name)
    body += name + (b'' if len(name) % 2 else b'\0')
    body += bytes(4) + (b'\x80\x00' if folder else b'\x05\x55') + bytes(4)
    body[0] = len(body)
    return bytes(body)


def directory(start: int, size: int, *records: bytes) -> list[bytes]:
    """The sectors of a directory; a record never crosses a sector."""
    sectors, current = [], record(b'\0', start, size, True) + record(b'\1', start, size, True)
    for item in records:
        if len(current) + len(item) > 2048:
            sectors.append(current.ljust(2048, b'\0'))
            current = b''
        current += item
    return sectors + [current.ljust(2048, b'\0')]


def user_sectors(sector16: bytes) -> list[bytes]:
    data = [bytes(2048) for _ in range(SECTORS)]
    data[LABEL] = sector16
    data[PATH_TABLE] = (b'\x01\x00' + be32(ROOT) + b'\x00\x01\x00\x00').ljust(2048, b'\0')
    # Enough files for the root to need two sectors.
    files = [record(b'file%02d.rtf' % n, GAME, 2048) for n in range(40)]
    root = directory(ROOT, 4096, record(b'CMDS', FOLDER, 2048, True), *files)
    assert len(root) == 2
    data[ROOT:ROOT + 2] = root
    data[FOLDER] = directory(FOLDER, 2048, record(b'cdi_game', GAME, 3000))[0]
    data[GAME] = b'\x4a\xfc'.ljust(2048, b'\x11')
    return data


def raw_sector(user: bytes, lba: int, submode: int = 0x08) -> bytes:
    subheader = bytes([0, 0, submode, 0]) * 2
    bcd = lambda value: value // 10 << 4 | value % 10  # noqa: E731
    at = lba + 150
    return (SYNC + bytes([bcd(at // 4500), bcd(at // 75 % 60), bcd(at % 75), 2]) + subheader + user).ljust(SECTOR, b'\0')


def raw_sectors(sector16: bytes) -> list[bytes]:
    return [raw_sector(user, lba) for lba, user in enumerate(user_sectors(sector16))]


def write_cue(folder: Path, sector16: bytes, mode: str = 'MODE2/2352', name: str = 'disc') -> Path:
    (folder / f'{name}.bin').write_bytes(b''.join(raw_sectors(sector16)))
    sheet = folder / f'{name}.cue'
    sheet.write_text(f'FILE "{name}.bin" BINARY\n  TRACK 01 {mode}\n    INDEX 01 00:00:00\n', encoding='utf-8')
    return sheet


def write_chd(folder: Path, sector16: bytes, name: str = 'disc') -> Path:
    """A version 5 CHD without compression: the header, the metadata, the map of hunk positions, the hunks."""
    frames = [sector + bytes(FRAME - SECTOR) for sector in raw_sectors(sector16)]
    per_hunk = 8
    frames += [bytes(FRAME)] * (-len(frames) % per_hunk)
    hunk_bytes = FRAME * per_hunk
    hunks = len(frames) // per_hunk
    meta = f'TRACK:1 TYPE:MODE2_RAW SUBTYPE:NONE FRAMES:{SECTORS} PREGAP:0 PGTYPE:MODE1 PGSUB:NONE POSTGAP:0'.encode() + b'\0'
    meta_at = 124
    map_at = meta_at + 16 + len(meta)
    first = -(-(map_at + 4 * hunks) // hunk_bytes)           # an uncompressed map gives positions in whole hunks
    header = (b'MComprHD' + be32(124) + be32(5) + bytes(16) + (len(frames) * FRAME).to_bytes(8, 'big') + map_at.to_bytes(8, 'big')
              + meta_at.to_bytes(8, 'big') + be32(hunk_bytes) + be32(FRAME) + bytes(60))
    assert len(header) == 124
    metadata = b'CHT2' + b'\x01' + len(meta).to_bytes(3, 'big') + bytes(8) + meta
    body = header + metadata + b''.join(be32(first + n) for n in range(hunks))
    path = folder / f'{name}.chd'
    path.write_bytes(body.ljust(first * hunk_bytes, b'\0') + b''.join(frames))
    return path


class Scratch(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)


class DiscReaderTests(Scratch):
    def test_a_cue_set_and_a_chd_of_one_disc_give_the_same_label_and_files(self):
        for path in (write_cue(self.folder, label()), write_chd(self.folder, label())):
            with self.subTest(path.suffix):
                identity = cdi_disc.describe(path)
                self.assertEqual((identity.label.system_id, identity.label.volume_id, identity.label.application, identity.label.created),
                                 ('CD-RTOS', 'Authored disc', 'CMDS/cdi_game', '20261202120000'))
                self.assertEqual(identity.metadata()['tracks'], 1)
                disc = cdi_disc.open_disc(path)
                self.addCleanup(disc.close)
                names = [item.name for item in cdi_disc.listdir(disc, cdi_disc.root(disc))]
                self.assertEqual((len(names), names[0], names[-1]), (41, 'CMDS', 'file39.rtf'))
                game = cdi_disc.find(disc, identity.label.application)
                self.assertEqual((game.start, game.size, game.folder), (GAME, 3000, False))
                self.assertTrue(cdi_disc.find(disc, 'cmds').folder)
                self.assertIsNone(cdi_disc.find(disc, 'CMDS/absent'))
                self.assertIsNone(cdi_disc.find(disc, 'file00.rtf/inside'))

    def test_the_input_is_the_disc_and_its_identity_covers_every_sector(self):
        item = cdi.read_input(write_cue(self.folder, label()))
        self.assertEqual((item.title, item.metadata()['system'], item.region), ('Authored disc', 'cdi', None))
        self.assertEqual(item.size, sum(p.stat().st_size for p in (self.folder / 'disc.cue', self.folder / 'disc.bin')))
        image = self.folder / 'disc.bin'
        data = bytearray(image.read_bytes())
        data[-1] ^= 1
        before = item.sha256
        image.write_bytes(data)
        self.assertNotEqual(before, cdi.read_input(self.folder / 'disc.cue').sha256)

    def test_a_dump_without_sub_headers_is_refused_with_its_reason(self):
        path = self.folder / 'disc.iso'
        path.write_bytes(b''.join(user_sectors(label())))
        self.assertIn('sub-headers', cdi.recognise(path))
        with self.assertRaisesRegex(core.ConversionError, 'sub-headers'):
            cdi.read_input(path)

    def test_a_bridge_disc_is_refused_with_its_reason(self):
        self.assertIn('Bridge', cdi.recognise(write_cue(self.folder, label(b'CD001', b'CD-RTOS CD-BRIDGE'))))

    def test_another_machines_disc_is_left_alone(self):
        for number, sector in enumerate((label(b'CD001', b'PLAYSTATION'), label(system=b'OTHER'), bytes(2048))):
            with self.subTest(number):
                self.assertIsNone(cdi.recognise(write_cue(self.folder, sector, name=f'other{number}')))
        short = self.folder / 'short.iso'
        short.write_bytes(bytes(2048))
        self.assertIsNone(cdi.recognise(short))
        self.assertIsNone(cdi.recognise(self.folder / 'absent.chd'))

    def test_a_damaged_directory_is_an_error_never_a_list(self):
        sheet = write_cue(self.folder, label())
        image = self.folder / 'disc.bin'
        data = bytearray(image.read_bytes())
        data[ROOT * SECTOR + 24] = 20                        # a record shorter than its fixed part
        image.write_bytes(data)
        disc = cdi_disc.open_disc(sheet)
        self.addCleanup(disc.close)
        with self.assertRaisesRegex(cdi_disc.DiscError, 'damaged directory'):
            cdi_disc.listdir(disc, ROOT)


class PlayerRomTests(Scratch):
    """Authored ROMs: the table of the test holds their hashes, under the models of the real one."""

    def setUp(self):
        super().setUp()
        self.mono1 = b'\x00\x01' * (cdi_rom.ROM_BYTES // 2)
        self.second = bytes(range(256)) * (cdi_rom.ROM_BYTES // 256)
        self.dead = b'\xff' * cdi_rom.ROM_BYTES
        sha1 = lambda data: hashlib.sha1(data).hexdigest()  # noqa: E731
        known = (cdi_rom.KnownRom(sha1(self.mono1), 'First', 'panel'),
                 cdi_rom.KnownRom(sha1(self.second), 'Second', 'untried'),
                 cdi_rom.KnownRom(sha1(self.dead), 'Dead', 'untried', refused='it does not start'))
        for name, value in (('KNOWN', known), ('BY_SHA1', {rom.sha1: rom for rom in known})):
            patch = mock.patch.object(cdi_rom, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def write(self, name: str, data: bytes) -> Path:
        path = self.folder / name
        path.write_bytes(data)
        return path

    def test_a_rom_is_known_by_its_hash_whatever_its_name(self):
        plain = cdi_rom.scan(self.write('any name.bin', self.mono1))[0]
        self.assertEqual((plain.known.model, plain.data()), ('First', self.mono1))
        self.write('any name.bin', self.second)
        with self.assertRaisesRegex(cdi_rom.RomError, 'changed'):
            plain.data()

    def test_unknown_dead_and_wrong_size_files_are_refused_with_their_reason(self):
        for data, reason in ((b'\x55' * cdi_rom.ROM_BYTES, 'not a known'), (self.dead, 'does not start'), (b'short', '5 bytes')):
            with self.subTest(reason), self.assertRaisesRegex(cdi_rom.RomError, reason):
                cdi_rom.scan(self.write('x.rom', data))

    def test_a_zip_is_searched_by_the_hash_of_its_members(self):
        archive = self.folder / 'set.zip'
        with zipfile.ZipFile(archive, 'w') as out:
            for name, data in (('mcu.bin', b'\0' * 8192), ('dead.rom', self.dead), ('renamed.rom', self.mono1)):
                out.writestr(name, data)
        found = cdi_rom.scan(archive)
        self.assertEqual([(rom.member, rom.known.model, rom.data()) for rom in found], [('renamed.rom', 'First', self.mono1)])
        with self.assertRaises(cdi_rom.RomError):
            cdi_rom.scan(self.write('broken.zip', b'not a zip'))
        self.assertEqual([hit[0] for hit in firmware_search.RECOGNISERS['cdi_player_rom'].check.identify(archive)], ['cdi_player_rom'])

    def test_the_table_order_decides(self):
        self.write('a.rom', self.second)
        self.write('z.rom', self.mono1)
        self.write('dead.rom', self.dead)
        self.assertEqual(cdi_rom.choose([self.folder]).known.model, 'First')
        self.assertIsNone(cdi.player_rom(None))
        self.assertIsNone(cdi.player_rom(self.folder / 'absent'))

    def test_the_rom_is_part_of_what_an_export_depends_on_wherever_it_is_kept(self):
        first, other = self.write('one.rom', self.mono1), self.write('two.rom', self.second)
        moved = self.write('copy.rom', self.mono1)
        self.assertEqual(cdi.machine_identity(first), cdi.machine_identity(moved))
        self.assertEqual(len({cdi.machine_identity(first), cdi.machine_identity(other), cdi.machine_identity(None)}), 3)


class ProfileTests(Scratch):
    def test_the_profile_is_in_development_and_offered_nowhere(self):
        profile = get_profile('cdi')
        self.assertEqual((profile.name, profile.status, profile.developer_only, profile.linux, profile.available()),
                         ('Philips CD-i', 'experimental', True, 'witnessed', False))
        self.assertNotIn('cdi', [p.id for p in registry.convertible_profiles()])
        with self.assertRaisesRegex(core.ConversionError, 'your own player ROM'):
            cdi_conversion.convert(write_cue(self.folder, label()))

    def test_a_disc_is_claimed_by_what_it_holds_and_refused_with_its_reason(self):
        disc = write_cue(self.folder, label())
        self.assertIsNone(get_profile('cdi').identify_path(disc, '.cue', None))    # nothing is announced to a player
        with self.assertRaisesRegex(UnsupportedConsoleError, 'Philips CD-i disc; the CD-i is in development'):
            get_profile('cdi').identify_path(disc, '.cue', 'cdi')
        with self.assertRaisesRegex(UnsupportedConsoleError, 'Bridge'):
            get_profile('cdi').identify_path(write_cue(self.folder, label(b'CD001', b'CD-RTOS CD-BRIDGE'), name='bridge'), '.cue', 'cdi')

    def test_the_known_rom_table_accepts_the_mono_i_players_and_has_no_duplicate(self):
        self.assertEqual([rom.model for rom in cdi_rom.KNOWN if not rom.refused], ['Philips CD-i 220 F2', 'Magnavox CD-i 200'])
        self.assertEqual({rom.refused for rom in cdi_rom.KNOWN if rom.model == 'Philips CD-i 490'}, {cdi_rom.OTHER_BOARD})
        self.assertEqual(len(cdi_rom.BY_SHA1), len(cdi_rom.KNOWN))
        for rom in cdi_rom.KNOWN:
            self.assertRegex(rom.sha1, '^[0-9a-f]{40}$')


if __name__ == '__main__':
    unittest.main()
