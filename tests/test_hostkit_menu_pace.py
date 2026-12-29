"""An open menu answers a pad as fast as a key, within about one refresh when the game is locked to the screen
(tools/hostkit_menu_pace_selftest.py, when a C compiler and the pinned SDL2 build are available). No ROM, no visible window, no sound."""
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('hostkit_menu_pace_selftest', ROOT / 'tools' / 'hostkit_menu_pace_selftest.py')
selftest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(selftest)


class MenuPace(unittest.TestCase):
    def test_a_menu_answers_within_about_one_refresh(self):
        reason = selftest.ready()
        if reason:
            self.skipTest(reason)
        code, output = selftest.run_checks(ROOT / '.build/hostkit-menu-pace-selftest')
        self.assertEqual(code, 0, output)
        self.assertRegex(output, r'108 checks, 0 failures')


if __name__ == '__main__':
    unittest.main()
