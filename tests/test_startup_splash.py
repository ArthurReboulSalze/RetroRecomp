"""The start-up picture (Arthur's 04 quater A, 6 December 2026, and his bounce of the same evening): an opaque 200-pixel square,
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
        self.assertEqual(picture.getpixel((100, 1))[:3], (224, 177, 63))
        middle = [picture.getpixel((x, 60))[:3] for x in range(60, 140)]
        self.assertTrue(any(max(pixel) > 150 for pixel in middle))          # the cartridge's light edges
        word = [picture.getpixel((x, SPLASH_WORD_TOP + 4))[:3] for x in range(30, 170)]
        self.assertTrue(any(min(pixel) > 200 for pixel in word))            # the wordmark's white letters

    def test_each_step_differs(self):
        pictures = [startup_picture(step, '', '9.9.9').tobytes() for step in range(1, SPLASH_STEPS + 1)]
        self.assertEqual(len(set(pictures)), SPLASH_STEPS)


class BounceTests(unittest.TestCase):
    def test_whole_pixels_a_rise_a_landing_and_a_second_smaller_bounce(self):
        heights = [splash_bounce(i / 100) for i in range(int(SPLASH_BOUNCE * 100))]
        self.assertTrue(all(isinstance(h, int) for h in heights))
        self.assertEqual(min(heights), -14)                                  # the first bounce's top
        self.assertIn(1, heights)                                            # it lands a pixel low
        second = heights[heights.index(1):]
        self.assertEqual(min(second), -4)                                    # the second bounce, smaller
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


if __name__ == '__main__':
    unittest.main()
