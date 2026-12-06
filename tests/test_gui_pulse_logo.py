"""The converter's busy circle and the welcome logo, on a hidden Tk window: the small spinning circle (gui_spinner, which replaced
the yellow bar on 6 December 2026) starts once, keeps the batch's size for the indicator and stops cleanly, and the log and
the logo use a true fixed-width family so the rows line up on Windows and Linux."""
import tkinter as tk
import tkinter.font as tkfont
import unittest

from retrorecomp.gui_common import mono_family
from retrorecomp.ui_fonts import MONO_FAMILY, MONO_FILE
from retrorecomp.paths import ASSETS
from retrorecomp.gui_conversion import ConversionMixin
from retrorecomp.gui_spinner import Spinner
from retrorecomp.gui_welcome import WELCOME_LOGO
from tools.gui_patching import keep_windows_invisible
keep_windows_invisible()      # this module maps real windows: transparent, Arthur works at this PC


class Holder(ConversionMixin):
    updates = 0

    def update_queue_pill(self):
        self.updates += 1


class PulseAndLogoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.root = tk.Tk()
        except tk.TclError as exc:
            raise unittest.SkipTest(f'no Tk display: {exc}')
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def holder(self):
        holder = Holder()
        holder.progress = Spinner(self.root)
        return holder

    def test_the_circle_turns_from_the_first_call_and_a_second_call_leaves_it_alone(self):
        holder = self.holder()
        holder.progress_pulse(maximum=1)
        self.assertTrue(holder.progress.running)
        job = holder.progress._job
        holder.progress_pulse(maximum=5)              # a circle already turning is not restarted
        self.assertIs(holder.progress._job, job)
        holder.progress_total_set(7)
        self.assertEqual(holder.progress_total, 7)
        holder.progress_count(2)                        # a game finished: the indicator follows, the circle keeps turning
        self.assertTrue(holder.progress.running)
        self.assertEqual(holder.updates, 1)

    def test_the_circle_draws_an_arc_while_it_turns_and_stops_cleanly(self):
        holder = self.holder()
        holder.progress_pulse(maximum=3)
        self.root.update()
        self.assertTrue(holder.progress.find_withtag('spinner'))
        holder.progress_rest()
        self.assertFalse(holder.progress.running)
        self.assertFalse(holder.progress.find_withtag('spinner'))        # blank, its room kept
        self.assertEqual(holder.progress.winfo_reqwidth(), holder.progress.size)

    def test_the_log_font_is_fixed_and_the_logo_rows_have_one_width(self):
        family = mono_family(self.root)
        font = tkfont.Font(root=self.root, family=family, size=9)
        self.assertTrue(font.metrics('fixed'), family)
        self.assertEqual(font.measure('i'), font.measure('W'))
        widths = {font.measure(row) for row in WELCOME_LOGO}
        self.assertEqual(len(widths), 1, widths)
        self.assertTrue(all(ord(char) < 128 for row in WELCOME_LOGO for char in row))

    def test_the_bundled_mono_font_is_registered_fixed_and_chosen(self):
        self.assertEqual(mono_family(self.root), MONO_FAMILY)
        self.assertIn(MONO_FAMILY, tkfont.families(self.root))
        font = tkfont.Font(root=self.root, family=MONO_FAMILY, size=9)
        self.assertTrue(font.metrics('fixed'))
        self.assertEqual(font.actual('family'), MONO_FAMILY)
        self.assertEqual(len({font.measure(char) for char in 'iW@ .#|_/'}), 1)
        self.assertEqual(len({font.measure(row) for row in WELCOME_LOGO}), 1)

    def test_the_mono_file_has_one_advance_in_every_glyph_and_in_hhea(self):
        # Tk 8.6 on Linux (Xft) sizes the cells of a fixed-pitch face by hhea.advanceWidthMax: two unmapped glyphs at twice the advance
        # made every letter twice as wide on Debian (Windows and Tk 9 ignore it). Read straight from the file, so it fails on any platform.
        import struct
        data = (ASSETS / 'assets' / MONO_FILE).read_bytes()
        count = struct.unpack('>H', data[4:6])[0]
        tables = {data[12 + 16 * i:16 + 16 * i][:4]: struct.unpack('>II', data[20 + 16 * i:28 + 16 * i]) for i in range(count)}
        hhea = data[tables[b'hhea'][0]:][:36]
        advance_max, metrics = struct.unpack('>H', hhea[10:12])[0], struct.unpack('>H', hhea[34:36])[0]
        offset = tables[b'hmtx'][0]
        advances = {struct.unpack('>H', data[offset + 4 * i:offset + 4 * i + 2])[0] for i in range(metrics)}
        self.assertEqual(advances, {advance_max}, (advances, advance_max))

    def test_the_mono_cell_is_about_half_an_em_not_a_double_one(self):
        # What Tk really draws on this platform: the advance of 'M' is near 0.54 em (the file's 540/1000), equal to 'i', and it is our face.
        font = tkfont.Font(root=self.root, family=MONO_FAMILY, size=-100)
        self.assertEqual(font.actual('family'), MONO_FAMILY)
        self.assertEqual(font.measure('M'), font.measure('i'))
        self.assertLess(abs(font.measure('M') - 54), 6, font.measure('M'))

    def test_the_mono_font_ships_with_its_licence(self):
        from tools.prepare_publication import PUBLIC_FILES
        self.assertIn(f'assets/{MONO_FILE}', PUBLIC_FILES)
        self.assertIn('licenses/ShareTechMono.md', PUBLIC_FILES)
        self.assertTrue((ASSETS / 'assets' / MONO_FILE).is_file() and (ASSETS / 'licenses/ShareTechMono.md').is_file())
        self.assertIn('licenses/ShareTechMono.md', (ASSETS / 'THIRD_PARTY_NOTICES.md').read_text(encoding='utf-8'))
        self.assertIn('SIL OPEN FONT LICENSE', (ASSETS / 'licenses/ShareTechMono.md').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
