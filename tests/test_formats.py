"""The formats each machine accepts and the ones nobody reads (retrorecomp/format_routing.py), on files authored here: no ROM byte.

Playlists go to the machine of their first file; the raw disc images of the Saturn and the Mega-CD are claimed by their header sector;
a cartridge of the Nintendo 64 is read from its ZIP; the aliases (.swc, .lzh, .di1, .di2) are read as their sister formats; a format no
machine reads is named with its reason, in the eight languages, in a drop of one file, of a folder, in a scan and on the command line;
a name several machines share is never given silently to the wrong one."""
from __future__ import annotations

import contextlib
import hashlib
import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from retrorecomp import format_routing, i18n, n64, queue_import
from retrorecomp.batch import identify
from retrorecomp.format_routing import ROUTER, UnreadFormatError
from retrorecomp.languages import LANGUAGES
from retrorecomp.paths import data_directory
from retrorecomp.systems import ConsoleMismatchError, UnsupportedConsoleError, get_profile, profile_for_path, registry
from retrorecomp.systems.mega_cd import MEGA_CD
from retrorecomp.systems.sega_saturn import SEGA_SATURN

from tests import test_psx_disc as psx_fixtures
from tests import test_saturn_disc as saturn_fixtures
from tests.test_amiga_profile import install as amiga_install
from tests.test_auto_detection import cpc_disk
from tests.test_console16 import snes
from tests.test_megacd import SECTORS as MEGACD_SECTORS, boot_sector as megacd_boot, raw_sector as megacd_raw
from tests.test_n64_profile import as_order, image as n64_image


def msx_disk(size: int = 737280, jump: bool = True) -> bytes:
    """A raw 720 KiB MSX-DOS disk: a boot sector with its jump, its media byte and 512-byte sectors, and a first FAT sector."""
    data = bytearray(size)
    if jump:
        data[0] = 0xEB
    data[0x0B:0x0D] = (512).to_bytes(2, 'little')
    data[0x15] = 0xF9
    data[512:515] = b'\xf9\xff\xff'
    return bytes(data)


