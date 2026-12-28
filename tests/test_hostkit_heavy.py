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


if __name__ == '__main__':
    unittest.main()
