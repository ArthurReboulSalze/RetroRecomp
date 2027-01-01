"""A whole folder dropped in bulk, with the machines in development opened as they will be at the next release.

The measure of 3 December 2026 (.build/bulk-detection/REPORT.md) ran the identification path of a dropped folder over the owner's
library with every profile opened. This module pins what it showed, with files authored here (no ROM, no BIOS, nothing from a
library): one mixed folder holds one sample of every machine, the new ones included, and each sample must have exactly one
claimant, the right one. Fixtures are the ones of each machine's own tests.
"""
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch
import hashlib
import tempfile
import unittest
import zipfile
import zlib

from retrorecomp import (cps1_catalogue, cps2_catalogue, gx400_catalogue, konami_catalogue, mitchell_catalogue, sys16_catalogue, sys18_catalogue,
                         sys24_catalogue, sys32_catalogue, xboard_catalogue, yboard_catalogue)
from retrorecomp.queue_import import expand_paths
from retrorecomp.systems import UnsupportedConsoleError, get_profile, profile_for_path, registry
from retrorecomp.systems.registry import discover_games

from tests import test_cdi_disc as cdi_fixtures
from tests import test_pcecd_disc as pcecd_fixtures
from tests import test_psx_disc as psx_fixtures
from tests import test_amiga_cd32_disc as cd32_fixtures
from tests import test_saturn_disc as saturn_fixtures
from tests.test_amiga_profile import install as amiga_install
from tests.test_auto_detection import (coleco_cartridge, cpc_disk, gb_header, iso_volume, msx_cartridge, sega_header)
from tests.test_console16 import md, snes
from tests.test_gba_profile import synthetic_cartridge
from tests.test_megacd import Discs, boot_sector
from tests.test_n64_profile import image as n64_image
from tests.test_nes import cartridge as nes_cartridge
from tests.test_pc_engine import card as pce_card
from tests.test_s32x_profile import image as s32x_image
from tests.test_x68000_identification import d88_header
from tests.test_zx_spectrum import BANKS, z80_v1
from tools.gamewatch_selftest import archive as mgw_archive

# The ten machines in development at the time of writing (registry.in_development): each gets `available` true here only.
NEW = ('s32x', 'megacd', 'cdi', 'sys16', 'sys18', 'sys24', 'xboard', 'yboard', 'sys32', 'konami', 'gx400', 'mitchell', 'c64', 'cd32', 'cdtv', 'saturn', 'gnw')
# The catalogue each romset machine reads (the catalogue of the machine, never a file of a library).
CATALOGUES = {'sys16': sys16_catalogue, 'sys18': sys18_catalogue, 'sys24': sys24_catalogue, 'xboard': xboard_catalogue,
              'yboard': yboard_catalogue, 'sys32': sys32_catalogue, 'konami': konami_catalogue, 'gx400': gx400_catalogue, 'mitchell': mitchell_catalogue,
              'cps1': cps1_catalogue, 'cps2': cps2_catalogue}
# Machines whose sample is not in the mixed folder: a folder, or a set of files that only its own tests build.
NOT_SAMPLED = {'scummvm': 'a game folder or an archive of an engine; tests/test_scummvm_export.py'}


# Two pairs of published machines that both read the same file, the first asked settling it (their path orders): an Amiga 500 install
# in an Amiga 1200 folder, a CPC disk (a raw disk is the MSX2+'s). A machine in development is in none of them.
DECLARED_OVERLAPS = {('a1200', 'amiga'), ('cpc', 'msx2plus')}


