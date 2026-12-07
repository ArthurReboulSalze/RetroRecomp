"""Options › « Internet warning » (preference `internet_warning`, Arthur, 7 December 2026): the Multiplayer window's three
warnings before Internet. On by default, so a new player sees them; off, choosing Internet goes straight on. The real
window, never shown, with preferences read from a dict and never written (the window side: test_multiplayer_view)."""
import unittest
from tkinter import ttk
from unittest.mock import patch

from retrorecomp.gui_common import INTERFACE_PREFERENCES
from retrorecomp.i18n import STRINGS
from retrorecomp.languages import LANGUAGES
from tests import test_compress_option as compress      # its window helpers, not its tests
from tools.gui_patching import patch_gui, keep_windows_invisible
keep_windows_invisible()      # this module maps real windows: transparent, Arthur works at this PC


class InternetWarningOptionTests(unittest.TestCase):
    open = compress.RealWindowTests.open
    close = staticmethod(compress.RealWindowTests.close)
    walk = staticmethod(compress.RealWindowTests.walk)

    def test_on_by_default_and_saved(self):
        self.assertIn('internet_warning', INTERFACE_PREFERENCES)
        _, window = self.open({})
        self.assertTrue(window.internet_warning.get())
        self.assertIs(window.preferences()['internet_warning'], True)

    def test_off_comes_back_and_only_false_turns_it_off(self):
        _, window = self.open({'internet_warning': False})
        self.assertFalse(window.internet_warning.get())
        self.assertIs(window.preferences()['internet_warning'], False)
        for junk in (None, 0, 'no', []):        # a damaged file never hides the warnings by accident
            _, window = self.open({'internet_warning': junk})
            self.assertTrue(window.internet_warning.get(), junk)

    def test_the_check_box_in_options_with_its_hint_and_no_note(self):
        root, window = self.open({})
        window.show_options()
        root.update_idletasks()
        boxes = [w for w in self.walk(window.options_panel) if isinstance(w, ttk.Checkbutton)
                 and w.cget('text') == window.tr('internet_warning')]
        self.assertEqual(len(boxes), 1)
        self.assertFalse([w for w in self.walk(window.options_panel) if hasattr(w, 'note_text')
                          and w.note_text() == window.tr('tip_internet_warning')])
        boxes[0].invoke()
        self.assertIs(window.preferences()['internet_warning'], False)
        with patch_gui('save_preferences') as saved:
            window.close_options()
        self.assertIs(saved.call_args.args[0]['internet_warning'], False)

    def test_short_label_in_the_eight_languages(self):
        from retrorecomp.i18n import tr
        for code in LANGUAGES:
            self.assertLessEqual(len(tr('internet_warning', code)), 30, code)
            self.assertTrue(tr('tip_internet_warning', code), code)
        self.assertIn('internet_warning', STRINGS)


if __name__ == '__main__':
    unittest.main()
