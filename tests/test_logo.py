"""Retro-Recomp's logo: the shipped icons and the games' menu mark are the ones tools/prepare_logo.py draws."""
from pathlib import Path
import re
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))

from PIL import Image

import prepare_logo
from retrorecomp.artwork import ICON_SIZES
from retrorecomp.paths import ROOT


class Logo(unittest.TestCase):
    def icon(self, size):
        with Image.open(ROOT / f'assets/Retro-Recomp-icon-{size}.png') as image:
            return image.convert('RGBA')

    def test_every_size_is_square_and_transparent_outside_the_drawing(self):
        for size in ICON_SIZES:
            image = self.icon(size)
            self.assertEqual(image.size, (size, size))
            self.assertEqual(image.getpixel((0, 0))[3], 0, size)

    def test_the_icon_file_holds_the_same_pictures_at_every_size(self):
        with Image.open(ROOT / 'assets/Retro-Recomp.ico') as ico:
            self.assertEqual(sorted(ico.ico.sizes()), sorted((n, n) for n in ICON_SIZES))
            for size in ICON_SIZES:
                self.assertEqual(ico.ico.getimage((size, size)).convert('RGBA').tobytes(), self.icon(size).tobytes(), size)

    def test_the_small_sizes_are_the_drawn_ones(self):
        for size in prepare_logo.SMALL:
            self.assertEqual(self.icon(size).tobytes(), prepare_logo.pixel_art(size).tobytes(), size)

    def test_the_games_menu_mark_is_the_drawn_one(self):
        source = (ROOT / 'native/retro_menu.c').read_text(encoding='utf-8')
        block = re.search(r'icon_logo\[20\] = \{(.*?)\};', source, re.S).group(1)
        words = [int(value.strip().removesuffix('ull'), 16) for value in block.split(',')]
        self.assertEqual(words, prepare_logo.menu_rows())


if __name__ == '__main__':
    unittest.main()
