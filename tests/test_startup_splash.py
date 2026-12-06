"""The start-up picture (Arthur's 04 quater A, 6 December 2026): an opaque 200-pixel square, the same on Windows and Linux, with
the cartridge and the wordmark, the step's text and the version; each step a little different (the circle turns)."""
import unittest

from retrorecomp.gui import SPLASH_SIZE, SPLASH_STEPS, startup_picture


class StartupPictureTests(unittest.TestCase):
    def test_an_opaque_square_the_same_on_both_systems(self):
        picture = startup_picture(2, 'Starting…', '9.9.9', True)
        self.assertEqual(picture.size, (SPLASH_SIZE, SPLASH_SIZE))
        self.assertEqual(set(picture.getchannel('A').getdata()), {255})
        self.assertEqual(picture.tobytes(), startup_picture(2, 'Starting…', '9.9.9', False).tobytes())

    def test_gold_top_edge_cartridge_and_wordmark(self):
        picture = startup_picture(1, '', '9.9.9')
        self.assertEqual(picture.getpixel((100, 1))[:3], (224, 177, 63))
        middle = [picture.getpixel((x, 50))[:3] for x in range(60, 140)]
        self.assertTrue(any(max(pixel) > 150 for pixel in middle))          # the cartridge's light edges
        word = [picture.getpixel((x, 104 + 4))[:3] for x in range(30, 170)]
        self.assertTrue(any(min(pixel) > 200 for pixel in word))            # the wordmark's white letters

    def test_each_step_moves(self):
        pictures = [startup_picture(step, '', '9.9.9').tobytes() for step in range(1, SPLASH_STEPS + 1)]
        self.assertEqual(len(set(pictures)), SPLASH_STEPS)


if __name__ == '__main__':
    unittest.main()
