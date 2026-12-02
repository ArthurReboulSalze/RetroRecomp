"""The generator of the CD-i's native steps, without the engine (no network, no compiler): lengths, the files written, the refusals."""
from __future__ import annotations

import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from retrorecomp import cdi_codegen as gen, core  # noqa: E402


def names(**handlers) -> list[str]:
    """Every opcode illegal but these: name=opcode."""
    listed = ['op_illegal'] * 65536
    for name, opcode in handlers.items():
        listed[opcode] = name
    return listed


class LengthTests(unittest.TestCase):
    def test_the_length_of_an_instruction_comes_from_its_opcode(self):
        for opcode, handler, words in (
                (0x4E75, 'op_rts', 1), (0x7001, 'op_moveq', 1), (0x6006, 'op_bcc', 1), (0x6100, 'op_bcc', 2), (0x51C8, 'op_dbcc', 2),
                (0x4E56, 'op_link', 2), (0x4E72, 'op_stop', 2), (0x48E7, 'op_movem', 2), (0x4CF9, 'op_movem', 4),
                (0x23FC, 'op_move', 5),                       # MOVE.L #imm,abs.L
                (0x13FC, 'op_move', 4),                       # MOVE.B #imm,abs.L
                (0x2028, 'op_move', 2), (0x0080, 'op_imm', 3), (0x0C79, 'op_imm', 4), (0x0839, 'op_bit', 4), (0x0328, 'op_bit', 2),
                (0x4EB9, 'op_jsr_jmp', 3), (0x4EFB, 'op_jsr_jmp', 2), (0x41FA, 'op_lea', 2), (0xD1FC, 'op_addr_arith', 3),
                (0xD0FC, 'op_addr_arith', 2), (0xB0BC, 'op_logic_arith', 3), (0xE2F9, 'op_shift_mem', 3), (0xE248, 'op_shift_reg', 1),
                (0x007C, 'op_imm_ccr_sr', 2), (0x0188, 'op_movep', 2), (0xB308, 'op_cmpm', 1), (0x4E40, 'op_trap', 1)):
            with self.subTest(f'{opcode:04x}'):
                self.assertEqual(gen.words_of(opcode, handler), words)


class StepFileTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def test_the_same_set_gives_the_same_files_in_any_order(self):
        listed = names(op_moveq=0x7001, op_rts=0x4E75, op_lea=0x41FA)
        rows = [(0x7001,), (0x4E75,), (0x41FA, 0x0010), (0x41FA, 0x0020)]
        first = gen.write_steps(self.folder, rows, listed)
        before = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.folder.iterdir()}
        self.assertEqual(gen.write_steps(self.folder, reversed(rows + rows), listed), first)
        self.assertEqual(before, {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.folder.iterdir()})
        text = (self.folder / 'rr_cdi_forms0.c').read_text(encoding='ascii')
        self.assertIn('op_lea(c, &w)', text)
        self.assertIn('{ 0x41fa, 0x0020 }', text)
        self.assertEqual((first['steps'], first['files']), (4, ['rr_cdi_forms0.c']))

    def test_a_smaller_set_leaves_no_old_step(self):
        listed = names(op_moveq=0x7001, op_rts=0x4E75)
        with unittest.mock.patch.object(gen, 'STEPS_PER_FILE', 1):
            gen.write_steps(self.folder, [(0x7001,), (0x4E75,)], listed)
            gen.write_steps(self.folder, [(0x4E75,)], listed)
        self.assertEqual((self.folder / 'rr_cdi_forms1.c').read_text(encoding='ascii'), '/* Generated: empty. */\n')
        self.assertNotIn('steps1', (self.folder / 'rr_cdi_index.c').read_text(encoding='ascii'))

    def test_a_damaged_record_is_refused(self):
        listed = names(op_lea=0x41FA)
        for row in ((0x41FA,), (0x41FA, 1, 2), (0x41FA, 0x10000), ()):
            with self.subTest(row), self.assertRaisesRegex(core.ConversionError, 'damaged'):
                gen.write_steps(self.folder, [row], listed)

    def test_the_record_and_the_list_of_handlers_are_read_strictly(self):
        seen = self.folder / 'seen.txt'
        seen.write_text('4e75 0000 0001 0002 0003\n4e75 0000 0001 0002 0003\n', encoding='ascii')
        self.assertEqual(gen.read_seen(seen), {(0x4E75, 0, 1, 2, 3)})
        listed = self.folder / 'handlers.txt'
        listed.write_text('op_illegal\n' * 65536, encoding='ascii')
        self.assertEqual(len(gen.read_handlers(listed)), 65536)
        listed.write_text('op_illegal\n' * 65535, encoding='ascii')
        with self.assertRaises(core.ConversionError):
            gen.read_handlers(listed)

    def test_an_engine_whose_text_moved_is_refused(self):
        with self.assertRaisesRegex(core.ConversionError, 'pinned CD-i engine changed: m68k.c'):
            gen.handlers('int main(void) { return 0; }\n')


if __name__ == '__main__':
    unittest.main()
