"""Discs kept zipped (retrorecomp/disc_zip.py): a ZIP holding a CUE sheet and its BIN files, on discs the tests author (no game, no
BIOS). Each machine that takes discs recognises its zipped disc and reads it as the same disc unzipped; a ZIP of cartridges is read as
before; a ZIP that cannot be one disc is refused with its reason; nothing is ever written beside the player's file.
"""
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch
import os
import tempfile
import time
import unittest
import zipfile

from retrorecomp import disc_zip, neogeo
from retrorecomp.paths import data_directory
from retrorecomp.systems import UnsupportedConsoleError, get_profile, profile_for_path

from tests import test_cdi_disc as cdi_fixtures
from tests import test_pcecd_disc as pcecd_fixtures
from tests import test_psx_disc as psx_fixtures
from tests import test_saturn_disc as saturn_fixtures
from tests.test_megacd import Discs
from tests.test_pc_engine import card as pce_card


def zip_disc(sheet: Path, archive: Path, folder: str = '', extra: dict | None = None, leave_out: str = '') -> Path:
    """The sheet and the files beside it named by it, zipped (in `folder` inside the ZIP), with `extra` members beside them."""
    names = [sheet.name] + [line.split('"')[1] for line in sheet.read_text(encoding='utf-8').splitlines()
                            if line.strip().upper().startswith('FILE')]
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as out:
        for name in dict.fromkeys(names):
            if name != leave_out:
                out.write(sheet.parent / name, folder + name)
        for name, data in (extra or {}).items():
            out.writestr(name, data)
    return archive


class ZippedDiscs(Discs):
    def setUp(self):
        super().setUp()
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        # The Mega-CD and the CD-i are in development: opened here only, as the bulk detection test opens them.
        for machine in ('megacd', 'cdi'):
            self.stack.enter_context(patch.object(type(get_profile(machine)), 'available', lambda self: True))
        self.loose = self.root / 'loose'
        self.loose.mkdir()
        self.player = self.root / 'player'
        self.player.mkdir()
        self.cache = data_directory() / disc_zip.CACHE_FOLDER
        self.addCleanup(lambda: [disc_zip._remove(folder) for folder in (self.cache.iterdir() if self.cache.is_dir() else ())])

    def sheet(self, machine: str) -> Path:
        if machine == 'pcecd':
            return pcecd_fixtures.write_cue(self.loose, name='pcecdgame')
        if machine == 'cdi':
            return cdi_fixtures.write_cue(self.loose, cdi_fixtures.label(), name='cdigame')
        if machine == 'megacd':
            root, self.root = self.root, self.loose
            try:
                return self.disc('megacdgame')
            finally:
                self.root = root
        if machine == 'saturn':
            return saturn_fixtures.write_disc(self.loose, 'saturngame', saturn_fixtures.header())
        sectors, _ = psx_fixtures.user_sectors()
        (self.loose / 'psxgame.bin').write_bytes(b''.join(psx_fixtures.raw_sector(n, user) for n, user in enumerate(sectors)))
        sheet = self.loose / 'psxgame.cue'
        sheet.write_text('FILE "psxgame.bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n', encoding='ascii')
        return sheet


class RecordTests(ZippedDiscs):
    def test_the_sbi_record_in_the_zip_or_beside_it_is_kept(self):
        sheet, record = self.sheet('psx'), b'SBI\0' + bytes(14)
        inside = zip_disc(sheet, self.player / 'inside.zip', extra={'Other name.SBI': record})
        self.assertEqual(profile_for_path(inside).id, 'psx')
        self.assertEqual(disc_zip.disc_path(inside).with_suffix('.sbi').read_bytes(), record)
        outside = zip_disc(sheet, self.player / 'outside.zip')
        unpacked = disc_zip.disc_path(outside).with_suffix('.sbi')
        self.assertFalse(unpacked.exists())
        outside.with_suffix('.sbi').write_bytes(record)      # added later: the copy already unpacked gets it
        disc_zip.disc_path(outside)
        self.assertEqual(unpacked.read_bytes(), record)
        written = unpacked.stat()
        disc_zip.disc_path(outside)                          # the same record: the file is not touched again
        self.assertEqual((unpacked.stat().st_ino, unpacked.stat().st_mtime_ns), (written.st_ino, written.st_mtime_ns))

    def test_a_record_that_changes_is_never_seen_short(self):
        import threading
        outside = zip_disc(self.sheet('psx'), self.player / 'outside.zip')
        beside, records = outside.with_suffix('.sbi'), [b'SBI\0' + bytes([n]) * 60_000 for n in (1, 2)]
        beside.write_bytes(records[0])
        unpacked, seen, over = disc_zip.disc_path(outside).with_suffix('.sbi'), set(), threading.Event()

        def read():
            while not over.is_set():
                try:
                    seen.add(unpacked.read_bytes())
                except PermissionError:         # Windows, at the instant it is replaced
                    pass
        reader = threading.Thread(target=read)
        reader.start()
        try:
            for n in range(200):
                disc_zip._keep_record(outside, unpacked)
                if os.name != 'nt':             # Windows does not replace a file that is open
                    partial = beside.with_name('next')
                    partial.write_bytes(records[n % 2])
                    os.replace(partial, beside)
        finally:
            over.set()
            reader.join()
        self.assertLessEqual(seen, set(records))
        self.assertEqual([path.name for path in unpacked.parent.iterdir() if path.name.startswith('.') and 'sbi' in path.name], [])


