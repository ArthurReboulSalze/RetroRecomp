"""The scores of a Neo Geo game taken over to NeoFree BIOS (neogeo_takeover.py). No ROM: the hidden runs are authored."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

from retrorecomp import batch, bios_choice, neogeo_takeover as takeover
from retrorecomp.core import StopRequested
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

    def take(self, second=lambda started: started, first=memory(7, 8, 9), report=REPORT, open_now=lambda: False, earlier=None):
        def run(executable, folder, identity, started):
            self.runs.append(started)
            return first if len(self.runs) == 1 else second(started)
        with mock.patch.object(takeover, '_run', run):
            return bios_choice.delivered('ng', self.folder, self.game, report, open_now, earlier)

    def made(self):
        return takeover.memory_in(self.new.read_bytes(), family_identity(CART, 'neofree'))

    def facts(self, done):
        return done.card, done.scores, done.final

    def test_the_block_and_the_card_go_in_the_memory_the_new_bios_set_up(self):
        before = self.old.read_bytes()
        done = self.take()
        self.assertEqual(self.facts(done), ('carried', 'carried', True))
        self.assertIn('the scores and the memory card made with your own BIOS were carried over', done.line)
        self.assertEqual(done.record(), {'final': True, 'card': 'carried', 'scores': 'carried', 'settings': 'not carried', 'note': done.line})
        self.assertEqual(self.runs, [bytes(SIZE), memory(7, 2, 3)])
        self.assertEqual(self.made(), memory(7, 2, 3))
        self.assertEqual(self.old.read_bytes(), before)
        self.assertEqual(sorted(path.name for path in self.old.parent.iterdir()), sorted([self.old.name, self.new.name]))

    def test_the_card_and_the_scores_are_two_facts(self):
        for left, said in ((5, 'not shown'), (8, 'not carried')):       # written otherwise at the start; the game's own scores again
            self.runs = []
            done = self.take(second=lambda started: memory(7, left, 3))
            self.assertEqual(self.facts(done), ('carried', said, True))
            self.assertNotIn('the scores and the memory card made', done.line)
            self.assertEqual(self.made(), memory(7, 2, 3))
            self.new.unlink()

    def test_a_counter_written_at_the_start_is_no_lost_score(self):
        old, fresh = memory(1, 2, 3), bytearray(memory(1, 2, 3))
        fresh[takeover.BLOCK.start] = 9
        after = bytearray(old)
        after[takeover.BLOCK.start + 100] = 77                          # where the player's memory and the game's own were alike
        self.assertEqual(takeover.scores_after(old, bytes(fresh), bytes(after)), 'carried')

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

    def test_a_refusal_is_final_and_a_run_that_failed_is_not(self):
        for first, second, final in ((None, None, False), (bytes(SIZE), None, True), (memory(7, 8, 9), None, False),
                                     (memory(7, 8, 9), memory(7, 2, 4), True)):
            self.runs = []
            done = self.take(first=first, second=lambda started: second)
            self.assertEqual(done.final, final)
            self.assertEqual(done.card, 'not carried' if final else 'waiting')
            self.assertFalse(self.new.exists())

    def test_a_run_that_always_fails_is_given_up_after_three_tries(self):
        record, seen = None, []
        for step in ('fails', 'open', 'fails', 'fails'):                # a game that is open is no try
            self.runs = []
            record = self.take(first=None, open_now=lambda: step == 'open', earlier=record).record()
            seen.append((record['tries'], record['final']))
        self.assertEqual(seen, [(1, False), (1, False), (2, False), (3, True)])
        self.assertIn('failed 3 times', record['note'])
        self.assertEqual(bios_choice.not_yet('ng', 'Stop', {'final': False, 'tries': 2}).tries, 2)
        with mock.patch('retrorecomp.conversion_common.spawn', side_effect=subprocess.TimeoutExpired('game', 240)):
            self.assertIsNone(takeover._run(self.game, self.folder / 'room', 'a' * 64, bytes(SIZE)))        # its time limit is a try

    def test_a_staged_file_held_after_the_link_is_no_failure(self):
        real = Path.unlink

        def held(path, missing_ok=False):
            if path.suffix == '.new':
                raise PermissionError(32, 'held')
            real(path, missing_ok=missing_ok)
        with mock.patch.object(Path, 'unlink', held):
            done = self.take()
        self.assertEqual(self.facts(done), ('carried', 'carried', True))
        self.assertEqual(self.made(), memory(7, 2, 3))

    def test_nothing_is_taken_while_the_game_runs(self):
        done = self.take(open_now=lambda: True)
        self.assertEqual((self.facts(done), self.runs), (('waiting', 'waiting', False), []))
        self.assertIn('the game is open', done.line)
        done = self.take(open_now=lambda: bool(self.runs))              # opened during the hidden runs
        self.assertEqual(self.facts(done), ('waiting', 'waiting', False))
        self.runs = []

        def played(started):                                            # opened and closed during them: its session is in the old save
            self.old.write_bytes(takeover.packed(takeover.own_identity(CART), memory(1, 6, 3)))
            return started
        self.assertFalse(self.take(second=played).final)
        self.assertFalse(self.new.exists())
        self.runs = []
        self.assertTrue(self.take().final)                              # the next time takes that session too
        self.assertEqual(self.made(), memory(7, 6, 3))

    def test_what_was_left_for_later_is_lost_once_the_game_was_played(self):
        waiting = self.take(open_now=lambda: True).record()
        self.new.write_bytes(b'played')
        done = self.take(earlier=waiting)
        self.assertEqual(self.facts(done), ('not carried', 'not carried', True))
        self.assertIsNone(self.take(earlier=done.record()))

    @unittest.skipUnless(os.name == 'nt', 'Windows refuses to remove an open file')
    def test_a_file_held_after_the_runs_changes_nothing(self):
        held = []

        def second(started):
            held.append((self.room / 'game.exe').open('rb'))
            return started

        def run(executable, folder, identity, started):
            self.runs.append(started)
            self.room = folder
            return memory(7, 8, 9) if len(self.runs) == 1 else second(started)
        try:
            with mock.patch.object(takeover, '_run', run):
                self.assertTrue(bios_choice.delivered('ng', self.folder, self.game, REPORT).final)
        finally:
            for stream in held:
                stream.close()
            shutil.rmtree(self.room, ignore_errors=True)
        self.assertEqual(self.made(), memory(7, 2, 3))

    def test_a_full_disk_leaves_no_piece(self):
        real = Path.write_bytes

        def full(path, data):
            real(path, data[:10])
            raise OSError(28, 'No space left on device')
        with mock.patch.object(Path, 'write_bytes', full), self.assertRaises(OSError):
            takeover.deliver(self.new, b'x' * 100)
        self.assertEqual([path.name for path in self.new.parent.iterdir()], [self.old.name])

    def test_a_damaged_save_is_said_and_an_unreadable_one_raises(self):
        damaged = bytearray(self.old.read_bytes())
        damaged[5000] ^= 1
        self.old.write_bytes(damaged)
        done = self.take()
        self.assertEqual((self.facts(done), self.runs), (('not carried', 'not carried', True), []))
        self.assertIn('damaged', done.line)
        with mock.patch.object(Path, 'read_bytes', side_effect=PermissionError('held')), self.assertRaises(PermissionError):
            self.take()                                                 # the batch says it and tries again later

    def test_the_console_card_is_said(self):
        from retrorecomp.neogeo_build import aes_identity
        firmware = {'sha256': takeover.OWN_BIOS, 'aes': {'sha256': takeover.OWN_CONSOLE_BIOS}}
        self.assertEqual(takeover.own_console_identity(CART), aes_identity(CART, firmware))
        console = takeover.save_path(self.folder, takeover.own_console_identity(CART))
        console.write_bytes(b'authored')
        self.assertIn('The memory card of the console mode (F11) stays in its own save.', self.take().line)
        self.new.unlink()
        self.old.unlink()
        done = self.take()
        self.assertEqual(self.facts(done), ('not carried', 'not carried', True))
        self.assertIn('only the console mode (F11) was played', done.line)

    def test_nothing_to_do(self):
        self.assertIsNone(self.take(report={**REPORT, 'bios': {'sha256': 'b' * 64}}))       # made with the player's own BIOS
        self.assertIsNone(self.take(report={}))
        self.assertIsNone(bios_choice.delivered('md', self.folder, self.game, REPORT))
        self.old.unlink()
        self.assertIsNone(self.take())
        self.assertEqual(self.runs, [])


class BatchTests(unittest.TestCase):
    """What the batch does with it: said, written in the report, and tried again at a later batch until it is final."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.target, self.path = self.folder / 'Game.exe', self.folder / 'conversion-report.json'
        self.target.write_bytes(b'authored')
        self.said, self.calls = [], []

    def deliver(self, outcome, made=False, pending=False, before=None, report=REPORT):
        """One call of `other_bios_saves`; `before`: the record the report held. What the report holds after it."""
        self.path.write_text(json.dumps({**report, 'timings': {'total': 300}, **({'own_bios_scores': before} if before and not made else {})}), encoding='utf-8')
        item = SimpleNamespace(title='Game', system='ng', sha256='a' * 64)
        one = batch._Conversion('1/1', item, SimpleNamespace(id='ng'), self.folder, self.folder, self.target, [], self.said.append, {}, {})
        one.report_path, one.report, one.pending, one.scores_record = self.path, json.loads(self.path.read_text(encoding='utf-8')), pending, before

        def take_over(folder, executable, report, open_now, tries):
            self.calls.append(open_now())
            if isinstance(outcome, BaseException):
                raise outcome
            return outcome
        with mock.patch.object(takeover, 'take_over', take_over), mock.patch('retrorecomp.player_copies.game_running', return_value=False):
            one.other_bios_saves(made=made)
        self.result = one.result
        kept = json.loads(self.path.read_text(encoding='utf-8'))
        self.assertEqual(kept['timings'], {'total': 300})
        return kept.get('own_bios_scores')

    DONE = takeover.Outcome('carried', 'carried', 'carried over.')

    def test_stop_and_a_passing_problem_are_tried_again(self):
        for error in (StopRequested('stopped'), PermissionError('held'), subprocess.TimeoutExpired('game', 240)):
            record = self.deliver(error, made=True)
            self.assertEqual((record['final'], record['card']), (False, 'waiting'))
            self.assertIn('were not carried over yet', self.said[-1])
            self.assertEqual(self.deliver(self.DONE, before=record), self.DONE.record())    # the next batch: the export is up to date

    def test_a_folder_that_refuses_writes_is_no_error_of_the_game(self):
        for made, name in ((False, 'atomic_json'), (True, '_write_report')):
            with mock.patch.object(batch, name, side_effect=PermissionError('read-only')):
                self.assertIsNone(self.deliver(PermissionError('read-only'), made=made))
            self.assertIn('could not be written', self.said[-1])
            self.assertIn('were not carried over yet', self.said[-2])

    def test_the_row_says_what_waits(self):
        self.deliver(takeover.waiting('the game is open.'), made=True)
        self.assertEqual(self.result['own_bios_scores']['card'], 'waiting')
        self.deliver(self.DONE, made=True)
        self.assertNotIn('own_bios_scores', self.result)

    def test_a_final_record_is_not_tried_again(self):
        refused = takeover.refused('authored').record()
        self.assertEqual(self.deliver(self.DONE, before=refused), refused)
        self.assertEqual((self.calls, self.said), ([], []))

    def test_an_export_without_a_record_is_tried_too(self):             # the converter was closed after the delivery
        self.assertEqual(self.deliver(self.DONE), self.DONE.record())

    def test_a_game_made_again_keeps_the_record(self):
        self.assertEqual(self.deliver(None, made=True, before=self.DONE.record()), self.DONE.record())
        own = {**REPORT, 'bios': {'sha256': 'b' * 64}}
        self.assertIsNone(self.deliver(None, made=True, before=self.DONE.record(), report=own))     # made with the player's own BIOS now

    def test_a_game_waiting_to_close_is_open(self):
        self.deliver(None, made=True, pending=True)
        self.assertEqual(self.calls, [True])


class FileTests(unittest.TestCase):
    def test_the_file_is_the_one_the_game_reads(self):
        source = (Path(__file__).resolve().parents[1] / 'native' / 'neogeo_persistence.c').read_text(encoding='utf-8')
        self.assertIn('memcpy(header,magic,8);put32(header+8,1);put32(header+12,3);', source)
        self.assertIn('put32(header+24,(uint32_t)checksum);put32(header+28,(uint32_t)(checksum>>32));', source)
        self.assertIn('memcpy(header+32,RR_NG_SAVE_ROM,64);put32(header+96,NVRAM_BYTES);put32(header+100,CARD_BYTES);', source)


if __name__ == '__main__':
    unittest.main()
