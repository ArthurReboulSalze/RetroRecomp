"""Sega Saturn discs and titles, on authored discs: no game byte is in this repository.

An authored disc holds a Saturn boot header in its first sector, an ISO 9660 volume descriptor at sector 16 and a root directory with two
files, in raw 2,352-byte sectors; one layout keeps an audio track in the same BIN (the common single-file dump), one gives each track its
own BIN, one is a plain ISO of 2,048-byte sectors.
"""
from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from retrorecomp import saturn, saturn_disc, saturn_title
from retrorecomp.core import ConversionError
from retrorecomp.systems import UnsupportedConsoleError
from retrorecomp.systems.registry import all_profiles
from retrorecomp.systems.sega_saturn import SEGA_SATURN

SECTOR = 2352
DATA_SECTORS = 40
AUDIO_SECTORS = 12


def _field(text: str, size: int) -> bytes:
    return text.encode('latin-1').ljust(size, b' ')[:size]


def header(product='T-00000', version='V1.000', area='U', title='AUTHORED TEST DISC', first_read=0x06004000, first_bytes=0) -> bytes:
    data = bytearray(2048)
    data[0x00:0x10] = saturn_disc.HARDWARE_ID
    data[0x10:0x20] = _field('SEGA TP T-0', 16)
    data[0x20:0x2A] = _field(product, 10)
    data[0x2A:0x30] = _field(version, 6)
    data[0x30:0x38] = _field('20261207', 8)
    data[0x38:0x40] = _field('CD-1/1', 8)
    data[0x40:0x50] = _field(area, 16)
    data[0x50:0x60] = _field('J', 16)
    data[0x60:0xD0] = _field(title, 112)
    data[0xE0:0xE4] = (0x1000).to_bytes(4, 'big')
    data[0xF0:0xF4] = first_read.to_bytes(4, 'big')
    data[0xF4:0xF8] = first_bytes.to_bytes(4, 'big')
    return bytes(data)


def _record(name: bytes, start: int, size: int, folder: bool = False) -> bytes:
    length = 33 + len(name) + (len(name) + 1) % 2
    out = bytearray(length)
    out[0] = length
    out[2:6] = start.to_bytes(4, 'little')
    out[6:10] = start.to_bytes(4, 'big')
    out[10:14] = size.to_bytes(4, 'little')
    out[14:18] = size.to_bytes(4, 'big')
    out[25] = 2 if folder else 0
    out[32] = len(name)
    out[33:33 + len(name)] = name
    return bytes(out)


def user_sectors(ip: bytes) -> list[bytes]:
    sectors = [bytes(2048)] * DATA_SECTORS
    sectors[0] = ip
    pvd = bytearray(2048)
    pvd[0], pvd[1:6], pvd[6] = 1, b'CD001', 1
    pvd[156:156 + 34] = _record(b'\0', 18, 2048, folder=True)
    sectors[16] = bytes(pvd)
    root = (_record(b'\0', 18, 2048, folder=True) + _record(b'\1', 18, 2048, folder=True) +
            _record(b'0BOOT.BIN;1', 24, 1500) + _record(b'MAIN.BIN;1', 30, 9000) + _record(b'NOTE.TXT;1', 22, 34))
    sectors[18] = root.ljust(2048, b'\0')
    return sectors


