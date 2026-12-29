"""Sega Saturn: the words the second SH-2 has a copy of, game by game (saturn_words.py): from the disc's program to the game and to the report."""
import re
import unittest
from pathlib import Path

from retrorecomp import saturn_limits, saturn_words

ROOT = Path(__file__).resolve().parents[1]
PATCH = (ROOT / 'native/saturn_machine/patches/56-own-words.patch').read_text(encoding='utf-8')


class SaturnWordsTests(unittest.TestCase):
    def test_every_entry_is_what_the_engine_takes(self):
        most = int(re.search(r'SATURN_OWN_WORDS_MAX = (\d+)', PATCH).group(1))
        for key, words in saturn_words.GAMES.items():
            with self.subTest(words.game):
                self.assertRegex(key, r'^[0-9a-f]{64}$')
                self.assertTrue(0x06000000 <= words.start and words.start + words.size <= 0x06100000)
                self.assertEqual((words.start | words.size) & 15, 0)
                self.assertTrue(0 < words.size <= most)
                self.assertTrue(words.game and words.what)

    def test_a_game_not_listed_asks_for_nothing(self):
        self.assertIsNone(saturn_words.own_words(b'another program'))
        self.assertEqual(saturn_words.config(None), '')

    def test_a_listed_game_asks_its_engine(self):
        words = saturn_words.OwnWords('a game', 0x06049600, 0x650, 'its matrices')
        self.assertEqual(saturn_words.config(words), '#define RR_SATURN_OWN_WORDS "0x06049600", "1616"\n')

    def test_the_report_names_the_difference_only_when_the_run_had_it(self):
        self.assertEqual(saturn_limits.assumptions('held_draws count=0 field=0\n'), [])
        found, = saturn_limits.assumptions('own_words from=06049600 bytes=1616\n')
        self.assertEqual((found['id'], found['first_address'], found['bytes'], found['status']), ('sh2_own_words', '06049600', 1616, 'a known difference'))
        self.assertIn('1616 bytes from 06049600', saturn_limits.assumption_in_words(found))
        self.assertIn('not the same', saturn_limits.assumption_in_words(found))


if __name__ == '__main__':
    unittest.main()
