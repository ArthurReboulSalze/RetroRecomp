"""Konami 68000 boards: the memory regions and the board description (retrorecomp/konami_board.py). Authored data only; no ROM needed."""
import math
import random
import re
import shutil
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest import mock

from retrorecomp import arcade_game, arcade_regions, konami_base, konami_board, konami_catalogue, konami_machine, konami_routes, simulation_identity
from retrorecomp.core import ConversionError
from retrorecomp.stamp_units import units
from retrorecomp.systems import get_profile
from tools import konami_chips_selftest


def load(op, name, offset, size):
    return {'op': op, 'name': name, 'offset': offset, 'bytes': size}


class AssembleTests(unittest.TestCase):
    def region(self, loads, files, size=8, erase=None):
        return konami_board.assemble({'set': 'game', 'regions': [{'tag': 'maincpu', 'bytes': size, 'erase': erase, 'loads': loads}]}, files)['maincpu']

    def test_each_load_operation_places_its_bytes(self):
        self.assertEqual(self.region([load('load16_byte', 'a', 0, 4), load('load16_byte', 'b', 1, 4)], {'a': b'ACEG', 'b': b'BDFH'}), b'ABCDEFGH')
        self.assertEqual(self.region([load('load16_word_swap', 'a', 0, 8)], {'a': b'ABCDEFGH'}), b'BADCFEHG')
        self.assertEqual(self.region([load('load32_word', 'a', 0, 4), load('load32_word', 'b', 2, 4)], {'a': b'ABEF', 'b': b'CDGH'}), b'ABCDEFGH')
        self.assertEqual(self.region([load('load32_byte', 'a', 3, 2)], {'a': b'XY'}), b'\0\0\0X\0\0\0Y')
        self.assertEqual(self.region([load('load', 'a', 2, 2)], {'a': b'XY'}, erase=0xff), b'\xff\xffXY\xff\xff\xff\xff')

    def test_a_wrong_size_or_place_is_refused(self):
        with self.assertRaises(ValueError):
            self.region([load('load', 'a', 0, 4)], {'a': b''})
        with self.assertRaises(ValueError):
            self.region([load('load', 'a', 6, 4)], {'a': b'ABCD'})
        with self.assertRaises(ValueError):
            self.region([load('load_unknown', 'a', 0, 4)], {'a': b'ABCD'})

    def test_every_load_operation_of_the_sets_in_scope_is_known(self):
        used = {item['op'] for game in konami_catalogue.by_set().values() if game.get('regions')
                for region in game['regions'] if region['tag'] != 'eeprom' for item in region['loads']}
        self.assertLessEqual(used, set(arcade_regions.LAYOUTS) | {'reload', 'continue', 'ignore', 'fill', 'copy'})