class Folder(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()

    def write(self, name: str, data: bytes = b'authored', folder: str = '') -> Path:
        path = self.root / folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def refused_with(self, path: Path, key: str):
        with self.assertRaises(UnreadFormatError) as caught:
            profile_for_path(path)
        self.assertEqual(caught.exception.refusal, key)
        self.assertEqual(str(caught.exception), i18n.STRINGS[key][0])
        return caught.exception


class UnreadFormats(Folder):
    def setUp(self):
        super().setUp()
        # No game-folder detection (ScummVM's builds on its first use): only the files are listed.
        patcher = mock.patch.object(registry, 'discover_folders', lambda *args, **kwargs: [])
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_a_known_format_nobody_reads_is_named_with_its_reason(self):
        for suffix, key in (('.fds', 'fmt_fds'), ('.adf', 'fmt_amiga_disk'), ('.adz', 'fmt_amiga_disk'), ('.dms', 'fmt_amiga_disk'),
                            ('.hdf', 'fmt_hdf'), ('.crt', 'fmt_c64'),
                            ('.7z', 'fmt_archive'), ('.rar', 'fmt_archive'), ('.mds', 'fmt_disc_image'), ('.mdf', 'fmt_disc_image'),
                            ('.nrg', 'fmt_disc_image'), ('.cdt', 'fmt_cdt'), ('.cas', 'fmt_cas'), ('.ndd', 'fmt_ndd'),
                            ('.sgx', 'fmt_sgx')):
            with self.subTest(suffix):
                self.refused_with(self.write('Game' + suffix), key)

    def test_the_refusal_is_an_unrecognised_row_with_its_interface_sentence(self):
        from retrorecomp.batch import identify_all
        item, = identify_all(self.write('Game.fds'))
        self.assertTrue(item.unknown)
        self.assertEqual(item.refusal, 'fmt_fds')
        self.assertEqual(item.error, i18n.STRINGS['fmt_fds'][0])
        self.assertEqual(item.system, '')

    def test_every_sentence_exists_in_the_eight_languages_and_names_its_format(self):
        keys = {entry.key for entry in format_routing.FORMATS.values()}
        self.assertEqual(len(LANGUAGES), 8)
        for key in keys:
            english = i18n.tr(key, 'en')
            for code in LANGUAGES:
                with self.subTest(key=key, language=code):
                    text = i18n.tr(key, code)
                    self.assertTrue(text.strip())
                    if code != 'en':
                        self.assertNotEqual(text, english)
        for code in LANGUAGES:
            self.assertIn('{count}', i18n.STRINGS['fmt_group'][0])
            self.assertIn('7', i18n.tr('fmt_group', code, reason=i18n.tr('fmt_fds', code), count=7))

    def test_the_command_line_says_it_in_the_language_of_the_player(self):
        error = self.refused_with(self.write('Game.fds'), 'fmt_fds')
        self.assertEqual(i18n.log_text(str(error), 'de'), i18n.tr('fmt_fds', 'de'))
        self.assertEqual(i18n.log_text(str(error), 'ja'), i18n.tr('fmt_fds', 'ja'))

    def test_a_machine_that_reads_the_extension_one_day_is_asked_first(self):
        profile = get_profile('nes')
        with mock.patch.object(type(profile), 'extensions', ('.nes', '.fds')):
            self.assertIsNone(format_routing.unread_key(self.write('Game.fds'), '.fds'))
        self.assertEqual(format_routing.unread_key(self.write('Game.fds'), '.fds'), 'fmt_fds')

    def test_the_router_is_first_in_the_stage_and_is_registered_nowhere(self):
        self.assertIs(registry.path_stage()[0], ROUTER)
        self.assertNotIn(ROUTER.id, [profile.id for profile in registry.all_profiles()])

    def test_a_folder_says_one_line_per_format_with_its_number(self):
        for name in ('a.fds', 'b.fds', 'c.fds', 'd.adf', 'e.adz', 'f.crt'):
            self.write(name, folder='games')
        self.write('keep.gb', folder='games')
        logs = []
        roms, games = registry.discover_games(self.root)
        self.assertEqual(len(roms), 7)
        files, notes = queue_import.expand_paths([self.root], lambda key, **values: i18n.tr(key, 'en', **values))
        self.assertEqual([path.name for path in files], ['keep.gb'])
        self.assertEqual(len(notes), 3)
        self.assertTrue(any(i18n.STRINGS['fmt_fds'][0] in line and line.endswith('Skipped: 3.') for line in notes))
        self.assertTrue(any(i18n.STRINGS['fmt_amiga_disk'][0] in line and line.endswith('Skipped: 2.') for line in notes))
        self.assertTrue(any(i18n.STRINGS['fmt_c64'][0] in line and line.endswith('Skipped: 1.') for line in notes))
        self.assertEqual(logs, [])

    def test_a_folder_of_nothing_else_is_not_called_empty(self):
        self.write('a.fds', folder='only')
        files, notes = queue_import.expand_paths([self.root / 'only'], lambda key, **values: i18n.tr(key, 'en', **values))
        self.assertEqual(files, [])
        self.assertEqual(len(notes), 1)
        self.assertNotIn(i18n.tr('import_folder_empty', 'en', folder='only'), notes)

    def test_the_command_line_says_a_folder_once_per_format_in_the_language_asked(self):
        from tests.test_cli import run
        for name in ('a.fds', 'b.fds'):
            self.write(name, folder='roms')
        code, _, error = run('batch', '--rom-dir', self.root / 'roms', '--output', self.root / 'out', '--language', 'de')
        self.assertEqual(code, 2)
        self.assertEqual(error.count(i18n.tr('fmt_fds', 'de')), 1)
        self.assertIn(i18n.tr('fmt_group', 'de', reason=i18n.tr('fmt_fds', 'de'), count=2), error)


class SharedNames(Folder):
    def test_a_tape_of_the_c64_is_not_given_to_the_zx_spectrum(self):
        self.refused_with(self.write('c64.tap', b'C64-TAPE-RAW' + bytes(40)), 'fmt_c64')
        self.assertIsNone(ROUTER.identify_path(self.write('zx.tap', bytes(40)), '.tap', None))

    def test_a_cpc_snapshot_is_not_given_to_the_zx_spectrum(self):
        self.refused_with(self.write('cpc.sna', b'MV - SNA' + bytes(0x100)), 'fmt_cpc_snapshot')
        zx = self.write('zx.sna', bytes(49179))
        self.assertIsNone(ROUTER.identify_path(zx, '.sna', None))

    def test_an_atari_dim_is_not_given_to_the_x68000(self):
        self.refused_with(self.write('atari.dim', b'BB' + bytes(60)), 'fmt_atari_dim')
        self.assertIsNone(ROUTER.identify_path(self.write('x68.dim', bytes(0x400)), '.dim', None))

    def test_a_sufami_turbo_cartridge_is_not_given_to_the_atari_st(self):
        self.refused_with(self.write('turbo.st', format_routing.SUFAMI_TURBO_MAGIC + bytes(0x20000)), 'fmt_sufami')
        self.assertIsNone(ROUTER.identify_path(self.write('disk.st', bytes(737280)), '.st', None))

    def test_a_dsk_is_a_cpc_disk_or_an_msx_disk_or_it_is_said_to_be_neither(self):
        self.assertEqual(profile_for_path(self.write('cpc.dsk', cpc_disk())), get_profile('cpc'))
        self.assertEqual(profile_for_path(self.write('msx720.dsk', msx_disk())), get_profile('msx2plus'))
        self.assertEqual(profile_for_path(self.write('msx360.dsk', msx_disk(368640))), get_profile('msx2plus'))
        plus3 = bytearray(0x400)
        plus3[:8], plus3[0x100:0x10A], plus3[0x115] = b'EXTENDED', b'Track-Info', 9
        for index in range(9):
            plus3[0x118 + 8 * index:0x120 + 8 * index] = bytes((0, 0, index + 1, 2, 0, 0, 0, 2))
        self.refused_with(self.write('plus3.dsk', bytes(plus3)), 'zxs_refused_disk')         # the CPC's signature, the Spectrum +3's sectors
        self.refused_with(self.write('apple.dsk', bytes(143360)), 'fmt_msx_disk')            # an Apple II disk
        self.assertEqual(profile_for_path(self.write('blank.dsk', bytes(737280))), get_profile('msx2plus'))      # a set's disk without a boot sector
        # A disk the player chose MSX2+ for is the MSX2+ reader's, as before.
        self.assertEqual(profile_for_path(self.write('chosen.dsk', bytes(143360)), 'msx2plus'), get_profile('msx2plus'))

    def test_di1_and_di2_are_the_msx_raw_disk_under_other_names(self):
        for suffix in ('.di1', '.di2'):
            with self.subTest(suffix):
                path = self.write('Game' + suffix, msx_disk())
                profile = profile_for_path(path)
                self.assertEqual(profile, get_profile('msx2plus'))
                disks = profile.read_rom(path)
                self.assertEqual(disks.sha256, hashlib.sha256(msx_disk()).hexdigest())
        self.refused_with(self.write('Other.di1', bytes(143360)), 'fmt_msx_disk')
        playlist = self.write('Set.m3u', b'# set\nGame.di1\nGame.di2\n')
        self.assertEqual(profile_for_path(playlist), get_profile('msx2plus'))


class Aliases(Folder):
    def test_swc_is_read_like_smc_whatever_its_container(self):
        profile = get_profile('snes')
        swc = self.write('Game.swc', bytes(512) + snes())
        smc = self.write('Game.smc', bytes(512) + snes())
        self.assertEqual(profile_for_path(swc), profile)
        self.assertEqual(profile.read_rom(swc).sha256, profile.read_rom(smc).sha256)
        self.assertIn(swc, registry.discover_games(self.root)[0])
        with self.assertRaises(ConsoleMismatchError):
            profile_for_path(swc, 'md')

    def test_lzh_is_the_same_archive_as_lha(self):
        with mock.patch('retrorecomp.amiga.converter_available', return_value=True):
            lha = self.write('Game.lha', amiga_install('Game.Slave'))
            lzh = self.write('Game.lzh', amiga_install('Game.Slave'))
            self.assertEqual(profile_for_path(lzh), profile_for_path(lha))
            self.assertEqual(get_profile('amiga').read_rom(lzh).sha256, get_profile('amiga').read_rom(lha).sha256)


class NintendoZip(Folder):
    def setUp(self):
        super().setUp()
        patcher = mock.patch('retrorecomp.n64.converter_available', return_value=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def zip(self, name: str, **members: bytes) -> Path:
        path = self.root / name
        with zipfile.ZipFile(path, 'w') as bundle:
            for member, data in members.items():
                bundle.writestr(member.replace('_', '.'), data)
        return path

    def test_a_cartridge_in_a_zip_is_the_same_game_as_the_loose_file(self):
        big = n64_image()
        loose = self.write('Game.z64', big)
        profile = profile_for_path(loose)
        for order, member in (('z64', 'Game.z64'), ('v64', 'Game.v64'), ('n64', 'Game.n64')):
            with self.subTest(order):
                archive = self.zip(f'{order}.zip', **{member.replace('.', '_'): as_order(big, order)})
                self.assertIs(profile_for_path(archive), profile)
                rom = profile.read_rom(archive)
                self.assertEqual(rom.sha256, profile.read_rom(loose).sha256)
                self.assertEqual((rom.path, rom.title), (archive, 'Game'))    # read in memory, named after the image
                self.assertEqual(rom.data(), big)
        self.assertEqual(sorted(path.name for path in self.root.iterdir() if path.suffix == '.zip'), ['n64.zip', 'v64.zip', 'z64.zip'])

    def unpacked_files(self) -> list[str]:
        root = data_directory() / n64.CACHE_FOLDER
        return sorted(path.name for path in root.rglob('*') if path.is_file() and path.name != 'entry.lock') if root.is_dir() else []

    def test_dropping_zipped_cartridges_writes_nothing(self):
        archives = [self.zip(f'{letter}.zip', Game_z64=n64_image(code=f'N{letter}XE'.encode())) for letter in 'ABCDE']
        for archive in archives:
            self.assertEqual(identify(archive).system, 'n64')
        self.assertEqual(self.unpacked_files(), [])

    def test_a_conversions_copy_is_removed_and_a_killed_runs_is_swept(self):
        big = n64_image()
        rom = n64.read_input(self.zip('one.zip', Game_v64=as_order(big, 'v64')))
        other = n64.read_input(self.zip('two.zip', Other_z64=big))
        with self.assertRaises(KeyError), n64.cartridge_file(rom) as written:
            self.assertEqual((written.name, written.read_bytes()), ('Game.v64', as_order(big, 'v64')))
            with n64.cartridge_file(other):                  # a second conversion beside it leaves the first one's file
                n64.clean_leftovers()
                self.assertEqual(self.unpacked_files(), ['Game.v64', 'Other.z64'])
            raise KeyError('the conversion failed')
        self.assertEqual(self.unpacked_files(), [])
        killed = data_directory() / n64.CACHE_FOLDER / 'killed'
        killed.mkdir(parents=True)
        (killed / 'Left.z64').write_bytes(big)
        n64.clean_leftovers()
        self.assertFalse(killed.exists())

    def test_a_zip_of_two_images_or_of_something_else_is_not_claimed(self):
        big = n64_image()
        two = self.zip('two.zip', A_z64=big, B_z64=big)
        self.assertIsNone(get_profile('n64').identify_path(two, '.zip', None))
        junk = self.zip('junk.zip', A_z64=bytes(0x101000))
        self.assertIsNone(get_profile('n64').identify_path(junk, '.zip', None))
        readme = self.zip('text.zip', README_txt=b'hello')
        self.assertIsNone(get_profile('n64').identify_path(readme, '.zip', None))
        self.assertFalse(n64.recognise(self.root / 'absent.zip'))

    def test_the_video_mode_of_a_zipped_cartridge_follows_its_country(self):
        pal = self.zip('pal.zip', Game_z64=n64_image(code=b'NXXP'))
        self.assertEqual(get_profile('n64').default_video_mode(pal), 'pal')


class Playlists(Folder):
    def psx_disc(self, name: str = 'disc') -> Path:
        sectors, _ = psx_fixtures.user_sectors()
        data = b''.join(psx_fixtures.raw_sector(index, sector) for index, sector in enumerate(sectors))
        (self.root / f'{name}.bin').write_bytes(data)
        sheet = self.root / f'{name}.cue'
        sheet.write_text(f'FILE "{name}.bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n', encoding='ascii')
        return sheet

    def test_a_playstation_playlist_is_the_playstations_and_not_the_x68000s(self):
        first, second = self.psx_disc('one'), self.psx_disc('two')
        playlist = self.write('Game.m3u', f'# two discs\n{first.name}\n{second.name}\n'.encode())
        self.assertIs(profile_for_path(playlist), get_profile('psx'))
        rom = get_profile('psx').read_rom(playlist)
        self.assertEqual(len(rom.discs), 2)

    def test_a_playlist_names_the_file_it_lists_that_is_missing(self):
        first = self.psx_disc('one')
        playlist = self.write('Game.m3u', f'{first.name}\nGone Disc 2.cue\n'.encode())
        with self.assertRaises(UnsupportedConsoleError) as caught:
            profile_for_path(playlist)
        self.assertIn('Gone Disc 2.cue', str(caught.exception))
        self.assertNotIn('X68000', str(caught.exception))

    def test_a_playlist_of_a_disc_nobody_reads_says_so_instead_of_the_x68000s_sentence(self):
        sheet = self.write('mystery.cue', b'FILE "mystery.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n')
        self.write('mystery.bin', bytes(2352 * 4))
        with self.assertRaises(UnsupportedConsoleError) as caught:
            profile_for_path(self.write('Odd.m3u', f'{sheet.name}\n'.encode()))
        self.assertNotIn('X68000', str(caught.exception))

    def test_a_playlist_of_an_unread_format_says_the_format(self):
        self.write('disk.adf')
        self.refused_with(self.write('Amiga.m3u', b'disk.adf\n'), 'fmt_amiga_disk')

    def test_the_playlists_of_disk_machines_keep_their_owners(self):
        self.write('a.dsk', msx_disk())
        self.assertEqual(profile_for_path(self.write('Msx.m3u', b'a.dsk\n')), get_profile('msx2plus'))
        with mock.patch.object(type(get_profile('x68')), 'available', lambda self: True), \
                mock.patch('retrorecomp.x68000.developer_available', return_value=True):
            self.write('x.xdf', bytes(1261568))
            self.assertEqual(profile_for_path(self.write('X.m3u', b'x.xdf\n')), get_profile('x68'))

    def test_a_saturn_playlist_goes_to_the_saturn_and_a_mega_cd_one_is_said_not_to_be_read_yet(self):
        saturn_cue = saturn_fixtures.write_disc(self.root, 'saturn', saturn_fixtures.header())
        with mock.patch.object(type(SEGA_SATURN), 'available', lambda self: True):
            self.assertIs(profile_for_path(self.write('Saturn.m3u', f'{saturn_cue.name}\n'.encode())), SEGA_SATURN)
        megacd_bin = self.write('mcd.bin', b''.join(megacd_raw(megacd_boot() if n == 0 else bytes([n]) * 2048, n) for n in range(MEGACD_SECTORS)))
        sheet = self.write('mcd.cue', b'FILE "mcd.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n')
        with mock.patch.object(type(MEGA_CD), 'available', lambda self: True):
            with self.assertRaises(UnsupportedConsoleError) as caught:
                profile_for_path(self.write('Mcd.m3u', f'{sheet.name}\n'.encode()))
        self.assertIn('not read yet', str(caught.exception))
        self.assertTrue(megacd_bin.is_file())

    def test_a_machine_that_lists_m3u_reads_playlists(self):
        self.assertTrue(format_routing.reads_playlists(get_profile('psx')))
        self.assertTrue(format_routing.reads_playlists(SEGA_SATURN))
        self.assertFalse(format_routing.reads_playlists(MEGA_CD))


class RawDiscs(Folder):
    def setUp(self):
        super().setUp()
        for profile in (SEGA_SATURN, MEGA_CD):
            patcher = mock.patch.object(type(profile), 'available', lambda self: True)
            patcher.start()
            self.addCleanup(patcher.stop)

    def saturn_raw(self, name: str) -> bytes:
        return b''.join(saturn_fixtures.raw_sector(n, s) for n, s in enumerate(saturn_fixtures.user_sectors(saturn_fixtures.header())))

    def test_a_raw_saturn_image_is_claimed_by_its_header_sector(self):
        data = self.saturn_raw('x')
        for name in ('Game.bin', 'Game.img'):
            with self.subTest(name):
                path = self.write(name, data)
                self.assertIs(profile_for_path(path), SEGA_SATURN)
                self.assertEqual(SEGA_SATURN.read_rom(path).identity.header.product, 'T-00000')
        # The same sectors under a CloneCD control file.
        ccd = self.write('Game.ccd', b'[CloneCD]\nVersion=3\n[Entry 0]\nPoint=0x01\nPLBA=0\nControl=0x04\n[TRACK 1]\nMODE=1\n')
        self.assertIs(profile_for_path(ccd), SEGA_SATURN)

    def test_a_raw_image_of_another_machine_or_a_cartridge_is_not_the_saturns(self):
        sectors, _ = psx_fixtures.user_sectors()
        psx = self.write('psx.bin', b''.join(psx_fixtures.raw_sector(i, s) for i, s in enumerate(sectors)))
        self.assertIs(profile_for_path(psx), get_profile('psx'))
        self.assertIsNone(SEGA_SATURN.identify_path(self.write('card.bin', n64_image(size=0x20000)), '.bin', None))
        self.assertIsNone(SEGA_SATURN.identify_path(self.write('odd.img', bytes(2352 * 3)), '.img', None))
        self.assertIsNone(MEGA_CD.identify_path(self.write('card2.bin', bytes(0x8000)), '.bin', None))

    def test_a_raw_mega_cd_image_is_claimed_by_its_boot_sector(self):
        data = b''.join(megacd_raw(megacd_boot() if n == 0 else bytes([n]) * 2048, n) for n in range(MEGACD_SECTORS))
        for name in ('Disc.bin', 'Disc.img'):
            with self.subTest(name):
                path = self.write(name, data)
                self.assertIs(profile_for_path(path), MEGA_CD)
                self.assertEqual(MEGA_CD.read_rom(path).identity.zone, 'us')

    def test_the_two_machines_do_not_claim_each_others_raw_image(self):
        mega = self.write('m.bin', b''.join(megacd_raw(megacd_boot() if n == 0 else bytes([n]) * 2048, n) for n in range(MEGACD_SECTORS)))
        saturn = self.write('s.bin', self.saturn_raw('s'))
        self.assertIsNone(SEGA_SATURN.identify_path(mega, '.bin', None))
        self.assertIsNone(MEGA_CD.identify_path(saturn, '.bin', None))


def coleco_cartridge(magic: bytes = b'\xaa\x55', start: int = 0x8024, size: int = 0x2000) -> bytes:
    """An authored ColecoVision header: the word the BIOS reads and the game's start address at 800Ah, over zeros."""
    data = bytearray(size)
    data[0:2] = magic
    data[0x0A:0x0C] = start.to_bytes(2, 'little')
    return bytes(data)


def header(size: int, at: int, value: bytes) -> bytes:
    data = bytearray(size)
    data[at:at + len(value)] = value
    return bytes(data)


class ColecoDumps(Folder):
    """A `.bin` is many machines': the ColecoVision's is told by its bytes, in any folder, and nobody else's is taken."""

    def system(self, path: Path, chosen: str | None = None) -> str:
        return identify(path, chosen).system

    def test_a_dump_in_any_folder_is_read_by_its_header(self):
        for folder in ('', 'Coleco - ColecoVision', 'colecovision/A-F'):
            for magic in (b'\xaa\x55', b'\x55\xaa'):
                for suffix in ('.bin', '.rom'):
                    with self.subTest(folder=folder, magic=magic, suffix=suffix):
                        path = self.write(f'game{suffix}', coleco_cartridge(magic), folder)
                        self.assertEqual(self.system(path), 'coleco')
                        self.assertEqual(self.system(path, 'coleco'), 'coleco')

    def test_the_bin_and_the_col_of_the_same_bytes_are_one_game(self):
        data = coleco_cartridge()
        items = [identify(self.write(name, data)) for name in ('Game.col', 'Game.bin')]
        packed = self.root / 'Game.zip'
        with zipfile.ZipFile(packed, 'w') as bundle:
            bundle.writestr('Game.bin', data)
        items.append(identify(packed))
        self.assertEqual({(item.system, item.sha256, item.title, item.key) for item in items},
                         {('coleco', hashlib.sha256(data).hexdigest(), 'Game', items[0].key)})

    def test_the_other_machines_that_take_a_bin_keep_theirs(self):
        cases = {'md': header(0x8000, 0x100, b'SEGA MEGA DRIVE '), 'sms': header(0x8000, 0x7FF0, b'TMR SEGA')[:-1] + b'\x4c',
                 'msx': header(0x4000, 0, b'AB\x10\x40')}
        for system, data in cases.items():
            with self.subTest(system=system):
                self.assertEqual(self.system(self.write(f'{system}.bin', data)), system)
        # A folder or a choice that names another console keeps its say over a ColecoVision header.
        self.assertEqual(self.system(self.write('game.bin', coleco_cartridge(), 'sg1000')), 'sg1000')
        self.assertEqual(self.system(self.write('game.bin', coleco_cartridge()), 'sms'), 'sms')
        self.assertIsNone(ROUTER.identify_path(self.write('game.bin', coleco_cartridge()), '.bin', 'sg1000'))

    def test_what_is_not_a_cartridge_is_not_taken(self):
        refused = {'no header word (the BIOS begins so)': header(0x2000, 0, b'\x31\xb9\x73'),
                   'a start address outside the cartridge': coleco_cartridge(start=0x1234),
                   'a start address beyond its end': coleco_cartridge(start=0xA000),
                   'too large for the window': coleco_cartridge(size=0x10000),
                   'not whole kilobytes': coleco_cartridge() + b'\0',
                   'a raw CD track': (b'\0' + b'\xff' * 10 + b'\0' + bytes(2340)) * 8}
        for what, data in refused.items():
            with self.subTest(what):
                path = self.write('other.bin', data)
                self.assertIsNone(ROUTER.identify_path(path, '.bin', None))
                self.assertNotEqual(self.system(path), 'coleco')
        two = self.root / 'two.zip'
        with zipfile.ZipFile(two, 'w') as bundle:
            bundle.writestr('a.bin', coleco_cartridge())
            bundle.writestr('b.bin', coleco_cartridge())
        self.assertIsNone(ROUTER.identify_path(two, '.zip', None))
        self.assertIsNone(ROUTER.identify_path(self.write('damaged.zip', b'PK\x03\x04 not a zip'), '.zip', None))


if __name__ == '__main__':
    unittest.main()
