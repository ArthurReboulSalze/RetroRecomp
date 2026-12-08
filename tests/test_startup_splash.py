"""The start-up picture (Arthur's 04 quater A, 6 December 2026, and his bounce of the same evening): an opaque square (1.5 times the 6 December 200 pixels since 8 December 2026),
the same on Windows and Linux, with the cartridge, the wordmark, the step's text and the version; the cartridge rises, falls,
lands a pixel low and bounces again, in whole pixels; the build gives the splash its beats (splash_tick)."""
import unittest
from unittest import mock

from retrorecomp import splash_tick
from retrorecomp.gui import SPLASH_BOUNCE, SPLASH_SIZE, SPLASH_STEPS, SPLASH_WORD_TOP, splash_bounce, startup_picture


class StartupPictureTests(unittest.TestCase):
    def test_an_opaque_square_the_same_on_both_systems(self):
        picture = startup_picture(2, 'Starting…', '9.9.9', True)
        self.assertEqual(picture.size, (SPLASH_SIZE, SPLASH_SIZE))
        self.assertEqual(set(picture.getchannel('A').getdata()), {255})
        self.assertEqual(picture.tobytes(), startup_picture(2, 'Starting…', '9.9.9', False).tobytes())

    def test_gold_top_edge_cartridge_and_wordmark(self):
        picture = startup_picture(1, '', '9.9.9', seconds=0)
        from retrorecomp.splash import _s
        self.assertEqual(picture.getpixel((_s(100), 1))[:3], (224, 177, 63))
        middle = [picture.getpixel((x, _s(60)))[:3] for x in range(_s(60), _s(140))]
        self.assertTrue(any(max(pixel) > 150 for pixel in middle))          # the cartridge's light edges
        word = [picture.getpixel((x, SPLASH_WORD_TOP + _s(4)))[:3] for x in range(_s(30), _s(170))]
        self.assertTrue(any(min(pixel) > 200 for pixel in word))            # the wordmark's white letters

    def test_one_and_a_half_times_the_6_december_square_drawn_at_its_size(self):
        """Arthur, 8 Dec 2026: 50 % bigger, crisp. Every dimension is the former one times 1.5, drawn at that size: the
        cartridge is made at 132 pixels (never an enlarged 88), the wordmark at 3 pixels per cell."""
        from PIL import Image
        from retrorecomp.paths import ASSETS
        from retrorecomp.splash import SPLASH_CART_TOP, SPLASH_RING, SPLASH_WORD_CELL
        self.assertEqual(SPLASH_SIZE, 300)
        self.assertEqual((SPLASH_CART_TOP, SPLASH_WORD_TOP, SPLASH_RING, SPLASH_WORD_CELL), (47, 170, 24, 3))
        with Image.open(ASSETS / 'assets/Retro-Recomp-splash.png') as cartridge:
            self.assertEqual(cartridge.width, 132)
            self.assertEqual(set(cartridge.getchannel('A').getdata()) - {0, 255}, set())      # whole edges, no fringe

    def test_each_step_differs(self):
        pictures = [startup_picture(step, '', '9.9.9').tobytes() for step in range(1, SPLASH_STEPS + 1)]
        self.assertEqual(len(set(pictures)), SPLASH_STEPS)


class BounceTests(unittest.TestCase):
    def test_whole_pixels_a_rise_a_landing_and_a_second_smaller_bounce(self):
        heights = [splash_bounce(i / 100) for i in range(int(SPLASH_BOUNCE * 100))]
        self.assertTrue(all(isinstance(h, int) for h in heights))
        self.assertEqual(min(heights), -21)                                  # the first bounce's top (14 x 1.5)
        self.assertIn(2, heights)                                            # it lands a little low (1 x 1.5)
        second = heights[heights.index(2):]
        self.assertEqual(min(second), -6)                                    # the second bounce, smaller (4 x 1.5)
        self.assertEqual(heights[-1], 0)                                     # then it rests
        self.assertEqual(splash_bounce(0.2), splash_bounce(0.2 + SPLASH_BOUNCE))   # a loop

    def test_the_cartridge_moves_in_the_picture(self):
        self.assertNotEqual(startup_picture(1, '', '9.9.9', seconds=0).tobytes(),
                            startup_picture(1, '', '9.9.9', seconds=0.3).tobytes())


