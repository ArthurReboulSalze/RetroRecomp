"""The hints of the player's own game on the arcade player: what the converter reads back, and what it leaves out."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from retrorecomp import arcade_hints, feedback, gx400_board, konami_machine, sys16_board, sys18_board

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
        for system, machine in (('konami', konami_machine.MACHINE), ('konami', konami_machine.XMEN), ('gx400', gx400_board.MACHINE)):
            self.keep([row(arcade_hints.PLACE, 0x1234, 0, 3, (0x4e, 0x71))], system)
            self.ingest(system)
            self.assertEqual(machine.hints(IDENTITY), {'m68k': {'rows': [{'region': 3, 'offset': 0x1234, 'words': '4e71', 'times': 0}]}})
        known = {}
        self.assertTrue(sys16_board.MACHINE.merge(known, hints))
        self.assertFalse(sys16_board.MACHINE.merge(known, hints))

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