def raw_sector(lba: int, user: bytes) -> bytes:
    minutes, rest = divmod(lba + 150, 75 * 60)
    seconds, frames = divmod(rest, 75)
    bcd = lambda v: (v // 10) << 4 | v % 10
    return (b'\0' + b'\xff' * 10 + b'\0' + bytes([bcd(minutes), bcd(seconds), bcd(frames), 1]) + user + bytes(288))


def write_disc(folder: Path, name: str, ip: bytes, layout: str = 'single') -> Path:
    data = b''.join(raw_sector(n, s) for n, s in enumerate(user_sectors(ip)))
    audio = bytes(SECTOR * AUDIO_SECTORS)
    if layout == 'iso':
        path = folder / f'{name}.iso'
        path.write_bytes(b''.join(user_sectors(ip)))
        return path
    cue = folder / f'{name}.cue'
    if layout == 'single':
        (folder / f'{name}.bin').write_bytes(data + audio)
        cue.write_text(f'FILE "{name}.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n'
                       f'  TRACK 02 AUDIO\n    INDEX 01 00:00:{DATA_SECTORS:02d}\n', encoding='ascii')
    else:
        (folder / f'{name} (Track 1).bin').write_bytes(data)
        (folder / f'{name} (Track 2).bin').write_bytes(audio)
        cue.write_text(f'FILE "{name} (Track 1).bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n'
                       f'FILE "{name} (Track 2).bin" BINARY\n  TRACK 02 AUDIO\n    INDEX 01 00:00:00\n', encoding='ascii')
    return cue


class DiscTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix='saturn-disc-'))
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)

    def test_both_cue_layouts_give_the_same_identity(self):
        single = saturn_disc.describe(write_disc(self.folder, 'one', header(), 'single'))
        split = saturn_disc.describe(write_disc(self.folder, 'two', header(), 'split'))
        self.assertEqual(single.header, split.header)
        self.assertEqual(single.first_file, split.first_file)
        self.assertEqual(len(single.geometry['tracks']), 2)
        self.assertEqual(single.metadata()['audio_tracks'], 1)

    def test_the_header_fields_are_read(self):
        found = saturn_disc.describe(write_disc(self.folder, 'disc', header(product='MK-99999', version='V1.002', area='UT')))
        self.assertEqual((found.header.product, found.header.version, found.header.area), ('MK-99999', 'V1.002', 'UT'))
        self.assertEqual(found.header.title, 'AUTHORED TEST DISC')
        self.assertEqual(found.header.first_read_address, 0x06004000)
        self.assertEqual(found.header.zones, ('North America', 'Asia (NTSC)'))

    def test_the_first_file_is_the_first_in_the_directory_not_on_the_disc(self):
        found = saturn_disc.describe(write_disc(self.folder, 'disc', header()))
        self.assertEqual(found.first_file, saturn_disc.SaturnFile('0BOOT.BIN;1', 24, 1500))

    def test_the_video_mode_follows_the_area(self):
        self.assertEqual(saturn_disc.SaturnHeader.parse(header(area='E')).video_mode, 'pal')
        self.assertEqual(saturn_disc.SaturnHeader.parse(header(area='EA')).video_mode, 'pal')
        self.assertEqual(saturn_disc.SaturnHeader.parse(header(area='JUE')).video_mode, 'ntsc')

    def test_a_plain_iso_is_the_saturns_but_refused_with_its_reason(self):
        path = write_disc(self.folder, 'flat', header(), 'iso')
        verdict = saturn.recognise(path)
        self.assertIsInstance(verdict, str)
        self.assertIn('2,352-byte', verdict)

    def test_another_machines_disc_is_left_alone(self):
        other = bytearray(header())
        other[0:16] = b'SEGA SEGAKATANA '
        self.assertIsNone(saturn.recognise(write_disc(self.folder, 'other', bytes(other))))
        self.assertIsNone(saturn.recognise(write_disc(self.folder, 'blank', bytes(2048))))

    def test_a_disc_of_another_region_is_refused_with_its_reason(self):
        """The engine starts discs for North America and Japan (their 60 Hz clocks): another region is said before anything is built, in the
        words i18n translates."""
        from retrorecomp.i18n import STRINGS
        for area in ('E', 'T', 'EA'):
            path = write_disc(self.folder, 'other' + area, header(area=area))
            self.assertEqual(saturn.recognise(path), f'{path.name}: {saturn_disc.OTHER_REGION}')
            with self.assertRaisesRegex(ConversionError, 'Only North American and Japanese'):
                saturn.read_input(path)
        for area in ('JTUE', 'J', 'JT'):
            self.assertIs(saturn.recognise(write_disc(self.folder, 'many' + area, header(area=area))), True)
        self.assertEqual(STRINGS['saturn_disc_region'][0], saturn_disc.OTHER_REGION)

    def test_the_input_holds_the_disc_digest_and_its_files(self):
        path = write_disc(self.folder, 'disc', header(), 'split')
        game = saturn.read_input(path)
        self.assertEqual(len(game.sha256), 64)
        self.assertEqual(game.size, DATA_SECTORS * SECTOR + AUDIO_SECTORS * SECTOR + path.stat().st_size)
        self.assertEqual(game.metadata()['first_read_name'], '0BOOT.BIN;1')


class TitleTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix='saturn-title-'))
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)

    def test_the_manifest_holds_the_disc_and_no_hand_root(self):
        identity = saturn_disc.describe(write_disc(self.folder, 'disc', header(product='MK-99999')))
        manifest = saturn_title.manifest(identity)
        self.assertEqual(manifest['schema'], 'saturn-title-1')
        self.assertEqual(manifest['id'], 'saturn-mk-99999')
        self.assertEqual(manifest['disc']['first_read_name'], '0BOOT.BIN;1')
        self.assertEqual(manifest['disc']['first_read_bytes'], 1500)
        # A header that loads less than the whole file (Virtua Fighter Remix: 512 KiB of 525,452 bytes): the title keeps the file's size, which
        # is what the engine checks the disc against.
        shorter = saturn_disc.describe(write_disc(self.folder, 'short', header(product='MK-99998', first_bytes=1024)))
        self.assertEqual(saturn_title.manifest(shorter)['disc']['first_read_bytes'], 1500)
        self.assertEqual(manifest['disc']['track_count'], 2)
        self.assertEqual(manifest['bios_sha256'], saturn_title.saturn_bios.MPR_17933)
        for module in manifest['prepare']['function_modules']:
            self.assertNotIn('roots', module)

    def test_a_disc_of_the_firmware_list_starts_through_the_firmware_and_others_do_not(self):
        plain = saturn_title.manifest(saturn_disc.describe(write_disc(self.folder, 'plain', header(product='MK-99999'))))
        self.assertNotIn('boot', plain)                     # the engine's default, the direct boot
        product, version = 'MK-99997', 'V1.000'
        listed = saturn_disc.describe(write_disc(self.folder, 'listed', header(product=product, version=version)))
        self.enterContext(mock.patch.dict(saturn_title.FIRMWARE_BOOT, {(product, version): 'an authored test disc'}))
        self.assertEqual(saturn_title.boot(listed), 'firmware')
        self.assertEqual(saturn_title.manifest(listed)['boot'], 'firmware')
        other = saturn_disc.describe(write_disc(self.folder, 'other', header(product=product, version='V9.999')))
        self.assertEqual(saturn_title.boot(other), 'direct')   # another edition is another program

    def test_a_japanese_bios_makes_a_japanese_console_started_through_its_firmware(self):
        identity = saturn_disc.describe(write_disc(self.folder, 'japan', header(product='T-99999G', area='J')))
        bios = saturn_title.saturn_bios.JAPAN_101
        manifest = saturn_title.manifest(identity, bios_sha256=bios)
        self.assertEqual((manifest['bios_sha256'], manifest['boot'], manifest['bios_name']), (bios, 'firmware', 'NTSC-J BIOS 1.01'))
        self.assertEqual(saturn_title.area_code(bios), 1)
        self.assertEqual(saturn_title.bios_name(saturn_title.saturn_bios.JAPAN_100), 'NTSC-J BIOS 1.00')
        plain = saturn_title.manifest(identity)          # on MPR-17933 (a disc of both zones): North America, the direct boot
        self.assertEqual((plain['bios_name'], saturn_title.area_code()), ('NTSC-U MPR-17933', 4))
        self.assertNotIn('boot', plain)

    def test_high_ram_starts_after_the_first_file_on_a_module_boundary(self):
        identity = saturn_disc.describe(write_disc(self.folder, 'disc', header(first_bytes=0x1A000)))
        high = {m['symbol']: m for m in saturn_title.modules(identity)}['game_high']
        self.assertEqual(high['base'], 0x06004000 + 0x1A000)
        self.assertEqual(high['base'] % saturn_title.MODULE_ALIGN, 0)
        self.assertEqual(high['offset'] + high['size'], 0x100000)

    def test_the_bios_services_are_where_the_bios_copies_them(self):
        identity = saturn_disc.describe(write_disc(self.folder, 'disc', header()))
        late = {m['symbol']: m for m in saturn_title.modules(identity)}['saturn_rom_services_late']
        self.assertEqual((late['offset'], late['size'], late['base']), (0x1100, 0x700, 0x06001100))


