"""Every list of machines the converter's window shows is by family (home consoles, handhelds, arcade, computers, adventure:
Arthur, 15 December 2026), then alphabetical by the name it shows, in the interface's language (Arthur, 7 December 2026): the header's console menu (« Automatic » first), the Options window's machine pages (U9),
Compiled Games' console filter, the memory view and the front-end's strip. Built from the registry, so a new machine lands
in its place; never a hand-kept order."""
import unittest
from types import SimpleNamespace

from retrorecomp import front_end
from retrorecomp.console_menu import FAMILIES, alphabetical, console_names, family, label_key, maker, menu_label, natural_key
from retrorecomp.gui_common import PROFILES
from retrorecomp.i18n import tr
from retrorecomp.languages import LANGUAGES



def in_order(names):
    from retrorecomp.systems.registry import _REGISTERED
    rank = {menu_label(profile): (FAMILIES.index(family(profile)), natural_key(maker(profile))) for profile in _REGISTERED}
    return list(names) == sorted(names, key=lambda name: (*rank.get(name, (0, ())), natural_key(name)))


class ConsoleOrder(unittest.TestCase):
    def test_the_key_sets_accents_and_case_aside(self):
        self.assertEqual(sorted(['Zeta', 'Éta', 'alpha', 'Euro'], key=label_key), ['alpha', 'Éta', 'Euro', 'Zeta'])
        self.assertEqual([p.id for p in alphabetical([SimpleNamespace(id='b', name='b'), SimpleNamespace(id='a', name='A')],
                                                     lambda p: p.name)], ['a', 'b'])
        # the families first: an arcade board after every console, a computer after every arcade board
        machines = [SimpleNamespace(id='amiga', name='Amiga'), SimpleNamespace(id='cps1', name='CPS-1'), SimpleNamespace(id='nes', name='NES'),
                    SimpleNamespace(id='gb', name='Game Boy')]
        self.assertEqual([p.id for p in alphabetical(machines, lambda p: p.name)], ['nes', 'gb', 'cps1', 'amiga'])

    def test_every_registered_machine_has_a_family(self):
        from retrorecomp.console_menu import FAMILY
        from retrorecomp.systems.registry import _REGISTERED
        self.assertEqual([p.id for p in _REGISTERED if p.id not in FAMILY], [])
        self.assertLessEqual(set(FAMILY.values()), set(FAMILIES))

    def test_every_registered_machine_has_a_maker_and_a_name_of_its_own(self):
        # Arthur, 16 December 2026: the lists show the machine without its maker, under its maker's sub-heading
        from retrorecomp.console_menu import MAKER
        from retrorecomp.systems.registry import _REGISTERED
        self.assertEqual([p.id for p in _REGISTERED if p.id not in MAKER], [])
        labels = [menu_label(p) for p in _REGISTERED]
        self.assertEqual(len(labels), len(set(labels)), 'a list finds its machine back by its name')
        # numbers by value (Arthur, 16 December 2026): the Amiga 500 before the 1200, System 16 before System 24
        self.assertEqual(sorted(['Amiga 1200', 'amiga 500', 'System 24', 'System 16'], key=natural_key),
                         ['amiga 500', 'Amiga 1200', 'System 16', 'System 24'])
        self.assertEqual([p.id for p in alphabetical([SimpleNamespace(id=i, name=i) for i in ('a1200', 'amiga')])], ['amiga', 'a1200'])
        # a label that is a word is translated (« Cartes 68000 »), a name is not; the Neo Geo's tooltip
        from retrorecomp.console_menu import machine_tip
        konami, ng = SimpleNamespace(id='konami', name='Konami 68000'), SimpleNamespace(id='ng', name='Neo Geo')
        self.assertEqual((menu_label(konami, 'fr'), menu_label(konami, 'de'), menu_label(konami)), ('Cartes 68000', '68000-Platinen', '68000 boards'))
        self.assertEqual((menu_label(ng, 'fr'), machine_tip(ng, 'fr'), machine_tip(konami, 'fr')), ('Neo Geo', 'MVS ou AES, au choix en jeu (F11)', ''))
        for language in LANGUAGES:
            labels = [menu_label(p, language) for p in _REGISTERED]
            self.assertEqual(len(labels), len(set(labels)), language)
        machines = [SimpleNamespace(id=i, name=i) for i in ('ng', 'sys16', 'cps2', 'gx400', 'cps1', 'konami')]
        self.assertEqual([p.id for p in alphabetical(machines)], ['cps1', 'cps2', 'konami', 'gx400', 'sys16', 'ng'],
                         'Capcom, Konami, Sega, SNK')


    def test_no_window_list_walks_the_registry_order(self):
        # the sources that show a list of consoles take it through console_menu's order, never PROFILES as it is
        from pathlib import Path
        root = Path(__file__).resolve().parents[1] / 'retrorecomp'
        # the window's lists come from the bridge (ui_bridge*.py), which orders them with console_menu
        for path in sorted(root.glob('ui_bridge*.py')):
            for shown in ('p.name for p in PROFILES', 'menu_label(profile) for profile in PROFILES', 'PROFILES[system]'):
                self.assertNotIn(shown, path.read_text(encoding='utf-8'), path.name)
        self.assertIn('alphabetical(', (root / 'ui_bridge.py').read_text(encoding='utf-8'))

    def test_every_list_shows_the_same_labels_in_the_same_order(self):
        # one key everywhere (review of 7 December 2026): the header menu (the window prepends « Automatic » to the bridge's list)
        from tests.test_ui_bridge import Conversation
        window = Conversation()
        self.addCleanup(window.close)
        header = [system['label'] for system in window.ask('hello')['systems']]
        self.assertTrue(in_order(header), header)
        self.assertEqual(set(header), {menu_label(p) for p in PROFILES})
        self.assertEqual(console_names(PROFILES), header)
        games = [SimpleNamespace(system=p.id, status='created', title='x', identity=p.id) for p in PROFILES]
        strip = [menu_label(profile) for profile, _ in front_end.shelves(games, PROFILES)]
        self.assertEqual(strip, header)
        from retrorecomp.firmware_search import path_options
        for _, _, machines in path_options():
            self.assertTrue(in_order(machines), machines)
            self.assertTrue(set(machines) <= set(header), machines)

if __name__ == '__main__':
    unittest.main()