def blob(seed: str, size: int = 2048) -> bytes:
    return (hashlib.sha256(seed.encode()).digest() * (size // 32 + 1))[:size]


def arcade_game(machine: str) -> dict:
    """One invented set of a catalogue: two program ROMs and a graphics ROM, named and filled after the machine, so that no two
    machines share a single CRC (the shape of the sets of tests/test_sys16.py)."""
    def load(name, offset):
        data = blob(f'{machine}/{name}')
        return {'op': 'load16_byte', 'name': name, 'offset': offset, 'bytes': len(data), 'crc32': zlib.crc32(data),
                'sha1': hashlib.sha1(data).hexdigest()}
    return {'set': f'{machine}game', 'parent': '', 'title': machine.title() + ': The Game', 'company': 'Authored', 'support': 'phase1',
            'reason': '', 'rotation': 0, 'board': 'authored', 'mapper': 'none', 'input': 'x', 'machine': machine,
            'regions': [{'tag': 'maincpu', 'bytes': 0x2000, 'erase': None, 'loads': [load('p1', 0), load('p2', 1)]},
                        {'tag': 'tiles', 'bytes': 0x1000, 'erase': None, 'loads': [load('gfx', 0)]}]}


GAMES = {machine: arcade_game(machine) for machine in CATALOGUES}


def romset(path: Path, machine: str, names=('p1', 'p2', 'gfx')) -> Path:
    with zipfile.ZipFile(path, 'w') as archive:
        for name in names:
            archive.writestr(name, blob(f'{machine}/{name}'))
    return path


class MixedFolder(Discs):
    """One folder, one sample of every machine. `self.root` is the dropped folder; `self.expected` maps a file to its machine."""

    developer_only_off = False

    def setUp(self):
        super().setUp()
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        for machine in NEW:
            profile = get_profile(machine)
            self.stack.enter_context(patch.object(type(profile), 'available', lambda self: True))
            if self.developer_only_off:
                self.stack.enter_context(patch.object(type(profile), 'developer_only', False))
        self.stack.enter_context(patch('retrorecomp.atarist.converter_available', return_value=True))
        for machine, module in CATALOGUES.items():
            self.stack.enter_context(patch.object(module, 'games', lambda machine=machine: [GAMES[machine]]))
        self.expected = {}
        self.build()

    def put(self, relative: str, data: bytes, machine: str) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        self.expected[path] = machine
        return path

    def build(self):
        root = self.root
        # cartridges and disks of the machines in the registry before this release
        self.put('sms.sms', sega_header(4), 'sms')
        self.put('gg.gg', sega_header(7), 'gg')
        self.put('game.gb', gb_header(0x00), 'gb')
        self.put('game.gbc', gb_header(0xC0), 'gbc')
        self.put('game.nes', nes_cartridge(), 'nes')
        self.put('game.md', md(), 'md')
        self.put('game.sfc', snes(), 'snes')
        self.put('game.pce', pce_card(16), 'pce')
        self.put('game.gba', synthetic_cartridge(), 'gba')
        self.put('game.z64', n64_image(), 'n64')
        self.put('msx1/game.rom', msx_cartridge(), 'msx')
        self.put('msx2/game.rom', msx_cartridge(), 'msx2')
        self.put('msx2+/game.rom', msx_cartridge(), 'msx2plus')
        self.put('game.sg', bytes(0x8000), 'sg1000')
        self.put('game.col', coleco_cartridge(), 'coleco')
        self.put('game.dsk', cpc_disk(), 'cpc')
        self.put('game.st', b'\x01' * 32, 'atarist')
        self.put('game.d88', d88_header(0x20), 'x68')
        self.put('game.z80', z80_v1(BANKS), 'zxs')
        self.put('game.mgw', mgw_archive({'main.bs': b'a', 'unit1.bs': b'b', 'a.rle': b'c'}), 'gnw')
        self.put('c64/game.d64', bytes(174848), 'c64')       # a 35-track D64, the 1541's disk (developer-only machine)
        with zipfile.ZipFile(root / 'c64/set.zip', 'w') as archive:
            archive.writestr('Disk 1.d64', bytes(174848))
        self.expected[root / 'c64/set.zip'] = 'c64'
        self.put('amiga500/game.lha', amiga_install('Game.Slave'), 'amiga')
        self.put('amiga1200/game.lha', amiga_install('Game.Slave'), 'a1200')
        # arcade romsets: the published ones (CPS-1, CPS-2, Neo Geo) and the machines in development, one set each
        for machine in ('cps1', 'cps2', 'sys16', 'sys18', 'sys24', 'xboard', 'yboard', 'sys32', 'konami', 'gx400', 'mitchell'):
            self.expected[romset(root / f'{machine}game.zip', machine)] = machine
        with zipfile.ZipFile(root / 'ngame.zip', 'w') as archive:
            for name in ('ngame-p1.bin', 'ngame-c1.bin', 'ngame-m1.bin'):
                archive.writestr(name, blob(name))
        self.expected[root / 'ngame.zip'] = 'ng'
        # the machines in development: a cartridge, three kinds of disc
        self.put('game.32x', bytes(s32x_image()), 's32x')
        self.expected[self.disc('megacdgame')] = 'megacd'
        self.expected[cdi_fixtures.write_cue(root, cdi_fixtures.label(), name='cdigame')] = 'cdi'
        self.expected[pcecd_fixtures.write_cue(root, name='pcecdgame')] = 'pcecd'
        sectors, _ = psx_fixtures.user_sectors()
        (root / 'psxgame.bin').write_bytes(b''.join(psx_fixtures.raw_sector(n, user) for n, user in enumerate(sectors)))
        (root / 'psxgame.cue').write_text('FILE "psxgame.bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n', encoding='ascii')
        self.expected[root / 'psxgame.cue'] = 'psx'
        cd32_track = cd32_fixtures.user_sectors()
        (root / 'cd32game.bin').write_bytes(b''.join(cd32_fixtures.raw_sector(n, user) for n, user in enumerate(cd32_track)))
        (root / 'cd32game.cue').write_text('FILE "cd32game.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n', encoding='ascii')
        self.expected[root / 'cd32game.cue'] = 'cd32'
        self.put('cd32chd.chd', cd32_fixtures.chd_bytes([('MODE1', cd32_track)]), 'cd32')
        self.put('cd32iso.iso', b''.join(cd32_track), 'cd32')
        self.put('cdtviso.iso', b''.join(cd32_fixtures.user_sectors(root=(b'CDTV.TM;1',))), 'cdtv')
        self.expected[saturn_fixtures.write_disc(root, 'saturngame', saturn_fixtures.header())] = 'saturn'
        # the same discs in the other containers: a CHD (CD-i, PC Engine CD) and a cooked ISO (Mega-CD, PC Engine CD, PlayStation)
        self.expected[cdi_fixtures.write_chd(root, cdi_fixtures.label(), name='cdichd')] = 'cdi'
        pcecd_fixtures.write_chd_v5(root / 'pcecdchd.chd', pcecd_fixtures.Layout(), None)
        self.expected[root / 'pcecdchd.chd'] = 'pcecd'
        self.put('megacdiso.iso', b''.join(boot_sector() if n == 0 else bytes([n]) * 2048 for n in range(20)), 'megacd')
        pcecd_fixtures.write_iso(root / 'pcecdiso.iso')
        self.expected[root / 'pcecdiso.iso'] = 'pcecd'
        self.put('psxiso.iso', b''.join(user.ljust(2048, bytes(1)) for user in sectors), 'psx')

    def claimants(self, path: Path) -> list:
        found = []
        for profile in registry.path_stage():
            try:
                if profile.identify_path(path, path.suffix.casefold(), None) is not None:
                    found.append(profile.id)
            except UnsupportedConsoleError:
                found.append(profile.id + ' (refused)')
        return found


class OneClaimantChecks:
    def test_every_machine_has_a_sample_and_no_registered_machine_is_forgotten(self):
        sampled = set(self.expected.values())
        known = {profile.id for profile in registry.all_profiles()}
        self.assertEqual(known - sampled - set(NOT_SAMPLED), set(), 'a machine without a sample in the mixed folder')
        self.assertEqual(sampled - known, set())

    def test_the_walk_lists_every_sample_the_new_machines_included(self):
        listed = set(discover_games(self.root)[0])
        for path, machine in self.expected.items():
            with self.subTest(path.name):
                self.assertIn(path, listed, machine)

    def test_each_sample_is_claimed_by_its_machine_and_by_no_other(self):
        for path, machine in self.expected.items():
            with self.subTest(path.name):
                path_claims = self.claimants(path)
                if tuple(path_claims) in DECLARED_OVERLAPS:
                    path_claims = path_claims[:1]
                self.assertLessEqual(len(path_claims), 1, f'{path.name} is claimed by {path_claims}')
                if path_claims:
                    self.assertEqual(path_claims, [machine])
                self.assertEqual(profile_for_path(path).id, machine)

    def test_the_tracks_of_a_sheet_are_not_rows_of_their_own(self):
        # The sheet is the disc. Every disc machine writes its tracks beside it: a PC Engine CD of three tracks was four rows, three of
        # them "no recognized cartridge header".
        (self.root / 'bios_CD_U.bin').write_bytes(bytes(0x20000))       # a BIOS beside the games stays what it is: listed, then refused
        (self.root / 'lone.bin').write_bytes(bytes(0x20000))
        (self.root / 'rip.ccd').write_text('[CloneCD]\nVersion=3\n', encoding='ascii')
        (self.root / 'rip.img').write_bytes(bytes(0x20000))
        names = {path.name for path in discover_games(self.root)[0]}
        for stem in ('megacdgame', 'cdigame', 'pcecdgame', 'psxgame', 'cd32game'):
            self.assertIn(stem + '.cue', names)
        self.assertFalse({name for name in names if name.endswith('.bin') and name not in ('bios_CD_U.bin', 'lone.bin')}, names)
        self.assertNotIn('rip.img', names)
        self.assertTrue({'bios_CD_U.bin', 'lone.bin', 'rip.ccd'} <= names, names)
        for name in ('bios_CD_U.bin', 'lone.bin'):
            with self.assertRaises(UnsupportedConsoleError):
                profile_for_path(self.root / name)


class OneClaimantTests(OneClaimantChecks, MixedFolder):
    """The machines in development are opened (`available`), still developer only as in the registry today."""


class OneClaimantWhenListedTests(OneClaimantChecks, MixedFolder):
    """The same folder once the machines are listed like the others (`developer_only` false): the extension stage then asks them too."""
    developer_only_off = True

    def test_a_zipped_32x_cartridge_is_the_32xs(self):
        # Only once the machine is listed: opened but still developer only (the X68000's state), the extension stage does not ask it
        # and a zip of a `.32x` is "unknown console in ZIP" (measured 3 December 2026: the library's .32x are all loose files).
        path = self.root / 'zipped.zip'
        with zipfile.ZipFile(path, 'w') as archive:
            archive.writestr('zipped.32x', bytes(s32x_image()))
        self.assertEqual(profile_for_path(path).id, 's32x')


class DiscScanTests(MixedFolder):
    """The discs of the folder dropped as their files, then scanned again as the window does when it opens (a player's 12 CD-i discs
    of 121 files, 16 December 2026)."""

    def test_a_drop_of_every_file_hides_the_tracks_its_sheets_name(self):
        files = sorted(path for path in self.root.iterdir() if path.is_file())
        names = {path.name for path in expand_paths(files, lambda key, **values: key)[0]}
        for stem in ('megacdgame', 'cdigame', 'pcecdgame', 'psxgame', 'cd32game'):
            self.assertIn(stem + '.cue', names)
        self.assertNotIn('psxgame.bin', names)
        self.assertEqual(sorted(path.name for path in files if path.name not in names and path.suffix != '.bin'), [])
        lone = [self.root / 'psxgame.bin']
        self.assertEqual(expand_paths(lone, lambda key, **values: key)[0], lone, 'a track given without its sheet stays a row')
        rip = [self.root / f'rip{suffix}' for suffix in ('.ccd', '.img', '.sub')]
        (self.root / 'rip.ccd').write_text('[CloneCD]\nVersion=3\n', encoding='ascii')
        for path in rip[1:]:
            path.write_bytes(bytes(2352))
        self.assertEqual(expand_paths(rip, lambda key, **values: key)[0], rip[:1], 'a CloneCD set is its control file')

    def test_a_disc_scanned_again_is_named_without_reading_it(self):
        from retrorecomp import batch, disc_digests
        datas = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))     # never in the discs' folder: its date is a raw image's key
        self.stack.enter_context(patch.object(disc_digests, '_store', side_effect=lambda name=disc_digests.NAME: datas / name))
        self.stack.enter_context(patch.object(disc_digests, '_cache', {}))
        self.stack.callback(disc_digests.flush)
        self.stack.enter_context(patch.object(disc_digests, 'fast_digest', return_value=None))
        discs = {path: machine for path, machine in self.expected.items()
                 if 'disc' in get_profile(machine).media_kinds and path.suffix in ('.cue', '.iso')}
        self.assertEqual(set(discs.values()), {'megacd', 'cdi', 'pcecd', 'psx', 'cd32', 'cdtv', 'saturn'})
        first = {path: batch.identify_all(path)[0] for path in discs}
        with patch.object(batch, 'profile_for_path', side_effect=AssertionError('read again')), \
                patch.object(batch, 'read_source', side_effect=AssertionError('read again')):
            again = {path: batch.identify_all(path)[0] for path in discs}
        for path, machine in discs.items():
            with self.subTest(path.name):
                self.assertEqual(first[path].system, machine, first[path].error)
                self.assertEqual((again[path].system, again[path].sha256, again[path].size, again[path].video_hint, again[path].title),
                                 (first[path].system, first[path].sha256, first[path].size, first[path].video_hint, first[path].title))


