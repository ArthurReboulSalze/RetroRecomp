"""The MSU-1 of the Super Nintendo: how a pack is found and placed beside the game, and how the chip is staged over the engine's.

The chip itself is checked by tools/snes_msu1_selftest.py (it needs a compiler). Everything here is made up: no music, no game."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from retrorecomp import msu1_pack, snes_msu1
from retrorecomp.core import ASSETS, ConversionError

SHA = 'ab12cd34ef56' + '0' * 52


class PackTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.roms, self.games = self.root / 'roms', self.root / 'games'
        self.roms.mkdir()
        self.games.mkdir()
        self.rom = self.roms / 'My Game (v1.2) [x].sfc'
        self.rom.write_bytes(b'rom')
        self.exe = self.games / 'My Game.exe'
        self.target = self.games / 'datas/msu1/My_Game-ab12cd34ef56'
        self.said = []

    def write(self, *names):
        for name in names:
            (self.roms / name).write_bytes(name.encode())

    def place(self):
        return msu1_pack.place(self.rom, self.exe, 'My Game', SHA, self.said.append)

    def placed(self):
        return sorted(path.name for path in self.target.iterdir()) if self.target.is_dir() else []

    def test_only_the_files_named_after_the_rom_are_its_pack(self):
        self.write('My Game (v1.2) [x]-1.pcm', 'MY GAME (V1.2) [X]-20.PCM', 'My Game (v1.2) [x].msu',
                   'My Game (v1.2) [x]-1.wav', 'My Game (v1.2) [x]-intro.pcm', 'Other-1.pcm', 'My Game-1.pcm')
        self.assertEqual({path.name for path in msu1_pack.pack_files(self.rom)},
                         {'My Game (v1.2) [x]-1.pcm', 'MY GAME (V1.2) [X]-20.PCM', 'My Game (v1.2) [x].msu'})

    def test_without_a_pack_nothing_is_written_or_said(self):
        self.write('Other-1.pcm')
        self.assertIsNone(self.place())
        self.assertEqual((self.said, list(self.games.iterdir())), ([], []))

    def test_a_pack_is_linked_then_known_to_be_there(self):
        self.write('My Game (v1.2) [x]-1.pcm', 'My Game (v1.2) [x].msu')
        self.assertIn(self.place(), ('linked', 'copied'))
        self.assertEqual(self.placed(), ['My Game (v1.2) [x]-1.pcm', 'My Game (v1.2) [x].msu', msu1_pack.RECORD])
        self.assertEqual(len(self.said), 1)
        self.assertEqual(self.place(), 'present')
        self.assertEqual(len(self.said), 1)

    def test_another_volume_gets_a_copy(self):
        self.write('My Game (v1.2) [x]-1.pcm')
        with patch.object(msu1_pack.os, 'link', side_effect=OSError('another volume')):
            self.assertEqual(self.place(), 'copied')
        copy = self.target / 'My Game (v1.2) [x]-1.pcm'
        self.assertEqual(copy.read_bytes(), b'My Game (v1.2) [x]-1.pcm')
        self.assertFalse(os.path.samefile(copy, self.roms / copy.name))
        self.assertEqual(self.place(), 'present')               # the same size and date: not copied again

    def test_a_full_disk_leaves_the_game_without_its_pack_and_says_so(self):
        self.write('My Game (v1.2) [x]-1.pcm')
        with patch.object(msu1_pack.os, 'link', side_effect=OSError('another volume')), \
                patch.object(msu1_pack.shutil, 'disk_usage') as usage:
            usage.return_value.free = msu1_pack.SPARE
            self.assertIsNone(self.place())
        self.assertNotIn('My Game (v1.2) [x]-1.pcm', self.placed())
        self.assertIn('not enough free space', self.said[0])

    def test_a_changed_pack_replaces_what_was_placed_and_nothing_else(self):
        self.write('My Game (v1.2) [x]-1.pcm', 'My Game (v1.2) [x]-2.pcm')
        self.place()
        (self.target / 'mine-1.pcm').write_bytes(b'put there by the player')
        (self.roms / 'My Game (v1.2) [x]-2.pcm').unlink()
        (self.roms / 'My Game (v1.2) [x]-1.pcm').unlink()
        (self.roms / 'My Game (v1.2) [x]-1.pcm').write_bytes(b'another track, longer than before')
        self.assertIsNotNone(self.place())
        self.assertEqual(self.placed(), ['My Game (v1.2) [x]-1.pcm', 'mine-1.pcm', msu1_pack.RECORD])
        self.assertEqual((self.target / 'My Game (v1.2) [x]-1.pcm').read_bytes(), b'another track, longer than before')
        self.assertEqual((self.target / 'mine-1.pcm').read_bytes(), b'put there by the player')

    def test_a_file_of_the_player_under_the_same_name_is_left_alone(self):
        self.write('My Game (v1.2) [x]-1.pcm')
        self.target.mkdir(parents=True)
        (self.target / 'My Game (v1.2) [x]-1.pcm').write_bytes(b'the player put this one')
        self.place()
        self.assertEqual((self.target / 'My Game (v1.2) [x]-1.pcm').read_bytes(), b'the player put this one')

    def test_a_record_never_names_a_file_elsewhere(self):
        self.target.mkdir(parents=True)
        outside = self.games / 'datas/msu1/keep.pcm'
        outside.write_bytes(b'x')
        (self.target / msu1_pack.RECORD).write_text(json.dumps({'files': ['../keep.pcm', 3, 'gone.pcm']}), encoding='utf-8')
        self.write('My Game (v1.2) [x]-1.pcm')
        self.place()
        self.assertTrue(outside.is_file())

    def test_a_failure_never_stops_the_conversion(self):
        self.write('My Game (v1.2) [x]-1.pcm')
        (self.games / 'datas').write_bytes(b'a file where the folder goes')
        self.assertIsNone(self.place())
        self.assertIn('could not be placed', self.said[0])

    def test_only_the_super_nintendo_has_a_pack(self):
        self.write('My Game (v1.2) [x]-1.pcm')
        self.assertIsNone(msu1_pack.place_for('md', self.rom, self.exe, 'My Game', SHA, self.said.append))
        self.assertFalse((self.games / 'datas').exists())
        self.assertIsNotNone(msu1_pack.place_for('snes', self.rom, self.exe, 'My Game', SHA, self.said.append))


class ChipTests(unittest.TestCase):
    def test_the_folder_the_game_opens_is_the_one_the_converter_fills(self):
        backend = (ASSETS / 'native/snes_backend.c').read_text(encoding='utf-8')
        self.assertIn('rr_game_data_file(battery_path,32768,"msu1",RR16_STATE_NAME,RR16_STATE_ROM,"")', backend)
        self.assertEqual(msu1_pack.pack_folder(Path('x/Game.exe'), 'A Game!', SHA), Path('x/datas/msu1/A_Game-ab12cd34ef56'))

    def test_a_dma_reads_the_chip_only_when_it_is_there(self):
        text = snes_msu1.dma('#include "snes_dma.h"\n    val = valid_a ? snes_read(dma->snes,address) : 0;\n')
        self.assertIn('rr_msu1_window(address) && msu1_enabled() ? msu1_read((uint16_t)address)', text)
        with self.assertRaises(ConversionError):
            snes_msu1.dma('#include "snes_dma.h"\n')

    def test_no_variable_of_the_system_turns_the_chip_on(self):
        self.assertNotIn('getenv', (ASSETS / 'native/snes_msu1.c').read_text(encoding='utf-8'))

    def test_a_match_leaves_the_chip_out(self):
        adapter = (ASSETS / 'native/hostkit/adapters/rrhk_snes.c').read_text(encoding='utf-8')
        begin = adapter.split('static void session_begin(uint64_t clock) {')[1].split('}')[0]
        self.assertIn('rr_msu1_leave_out();', begin)


if __name__ == '__main__':
    unittest.main()
