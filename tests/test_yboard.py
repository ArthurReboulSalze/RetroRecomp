"""Sega Y Board catalogue, romset identification and profile. Synthetic ZIPs only; no ROMs needed."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import zlib

from retrorecomp import arcade_game, sega_cabinets, xboard_catalogue, yboard, yboard_board, yboard_catalogue
from retrorecomp.paths import ASSETS
from retrorecomp.systems import UnsupportedConsoleError
from retrorecomp.systems.sega_yboard import SEGA_YBOARD
from tools import build_yboard_catalogue as builder

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / '.deps' / ('mame-yboard-' + builder.MAME_REVISION[:7])


def blob(seed, size=4096):
    return (hashlib.sha256(seed.encode()).digest() * (size // 32 + 1))[:size]


def load(name, offset=0):
    data = blob(name)
    return {'op': 'load16_byte', 'name': name, 'offset': offset, 'bytes': len(data), 'crc32': zlib.crc32(data), 'sha1': hashlib.sha1(data).hexdigest()}


GAMES = [{'set': 'alpha', 'parent': '', 'title': 'Alpha (World, Rev A)', 'company': 'Sega', 'support': 'phase1', 'reason': '', 'rotation': 0, 'board': 'yboard', 'mapper': 'none',
          'input': 'x', 'machine': 'yboard', 'regions': [{'tag': 'maincpu', 'bytes': 0x2000, 'erase': None, 'loads': [load('a1'), load('a2', 1)]},
                                                         {'tag': 'ysprites', 'bytes': 0x1000, 'erase': None, 'loads': [load('gfx')]}]}]


def controls(name):
    return [(c['channel'], c['kind'], c['default'], c['min'], c['max'], c['reverse']) for c in yboard_catalogue.by_set()[name]['analogue']]


class CatalogueTests(unittest.TestCase):
    def test_integrity_scope_and_reasons(self):
        self.assertEqual(hashlib.sha256((ASSETS / yboard_catalogue.RESOURCE).read_bytes()).hexdigest(), yboard_catalogue.SHA256)
        games = yboard_catalogue.games()
        self.assertEqual((len(games), sum(map(yboard_catalogue.supported, games))), (21, 20))
        self.assertEqual([(item['set'], item['reason']) for item in games if not yboard_catalogue.supported(item)], [('pdriftl', 'link_board')])
        for item in games:
            self.assertTrue(yboard_catalogue.program_files(item), item['set'])
            self.assertEqual(bool(yboard_board.convertible(item)), not yboard_catalogue.supported(item))

    def test_no_program_of_a_board_that_nothing_runs(self):
        games = json.loads((ASSETS / yboard_catalogue.RESOURCE).read_bytes())['games']
        self.assertEqual({region['tag'] for item in games for region in item['regions']}, set(yboard_board.IMAGES))

    def test_the_controls_of_three_cabinets(self):
        self.assertEqual(controls('gloc'), [(3, 'ad_stick_y', 0x80, 0x40, 0xc0, True), (4, 'ad_stick_z', 0x80, 0, 0xff, False), (5, 'ad_stick_x', 0x80, 0x20, 0xe0, False)])
        self.assertEqual(controls('pdrift'), [(3, 'pedal2', 0, 0, 0xff, False), (4, 'pedal', 0, 0, 0xff, False), (5, 'paddle', 0x80, 0x20, 0xe0, False)])
        self.assertEqual(yboard_board.controls(yboard_catalogue.by_set()['rchase']), {'analogs': [], 'guns': 2, 'toggles': []})
        self.assertEqual(yboard_board.controls(yboard_catalogue.by_set()['pdrift'])['toggles'], [('GENERAL', 0x20, 'Gear Shift')])

    def test_the_gear_lever_of_power_drift_is_the_only_button_that_stays(self):
        self.assertEqual({item['set'] for item in yboard_catalogue.games() if item['toggles']}, {item['set'] for item in yboard_catalogue.games() if item['set'].startswith('pdrift')})
        self.assertEqual(yboard_catalogue.by_set()['pdrift']['toggles'], [['GENERAL', 0x20]])

    def test_the_gear_lever_says_its_gear_in_every_power_drift(self):
        for item in yboard_catalogue.games():
            if item['toggles']:
                self.assertEqual(arcade_game.toggle_notices(yboard_board.controls(item)), [(1, 1, 'Gear Shift')], item['set'])

    def test_the_bundled_file_is_what_the_builder_writes(self):
        if not CACHE.is_dir():
            self.skipTest('the pinned MAME driver is not cached')
        self.assertEqual(builder.encode(builder.build(CACHE, offline=True)), (ROOT / 'assets/yboard-catalogue.json').read_bytes())

    def test_no_program_rom_is_shared_with_the_x_board(self):
        mine, other = ({(f['crc32'], f['bytes']) for found in catalogue.games() for f in catalogue.program_files(found)} for catalogue in (yboard_catalogue, xboard_catalogue))
        self.assertFalse(mine & other)


class BoardTests(unittest.TestCase):
    def test_what_the_board_is_told_of_a_set(self):
        sets = yboard_catalogue.by_set()
        self.assertEqual(yboard_board.resting_ports(sets['gforce2']).hex(), 'ffffff7eff' + '808080' + '80808080')
        self.assertEqual(yboard_board.resting_ports(sets['pdrift']).hex()[10:], 'ffffff' + '000080' + '80')        # nothing is wired to the direct inputs
        self.assertEqual(yboard_board.board_region(sets['pdrift'])[:2], bytes((0, 0b111000)))
        self.assertEqual(yboard_board.board_region(sets['rchase'])[:2], bytes((2, 0)))

    def test_a_gun_aims_where_the_game_shows_its_marker(self):
        sets = yboard_catalogue.by_set()
        tables = lambda name: yboard_board.board_region(sets[name])[9:]
        plain = tables('gforce2')           # the whole picture, from 0 to 255
        self.assertEqual((len(plain), plain[0], plain[319], plain[320], plain[-1]), (320 + 224, 0, 255, 0, 255))
        low_x, high_x, low_y, high_y = (*yboard_board.AIM['rchase'][0][0], *yboard_board.AIM['rchase'][0][1])
        found = tables('rchase')
        for x in range(low_x + 6, high_x - 4):
            self.assertLess(abs(low_x + found[x] * (high_x - low_x) / 255 - x), 1)
        for y in range(low_y + 4, high_y - 4):
            self.assertLess(abs(low_y + found[320 + y] * (high_y - low_y) / 255 - y), 1)
        self.assertEqual((found[0], found[319], found[320], found[-1]), (4, 251, 4, 251))

    def test_the_accelerator_comes_before_the_brake(self):
        rows = yboard_board.controls(yboard_catalogue.by_set()['pdrift'])['analogs']
        self.assertEqual([(row[0], row[2], row[4]) for row in rows], [('ARCADE_PEDAL', 4, 1), ('ARCADE_PEDAL', 3, 0), ('ARCADE_WHEEL', 5, 0)])

    def test_a_held_direction_crosses_no_stick_or_wheel_slower_than_24_frames(self):
        steps = lambda rows: sorted({row[9] for row in rows if row[0] in ('ARCADE_STICK_X', 'ARCADE_STICK_Y', 'ARCADE_WHEEL')})
        sets = {**xboard_catalogue.by_set(), **yboard_catalogue.by_set()}
        # Galaxy Force 2 and Thunder Blade: MAME's 4 would take 32 frames. After Burner II and Power Drift stay as MAME has them (24 frames at most).
        self.assertEqual([steps(sega_cabinets.controls(sets[name])['analogs']) for name in ('gforce2', 'thndrbld', 'gpriders', 'aburner2', 'pdrift', 'smgp')],
                         [[8], [8], [8], [4], [4], [4]])
        for name, game in sets.items():
            for row in sega_cabinets.controls(game)['analogs']:
                if row[0] in ('ARCADE_STICK_X', 'ARCADE_STICK_Y', 'ARCADE_WHEEL'):
                    self.assertLessEqual(max(row[6] - row[7], row[7] - row[5]), 24 * row[9], (name, row[0]))

    def test_the_throttle_of_galaxy_force_is_turned(self):
        sets = yboard_catalogue.by_set()
        turned = {name: [row[3] for row in yboard_board.controls(sets[name])['analogs'] if row[0] == 'ARCADE_SPRING'] for name in ('gforce2', 'gloc')}
        self.assertEqual(turned, {'gforce2': [0], 'gloc': [1]})

    def test_the_processors(self):
        main, (sound,) = yboard_board.cpus()
        self.assertEqual([(cpu.index, [(region.base, region.size) for region in cpu.regions]) for cpu in main],
                         [(0, [(0, 0x80000), (0x0c0000, 0x10000), (0x1f0000, 0x10000)]), *((n, [(0, 0x40000), (0x0c0000, 0x10000), (0x1f0000, 0x10000)]) for n in (1, 2))])
        self.assertEqual([row.role for row in yboard_board.MACHINE.cpus({})], ['main', 'sub', 'sub2', 'sound'])

    def test_a_route_is_its_set_s_own_and_the_same_each_time(self):
        game = yboard_catalogue.by_set()['pdrift']
        first = sega_cabinets.walk('yboard', game, 'a' * 64, 0, 2400)
        self.assertEqual(first, sega_cabinets.walk('yboard', game, 'a' * 64, 0, 2400))
        self.assertNotEqual(first, sega_cabinets.walk('xboard', game, 'a' * 64, 0, 2400))
        self.assertIn('a4=255', first)          # the accelerator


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

    def test_a_set_is_recognised_by_content(self):
        found = yboard.read_set(self.zip('renamed', ['a1', 'a2', 'gfx']), GAMES)
        self.assertEqual((found.set_name, found.system_id, found.supported, found.title), ('alpha', 'yboard', True, 'Alpha (World, Rev A)'))

    def test_the_profile_refuses_with_a_sentence_and_leaves_other_archives(self):
        with patch.object(yboard_catalogue, 'games', lambda: GAMES):
            self.assertIsNone(SEGA_YBOARD.identify_path(self.zip('alpha', ['a1', 'a2', 'gfx']), '.zip', None))      # nothing is announced to a player
            with self.assertRaisesRegex(UnsupportedConsoleError, 'in development'):
                SEGA_YBOARD.identify_path(self.zip('alpha', ['a1', 'a2', 'gfx']), '.zip', 'yboard')
            self.assertIsNone(SEGA_YBOARD.identify_path(self.zip('other', ['gfx']), '.zip', None))
        self.assertTrue(SEGA_YBOARD.developer_only)
        self.assertFalse(SEGA_YBOARD.available())


class ChipTests(unittest.TestCase):
    def test_the_sprites_and_the_rotation(self):
        try:
            from retrorecomp.core import toolchain
            toolchain()
        except Exception as error:      # no compiler in this installation
            self.skipTest(f'no C toolchain: {error}')
        from tools import yboard_chips_selftest
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = yboard_chips_selftest.main()
        self.assertEqual(code, 0, output.getvalue())


if __name__ == '__main__':
    unittest.main()
