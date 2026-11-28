"""The host kit's way out when the graphics card's renderer cannot be had (native/hostkit/shell/rrhk_main.c, open_picture_any):
every step logged with the video driver, the renderer asked for and SDL's error; the software renderer; one more video driver
(X11 after Wayland when the player set none); the software notice instead of a silent close. The loop checks of
tools/hostkit_renderer_selftest.py run when a C compiler and the pinned SDL2 build are available, skipped cleanly otherwise.
No ROM, no visible window, no sound device."""
import importlib.util
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('hostkit_renderer_selftest', ROOT / 'tools' / 'hostkit_renderer_selftest.py')
selftest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(selftest)
MAIN = (ROOT / 'native/hostkit/shell/rrhk_main.c').read_text(encoding='utf-8')


def function(name: str) -> str:
    start = MAIN.index(name)
    return MAIN[start:MAIN.index('\n}\n', start)]


class RendererFallbackLoopTests(unittest.TestCase):
    def test_software_renderer_next_driver_and_a_stop_that_says_why(self):
        reason = selftest.ready()
        if reason:
            self.skipTest(reason)
        ok, report = selftest.check_cases(selftest.build(ROOT / '.build/hostkit-renderer-selftest'))
        self.assertTrue(ok, report['failures'])


class RendererFallbackSourceTests(unittest.TestCase):
    def test_x11_is_tried_after_wayland_only_when_the_player_chose_no_driver(self):
        body = function('static const char *retry_driver(')
        self.assertIn('getenv("SDL_VIDEODRIVER")', body)
        self.assertIn('getenv("DISPLAY")', body)
        self.assertRegex(body, r'!strcmp\(first, "wayland"\)[^;]*"x11"')

    def test_the_test_hooks_need_a_hidden_window_run(self):
        body = function('static bool open_picture_any(')
        for name in ('RETRORECOMP_HOST_TEST_RENDERER_FAIL', 'RETRORECOMP_HOST_TEST_RETRY_DRIVER'):
            self.assertRegex(body, r'r->test_frames \? getenv\("' + name + r'"\)')
        self.assertEqual(len(re.findall(r'RETRORECOMP_HOST_TEST_(?:RENDERER_FAIL|RETRY_DRIVER)', MAIN.split('static bool open_picture_any(')[1])), 2)

    def test_open_run_has_no_silent_return_at_the_picture_steps(self):
        body = function('static bool open_picture(')
        self.assertIn('no window (SDL: %s)', body)
        self.assertIn('picture texture on this renderer (SDL: %s)', body)
        self.assertIn('no %s renderer (SDL: %s)', function('static SDL_Renderer *make_renderer('))


if __name__ == '__main__':
    unittest.main()
