"""Options › « Window style » (preference `window_style`, Arthur, 30 December 2026): « Retro », the window every player had, or
« Modern ». Never chosen, nothing changes for anyone. `bar_closed` is Modern's side bar, folded or opened by the player's own hand. The
window's side is in gui/src/theme.rs, local.rs and options_page.rs."""
from pathlib import Path
import unittest
from unittest.mock import patch

from retrorecomp import core_budget, first_start
from retrorecomp.gui_common import INTERFACE_PREFERENCES, RESTART_OPTIONS, WINDOW_STYLES, window_style
from retrorecomp.i18n import tr
from retrorecomp.languages import LANGUAGES
from retrorecomp.ui_bridge_setup import CHANGED, UNSET
from tests.bridge_host import bridge

GUI = Path(__file__).resolve().parents[1] / 'gui' / 'src'


class WindowStyle(unittest.TestCase):
    def test_what_is_not_a_style_is_the_one_every_player_had(self):
        self.assertEqual(window_style({}), 'classic')
        for damaged in ('x', '', 'Modern', True, False, None, 1, [], ['modern'], {'modern': True}):
            self.assertEqual(window_style({'window_style': damaged}), 'classic', repr(damaged))
        for style in WINDOW_STYLES:
            self.assertEqual(window_style({'window_style': style}), style)

    def test_it_is_the_windows_alone_and_needs_no_restart(self):
        for key in ('window_style', 'bar_closed'):
            self.assertIn(key, INTERFACE_PREFERENCES)
            self.assertNotIn(key, RESTART_OPTIONS)

    def test_the_window_has_the_same_names(self):
        rust = (GUI / 'theme.rs').read_text(encoding='utf-8')
        for name, variant in zip(WINDOW_STYLES, ('Classic', 'Modern')):
            self.assertIn(f'WindowStyle::{variant} => "{name}"', rust)

    def save(self, saved, pending=None, **values):
        """What a save of the Options page writes over `saved`."""
        written = []

        def update(change):
            written.append(change(dict(saved)))
            return written[-1]
        host = bridge(preferences_pending=dict(pending or {}))
        with patch.object(core_budget, 'max_conversions', return_value=8), \
                patch('retrorecomp.ui_bridge_options.read_preferences', return_value=dict(saved)), \
                patch('retrorecomp.ui_bridge_options.update_preferences', side_effect=update), \
                patch('retrorecomp.cover_settings.save_settings'):
            host.op_save_options({'passes': '3', 'frames': '3600', 'jobs': '0', **values})
        return written[-1]

    def test_the_options_save_keeps_the_choice_and_the_corners_of_the_other_style(self):
        self.assertEqual(self.save({}, window_style='modern')['window_style'], 'modern')
        self.assertEqual(self.save({'window_style': 'modern'}, window_style='classic')['window_style'], 'classic')
        self.assertEqual(self.save({'window_style': 'modern'}, window_style='x')['window_style'], 'classic')
        kept = self.save({'corner_strength': 60, 'rounded_corners': True}, window_style='modern', corner_strength='60')
        self.assertEqual((kept['corner_strength'], kept['rounded_corners']), (60, True), 'the page sends it though it shows no slider')

    def test_a_page_that_does_not_name_it_leaves_it(self):
        self.assertEqual(self.save({'window_style': 'modern', 'bar_closed': True})['window_style'], 'modern')
        self.assertIs(self.save({'window_style': 'modern', 'bar_closed': True})['bar_closed'], True)
        self.assertEqual(self.save({}, pending={'window_style': 'modern'})['window_style'], 'modern', 'one the file refused a moment ago')
        self.assertEqual(self.save({})['window_style'], 'classic')

    def test_the_first_starts_panels_put_it_back(self):
        self.assertIn('window_style', CHANGED)
        self.assertEqual(set(UNSET), set(CHANGED))
        self.assertEqual(window_style(UNSET), 'classic')
        self.assertEqual(first_start.NUMBER, 1, 'no player has seen the panels yet: 1.20.0 brings all five')

    def test_short_words_and_a_hint_in_the_eight_languages(self):
        for code in LANGUAGES:
            self.assertLessEqual(len(tr('window_style', code)), 24, code)
            self.assertLessEqual(len(tr('setup_style', code)), 12, code)
            for style in WINDOW_STYLES:
                self.assertLessEqual(len(tr(f'window_style_{style}', code)), 14, code)
            for key in ('tip_window_style', 'setup_style_title', 'setup_style_words'):
                self.assertTrue(tr(key, code), code)


if __name__ == '__main__':
    unittest.main()
