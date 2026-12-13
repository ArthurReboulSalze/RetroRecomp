"""Konami GX400 catalogue, romset identification, board description and profile. Synthetic ZIPs only; no ROM needed."""
from collections import Counter
import contextlib
import hashlib
import io
from pathlib import Path
import random
import re
import shutil
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile
import zlib

from retrorecomp import arcade_game, arcade_regions, capcom_sets, gx400, gx400_board, gx400_catalogue, konami_catalogue, konami_machine
from retrorecomp.core import ConversionError
from retrorecomp.paths import ASSETS
from retrorecomp.stamp_units import units
from retrorecomp.systems.konami_gx400 import KONAMI_GX400
from tools import build_gx400_catalogue as builder, gx400_chips_selftest

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / '.deps' / ('mame-gx400-' + builder.MAME_REVISION[:7])


def blob(seed, size=4096):
    return (hashlib.sha256(seed.encode()).digest() * (size // 32 + 1))[:size]


def load(name, offset=0):
    data = blob(name)
    return {'op': 'load16_byte', 'name': name, 'offset': offset, 'bytes': len(data), 'crc32': zlib.crc32(data), 'sha1': hashlib.sha1(data).hexdigest()}


GAMES = [{'set': 'alpha', 'parent': '', 'title': 'Alpha: One (World?)', 'company': 'Konami', 'support': 'phase1', 'reason': '', 'rotation': 0, 'board': 'salamand', 'mapper': '',
          'input': 'x', 'machine': 'salamand', 'players': 2, 'regions': [{'tag': 'maincpu', 'bytes': 0x2000, 'erase': None, 'loads': [load('a1'), load('a2', 1)]},
                                                                         {'tag': 'audiocpu', 'bytes': 0x1000, 'erase': None, 'loads': [{**load('snd'), 'op': 'load'}]}]}]


def archive(folder, names, name='alpha.zip'):
    path = Path(folder) / name
    with zipfile.ZipFile(path, 'w') as file:
        for member in names:
            file.writestr(member, blob(member))
    return path


class CatalogueTests(unittest.TestCase):
    def test_integrity_scope_and_reasons(self):
        self.assertEqual(hashlib.sha256((ASSETS / gx400_catalogue.RESOURCE).read_bytes()).hexdigest(), gx400_catalogue.SHA256)
        games = gx400_catalogue.games()
        self.assertEqual((len(games), sum(map(gx400_catalogue.supported, games))), (24, 19))
        self.assertEqual({game['set'] for game in games if not gx400_catalogue.supported(game)}, {'bubsys', 'bs_gradius', 'bs_gwarrior', 'bs_rf2', 'bs_twinbee'})
        self.assertEqual({game['reason'] for game in games if not gx400_catalogue.supported(game)}, {'bubble_system'})
        self.assertEqual(Counter(game['board'] for game in games if gx400_catalogue.supported(game)),
                         {'nemesis': 2, 'konamigt': 1, 'rf2_gx400': 1, 'gx400': 2, 'gradius': 1, 'salamand': 5, 'blkpnthr': 1, 'citybomb': 2, 'hcrash': 2, 'nyanpani': 2})

    def test_what_a_set_needs(self):
        sets = gx400_catalogue.by_set()
        self.assertNotIn('pld', {region['tag'] for region in sets['salamandt']['regions']})         # a logic chip's dump: nothing loads it
        self.assertEqual({dip['port'] for dip in gx400_catalogue.dips(sets['salamand'])}, {'DSW0', 'DSW1', 'IN0', 'IN1'})
        for name, game in sets.items():                         # a macro without arguments once left the coins out of seven sets
            if gx400_catalogue.supported(game):
                kinds = {kind for port in game['inputs'].values() for _, kind, _ in port['inputs']}
                self.assertIn('coin1', kinds, name)
                self.assertEqual('joystick_up' in kinds, {'joystick_left', 'joystick_right'} <= kinds, name)        # a name C joins from two halves
        self.assertEqual(sets['twinbee']['inputs']['IN0']['default'], 0xff)
        self.assertEqual(sets['konamigt']['toggles'], [['IN1', 0x10]])                              # the gear lever
        used = {item['op'] for game in sets.values() for region in game['regions'] for item in region['loads'] if gx400_catalogue.supported(game)}
        self.assertLessEqual(used, set(arcade_regions.LAYOUTS) | {'reload', 'continue', 'ignore', 'fill', 'copy'})

    def test_no_program_rom_is_shared_with_the_konami_68000_boards(self):
        mine, other = ({(f['crc32'], f['bytes']) for game in catalogue.games() for f in catalogue.program_files(game)} for catalogue in (gx400_catalogue, konami_catalogue))
        self.assertFalse(mine & other)

    def test_the_bundled_file_is_what_the_builder_writes(self):
        if not CACHE.is_dir():
            self.skipTest('the pinned MAME driver is not cached')
        self.assertEqual(builder.encode(builder.build(CACHE, offline=True)), (ROOT / 'assets/gx400-catalogue.json').read_bytes())


class SetTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix='rr-gx400-')
        self.addCleanup(folder.cleanup)
        self.folder = folder.name

    def test_a_romset_is_read_by_its_contents(self):
        path = archive(self.folder, ('a1', 'a2', 'snd'), 'other-name.zip')
        self.assertTrue(gx400.looks_like_zip(path, GAMES))
        found = gx400.read_set(path, GAMES)
        self.assertEqual((found.set_name, found.system_id, found.tier, found.title), ('alpha', 'gx400', 'supported', 'Alpha - One (World)'))

    def test_an_incomplete_romset_is_refused(self):
        with self.assertRaises(ValueError):
            gx400.read_set(archive(self.folder, ('a1', 'a2')), GAMES)
        self.assertFalse(gx400.looks_like_zip(archive(self.folder, ('snd',), 'sound.zip'), GAMES))

    def test_the_profile_is_supported_and_takes_its_own_romsets(self):
        path = archive(self.folder, ('a1', 'a2', 'snd'))
        with patch.object(capcom_sets, 'looks_like_zip', return_value=True):
            self.assertIs(KONAMI_GX400.identify_path(path, '.zip', 'gx400'), KONAMI_GX400)
            self.assertIs(KONAMI_GX400.identify_path(path, '.zip', None), KONAMI_GX400)
            self.assertIsNone(KONAMI_GX400.identify_path(path, '.zip', 'konami'))
        self.assertIsNone(KONAMI_GX400.identify_path(path, '.zip', None))            # with the real catalogue the same archive is nobody's
        self.assertEqual((KONAMI_GX400.status, KONAMI_GX400.linux, KONAMI_GX400.developer_only, KONAMI_GX400.available()), ('supported', 'witnessed', False, True))
        self.assertEqual((KONAMI_GX400.netplay_session, KONAMI_GX400.netplay_seats), (True, 2))         # docs/KONAMI_GX400.md, section 4.2


class BoardTests(unittest.TestCase):
    def test_every_board_in_scope_is_modelled(self):
        sets = gx400_catalogue.by_set()
        self.assertEqual({name for name, game in sets.items() if gx400_board.refusal(game)}, {'bubsys', 'bs_gradius', 'bs_gwarrior', 'bs_rf2', 'bs_twinbee'})
        self.assertIn('Bubble System', gx400_board.refusal(sets['bs_twinbee']))

    def test_the_description_and_the_players_tables(self):
        for name, game in gx400_catalogue.by_set().items():
            if gx400_board.refusal(game):
                continue
            self.assertLessEqual(set(game['inputs']), set(gx400_board.PORTS), name)
            text = gx400_board.descriptor(game)
            self.assertTrue(text.startswith('gx400-board 1\nset ' + name + '\nboard ' + game['board'] + '\n'))
            self.assertLess(len(text), 1024)                # the text gx400_arcade.c takes
            self.assertIn(name, arcade_game.game_source(gx400_board.MACHINE, game, game['title']))

    def test_the_ports_and_the_boards_are_the_models(self):
        source = (ROOT / 'native/gx400_machine/gx400_board.c').read_text(encoding='utf-8')
        self.assertIn('{' + ', '.join(f'"{port}"' for port in gx400_board.PORTS) + '}', source)
        for name, board in gx400_board.BOARDS.items():
            row = source[source.index(f'.name = "{name}"'):]
            row = row[:row.find('{.name =') if '{.name =' in row else None]
            self.assertIn(f'.rom_bytes = 0x{board["program"]:05x}', row)
            if board['data']:
                self.assertIn(f'.data_base = 0x{board["data"]:06x}', row)
            else:
                self.assertNotIn('.data_base', row)
            for _, _, base, size, _ in board['ram']:
                self.assertIn(f'{{0x{base:06x}, ' + ('WORK_BYTES, WORK}' if size == 0x8000 else f'0x{size:x}, '), row)

    def test_every_header_the_sources_name_is_staged(self):
        """The GX400 and each family of the Konami 68000 boards copy their own lists: a header left out is only seen by a real conversion."""
        families = [konami_machine.native_files(konami_machine.unit(name)) for name in units('konami')]
        for files in (gx400_board.NATIVE_FILES, *families):
            staged = {Path(name).name for name in files}
            for name in files:
                text = (ROOT / 'native' / name).read_text(encoding='utf-8')
                own = {include.rsplit('/', 1)[-1] for include in re.findall(r'#include "([^"]+)"', text)}
                missing = {include for include in own if include not in staged and not include.startswith(('arcade_', 'cps1_opm', 'ym_opl', 'm68000_board', 'z80_board'))}
                self.assertEqual(missing, set(), name)

    def test_the_processors(self):
        sets = gx400_catalogue.by_set()
        (main,), (sound,) = gx400_board.processors(sets['blkpnthr'])
        self.assertEqual([(region.base, region.size, region.swept) for region in main.regions], [(0, 0x80000, True), (0x090000, 0x8000, False)])
        self.assertEqual((sound.swept, sound.ram), (((0, 0x8000),), ((0x8000, 0x8800),)))
        (main,), (sound,) = gx400_board.processors(sets['gradius'])     # the game is loaded at 0x10000; its ROM and its work RAM may hold code too
        self.assertEqual([(region.name, region.base, region.size, region.swept) for region in main.regions],
                         [('rom', 0, 0x10000, True), ('data', 0x080000, 0x40000, False), ('program', 0x010000, 0x10000, False), ('shapes', 0x030000, 0x10000, False), ('work', 0x070000, 0x4000, False)])
        self.assertEqual((sound.swept, sound.ram), (((0, 0x2000),), ((0x4000, 0x8800),)))

    def test_a_program_copied_to_ram_is_found_in_its_rom(self):
        rom = random.Random(5).randbytes(0x8000)
        ram = rom[0x1000:0x2000] + rom[0x6000:0x7000]           # two blocks, at two distances
        row = lambda offset: {'offset': offset, 'words': ram[offset:offset + 10].hex()}
        rows = [row(offset) for offset in (0x10, 0x20, 0x30, 0x1810, 0x1820, 0x1830)]
        made = gx400_board.copied_rows(rom, 0x2000, rows)
        self.assertFalse({(r['offset'], r['words']) for r in made} & {(r['offset'], r['words']) for r in rows})
        right = sum(ram[r['offset']:r['offset'] + 10].hex() == r['words'] for r in made)
        self.assertEqual(len(made) + len(rows), 0x2000 // 2 - 4)        # every even place a whole instruction fits after
        self.assertGreater(right, 0.99 * len(made))
        self.assertEqual(gx400_board.copied_rows(rom, 0x2000, rows[:2]), [])             # too few to say
        self.assertEqual(gx400_board.copied_rows(rom, 0x2000, [{'offset': 2 * n, 'words': '00' * 10} for n in range(9)]), [])      # not a copy

    def test_the_wheels_and_the_pedals(self):
        sets = gx400_catalogue.by_set()
        self.assertEqual({name for name, game in sets.items() if game.get('analogue')}, {'konamigt', 'rf2', 'hcrash', 'hcrashc', 'citybomb', 'citybombj'})
        self.assertEqual(gx400_board.controls(sets['hcrash']), {'toggles': [], 'analogs': [('ARCADE_WHEEL', 0, 0, 0, 0, 0, 255, 128, 50, 8), ('ARCADE_PEDAL', 0, 1, 0, 1, 0, 128, 0, 30, 10)]})
        # a held direction takes the wheel to its end in 16 frames, the Sega cabinets' rule (MAME's step: 26); a dial keeps MAME's
        self.assertEqual([(row[0], row[-1]) for row in gx400_board.controls(sets['konamigt'])['analogs']], [('ARCADE_DIAL', 5)])
        # Konami GT's lever: the window says « Gear: High » when its bit is set (the high gear, read from the dials on the model)
        self.assertEqual(gx400_board.controls(sets['konamigt'])['toggles'], [('IN1', 0x10, 'Gear Shift')])
        self.assertEqual(arcade_game.toggle_notices(gx400_board.controls(sets['konamigt'])), [(1, 1, 'Gear Shift')])
        self.assertIn('input WHEEL 128\ninput ACCEL 0\n', gx400_board.descriptor(sets['citybomb']))
        # City Bomber's cabinet has joysticks by default: declared as a wheel, a pad's left stick would not drive the car
        self.assertEqual(gx400_board.controls(sets['citybomb'])['analogs'], [])
        self.assertEqual(gx400_board.routes(sets['citybomb'], 'a' * 64, 'standard', 3600)[1][2].splitlines()[1], '600 080 000')
        self.assertNotIn(' a0=', gx400_board.routes(sets['citybomb'], 'a' * 64, 'standard', 3600)[1][2])
        # the controls of the cabinet the switches choose: Hyper Crash in the WEC Le Mans one has a pedal, not a button, to accelerate
        self.assertEqual(sets['hcrash']['inputs']['IN3']['inputs'], [])
        routes = gx400_board.routes(sets['hcrash'], 'ab', 'standard', 3600)
        self.assertTrue(all('a0=' in text and 'a1=' in text for name, _, text in routes if name == 'play'))

    def test_the_speech_chip_is_named_where_there_is_one(self):
        sets = gx400_catalogue.by_set()
        self.assertEqual([len(gx400_board.audio_model(sets[name])['chips']) for name in ('salamand', 'blkpnthr', 'nemesis', 'twinbee')], [3, 2, 2, 3])

    def test_the_images_of_a_set(self):
        game = {**GAMES[0], 'inputs': {'IN0': {'default': 224}}, 'analogue': []}
        files = {name: blob(name) for name in ('a1', 'a2', 'snd')}
        with patch.object(arcade_regions, 'members', return_value=files):
            images = gx400_board.images(SimpleNamespace(), game)
        self.assertEqual((set(images), images['maincpu'][:4], len(images['audiocpu'])), ({'maincpu', 'audiocpu', 'board'}, bytes((blob('a1')[0], blob('a2')[0], blob('a1')[1], blob('a2')[1])), 4096))
        self.assertIn(b'input IN0 224\n', images['board'])

    def test_the_chips_on_authored_data(self):
        folder = Path(tempfile.mkdtemp(prefix='rr-gx400-'))
        self.addCleanup(shutil.rmtree, folder, True)
        try:
            result = gx400_chips_selftest.run_checks(folder)
        except ConversionError as error:
            if 'CMake' not in str(error) and 'compiler' not in str(error):
                raise
            self.skipTest(str(error).splitlines()[0])
        self.assertEqual(result['failures'], [])
        self.assertGreaterEqual(result['passed'], 51)

    def test_the_builder_says_what_it_wrote(self):
        if not CACHE.is_dir():
            self.skipTest('the pinned MAME driver is not cached')
        with tempfile.TemporaryDirectory(prefix='rr-gx400-') as folder, contextlib.redirect_stdout(io.StringIO()) as said, \
                patch('sys.argv', ['build', '--offline', '--output', str(Path(folder) / 'out.json')]):
            builder.main()
        self.assertIn('24 sets, 19 in scope', said.getvalue())


if __name__ == '__main__':
    unittest.main()
