"""retrorecomp/device_settings.py: a wheel set up on one console is copied to the consoles whose settings file lacks it, when a game starts."""
import os
import tempfile
import unittest
from pathlib import Path

from retrorecomp import device_settings
from retrorecomp.device_settings import device_sections, share_devices

WHEEL = 'Wheel.030000006d0400004fc2000000000000'


class DeviceSettingsTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / 'Games'

    def console(self, name, text=None, encoding='utf-8', age=0):
        base = self.root / name / 'datas' / 'Retro-Recomp.ini'
        base.parent.mkdir(parents=True)
        if text is not None:
            base.write_bytes(text.encode(encoding))
            os.utime(base, (1_700_000_000 - age, 1_700_000_000 - age))
        return self.root / name / 'Game.exe', base

    def test_the_missing_sections_are_copied_and_nothing_else(self):
        self.console('Mega Drive', f'[{WHEEL}]\r\nsteer=g 0 0 32767\r\non=1\r\n[LightGun]\r\nborder=2\r\n[MegaDrive.Wheel]\r\nbrake=B\r\n[Mice]\r\na=1\r\n')
        game, base = self.console('Super Nintendo', '[Interface]\r\nlanguage=fr\r\n[SNES.Options]\r\naudio_volume=80\r\n')
        self.assertEqual(share_devices(game), ['LightGun', WHEEL])
        self.assertEqual(device_sections(base), {WHEEL: {'steer': 'g 0 0 32767', 'on': '1'}, 'LightGun': {'border': '2'}})
        text = device_settings._decode(base.read_bytes())[0]
        self.assertIn('language', text)
        self.assertIn('audio_volume', text)
        self.assertNotIn('brake', text)            # a game's buttons stay that console's
        self.assertNotIn('Mice', text)
        self.assertEqual(share_devices(game), [])   # once

    def test_a_console_keeps_its_own_and_the_latest_file_wins(self):
        self.console('Mega Drive', f'[{WHEEL}]\non=1\nsensitivity=70\n[Wheel.b]\non=1\nsensitivity=1\n', age=100)
        self.console('Neo Geo', '[Wheel.b]\non=1\nsensitivity=2\n', encoding='utf-16', age=10)
        game, base = self.console('NES', f'[{WHEEL.upper()}]\non=1\nsensitivity=120\n')
        self.assertEqual(share_devices(game), ['Wheel.b'])
        found = {name.lower(): values for name, values in device_sections(base).items()}
        self.assertEqual(found[WHEEL.lower()]['sensitivity'], '120')
        self.assertEqual(found['wheel.b']['sensitivity'], '2')

    def test_no_base_file_a_damaged_one_and_no_folder_are_left_alone(self):
        self.console('Mega Drive', f'[{WHEEL}]\non=1\n')
        game, base = self.console('Master System')
        self.assertEqual(share_devices(game), [])
        self.assertFalse(base.exists())             # its former file is still read
        self.console('Broken', 'no section here\n\x00')
        game, base = self.console('NES', '[Interface]\nlanguage=fr\n')
        self.assertEqual(share_devices(game), [WHEEL])
        self.assertEqual(share_devices(self.root / 'nowhere' / 'Game.exe'), [])


if __name__ == '__main__':
    unittest.main()