class RecognitionTests(ZippedDiscs):
    def test_each_machines_zipped_disc_is_its_own_and_the_same_game_as_unzipped(self):
        for machine in ('psx', 'pcecd', 'megacd', 'cdi', 'saturn'):
            with self.subTest(machine=machine):
                sheet = self.sheet(machine)
                archive = zip_disc(sheet, self.player / f'{machine} (Japan).zip', folder='Disc/',
                                   extra={'readme.txt': b'not a track'})
                before = sorted(os.listdir(self.player))
                profile = profile_for_path(archive)
                self.assertEqual(profile.id, machine)
                self.assertEqual(profile.read_rom(archive).sha256, profile.read_rom(sheet).sha256)
                self.assertEqual(profile.default_video_mode(archive), profile.default_video_mode(sheet))
                self.assertEqual(sorted(os.listdir(self.player)), before)      # nothing written beside the player's file
                unpacked = disc_zip.disc_path(archive)
                self.assertEqual(unpacked.parent.parent, self.cache)
                self.assertFalse((unpacked.parent / 'readme.txt').exists())   # only the sheet and its files

    def test_a_disc_larger_than_any_cartridge_set_is_still_a_disc(self):
        # The Neo Geo is asked before the disc machines: its bound on a set's members (128 MiB) is not for a CD's track file.
        for machine in ('psx', 'pcecd', 'megacd', 'cdi', 'saturn'):
            with self.subTest(machine=machine):
                archive = zip_disc(self.sheet(machine), self.player / f'{machine}.zip')
                with patch.object(neogeo, 'MAX_MEMBER_BYTES', 1024), patch.object(neogeo, 'MAX_SET_BYTES', 1024), \
                        patch.object(neogeo, 'MAX_ARCHIVE_EXPANDED_BYTES', 1024):
                    self.assertEqual(profile_for_path(archive).id, machine)
                    self.assertEqual(profile_for_path(archive, machine).id, machine)

    def test_no_other_machine_claims_a_zipped_disc(self):
        from retrorecomp.systems import registry
        for machine in ('psx', 'pcecd', 'megacd', 'cdi', 'saturn'):
            with self.subTest(machine=machine):
                archive = zip_disc(self.sheet(machine), self.player / f'{machine}.zip')
                claims = [profile.id for profile in registry.path_stage()
                          if profile.identify_path(archive, '.zip', None) is not None]
                self.assertEqual(claims, [machine])

    def test_a_cartridge_zip_is_read_as_before_and_nothing_is_unpacked(self):
        archive = self.player / 'card.zip'
        with zipfile.ZipFile(archive, 'w') as out:
            out.writestr('card.pce', pce_card(16))
        self.assertIsNone(disc_zip.sheet_in(archive))
        self.assertEqual(disc_zip.disc_view(archive), (archive, '.zip'))
        self.assertEqual(profile_for_path(archive).id, 'pce')
        self.assertFalse(self.cache.exists() and any(self.cache.iterdir()))

    def test_a_damaged_zip_is_left_to_the_cartridge_readers(self):
        archive = self.player / 'broken.zip'
        archive.write_bytes(b'PK\x03\x04 not a zip')
        self.assertIsNone(disc_zip.sheet_in(archive))
        with self.assertRaises(ValueError) as caught:      # the refusal it had before, from the machines that read ZIPs
            profile_for_path(archive)
        self.assertNotIsInstance(caught.exception, disc_zip.DiscZipError)


