"""The translated CD-i code without a ROM or a compiler: the OS-9 rules of the search, the regions, what a game is given. Each opcode is compared with the machine's handler by
tools/cdi_translate_selftest.py, which needs a compiler."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from retrorecomp import cdi_static, cdi_translate  # noqa: E402
from tests.test_cdi_codegen import names  # noqa: E402
from tests.test_cdi_conversion import module, words  # noqa: E402

LISTED = names(op_link=0x4E55, op_moveq=0x7001, op_rts=0x4E75, op_bcc=0x6100, op_trap=0x4E40, op_lea=0x41FA, op_unlk=0x4E5D, op_nop=0x4E71, op_pea=0x487A, op_jsr_jmp=0x4EBB,
               op_move=0x2F2B, op_stop=0x4E72)
for more, handler in ((0x4EFB, 'op_jsr_jmp'), (0x266B, 'op_move'), (0x303B, 'op_move'), (0x6002, 'op_bcc'), (0x6004, 'op_bcc'), (0x66FC, 'op_bcc'), (0x3081, 'op_move'), (0x7005, 'op_moveq'),
                      (0x7006, 'op_moveq'), (0x7007, 'op_moveq'), (0x7000, 'op_moveq')):
    LISTED[more] = handler


def found(code: str) -> set[int]:
    """The places of authored code, from its first byte, something goes to."""
    return {at - 0x48 for at in cdi_static.walk(module(words(code)), LISTED)[1] if at >= 0x48}


class RuleTests(unittest.TestCase):
    def test_the_callback_of_an_interrupt_is_code(self):
        self.assertIn(12, found('41fa 000a 4e40 002a 4e75 ffff 7005 4e75'))
        self.assertNotIn(12, found('41fa 000a 4e40 0029 4e75 ffff 7005 4e75'))             # another service: the address of data

    def test_a_library_call_comes_back(self):
        self.assertIn(14, found('487a 000c 2f2b 0010 266b 0410 4e75 7005 4e75'))
        self.assertNotIn(14, found('487a 000c 2f2b 0010 266b 0414 4e75 7005 4e75'))        # not the pair of vectors of one library

    def test_a_constant_index_is_a_call(self):
        self.assertIn(12, found('7006 4ebb 0002 4e75 ffff ffff 7005 4e75'))

    def test_a_run_of_branches_is_a_table(self):
        self.assertTrue({4, 6} <= found('4efb 0002 6002 6004 7005 4e75 7006 4e75'))

    def test_a_table_of_offsets_ends_where_its_first_place_begins(self):
        # MOVE.W (6,PC,D0.W),D0 / JMP (2,PC,D0.W), two offsets from the table, then their code
        places = found('303b 0006 4efb 0002 0004 0008 7005 4e75 7006 4e75')
        self.assertTrue({12, 16} <= places)

    def test_the_pin_of_the_rules_is_a_revision(self):
        self.assertRegex(cdi_static.OS9_RULES_REV, r'^[0-9a-f]{40}$')


class RegionTests(unittest.TestCase):
    def region(self, code: str, start: int = 0) -> cdi_translate.Region:
        return cdi_translate.Region(words(code) + b'\x4a\xfc' * 8, start, LISTED)

    def test_a_region_stops_where_the_machine_must_go_on(self):
        region = self.region('7005 4e71 4e72 2700 4e75')
        self.assertEqual(([i.at for i in region.instructions], region.size, region.resumes), ([0, 2], 4, 8))

    def test_what_nothing_reaches_is_not_translated(self):
        region = self.region('7005 4e75 7006 4e75')
        self.assertEqual([i.at for i in region.instructions], [0, 2])
        self.assertEqual(len(region.raw), cdi_translate.KEY)                    # a short region is compared with what follows it

    def test_a_loop_stays_inside_and_checks_its_budget(self):
        region = self.region('7005 4e71 66fc 4e75')
        text = region.text('r')
        self.assertIn(2, region.labels)
        self.assertIn('if (go) goto i2;', text)
        self.assertIn(f'if (u > {-region.stretch[2] * cdi_translate.CLOCK}) LEAVE(2);', text)

    def test_a_store_into_its_own_bytes_leaves_the_region(self):
        self.assertIn('if (rr_own(k, p', self.region('3081 4e75').text('r'))

    def test_the_bound_counts_every_access(self):
        region = self.region('3081 4e75')
        move, back = region.instructions
        self.assertEqual(move.bound(), 7 + 4 + cdi_translate.FETCH_WAIT + cdi_translate.WRITE_WAIT)
        self.assertEqual(back.bound(), 15 + cdi_translate.FETCH_WAIT + 2 * cdi_translate.READ_WAIT)

    def test_the_constants_of_both_sides_agree(self):
        steps = (ROOT / 'native/cdi_machine/cdi_steps.h').read_text(encoding='utf-8')
        regions = (ROOT / 'native/cdi_machine/cdi_regions.h').read_text(encoding='utf-8')
        self.assertIn(f'#define RR_PLACE {cdi_translate.PLACE}\n', steps)
        self.assertIn(f'#define RR_CLOCK {cdi_translate.CLOCK}\n', regions)


class PlanTests(unittest.TestCase):
    def test_only_the_code_the_routes_came_to_is_translated_and_once(self):
        inside = words('7005 4e71 4e71 4e71 4e71 4e71 4e71 4e71 4e75')
        other = words('7006 4e71 4e71 4e71 4e71 4e71 4e71 4e71 4e75')
        outside = words('7007 4e71 4e71 4e71 4e71 4e71 4e71 4e71 4e75').ljust(cdi_translate.PLACE, b'\xff')
        modules = [module(inside), module(other)]
        regions, told = cdi_translate.plan(modules, [inside.ljust(cdi_translate.PLACE, b'\xff'), outside, outside], LISTED)
        self.assertEqual(told, {'regions_in_modules': 1, 'regions_outside_modules': 1, 'module_regions_left_to_steps': 1})
        self.assertEqual([region.raw[:2] for region in regions], [b'\x70\x05', b'\x70\x07'])

    def test_the_same_regions_give_the_same_files_and_a_smaller_set_leaves_none(self):
        one, two = (cdi_translate.Region(words(code) + b'\x4a\xfc' * 8, 0, LISTED) for code in ('7005 4e71 4e75', '7006 4e71 4e75'))
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder)
            told = cdi_translate.write_regions(target, [one, two, one])
            self.assertEqual((told['regions'], told['entries'], told['instructions']), (2, 6, 6))
            first = {path.name: path.read_bytes() for path in target.iterdir()}
            cdi_translate.write_regions(target, [one, two])
            self.assertEqual(first, {path.name: path.read_bytes() for path in target.iterdir()})
            cdi_translate.write_regions(target, [])
            self.assertNotIn(b'rr_region0', (target / 'rr_cdi_regions0.c').read_bytes())
            self.assertIn(b'const int rr_region_count = 0;', (target / 'rr_cdi_region_index.c').read_bytes())


if __name__ == '__main__':
    unittest.main()
