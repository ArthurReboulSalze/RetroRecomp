"""The window's colour themes (retrorecomp/themes.py): no window, no ROM."""
import re
import unittest
from pathlib import Path

from retrorecomp import branding, themes
from retrorecomp.i18n import STRINGS

PACKAGE = Path(__file__).resolve().parent.parent / 'retrorecomp'
HEX = re.compile(r'^#[0-9a-f]{6}$')


class ThemeTests(unittest.TestCase):
    def tearDown(self):
        themes.select(themes.saved_name())

    def test_every_preset_has_the_eighteen_keys_and_plain_colours(self):
        self.assertEqual(len(themes.KEYS), 18)
        self.assertGreaterEqual(len(themes.PRESETS), 4)
        for name, preset in themes.PRESETS.items():
            self.assertEqual(set(preset), set(themes.KEYS), name)
            for key, colour in preset.items():
                self.assertRegex(colour, HEX, (name, key))

    def test_readability_text_on_background_and_on_field(self):
        # WCAG 2.x, normal text: at least 4.5:1. The muted text and the label on the accent button hold the same bar.
        for name, preset in themes.PRESETS.items():
            for text, ground in (('text', 'background'), ('text', 'field'), ('text', 'panel'), ('muted', 'background'),
                                 ('gold_text', 'gold')):
                ratio = themes.contrast_ratio(preset[text], preset[ground])
                self.assertGreaterEqual(ratio, 4.5, (name, text, ground, round(ratio, 2)))

    def test_contrast_formula_known_values(self):
        self.assertAlmostEqual(themes.contrast_ratio('#000000', '#ffffff'), 21.0, places=6)
        self.assertAlmostEqual(themes.contrast_ratio('#777777', '#777777'), 1.0, places=6)

    def test_default_preset_is_branding_and_branding_never_changes(self):
        before = dict(branding.COLORS)
        self.assertIs(themes.PRESETS[themes.DEFAULT], branding.COLORS)
        for name in themes.PRESETS:
            themes.select(name)
            self.assertEqual(branding.COLORS, before, name)
            for key in themes.KEYS:
                self.assertEqual(themes.PALETTE[key], themes.PRESETS[name][key])
        themes.select(themes.DEFAULT)
        for key in themes.KEYS:
            self.assertEqual(themes.PALETTE[key], before[key])

    def test_palette_keeps_its_identity_when_the_theme_changes(self):
        held = themes.PALETTE
        themes.select('ocean')
        self.assertIs(held, themes.PALETTE)
        self.assertEqual(held['gold'], themes.PRESETS['ocean']['gold'])

    def test_unknown_theme_is_the_default(self):
        self.assertEqual(themes.select('nope'), themes.DEFAULT)
        self.assertEqual(themes.select(None), themes.DEFAULT)

    def test_derived_shades_equal_the_grey_literals_they_replace(self):
        palette = themes.palette_of(themes.DEFAULT)
        self.assertEqual((palette['card'], palette['card2'], palette['odd_row']), ('#2b2b2b', '#323232', '#1e1e1e'))

    def test_branding_apply_theme_shim_puts_the_dict_back(self):
        before = dict(branding.COLORS)
        themes.select('daylight')
        with themes._branding_shows_palette():
            self.assertEqual(branding.COLORS['background'], themes.PRESETS['daylight']['background'])
        self.assertEqual(branding.COLORS, before)

    def test_wordmark_uses_the_theme_text_and_accent(self):
        themes.select('ocean')
        colours = {colour for _, colour in themes.wordmark_rectangles(0, 0, 1)}
        self.assertEqual(colours, {themes.PRESETS['ocean']['text'], themes.PRESETS['ocean']['gold']})
        boxes = [box for box, _ in themes.wordmark_rectangles(0, 0, 1)]
        self.assertEqual(boxes, [box for box, _ in branding.wordmark_rectangles(0, 0, 1)])

    def test_the_dark_scenes_text_reads_in_every_theme(self):
        # The help and the credits are dark whatever the theme: their text takes themes.scene_ink (ink_on), never a light theme's dark text.
        for name in themes.PRESETS:
            themes.select(name)
            ink = themes.scene_ink('#141414', '#202020')
            for background in ('#141414', '#202020'):
                for key in ('text', 'muted', 'gold', 'gold_hover'):
                    ratio = themes.contrast_ratio(ink[key], background)
                    self.assertGreaterEqual(ratio, 4.5, (name, key, background, round(ratio, 2)))
            self.assertGreaterEqual(themes.contrast_ratio(ink['gold_text'], ink['gold']), 4.5, (name, 'gold_text'))
        themes.select('daylight')
        self.assertEqual(themes.scene_ink('#141414')['text'], branding.COLORS['text'])     # a light theme gives way to the default's light text

    def test_the_help_and_the_credits_read_their_text_from_the_scene_ink(self):
        help_source = (PACKAGE / 'gui_window.py').read_text(encoding='utf-8')
        help_source = help_source[help_source.index('    def help_multiplayer'):]
        self.assertNotRegex(help_source.replace("colour == COLORS['gold']", ''), r"COLORS\['(text|muted|gold|gold_text|gold_hover)'\]")
        credits = (PACKAGE / 'credits_demo.py').read_text(encoding='utf-8')
        self.assertIn('scene_ink(', credits)
        self.assertNotRegex(credits, r"COLORS\['(text|muted|gold_hover)'\]")

    def test_every_palette_key_the_window_reads_exists(self):
        used = set()
        for path in PACKAGE.glob('*.py'):
            text = path.read_text(encoding='utf-8')
            if 'PALETTE as COLORS' in text:
                used |= set(re.findall(r"COLORS\[\s*'([a-z_0-9]+)'\s*\]", text))
        self.assertTrue(used)
        self.assertLessEqual(used, set(themes.palette_of(themes.DEFAULT)))

    def test_interface_modules_read_the_palette_not_the_branding_dict(self):
        for path in PACKAGE.glob('*.py'):
            if path.name in ('branding.py', 'themes.py'):
                continue
            text = path.read_text(encoding='utf-8')
            self.assertNotRegex(text, r'^from \.branding import .*\bCOLORS\b', path.name)

    def test_names_are_translated_keys(self):
        for name, key in themes.NAME_KEYS.items():
            self.assertIn(key, STRINGS, name)
        for key in ('theme', 'theme_note', 'tip_theme'):
            self.assertIn(key, STRINGS)

    def test_collection_row_tints_read_in_every_preset(self):
        for name in themes.PRESETS:
            themes.select(name)
            tints = themes.status_tints()
            for tint, text in (('new_hints', 'gold_hover'), ('bad', 'error'), ('covered', 'success')):
                ratio = themes.contrast_ratio(themes.PALETTE[text], tints[tint])
                self.assertGreaterEqual(ratio, 4.5, (name, tint, round(ratio, 2)))
        themes.select(themes.DEFAULT)
        self.assertEqual(themes.status_tints(), {'new_hints': '#382e1d', 'bad': '#332724', 'covered': '#202b23'})

    def test_header_ink_reads_on_a_dark_shop_band(self):
        band = '#1a0b33'
        for name in themes.PRESETS:
            themes.select(name)
            ink = themes.ink_on(band)
            for key in ('text', 'muted', 'gold'):
                self.assertGreaterEqual(themes.contrast_ratio(ink[key], band), 4.5, (name, key))
        themes.select(themes.DEFAULT)
        self.assertEqual(themes.ink_on(themes.PALETTE['header']),
                         {key: branding.COLORS[key] for key in ('text', 'muted', 'gold')})
        themes.select('daylight')
        self.assertEqual(themes.ink_on(themes.PALETTE['header'])['text'], themes.PALETTE['text'])
        self.assertEqual(themes.ink_on(band)['text'], branding.COLORS['text'])


if __name__ == '__main__':
    unittest.main()
