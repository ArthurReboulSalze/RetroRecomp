"""The Mega-CD, stage 1: disc and BIOS identification, zone rule, profile and report skeleton, on discs and BIOS files the test builds itself (no
commercial disc, no console BIOS, no engine, no compiler)."""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from retrorecomp import firmware_search, megacd, megacd_bios, megacd_conversion, megacd_disc, megacd_engine, megacd_routes, report_schema, upstreams  # noqa: E402
from retrorecomp.core import ConversionError  # noqa: E402
from retrorecomp.systems import ALL_PROFILES, PROFILES, UnsupportedConsoleError, get_profile, profile_for_path, registry  # noqa: E402

SYNC = b'\x00' + b'\xff' * 10 + b'\x00'
SECTORS = 20


def boot_sector(mark: int = 0x7a, system: bytes = b'SEGADISCSYSTEM  ', header_region: bytes = b'U', devices: bytes = b'J') -> bytes:
    data = bytearray(2048)
    data[0:16] = system
    data[0x100:0x110] = b'SEGA GENESIS    '
    data[0x180:0x190] = b'GM AUTHORED-00  '
    data[0x190:0x1a0] = devices.ljust(16)
    data[0x1f0:0x1f0 + len(header_region)] = header_region
    data[0x20b] = mark
    return bytes(data)


