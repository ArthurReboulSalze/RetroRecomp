"""Options › « Internet warning » (preference `internet_warning`, Arthur, 7 December 2026): the Multiplayer window's three
warnings before Internet. On by default, so a new player sees them; off, choosing Internet goes straight on. The real
window, never shown, with preferences read from a dict and never written (the window side: test_multiplayer_view)."""

import unittest
from retrorecomp.i18n import STRINGS
from retrorecomp.languages import LANGUAGES


class InternetWarningOptionTests(unittest.TestCase):
    def test_short_label_in_the_eight_languages(self):
        from retrorecomp.i18n import tr
        for code in LANGUAGES:
            self.assertLessEqual(len(tr('internet_warning', code)), 30, code)
            self.assertTrue(tr('tip_internet_warning', code), code)
        self.assertIn('internet_warning', STRINGS)


if __name__ == '__main__':
    unittest.main()
