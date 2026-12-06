"""special_controls: the special controls a converted game reads (Arthur's P1 and U15 of 6 December 2026). No ROM: reports
are written here and the catalogues are the repository's."""
import importlib
import json
import unittest

from retrorecomp import special_controls as sc
from retrorecomp.i18n import STRINGS
from retrorecomp.paths import ASSETS
from retrorecomp.systems import ALL_PROFILES


def arcade(system, name):
    return {'system': {'id': system, 'name': system}, 'rom': {'set': name}}


class SpecialControlsTests(unittest.TestCase):
    def test_every_arcade_loop_machine_is_in_one_table(self):
        loop = {p.id for p in ALL_PROFILES if p.report_shape and p.report_shape.writer == 'arcade_conversion'}
        self.assertEqual(loop, set(sc.ARCADE_BOARDS) | sc.NO_ANALOGUE)
        for system, module in sc.ARCADE_BOARDS.items():
            self.assertEqual(importlib.import_module(module).MACHINE.system, system)

    def test_a_machine_without_analogue_rows_really_has_none(self):
        for system in sc.NO_ANALOGUE:
            profile = next(p for p in ALL_PROFILES if p.id == system)
            games = json.loads((ASSETS / profile.catalogues.local_catalogue).read_text(encoding='utf-8'))['games']
            self.assertFalse([g['set'] for g in games if g.get('analogue')], system)

    def test_cabinets_read_their_boards_controls(self):
        self.assertEqual(sc.of_report(arcade('yboard', 'pdrift')), ('wheel', 'pedals'))
        self.assertEqual(sc.of_report(arcade('xboard', 'aburner2')), ('flight_stick', 'throttle'))
        self.assertEqual(sc.of_report(arcade('sys16', 'mjleague')), ('trackball', 'swing'))
        # A flight cabinet's throttle is a spring since spec/sys24-13, as the bats are: the catalogue's MAME name tells them apart.
        for system, name in (('xboard', 'aburner2'), ('xboard', 'thndrbld'), ('yboard', 'gforce2'), ('yboard', 'gloc'), ('yboard', 'strkfgtr')):
            self.assertEqual(sc.of_report(arcade(system, name)), ('flight_stick', 'throttle'), name)
        for name in ('mjleague', 'exctleag', 'suprleag'):
            self.assertIn('swing', sc.of_report(arcade('sys16', name)), name)
        self.assertEqual(sc.of_report(arcade('sys18', 'lghost')), ('gun',))
        # A clone follows its parent; City Bomber's board starts on its joystick (the « Device Type » switch).
        self.assertEqual(sc.of_report(arcade('gx400', 'citybomb')), ())

    def test_reviewed_rows_name_what_the_player_holds(self):
        self.assertEqual(sc.of_report(arcade('gx400', 'konamigt')), ('wheel',))
        self.assertEqual(sc.of_report(arcade('gx400', 'rf2')), ('wheel',))          # a clone of Konami GT
        self.assertEqual(sc.of_report(arcade('sys24', 'hotrod')), ('wheel', 'pedals'))
        self.assertEqual(sc.of_report(arcade('sys24', 'sgmast')), ('swing',))
        # The Japanese golf sets have a dial of their own beside the swing (their own input rows in the catalogue).
        self.assertEqual(sc.of_report(arcade('sys24', 'sgmastj')), ('dial', 'swing'))
        for (system, name), changes in sc.REVIEWED.items():
            self.assertIn(system, sc.ARCADE_BOARDS)
            self.assertTrue(set(changes.values()) <= set(sc.KINDS))
            self.assertTrue(sc.of_set(system, name), (system, name))

    def test_other_arcade_machines_read_their_catalogue_names(self):
        self.assertEqual(sc.of_report(arcade('cps2', 'ecofghtr')), ('dial',))
        self.assertEqual(sc.of_report(arcade('cps2', 'pzloop2')), ('dial',))
        self.assertEqual(sc.of_report(arcade('cps2', 'ssf2')), ())
        self.assertEqual(sc.of_report(arcade('ng', 'mslug')), ())

    def test_guns_of_every_machine_come_from_the_report(self):
        self.assertEqual(sc.of_report({'system': 'nes', 'zapper': True}), ('gun',))
        self.assertTrue(sc.is_gun_game({'system': {'id': 'sms'}, 'peripheral': {'type': 'light_phaser'}}))
        self.assertTrue(sc.is_gun_game({'system': {'id': 'psx'}, 'light_guns': {'port1': 'GunCon', 'port2': 'DualShock'}}))
        self.assertTrue(sc.is_gun_game({'system': {'id': 'md'}, 'peripheral': {'pad': 'three_button', 'gun_device': 'menacer', 'device': 'menacer', 'guns': 1}}))
        self.assertFalse(sc.is_gun_game({'system': {'id': 'sms'}, 'peripheral': {'type': 'joypad'}}))

    def test_unreadable_reports_show_nothing(self):
        for report in (None, [], {}, {'system': 5}, arcade('xboard', 'no such set'), arcade('nothing', 'x'), {'rom': {'set': 3}},
                       {'system': {'id': []}, 'rom': {'set': 'x'}}, {'system': {'id': {}}, 'rom': {'set': 'sf2'}},
                       {'peripheral': {'type': []}}, {'peripheral': {'device': {}}}, {'light_guns': {'port1': []}}):
            self.assertEqual(sc.of_report(report), ())

    def test_every_kind_has_a_label(self):
        for kind in sc.KINDS:
            self.assertIn(sc.label_key(kind), STRINGS)
        self.assertIn('special_controls', STRINGS)
        self.assertIn('special_category_gun', STRINGS)
        self.assertTrue(set(sc.ANALOG_KINDS.values()) | set(sc.INPUT_KINDS.values()) <= set(sc.KINDS))


if __name__ == '__main__':
    unittest.main()
