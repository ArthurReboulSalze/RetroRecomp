"""Static candidates of a PlayStation game (psx_static, trial): placement by observed runs, the control-flow walk and the planner's
order, on authored words only (no game, no BIOS byte)."""
import struct
import unittest

from retrorecomp import psx_native, psx_static

NOP = 0x00000000
JR_RA = 0x03E00008
ADDIU_SP = 0x27BDFFE0                   # addiu sp, sp, -32


def jal(address):
    return 0x0C000000 | ((address & 0x0FFFFFFF) >> 2)


def beq(from_address, to_address):
    return 0x10000000 | (((to_address - from_address - 4) >> 2) & 0xFFFF)


class Table:
    def name(self, word):
        return 'INTERRUPT' if word == 0xFFFFFFFF else 'ANY'


BASE = 0x10000


def image(words):
    return struct.pack(f'<{len(words)}I', *words)


class Walk(unittest.TestCase):
    def setUp(self):
        # 0x10000: calls 0x10020, branches over a word, returns; 0x10020: returns; the next function follows with no caller;
        # 0x10040: reached only by the pointer word at the end.
        self.words = [jal(0x10020), NOP, beq(0x10008, 0x10010), NOP, JR_RA, NOP, 0xFFFFFFFF, 0xFFFFFFFF,
                      0x24020001, JR_RA, NOP, 0x24020002, JR_RA, NOP, 0xFFFFFFFF, 0xFFFFFFFF,
                      ADDIU_SP, JR_RA, NOP, 0x80000000 | (BASE + 0x40)]

    def test_the_walk_follows_calls_branches_the_next_function_and_prologue_pointers(self):
        reached = psx_static.walk_image(BASE, image(self.words), [BASE], Table())
        offsets = sorted((a - BASE) // 4 for a in reached)
        # 19 is the pointer, data after the last function: the next-function rule walks into it (a candidate the guard never runs)
        self.assertEqual(offsets, [0, 1, 2, 3, 4, 5, 8, 9, 10, 11, 12, 13, 16, 17, 18, 19])

    def test_an_image_is_placed_by_the_runs_the_routes_observed(self):
        words = [0x24020000 | n for n in range(64)]
        pairs = {(0x80000 + 4 * n, w): psx_native.Observed(1) for n, w in enumerate(words[10:30], start=10)}
        placed = psx_static.place([('x', None, image(words)), ('y', None, image([NOP] * 64))], pairs)
        self.assertEqual([(name, load) for name, load, _ in placed], [('x', 0x80000)])

    def test_observed_words_rank_before_static_candidates(self):
        pairs = {(BASE, 0x24020005): psx_native.Observed(0, False, 2), (BASE, 0x24020006): psx_native.Observed(0, False, 1),
                 (BASE, 0x24020007): psx_native.Observed(3)}
        steps = psx_native.plan(pairs, Table()).steps
        self.assertEqual([s[2][0][1] for s in sorted(steps, key=lambda s: s[1])], [0x24020007, 0x24020006, 0x24020005])


if __name__ == '__main__':
    unittest.main()
