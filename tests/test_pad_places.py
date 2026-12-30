"""The default pad of the Nintendo consoles, by place (HOST_KIT D73): what each adapter's table says, read in its source.

SDL's letters are the places of an Xbox pad: A at the bottom, B on the right, X on the left, Y at the top. The kit's part (which pad
is in hand, what a player bound) is checked with virtual pads by tools/hostkit_players_selftest.py.
"""
from pathlib import Path
import re
import unittest

ADAPTERS = Path(__file__).resolve().parents[1] / 'native/hostkit/adapters'
PLACE = {'A': 'bottom', 'B': 'right', 'X': 'left', 'Y': 'top'}


def table(name: str) -> dict:
    """{control: ([place for each player], former letter or None)} of the four face buttons of an adapter."""
    text = (ADAPTERS / name).read_text(encoding='utf-8')
    rows = {}
    for line in text.splitlines():
        row = re.match(r'\s*\{"[^"]+", L"(\w+)", [^,]+, RRHK_FACE,', line)
        pads = re.search(r'\{(SDL_CONTROLLER_BUTTON_[ABXY](?:, SDL_CONTROLLER_BUTTON_[ABXY])*)\}', line)
        if row and pads:
            former = re.search(r'RRHK_FORMER_PAD\(SDL_CONTROLLER_BUTTON_([ABXY])\)', line)
            rows[row[1]] = ([PLACE[letter] for letter in re.findall(r'BUTTON_([ABXY])', pads[1])], former and former[1])
    return rows


class PadPlaces(unittest.TestCase):
    def test_super_nintendo(self):
        self.assertEqual(table('rrhk_snes.c'), {'A': (['right'] * 2, 'A'), 'B': (['bottom'] * 2, 'B'), 'X': (['top'] * 2, 'X'), 'Y': (['left'] * 2, 'Y')})

    def test_nes(self):
        self.assertEqual(table('rrhk_nes.c'), {'A': (['right'] * 2, 'A'), 'B': (['bottom'] * 2, 'B')})

    def test_the_handhelds_have_the_same_places(self):
        for name in ('rrhk_gb.inc', 'rrhk_gba.c'):
            self.assertEqual(table(name), {'A': (['right'], None), 'B': (['bottom'], None)}, name)


if __name__ == '__main__':
    unittest.main()