class RefusalTests(ZippedDiscs):
    def test_a_missing_track_is_named(self):
        sheet = self.sheet('pcecd')
        archive = zip_disc(sheet, self.player / 'short.zip', leave_out='pcecdgame (Track 3).bin')
        with self.assertRaisesRegex(UnsupportedConsoleError, r"names 'pcecdgame \(Track 3\)\.bin', which the ZIP does not hold"):
            profile_for_path(archive)
        self.assertFalse(self.cache.exists() and any(self.cache.iterdir()))

    def test_two_sheets_are_refused(self):
        sheet = self.sheet('psx')
        archive = zip_disc(sheet, self.player / 'two.zip', extra={'other.cue': sheet.read_bytes()})
        with self.assertRaisesRegex(UnsupportedConsoleError, 'holds 2 CUE sheets'):
            profile_for_path(archive)

    def test_a_sheet_without_tracks_is_refused(self):
        archive = self.player / 'empty.zip'
        with zipfile.ZipFile(archive, 'w') as out:
            out.writestr('empty.cue', 'REM nothing\n')
        with self.assertRaisesRegex(UnsupportedConsoleError, 'names no track file'):
            disc_zip.unpacked(archive)

    def test_a_member_whose_bytes_do_not_match_its_crc_is_refused(self):
        sheet = self.sheet('cdi')
        archive = self.player / 'crc.zip'
        with zipfile.ZipFile(archive, 'w', zipfile.ZIP_STORED) as out:
            out.write(sheet, sheet.name)
            out.write(self.loose / 'cdigame.bin', 'cdigame.bin')
        blob = bytearray(archive.read_bytes())
        at = blob.index(b'cdigame.bin') + len('cdigame.bin') + 4096      # inside the stored track
        blob[at] ^= 0xFF
        archive.write_bytes(bytes(blob))
        with self.assertRaisesRegex(UnsupportedConsoleError, 'could not be unzipped'):
            disc_zip.unpacked(archive)
        self.assertEqual([folder for folder in self.cache.iterdir() if not folder.name.startswith('.')], [])

    def test_a_file_named_outside_the_sheets_folder_is_read_beside_it(self):
        sheet = self.sheet('cdi')
        text = sheet.read_text(encoding='utf-8').replace('"cdigame.bin"', '"..\\\\elsewhere\\\\cdigame.bin"')
        archive = self.player / 'escape.zip'
        with zipfile.ZipFile(archive, 'w') as out:
            out.writestr('cdigame.cue', text)
            out.write(self.loose / 'cdigame.bin', 'cdigame.bin')
        unpacked = disc_zip.unpacked(archive)
        self.assertEqual(sorted(path.name for path in unpacked.parent.iterdir()), ['cdigame.bin', 'cdigame.cue', disc_zip.MARKER])
        self.assertEqual(profile_for_path(archive).id, 'cdi')


    def test_an_adventure_zip_holding_a_cd_image_is_not_a_disc_and_is_not_unpacked(self):
        sheet = self.sheet('pcecd')
        archive = zip_disc(sheet, self.player / 'adventure.zip', extra={'GAME/RESOURCE.001': b'data', 'GAME/SCUMM.EXE': b'MZ'})
        self.assertIsNone(disc_zip.sheet_in(archive))
        self.assertEqual(disc_zip.disc_view(archive), (archive, '.zip'))
        self.assertFalse(self.cache.exists() and any(self.cache.iterdir()))

    def test_a_sheet_whose_only_file_was_renamed_finds_its_twin_as_unzipped(self):
        sheet = self.sheet('cdi')
        renamed = sheet.read_text(encoding='utf-8').replace('"cdigame.bin"', '"SCUS-94424.bin"')
        archive = self.player / 'twin.zip'
        with zipfile.ZipFile(archive, 'w') as out:
            out.writestr('cdigame.cue', renamed)
            out.write(self.loose / 'cdigame.bin', 'cdigame.bin')
        self.assertEqual(profile_for_path(archive).read_rom(archive).sha256, get_profile('cdi').read_rom(sheet).sha256)

    def test_a_sheet_with_lone_carriage_returns_is_read(self):
        sheet = self.sheet('psx')
        archive = self.player / 'mac.zip'
        with zipfile.ZipFile(archive, 'w') as out:
            out.writestr('psxgame.cue', sheet.read_text(encoding='ascii').replace('\n', '\r'))
            out.write(self.loose / 'psxgame.bin', 'psxgame.bin')
        self.assertTrue(disc_zip.unpacked(archive).with_name('psxgame.bin').is_file())

    def test_a_device_name_of_windows_is_refused(self):
        archive = self.player / 'device.zip'
        with zipfile.ZipFile(archive, 'w') as out:
            out.writestr('game.cue', 'FILE "NUL.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n')
            out.writestr('NUL.bin', bytes(2352))
        with self.assertRaisesRegex(UnsupportedConsoleError, 'Windows cannot hold'):
            disc_zip.unpacked(archive)

    def local_field(self, archive: Path, member: str, offset: int, value: int) -> None:
        """Rewrite one 16-bit field of a member's local file header (the method at 8)."""
        blob = bytearray(archive.read_bytes())
        at = blob.index(b'PK\x03\x04')
        while True:
            name_length = int.from_bytes(blob[at + 26:at + 28], 'little')
            if blob[at + 30:at + 30 + name_length].decode() == member:
                blob[at + offset:at + offset + 2] = value.to_bytes(2, 'little')
                archive.write_bytes(bytes(blob))
                return
            at = blob.index(b'PK\x03\x04', at + 4)

    def central_field(self, archive: Path, member: str, offset: int, value: int) -> None:
        """Rewrite one 16-bit field of a member's central directory record (the general flags at 8, the method at 10)."""
        blob = bytearray(archive.read_bytes())
        central = b'PK\x01\x02'
        at = blob.index(central)
        while True:
            name_length = int.from_bytes(blob[at + 28:at + 30], 'little')
            if blob[at + 46:at + 46 + name_length].decode() == member:
                blob[at + offset:at + offset + 2] = value.to_bytes(2, 'little')
                archive.write_bytes(bytes(blob))
                return
            at = blob.index(central, at + 4)

    def test_an_encrypted_member_is_refused(self):
        archive = zip_disc(self.sheet('cdi'), self.player / 'locked.zip')
        self.central_field(archive, 'cdigame.bin', 8, 1)
        with self.assertRaisesRegex(UnsupportedConsoleError, 'is encrypted'):
            disc_zip.unpacked(archive)

    def test_a_compression_python_cannot_read_is_refused(self):
        archive = zip_disc(self.sheet('cdi'), self.player / 'ppmd.zip')
        self.central_field(archive, 'cdigame.bin', 10, 98)
        self.local_field(archive, 'cdigame.bin', 8, 98)                 # both headers, or a newer zipfile refuses the mismatch first
        with self.assertRaisesRegex(UnsupportedConsoleError, 'compression the converter cannot read'):
            disc_zip.unpacked(archive)


