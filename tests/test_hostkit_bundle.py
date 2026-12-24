"""« Switch game » of a bundle's game through the host kit's loop (tools/hostkit_bundle_selftest.py): runs when a C compiler and
the pinned SDL2 build are available, and skips cleanly otherwise. No ROM, no visible window, no sound device."""
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('hostkit_bundle_selftest', ROOT / 'tools' / 'hostkit_bundle_selftest.py')
selftest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(selftest)


class SwitchGameTests(unittest.TestCase):
    def test_the_tile_opens_the_list_and_a_choice_ends_the_game_for_the_launcher(self):
        reason = selftest.ready()
        if reason:
            self.skipTest(reason)
        code, output, seconds = selftest.run_checks(ROOT / '.build/hostkit-bundle-selftest')
        self.assertEqual(code, 0, output)
        self.assertEqual(output.count('PASS'), 5, output)
        self.assertLess(seconds, selftest.HANG_SECONDS, output)


if __name__ == '__main__':
    unittest.main()
