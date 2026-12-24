"""PlayStation memory cards put together (retrorecomp/psx_cards.py): synthetic cards only."""
from pathlib import Path
import os
import tempfile
import unittest

from retrorecomp import psx_cards
from retrorecomp.psx_cards import BLOCK, Save


def card_with(*saves_):
    card = bytearray(psx_cards.blank())
    for save in saves_:
        assert psx_cards._put(card, save)
    return bytes(card)


def save(name, blocks=1, fill=1):
    return Save(name, blocks * BLOCK, tuple(bytes([fill + i]) * BLOCK for i in range(blocks)))


class CardsTests(unittest.TestCase):
    def test_a_blank_card_reads_and_holds_nothing(self):
        card = psx_cards.blank()
        self.assertTrue(psx_cards.valid(card))
        self.assertEqual(psx_cards.saves(card), [])

    def test_saves_of_both_discs_go_into_one_card(self):
        one = card_with(save('BASLUS-00379GDI', 1, 1))
        two = card_with(save('BASLUS-00410NOD', 2, 5))
        merged = psx_cards.merge([('disc1.mcr', one, 10.0), ('disc2.mcr', two, 20.0)])
        self.assertEqual(sorted(s.name for s in psx_cards.saves(merged.card)), ['BASLUS-00379GDI', 'BASLUS-00410NOD'])
        nod = next(s for s in psx_cards.saves(merged.card) if s.name.endswith('NOD'))
        self.assertEqual(nod.data, save('BASLUS-00410NOD', 2, 5).data)       # its two blocks, chained in order
        self.assertEqual(merged.left, [])

    def test_the_same_save_twice_is_put_in_once_and_the_newer_wins(self):
        same = save('BASCUS-94163FF7-S01', 1, 3)
        merged = psx_cards.merge([('a', card_with(same), 1.0), ('b', card_with(same), 2.0)])
        self.assertEqual(len(psx_cards.saves(merged.card)), 1)
        self.assertEqual(merged.left, [])
        older, newer = save('BASCUS-94163FF7-S01', 1, 3), save('BASCUS-94163FF7-S01', 1, 9)
        merged = psx_cards.merge([('disc1.mcr', card_with(older), 5.0), ('disc2.mcr', card_with(newer), 6.0)])
        self.assertEqual(psx_cards.saves(merged.card)[0].data, newer.data)
        self.assertEqual(merged.left, [('disc1.mcr', 'BASCUS-94163FF7-S01', 'an older copy of a save the new card holds')])
        merged = psx_cards.merge([('disc1.mcr', card_with(newer), 7.0), ('disc2.mcr', card_with(older), 6.0)])
        self.assertEqual(psx_cards.saves(merged.card)[0].data, newer.data)
        self.assertEqual(merged.left, [('disc2.mcr', 'BASCUS-94163FF7-S01', 'an older copy of a save the new card holds')])

    def test_what_does_not_fit_stays_and_is_named(self):
        full = card_with(save('FULL', 14, 1))
        merged = psx_cards.merge([('disc1.mcr', full, 1.0), ('disc2.mcr', card_with(save('BIG', 2, 40)), 2.0)])
        self.assertEqual([s.name for s in psx_cards.saves(merged.card)], ['FULL'])
        self.assertEqual(merged.left, [('disc2.mcr', 'BIG', 'no room left on the new card')])

    def test_a_newer_copy_that_does_not_fit_leaves_the_older_one(self):
        one = card_with(save('GAME', 1, 1), save('OTHER', 14, 20))
        merged = psx_cards.merge([('disc1.mcr', one, 1.0), ('disc2.mcr', card_with(save('GAME', 3, 60)), 2.0)])
        self.assertEqual(merged.card, one)
        self.assertEqual(merged.left, [('disc2.mcr', 'GAME', 'no room left on the new card')])

    def test_an_unreadable_card_is_skipped_and_none_is_nothing(self):
        self.assertIsNone(psx_cards.merge([('x', b'junk', 1.0)]))
        merged = psx_cards.merge([('x', b'junk', 1.0), ('disc2.mcr', card_with(save('NOD')), 2.0)])
        self.assertEqual([s.name for s in psx_cards.saves(merged.card)], ['NOD'])

    def test_files_old_cards_untouched_and_a_card_never_written_over(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            one, two = folder / 'Game-aaaaaaaaaaaa.mcr', folder / 'Game (2)-bbbbbbbbbbbb.mcr'
            one.write_bytes(card_with(save('GDI')))
            two.write_bytes(card_with(save('NOD', 1, 7)))
            before = one.read_bytes(), two.read_bytes()
            target = folder / 'Game-cccccccccccc.mcr'
            merged = psx_cards.merge_files([one, two], target)
            self.assertEqual(sorted(s.name for s in psx_cards.saves(target.read_bytes())), ['GDI', 'NOD'])
            self.assertEqual((one.read_bytes(), two.read_bytes()), before)
            self.assertEqual(len(merged.taken), 2)
            target.write_bytes(psx_cards.blank())
            self.assertIsNone(psx_cards.merge_files([one, two], target))          # its own card exists: never written over
            self.assertEqual(psx_cards.saves(target.read_bytes()), [])


if __name__ == '__main__':
    unittest.main()