class NotGamesTests(MixedFolder):
    """What sits among the games in a library and is none: the parents that only hold shared files, the firmware, the half sets."""

    def archive(self, name: str, members: dict) -> Path:
        path = self.root / name
        with zipfile.ZipFile(path, 'w') as bundle:
            for member, data in members.items():
                bundle.writestr(member, data)
        return path

    def test_the_device_and_firmware_archives_are_claimed_by_no_machine(self):
        # neogeo.zip, qsound.zip and the Mega-CD boot ROM sit in the same folders as the games (fbneo and mame hold them all).
        for name, members in (('neogeo.zip', {'sp-s2.sp1': blob('bios'), 'sm1.sm1': blob('z80'), '000-lo.lo': blob('lo')}),
                              ('qsound.zip', {'dl-1425.bin': blob('dsp'), 'qsound.bin': blob('rom')}),
                              ('segacd.zip', {'bios_CD_U.bin': blob('cd', 0x20000)})):
            path = self.archive(name, members)
            with self.subTest(name):
                self.assertEqual(self.claimants(path), [])
                # Refused, never claimed. Two members with a cartridge name (.bin) make it a ValueError ("exactly one supported
                # cartridge"), an invalid row where a lone one gives an unknown console (the measure: 666 of the 1,844 sets of fbneo).
                with self.assertRaises((UnsupportedConsoleError, ValueError)):
                    profile_for_path(path)

    def test_a_romset_with_one_program_rom_only_is_not_claimed(self):
        # The rule of every board is two program ROMs of one set: a split clone that holds one of them is left alone, never guessed.
        for machine in ('sys16', 'xboard', 'konami'):
            path = romset(self.root / f'half-{machine}.zip', machine, names=('p1', 'gfx'))
            with self.subTest(machine):
                self.assertEqual(self.claimants(path), [])

    def test_a_romset_that_fits_two_boards_goes_to_the_first_asked_and_says_so_nowhere(self):
        # No romset of MAME or FBNeo does this (the catalogues share not one program ROM between the new machines: measured on
        # 3 December 2026), so the order is only pinned: yboard, xboard, sys24, ... sys16 by `identify.path_order`.
        members = {}
        for machine in ('sys16', 'xboard'):
            for name in ('p1', 'p2', 'gfx'):
                members[f'{machine}-{name}'] = blob(f'{machine}/{name}')
        path = self.archive('both.zip', members)
        self.assertEqual(self.claimants(path), ['xboard', 'sys16'])
        self.assertEqual(profile_for_path(path).id, 'xboard')


if __name__ == '__main__':
    unittest.main()
