"""A PC too slow for the internal resolution is told once, and one that follows never, whatever halts the game (tools/hostkit_heavy_selftest.py,
when a C compiler and the pinned SDL2 build are available). No ROM, no visible window, no sound."""
from pathlib import Path
import unittest

from tools import hostkit_heavy_selftest as selftest

ROOT = Path(__file__).resolve().parents[1]


class Heavy(unittest.TestCase):
    def test_only_a_pc_that_does_not_follow_is_told(self):
        reason = selftest.ready()
        if reason:
            self.skipTest(reason)
        wrong, output = selftest.run_checks(ROOT / '.build/hostkit-heavy-selftest')
        self.assertEqual(wrong, 0, output)

    def test_the_kit_s_loop_asks_its_match_where_the_check_answers(self):
        """The copy of rrhk_main.c the check builds: every call is the check's own, and a file that calls otherwise is refused with words."""
        text = (ROOT / 'native/hostkit' / selftest.MAIN).read_text(encoding='utf-8')
        ours = selftest.main_with_our_match(text)
        for call, times in selftest.MATCH.items():
            self.assertNotIn(call, ours)
            self.assertEqual(ours.count(call.replace('rrhk_', 'made_up_')), times + 1, call)      # its declaration too
            with self.assertRaisesRegex(RuntimeError, 'expected'):
                selftest.main_with_our_match(text.replace(call, 'other('))


if __name__ == '__main__':
    unittest.main()
