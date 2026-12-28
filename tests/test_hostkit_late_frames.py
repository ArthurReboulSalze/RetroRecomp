"""A game locked to the screen keeps its sound when frames are late, and one that is never late plays as before
(tools/hostkit_late_frames_selftest.py, when a C compiler and the pinned SDL2 build are available). No ROM, no visible window, no sound."""
from pathlib import Path
import unittest

from tools import hostkit_late_frames_selftest as selftest

ROOT = Path(__file__).resolve().parents[1]


class LateFrames(unittest.TestCase):
    def test_late_frames_do_not_cut_the_sound(self):
        reason = selftest.ready()
        if reason:
            self.skipTest(reason)
        wrong, output = selftest.run_checks(ROOT / '.build/hostkit-late-frames-selftest')
        self.assertEqual(wrong, 0, output)
        self.assertIn('106 cases, 0 faults', output)

    def test_no_adapter_has_its_own_answer_to_a_late_frame(self):
        for adapter in (ROOT / 'native/hostkit/adapters').iterdir():
            self.assertNotIn('SDL_RenderSetVSync', adapter.read_text(encoding='utf-8'), adapter.name)


if __name__ == '__main__':
    unittest.main()
