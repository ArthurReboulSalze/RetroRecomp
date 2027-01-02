"""What an LCD handheld gives the Android app beside its game (retrorecomp/gamewatch_phone.py). No game is run: a stand-in leaves the picture."""
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

from retrorecomp import gamewatch_phone
from retrorecomp.systems import ALL_PROFILES, get_profile


def bmp(rows, *, down=False):
    """Rows of (blue, green, red, alpha), premultiplied, as the player's BMP."""
    height, width = len(rows), len(rows[0])
    pixels = b''.join(bytes(pixel) for row in (rows if down else rows[::-1]) for pixel in row)
    return b'BM' + struct.pack('<IHHI', 54 + len(pixels), 0, 0, 54) + struct.pack('<IiiHHIIiiII', 40, width, -height if down else height, 1, 32, 0, len(pixels), 0, 0, 0, 0) + pixels


class ConsolePicture(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def make(self, shot, trouble=None):
        def run(command, cwd, env, **options):
            self.assertEqual(command[1:4], ['--headless', '--frames', '3'])
            self.assertEqual((env['SDL_VIDEODRIVER'], env['SDL_AUDIODRIVER']), ('dummy', 'dummy'))
            self.assertNotEqual(Path(cwd), self.folder)                     # not beside the player's game
            self.assertIn('shot console.bmp', Path(cwd, 'script.txt').read_text())
            if trouble:
                raise trouble
            if shot is not None:
                Path(cwd, 'console.bmp').write_bytes(shot)
        with patch.object(gamewatch_phone.subprocess, 'run', run):
            return gamewatch_phone.console_picture(self.folder / 'Egg.exe', self.folder)

    def test_the_clear_ground_and_the_colours_are_kept(self):
        clear, red, half = (0, 0, 0, 0), (0, 0, 255, 255), (64, 0, 0, 128)          # blue at half strength, premultiplied
        for down in (False, True):
            with Image.open(self.make(bmp([[clear, red], [half, red]], down=down))) as picture:
                self.assertEqual((picture.format, picture.mode, picture.size), ('PNG', 'RGBA', (2, 2)))
                self.assertEqual([picture.getpixel(at) for at in ((0, 0), (1, 0), (0, 1))], [(0, 0, 0, 0), (255, 0, 0, 255), (0, 0, 128, 128)])

    def test_a_large_console_is_made_smaller(self):
        with Image.open(self.make(bmp([[(0, 0, 255, 255)] * 800] * 400))) as picture:
            self.assertEqual(picture.size, (512, 256))

    def test_without_a_picture_there_is_no_file_and_no_trouble(self):
        for shot, trouble in ((None, None), (b'BM', None), (b'', None), (bmp([[(0, 0, 0, 0)]])[:-1], None), (None, OSError('refused')), (None, subprocess.TimeoutExpired('game', 60))):
            self.assertIsNone(self.make(shot, trouble))
            self.assertEqual(list(self.folder.iterdir()), [])

    def test_the_machine_asks_for_it_itself_and_no_other_has_files_of_its_own(self):
        with patch.object(gamewatch_phone, 'console_picture') as made:
            get_profile('gnw').phone_files(SimpleNamespace(executable=str(self.folder / 'Egg.exe')), self.folder)
        made.assert_called_once_with(self.folder / 'Egg.exe', self.folder)
        self.assertEqual([profile.id for profile in ALL_PROFILES if hasattr(profile, 'phone_files')], ['gnw'])


if __name__ == '__main__':
    unittest.main()