class CacheTests(ZippedDiscs):
    def test_a_complete_copy_another_process_made_meanwhile_is_kept(self):
        archive = zip_disc(self.sheet('psx'), self.player / 'game.zip')
        first = disc_zip.unpacked(archive)
        written = first.with_name('psxgame.bin').stat().st_mtime_ns
        real, calls = disc_zip._complete, []

        def seen_incomplete_first(folder, sizes):
            calls.append(folder)
            return False if len(calls) == 1 else real(folder, sizes)
        with patch.object(disc_zip, '_complete', seen_incomplete_first):
            self.assertEqual(disc_zip.unpacked(archive), first)
        self.assertEqual(first.with_name('psxgame.bin').stat().st_mtime_ns, written)
        self.assertEqual([folder for folder in self.cache.iterdir() if folder.name.startswith('.')], [])


    def test_the_copy_is_reused_while_the_zip_is_unchanged_and_made_again_after(self):
        archive = zip_disc(self.sheet('psx'), self.player / 'game.zip')
        first = disc_zip.unpacked(archive)
        written = first.with_name('psxgame.bin').stat().st_mtime_ns
        self.assertEqual(disc_zip.unpacked(archive), first)
        self.assertEqual(first.with_name('psxgame.bin').stat().st_mtime_ns, written)
        stamp = archive.stat().st_mtime_ns + 5_000_000_000
        os.utime(archive, ns=(stamp, stamp))
        self.assertNotEqual(disc_zip.unpacked(archive).parent, first.parent)

    def test_a_copy_missing_a_file_is_made_again(self):
        archive = zip_disc(self.sheet('psx'), self.player / 'game.zip')
        first = disc_zip.unpacked(archive)
        first.with_name('psxgame.bin').unlink()
        self.assertTrue(disc_zip.unpacked(archive).with_name('psxgame.bin').is_file())

    def test_old_copies_are_removed_past_the_budget_but_never_a_recent_one(self):
        old = disc_zip.unpacked(zip_disc(self.sheet('psx'), self.player / 'old.zip'))
        long_ago = time.time() - 2 * disc_zip.KEEP_SECONDS
        os.utime(old.parent / disc_zip.MARKER, (long_ago, long_ago))
        recent = disc_zip.unpacked(zip_disc(self.sheet('cdi'), self.player / 'recent.zip'))
        with patch.object(disc_zip, 'CACHE_BYTES', 1):
            newest = disc_zip.unpacked(zip_disc(self.sheet('pcecd'), self.player / 'newest.zip'))
        self.assertFalse(old.parent.exists())
        self.assertTrue(recent.is_file())
        self.assertTrue(newest.is_file())


if __name__ == '__main__':
    unittest.main()
