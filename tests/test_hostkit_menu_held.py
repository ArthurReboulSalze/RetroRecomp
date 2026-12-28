"""A direction held in the in-game menus moves the same with a key, a D-pad and a stick, on every screen, with a keyboard that repeats by
pairs too (tools/hostkit_menu_held_selftest.py, when a C compiler and the pinned SDL2 build are available). No ROM, no visible window, no
sound."""
from pathlib import Path
import re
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
        done = [int(count) for count in re.findall(r'^(\d+) checks, 0 failures$', output, re.M)]
        self.assertEqual(len(done), selftest.SCREENS, output)
        self.assertGreater(min(done[:3]), 540, output)      # the two others are very slow: some scenes are not for them
        self.assertGreater(min(done), 450, output)


if __name__ == '__main__':
    unittest.main()
