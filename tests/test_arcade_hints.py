"""The hints of the player's own game on the arcade player: what the converter reads back, and what it leaves out."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from retrorecomp import arcade_hints, feedback, gx400_board, konami_machine, mitchell_board, sys16_board, sys18_board, sys24_board, xboard_board, yboard_board

IDENTITY = 'ab' * 32


def row(kind, address, processor, region, data):
    return feedback.Observation(kind, address, processor << 24 | region, bytes(data))


class ArcadeHintTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        patch = mock.patch.dict(os.environ, RETRO_RECOMP_LIBRARY_DIR=str(self.folder / 'library'))
        patch.start()
        self.addCleanup(patch.stop)

    def keep(self, rows, system='sys16'):
        """The file a game wrote beside itself, taken in by a conversion."""
        target = self.folder / 'game/datas/fallbacks' / f'{system}-{IDENTITY}.rrfb'
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(feedback.encode(rows, system, IDENTITY))
        return target

    def ingest(self, system='sys16'):
        return feedback.ingest(system, IDENTITY, self.folder / 'game/datas/reports/x')

    def test_the_rows_become_the_document_a_pass_merges(self):
        self.keep([row(arcade_hints.PLACE, 0x1234, 0, 2, (0x4e, 0x71)), row(arcade_hints.ROM, 0x12345, 1, 0, (0,)), row(arcade_hints.SOUND_RAM, 0xf800, 1, 0, (1, 2, 3, 4))])
        self.assertEqual(self.ingest()['unique_candidates'], 3)
        for machine in (sys16_board.MACHINE, sys18_board.MACHINE):
            self.assertIsNotNone(machine.hints)
        hints = sys16_board.MACHINE.hints(IDENTITY)
        self.assertEqual(hints, {'m68k': {'rows': [{'region': 2, 'offset': 0x1234, 'words': '4e71', 'times': 0}]}, 'z80': {'rom': [0x12345], 'ram': [{'address': 0xf800, 'bytes': '01020304'}]}})
        for system, machine in (('konami', konami_machine.machine('base')), ('konami', konami_machine.machine('xmen')), ('gx400', gx400_board.MACHINE)):
            self.keep([row(arcade_hints.PLACE, 0x1234, 0, 3, (0x4e, 0x71))], system)
            self.ingest(system)
            self.assertEqual(machine.hints(IDENTITY), {'m68k': {'rows': [{'region': 3, 'offset': 0x1234, 'words': '4e71', 'times': 0}]}})
        # Mitchell's board has one processor, a Z80: the code of its work RAM is learned from its row 0.
        self.keep([row(arcade_hints.SOUND_RAM, 0xf800, 0, 0, (1, 2, 3, 4))], 'mitchell')
        self.ingest('mitchell')
        self.assertEqual(mitchell_board.MACHINE.hints(IDENTITY), {'z80': {'ram': [{'address': 0xf800, 'bytes': '01020304'}]}})
        known = {}
        self.assertTrue(sys16_board.MACHINE.merge(known, hints))
        self.assertFalse(sys16_board.MACHINE.merge(known, hints))

    def test_the_boards_of_several_68000_name_each_processor(self):
        for system, machine, names, sounds in (('xboard', xboard_board.MACHINE, ('main', 'sub'), ('z80', 'z80_2')), ('yboard', yboard_board.MACHINE, ('main', 'sub', 'sub2'), ('z80',))):
            self.keep([*(row(arcade_hints.PLACE, 0x10, n, 2, (0x4e, 0x71)) for n in range(len(names))), *(row(arcade_hints.SOUND_RAM, 0xf800, len(names) + n, 0, (1, 2, 3, 4)) for n in range(len(sounds)))], system)
            self.ingest(system)
            hints = machine.hints(IDENTITY)
            self.assertEqual(set(hints), {*names, *sounds})
            known = {}
            self.assertTrue(machine.merge(known, hints))
            self.assertFalse(machine.merge(known, hints))

    def test_the_system_24_reads_the_words_of_a_place_in_the_players_romset(self):
        board, image = sys24_board.REGION_BOARD, sys24_board.REGION_IMAGE
        places = [board << 24 | 0x123456, (image + 1) << 24 | 0x100, (image + 9) << 24 | 0x100, board << 24 | 0x101]
        self.keep([row(arcade_hints.PLACE, 0x10, 1, sys24_board.REGION_RAM_SUB, (0x4e, 0x71)), *(row(arcade_hints.ROM, place, 1, 0, (0,)) for place in places)], 'sys24')
        self.ingest('sys24')
        machine, known = sys24_board.MACHINE, {}
        hints = machine.hints(IDENTITY)
        self.assertEqual(set(hints), {'sub'})
        self.assertEqual(sorted(hints['sub']['rom']), sorted(places))
        self.assertTrue(machine.merge(known, hints))
        self.assertFalse(machine.merge(known, hints))
        images = {'romboard': bytes(0x123456) + bytes(range(1, 11)) + bytes(0x100), 'opcodes': bytes(0x40000) + bytes(0x100) + bytes(range(21, 31)) + bytes(0x40000 - 0x10a)}
        rows = [(found['region'], found['offset'], found['words']) for found in sys24_board.hinted(images, known['sub'])['rows']]
        # An image the set does not have and an odd offset give nothing.
        self.assertEqual(sorted(rows), sorted([(sys24_board.REGION_RAM_SUB, 0x10, '4e71'), (board, 0x123456, bytes(range(1, 11)).hex()), (image + 1, 0x100, bytes(range(21, 31)).hex())]))
        self.assertEqual(sys24_board.hinted({}, known['sub'])['rows'], known['sub']['rows'])
        self.assertEqual(sys24_board.hinted(images, {'rows': [], 'not_kept': 0})['rows'], [])

    def test_a_row_that_cannot_be_one_is_left_out(self):
        self.keep([row(arcade_hints.PLACE, 1, 0, 2, (0x4e, 0x71)),                  # an odd address
                   row(arcade_hints.PLACE, 2, 0, 0, (0x4e, 0x71)),                  # no region
                   row(arcade_hints.PLACE, 2, 0, 2, (0x4e,)),                       # half a word
                   row(arcade_hints.PLACE, 2, 9, 2, (0x4e, 0x71)),                  # a processor the board does not have
                   row(arcade_hints.SOUND_RAM, 0x10000, 1, 0, (1, 2, 3, 4)), row(arcade_hints.SOUND_RAM, 0xf800, 1, 0, (1, 2))])
        self.ingest()
        self.assertEqual(sys16_board.MACHINE.hints(IDENTITY), {})

    def test_another_machines_file_and_a_damaged_one_give_nothing(self):
        good = self.keep([row(arcade_hints.PLACE, 2, 0, 2, (0x4e, 0x71))])
        bytes_of_it = good.read_bytes()
        good.write_bytes(self.keep([row(arcade_hints.PLACE, 2, 0, 2, (0x4e, 0x71))], 'sys18').read_bytes())
        self.assertEqual(self.ingest()['unique_candidates'], 0)
        good.write_bytes(bytes_of_it[:-5] + b'\x01' + bytes_of_it[-4:])
        self.assertEqual(self.ingest()['unique_candidates'], 0)
        self.assertEqual(sys16_board.MACHINE.hints(IDENTITY), {})
        good.write_bytes(bytes_of_it)
        self.assertEqual(self.ingest()['unique_candidates'], 1)


if __name__ == '__main__':
    unittest.main()
