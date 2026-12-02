"""Konami 68000 boards: the memory regions and the board description (retrorecomp/konami_board.py). Authored data only; no ROM needed."""
import random
import shutil
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest import mock

from retrorecomp import konami_board, konami_catalogue
from retrorecomp.core import ConversionError
from tools import konami_chips_selftest


def load(op, name, offset, size):
    return {'op': op, 'name': name, 'offset': offset, 'bytes': size}


class AssembleTests(unittest.TestCase):
    def region(self, loads, files, size=8, erase=None):
        return konami_board.assemble({'regions': [{'tag': 'maincpu', 'bytes': size, 'erase': erase, 'loads': loads}]}, files)['maincpu']

    def test_each_load_operation_places_its_bytes(self):
        self.assertEqual(self.region([load('load16_byte', 'a', 0, 4), load('load16_byte', 'b', 1, 4)], {'a': b'ACEG', 'b': b'BDFH'}), b'ABCDEFGH')
        self.assertEqual(self.region([load('load16_word_swap', 'a', 0, 8)], {'a': b'ABCDEFGH'}), b'BADCFEHG')
        self.assertEqual(self.region([load('load32_word', 'a', 0, 4), load('load32_word', 'b', 2, 4)], {'a': b'ABEF', 'b': b'CDGH'}), b'ABCDEFGH')
        self.assertEqual(self.region([load('load32_byte', 'a', 3, 2)], {'a': b'XY'}), b'\0\0\0X\0\0\0Y')
        self.assertEqual(self.region([load('load', 'a', 2, 2)], {'a': b'XY'}, erase=0xff), b'\xff\xffXY\xff\xff\xff\xff')

    def test_a_wrong_size_or_place_is_refused(self):
        with self.assertRaises(ValueError):
            self.region([load('load', 'a', 0, 4)], {'a': b'ABC'})
        with self.assertRaises(ValueError):
            self.region([load('load', 'a', 6, 4)], {'a': b'ABCD'})
        with self.assertRaises(ValueError):
            self.region([load('load64_word', 'a', 0, 4)], {'a': b'ABCD'})

    def test_every_load_operation_of_the_sets_in_scope_is_known(self):
        used = {item['op'] for game in konami_catalogue.by_set().values() if game.get('regions')
                for region in game['regions'] if region['tag'] != 'eeprom' for item in region['loads']}
        self.assertLessEqual(used, set(konami_board.LAYOUTS))


class WiringTests(unittest.TestCase):
    def test_packed_pixels_become_planes(self):
        # MAME's table: bit n of a word comes from these bits, from bit 31 down
        order = (31, 27, 23, 19, 15, 11, 7, 3, 30, 26, 22, 18, 14, 10, 6, 2, 29, 25, 21, 17, 13, 9, 5, 1, 28, 24, 20, 16, 12, 8, 4, 0)
        source = random.Random(1).randbytes(64)
        result = konami_board.chunky_to_planar(source)
        for at in range(0, 64, 4):
            word = int.from_bytes(source[at:at + 4], 'little')
            expected = sum((word >> bit & 1) << 31 - position for position, bit in enumerate(order))
            self.assertEqual(int.from_bytes(result[at:at + 4], 'little'), expected)

    def test_the_sprite_address_lines_move_whole_words_inside_their_block(self):
        words = 0x40000
        source = b''.join(number.to_bytes(4, 'little') for number in range(words))
        mia = konami_board.mia_sprites(source)
        tmnt = konami_board.tmnt_sprites(source, bytes(range(256)))
        for result, block in ((mia, 256), (tmnt, 1024)):
            values = [int.from_bytes(result[4 * at:4 * at + 4], 'little') for at in range(0, words)]
            self.assertEqual(len(set(values)), words)
            self.assertTrue(all(value // block == at // block for at, value in enumerate(values)))
        # The last 16 K words of M.I.A. (the large sprites) are wired another way; the PROM of the Turtles chooses among eight
        self.assertEqual(int.from_bytes(mia[4:8], 'little'), 8)                               # A0 of the chip drives A3 of the ROM
        self.assertEqual(int.from_bytes(mia[4 * 0x3c001:4 * 0x3c001 + 4], 'little'), 0x3c004)
        self.assertEqual(int.from_bytes(mia[4 * 0x80:4 * 0x80 + 4], 'little'), 0x04)
        self.assertEqual(int.from_bytes(mia[4 * 0x3c080:4 * 0x3c080 + 4], 'little'), 0x3c080)
        self.assertEqual(int.from_bytes(tmnt[4:8], 'little'), 2)
        self.assertEqual(int.from_bytes(tmnt[4 * (7 * 2048 + 2):4 * (7 * 2048 + 2) + 4], 'little'), 7 * 2048 + 32)


class BoardFolderTests(unittest.TestCase):
    def test_the_description_and_the_files(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, True)
        (folder / 'title.bin').write_bytes(b'left by another board')
        game = {'set': 'game', 'board': 'punkshot', 'rotation': 0, 'players': 4, 'inputs': {'P1': {'default': 255}, 'COINS': {'default': 240}},
                'regions': [{'tag': 'maincpu', 'bytes': 4, 'erase': None, 'loads': [load('load16_byte', 'a', 0, 2)]}]}
        with mock.patch.object(konami_board, 'member_bytes', return_value={'a': b'AB'}):
            written = konami_board.write_board(folder, SimpleNamespace(set_name='game'), game)
        self.assertEqual(written['board'].read_text(), 'konami-board 1\nset game\nboard punkshot\nrotation 0\nplayers 4\ninput COINS 240\ninput P1 255\n')
        self.assertEqual((folder / 'maincpu.bin').read_bytes(), b'A\0B\0')
        self.assertFalse((folder / 'title.bin').exists())


class ChipTests(unittest.TestCase):
    def test_the_chips_on_authored_data(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, True)
        try:
            result = konami_chips_selftest.run_checks(folder)
        except ConversionError as error:
            if 'CMake' not in str(error) and 'compiler' not in str(error):
                raise
            self.skipTest(str(error).splitlines()[0])
        self.assertEqual(result['failed'], 0)
        self.assertGreaterEqual(result['passed'], 38)


if __name__ == '__main__':
    unittest.main()
