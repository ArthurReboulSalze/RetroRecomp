"""Context menus: one helper for every menu of the window, which keeps the menu's grab on X11 (Linux) so that a click
elsewhere closes it (Arthur, 13 Nov 2026: on a Linux laptop the menu stayed open), and releases it elsewhere."""
from pathlib import Path
import re
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]


def fake_menu(windowing):
    menu = mock.Mock()
    menu.tk.call.return_value = windowing
    return menu


class PopupMenuTests(unittest.TestCase):


    def test_no_module_posts_a_menu_by_itself(self):
        # A new menu goes through dialogs.popup_menu, never a copy of the tk_popup / grab_release pair.
        offenders = [path.name for path in (ROOT / 'retrorecomp').glob('*.py')
                     if path.name != 'dialogs.py' and re.search(r'\.tk_popup\(', path.read_text(encoding='utf-8'))]
        self.assertEqual(offenders, [])


if __name__ == '__main__':
    unittest.main()
