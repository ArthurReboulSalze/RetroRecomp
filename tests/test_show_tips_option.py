"""Options › « Tips » (preference `show_tips`, Arthur, 18 December 2026): the card of tips at the foot of the main window's left
panel. On by default, so nothing changes for anyone; the window's side is in gui/src/view.rs and gui/src/local.rs."""
import unittest
from unittest.mock import patch

from retrorecomp import core_budget
from retrorecomp.gui_common import INTERFACE_PREFERENCES
from retrorecomp.i18n import tr
from retrorecomp.languages import LANGUAGES
from retrorecomp.ui_bridge_options import COMMON_FLAGS
from tests.bridge_host import bridge


class ShowTipsOption(unittest.TestCase):
    def test_on_by_default_and_the_windows_alone(self):
        self.assertIs(dict(COMMON_FLAGS)['show_tips'], True)
        self.assertIn('show_tips', INTERFACE_PREFERENCES)

    def test_the_options_save_keeps_the_players_choice(self):
        written = []

        def update(change):
            written.append(change({}))
            return written[-1]
        values = {'passes': '3', 'frames': '3600', 'jobs': '0'}
        with patch.object(core_budget, 'max_conversions', return_value=8), \
                patch('retrorecomp.ui_bridge_options.read_preferences', return_value={}), \
                patch('retrorecomp.ui_bridge_options.update_preferences', side_effect=update), \
                patch('retrorecomp.cover_settings.save_settings'):
            for chosen in (False, True):
                bridge().op_save_options({**values, 'show_tips': chosen})
                self.assertIs(written[-1]['show_tips'], chosen)

    def test_a_short_label_and_its_hint_in_the_eight_languages(self):
        for code in LANGUAGES:
            self.assertLessEqual(len(tr('show_tips', code)), 30, code)
            self.assertTrue(tr('tip_show_tips', code), code)


if __name__ == '__main__':
    unittest.main()
