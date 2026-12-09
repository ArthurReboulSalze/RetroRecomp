"""Every list of consoles the converter's window shows is alphabetical by the name it shows, in the interface's language
(Arthur, 7 December 2026): the header's console menu (« Automatic » first), the Options window's machine pages (U9),
Compiled Games' console filter, the memory view and the front-end's strip. Built from the registry, so a new machine lands
in its place; never a hand-kept order."""
import unittest
from types import SimpleNamespace

from retrorecomp import front_end
from retrorecomp.console_menu import alphabetical, console_names, label_key, menu_label
from retrorecomp.gui_common import PROFILES
from retrorecomp.i18n import tr
from retrorecomp.languages import LANGUAGES


def in_order(names):
    return list(names) == sorted(names, key=label_key)


class ConsoleOrder(unittest.TestCase):
    def test_the_key_sets_accents_and_case_aside(self):
        self.assertEqual(sorted(['Zeta', 'Éta', 'alpha', 'Euro'], key=label_key), ['alpha', 'Éta', 'Euro', 'Zeta'])
        self.assertEqual([p.id for p in alphabetical([SimpleNamespace(id='b', name='b'), SimpleNamespace(id='a', name='A')],
                                                     lambda p: p.name)], ['a', 'b'])


    def test_no_window_list_walks_the_registry_order(self):
        # the sources that show a list of consoles take it through console_menu's order, never PROFILES as it is
        from pathlib import Path
        root = Path(__file__).resolve().parents[1] / 'retrorecomp'
        # the window's lists come from the bridge (ui_bridge*.py), which orders them with console_menu
        for path in sorted(root.glob('ui_bridge*.py')):
            for shown in ('p.name for p in PROFILES', 'menu_label(profile) for profile in PROFILES', 'PROFILES[system]'):
                self.assertNotIn(shown, path.read_text(encoding='utf-8'), path.name)
        self.assertIn('alphabetical(', (root / 'ui_bridge.py').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
