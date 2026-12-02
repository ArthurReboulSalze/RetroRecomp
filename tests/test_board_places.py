"""The neutral merge of the places interpreted instructions ran: what it keeps, and that it gives what the boards' own copies give."""
import copy
import random
import unittest

from retrorecomp import board_places, konami_machine, sys16_project


def seen(rng, sounds=('z80',)):
    """What a run may report; now and then a processor says nothing at all."""
    new = {'m68k': {'rows': [{'region': rng.randrange(3), 'offset': 2 * rng.randrange(4), 'words': rng.choice(('4e71', '7000')), 'times': rng.randrange(9)} for _ in range(rng.randrange(6))]}}
    for name in sounds:
        new[name] = {'rom': [rng.randrange(6) for _ in range(rng.randrange(5))], 'ram': [{'address': 0xf800 + rng.randrange(3), 'bytes': rng.choice(('00', '76'))} for _ in range(rng.randrange(5))]}
    return {name: part for name, part in new.items() if rng.random() < 0.9}


class MergeTests(unittest.TestCase):
    def test_a_place_is_kept_once_in_the_order_it_came(self):
        known, row = {}, {'region': 1, 'offset': 2, 'words': '4e71', 'times': 3}
        new = {'sub2': {'rows': [row, dict(row, times=8)]}, 'z80_2': {'rom': [7, 3, 7], 'ram': [{'address': 0xf800, 'bytes': '00'}]}}
        self.assertTrue(board_places.merge(known, new, ('main', 'sub2'), ('z80', 'z80_2')))
        self.assertFalse(board_places.merge(known, new, ('main', 'sub2'), ('z80', 'z80_2')))
        self.assertEqual(known, {'main': {'rows': []}, 'sub2': {'rows': [row]}, 'z80': {'rom': [], 'ram': []}, 'z80_2': {'rom': [7, 3], 'ram': [{'address': 0xf800, 'bytes': '00'}]}})
        self.assertIsNot(known['sub2']['rows'][0], row)

    def test_the_same_results_as_the_copies_it_replaces(self):
        for label, own in (('konami', konami_machine.merge), ('sys16', sys16_project.merge)):
            for seed in range(60):
                rng, mine, theirs = random.Random(seed), {}, {}
                for _ in range(5):
                    new = seen(rng)
                    before = copy.deepcopy(new)
                    self.assertEqual(board_places.merge(mine, new, ('m68k',)), own(theirs, new), (label, seed))
                    self.assertEqual((mine, new), (theirs, before), (label, seed))


if __name__ == '__main__':
    unittest.main()
