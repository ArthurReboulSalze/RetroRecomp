"""Options › « Corners » (Arthur, 17 December 2026): how round the window's shapes are, 0 (square) to 100 (pills), in place of
the « Rounded corners » box; a save of before it gives its box's answer, and a save writes the box beside it for a converter of
before. The log's times (Zungaru, 17 December 2026): on unless turned off."""
import unittest
from unittest.mock import patch

from retrorecomp import core_budget
from retrorecomp.gui_common import CORNERS_USUAL, INTERFACE_PREFERENCES, corner_strength
from tests.bridge_host import bridge


class CornerStrength(unittest.TestCase):
    def test_a_save_of_before_gives_its_box_and_a_value_is_kept_in_its_bounds(self):
        self.assertEqual(corner_strength({}), 0)
        self.assertEqual(corner_strength({'rounded_corners': False}), 0)
        self.assertEqual(corner_strength({'rounded_corners': True}), CORNERS_USUAL)
        self.assertEqual(corner_strength({'rounded_corners': False, 'corner_strength': 80}), 80)
        self.assertEqual(corner_strength({'corner_strength': 250}), 100)
        self.assertEqual(corner_strength({'corner_strength': True}), 0, 'a flag is no strength')
        self.assertIn('corner_strength', INTERFACE_PREFERENCES)
        self.assertIn('log_timestamps', INTERFACE_PREFERENCES)

    def test_the_options_save_writes_the_strength_and_the_box_beside_it(self):
        written = []

        def update(change):
            written.append(change({}))
            return written[-1]
        host = bridge()
        values = {'passes': '3', 'frames': '3600', 'jobs': '0'}
        with patch.object(core_budget, 'max_conversions', return_value=8), \
                patch('retrorecomp.ui_bridge_options.read_preferences', return_value={}), \
                patch('retrorecomp.ui_bridge_options.update_preferences', side_effect=update), \
                patch('retrorecomp.cover_settings.save_settings'):
            host.op_save_options({**values, 'corner_strength': '60'})
            self.assertEqual((written[-1]['corner_strength'], written[-1]['rounded_corners']), (60, True))
            host.op_save_options({**values, 'corner_strength': '0', 'log_timestamps': False})
            self.assertEqual((written[-1]['corner_strength'], written[-1]['rounded_corners']), (0, False))
            self.assertIs(written[-1]['log_timestamps'], False)
            with self.assertRaises(ValueError):
                host.op_save_options({**values, 'corner_strength': '101'})


if __name__ == '__main__':
    unittest.main()
