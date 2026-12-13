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
                self.assertIn(port1, psx_guns.NAMES)
                self.assertIn(port2, psx_guns.NAMES)
                self.assertNotEqual((port1, port2), (psx_guns.PAD, psx_guns.PAD))  # a row holds a gun
                self.assertNotEqual(port2, psx_guns.JUSTIFIER)                  # a second Justifier plugs into the first one
                if port1 == psx_guns.PAD:                                       # a gun in port 2 beside the pad offers the pad
                    self.assertEqual(psx_guns.choice(serial), psx_guns.GUN_FIRST)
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

    def test_the_other_editions_of_a_game_get_its_devices(self):
        families = {'Maximum Force': ('SLUS-00503', 'SLES-01001'),
                    'Time Crisis': ('SLUS-00405', 'SCES-00657', 'SLPS-00666', 'SLPS-91087', 'SLPS-00635'),
                    'Point Blank': ('SLUS-00481', 'SCES-00886', 'SLPS-00930', 'SLPS-91147', 'SLPS-00929'),
                    'Point Blank 2': ('SLUS-00796', 'SCES-02180', 'SCPS-45299', 'SLPS-01500', 'SLPS-91195'),
                    'Point Blank 3': ('SLUS-01354', 'SCES-03383', 'SLPS-03100'),
                    'Crypt Killer': ('SLUS-00335', 'SLES-00292', 'SLPM-86021'),
                    'Die Hard Trilogy': ('SLUS-00119', 'SLES-00445', 'SLPS-00585'),
                    'Area 51': ('SLUS-00164', 'SLES-00578', 'SLES-03783', 'SLPS-00726', 'SLPS-00725'),
                    'Horned Owl': ('SCUS-94408', 'SCPS-10016', 'SCPS-10017'),
                    'Resident Evil Survivor': ('SLES-02732', 'SLES-02744', 'SLPS-02553', 'SLPM-86749')}
        for name, serials in families.items():
            with self.subTest(name):
                self.assertEqual(len({psx_guns.devices(s) for s in serials}), 1)
                self.assertNotEqual(psx_guns.devices(serials[0]), (psx_guns.PAD, psx_guns.PAD))
                self.assertTrue(all(psx_guns.GUNS[s][2] == 'listed' for s in serials[1:]))
        self.assertEqual(psx_guns.devices('SCES-00886'), (psx_guns.GUNCON, psx_guns.GUNCON))

    def test_a_game_without_its_gun_or_whose_source_is_unclear_keeps_the_pad(self):
        self.assertEqual(psx_guns.devices('SLUS-01087'), (psx_guns.PAD, psx_guns.PAD))   # Resident Evil Survivor (USA): the gun was taken out
        self.assertEqual(psx_guns.devices('SLPS-02474'), (psx_guns.PAD, psx_guns.PAD))   # its source contradicts itself
        for serial in ('SLUS-01015', 'SLES-02746', 'SLES-02747', 'SLES-02748', 'SLES-02749'):   # Die Hard Trilogy 2: the gun in port 2
            self.assertEqual(psx_guns.devices(serial), (psx_guns.PAD, psx_guns.GUNCON))
            self.assertEqual((psx_guns.gun_port(serial), psx_guns.choice(serial)), (2, psx_guns.GUN_FIRST))
        self.assertEqual(psx_guns.choice('SLUS-00119'), psx_guns.PAD_FIRST)                      # Die Hard Trilogy: tested, mixed

    def test_a_game_the_gun_serves_in_part_offers_the_pad(self):
        self.assertTrue(psx_guns.CHOICE)
        for serial, first in psx_guns.CHOICE.items():
            with self.subTest(serial):
                self.assertIn(serial, psx_guns.GUNS)
                self.assertIn(first, (psx_guns.GUN_FIRST, psx_guns.PAD_FIRST))
                self.assertEqual(psx_guns.choice(serial.lower()), first)
                self.assertIn(psx_guns.PAD, psx_guns.GUNS[serial][:2])                  # one gun: the choice is its port's
        self.assertEqual(psx_guns.devices('SLUS-00381')[0], psx_guns.JUSTIFIER)
        self.assertEqual(psx_guns.describe('SLUS-00381')['gun_choice'], {'port': 1, 'options': ['Justifier', 'DualShock'],
                                                                          'default': 'DualShock', 'routes': 'the default device'})
        self.assertEqual(psx_guns.describe('SLUS-01015')['gun_choice']['port'], 2)
        self.assertEqual((psx_guns.choice('SLUS-00503'), psx_guns.choice(None), psx_guns.choice('SLUS-99999')), (0, 0, 0))
        self.assertNotIn('gun_choice', psx_guns.describe('SLUS-00503'))
        self.assertEqual((psx_guns.gun_port('SLUS-00503'), psx_guns.gun_port('SLUS-00481'), psx_guns.gun_port(None)), (1, 1, 0))

    def test_a_gun_game_asks_for_the_shooting_tag_and_only_a_gun_game(self):
        from unittest import mock
        from retrorecomp import artwork, hostkit, notices, psx_build
        seen = []

        def icon(*args, tags=(), **kwargs):
            seen.append(tuple(tags))
            raise KeyboardInterrupt                         # the tag is known: nothing after it is built
        for guns, wanted, expected in (((psx_guns.GUNCON, psx_guns.PAD), True, ('shooting',)),
                                       ((psx_guns.JUSTIFIER, psx_guns.PAD), True, ('shooting',)),
                                       ((psx_guns.GUNCON, psx_guns.PAD), False, ()), ((psx_guns.PAD, psx_guns.PAD), True, ())):
            with tempfile.TemporaryDirectory() as folder, mock.patch.object(artwork, 'prepare_icon', icon), \
                    mock.patch.object(hostkit, 'stage'), mock.patch.object(notices, 'notice_text', return_value='notices'), \
                    self.assertRaises(KeyboardInterrupt):
                psx_build.prepare_game(Path(folder), Path(folder), title='Game', game_sha256='0' * 64, video_mode='ntsc', guns=guns,
                                       presentation={'rom_path': Path(folder) / 'g.bin', 'icon_tags': wanted})
            self.assertEqual(seen.pop(), expected)

    def test_the_numbers_are_the_sessions(self):
        header = (Path(__file__).resolve().parents[1] / 'native' / 'psx_machine' / 'psx_session.h').read_text(encoding='utf-8')
        found = dict(re.findall(r'(RR_PSX_(?:PAD|GUNCON|JUSTIFIER)) = (\d)', header))
        self.assertEqual({k: int(v) for k, v in found.items()},
                         {'RR_PSX_PAD': psx_guns.PAD, 'RR_PSX_GUNCON': psx_guns.GUNCON, 'RR_PSX_JUSTIFIER': psx_guns.JUSTIFIER})


class GraphicsCard(unittest.TestCase):
    """Arthur's Maximum Force, 13 December 2026: with the graphics card's renderer Beetle hands its guns no line (« pixels is always NULL
    outside the SW renderer »), so no shot counted. The line comes from the software copy of VRAM, which the session keeps current."""

    def test_a_gun_reads_its_line_with_a_hardware_renderer(self):
        from retrorecomp import psx_beetle
        line = [new for name, old, new in psx_beetle.REPLACEMENTS if name == 'mednafen/psx/gpu.c' and 'rr_gun_line' in new]
        self.assertEqual(len(line), 1)
        self.assertIn('!dest && GPU.upscale_shift <= 3', line[0])      # the card, and a 480-line picture drawn whole by the CPU
        self.assertIn('FrontIO_LineNeedsPixels(PSX_FIO, GPU.scanline == 0)', line[0])      # a game without a gun scans nothing more
        self.assertIn('GPU.vram', line[0])
        session = (psx_beetle.OWN / 'psx_session.c').read_text(encoding='utf-8')
        self.assertIn('set_option(s, "beetle_psx_renderer_software_fb", "enabled");', session)


if __name__ == '__main__':
    unittest.main()
