"""The Sega System 32's V60: the decoder and the staged MAME core (retrorecomp/sys32_v60.py, sys32_mame.py), and the ROM assembly
(sys32_board.py). No ROM: authored bytes only. The executor itself runs when a compiler and the pinned sources are there."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

from retrorecomp import arcade_regions, sys32_board, sys32_mame, sys32_v60

ROOT = Path(__file__).resolve().parents[1]


def decode(text: str) -> sys32_v60.Instruction:
    return sys32_v60.decode(bytes.fromhex(text) + bytes(24))


class DecoderTests(unittest.TestCase):
    def test_the_tables_are_the_cores(self):
        self.assertEqual(len(sys32_v60.OPCODES) + 9, 256 - 54)              # 202 handled, 9 of them prefixes or decrement branches
        self.assertEqual(len(sys32_v60.SUB_OPCODES), 49)
        self.assertEqual(sum(len(names) for names in sys32_v60.DECREMENT_BRANCHES.values()), 16)

    def test_formats_and_lengths(self):
        for text, name, length, modes in (
                ('cd', 'NOP', 1, ()),
                ('2d200510', 'MOVW', 4, ('disp8', 'freg')),
                ('2d21f478563412', 'MOVW', 7, ('imm', 'freg')),
                ('0921f412', 'MOVB', 4, ('imm', 'freg')),
                ('2de06162', 'MOVW', 4, ('reg', 'reg')),
                ('dd61', 'INCW', 2, ('reg',)),
                ('dc0308', 'INCW', 3, ('disp8',)),
                ('c6a01000', 'DBR', 4, ()),
                ('58080000' + '05' + '0000' + '05', 'MOVCUB', 8, ('disp8', 'disp8'))):
            with self.subTest(text):
                found = decode(text)
                self.assertEqual((found.name, found.length, tuple(o.mode for o in found.operands)), (name, length, modes))

    def test_the_longest_instruction_has_22_bytes(self):
        # A string move of two operands with the 32-bit double displacement: the bound of the path shape.
        data = bytes((0x58, 0x68, 0x40)) + bytes(8) + b'\x01' + b'\x40' + bytes(8) + b'\x01'
        self.assertEqual(decode(data.hex()).length, 22)

    def test_flow(self):
        self.assertEqual((decode('6a10').flow, decode('6a10').target), ('jump', 0x10))
        self.assertEqual((decode('64fe').flow, decode('64fe').target), ('branch', -2))
        self.assertEqual((decode('48f0ff').flow, decode('48f0ff').target), ('call', -16))
        self.assertEqual(decode('ca').flow, 'jump')

    def test_what_the_core_stops_on_is_invalid(self):
        for text in ('03', '581f', 'd4f5', '2d20f5'):
            with self.subTest(text), self.assertRaises(sys32_v60.Invalid):
                decode(text)


class BoardDataTests(unittest.TestCase):
    """What a set adds to the board, read from its own entry in the catalogue."""

    def test_the_modules_and_the_replaced_words(self):
        from retrorecomp import sys32_catalogue
        games = sys32_catalogue.by_set()
        with_module = {name: sys32_board.module(game) for name, game in games.items() if game['support'] == 'phase1' and sys32_board.module(game)}
        self.assertEqual(with_module, {'sonic': 1, 'brival': 2, 'brivalj': 2, 'darkedge': 3, 'darkedgej': 3, 'dbzvrvs': 4, 'f1lap': 5, 'f1lapj': 5,
                                       'jleague': 6, 'jleagueo': 6})
        self.assertEqual(sys32_board.analog_start(games['slipstrm']), (0x80, 0, 0, 0xff))
        program = bytes(0x200000)
        self.assertIs(type(sys32_board.patched(games['holo'], program)), bytes)
        self.assertEqual(sys32_board.patched(games['holo'], program), program)
        changed = sys32_board.patched(games['jpark'], program)
        self.assertEqual([n for n in range(len(program)) if changed[n]], [0xc15a8, 0xc15a9, 0xc15aa, 0xc15ab])

    def test_the_numbers_are_those_of_the_header(self):
        import re
        text = (ROOT / 'native/sys32_machine/sys32_extra.h').read_text(encoding='utf-8')
        names = re.search(r'enum \{\s*(SYS32_NO_MODULE.*?)\}', text, re.S).group(1).replace('\n', ' ').split(',')
        self.assertEqual([name.strip() for name in names], ['SYS32_NO_MODULE', 'SYS32_SONIC', 'SYS32_BURNING_RIVAL', 'SYS32_DARK_EDGE', 'SYS32_DRAGON_BALL',
                                                            'SYS32_F1_SUPER_LAP', 'SYS32_J_LEAGUE'])
        self.assertEqual(sys32_board.MODULES, {'init_sonic': 1, 'init_brival': 2, 'init_darkedge': 3, 'init_dbzvrvs': 4, 'init_f1lap': 5, 'init_jleague': 6})


class StagedCoreTests(unittest.TestCase):
    def test_an_edit_whose_text_moved_refuses_the_source(self):
        with self.assertRaisesRegex(ValueError, 'changed'):
            sys32_mame.adapted('v60.cpp', 'another text')

    def test_the_pins_name_the_executor_and_not_the_disassembler(self):
        names = {name.rsplit('/', 1)[1] for name in sys32_mame.FILES}
        self.assertEqual(len(names), 24)
        self.assertNotIn('v60d.cpp', names)
        self.assertLessEqual(set(sys32_mame.EDITS), names)

    def test_the_decoder_and_the_fences_against_the_executor(self):
        if not all((sys32_mame.directory() / name).is_file() for name in sys32_mame.FILES):
            self.skipTest('the pinned MAME sources are not in .deps')
        try:
            from retrorecomp.core import toolchain
            toolchain()
        except Exception as error:      # no compiler in this installation
            self.skipTest(f'no C toolchain: {error}')
        spec = importlib.util.spec_from_file_location('sys32_v60_selftest', ROOT / 'tools' / 'sys32_v60_selftest.py')
        tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tool)
        with tempfile.TemporaryDirectory() as folder:
            result = tool.run_checks(Path(folder), count=6000)
        self.assertEqual(result['failures'], [])
        self.assertGreater(result['invalid'], 500)


class ModelVectorTests(unittest.TestCase):
    def test_the_core_and_the_native_step_against_the_model(self):
        if not all((sys32_mame.directory() / name).is_file() for name in sys32_mame.FILES):
            self.skipTest('the pinned MAME sources are not in .deps')
        try:
            from retrorecomp.core import toolchain
            toolchain()
        except Exception as error:      # no compiler in this installation
            self.skipTest(f'no C toolchain: {error}')
        spec = importlib.util.spec_from_file_location('sys32_v60_vectors', ROOT / 'tools' / 'sys32_v60_vectors.py')
        tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tool)
        with tempfile.TemporaryDirectory() as folder:
            result = tool.run_checks(Path(folder), limit=40)
        self.assertEqual(result['native'], [])                          # the native step is the core's
        self.assertEqual([(entry['mnemonic'], entry['situation'], entry['field']) for entry in result['new']], [])  # no difference nobody has seen
        self.assertGreater(result['cases'], 4000)


class RomAssemblyTests(unittest.TestCase):
    def test_interleaves_and_reloads(self):
        game = {'set': 'x', 'regions': [{'tag': 'maincpu', 'bytes': 16, 'erase': 0xff, 'loads': [
            {'op': 'load16_byte', 'name': 'a', 'offset': 0, 'bytes': 2}, {'op': 'reload', 'offset': 8, 'bytes': 2},
            {'op': 'load16_byte', 'name': 'b', 'offset': 1, 'bytes': 2}]}]}
        data = arcade_regions.assemble(game, {'a': b'', 'b': b''}, 'x')['maincpu']
        self.assertEqual(data, bytes.fromhex('01110212ffffffff01ff02ffffffffff'))


if __name__ == '__main__':
    unittest.main()
