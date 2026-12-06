"""Sega System 16 and System 18 catalogues, romset identification and profiles. Synthetic ZIPs only; no ROMs and no keys needed."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock
import zipfile
import zlib

from retrorecomp import cps1_catalogue, cps2_catalogue, sega_decrypt, sys16, sys16_board, sys16_catalogue, sys16_project, sys18_board, sys18_catalogue
from retrorecomp.systems import registry
from retrorecomp.systems.sega_system16 import SEGA_SYSTEM16, SEGA_SYSTEM18
from tools import build_sys16_catalogue as builder

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / '.deps' / ('mame-sega16-' + builder.MAME_REVISION[:7])
CATALOGUES = {'sys16': sys16_catalogue, 'sys18': sys18_catalogue}


def blob(seed, size):
    digest = hashlib.sha256(seed.encode()).digest()
    return (digest * (size // 32 + 1))[:size]


def load(name, data, offset=0, **more):
    return dict({'op': 'load16_byte', 'name': name, 'offset': offset, 'bytes': len(data), 'crc32': zlib.crc32(data),
                 'sha1': hashlib.sha1(data).hexdigest()}, **more)


class SyntheticSets:
    """Three invented sets: a plain parent, a clone with a key, a set whose microcontroller file is missing."""

    def __init__(self):
        self.files = {name: blob(name, 4096) for name in ('a1', 'a2', 'b1', 'b2', 'gfx', 'x.key', 'mcu.bin')}
        self.games = [self.game('alpha', '', ['a1', 'a2']), self.game('alphak', 'alpha', ['b1', 'b2'], key='x.key'),
                      self.game('gamma', '', ['a1', 'a2'], mcu='mcu.bin')]

    def game(self, name, parent, programs, key=None, mcu=None):
        regions = [{'tag': 'maincpu', 'bytes': 0x2000, 'erase': None, 'loads': [load(n, self.files[n], i) for i, n in enumerate(programs)]},
                   {'tag': 'tiles', 'bytes': 0x1000, 'erase': None, 'loads': [load('gfx', self.files['gfx'])]}]
        if key:
            regions.append({'tag': 'maincpu:key', 'bytes': 0x1000, 'erase': None, 'loads': [load(key, self.files[key])]})
        if mcu:
            regions.append({'tag': 'mcu', 'bytes': 0x1000, 'erase': None, 'loads': [load(mcu, self.files[mcu])]})
        return {'set': name, 'parent': parent, 'title': name.title() + ': The Game', 'company': 'Sega', 'support': 'phase1', 'reason': '',
                'rotation': 0, 'board': '171-5704', 'mapper': 'fd1094' if key else 'none', 'regions': regions, 'input': 'x', 'machine': 'system16b'}

    def zip(self, folder, name, members):
        path = Path(folder) / (name + '.zip')
        with zipfile.ZipFile(path, 'w') as archive:
            for member in members:
                archive.writestr(member, self.files[member])
        return path


class BundledCatalogueTests(unittest.TestCase):
    def test_integrity_scope_and_reasons(self):
        expected = {'sys16': (184, 93), 'sys18': (52, 26)}
        for system, catalogue in CATALOGUES.items():
            data = catalogue.catalogue()
            self.assertEqual(data['source']['revision'], builder.MAME_REVISION)
            games = data['games']
            self.assertEqual((len(games), sum(map(catalogue.supported, games))), expected[system], system)
            for game in games:
                self.assertTrue(catalogue.program_files(game), game['set'])
                if not catalogue.supported(game):
                    self.assertIn(game['reason'], sys16_catalogue.REASONS, game['set'])
                    self.assertNotIn('{', catalogue.unsupported_reason(game))

    def test_the_protected_sets_name_their_key_or_program(self):
        for catalogue in CATALOGUES.values():
            for game in filter(catalogue.supported, catalogue.games()):
                keys = catalogue.key_files(game)
                self.assertEqual(len(keys), 1 if any(p in game['mapper'] for p in ('fd1094', 'fd1089', 'mc8123')) else 0, game['set'])
                self.assertTrue(all(item['bytes'] == 0x2000 for item in keys), game['set'])
                if 'i8751' in game['mapper']:       # (a prototype of Fantasy Zone carries a dump its board does not use)
                    self.assertTrue(any(region['tag'] == 'mcu' for region in game['regions']), game['set'])

    def test_the_catalogues_hold_no_key_and_no_program(self):
        for system in CATALOGUES:
            raw = (ROOT / 'assets' / f'{system}-catalogue.json').read_bytes()
            self.assertNotIn(b'"data"', raw)
            self.assertNotIn(b'"hex"', raw)
            fields = {field for game in json.loads(raw)['games'] for region in game['regions'] for item in region['loads'] for field in item}
            self.assertLessEqual(fields, {'op', 'name', 'offset', 'bytes', 'crc32', 'sha1', 'bad_dump', 'no_dump', 'value', 'source', 'source_offset'})

    def test_reference_sets(self):
        sets = sys16_catalogue.by_set()
        self.assertEqual([(sets[name]['board'], sets[name]['mapper']) for name in ('aliensyn', 'cotton', 'altbeast', 'goldnaxe', 'shinobi', 'bodyslam')],
                         [('171-5358-small', 'none'), ('171-5704', 'fd1094'), ('171-5521', 'i8751'), ('171-5797', 'i8751'), ('system16a', 'none'),
                          ('system16a', 'i8751')])
        self.assertEqual((sets['passsht']['rotation'], sets['passshta']['players'], sets['timescan']['alternate_tiles']), (270, 4, True))
        self.assertEqual((sets['wb3']['reason'], sets['sdi']['reason'], sets['altbeast5d']['reason']), ('mcu_undumped', 'special_input', 'bootleg_or_hack'))
        self.assertEqual((sets['shinobi']['speech'], sets['fantzone']['speech']), (True, False))
        sets = sys18_catalogue.by_set()
        self.assertEqual([(sets[name]['board'], sets[name]['mapper'], sets[name]['players']) for name in ('shdancer', 'astorm', 'mwalk', 'ddcrewu')],
                         [('171-5873', 'none', 2), ('171-5874', 'fd1094', 2), ('171-5874', 'fd1094+i8751', 3), ('171-5987', 'fd1094', 4)])
        self.assertEqual([(sets[name]['support'], sets[name]['reason']) for name in ('lghost', 'lghostd', 'wwallyj')],
                         [('phase1', ''), ('excluded', 'bootleg_or_hack'), ('excluded', 'special_input')])

    def test_the_coin_switches_of_the_shared_header_are_whole(self):
        for games, catalogue, port in ((sys16_catalogue.by_set()['aliensyn'], sys16_catalogue, 'DSW1'), (next(g for g in sys18_catalogue.games() if g['support'] == 'phase1'), sys18_catalogue, 'COINAGE')):
            rows = {dip['name']: dip for dip in catalogue.dips(games) if dip['port'] == port}
            self.assertEqual(({'Coin A', 'Coin B'} <= set(rows), len(rows['Coin A']['settings']), len(rows['Coin B']['settings'])), (True, 16, 16))

    def test_the_bundled_files_are_what_the_builder_writes(self):
        if not CACHE.is_dir():
            self.skipTest('the pinned MAME drivers are not cached')
        for system, catalogue in builder.build(CACHE, offline=True).items():
            self.assertEqual(builder.encode(catalogue), (ROOT / 'assets' / f'{system}-catalogue.json').read_bytes())

    def test_no_program_rom_is_shared_with_another_arcade_catalogue(self):
        """An archive is recognised from two program ROMs, so no other arcade machine may know two of ours."""
        def programs(catalogue):
            return {(item['crc32'], item['bytes']) for game in catalogue.games() for item in catalogue.program_files(game)}
        known = {'cps1': programs(cps1_catalogue), 'cps2': programs(cps2_catalogue), 'sys16': programs(sys16_catalogue),
                 'sys18': programs(sys18_catalogue)}
        for ours in ('sys16', 'sys18'):
            for other in set(known) - {ours}:
                self.assertFalse(known[ours] & known[other], (ours, other))


class IdentificationTests(unittest.TestCase):
    def setUp(self):
        self.sets = SyntheticSets()
        self.folder = self.enterContext(tempfile.TemporaryDirectory())

    def test_a_merged_archive_takes_the_set_named_by_the_file(self):
        path = self.sets.zip(self.folder, 'alpha', ['a1', 'a2', 'b1', 'b2', 'gfx', 'x.key'])
        self.assertEqual(sys16.identify_set(path, 'sys16', self.sets.games)['set'], 'alpha')
        path = self.sets.zip(self.folder, 'alphak', ['a1', 'a2', 'b1', 'b2', 'gfx', 'x.key'])
        self.assertEqual(sys16.identify_set(path, 'sys16', self.sets.games)['set'], 'alphak')

    def test_a_key_never_appears_in_the_metadata(self):
        path = self.sets.zip(self.folder, 'alphak', ['b1', 'b2', 'gfx', 'x.key'])
        found = sys16.read_set(path, 'sys16', self.sets.games)
        self.assertEqual((found.system_id, found.tier, found.set_name, found.title), ('sys16', 'experimental', 'alphak', 'Alphak - The Game'))
        self.assertIn('maincpu:key', {item['region'] for item in found.members})
        text = json.dumps(found.metadata())
        self.assertNotIn('x.key', text)
        self.assertNotIn(hashlib.sha256(self.sets.files['x.key']).hexdigest(), text)
        self.assertNotIn(str(zlib.crc32(self.sets.files['x.key'])), text)
        self.assertIn('b1', text)

    def test_a_missing_key_or_program_is_named(self):
        for name, members, absent in (('alphak', ['b1', 'b2', 'gfx'], 'x.key'), ('gamma', ['a1', 'a2', 'gfx'], 'mcu.bin')):
            path = self.sets.zip(self.folder, name, members)
            games = [game for game in self.sets.games if game['set'] == name]
            with self.assertRaises(ValueError) as caught:
                sys16.identify_set(path, 'sys16', games)
            self.assertIn(absent, str(caught.exception))
            self.assertIn('never supplies one', str(caught.exception))

    def test_a_foreign_archive_is_not_recognised(self):
        path = self.sets.zip(self.folder, 'other', ['a1', 'gfx'])           # one program ROM is not enough
        self.assertFalse(sys16.looks_like_zip(path, 'sys16', self.sets.games))
        self.assertTrue(sys16.looks_like_zip(self.sets.zip(self.folder, 'two', ['a1', 'a2']), 'sys16', self.sets.games))


class BoardTests(unittest.TestCase):
    def test_every_set_in_the_scope_has_its_board(self):
        for catalogue, module in ((sys16_catalogue, sys16_board), (sys18_catalogue, sys18_board)):
            for game in catalogue.games():
                with self.subTest(set=game['set']):
                    self.assertEqual(module.convertible(game), catalogue.unsupported_reason(game))
                    if not module.convertible(game):
                        self.assertEqual(len(sys16_project.board_bytes(module.board(game), game)), 3)

    def test_an_fd1089_is_undone_for_the_place_where_the_game_reads_each_rom(self):
        """The address's bits 16 to 23 are in its rule, and Aurail reads its second ROMs at 80000 (MAME, and the map the board looks at each frame)."""
        key, program = bytes(8192), bytes(range(256)) * 0x800
        for name, kind, asked in (('aurail1', 'fd1089b', [(0x40000, 0), (0x40000, 0x80000)]), ('aurailj', 'fd1089a', [(0x40000, 0), (0x40000, 0x80000)]), ('wb35', 'fd1089a', [(0x80000, 0)]),
                                  ('aliensyn3', 'fd1089a', [(0x80000, 0)])):
            game, calls = sys16_catalogue.by_set()[name], []

            def two_images(given, rom, given_key, label, address):
                calls.append((len(rom), address))
                self.assertEqual((given, given_key), (kind, key))
                return rom[::-1], rom
            built = {'maincpu': program, 'maincpu:key': key, 'soundcpu': bytes(0x8000), 'tiles': b'', 'gfx1': b'', 'sprites': b''}
            with mock.patch('retrorecomp.arcade_regions.members', lambda *_: {}), mock.patch('retrorecomp.arcade_regions.assemble', lambda *_: built),                  mock.patch('retrorecomp.sega_decrypt.two_images', two_images):
                images = sys16_project.regions(sys16_board.board(game), game, None)
            self.assertEqual((calls, images['maincpu'] == program, len(images['opcodes'])), (asked, True, len(program)), name)
            self.assertNotIn(key, images.values())

    def test_the_baseball_games_are_refused_and_their_controls_are_ready(self):
        """The maintainer's word is waited for: somebody has to try the bat by hand. Their board, controls and routes exist."""
        from retrorecomp import arcade_game
        for name, flag, springs in (('mjleague', 4, 2), ('exctleag', 4, 6), ('suprleag', 4, 6)):
            game = sys16_catalogue.by_set()[name]
            self.assertIn('not supported yet', sys16_board.convertible(game), name)
            self.assertEqual(sys16_project.board_bytes(sys16_board.board(game), game)[2], flag)
            rows = sys16_board.controls(game)['analogs']
            self.assertEqual(([row[0] for row in rows].count('ARCADE_SPRING'), len({row[2] for row in rows}), len(rows)), (springs, len(rows), 4 + springs))
            self.assertIn(f'"{name}"', arcade_game.game_source(sys16_board.MACHINE, game, 'Title'))
            found = sys16_board.routes(game, 'b' * 64, 'extended', 3600)
            self.assertEqual(([row[0] for row in found], found), (['attract', 'play', 'long-1'], sys16_board.routes(game, 'b' * 64, 'extended', 3600)))
            for _, frames, script in found:
                at = [int(row.split()[0]) for row in script.splitlines()]
                self.assertEqual((at, at[-1] < frames, len(at) < 8192), (sorted(at), True, True))
        self.assertEqual(sys16_board.controls(sys16_catalogue.by_set()['shinobi']), {})

    def test_laser_ghost_has_three_guns_and_a_route_that_sets_them(self):
        from retrorecomp import arcade_game
        game = sys18_catalogue.by_set()['lghost']
        self.assertEqual((sys18_board.convertible(game), sys16_project.board_bytes(sys18_board.SYSTEM_18, game)), ('', bytes((2, 0, 2))))
        self.assertEqual(sys18_board.controls(game), {'guns': 3, 'start_is_button1': True})
        self.assertNotIn('FAKE', {dip['port'] for dip in sys18_catalogue.dips(game)})
        self.assertIn('"lghost", "Title", ', arcade_game.game_source(sys18_board.MACHINE, game, 'Title'))
        rows = sys18_board.routes(game, 'a' * 64, 'extended', 3600)
        self.assertEqual([name for name, _, _ in rows], ['attract', 'play', 'long-1'])
        self.assertEqual(rows, sys18_board.routes(game, 'a' * 64, 'extended', 3600))
        for _, frames, script in rows:
            at = [int(row.split()[0]) for row in script.splitlines()]
            self.assertEqual((at, at[-1] < frames), (sorted(at), True))
            self.assertTrue(script.startswith('\n'.join(sys18_board.gun_setting(game))))
        self.assertIsNone(sys18_board.gun_setting(sys18_catalogue.by_set()['shdancer']))

    def test_player_one_has_a_coin_whatever_the_chutes_are(self):
        from retrorecomp import arcade_game
        for name, common in (('ddcrew', 0x04), ('mwalk', 0x20), ('mwalku', 0)):
            game, machine = sys18_catalogue.by_set()[name], sys18_board.MACHINE
            mapped = arcade_game.controls(machine, game)
            when = arcade_game.conditions(machine, mapped, sys18_board.controls(game))
            mask = 0x04 if name == 'ddcrew' else 0x20
            for setting in (0, mask):
                coins = {row[3] for row in mapped if row[:3] == (0, 0, 7) and setting & when.get(row, (0, 0, 0))[1] == when.get(row, (0, 0, 0))[2]}
                self.assertEqual(coins, {0x01 if setting == common else 0x80}, (name, setting))
        self.assertEqual(sys18_board.controls(sys18_catalogue.by_set()['astorm3']), {})

    def test_a_key_is_used_and_never_carried(self):
        key, program = bytes(range(255, 0, -1)) * 32 + bytes(32), bytes(range(256)) * 16
        built = {'maincpu': program, 'soundcpu': program * 8, 'tiles': b't' * 24, 'sprites': b's' * 16, 'maincpu:key': key, 'mcu': b'm' * 0x1000}
        states = sega_decrypt.States((program[2:] + b'xx', program[1:] + b'x'), b'\1\0\0\0')
        game = dict(sys16_catalogue.by_set()['shinobi2'])
        with mock.patch('retrorecomp.arcade_regions.members', lambda found, label: {}), \
             mock.patch('retrorecomp.arcade_regions.assemble', lambda *args: built), \
             mock.patch('retrorecomp.sega_decrypt.fd1094', lambda rom, given, label: states if (rom, given) == (program, key) else None):
            images = sys16_project.regions(sys16_board.board(game), game, None)
        self.assertEqual(images['opcodes'], b''.join(states.images))
        self.assertEqual(set(images), {'maincpu', 'soundcpu', 'tiles', 'sprites', 'opcodes', 'states'})
        self.assertFalse(any(key[:64] in data for data in images.values()))
        self.assertEqual(set(sys16_project.executed(images)), {'rom', 'rom1'})

    def test_a_key_of_the_wrong_size_is_refused_before_anything_runs(self):
        with self.assertRaisesRegex(ValueError, 'wrong size'):
            sega_decrypt.fd1094(bytes(64), bytes(100), 'a set')


