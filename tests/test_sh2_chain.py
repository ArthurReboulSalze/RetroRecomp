"""The SH-2 chain: the instruction table, the planner and the generated runs. No ROM; the compiled part needs a toolchain and the pinned core."""
import importlib.util
import tempfile
import unittest
from pathlib import Path

from retrorecomp import sh2_chain, sh2_core, sh2_decode

ROOT = Path(__file__).resolve().parents[1]


class DecoderTests(unittest.TestCase):
    def test_every_form_of_the_manual_is_there_once(self):
        self.assertEqual(len(sh2_decode.ROWS), 142)
        for index, (value, mask, *_) in enumerate(sh2_decode.ROWS):
            self.assertEqual(value & mask, value)
            for other, other_mask, *_ in sh2_decode.ROWS[index + 1:]:
                self.assertNotEqual(value & other_mask & mask, other & mask & other_mask, f'{value:04x} and {other:04x} take the same word')

    def test_fields(self):
        cases = {0x2F86: ('MOV_L_PREDEC', 15, 8, 0, 0), 0x8BFE: ('BF', 0, 0, 0, -4), 0xAFFF: ('BRA', 0, 0, 0, -2), 0xD1FF: ('MOV_L_PC', 1, 0, 0, 1020),
                 0xE580: ('MOV_IMM', 5, 0, -128, 0), 0xC8FF: ('TST_IMM', 0, 0, 255, 0), 0x402B: ('JMP', 0, 0, 0, 0), 0x50F7: ('MOV_L_LOAD_DISP', 0, 15, 0, 28)}
        for word, wanted in cases.items():
            op = sh2_decode.decode(word)
            self.assertEqual((op.name, op.rn, op.rm, op.imm, op.disp), wanted, f'{word:04x}')
        self.assertIsNone(sh2_decode.decode(0x0000))
        self.assertIsNone(sh2_decode.decode(0xFFFF))

    def test_the_delayed_branches_are_the_manuals(self):
        self.assertEqual({row[2] for row in sh2_decode.ROWS} & sh2_decode.DELAYED, sh2_decode.DELAYED)
        self.assertFalse(sh2_decode.decode(0x8900).delayed)
        self.assertTrue(sh2_decode.decode(0x8D00).delayed)


class PinTests(unittest.TestCase):
    def test_an_edit_whose_text_moved_refuses_the_source(self):
        with self.assertRaisesRegex(ValueError, 'changed'):
            sh2_core.adapted('src/step.c', 'another text')
        self.assertEqual(sh2_core.adapted('src/sh7604_cache.c', 'kept as it is'), 'kept as it is')
        self.assertLessEqual(set(sh2_core.EDITS), set(sh2_core.FILES))

    def test_the_licence_is_fetched_with_the_code(self):
        self.assertIn('LICENSE', sh2_core.FILES)
        self.assertEqual(len(sh2_core.REVISION), 40)


class PlannerTests(unittest.TestCase):
    CASES = {row[2]: f'operation_{row[2]}(context)' for row in sh2_decode.ROWS}

    def run_of(self, words, plain=None):
        pcs = sorted(plain or words)
        return sh2_chain.Run('r', pcs, words, self.CASES)

    def test_a_run_is_contiguous_and_bounded(self):
        words = {0x06000000 + 2 * i: 0x0009 for i in range(600)}
        runs = sh2_chain.plan(words, set(words))
        self.assertEqual([len(run) for run in runs], [256, 256, 88])
        words.pop(0x06000010)
        words.pop(0x06000012)
        self.assertEqual(sh2_chain.plan(words, set(words))[0][-1], 0x0600000E)

    def test_a_slot_leaves_to_the_target_it_was_given(self):
        # BRA +2 ; NOP: the slot may belong to another branch when the first word was rewritten.
        text, entries, slots = self.run_of({0x06000000: 0xA001, 0x06000002: 0x0009, 0x06000006: 0x0009}, {0x06000000, 0x06000006}).text()
        self.assertEqual((entries, slots), ([0x06000000, 0x06000006], [0x06000002]))
        self.assertIn('if (__builtin_expect(dest != 0x06000006u, 0)) JUMP(dest);', text)

    def test_a_branch_in_a_slot_is_left_to_the_interpreter(self):
        text, _, slots = self.run_of({0x06000000: 0xA001, 0x06000002: 0xA001}, {0x06000000}).text()
        self.assertEqual(slots, [])
        self.assertNotIn('S_06000002', text)

    def test_each_view_of_the_memory_has_its_own_runs(self):
        # Through the cache and around it the same words are two runs: a pc-relative address is the view's own.
        words = {view | 0x06000000 + 2 * i: word for view in (0, 0x20000000) for i, word in enumerate((0xB001, 0x0009, 0x0009))}
        runs = sh2_chain.plan(words, set(words) - {0x06000002, 0x26000002})
        self.assertEqual([run[0] for run in runs], [0x06000000, 0x26000000])
        self.assertIn('state->pr = 0x26000004u;', self.run_of(words, runs[1]).text()[0])

    def test_a_control_instruction_at_the_end_of_a_run_holds_the_interrupts(self):
        text, _, _ = self.run_of({0x06000000: 0x401E}).text()              # LDC R0,GBR
        self.assertIn('LEAVE(0x06000002u)', text)
        self.assertNotIn('JUMP(0x06000002u)', text)


class CompiledTests(unittest.TestCase):
    def test_the_short_level_of_the_self_test(self):
        from retrorecomp.core import toolchain
        if not sh2_core.present():
            self.skipTest('the pinned SH-2 core is not in .deps (the self-test fetches it)')
        try:
            toolchain()
        except Exception as error:      # no compiler in this installation
            self.skipTest(f'no C toolchain: {error}')
        spec = importlib.util.spec_from_file_location('sh2_chain_selftest', ROOT / 'tools' / 'sh2_chain_selftest.py')
        tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tool)
        with tempfile.TemporaryDirectory() as folder:
            result = tool.run_checks(Path(folder), seeds=(1, 2))
        self.assertEqual(result['failures'], [])
        self.assertEqual(result['missing'], [])
        self.assertEqual(result['whole'], result['pairs'])
        self.assertEqual(result['kinds'], tool.KINDS)


if __name__ == '__main__':
    unittest.main()
