"""Every list of consoles the converter's window shows is alphabetical by the name it shows, in the interface's language
(Arthur, 7 December 2026): the header's console menu (« Automatic » first), the Options window's machine pages (U9),
Compiled Games' console filter, the memory view and the front-end's strip. Built from the registry, so a new machine lands
in its place; never a hand-kept order."""
import unittest
from types import SimpleNamespace

from retrorecomp import front_end
from retrorecomp.console_menu import alphabetical, console_names, label_key, menu_label
from retrorecomp.gui_common import PROFILES
from retrorecomp.gui_options import OptionsMixin
from retrorecomp.gui_queue import QueueMixin
from retrorecomp.i18n import tr
from retrorecomp.languages import LANGUAGES


def in_order(names):
    return list(names) == sorted(names, key=label_key)


class ConsoleOrder(unittest.TestCase):
    def test_the_key_sets_accents_and_case_aside(self):
        self.assertEqual(sorted(['Zeta', 'Éta', 'alpha', 'Euro'], key=label_key), ['alpha', 'Éta', 'Euro', 'Zeta'])
        self.assertEqual([p.id for p in alphabetical([SimpleNamespace(id='b', name='b'), SimpleNamespace(id='a', name='A')],
                                                     lambda p: p.name)], ['a', 'b'])

    def test_the_header_menu_is_automatic_then_alphabetical_in_every_language(self):
        for code in LANGUAGES:
            window = SimpleNamespace(tr=lambda key, code=code: tr(key, code))
            choices = QueueMixin.system_choices(window)
            self.assertEqual(choices[0], tr('automatic', code), code)
            self.assertTrue(in_order(choices[1:]), (code, choices))
            self.assertEqual(len(choices) - 1, len(PROFILES))
            self.assertEqual(set(choices[1:]), {menu_label(p) for p in PROFILES})

    def test_the_options_pages_follow_their_translated_titles(self):
        for code in LANGUAGES:
            window = SimpleNamespace(tr=lambda key, code=code: tr(key, code))
            titles = [tr(p.options_tab, code) for p in OptionsMixin.options_console_order(window)]
            self.assertTrue(in_order(titles), (code, titles))
            self.assertEqual(len(titles), len(PROFILES))

    def test_every_list_shows_the_same_labels_in_the_same_order(self):
        # one key everywhere (review of 7 December 2026): the header menu's label, alphabetical
        header = list(QueueMixin.system_choices(SimpleNamespace(tr=lambda key: tr(key, 'en')))[1:])
        self.assertEqual(console_names(PROFILES), header)
        games = [SimpleNamespace(system=p.id, status='created', title='x', identity=p.id) for p in PROFILES]
        strip = [menu_label(profile) for profile, _ in front_end.shelves(games, PROFILES)]
        self.assertEqual(strip, header)
        from retrorecomp.firmware_search import path_options
        for _, _, machines in path_options():
            self.assertTrue(in_order(machines), machines)
            self.assertTrue(set(machines) <= set(header), machines)

    def test_the_compiled_games_filter_finds_the_machine_by_its_label_never_its_position(self):
        # the review's NO-GO: the filter read PROFILES[current() - 1], the registry's order, under an alphabetical list
        from unittest.mock import Mock
        from retrorecomp.compiled_games_view import CompiledGamesView
        for label in console_names(PROFILES):
            view = SimpleNamespace(consoles=Mock(get=Mock(return_value=label)))
            self.assertEqual(CompiledGamesView.console_filter(view), next(p.id for p in PROFILES if menu_label(p) == label), label)
        view = SimpleNamespace(consoles=Mock(get=Mock(return_value=tr('all_consoles', 'en'))))
        self.assertIsNone(CompiledGamesView.console_filter(view))

    def test_no_window_list_walks_the_registry_order(self):
        # the sources that show a list of consoles take it through console_menu's order, never PROFILES as it is
        from pathlib import Path
        root = Path(__file__).resolve().parents[1] / 'retrorecomp'
        for name, shown in (('compiled_games_view.py', 'p.name for p in PROFILES'), ('memory_view.py', 'p.name for p in PROFILES'),
                            ('gui_queue.py', 'menu_label(profile) for profile in PROFILES'),
                            ('compiled_games_view.py', 'PROFILES[system]'), ('compiled_games_view.py', 'consoles.current()-1')):
            self.assertNotIn(shown, (root / name).read_text(encoding='utf-8'), name)


if __name__ == '__main__':
    unittest.main()
