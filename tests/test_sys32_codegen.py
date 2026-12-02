"""The native V60 steps of the Sega System 32 (retrorecomp/sys32_codegen.py). No ROM, no compiler: authored bytes; the bodies' text is
made when the pinned sources are there. The steps themselves run in tools/sys32_v60_selftest.py."""
from pathlib import Path
import tempfile
import unittest

from retrorecomp import sys32_codegen as codegen, sys32_mame, sys32_v60


def form(text: str):
    return codegen.form(bytes.fromhex(text) + bytes(24), 0)


class FormTests(unittest.TestCase):
    def test_registers_displacements_and_immediates_are_no_part_of_a_form(self):
        self.assertEqual(form('2d200510'), form('2d21067f'))                        # MOV.W disp8[Rn], Rm
        self.assertEqual(form('2d21f478563412'), form('2d3ff400000000'))            # MOV.W #imm32, Rn
        self.assertEqual(form('6a10'), form('6afe'))                                # BR
        self.assertNotEqual(form('2d200510'), form('2d000510'))                     # the register first or second
        self.assertNotEqual(form('2d200510'), form('2d20251000'))                   # disp8 and disp16 read other bytes

    def test_what_stays_on_the_core(self):
        for text, why in (('03', 'an opcode the core stops on'), ('2420' + '0510', 'the I/O space'), ('2d80ff', 'no addressing mode')):
            with self.subTest(why):
                self.assertIsNone(form(text))
        # MULX on the pair SP, PC: the core writes the PC in the middle of it.
        self.assertIsNotNone(form('863e0510'))
        self.assertIsNone(form('863f0510'))

    def test_every_mode_of_the_decoder_has_its_function(self):
        modes = [name for table in (sys32_v60._M0, sys32_v60._M1, sys32_v60._G6) for name, _ in table]
        modes += [name for table in (sys32_v60._G7, sys32_v60._G7A) for name, _ in table.values()]
        self.assertEqual(set(modes) | {'imm', 'immq'}, set(codegen._FUNCTIONS))

    def test_the_sweep_covers_every_position_but_the_last_ones(self):
        rom = bytes.fromhex('cd') * 100                                            # NOP everywhere
        forms, pages = codegen.sweep(rom)
        self.assertEqual(len(forms), 1)
        self.assertEqual(sum(map(bool, pages[0])), 100 - codegen.WINDOW + 1)
        self.assertEqual(len(pages[0]), 100)

    def test_equal_pages_share_a_table_and_an_empty_one_has_none(self):
        page = bytes.fromhex('cd') * codegen.PAGE
        _, pages = codegen.sweep(page * 3 + b'\x03' * codegen.PAGE * 2)
        self.assertIs(pages[0], pages[1])
        self.assertIsNone(pages[4])
        # The end of the third one is followed by other bytes: its own table, the same forms.
        self.assertEqual(len(pages), 5)


class BodyTests(unittest.TestCase):
    def setUp(self):
        if not all((sys32_mame.directory() / name).is_file() for name in sys32_mame.FILES):
            self.skipTest('the pinned V60 sources are not here')
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        sys32_mame.stage(self.folder / 'v60', emit=lambda *_: None)

    def test_the_bodies_are_the_staged_handlers_without_their_tables(self):
        text = codegen.bodies_header(self.folder / 'v60')
        for name in {entry[0] for entry in (*sys32_v60.OPCODES.values(), *sys32_v60.SUB_OPCODES.values())} | codegen.DECREMENTS:
            self.assertRegex(text, rf'RR_INLINE uint32_t op{name}\(')
        for family in codegen.FAMILIES.values():
            self.assertIn(f'RR_INLINE uint32_t {family}Displacement8()', text)
        self.assertNotIn('s_OpCodeTable', text)
        self.assertNotIn('v60_device', text)

    def test_a_core_whose_text_moved_is_refused(self):
        path = self.folder / 'v60' / 'op12.hxx'
        path.write_text(path.read_text(encoding='utf-8').replace('am_func DecodeOp1, uint8_t dim1)', 'am_func Decode, uint8_t dim1)'), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'changed'):
            codegen.bodies_header(self.folder / 'v60')

    def test_a_small_program_is_written_and_a_stale_file_goes(self):
        steps = self.folder / 'steps'
        steps.mkdir()
        (steps / 'steps_900.cpp').write_text('old', encoding='utf-8')
        figures = codegen.generate(self.folder, bytes.fromhex('cd2d200510') * 40, self.folder / 'v60')
        self.assertEqual(sorted(figures['files']), ['index.cpp', 'steps_000.cpp', 'table_000.cpp'])
        self.assertEqual({path.name for path in steps.iterdir()}, {*figures['files'], 'v60_bodies.h'})
        self.assertGreater(figures['translated_positions'], 100)


if __name__ == '__main__':
    unittest.main()
