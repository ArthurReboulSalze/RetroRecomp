"""What the window shows while games are made for the phone (retrorecomp/phone_work.py), and what a conversion says of itself (android_build.Progress)."""
import json
import os
import sys
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from retrorecomp import android_build
from retrorecomp.phone_work import Work


class WorkTests(unittest.TestCase):
    def setUp(self):
        self.asked, self.told, self.stop = [], [], True
        self.work = Work(self.told.append, lambda: list(self.asked), lambda: self.stop)
        self.addCleanup(self.work.close)

    def seen(self):
        state = self.work.state()
        return state and (state['title'], state['step'], state['number'], state['count'])

    def ask(self, *letters):
        self.asked = [(letter, letter.upper(), 'gb') for letter in letters]

    def progress(self, **said):
        return SimpleNamespace(work=lambda: {'step': 'converting', **said})

    def test_from_the_asking_to_the_end_with_no_gap_between_two_games(self):
        self.assertIsNone(self.work.state())
        self.ask('a', 'b', 'c')
        self.assertEqual(self.seen(), ('A', 'waiting', 1, 3))
        self.work.making('a', 'A', 'gb', self.progress())
        self.assertEqual(self.seen(), ('A', 'converting', 1, 3))
        self.ask('b', 'c')                          # its line left the card before its making was over
        self.work.over('a')
        self.assertEqual(self.seen(), ('B', 'waiting', 2, 3))
        self.work.making('b', 'B', 'gb', self.progress())
        self.ask('b', 'c', 'd')                     # one more asked for meanwhile
        self.assertEqual(self.seen(), ('B', 'converting', 2, 4))
        self.ask()
        self.work.over('b')
        self.assertIsNone(self.work.state())
        self.ask('e')
        self.assertEqual(self.seen(), ('E', 'waiting', 1, 1), 'another run: counted from one again')

    def test_a_cross_is_not_a_game_done(self):
        self.ask('a', 'b', 'c')
        self.work.state()
        self.ask('a', 'c')
        self.work.dropped('b')
        self.assertEqual(self.seen(), ('A', 'waiting', 1, 2))

    def test_a_phone_that_ticks_games(self):
        rows = [{'key': letter, 'title': letter.upper(), 'system': 'gb'} for letter in 'ab']
        self.work.asks('p', rows)
        self.assertEqual(self.seen(), ('A', 'waiting', 1, 2))
        self.work.sending('p', rows[0], 30, 120)
        state = self.work.state()
        self.assertEqual((state['step'], state['done'], state['total'], state['stop']), ('sending', 30, 120, False), 'the phone stops its own sending')
        self.work.left('p', 'a')                    # arrived; what the phone still waits for is asked again a moment later
        self.assertEqual(self.seen(), ('B', 'waiting', 2, 2))
        self.work.making('b', 'B', 'gb', self.progress(**{'pass': 2, 'passes': 4}))
        state = self.work.state()
        self.assertEqual((state['pass'], state['passes'], state['done'], state['total'], state['stop']), (2, 4, 0, 0, True))
        self.work.over('b')
        self.assertEqual(self.seen(), ('B', 'waiting', 2, 2), 'made, and not sent yet: no gap')
        self.work.left('p')                         # its page was closed
        self.assertIsNone(self.work.state())

    def test_a_game_taken_back_on_the_phone_while_it_is_sent(self):
        rows = [{'key': letter, 'title': letter.upper(), 'system': 'gb'} for letter in 'ab']
        self.work.asks('p', rows)
        self.work.sending('p', rows[0], 52, 120)
        self.work.asks('p', rows[1:])               # said once the sending has stopped: nothing stays at 43 %
        self.assertEqual(self.seen()[:2], ('B', 'waiting'))
        self.work.sending('p', rows[1], 52, 120)
        self.work.asks('p', [])
        self.assertIsNone(self.work.state())

    def test_the_android_files_the_first_time(self):
        self.ask('a')
        self.work.making('a', 'A', 'gb', self.progress())
        self.work.fetching(0, 0)
        self.assertEqual((self.seen()[1], self.work.state()['total']), ('tools', 0))
        self.work.fetching(5, 9)
        self.assertEqual((self.work.state()['done'], self.work.state()['total']), (5, 9))
        self.work.fetching(None)
        self.assertEqual(self.seen()[1], 'converting')

    def test_a_row_of_the_queue_is_no_part_of_the_count_and_comes_last(self):
        self.stop = False
        self.work.making('q', 'Q', 'gb', self.progress(step='building'), beside=True)
        state = self.work.state()
        self.assertEqual((state['title'], state['beside'], state['number'], state['count'], state['stop']), ('Q', True, 1, 1, False))
        self.ask('a')
        self.assertEqual(self.seen(), ('A', 'waiting', 1, 1))
        self.work.making('a', 'A', 'gb', self.progress())
        self.assertFalse(self.work.state()['beside'])

    def test_the_window_is_told_changes_only_and_the_end_once(self):
        self.ask('a')
        self.work.poke()
        end = time.monotonic() + 10
        while not self.told and time.monotonic() < end:
            time.sleep(0.01)
        time.sleep(0.6)
        self.assertEqual(len(self.told), 1, 'nothing changed')
        self.ask()
        self.work.poke()
        while self.told[-1] is not None and time.monotonic() < end:
            time.sleep(0.01)
        time.sleep(0.4)
        self.assertEqual([state and state['title'] for state in self.told], ['A', None])
        json.dumps(self.told)


class ProgressTests(unittest.TestCase):
    def test_the_pass_is_the_conversion_s_own_word(self):
        progress, said = android_build.Progress(), []
        for line in ('Icon: cover.png', 'Game Boy pass 1/4: static SM83 translation and build…', 'Game Boy: adding 1895 observed ROM entries to the next pass.', 'NES pass 2/4: generating',
                     'the reference runs of pass 1 are reused', 'PC Engine: building the game (pass 3, with the guarded native module).', 'Passe 1/3 : couverture native'):
            progress.line(line)
            state = progress.work()
            said.append((state.get('pass', 0), state.get('passes', 0)))
        self.assertEqual(said, [(0, 0), (1, 4), (1, 4), (2, 4), (2, 4), (3, 0), (1, 3)])
        progress.compiled(3, 9)
        self.assertNotIn('total', progress.work())
        progress.building()
        self.assertEqual(progress.work(), {'step': 'building', 'done': 3, 'total': 9})

    def test_the_steps_of_a_build_are_ninja_s_own(self):
        with TemporaryDirectory() as folder:
            folder, seen = Path(folder), []
            # a ninja that names three commands; its log grows by hand
            tool = folder / ('ninja.cmd' if os.name == 'nt' else 'ninja')
            tool.write_text('@echo one\r\n@echo two\r\n@echo three\r\n' if os.name == 'nt' else '#!/bin/sh\necho one; echo two; echo three\n', newline='')
            tool.chmod(0o755)
            (folder / '.ninja_log').write_text('# ninja log v6\n0\t9\t1\ta.o\tff\n0\t9\t1\ta.o\tff\n3\t9\t1\tb.o\tfe\n')
            over = android_build._watched(tool, folder, 'game', lambda done, total: seen.append((done, total)))
            end = time.monotonic() + 20
            while not seen and time.monotonic() < end:
                time.sleep(0.02)
            over.set()
        self.assertEqual(seen[:1], [(2, 3)])


if __name__ == '__main__':
    sys.exit(unittest.main())
