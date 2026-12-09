"""Konami 68000 boards, stage 1: catalogue, romset identification, profile. Synthetic ZIPs only; no ROM needed."""
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest import mock
import zipfile
import zlib

from retrorecomp import cps1, cps2, konami_catalogue, konami_sets
from retrorecomp.core import ConversionError
from retrorecomp.systems import ALL_PROFILES, PROFILES, UnsupportedConsoleError, get_profile, profile_for_path
from tools import build_konami_catalogue as builder

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / '.deps' / ('mame-konami-' + builder.MAME_REVISION[:7])


def blob(seed, size=64):
    return (hashlib.sha256(seed.encode()).digest() * (size // 32 + 1))[:size]


def load(op, name, offset, data):
    return {'op': op, 'name': name, 'offset': offset, 'bytes': len(data), 'crc32': zlib.crc32(data),
            'sha1': hashlib.sha1(data).hexdigest()}


class CatalogueTests(unittest.TestCase):
    def test_integrity_and_scope(self):
        data = konami_catalogue.catalogue()
        self.assertEqual(data['source']['revision'], builder.MAME_REVISION)
        self.assertEqual(data['source']['sha256'], builder.SOURCES)
        self.assertEqual(hashlib.sha256((ROOT / 'assets/konami-catalogue.json').read_bytes()).hexdigest(), konami_catalogue.SHA256)
        games = konami_catalogue.games()
        self.assertEqual(len(games), 87)
        boards, reasons = {}, {}
        for game in games:
            if konami_catalogue.supported(game):
                boards[game['board']] = boards.get(game['board'], 0) + 1
                self.assertEqual(konami_catalogue.unsupported_reason(game), '')
            else:
                reasons[game['reason']] = reasons.get(game['reason'], 0) + 1
                self.assertIn(game['reason'], konami_catalogue.REASONS)
                self.assertTrue(konami_catalogue.unsupported_reason(game))
        self.assertEqual(boards, {'tmnt': 14, 'mia': 2, 'punkshot': 5, 'thndrx2': 3, 'lgtnfght': 4, 'blswhstl': 3, 'ssriders': 13, 'tmnt2': 8,
                                  'xmen': 11, 'rng': 5})
        self.assertEqual(set(boards), set(builder.BOARDS))
        self.assertEqual(reasons, {'bootleg_or_hack': 4, 'not_working': 3, 'rotation_board': 2, 'no_sound_cpu': 1, 'two_screens': 4,
                                   'two_screens_demux': 5})
        # Run and Gun: the twin-only sets are refused by name, the other two-screen sets point to the one-screen set of their version
        refused = {game['set']: game['reason'] for game in games if game['board'] == 'rng_dual'}
        self.assertEqual(refused['rungunuabd'], 'two_screens')
        self.assertEqual(refused['rungunuaad'], 'two_screens')
        self.assertEqual(sorted(name for name, reason in refused.items() if reason == 'two_screens_demux'),
                         ['rungunad', 'rungunbd', 'rungund', 'rungunubad', 'slmdunkjd'])

    def test_every_set_in_scope_has_its_program_its_sound_program_and_its_tiles(self):
        for game in filter(konami_catalogue.supported, konami_catalogue.games()):
            with self.subTest(game['set']):
                self.assertGreaterEqual(len(konami_catalogue.program_files(game)), 2)
                regions = {item['region'] for item in konami_catalogue.files(game)}
                # Run and Gun: its sound program is 'soundcpu', its zoomed layer 'gfx1' and its text layer 'gfx3' (no K052109)
                self.assertLessEqual({'maincpu', 'soundcpu', 'gfx1', 'gfx3'} if game['board'] == 'rng' else {'maincpu', 'audiocpu', 'k052109'}, regions)
                self.assertNotIn('eeprom', regions)
                self.assertEqual(konami_catalogue.eeprom_file(game) is not None,
                                 game['board'] in ('thndrx2', 'blswhstl', 'ssriders', 'tmnt2', 'xmen', 'rng'))

    def test_players_start_buttons_and_rotation(self):
        sets = konami_catalogue.by_set()
        self.assertEqual({name: sets[name]['players'] for name in ('tmnt', 'tmht2p', 'mia', 'punkshot', 'ssriders', 'ssridersebd', 'tmnt2', 'xmen', 'xmen2pe')},
                         {'tmnt': 4, 'tmht2p': 2, 'mia': 2, 'punkshot': 4, 'ssriders': 4, 'ssridersebd': 2, 'tmnt2': 4, 'xmen': 4, 'xmen2pe': 2})

        def starts(name):
            return sorted(kind for port in sets[name]['inputs'].values() for _mask, kind, _player in port['inputs'] if kind.startswith('start'))
        # A four-player cabinet has a coin per player and no Start button; some versions of Sunset Riders have both.
        self.assertEqual(starts('tmnt'), [])
        self.assertEqual(starts('tmht2p'), ['start1', 'start2'])
        self.assertEqual(starts('ssridersuda'), ['start1', 'start2', 'start3', 'start4'])
        self.assertEqual({name: sets[name]['rotation'] for name in ('tmnt', 'lgtnfght', 'blswhstl')}, {'tmnt': 0, 'lgtnfght': 90, 'blswhstl': 90})

    def test_the_switches_keep_mames_names_and_defaults(self):
        sets = konami_catalogue.by_set()
        self.assertEqual([(row['port'], row['name'], row['mask'], row['default']) for row in sets['tmnt']['switches']],
                         [('DSW1', 'Coinage', 0x0f, 0x0f), ('DSW2', 'Lives', 0x03, 0x02), ('DSW2', 'Difficulty', 0x60, 0x40),
                          ('DSW2', 'Demo Sounds', 0x80, 0x00), ('DSW3', 'Flip Screen', 0x01, 0x01)])
        # an unused switch stated by its level is off, as MAME's active-low switches are
        self.assertEqual(sets['tmnt']['inputs']['DSW1']['default'], 0xff)
        self.assertEqual(sets['ssriders']['switches'], [])             # settings live in the EEPROM

    @unittest.skipUnless(all((CACHE / Path(name).name).is_file() for name in builder.SOURCES), 'pinned MAME sources are not cached')
    def test_catalogue_rebuilds_byte_for_byte(self):
        data = builder.encode(builder.build(CACHE, offline=True))
        self.assertEqual(hashlib.sha256(data).hexdigest(), konami_catalogue.SHA256)


class RomsetCase(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.data = {name: blob(name) for name in ('d.17', 'd.18', 'c.17', 'c.18', 's.1', 't.1', 'n.nv')}

        def game(name, parent, first, second):
            regions = [{'tag': 'maincpu', 'bytes': 256, 'erase': None,
                        'loads': [load('load16_byte', first, 0, self.data[first]), load('load16_byte', second, 1, self.data[second])]},
                       {'tag': 'audiocpu', 'bytes': 64, 'erase': None, 'loads': [load('load', 's.1', 0, self.data['s.1'])]},
                       {'tag': 'k052109', 'bytes': 256, 'erase': None, 'loads': [load('load32_word', 't.1', 0, self.data['t.1'])]},
                       {'tag': 'eeprom', 'bytes': 128, 'erase': None, 'loads': [load('load', 'n.nv', 0, self.data['n.nv'])]}]
            return {'set': name, 'parent': parent, 'title': name.title() + ': Test', 'company': 'Konami', 'support': 'phase1', 'reason': '',
                    'rotation': 0, 'board': 'unmodelled', 'mapper': '', 'machine': 'ssriders', 'regions': regions}
        self.games = [game('demo', '', 'd.17', 'd.18'), game('democ', 'demo', 'c.17', 'c.18')]

    def archive(self, name, *members):
        path = self.folder / name
        with zipfile.ZipFile(path, 'w') as archive:
            for member in members:
                archive.writestr(member, self.data[member])
        return path

    PARENT = ('d.17', 'd.18', 's.1', 't.1')


class IdentificationTests(RomsetCase):
    def test_a_complete_set_with_and_without_its_eeprom_file_is_the_same_game(self):
        full = konami_sets.read_set(self.archive('demo.zip', *self.PARENT, 'n.nv'), self.games)
        self.assertEqual((full.set_name, full.system_id, full.tier, full.supported, full.board, full.title, len(full.members)),
                         ('demo', 'konami', 'experimental', True, 'unmodelled', 'Demo - Test', 4))
        self.assertEqual(konami_sets.eeprom_bytes(full), self.data['n.nv'])
        bare = konami_sets.read_set(self.archive('old.zip', *self.PARENT), self.games)
        self.assertEqual(bare.sha256, full.sha256)
        self.assertIsNone(bare.eeprom)
        self.assertIsNone(konami_sets.eeprom_bytes(bare))
        # the report names the file by its size and hashes, never a path of the player's
        self.assertEqual(set(full.metadata()['eeprom']), {'name', 'region', 'bytes', 'crc32', 'sha256'})
        self.assertIsNone(bare.metadata()['eeprom'])

    def test_a_split_clone_reads_its_parent_beside_it(self):
        clone = self.archive('democ.zip', 'c.17', 'c.18')
        with self.assertRaisesRegex(ValueError, 'Place demo.zip beside it'):
            konami_sets.read_set(clone, self.games)
        self.archive('demo.zip', *self.PARENT, 'n.nv')
        found = konami_sets.read_set(clone, self.games)
        self.assertEqual((found.set_name, found.parent), ('democ', 'demo'))
        self.assertEqual(konami_sets.eeprom_bytes(found), self.data['n.nv'])

    def test_a_merged_archive_gives_the_set_of_its_name(self):
        merged = self.archive('demo.zip', *self.PARENT, 'c.17', 'c.18', 'n.nv')
        found = konami_sets.read_set(merged, self.games)
        self.assertEqual((found.set_name, found.alternatives), ('demo', ('democ',)))

    def test_the_arcade_families_do_not_read_each_others_archives(self):
        path = self.archive('demo.zip', *self.PARENT)
        self.assertTrue(konami_sets.looks_like_konami_zip(path, self.games))
        self.assertFalse(cps1.looks_like_cps1_zip(path))
        self.assertFalse(cps2.looks_like_cps2_zip(path))
        # the bundled catalogues have no program ROM in common
        from retrorecomp import cps1_catalogue, cps2_catalogue
        programs = [{(item['crc32'], item['bytes']) for game in catalogue.games() for item in catalogue.program_files(game)}
                    for catalogue in (konami_catalogue, cps1_catalogue, cps2_catalogue)]
        self.assertFalse(programs[0] & (programs[1] | programs[2]))


class ProfileTests(RomsetCase):
    def test_the_profile_is_developer_only_and_listed_nowhere(self):
        profile = get_profile('konami')
        self.assertEqual((profile.name, profile.status, profile.linux, profile.developer_only, profile.available()),
                         ('Konami 68000', 'experimental', 'pending', True, False))
        self.assertIn(profile, ALL_PROFILES)
        self.assertNotIn(profile, PROFILES)
        self.assertEqual(profile.feedback_kinds, frozenset({14, 15, 16}))
        self.assertEqual((profile.netplay_session, profile.netplay_seats, profile.netplay_seats_ceiling), (True, 4, True))        # docs/KONAMI.md, section 5.2

    def test_a_romset_is_claimed_by_its_roms_and_said_unavailable(self):
        path = self.archive('demo.zip', *self.PARENT)
        with mock.patch.object(konami_catalogue, 'games', return_value=self.games):
            self.assertIsNone(get_profile('konami').identify_path(path, '.zip', None))      # nothing is announced to a player
            with self.assertRaisesRegex(UnsupportedConsoleError, 'Konami 68000 profile is unavailable'):
                profile_for_path(path, 'konami')
        # with the real catalogue the same archive is nobody's, and the Konami profile does not claim it
        self.assertIsNone(get_profile('konami').identify_path(path, '.zip', None))

    def test_convert_refuses_plainly(self):
        path = self.archive('demo.zip', *self.PARENT)
        with mock.patch.object(konami_catalogue, 'games', return_value=self.games), \
                mock.patch.object(konami_catalogue, 'by_set', return_value={game['set']: game for game in self.games}):
            with self.assertRaisesRegex(ConversionError, 'does not model yet'):
                get_profile('konami').convert(path)
            self.games[0].update(support='excluded', reason='rotation_board')
            with self.assertRaisesRegex(ConversionError, 'Premier Soccer'):
                get_profile('konami').convert(path)


if __name__ == '__main__':
    unittest.main()