class ClaimTests(unittest.TestCase):
    """A Saturn disc in a mixed folder is claimed by the Saturn alone, and the Saturn claims no other machine's disc."""

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix='saturn-claim-'))
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)

    def claimants(self, path: Path) -> list[str]:
        found = []
        for profile in all_profiles():
            try:
                if profile.identify_path(path, path.suffix.lower(), None) is not None:
                    found.append(profile.id)
            except UnsupportedConsoleError:
                found.append(profile.id + ' (refused)')
        return found

    def test_a_saturn_disc_has_one_claimant(self):
        self.assertEqual(self.claimants(write_disc(self.folder, 'saturn', header())), ['saturn'])

    def test_the_saturn_claims_no_other_cd_machines_disc(self):
        from tests import test_cdi_disc
        cdi = test_cdi_disc.write_cue(self.folder, test_cdi_disc.label(), name='cdigame')
        other = bytearray(header())
        other[0:16] = b'SEGADISCSYSTEM  '
        megacd = write_disc(self.folder, 'megacd', bytes(other))
        for path in (cdi, megacd):
            with self.subTest(path.name):
                self.assertNotIn('saturn', self.claimants(path))

    def test_a_clonecd_control_file_is_found_whatever_its_letter_case(self):
        """Where letter case counts (Linux), the common reader looks for the image's own name with `.ccd` only."""
        image = self.folder / 'Game.img'
        image.write_bytes(raw_sector(0, header()))
        self.assertIsNone(saturn_disc.sheet_naming(image))
        control = self.folder / 'GAME.CCD'
        control.write_text('[CloneCD]\nVersion=3\n', encoding='ascii')
        self.assertEqual(saturn_disc.sheet_naming(image), control)

    def test_a_damaged_clonecd_control_file_gives_its_reason(self):
        from retrorecomp import saturn
        image = self.folder / 'Game.img'
        image.write_bytes(raw_sector(0, header()) + b''.join(raw_sector(n, bytes(2048)) for n in range(1, 20)))
        for name, text, reason in (('Game.ccd', 'nothing of it', 'not a CloneCD control file'), ('Game.ccd', '[CloneCD]\nVersion=3\n', 'no track'),
                                   ('GAME.CCD', '[CloneCD]\nVersion=3\n[Entry 0]\nPoint=zz\nPLBA=0\n', '')):
            control = self.folder / name
            control.write_text(text, encoding='ascii')
            for given in (image, control):
                with self.subTest(name=name, text=text, given=given.name):
                    said = saturn.recognise(given)
                    self.assertIsInstance(said, str)
                    self.assertTrue(said.casefold().startswith('game.ccd: ') and reason in said, said)
            control.unlink()
        playlist = self.folder / 'Discs.m3u'
        playlist.write_text('Game.ccd\n', encoding='ascii')
        control = self.folder / 'Game.ccd'
        control.write_text('nothing of it', encoding='ascii')
        self.assertRegex(saturn.recognise(playlist), r'^Game\.ccd: .*not a CloneCD control file')
        cue = self.folder / 'Game.cue'                          # read before the control file: its own fault is the one told
        cue.write_text('FILE "Game.img"\n', encoding='ascii')
        self.assertRegex(saturn.recognise(image), r'^Game\.cue: (?!.*Game\.ccd)')
        self.assertRegex(saturn.recognise(control), r'^Game\.ccd: (?!.*Game\.cue)')
        cue.unlink()
        control.unlink()
        image.write_bytes(raw_sector(0, b'another machine'.ljust(2048, b'\0')))
        control.write_text('[CloneCD]\n', encoding='ascii')
        for given in (image, control, playlist):                # nothing says it is the Saturn's: left to the other machines
            self.assertIsNone(saturn.recognise(given))

    def test_a_european_disc_is_refused_with_its_reason(self):
        path = write_disc(self.folder, 'europe', header(area='E'))
        self.assertEqual(self.claimants(path), ['saturn (refused)'])
        with self.assertRaisesRegex(UnsupportedConsoleError, 'North American and Japanese'):
            SEGA_SATURN.identify_path(path, '.cue', None)


if __name__ == '__main__':
    unittest.main()
