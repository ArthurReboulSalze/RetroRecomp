"""Mitchell's Kabuki board: catalogue, romset identification, the two views of the program, board description and profile. Authored data only; no ROM needed."""
import hashlib
from pathlib import Path
import random
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import zlib

from retrorecomp import arcade_game, capcom_sets, mitchell, mitchell_board, mitchell_catalogue, romset_from_export
from retrorecomp.paths import ASSETS
from retrorecomp.systems import UnsupportedConsoleError, registry
from retrorecomp.systems.mitchell import MITCHELL
from tools import build_mitchell_catalogue as builder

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

    def test_the_quizzes_that_open_on_a_menu_get_the_second_start(self):
        quiz, pang = (mitchell_catalogue.by_set()[name] for name in ('qtono1', 'pang'))
        for name, _, script in mitchell_board.routes(quiz, 'x', 'standard', 1200):
            self.assertEqual(script.splitlines()[:3], ['0 000 000', '300 000 040', '308 000 000'], name)
            frames = [int(line.split()[0]) for line in script.splitlines()]
            self.assertEqual(frames, sorted(frames), name)
        self.assertNotIn('300 000 040', mitchell_board.routes(pang, 'x', 'standard', 1200)[-1][2])
        self.assertLessEqual(mitchell_board.MENU_FIRST, set(mitchell_catalogue.by_set()))

    def test_the_ports_are_the_models(self):
        source = (ROOT / 'native/mitchell_machine/mitchell_board.c').read_text(encoding='utf-8')
        for port in mitchell_board.PORTS:
            self.assertIn(f'"{port}"', source)


if __name__ == '__main__':
    unittest.main()
