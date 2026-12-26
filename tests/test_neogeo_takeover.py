"""The scores of a Neo Geo game taken over to NeoFree BIOS (neogeo_takeover.py). No ROM: the hidden runs are authored."""
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from retrorecomp import bios_choice, neogeo_takeover as takeover
from retrorecomp.neogeo_home import family_identity

CART = 'c' * 64
REPORT = {'prepared_cartridge': {'sha256': CART}, 'bios': {'sha256': 'b' * 64, 'family': 'neofree'}}
SIZE = takeover.NVRAM + takeover.CARD


def memory(system, block, card):
    data = bytearray([system]) * SIZE
    data[takeover.BLOCK] = bytes([block]) * 0x1000
    data[takeover.NVRAM:] = bytes([card]) * takeover.CARD
    return bytes(data)


class TakeoverTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.game = self.folder / 'game.exe'
        self.game.write_bytes(b'authored')
        self.old = takeover.save_path(self.folder, takeover.own_identity(CART))
        self.new = takeover.save_path(self.folder, family_identity(CART, 'neofree'))
        self.old.parent.mkdir(parents=True)
        self.old.write_bytes(takeover.packed(takeover.own_identity(CART), memory(1, 2, 3)))
        self.runs = []

    def take(self, second=lambda started: started, first=memory(7, 8, 9), report=REPORT):
        def run(executable, folder, identity, started):
            self.runs.append(started)
            return first if len(self.runs) == 1 else second(started)
        with mock.patch.object(takeover, '_run', run):
            done = bios_choice.delivered('ng', self.folder, self.game, report)
        if done is None:
            return None
        self.assertEqual(done[0], 'were carried over' in done[1])
        return done[1]

    def test_the_block_and_the_card_go_in_the_memory_the_new_bios_set_up(self):
        before = self.old.read_bytes()
        self.assertIn('were carried over', self.take())
        self.assertEqual(self.runs, [bytes(SIZE), memory(7, 2, 3)])
        self.assertEqual(takeover.memory_of(self.new, family_identity(CART, 'neofree')), memory(7, 2, 3))
        self.assertEqual(self.old.read_bytes(), before)
        self.assertEqual(sorted(path.name for path in self.old.parent.iterdir()), sorted([self.old.name, self.new.name]))

    def test_a_game_that_writes_its_block_at_a_start_is_no_refusal(self):
        self.assertIn('were carried over', self.take(second=lambda started: memory(7, 5, 3)))
        self.assertEqual(takeover.memory_of(self.new, family_identity(CART, 'neofree')), memory(7, 2, 3))

    def test_a_save_that_is_there_is_never_replaced(self):
        self.new.write_bytes(b'the player played already')
        self.assertIsNone(self.take())
        self.assertEqual((self.new.read_bytes(), self.runs), (b'the player played already', []))

    def test_a_save_made_during_the_runs_is_kept(self):
        def second(started):
            self.new.write_bytes(b'played meanwhile')
            return started
        self.assertIsNone(self.take(second=second))
        self.assertEqual(self.new.read_bytes(), b'played meanwhile')

    def test_nothing_is_delivered_when_a_run_fails(self):
        for first, second in ((None, None), (bytes(SIZE), None), (memory(7, 8, 9), None), (memory(7, 8, 9), memory(7, 2, 4))):
            self.runs = []
            self.assertIn('could not be carried over', self.take(first=first, second=lambda started: second))
            self.assertFalse(self.new.exists())

    def test_nothing_to_do(self):
        self.assertIsNone(self.take(report={**REPORT, 'bios': {'sha256': 'b' * 64}}))       # made with the player's own BIOS
        self.assertIsNone(self.take(report={}))
        self.assertIsNone(bios_choice.delivered('md', self.folder, self.game, REPORT))
        damaged = bytearray(self.old.read_bytes())
        damaged[5000] ^= 1
        self.old.write_bytes(damaged)
        self.assertIsNone(self.take())
        self.old.unlink()
        self.assertIsNone(self.take())
        self.assertEqual(self.runs, [])

    def test_the_file_is_the_one_the_game_reads(self):
        source = (Path(__file__).resolve().parents[1] / 'native' / 'neogeo_persistence.c').read_text(encoding='utf-8')
        self.assertIn('memcpy(header,magic,8);put32(header+8,1);put32(header+12,3);', source)
        self.assertIn('put32(header+24,(uint32_t)checksum);put32(header+28,(uint32_t)(checksum>>32));', source)
        self.assertIn('memcpy(header+32,RR_NG_SAVE_ROM,64);put32(header+96,NVRAM_BYTES);put32(header+100,CARD_BYTES);', source)


if __name__ == '__main__':
    unittest.main()
