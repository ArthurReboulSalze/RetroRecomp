"""Sega System 24 catalogue, romset identification and profile. Synthetic ZIPs only; no ROMs, no disks and no keys needed."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import zlib

from retrorecomp import arcade_game, sys24, sys24_board, sys24_catalogue
from retrorecomp.paths import ASSETS
from retrorecomp.systems import UnsupportedConsoleError
from retrorecomp.systems.sega_system24 import SEGA_SYSTEM24
from tools import build_sys24_catalogue as builder

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / '.deps' / ('mame-sys24-' + builder.MAME_REVISION[:7])


def blob(seed, size=4096):
    return (hashlib.sha256(seed.encode()).digest() * (size // 32 + 1))[:size]


def load(name, offset=0, op='load16_byte'):
    data = blob(name)
    return {'op': op, 'name': name, 'offset': offset, 'bytes': len(data), 'crc32': zlib.crc32(data), 'sha1': hashlib.sha1(data).hexdigest()}


def game(name, disk, key=None):
    """Two games share their main program, as on the board: the disk tells them apart."""
    regions = [{'tag': 'maincpu', 'bytes': 0x2000, 'erase': None, 'loads': [load('bios1'), load('bios2', 1)]}]
    if key:
        regions.append({'tag': 'subcpu:key', 'bytes': 0x1000, 'erase': None, 'loads': [load(key, op='load')]})
    regions.append({'tag': 'floppy', 'bytes': 0x1000, 'erase': None, 'loads': [load(disk, op='load')]})
    return {'set': name, 'parent': '', 'title': name.title() + ' (World)', 'company': 'Sega', 'support': 'phase1', 'reason': '', 'rotation': 0, 'board': 'sys24',
            'mapper': 'fd1094' if key else 'none', 'regions': regions, 'input': 'x', 'machine': 'system24_floppy'}


GAMES = [game('alpha', 'alpha.img'), game('beta', 'beta.img', key='x.key')]


class CatalogueTests(unittest.TestCase):
    def test_integrity_scope_and_reasons(self):
        self.assertEqual(hashlib.sha256((ASSETS / sys24_catalogue.RESOURCE).read_bytes()).hexdigest(), sys24_catalogue.SHA256)
        games = sys24_catalogue.games()
        self.assertEqual((len(games), sum(map(sys24_catalogue.supported, games))), (27, 26))
        self.assertEqual([(item['set'], item['reason']) for item in games if not sys24_catalogue.supported(item)], [('sspirtfc', 'not_working')])

    def test_an_encrypted_set_names_its_key_and_a_plain_one_none(self):
        for item in sys24_catalogue.games():
            self.assertEqual([key['bytes'] for key in sys24_catalogue.key_files(item)], [0x2000] if item['mapper'] == 'fd1094' else [], item['set'])

    def test_a_disk_is_160_tracks_and_a_rom_game_has_none(self):
        for item in sys24_catalogue.games():
            floppy = [region['bytes'] for region in item['regions'] if region['tag'] == 'floppy']
            self.assertEqual(floppy, [160 * item['setup']['track_bytes']] if item['setup']['track_bytes'] else [], item['set'])
        self.assertEqual(sys24_catalogue.by_set()['bnzabros']['setup']['latch_table'], [2, 4, 0, 5, 7, 3, 1, 6])

    def test_every_set_has_programs_of_its_own(self):
        seen = [frozenset((f['crc32'], f['bytes']) for f in sys24_catalogue.program_files(item)) for item in sys24_catalogue.games()]
        self.assertEqual(len(seen), len(set(seen)))

    def test_the_catalogue_holds_no_key_no_disk_and_no_program(self):
        games = json.loads((ASSETS / sys24_catalogue.RESOURCE).read_bytes())['games']
        fields = {field for item in games for region in item['regions'] for entry in region['loads'] for field in entry}
        self.assertLessEqual(fields, {'op', 'name', 'offset', 'bytes', 'crc32', 'sha1', 'bad_dump', 'no_dump'})

    def test_the_bundled_file_is_what_the_builder_writes(self):
        if not CACHE.is_dir():
            self.skipTest('the pinned MAME driver is not cached')
        self.assertEqual(builder.encode(builder.build(CACHE, offline=True)), (ROOT / 'assets/sys24-catalogue.json').read_bytes())


class BoardTests(unittest.TestCase):
    def test_what_the_board_is_told_of_a_set(self):
        sets = sys24_catalogue.by_set()
        self.assertEqual(sys24_board.settings(sets['bnzabros']).hex(), '002d' + '00' + '01' + '0204000507030106' + '00')
        self.assertEqual(sys24_board.settings(sets['roughrac']).hex(), '002d' + '02' + '00' + '0001020304050607' + '01')
        self.assertEqual(len(sys24_board.resting_ports(sets['hotrod'])), 27)
        self.assertEqual([(c['channel'], c['kind'], c['player']) for c in sets['hotrod']['analogue']], [*((n, 'dial', n + 1) for n in range(4)), *((n + 4, 'pedal', n + 1) for n in range(4))])
        self.assertEqual(sys24_board.board_region(sets['hotrod'])[13:], bytes((255, 1, 1, 1, 1, 0)))
        self.assertEqual([(c['channel'], c['kind'], c['max']) for c in sets['sgmastj']['analogue']], [(0, 'dial', 0xfff), (4, 'pedal', 0xbf)])

    def test_the_sets_the_stage_converts(self):
        refused = [item['set'] for item in sys24_catalogue.games() if sys24_catalogue.supported(item) and sys24_board.convertible(item)]
        self.assertEqual(refused, ['mahmajn', 'mahmajn2'])          # their panel

    def test_the_processors_of_a_plain_and_of_an_encrypted_set(self):
        sets = sys24_catalogue.by_set()
        main, sub = sys24_board.cpus({'settings': sys24_board.settings(sets['bnzabros']), 'romboard': b''})
        self.assertEqual(([region.name for region in main.regions], sub.encrypted), (['rom', 'ram_main', 'ram_sub', 'board'], False))
        main, sub = sys24_board.cpus({'settings': sys24_board.settings(sets['crkdown']), 'opcodes': bytes(3 * sys24_board.RAM)})
        self.assertEqual((main.encrypted, sub.encrypted, [(region.name, region.number, region.swept) for region in sub.regions[3:]]), (False, True, [(f'image{n}', 5 + n, False) for n in range(3)]))

    def test_a_player_the_game_does_not_have_has_no_coin(self):
        class Found:
            set_name = 'bnzabros'
        coins = {row[1] for port in sys24_board.played(Found)['inputs'].values() for row in port['inputs'] if row[1].startswith('coin')}
        self.assertEqual(coins, {'coin1', 'coin2'})
        Found.set_name = 'hotrod'
        self.assertEqual({row[1] for port in sys24_board.played(Found)['inputs'].values() for row in port['inputs'] if row[1].startswith('coin')}, {'coin1', 'coin2', 'coin3', 'coin4'})

    def test_the_coin_slots_of_quiz_rouka_follow_its_chute_switch(self):
        class Found:
            set_name = 'qrouka'
        game = sys24_board.played(Found)
        mapped = arcade_game.controls(sys24_board.MACHINE, game)
        when = arcade_game.conditions(sys24_board.MACHINE, mapped, sys24_board.controls(game))
        service, switches = sys24_board.PORTS.index('SERVICE'), sys24_board.PORTS.index('DSW')
        self.assertEqual(len(mapped), len(set(mapped)))
        for chute, slots in ((8, {0: 0x01, 1: 0x02, 2: 0x02, 3: 0x01}), (0, {0: 0x80, 1: 0x40, 2: 0x02, 3: 0x01})):
            read = [row for row in mapped if row[0] == service and row[2] == arcade_game.ACTIONS['coin'] and (row not in when or when[row] == (switches, 8, chute))]
            self.assertEqual({player: sum(mask for _, seat, _, mask in read if seat == player) for player in range(4)}, slots)
        self.assertEqual([item['set'] for item in sys24_catalogue.games() if sys24_board.controls(item)['when']], ['qrouka'])

    def test_the_names_are_file_names(self):
        for item in filter(sys24_catalogue.supported, sys24_catalogue.games()):
            self.assertFalse(set(sys24.display_title(item['title'])) & set('\\/:*?"<>|'), item['title'])


class RomsetTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def zip(self, name, members):
        path = self.folder / (name + '.zip')
        with zipfile.ZipFile(path, 'w') as archive:
            for member in members:
                archive.writestr(member, blob(member))
        return path

    def test_the_disk_tells_the_games_apart(self):
        self.assertEqual(sys24.read_set(self.zip('one', ['bios1', 'bios2', 'alpha.img']), GAMES).set_name, 'alpha')
        found = sys24.read_set(self.zip('two', ['bios1', 'bios2', 'beta.img', 'x.key']), GAMES)
        self.assertEqual((found.set_name, found.system_id), ('beta', 'sys24'))
        text = json.dumps(found.metadata(), default=str)
        self.assertNotIn('x.key', text)
        self.assertNotIn(hashlib.sha1(blob('x.key')).hexdigest(), text)

    def test_a_missing_key_or_disk_is_named(self):
        with self.assertRaisesRegex(ValueError, r'x\.key.*never supplies one'):
            sys24.read_set(self.zip('beta', ['bios1', 'bios2', 'beta.img']), GAMES)
        with self.assertRaisesRegex(ValueError, r'incomplete: missing .*\.img'):
            sys24.read_set(self.zip('old', ['bios1', 'bios2', 'bb-disk.bin']), GAMES)

    def test_the_profile_refuses_with_a_sentence_and_leaves_other_archives(self):
        with patch.object(sys24_catalogue, 'games', lambda: GAMES):
            self.assertIsNone(SEGA_SYSTEM24.identify_path(self.zip('alpha', ['bios1', 'bios2', 'alpha.img']), '.zip', None))      # nothing is announced to a player
            with self.assertRaisesRegex(UnsupportedConsoleError, 'in development'):
                SEGA_SYSTEM24.identify_path(self.zip('alpha', ['bios1', 'bios2', 'alpha.img']), '.zip', 'sys24')
            self.assertIsNone(SEGA_SYSTEM24.identify_path(self.zip('other', ['alpha']), '.zip', None))
        self.assertTrue(SEGA_SYSTEM24.developer_only)
        self.assertFalse(SEGA_SYSTEM24.available())


if __name__ == '__main__':
    unittest.main()