def raw_sector(user: bytes, lba: int, mode: int = 1) -> bytes:
    bcd = lambda value: value // 10 << 4 | value % 10  # noqa: E731
    msf = lba + 150
    return SYNC + bytes([bcd(msf // 4500), bcd(msf // 75 % 60), bcd(msf % 75), mode]) + user.ljust(2336, b'\0')


class Discs(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def disc(self, name='Authored', mark=0x7a, system=b'SEGADISCSYSTEM  ', header_region=b'U', cue_mode='MODE1/2352', audio=True, devices=b'J') -> Path:
        """A CUE sheet with one data track and, unless said, one CD audio track."""
        first = boot_sector(mark, system, header_region, devices)
        data = b''.join(raw_sector(first if n == 0 else bytes([n]) * 2048, n) for n in range(SECTORS))
        (self.root / f'{name}.bin').write_bytes(data + (bytes(2352 * 10) if audio else b''))
        sheet = f'FILE "{name}.bin" BINARY\n  TRACK 01 {cue_mode}\n    INDEX 01 00:00:00\n'
        if audio:
            sheet += f'  TRACK 02 AUDIO\n    INDEX 01 00:00:{SECTORS:02d}\n'
        path = self.root / f'{name}.cue'
        path.write_text(sheet, encoding='ascii')
        return path

    def bios(self, region: str, name=None) -> tuple[Path, megacd_bios.KnownBios]:
        data = hashlib.sha256(region.encode()).digest() * (megacd_bios.BIOS_BYTES // 32)
        path = self.root / (name or f'bios_{region}.bin')
        path.write_bytes(data)
        return path, megacd_bios.KnownBios(hashlib.sha1(data).hexdigest(), '9.99', region, 'untried')

    def known(self, *entries):
        return mock.patch.multiple(megacd_bios, KNOWN=entries, BY_SHA1={e.sha1: e for e in entries})


class DiscTests(Discs):
    def test_a_disc_is_recognised_by_its_boot_sector_and_its_zone_by_the_security_mark(self):
        for mark, zone, video in ((0x7a, 'us', 'ntsc'), (0x64, 'eu', 'pal'), (0xa1, 'jp', 'ntsc')):
            with self.subTest(zone):
                # The header's own field is wrong on purpose: it says the zone of nobody.
                path = self.disc(f'Zone {zone}', mark, header_region=b'J' if zone != 'jp' else b'U')
                identity = megacd_disc.describe(path)
                self.assertEqual((identity.zone, identity.video, identity.mark), (zone, video, mark))
                self.assertEqual(megacd.video_mode(path), video)
                self.assertTrue(megacd.recognise(path) is True)
                item = megacd.read_input(path)
                self.assertEqual((item.zone, item.title), (zone, f'Zone {zone}'))
                self.assertEqual(item.metadata()['zone'], zone)
                self.assertEqual(item.metadata()['audio_tracks'], 1)

    def test_an_unknown_mark_is_refused_with_the_mark_and_another_disc_is_left_alone(self):
        unknown = self.disc('Odd', 0x55)
        self.assertIn('55', megacd.recognise(unknown))
        with self.assertRaisesRegex(ConversionError, 'zone'):
            megacd.read_input(unknown)
        other = self.disc('Other', system=b'PLAYSTATION     ')
        self.assertIsNone(megacd.recognise(other))
        self.assertIsNone(megacd.recognise(self.root / 'Authored.txt'))
        self.assertIsNone(megacd.recognise(self.root / 'missing.cue'))

    def test_the_six_button_pad_is_the_one_the_discs_header_names(self):
        for devices, six in ((b'J', False), (b'J6', True), (b'J6M', True), (b'JMG', False)):
            with self.subTest(devices):
                identity = megacd_disc.describe(self.disc(devices=devices))
                self.assertEqual((identity.devices, identity.six_buttons), (devices.decode(), six))

    def test_the_identity_is_the_digest_of_the_raw_sectors(self):
        first, second = self.disc('One'), self.disc('Two')
        self.assertEqual(megacd.read_input(first).sha256, megacd.read_input(second).sha256)
        self.assertNotEqual(megacd.read_input(first).sha256, megacd.read_input(self.disc('Three', 0x64)).sha256)


class BiosTests(Discs):
    def test_the_owner_dumps_beyond_mame_resolve_by_sha1_with_their_header_version_and_zone(self):
        # 7 December 2026: numbers only, never a byte; the versions and zones read from each file's own header.
        for sha1, version, region in (('219d284dcf63ce366a4dc6d1ff767a0d2eea283d', '2.11', 'jp'),
                                      ('ed8e03365685715cbd0a5df13284a060c1728733', '1.11', 'jp'),
                                      ('9de4eda59f544db2d5fd7e6514601f7b648d8eb4', '2.11', 'eu')):
            known = megacd_bios.BY_SHA1[sha1]
            self.assertEqual((known.version, known.region), (version, region))

    def test_the_table_names_each_zone_and_no_file_is_accepted_by_name_or_size(self):
        self.assertEqual({bios.region for bios in megacd_bios.KNOWN}, {'us', 'eu', 'jp'})
        self.assertEqual(len(megacd_bios.BY_SHA1), len(megacd_bios.KNOWN))
        self.assertTrue(all(len(bios.sha1) == 40 for bios in megacd_bios.KNOWN))
        self.assertEqual({(bios.region, bios.version) for bios in megacd_bios.KNOWN if bios.checked == 'gate'},
                         {('us', '2.00w'), ('eu', '1.00'), ('jp', '1.00p'), ('jp', '2.11')})
        stranger, _ = self.bios('us')
        with self.assertRaisesRegex(megacd_bios.BiosError, 'SHA-1'):
            megacd_bios.identify(stranger)
        short = self.root / 'short.bin'
        short.write_bytes(bytes(1000))
        with self.assertRaisesRegex(megacd_bios.BiosError, '131072'):
            megacd_bios.identify(short)

    def test_a_japanese_disc_prefers_a_mega_cd_2_bios_and_a_first_model_one_starts_it_only_when_seen_doing_so(self):
        # 7 December 2026: the first Mega-CD's Japanese BIOS left its control panel without input; 15 December: the panel waits for a VRAM fill,
        # which now takes its time, and the 1.00p starts Japanese discs. A first-model file not seen doing so keeps the plain refusal.
        def jp(version, checked, name):
            data = hashlib.sha256(name.encode()).digest() * (megacd_bios.BIOS_BYTES // 32)
            (self.root / name).write_bytes(data)
            return megacd_bios.KnownBios(hashlib.sha1(data).hexdigest(), version, 'jp', checked)
        first, second = jp('1.11', 'untried', 'a_first.bin'), jp('2.11', 'untried', 'b_second.bin')
        seen = jp('1.00p', 'gate', 'c_seen.bin')
        disc = self.disc('JP', 0xa1)
        with self.known(first, second, seen), mock.patch.object(megacd_bios, 'PANEL_STARTS', frozenset({seen.sha1})):
            # Both generations at hand: the Mega-CD 2 BIOS, which starts discs from its title.
            self.assertEqual(megacd.bios_for(megacd.read_input(disc), self.root).known, second)
            (self.root / 'b_second.bin').unlink()
            # A first-model file seen starting discs is taken before one that was not.
            self.assertEqual(megacd.bios_for(megacd.read_input(disc), self.root).known, seen)
            (self.root / 'c_seen.bin').unlink()
            with self.assertRaisesRegex(ConversionError, r'a_first\.bin, 1\.11\): Japanese discs need a Mega-CD 2 BIOS \(2\.00 or later\)\.$'):
                megacd.bios_for(megacd.read_input(disc), self.root)
        self.assertIn('4846f448160059a7da0215a5df12ca160f26dd69', megacd_bios.PANEL_STARTS)   # the player's 1.00p (bios_CD_J.bin)
        self.assertEqual(megacd_bios.BY_SHA1['219d284dcf63ce366a4dc6d1ff767a0d2eea283d'].checked, 'gate')
        # Shown in the player's language: the sentence is one of i18n's log sentences.
        from retrorecomp import i18n
        line = 'JP.cue (a_first.bin, 1.00p): Japanese discs need a Mega-CD 2 BIOS (2.00 or later).'
        self.assertEqual(i18n.log_text(line, 'de'), 'JP.cue (a_first.bin, 1.00p): ' + i18n.tr('megacd_jp_needs_mega_cd_2', 'de'))
        self.assertNotEqual(i18n.tr('megacd_jp_needs_mega_cd_2', 'de'), i18n.tr('megacd_jp_needs_mega_cd_2', 'en'))

    def test_the_bios_of_the_discs_own_zone_is_chosen_and_another_zone_is_never_used_in_its_place(self):
        us, known_us = self.bios('us')
        eu, known_eu = self.bios('eu')
        disc_us, disc_eu, disc_jp = self.disc('US', 0x7a), self.disc('EU', 0x64), self.disc('JP', 0xa1)
        with self.known(known_us, known_eu):
            for disc, bios in ((disc_us, us), (disc_eu, eu)):
                found = megacd.bios_for(megacd.read_input(disc), self.root)
                self.assertEqual(found.path, bios)
            # The Japanese disc has no Japanese BIOS in the folder: refused with its sentence, not given a neighbour's.
            with self.assertRaisesRegex(ConversionError, 'Japanese'):
                megacd.bios_for(megacd.read_input(disc_jp), self.root)
            with self.assertRaisesRegex(ConversionError, 'needs your own US'):
                megacd.bios_for(megacd.read_input(disc_us), None)
            with self.assertRaisesRegex(ConversionError, 'European'):
                megacd.bios_for(megacd.read_input(disc_eu), us)
            # The identity of the export follows the BIOS of the zone, and nothing else in the folder.
            item = megacd.read_input(disc_us)
            before = megacd.machine_identity(item, self.root)
            eu.unlink()
            self.assertEqual(megacd.machine_identity(item, self.root), before)
            self.assertNotEqual(megacd.machine_identity(item, None), before)

    def test_the_firmware_search_knows_the_bios(self):
        path, known = self.bios('jp')
        with self.known(known):
            check = firmware_search.RECOGNISERS['megacd_bios'].check
            self.assertTrue(check.accepts(path.stat().st_size, '.bin'))
            self.assertFalse(check.accepts(1000, '.bin'))
            hits = firmware_search._megacd(path)
        self.assertEqual((hits[0][0], hits[0][1]), ('megacd_bios', 'Japanese Mega-CD BIOS 9.99'))


class ProfileTests(Discs):
    def test_the_profile_is_offered_and_claims_discs_by_content(self):
        profile = get_profile('megacd')
        self.assertTrue(profile.status == 'supported' and not profile.developer_only and profile.available())
        self.assertIn(profile, PROFILES)
        self.assertIn(profile, registry.path_stage())
        disc = self.disc('Game')
        self.assertIs(profile.identify_path(disc, '.cue', None), profile)
        self.assertIs(profile.identify_path(disc, '.cue', 'megacd'), profile)
        with mock.patch('retrorecomp.megacd_conversion.converter_available', return_value=False):
            self.assertIsNone(profile.identify_path(disc, '.cue', None))           # an installation without its files announces nothing
            with self.assertRaisesRegex(UnsupportedConsoleError, 'does not carry'):
                profile.identify_path(disc, '.cue', 'megacd')
        with self.assertRaises(UnsupportedConsoleError) as refused:
            profile_for_path(self.disc('Nobody', system=b'PLAYSTATIO'))
        self.assertNotIn('Mega-CD', str(refused.exception))

    def test_the_cpus_are_three_and_the_roles_are_the_decided_ones(self):
        self.assertEqual([(cpu.arch, cpu.role) for cpu in get_profile('megacd').cpus], [('m68000', 'main'), ('m68000', 'sub'), ('z80', 'sound')])

    def test_the_refusals_come_before_anything_is_fetched_or_built(self):
        us, known = self.bios('us')
        disc = self.disc('Game')
        with self.known(known), mock.patch.object(megacd_engine, 'checkout', side_effect=AssertionError('nothing is fetched')):
            with self.assertRaisesRegex(ConversionError, 'Invalid'):
                megacd_conversion.convert(disc, megacd_bios=us, title='a\nb')
            with self.assertRaisesRegex(ConversionError, 'needs your own US'):
                megacd_conversion.convert(disc)
        with self.assertRaisesRegex(ConversionError, 'zone'):
            megacd_conversion.convert(self.disc('Odd', 0x55), megacd_bios=us)

    def test_the_report_skeleton_is_a_report_the_common_reader_accepts(self):
        path = self.root / 'conversion-report.json'
        item = megacd.read_input(self.disc('Game'))
        megacd_conversion.write_skeleton_report(path, item, [('demo', 600, 100, 3, 200, 5, 50, 0)])
        report = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual((report['system']['id'], report['rom']['zone'], report['status']), ('megacd', 'us', 'experimental'))
        self.assertEqual(report['final_checks'][0]['sub_interpreted_opcodes'], 5)
        self.assertIsNone(report['native_validation']['passed'])
        self.assertEqual(report_schema.read_report(path)['system']['id'], 'megacd')

    def test_the_traces_of_a_probe_and_of_a_game_compare_by_the_machines_digest(self):
        probe, game, other = self.root / 'a.trace', self.root / 'b.csv', self.root / 'c.csv'
        probe.write_text('0 aa\n1 bb\n2 cc\n', encoding='ascii')
        game.write_text('frame,machine,image,pcm,samples\n1,aa,1,2,3\n2,bb,4,5,6\n3,cc,7,8,9\n', encoding='ascii')
        other.write_text('frame,machine,image,pcm,samples\n1,aa,1,2,3\n2,bd,4,5,6\n', encoding='ascii')
        self.assertIsNone(megacd_conversion.first_difference(probe, game))
        self.assertEqual(megacd_conversion.first_difference(probe, other), 1)
        (self.root / 'empty').write_text('', encoding='ascii')
        self.assertEqual(megacd_conversion.first_difference(self.root / 'empty', self.root / 'empty'), 0)      # nothing ran: never a match

    def test_the_routes_are_the_discs_own_and_their_frames_never_go_back(self):
        identity = 'a1' * 32
        self.assertEqual([name for name, _, _ in megacd_routes.routes(identity, 'thorough')], ['attract', 'play', 'long-1', 'long-2', 'long-3'])
        self.assertEqual([name for name, _, _ in megacd_routes.routes(identity, 'quick')], ['play'])
        for name, frames, text in megacd_routes.routes(identity, 'extended'):
            rows = [line.split() for line in text.splitlines()]
            at = [int(row[0]) for row in rows]
            self.assertEqual(at, sorted(at), name)
            self.assertLess(at[-1], frames)
            self.assertTrue(all(int(row[1], 16) < 0x100 for row in rows))
        self.assertNotEqual(megacd_routes.routes(identity, 'quick'), megacd_routes.routes('b2' * 32, 'quick'))
        plain, aimed = megacd_routes.routes(identity, 'standard'), megacd_routes.routes(identity, 'standard', gun=True)
        self.assertEqual(plain[0], aimed[0])                            # without input, the gun is never aimed
        for line, other in zip(plain[1][2].splitlines(), aimed[1][2].splitlines(), strict=True):
            x, y, buttons = map(int, other.split()[3:])
            self.assertEqual(other.split()[:3], line.split())
            self.assertTrue(16 <= x < 240 and 16 <= y < 208 and buttons in (0, 1, 8, 9))


class PinTests(unittest.TestCase):
    def test_a_reviewed_disc_gets_its_route_after_the_walks_above_quick(self):
        for identity, (frames, presses) in megacd_routes.REVIEWED.items():
            self.assertEqual(len(identity), 64)
            routes = megacd_routes.routes(identity, 'extended')
            self.assertEqual([name for name, _, _ in routes], ['attract', 'play', 'long-1', 'reviewed'])
            self.assertEqual(routes[-1][1], frames)
            at = [int(line.split()[0]) for line in routes[-1][2].splitlines()]
            self.assertEqual(at, sorted(at))
            self.assertLess(at[-1], frames)
            self.assertEqual([name for name, _, _ in megacd_routes.routes(identity, 'quick')], ['play'])
            standard = [name for name, _, _ in megacd_routes.routes(identity, 'standard')]
            self.assertEqual('reviewed' in standard, frames <= megacd_routes.LONG_FRAMES)

    def test_the_pins_are_full_revisions_and_declared_with_the_machine(self):
        for revision in (megacd_engine.SEGACD_REV, megacd_engine.GENESIS_REV, megacd_engine.M68K_REV):
            self.assertRegex(revision, r'^[0-9a-f]{40}$')
        keys = [item.key for item in upstreams.MACHINE_UPSTREAMS['megacd']]
        self.assertEqual(keys, ['segacdrecomp', 'segagenesisrecomp-cd', 'm68k-recomp-core-cd', 'geolith-libretro', 'libchdr'])
        # The Mega Drive's own pin is another revision of the same repository, and stays.
        self.assertNotEqual(upstreams.pin_of(upstreams.SEGAGENESISRECOMP), megacd_engine.GENESIS_REV)


class SessionTests(unittest.TestCase):
    def test_the_profile_plays_the_delay_tier_and_shows_its_generated_sources(self):
        """The lobby compares the generated files of the game's project: patterns that find nothing would leave an export without an identity (they did until 3 December 2026)."""
        from retrorecomp import simulation_identity
        from retrorecomp.systems import get_profile
        profile = get_profile('megacd')
        self.assertEqual((profile.netplay_session, profile.netplay_seats, profile.netplay_rollback), (True, 2, False))
        with tempfile.TemporaryDirectory() as temporary:
            game = Path(temporary) / 'megacd/aaaaaaaaaaaa/game'
            for name in ('steps/steps_0.c', 'steps/steps_1.c', 'z80cpu0/z80_steps.inc', 'retro_gun_game.h'):
                (game / name).parent.mkdir(parents=True, exist_ok=True)
                (game / name).write_text(name, encoding='ascii')
            (game / 'megacd_game.h').write_text('#define RR_MEGACD_TITLE "x"\n#define RR_MEGACD_SIX_BUTTONS 1\n', encoding='ascii')
            found = simulation_identity.source_entries(game.parent, profile.simulation_files(game.parent))
        self.assertEqual([name for name, _data in found], ['game/megacd_game.h', 'game/retro_gun_game.h', 'game/steps/steps_0.c', 'game/steps/steps_1.c', 'game/z80cpu0/z80_steps.inc'])
        self.assertNotIn(b'TITLE', found[0][1])


if __name__ == '__main__':
    unittest.main()
