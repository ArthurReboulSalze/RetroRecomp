"""Retro-Recomp's logo: the shipped icons, the games' menu mark and the banners are what tools/prepare_logo.py draws."""
from pathlib import Path
import re
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))

from PIL import Image, ImageChops

import prepare_logo
from retrorecomp.artwork import ICON_SIZES
from retrorecomp.branding import wordmark_rectangles
from retrorecomp.paths import ROOT


class Logo(unittest.TestCase):
    def icon(self, size):
        with Image.open(ROOT / f'assets/Retro-Recomp-icon-{size}.png') as image:
            return image.convert('RGBA')

    def test_every_size_is_square_and_transparent_outside_the_drawing(self):
        for size in ICON_SIZES:
            image = self.icon(size)
            self.assertEqual(image.size, (size, size))
            self.assertLess(image.getpixel((0, 0))[3], 16, size)

    def test_the_icon_file_holds_the_same_pictures_at_every_size(self):
        with Image.open(ROOT / 'assets/Retro-Recomp.ico') as ico:
            self.assertEqual(sorted(ico.ico.sizes()), sorted((n, n) for n in ICON_SIZES))
            for size in ICON_SIZES:
                self.assertEqual(ico.ico.getimage((size, size)).convert('RGBA').tobytes(), self.icon(size).tobytes(), size)

    def test_the_letters_are_in_the_middle_whatever_the_little_squares(self):
        # Arthur, 14 December 2026: the white line runs from one R's outer edge to the other's
        for size in (n for n in ICON_SIZES if n >= 64):
            image = self.icon(size).convert('RGB')
            white = [x for y in range(size * 3 // 5, size) for x in range(size) if min(image.getpixel((x, y))) > 200]
            self.assertLessEqual(abs(min(white) - (size - 1 - max(white))), max(1, size // 64), size)

    def test_the_small_sizes_are_the_drawn_ones(self):
        for size in prepare_logo.SMALL:
            self.assertEqual(self.icon(size).tobytes(), prepare_logo.pixel_art(size).tobytes(), size)

    def test_the_games_menu_mark_is_the_drawn_one(self):
        source = (ROOT / 'native/retro_menu.c').read_text(encoding='utf-8')
        block = re.search(r'icon_logo\[10\] = \{(.*?)\};', source, re.S).group(1)
        words = [int(value.strip().removesuffix('ull'), 16) for value in block.split(',')]
        self.assertEqual(words, prepare_logo.menu_rows())


class Banners(unittest.TestCase):
    """The README's headers carry the logo at the left of the lettering; the other banners the lettering alone."""

    def picture(self, name):
        with Image.open(ROOT / name) as image:
            return image.convert('RGBA')

    def assert_wordmark(self, image, x, y, cell):
        for (left, top, right, bottom), _ in wordmark_rectangles(x, y, cell):
            self.assertEqual(image.getpixel(((left + right) // 2, (top + bottom) // 2))[3], 255, (left, top))

    def test_each_header_is_the_logo_then_the_lettering_in_the_middle(self):
        logos = {'dark': self.picture(prepare_logo.MASTER), 'light': self.picture(prepare_logo.MASTER_BLACK)}
        width, gap = prepare_logo.WORDMARK_CELLS * prepare_logo.HEADER_CELL, prepare_logo.HEADER_GAP
        for name in ('dark', 'light'):
            image = self.picture(f'MEDIAS/RetroRecomp_header_{name}.png')
            left, top, right, bottom = image.getchannel('A').getbbox()
            self.assertLessEqual(abs(left - (image.width - right)), 1, name)
            self.assertLessEqual(abs(top - (image.height - bottom)), 1, name)
            self.assert_wordmark(image, right - width, top, prepare_logo.HEADER_CELL)
            air = image.crop((right - width - gap, 0, right - width, image.height))
            self.assertIsNone(air.getchannel('A').getbbox(), name)
            self.assertGreater(right - width - gap - left, bottom - top, name)     # the logo: wider than it is high
            self.assertEqual(prepare_logo.header(image, logos[name]).tobytes(), image.tobytes(), name)

    def test_the_application_banner_is_the_drawn_one(self):
        self.assertEqual(self.picture('assets/Retro-Recomp-banner.png').tobytes(), prepare_logo.app_banner().tobytes())

    def test_the_wide_banner_starts_with_the_name_and_keeps_the_consoles(self):
        image = self.picture('MEDIAS/RetroRecomp_ban.png')
        background = Image.new('RGB', image.size, image.getpixel((0, 0))[:3])
        left, _, right, _ = ImageChops.difference(image.convert('RGB'), background).getbbox()
        self.assertLessEqual(abs(left - (image.width - right)), 3)
        self.assert_wordmark(image, left, 92, 18)
        self.assertGreater(right, left + prepare_logo.WORDMARK_CELLS * 18 + 600)


if __name__ == '__main__':
    unittest.main()