class TickTests(unittest.TestCase):
    def tearDown(self):
        splash_tick.stop()

    def test_no_splash_costs_nothing(self):
        splash_tick.stop()
        splash_tick.tick()                                                   # nothing registered: nothing happens

    def test_beats_are_spaced_and_imports_give_beats(self):
        beats = []
        splash_tick.start(lambda: beats.append(1))
        with mock.patch('time.perf_counter', side_effect=[1.0, 1.01, 1.05]):
            splash_tick.tick(); splash_tick.tick(); splash_tick.tick()
        self.assertEqual(len(beats), 2)                                      # 10 ms after one: skipped
        import importlib
        with mock.patch('time.perf_counter', return_value=5.0):
            importlib.util.find_spec('retrorecomp.no_such_module_here')
        self.assertEqual(len(beats), 3)                                      # the import hook gave one
        splash_tick.stop()
        self.assertNotIn(splash_tick._FINDER, __import__('sys').meta_path)

    def test_a_failing_splash_stops_the_beats(self):
        def broken():
            raise RuntimeError('drawing failed')
        splash_tick.start(broken)
        splash_tick.tick()                                                   # never raises into the build
        self.assertIsNone(splash_tick._callback)

    def test_a_beat_comes_only_from_the_thread_that_owns_tk(self):
        import threading
        beats = []
        splash_tick.start(lambda: beats.append(1))
        with mock.patch('time.perf_counter', return_value=9.0):
            worker = threading.Thread(target=splash_tick.tick)
            worker.start(); worker.join()
        self.assertEqual(beats, [])
        with mock.patch('time.perf_counter', return_value=9.0):
            splash_tick.tick()
        self.assertEqual(beats, [1])


class EarlyStartTests(unittest.TestCase):
    """Arthur, 7 December 2026: the picture moves before the converter is imported (retrorecomp/splash.py, RetroRecomp.py)."""

    def test_only_the_window_s_command_line_opens_it_never_a_test(self):
        from retrorecomp.splash import early_start
        with mock.patch('tkinter.Tk') as tk_root:
            for argv in (['RetroRecomp.py', 'games'], ['RetroRecomp.py', '_restart', '12'], ['RetroRecomp.py', 'gui', '--json']):
                self.assertIsNone(early_start(argv, {'DISPLAY': ':0'}), argv)
            self.assertIsNone(early_start(['RetroRecomp.py'], {'RETRO_RECOMP_TESTING': '1', 'DISPLAY': ':0'}))
            tk_root.assert_not_called()

    def test_the_imports_give_beats_and_a_failing_one_is_left_for_the_real_import(self):
        from retrorecomp.splash import EarlyStart
        picture = mock.Mock(closed=False)
        early = EarlyStart(mock.Mock(), picture)
        seen = []
        real = __import__('importlib').import_module

        def importing(name):
            seen.append((name, splash_tick._callback is picture.beat))
            if name == 'retrorecomp.no_such_module':
                raise ImportError(name)
            return real(name)
        with mock.patch('importlib.import_module', side_effect=importing):
            early.preload(('json', 'retrorecomp.no_such_module', 'csv'))
        self.assertEqual(seen, [('json', True), ('retrorecomp.no_such_module', True)])     # stops at the failure, no raise
        self.assertIsNone(splash_tick._callback)                                            # the beats stop with it

    def test_the_window_takes_the_early_root_and_a_second_converter_closes_it(self):
        from retrorecomp import gui
        early = mock.Mock()
        with mock.patch('retrorecomp.updater.use_installed_tools'), mock.patch.object(gui, 'claim_instance', return_value=None), \
                mock.patch.object(gui.tk, 'Tk') as tk_root:
            gui.launch(early=early)
        early.close.assert_called_once_with()
        tk_root.assert_not_called()


if __name__ == '__main__':
    unittest.main()