class WiringTests(unittest.TestCase):
    def test_packed_pixels_become_planes(self):
        # MAME's table: bit n of a word comes from these bits, from bit 31 down
        order = (31, 27, 23, 19, 15, 11, 7, 3, 30, 26, 22, 18, 14, 10, 6, 2, 29, 25, 21, 17, 13, 9, 5, 1, 28, 24, 20, 16, 12, 8, 4, 0)
        source = random.Random(1).randbytes(64)
        result = konami_base.chunky_to_planar(source)
        for at in range(0, 64, 4):
            word = int.from_bytes(source[at:at + 4], 'little')
            expected = sum((word >> bit & 1) << 31 - position for position, bit in enumerate(order))
            self.assertEqual(int.from_bytes(result[at:at + 4], 'little'), expected)

    def test_the_sprite_address_lines_move_whole_words_inside_their_block(self):
        words = 0x40000
        source = b''.join(number.to_bytes(4, 'little') for number in range(words))
        mia = konami_base.mia_sprites(source)
        tmnt = konami_base.tmnt_sprites(source, bytes(range(256)))
        for result, block in ((mia, 256), (tmnt, 1024)):
            values = [int.from_bytes(result[4 * at:4 * at + 4], 'little') for at in range(0, words)]
            self.assertEqual(len(set(values)), words)
            self.assertTrue(all(value // block == at // block for at, value in enumerate(values)))
        # The last 16 K words of M.I.A. (the large sprites) are wired another way; the PROM of the Turtles chooses among eight
        self.assertEqual(int.from_bytes(mia[4:8], 'little'), 8)                               # A0 of the chip drives A3 of the ROM
        self.assertEqual(int.from_bytes(mia[4 * 0x3c001:4 * 0x3c001 + 4], 'little'), 0x3c004)
        self.assertEqual(int.from_bytes(mia[4 * 0x80:4 * 0x80 + 4], 'little'), 0x04)
        self.assertEqual(int.from_bytes(mia[4 * 0x3c080:4 * 0x3c080 + 4], 'little'), 0x3c080)
        self.assertEqual(int.from_bytes(tmnt[4:8], 'little'), 2)
        self.assertEqual(int.from_bytes(tmnt[4 * (7 * 2048 + 2):4 * (7 * 2048 + 2) + 4], 'little'), 7 * 2048 + 32)


class RouteTests(unittest.TestCase):
    def test_every_player_gets_a_coin_and_a_start_and_the_route_is_the_same_every_time(self):
        game = konami_catalogue.by_set()['tmnt']
        first = konami_machine.routes(game, 'a' * 64, 'standard', 3600)
        self.assertEqual(first, konami_machine.routes(game, 'a' * 64, 'standard', 3600))
        self.assertEqual([name for name, _, _ in first], ['attract', 'play'])
        words = [[int(word, 16) for word in line.split()[1:]] for line in first[1][2].splitlines()]
        self.assertEqual({len(row) for row in words}, {4})
        for player in range(4):
            self.assertEqual(sum(row[player] == konami_routes.COIN for row in words), 1)
        long = konami_routes.route(game, 'a' * 64, 18000)       # a new coin and a new start every 20 seconds, after the first minute
        again = [int(line.split()[0]) for line in long.splitlines() if line.split()[1:] == ['080'] * 4]
        self.assertEqual((len(again), min(again) >= 3600, {b - a for a, b in zip(again, again[1:])}), (12, True, {1200}))
        together = [[int(word, 16) for word in line.split()[1:]] for line in konami_routes.route(game, 'a' * 64, 18000, together=True).splitlines()]
        start = konami_routes.START | konami_routes.B1
        self.assertEqual([row.index(next(filter(None, row))) for row in together if any(row)][:8], [0, 1, 2, 3, 3, 2, 1, 0])     # the coins, then the last player starts first
        self.assertEqual([row for row in together if start in row][4:6], [[0, 0, 0, start], [start, start, start, 0]])            # the same on every new game
        self.assertFalse(konami_routes.has_start(game))
        self.assertTrue(konami_routes.has_start(konami_catalogue.by_set()['mia']))
        xmen = [(int(line.split()[0]), [int(word, 16) for word in line.split()[1:]]) for line in
                konami_routes.route(konami_catalogue.by_set()['xmen'], 'a' * 64, 18000, together=True).splitlines()]
        again = [(frame, row) for frame, row in xmen if start in row and frame >= konami_routes.AGAIN_FROM][:4]     # with Start buttons: one Start a row
        self.assertEqual([(frame - again[0][0], row.index(start), row.count(start)) for frame, row in again], [(0, 3, 1), (6, 2, 1), (12, 1, 1), (18, 0, 1)])
        mia = konami_catalogue.by_set()['mia']                  # two players: the same rows as before
        rows = [[int(word, 16) for word in line.split()[1:]] for line in konami_routes.route(mia, 'a' * 64, 18000, together=True).splitlines()]
        self.assertEqual([row for row in rows if start in row][2:4], [[0, start], [start, 0]])
        self.assertEqual(konami_machine.machine('base').controls(game), {'start_is_button1': True})

    def test_a_board_without_a_model_is_refused_with_its_name(self):
        self.assertIn('a new board', konami_machine.refusal({'support': 'phase1', 'board': 'a new board'}))
        self.assertEqual(konami_machine.refusal(konami_catalogue.by_set()['tmnt']), '')

    def test_every_board_type_in_scope_has_its_model(self):
        games = [game for game in konami_catalogue.games() if konami_catalogue.supported(game)]
        self.assertEqual({game['board'] for game in games}, {name for unit in units('konami') for name in konami_machine.unit(unit).boards})
        self.assertEqual([game['set'] for game in games if konami_machine.refusal(game)], [])
        for game in games:          # the ports of every set are ports of the player's table, and its controls and switches can be written
            machine = next(konami_machine.machine(unit) for unit in units('konami') if game['board'] in konami_machine.unit(unit).boards)
            self.assertLessEqual({port for port, entry in game['inputs'].items() if port != 'EEPROMOUT'}, set(machine.ports))
            self.assertIn(game['set'], arcade_game.game_source(machine, game, game['title']))

    def test_each_family_s_model_has_the_boards_and_the_ports_of_its_declaration(self):
        native = Path(konami_machine.__file__).parents[1] / 'native'
        for name in units('konami'):
            unit = konami_machine.unit(name)
            text = (native / next(path for path in unit.native if 'konami_board' in path)).read_text(encoding='utf-8')
            self.assertEqual(re.findall(r'\.name = "(\w+)"', text), sorted(unit.boards, key=lambda board: text.index(f'.name = "{board}"')), name)
            listed = re.search(r'ports\[PORT_COUNT\] = \{([^}]*)\}', text).group(1)
            self.assertEqual(re.findall(r'"(\w+)"', listed), list(unit.ports), name)

    def test_the_trunk_names_no_family(self):
        root, words = Path(konami_machine.__file__).parents[1], {name for unit in units('konami') for name in konami_machine.unit(unit).boards} | set(units('konami')) - {'base'}
        for path in (*(root / 'native' / name for name in konami_machine.TRUNK if 'konami_' in Path(name).name), root / 'retrorecomp/konami_machine.py', root / 'retrorecomp/konami_board.py',
                     root / 'retrorecomp/konami_unit.py', root / 'retrorecomp/systems/konami.py'):
            self.assertEqual(words & set(re.findall(r'\w+', path.read_text(encoding='utf-8'))), set(), path.name)

    def test_every_ram_that_may_hold_code_is_a_window_of_the_path_profile(self):
        spec = get_profile('konami').path_spec
        windows, bounds = spec.shapes[0][2]['windows'], dict(spec.source_bounds)
        for name, board in {name: board for unit in units('konami') for name, board in konami_machine.unit(unit).boards.items()}.items():
            self.assertTrue(bounds['maincpu'][0] <= board.program <= bounds['maincpu'][1], name)
            self.assertLessEqual((board.banked or (0, 0))[1], bounds['audiocpu'][1], name)
            for base in board.work:
                self.assertTrue(any(low <= base and base + board.work_bytes <= high for low, high in windows), name)

    def test_run_and_gun_offers_the_switches_a_player_can_use(self):
        rows = arcade_game.dip_rows(konami_machine.machine('rungun'), konami_catalogue.by_set()['rungun'])
        self.assertEqual([row['name'] for row in rows], ['Number of players', 'Sound Output', 'Freeze'])

    def test_the_sound_bank_of_run_and_gun_starts_past_its_fixed_part(self):
        game = konami_catalogue.by_set()['rungun']        # rungun.cpp: the bank's eight pages from 0x10000 of the sound ROM
        _, (sound,) = konami_machine.processors(game, bytes(0x300000))
        self.assertEqual((sound.swept, sound.observed, sound.ram), (((0, 0x8000),), ((0x10000, 0x30000),), ((0xc000, 0xe000),)))
        self.assertEqual(konami_machine.machine('rungun').audio_model(game)['rate'], 48000)

    def test_the_sound_bank_of_xmen_follows_what_a_run_saw(self):
        game = konami_catalogue.by_set()['xmen']
        _, (sound,) = konami_machine.processors(game, bytes(0x100000))
        self.assertEqual((sound.swept, sound.observed, sound.ram), (((0, 0x8000),), ((0x8000, 0x20000),), ((0xc000, 0xe000),)))
        self.assertEqual(konami_machine.machine('xmen').audio_model(game)['rate'], 62500)
        with mock.patch.object(konami_machine.konami_sets, 'identify_set', side_effect=lambda path: {'board': path.stem}):
            self.assertIs(konami_machine.machine_for(Path('xmen.zip')), konami_machine.machine('xmen'))
            self.assertIs(konami_machine.machine_for(Path('tmnt.zip')), konami_machine.machine('base'))
            self.assertIs(konami_machine.machine_for(Path('glfgreat.zip')), konami_machine.machine('tmnt2'))       # refused there, with the catalogue's reason

    def test_the_volume_tables_are_mames_formulas(self):
        text = (Path(konami_machine.__file__).parents[1] / 'native/konami_machine/konami_volumes.h').read_text(encoding='ascii')
        for number in (0, 1, 64, 255):
            self.assertIn((math.pow(10.0, (-36.0 * number / 64) / 20.0) / 4.0).hex(), text)
        self.assertIn((math.sqrt(7.0) / math.sqrt(14.0)).hex(), text)
        self.assertIn(f' {round(65536 * 2 ** (24 / 10))},', text)

    def test_a_set_without_its_eeprom_file_is_refused_by_name(self):
        game = konami_catalogue.by_set()['ssriders']
        regions = {name: bytes(0x100000) for name in ('maincpu', 'audiocpu', 'tiles', 'sprites', 'k053260')}
        with mock.patch.multiple(konami_board, member_bytes=lambda found: {}, assemble=lambda game, files: {}, chip_regions=lambda game, parts, unit: regions):
            with self.assertRaisesRegex(ConversionError, 'lacks .*ssriders.*EEPROM'):
                konami_machine.prepare(Path(tempfile.gettempdir()) / 'never-written', SimpleNamespace(eeprom=None), game, {})

    def test_observations_are_kept_once(self):
        known, new = {}, {'m68k': {'rows': [{'region': 2, 'offset': 4, 'words': '4e71', 'times': 3}]}, 'z80': {'rom': [7], 'ram': [{'address': 1, 'bytes': '00'}]}}
        self.assertTrue(konami_machine.machine('base').merge(known, new))
        self.assertFalse(konami_machine.machine('base').merge(known, new))
        self.assertEqual((len(known['m68k']['rows']), known['z80']['rom'], len(known['z80']['ram'])), (1, [7], 1))


class MultiplayerIdentityTests(unittest.TestCase):
    def test_the_identity_reads_the_steps_where_the_shared_modules_write_them(self):
        # Until 13 December 2026 both profiles named a folder nobody writes: a converted game had no identity, and no room took it.
        root = Path(konami_machine.__file__).parent
        for module, words in (('m68000_boards.py', ("project / f'cpu{cpu.index}'", "project / 'steps'")), ('z80_boards.py', ("folder / 'z80_steps.inc'",))):
            text = (root / module).read_text(encoding='utf-8')
            self.assertTrue(all(word in text for word in words), module)
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, True)
        for name in ('native/cpu0/steps/board_step_part00.c', 'native/z80cpu0/z80_steps.inc'):
            (folder / name).parent.mkdir(parents=True)
            (folder / name).write_text('int step;\n')
        for system in ('konami', 'gx400'):
            entries = simulation_identity.source_entries(folder, get_profile(system).simulation_files(folder))
            self.assertEqual(len(entries), 2, system)


class BoardFolderTests(unittest.TestCase):
    def test_the_description_and_the_files(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, True)
        (folder / 'title.bin').write_bytes(b'left by another board')
        game = {'set': 'game', 'board': 'punkshot', 'rotation': 0, 'players': 4, 'inputs': {'P1': {'default': 255}, 'COINS': {'default': 240}},
                'regions': [{'tag': 'maincpu', 'bytes': 4, 'erase': None, 'loads': [load('load16_byte', 'a', 0, 2)]}]}
        with mock.patch.object(konami_board, 'member_bytes', return_value={'a': b'AB'}):
            written = konami_board.write_board(folder, SimpleNamespace(set_name='game'), konami_machine.unit('tmnt2'), game)
        self.assertEqual(written['board'].read_text(), 'konami-board 1\nset game\nboard punkshot\nrotation 0\nplayers 4\ninput COINS 240\ninput P1 255\n')
        self.assertEqual((folder / 'maincpu.bin').read_bytes(), b'A\0B\0')
        self.assertFalse((folder / 'title.bin').exists())


class ChipTests(unittest.TestCase):
    def test_the_chips_on_authored_data(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, True)
        try:
            result = konami_chips_selftest.run_checks(folder)
        except ConversionError as error:
            if 'CMake' not in str(error) and 'compiler' not in str(error):
                raise
            self.skipTest(str(error).splitlines()[0])
        self.assertEqual(result['failed'], 0)
        self.assertGreaterEqual(result['passed'], 89)


if __name__ == '__main__':
    unittest.main()
