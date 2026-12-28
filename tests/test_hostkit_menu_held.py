"""A direction held in the in-game menus moves the same with a key, a D-pad and a stick, on every screen, with a keyboard that repeats by
pairs too (tools/hostkit_menu_held_selftest.py, when a C compiler and the pinned SDL2 build are available). No ROM, no visible window, no
sound."""
from pathlib import Path
import unittest

from tools import hostkit_menu_held_selftest as selftest

ROOT = Path(__file__).resolve().parents[1]


class MenuHeld(unittest.TestCase):
    def test_a_held_direction_moves_the_same_for_every_hand_and_screen(self):
        reason = selftest.ready()
        if reason:
            self.skipTest(reason)
        code, output = selftest.run_checks(ROOT / '.build/hostkit-menu-held-selftest')
        self.assertEqual(code, 0, output)
        self.assertEqual((output.count('513 checks, 0 failures'), output.count('435 checks, 0 failures')), (3, 2), output)      # two very slow screens


if __name__ == '__main__':
    unittest.main()
