"""Mitchell's Kabuki board: catalogue, romset identification, the two views of the program, board description and profile. Authored data only; no ROM needed."""
import hashlib
from pathlib import Path
import random
import re
import shutil
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import zlib

from retrorecomp import arcade_game, capcom_sets, mitchell, mitchell_board, mitchell_catalogue, romset_from_export
from retrorecomp.core import ConversionError
from retrorecomp.paths import ASSETS
from retrorecomp.systems import UnsupportedConsoleError, registry
from retrorecomp.systems.mitchell import MITCHELL
from tools import build_mitchell_catalogue as builder, mitchell_board_selftest, mitchell_mame_compare

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / '.deps' / ('mame-mitchell-' + builder.MAME_REVISION[:7])


def blob(seed, size=4096):
    return (hashlib.sha256(seed.encode()).digest() * (size // 32 + 1))[:size]


def load(name, offset=0):
    data = blob(name)
    return {'op': 'load', 'name': name, 'offset': offset, 'bytes': len(data), 'crc32': zlib.crc32(data), 'sha1': hashlib.sha1(data).hexdigest()}


GAMES = [{'set': 'alpha', 'parent': '', 'title': 'Alpha: One (World?)', 'company': 'Mitchell', 'support': 'phase1', 'reason': '', 'rotation': 0, 'board': 'pang', 'mapper': '',
          'input': 'x', 'machine': 'pang', 'players': 2, 'regions': [{'tag': 'maincpu', 'bytes': 0x2000, 'erase': None, 'loads': [load('a1'), load('a2', 0x1000)]},
                                                                     {'tag': 'oki', 'bytes': 0x1000, 'erase': None, 'loads': [load('snd')]}]}]


def archive(folder, names, name='alpha.zip'):
    path = Path(folder) / name
    with zipfile.ZipFile(path, 'w') as file:
        for member in names:
            file.writestr(member, blob(member))
    return path


class CatalogueTests(unittest.TestCase):
    def test_integrity_scope_and_reasons(self):
        self.assertEqual(hashlib.sha256((ASSETS / mitchell_catalogue.RESOURCE).read_bytes()).hexdigest(), mitchell_catalogue.SHA256)
        games = mitchell_catalogue.games()
        self.assertEqual({game['set'] for game in games if mitchell_catalogue.supported(game)},
                         {'dokaben', 'dokaben2', 'pang', 'bbros', 'pompingw', 'pangb', 'pangbold', 'pangb2', 'cworld', 'hatena', 'spang', 'sbbros', 'spangj', 'qtono1',
                          'qsangoku', 'block', 'blockr1', 'blockr2', 'blockj', 'blockbl'})
        self.assertEqual(len(games), 39)
        self.assertLessEqual({game['reason'] for game in games if not mitchell_catalogue.supported(game)}, set(mitchell_catalogue.REASONS))

    def test_what_a_set_needs(self):
        for game in filter(mitchell_catalogue.supported, mitchell_catalogue.games()):
            kinds = {kind for port in game['inputs'].values() for _, kind, _ in port['inputs']}
            self.assertLessEqual({'coin1', 'start1', 'button1'}, kinds, game['set'])
            self.assertLessEqual(set(game['inputs']), {*mitchell_board.PORTS, 'DIAL1', 'DIAL2'}, game['set'])
            # the two later sets of Block Block are played with a joystick on the board that counts the dials
            self.assertEqual(bool(game['analogue']), game['set'] in ('blockr2', 'blockj', 'blockbl'), game['set'])
            self.assertEqual(game['dials'], game['set'].startswith('block'), game['set'])

    def test_the_bundled_file_is_what_the_builder_writes(self):
        if not CACHE.is_dir():
            self.skipTest('the pinned MAME driver is not cached')
        self.assertEqual(builder.encode(builder.build(CACHE, offline=True)), (ROOT / 'assets/mitchell-catalogue.json').read_bytes())


class SetTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix='rr-mitchell-')
        self.addCleanup(folder.cleanup)
        self.folder = folder.name

    def test_a_romset_is_read_by_its_contents(self):
        path = archive(self.folder, ('a1', 'a2', 'snd'), 'other-name.zip')
        self.assertTrue(mitchell.looks_like_zip(path, GAMES))
        found = mitchell.read_set(path, GAMES)
        self.assertEqual((found.set_name, found.system_id, found.tier, found.title), ('alpha', 'mitchell', 'experimental', 'Alpha - One (World)'))
        self.assertFalse(mitchell.looks_like_zip(archive(self.folder, ('snd',), 'sound.zip'), GAMES))
        with self.assertRaises(ValueError):
            mitchell.read_set(archive(self.folder, ('a1', 'a2')), GAMES)

    def test_the_profile_is_offered_in_no_installation(self):
        path = archive(self.folder, ('a1', 'a2', 'snd'))
        with patch.object(capcom_sets, 'looks_like_zip', return_value=True):
            self.assertIsNone(MITCHELL.identify_path(path, '.zip', None))           # nobody's while the machine is in development
            with self.assertRaisesRegex(UnsupportedConsoleError, 'in development'):
                MITCHELL.identify_path(path, '.zip', 'mitchell')
            with patch.object(type(MITCHELL), 'available', return_value=True):
                self.assertIs(MITCHELL.identify_path(path, '.zip', None), MITCHELL)
                self.assertIsNone(MITCHELL.identify_path(path, '.zip', 'cps1'))
        self.assertEqual((MITCHELL.status, MITCHELL.developer_only, MITCHELL.available()), ('experimental', True, False))
        self.assertTrue(registry.in_development(MITCHELL))
        self.assertNotIn(MITCHELL, registry.convertible_profiles())
        self.assertFalse(MITCHELL.netplay_session)                                  # no match between two PCs has proved it


class BoardTests(unittest.TestCase):
    def program(self, seed=1):
        return random.Random(seed).randbytes(mitchell_board.PROGRAM_BYTES)

    def test_a_bank_is_decoded_at_the_address_the_z80_gives(self):
        game = mitchell_catalogue.by_set()['pang']
        bank = random.Random(2).randbytes(mitchell_board.BANK)
        program = self.program()[:mitchell_board.BANKS] + bank * 16
        opcodes, data = mitchell_board.views(game, program)
        for view in (opcodes, data):
            self.assertEqual(len({view[at:at + mitchell_board.BANK] for at in range(mitchell_board.BANKS, len(view), mitchell_board.BANK)}), 1)
            self.assertNotEqual(view[mitchell_board.BANKS:mitchell_board.BANKS + mitchell_board.BANK], bank)
        self.assertNotEqual(opcodes, data)
        self.assertEqual(data[mitchell_board.FIXED:mitchell_board.BANKS], program[mitchell_board.FIXED:mitchell_board.BANKS])        # the hole is nobody's

    def test_a_game_gives_its_encrypted_program_back(self):
        for name in ('pang', 'spang', 'block', 'dokaben'):
            game = mitchell_catalogue.by_set()[name]
            program = self.program(name)
            opcodes, data = mitchell_board.views(game, program)
            regions = romset_from_export.UNDO['mitchell'].undo(game, {'program': data, 'opcodes': opcodes}, lambda tag: 0, {})
            self.assertEqual(bytes(regions['maincpu'].data), program, name)

    def test_a_bootleg_holds_its_two_views(self):
        game = next(game for game in mitchell_catalogue.games() if mitchell_catalogue.supported(game) and game['kabuki'] is None)
        data, opcodes = self.program(3), self.program(4)
        self.assertEqual(mitchell_board.views(game, data + opcodes), (opcodes, data))
        with self.assertRaises(ValueError):
            mitchell_board.views(game, data)

    def test_the_description_the_exe_holds(self):
        for game in filter(mitchell_catalogue.supported, mitchell_catalogue.games()):
            text = mitchell_board.descriptor(game)
            self.assertTrue(text.startswith(f'mitchell-board 1\nset {game["set"]}\nbattery '))
            for number in (game['kabuki'] or {}).values():
                if number > 0xffff:
                    self.assertNotIn(str(number), text)                             # the decryption is undone by the conversion: its numbers stay here
            self.assertIn(game['set'], arcade_game.game_source(mitchell_board.MACHINE, game, game['title']))

    def test_the_dials_follow_left_and_right(self):
        self.assertEqual(mitchell_board.turned('0 000 000\n5 800 000\n6 801 400\n9 000 000\n'),
                         '0 000 000 a0=0 a1=0\n5 800 000 a0=24 a1=0\n6 801 400 a0=48 a1=65512\n9 000 000 a0=48 a1=65512\n')
        block, pang = (mitchell_catalogue.by_set()[name] for name in ('block', 'pang'))
        self.assertIn(' a0=', mitchell_board.routes({**block, 'analogue': [{}]}, 'x', 'standard', 1200)[-1][2])
        self.assertNotIn(' a0=', mitchell_board.routes(pang, 'x', 'standard', 1200)[-1][2])

    def test_the_two_quizzes_that_open_on_the_operators_menu_leave_it(self):
        catalogue = mitchell_catalogue.by_set()
        self.assertEqual(set(mitchell_board.MENU_FIRST), {'qtono1', 'qsangoku'})
        for name, game in catalogue.items():
            if mitchell_catalogue.supported(game):
                lines = [line for line in mitchell_board.descriptor(game).splitlines() if 'menu' in line]
                self.assertEqual(lines, [f'menu {mitchell_board.MENU_FIRST[name]}', 'leave_menu IN2 4'] if name in mitchell_board.MENU_FIRST else [], name)
        # the routes of the conversion press nothing for it, and the compare tool gives MAME the frames of the game's report
        self.assertEqual(mitchell_board.routes(catalogue['qtono1'], 'x', 'standard', 1200)[0][2], mitchell_board.routes(catalogue['cworld'], 'x', 'standard', 1200)[0][2])
        self.assertEqual(mitchell_mame_compare.past_menu('0 000 000\n600 080 000\n', 95, 103), '0 000 000\n95 000 040\n103 000 000\n600 080 000\n')

    def test_the_ports_are_the_models(self):
        source = (ROOT / 'native/mitchell_machine/mitchell_board.c').read_text(encoding='utf-8')
        for port in mitchell_board.PORTS:
            self.assertIn(f'"{port}"', source)

    def test_the_board_and_its_chips_on_authored_data(self):
        """Compiles the board, its picture, its side of the player and, where the pinned ymfm is, the YM2413: no other check without a ROM does."""
        folder = Path(tempfile.mkdtemp(prefix='rr-mitchell-'))
        self.addCleanup(shutil.rmtree, folder, True)
        try:
            result = mitchell_board_selftest.run_checks(folder)
        except ConversionError as error:
            if 'CMake' not in str(error) and 'compiler' not in str(error):
                raise
            self.skipTest(str(error).splitlines()[0])
        self.assertEqual(result['failures'], [])
        self.assertGreaterEqual(result['passed'], 69 if len(result['parts']) == 2 else 57)

    def test_what_it_takes_of_the_shared_chips(self):
        """The two lines of tests/test_stamp_isolation.py for this machine rest on this: neither the YM2151's files nor the CPS-1's catalogue enter a game."""
        text = lambda name: (ROOT / 'retrorecomp' / name).read_text(encoding='utf-8')
        self.assertIn('from .ym_opm import REPOSITORY, REVISION, ymfm_text\n', text('ym_opll.py'))
        for name in ('mitchell_board.py', 'mitchell.py', 'mitchell_catalogue.py', 'ym_opll.py'):
            self.assertNotRegex(text(name), r'ym_opm\.(?!ymfm_text)|keys_for|cps1_catalogue', name)
        self.assertEqual(set(re.findall(r'cps1_kabuki\.(\w+)', text('mitchell_board.py'))), {'decode'})


class CompareToolTests(unittest.TestCase):
    def test_the_places_given_to_the_dials(self):
        script = mitchell_board.turned('0 000 000\n900 800 000\n912 801 400\n924 001 400\n936 400 000\n')
        self.assertEqual(mitchell_mame_compare.dial_events(script), [[(-1, 0), (900, 24), (912, 48), (936, 24)], [(-1, 0), (912, 232), (924, 208)]])
        events = mitchell_mame_compare.port_events(mitchell_catalogue.by_set()['blockr2'], script)
        self.assertEqual(events[1], [(-1, 0xcf), (912, 0x4f), (936, 0xcf)])                  # the button alone: the board has no directions
        self.assertEqual(mitchell_mame_compare.lua_rows(events[2]), '{{-1,207}}')

    def test_the_first_coin_falls_when_the_game_takes_it(self):
        for name, frame in (('pang', 600), ('block', 600), ('blockr1', 600), ('blockr2', 900), ('blockj', 900), ('blockbl', 900)):
            game = mitchell_catalogue.by_set()[name]
            for route, _, script in mitchell_board.routes(game, 'x', 'extended', 1200):
                coins = [int(line.split()[0]) for line in script.splitlines() if int(line.split()[1], 16) & 0x80]
                self.assertEqual(coins[:1], [] if route == 'attract' else [frame], (name, route))

    def test_the_voices_given_to_mame(self):
        table = lambda size: 'uint8_t const ym2413::s_default_instruments[] =\n{\n' + ''.join(f'\t0x{n:02X}, // 0xEE\n' for n in range(size)) + '};\n'
        with tempfile.TemporaryDirectory(prefix='rr-mitchell-') as folder:
            place = mitchell_mame_compare.voices_romset(Path(folder) / 'voices', table(144))
            with zipfile.ZipFile(place / 'ym2413.zip') as file:
                self.assertEqual((file.namelist(), file.read('ym2413_instruments.bin')), (['ym2413_instruments.bin'], bytes(range(144))))
            with self.assertRaises(SystemExit):
                mitchell_mame_compare.voices_romset(Path(folder) / 'voices', table(143))


if __name__ == '__main__':
    unittest.main()
