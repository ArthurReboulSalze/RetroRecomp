"""« Picture shape: Square pixels / TV » (docs/HOST_KIT.md D74): the checks of tools/hostkit_shape_selftest.py (when a C compiler and the pinned SDL2 are
available), and, with no compiler, which machines offer the row and that no gun is told of it. No ROM, no visible window, no sound device."""
import importlib.util
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / 'native' / 'hostkit'
spec = importlib.util.spec_from_file_location('hostkit_shape_selftest', ROOT / 'tools' / 'hostkit_shape_selftest.py')
selftest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(selftest)


class ShapeTests(unittest.TestCase):
    def test_what_is_drawn_is_what_the_gun_is_told_in_both_shapes(self):
        reason = selftest.ready()
        if reason:
            self.skipTest(reason)
        code, output = selftest.run_checks(ROOT / '.build/hostkit-shape-selftest')
        self.assertEqual(code, 0, output[-3000:])

    def test_the_consoles_that_offer_it(self):
        """The ones whose pixels were not square on a television and that show them so: the others have their shape already, or a screen of their own."""
        offered = {path.name: path.read_text(encoding='utf-8') for path in sorted((KIT / 'adapters').iterdir()) if '.tv_width' in path.read_text(encoding='utf-8')}
        self.assertEqual(set(offered), {'rrhk_nes.c', 'rrhk_snes.c', 'rrhk_md.c', 'rrhk_megacd.c', 'rrhk_sms.c'})      # the 32X is on the Mega Drive's
        regions = {'rrhk_nes.c': 'RR_NES_PAL != 0', 'rrhk_snes.c': 'RR16_FRAME_SECONDS > 1.0 / 55.0', 'rrhk_md.c': 'RR16_FRAME_SECONDS > 1.0 / 55.0',
                   'rrhk_megacd.c': 'RR_MEGACD_PAL != 0', 'rrhk_sms.c': 'SMS_CYC_PER_FRAME > 228 * 262'}
        for name, text in offered.items():
            self.assertIn(regions[name], re.search(r'static int tv_width\(void\) \{(.*)\}', text)[1], name)             # the game's own region
        sms = offered['rrhk_sms.c']
        self.assertEqual(sms.count('#ifndef RETRO_GAME_GEAR\nstatic int tv_width'), 1)                                # not the Game Gear
        self.assertEqual(sms.count('#ifndef RETRO_GAME_GEAR\n            .tv_width = tv_width,'), 1)

    def test_no_gun_and_no_machine_hears_of_it(self):
        """The pointer keeps display_width(); the shape is read where the picture is placed and where the row is."""
        self.assertNotRegex((KIT / 'shell/rrhk_pointer.c').read_text(encoding='utf-8'), r'tv_shape|tv_width|rrhk_shown_width')
        readers = {path.name for path in (KIT / 'shell').iterdir() if re.search(r'tv_shape', path.read_text(encoding='utf-8'))}
        self.assertEqual(readers, {'rrhk_video.c', 'rrhk_main.c', 'rrhk_input.c', 'rrhk_options.c', 'rrhk_events.c',
                                   'rrhk_shot.inc'})      # a screenshot drawn again keeps square pixels, whatever the row says


if __name__ == '__main__':
    unittest.main()
