"""The PlayStation's light guns: the reviewed table (psx_guns) and what reaches the game's header (psx_build)."""
import re
import tempfile
import unittest
from pathlib import Path

from retrorecomp import psx_guns


class GunTable(unittest.TestCase):
    def test_every_row_is_a_serial_with_known_devices_and_evidence(self):
        for serial, (port1, port2, evidence, title) in psx_guns.GUNS.items():
            with self.subTest(serial):
                self.assertRegex(serial, r'^[A-Z]{4}-\d{5}$')
                self.assertIn(port1, (psx_guns.GUNCON, psx_guns.JUSTIFIER))     # a gun game aims with port 1's gun
                self.assertIn(port2, psx_guns.NAMES)
                self.assertNotEqual(port2, psx_guns.JUSTIFIER)                  # a second Justifier plugs into the first one
                self.assertIn(evidence, ('tested', 'listed'))
                self.assertTrue(title)

    def test_a_disc_not_in_the_table_keeps_the_dualshock(self):
        self.assertEqual(psx_guns.devices(None), (psx_guns.PAD, psx_guns.PAD))
        self.assertEqual(psx_guns.devices('SLUS-99999'), (psx_guns.PAD, psx_guns.PAD))
        self.assertIsNone(psx_guns.describe('SLUS-99999'))

    def test_the_serial_is_read_whatever_its_case(self):
        serial = next(iter(psx_guns.GUNS))
        self.assertEqual(psx_guns.devices(serial.lower()), psx_guns.devices(serial))

    def test_the_tested_row_says_so(self):
        self.assertEqual(psx_guns.describe('SLUS-00503')['evidence'], 'tested')
        self.assertEqual(psx_guns.devices('SLUS-00503'), (psx_guns.JUSTIFIER, psx_guns.PAD))

    def test_the_numbers_are_the_sessions(self):
        header = (Path(__file__).resolve().parents[1] / 'native' / 'psx_machine' / 'psx_session.h').read_text(encoding='utf-8')
        found = dict(re.findall(r'(RR_PSX_(?:PAD|GUNCON|JUSTIFIER)) = (\d)', header))
        self.assertEqual({k: int(v) for k, v in found.items()},
                         {'RR_PSX_PAD': psx_guns.PAD, 'RR_PSX_GUNCON': psx_guns.GUNCON, 'RR_PSX_JUSTIFIER': psx_guns.JUSTIFIER})


if __name__ == '__main__':
    unittest.main()