class ProfileTests(unittest.TestCase):
    def test_the_profiles_are_developer_only_and_claim_nothing(self):
        for profile, name in ((SEGA_SYSTEM16, 'Sega System 16'), (SEGA_SYSTEM18, 'Sega System 18')):
            self.assertEqual((profile.name, profile.status, profile.linux, profile.developer_only, profile.available()),
                             (name, 'experimental', 'pending', True, False))
            self.assertNotIn(profile, registry.convertible_profiles())
            self.assertNotIn(profile, registry.listed_profiles())
            self.assertEqual(profile.feedback_kinds, frozenset({14, 15, 16}))
            with self.assertRaises(Exception) as caught:        # for development, the conversion reads the file
                profile.convert(Path('x.zip'))
            self.assertIn('Cannot read', str(caught.exception))

    def test_an_archive_is_claimed_only_when_the_machine_can_be_converted(self):
        sets = SyntheticSets()
        with tempfile.TemporaryDirectory() as folder:
            path = sets.zip(folder, 'alpha', ['a1', 'a2', 'gfx'])
            with mock.patch.object(sys16_catalogue, 'games', lambda: sets.games):
                self.assertIsNone(SEGA_SYSTEM16.identify_path(path, '.zip', None))
                with mock.patch.object(type(SEGA_SYSTEM16), 'available', lambda self: True):
                    self.assertIs(SEGA_SYSTEM16.identify_path(path, '.zip', None), SEGA_SYSTEM16)
                    self.assertIsNone(SEGA_SYSTEM16.identify_path(path, '.zip', 'cps1'))
                    self.assertIsNone(SEGA_SYSTEM18.identify_path(path, '.zip', None))


if __name__ == '__main__':
    unittest.main()
