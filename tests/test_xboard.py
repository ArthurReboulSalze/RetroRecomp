"""Sega X Board catalogue, romset identification and profile. Synthetic ZIPs only; no ROMs and no keys needed."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import zlib

from retrorecomp import arcade_game, sega_cabinets, sys16_catalogue, sys18_catalogue, xboard, xboard_board, xboard_catalogue
from retrorecomp.paths import ASSETS
from retrorecomp.systems.sega_xboard import SEGA_XBOARD
from tools import build_xboard_catalogue as builder

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / '.deps' / ('mame-xboard-' + builder.MAME_REVISION[:7])


def blob(seed, size=4096):
    digest = hashlib.sha256(seed.encode()).digest()
    return (digest * (size // 32 + 1))[:size]


def load(name, offset=0):
    data = blob(name)
    return {'op': 'load16_byte', 'name': name, 'offset': offset, 'bytes': len(data), 'crc32': zlib.crc32(data), 'sha1': hashlib.sha1(data).hexdigest()}


def game(name, parent, programs, title, key=None, support='phase1', reason=''):
    regions = [{'tag': 'maincpu', 'bytes': 0x2000, 'erase': None, 'loads': [load(n, i) for i, n in enumerate(programs)]},
               {'tag': 'gfx1', 'bytes': 0x1000, 'erase': None, 'loads': [load('gfx')]}]
    if key:
        regions.append({'tag': 'maincpu:key', 'bytes': 0x1000, 'erase': None, 'loads': [load(key)]})
    return {'set': name, 'parent': parent, 'title': title, 'company': 'Sega', 'support': support, 'reason': reason, 'rotation': 0, 'board': 'xboard',
            'mapper': 'fd1094' if key else 'none', 'regions': regions, 'input': 'x', 'machine': 'sega_xboard'}


GAMES = [game('alpha', '', ['a1', 'a2'], 'Alpha: The Game (Ver 1, deluxe/upright)'), game('alphak', 'alpha', ['b1', 'b2'], 'Alpha (Key)', key='x.key'),
         game('twin', '', ['c1', 'c2'], 'Twin', support='excluded', reason='two_boards')]


def controls(name):
    return [(c['channel'], c['kind'], c['default'], c['min'], c['max'], c['reverse'], c['player']) for c in xboard_catalogue.by_set()[name]['analogue']]


def programs(catalogue):
    return {(item['crc32'], item['bytes']) for found in catalogue.games() for item in catalogue.program_files(found)}


class CatalogueTests(unittest.TestCase):
    def test_integrity_scope_and_reasons(self):
        self.assertEqual(hashlib.sha256((ASSETS / xboard_catalogue.RESOURCE).read_bytes()).hexdigest(), xboard_catalogue.SHA256)
        games = xboard_catalogue.games()
        self.assertEqual((len(games), sum(map(xboard_catalogue.supported, games))), (43, 23))
        self.assertEqual(xboard_catalogue.catalogue()['source']['revision'], builder.MAME_REVISION)
        for item in games:
            self.assertTrue(xboard_catalogue.program_files(item), item['set'])
            self.assertEqual(bool(xboard_catalogue.unsupported_reason(item)), not xboard_catalogue.supported(item))
            if not xboard_catalogue.supported(item):
                self.assertIn(item['reason'], xboard_catalogue.REASONS, item['set'])

    def test_an_encrypted_set_names_its_key_and_a_plain_one_none(self):
        for item in filter(xboard_catalogue.supported, xboard_catalogue.games()):
            keys = xboard_catalogue.key_files(item)
            self.assertEqual([key['bytes'] for key in keys], [0x2000] if item['mapper'] == 'fd1094' else [], item['set'])

    def test_the_catalogue_holds_no_key_and_no_program(self):
        games = json.loads((ASSETS / xboard_catalogue.RESOURCE).read_bytes())['games']
        fields = {field for item in games for region in item['regions'] for entry in region['loads'] for field in entry}
        self.assertLessEqual(fields, {'op', 'name', 'offset', 'bytes', 'crc32', 'sha1', 'bad_dump', 'no_dump'})
        self.assertFalse({'commcpu', 'motorcpu'} & {region['tag'] for item in games for region in item['regions']})

    def test_the_controls_of_three_cabinets(self):
        sets = xboard_catalogue.by_set()
        self.assertEqual(controls('aburner2')[:3], [(0, 'ad_stick_x', 0x80, 0x20, 0xe0, False, 1), (1, 'ad_stick_y', 0x80, 0x40, 0xc0, True, 1),
                                                    (2, 'ad_stick_z', 0x80, 0, 0xff, False, 1)])
        self.assertEqual(controls('smgp'), [(0, 'paddle', 0x80, 0x38, 0xc8, False, 1), (1, 'pedal', 0x38, 0x38, 0xb8, False, 1),
                                            (2, 'pedal2', 0x28, 0x28, 0xa8, False, 1)])
        self.assertEqual([(row[1], row[6]) for row in controls('loffire')], [('lightgun_x', 1), ('lightgun_y', 1), ('lightgun_x', 2), ('lightgun_y', 2)])
        self.assertEqual((sets['smgp']['cabinet'], sets['lastsurv']['players'], sets['rascot']['reason'], sets['gprider']['reason'], sets['aburner']['reason']),
                         ('smgp', 2, 'not_working', 'two_boards', 'incomplete_dump'))

    def test_the_switches_name_the_board_s_own_ports(self):
        for item in filter(xboard_catalogue.supported, xboard_catalogue.games()):
            self.assertTrue({dip['port'] for dip in xboard_catalogue.dips(item)} <= {'IO1PORTC', 'IO1PORTD'}, item['set'])
        self.assertIn('Throttle Lever', [dip['name'] for dip in xboard_catalogue.dips(xboard_catalogue.by_set()['aburner2'])])

    def test_the_bundled_file_is_what_the_builder_writes(self):
        if not CACHE.is_dir():
            self.skipTest('the pinned MAME driver is not cached')
        self.assertEqual(builder.encode(builder.build(CACHE, offline=True)), (ROOT / 'assets/xboard-catalogue.json').read_bytes())

    def test_no_program_rom_is_shared_with_the_system_16_family(self):
        for other in (sys16_catalogue, sys18_catalogue):
            self.assertFalse(programs(xboard_catalogue) & programs(other))


class BoardTests(unittest.TestCase):
    def test_what_the_board_is_told_of_a_set(self):
        sets = xboard_catalogue.by_set()
        self.assertEqual(xboard_board.settings(sets['aburner2']), {'road_behind': 1, 'level_6_is_4': 0, 'motor_port': 1, 'adc_reverse': 0})
        self.assertEqual(xboard_board.settings(sets['loffire'])['adc_reverse'], 0b1010)
        self.assertEqual(xboard_board.settings(sets['gpriders'])['level_6_is_4'], 1)
        self.assertEqual(xboard_board.resting_ports(sets['aburner2']).hex(), 'bfffffffffdd' + '8080808080' + '101010')

    def test_the_guns_of_line_of_fire_are_set_before_a_route(self):
        sets = xboard_catalogue.by_set()
        for name, set_first in (('loffire', True), ('aburner2', False)):
            for _, frames, text in xboard_board.routes(sets[name], 'a' * 64, 'standard', 3600):
                at = [int(row.split()[0]) for row in text.splitlines()]
                self.assertEqual(at, sorted(at))
                self.assertLess(at[-1], frames)
                self.assertEqual(text.startswith(xboard_board.gun_setting()), set_first)

    def test_the_window_sets_the_guns_of_line_of_fire_on_a_first_start(self):
        """A player with one pointer cannot leave the game's own adjustment screen (both guns are asked for): the game carries its rows, played unseen."""
        sets = xboard_catalogue.by_set()
        for name, carried in (('loffire', True), ('loffirej', True), ('loffireu', True), ('aburner2', False), ('smgp', False)):
            rows = xboard_board.MACHINE.gun_setting(sets[name])
            self.assertEqual(rows is not None, carried, name)
            if carried:
                self.assertEqual('\n'.join(rows), xboard_board.gun_setting())
                self.assertIn('"' + '\\n'.join(rows) + '\\n"', arcade_game.game_source(xboard_board.MACHINE, sets[name], 'Line of Fire'))

    def test_a_reversed_pedal_rests_at_its_high_end(self):
        sets = xboard_catalogue.by_set()
        pedals = lambda name: [(row[4], row[5], row[6], row[7]) for row in sega_cabinets.controls(sets[name])['analogs'] if row[0] == 'ARCADE_PEDAL']
        self.assertEqual(pedals('gpriders'), [(1, 16, 239, 239), (0, 16, 239, 239)])
        self.assertEqual(pedals('smgp'), [(1, 56, 184, 56), (0, 40, 168, 40)])
        self.assertEqual(xboard_board.resting_channels(sets['gpriders'])[1:3], bytes((239, 239)))
        text = sega_cabinets.walk('xboard', sets['gpriders'], 'a' * 64, 1, 18000)
        self.assertGreater(text.count('a1=16 '), 2 * text.count('a1=239 '))

    def test_a_flight_throttle_comes_back_to_the_middle_speed(self):
        # A pad's right stick or two free buttons: pushed up (the stick's negative way, turned) it goes to the high value, After Burner II's faster one; let go, to
        # MAME's resting value 128, the middle speed on the gauge (6 December 2026). Not one free button lost: the gun and the missile keep Buttons 1 and 2.
        from retrorecomp.arcade_game import analog_rows
        sets = xboard_catalogue.by_set()
        for name in ('aburner2', 'thndrbld'):
            (row,) = [row for row in sega_cabinets.controls(sets[name])['analogs'] if row[0] == 'ARCADE_SPRING']
            self.assertEqual((row[3], row[4], row[5], row[6], row[7]), (1, 0, 0, 255, 128), name)
        rows = analog_rows([(0, 0, 0, 0x10), (0, 0, 1, 0x20)], sega_cabinets.controls(sets['aburner2']))
        self.assertEqual([row[-2:] for row in rows if row[0] == 'ARCADE_SPRING'], [(2, 3)])
        self.assertNotIn('ARCADE_THROTTLE', {row[0] for game in sets.values() for row in sega_cabinets.controls(game)['analogs']})

    def test_the_processors_and_the_sets_the_stage_converts(self):
        can = sorted(item['set'] for item in xboard_catalogue.games() if not xboard_board.convertible(item))
        self.assertEqual(sorted(item['set'] for item in xboard_catalogue.games() if xboard_catalogue.supported(item) and item['set'] not in can), ['lastsurv'])      # its knob
        (main, sub), (sound,) = xboard_board.cpus({})
        self.assertEqual((main.index, sub.index, [region.base for region in sub.regions]), (0, 1, [0, 0x80000, 0xa0000]))
        for text in ('m68000_cpu0', 'm68000_cpu1', 'z80_cpu0', 'sega_arcade/sega_math.c'):
            self.assertIn(text, xboard_board.cmake({}))
        # an encrypted main 68000 has one swept region an image, and a second sound board a Z80 of its own
        images = {'opcodes': bytes(3 * xboard_board.PROGRAM), 'soundcpu2': b''}
        (main, sub), sounds = xboard_board.cpus(images)
        self.assertEqual((main.encrypted, sub.encrypted, len(sounds)), (True, False, 2))
        self.assertEqual([(region.name, region.number) for region in main.regions if region.swept], [('rom', 1), ('rom1', 4), ('rom2', 5)])
        self.assertIn('XBOARD_SOUND2', xboard_board.cmake(images))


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

    def test_a_set_is_recognised_by_content_and_gets_a_file_name_title(self):
        found = xboard.read_set(self.zip('renamed', ['a1', 'a2', 'gfx']), GAMES)
        self.assertEqual((found.set_name, found.system_id, found.supported), ('alpha', 'xboard', True))
        self.assertEqual(found.title, 'Alpha - The Game (Ver 1, deluxe-upright)')
        for item in filter(xboard_catalogue.supported, xboard_catalogue.games()):
            self.assertFalse(set(xboard.display_title(item['title'])) & set('\\/:*?"<>|'), item['title'])

    def test_a_missing_key_is_named_and_a_present_one_never_enters_the_report(self):
        with self.assertRaisesRegex(ValueError, r'x\.key.*never supplies one'):
            xboard.read_set(self.zip('alphak', ['b1', 'b2', 'gfx']), GAMES)
        found = xboard.read_set(self.zip('alphak', ['b1', 'b2', 'gfx', 'x.key']), GAMES)
        self.assertIn('x.key', {item['name'] for item in found.members})
        text = json.dumps(found.metadata(), default=str)
        self.assertNotIn('x.key', text)
        self.assertNotIn(hashlib.sha1(blob('x.key')).hexdigest(), text)

    def test_a_set_out_of_the_scope_is_read_with_its_reason(self):
        found = xboard.read_set(self.zip('twin', ['c1', 'c2', 'gfx']), GAMES)
        self.assertEqual((found.supported, found.reason), (False, 'two_boards'))
        self.assertFalse(xboard.looks_like_zip(self.zip('other', ['gfx']), GAMES))

    def test_the_profile_takes_its_own_romsets_and_leaves_other_archives(self):
        with patch.object(xboard_catalogue, 'games', lambda: GAMES):
            alpha = self.zip('alpha', ['a1', 'a2', 'gfx'])
            self.assertIs(SEGA_XBOARD.identify_path(alpha, '.zip', None), SEGA_XBOARD)
            self.assertIs(SEGA_XBOARD.identify_path(alpha, '.zip', 'xboard'), SEGA_XBOARD)
            self.assertIsNone(SEGA_XBOARD.identify_path(alpha, '.zip', 'cps1'))
            self.assertIsNone(SEGA_XBOARD.identify_path(self.zip('other', ['gfx']), '.zip', None))
        self.assertFalse(SEGA_XBOARD.developer_only)
        self.assertTrue(SEGA_XBOARD.available())

class ChipTests(unittest.TestCase):
    def test_the_chips_of_the_board(self):
        try:
            from retrorecomp.core import toolchain
            toolchain()
        except Exception as error:      # no compiler in this installation
            self.skipTest(f'no C toolchain: {error}')
        import contextlib
        import io
        from tools import sega_math_selftest, xboard_chips_selftest
        for tool in (xboard_chips_selftest, sega_math_selftest):
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = tool.main()
            self.assertEqual(code, 0, output.getvalue())


if __name__ == '__main__':
    unittest.main()
