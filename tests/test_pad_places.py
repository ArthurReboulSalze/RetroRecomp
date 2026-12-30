"""The default pads by place (HOST_KIT D73): what each adapter's table says, read in its source, and which CPS sets have six buttons.

SDL's letters are the places of an Xbox pad: A at the bottom, B on the right, X on the left, Y at the top. The kit's part (which pad
is in hand, what a player bound) is checked with virtual pads by tools/hostkit_players_selftest.py.
"""
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
ADAPTERS = ROOT / 'native/hostkit/adapters'
PLACE = {'A': 'bottom', 'B': 'right', 'X': 'left', 'Y': 'top', 'LEFTSHOULDER': 'L1', 'RIGHTSHOULDER': 'R1'}
MEGA_DRIVE = {'A': ('left', 'bottom'), 'B': ('bottom', 'right'), 'C': ('right', 'left')}
SIX = {**MEGA_DRIVE, 'X': ('L1', 'top'), 'Y': ('top', 'L1'), 'Z': ('R1', None)}


def table(name: str, after: str = '', end: str = '') -> dict:
    """{control: (place, former place or None)} of an adapter's buttons, those of player 1 (every player's are asked to be alike)."""
    text = (ADAPTERS / name).read_text(encoding='utf-8')
    text = text[text.index(after):] if after else text
    text = text[:text.index(end)] if end else text
    rows = {}
    for row in re.finditer(r'\{"[^"]+", L"([\w ]+)", [^,]+, RRHK_FACE,.*', text):
        line = row[0]
        former = re.search(r'RRHK_FORMER_PAD\(SDL_CONTROLLER_BUTTON_(\w+)\)', line)
        pads = set(re.findall(r'SDL_CONTROLLER_BUTTON_(\w+)', line[:former.start()] if former else line))
        assert len(pads) <= 1, line
        for pad in pads:
            rows[row[1]] = (PLACE[pad], PLACE[former[1]] if former else None)
    return rows


class PadPlaces(unittest.TestCase):
    def test_super_nintendo_and_nes(self):
        self.assertEqual(table('rrhk_snes.c'), {'A': ('right', 'bottom'), 'B': ('bottom', 'right'), 'X': ('top', 'left'), 'Y': ('left', 'top')})
        self.assertEqual(table('rrhk_nes.c'), {'A': ('right', 'bottom'), 'B': ('bottom', 'right')})

    def test_the_handhelds_have_the_same_places(self):
        for name in ('rrhk_gb.inc', 'rrhk_gba.c'):
            self.assertEqual(table(name), {'A': ('right', None), 'B': ('bottom', None)}, name)

    def test_the_sega_pads(self):
        self.assertEqual(table('rrhk_md.c', '#if RR_MD_SIX_BUTTONS', '#else'), SIX)
        self.assertEqual(table('rrhk_md.c', '#else\nenum { A, B, C, START'), MEGA_DRIVE)
        self.assertEqual(table('rrhk_megacd.c'), SIX)
        # the Saturn's stood elsewhere before (C on R1, Z on L1); its L and R are the triggers, which are no button
        self.assertEqual(table('rrhk_saturn.c'), {'A': ('left', 'bottom'), 'B': ('bottom', 'right'), 'C': ('right', 'R1'), 'X': ('L1', 'left'), 'Y': ('top', None),
                                                  'Z': ('R1', 'L1')})

    def test_the_cd32(self):
        for name, after in (('rrhk_cd32.c', 'cd_actions[ACTIONS]'), ('rrhk_amiga.inc', 'a_cd32_actions[A_CD32_ACTIONS]')):
            found = table(name, after)
            self.assertEqual((found['Yellow'], found['Green']), (('top', 'left'), ('left', 'top')), name)
            self.assertEqual({places[0] for places in list(found.values())[:4]}, {'bottom', 'right', 'left', 'top'}, name)

    def test_the_cps_pages(self):
        plain = table('rrhk_cps1.c', 'RrhkAction actions[ACTIONS]', 'six_actions')
        self.assertEqual(list(plain.values()), [(place, None) for place in ('bottom', 'right', 'left', 'top', 'L1', 'R1')])
        self.assertEqual(table('rrhk_cps1.c', 'six_actions[ACTIONS]'), {
            'B1': ('left', 'bottom'), 'B2': ('top', 'right'), 'B3': ('L1', 'left'), 'B4': ('bottom', 'top'), 'B5': ('right', 'L1'), 'B6': ('R1', None)})

    def test_a_moved_page_gives_each_button_its_own_place(self):
        """No two buttons of a page share a place, by the new table and by the former one."""
        for name, rows in (('md', SIX), ('saturn', table('rrhk_saturn.c')), ('snes', table('rrhk_snes.c')), ('cps', table('rrhk_cps1.c', 'six_actions[ACTIONS]'))):
            for places in ([new for new, _ in rows.values()], [former or new for new, former in rows.values()]):
                self.assertEqual(len(places), len(set(places)), name)


class SixButtonSets(unittest.TestCase):
    """The rule of rrhk_cps1.c's six_buttons(): buttons 1 to 6 of player 1 in the game's input table."""

    @classmethod
    def setUpClass(cls):
        from retrorecomp.cps1_build import input_table
        cls.six, cls.fewer = {}, {}
        for board in ('cps1', 'cps2'):
            for game in json.loads((ROOT / f'assets/{board}-catalogue.json').read_text(encoding='utf-8'))['games']:
                try:
                    actions = {action for _, _, action, player in input_table(game) if player == 1}
                except ValueError:      # a set without a player's control
                    continue
                (cls.six if set(range(6)) <= actions else cls.fewer)[game['set']] = game

    def test_the_fighters_have_six(self):
        for name in ('sf2', 'sf2ce', 'sf2hf', 'sf2rb', 'ssf2', 'ssf2t', 'dstlk', 'vsav', 'xmcota', 'mshvsf', 'mvsc', 'sfa3', 'hsf2', 'ringdest', 'smbomb', 'sfzch'):
            self.assertIn(name, self.six)

    def test_the_others_do_not_move(self):
        """Slam Masters on the CPS-1 (three buttons), Cyberbots and the Dungeons & Dragons games (four), the puzzle, action and shooting games."""
        for name in ('slammast', 'mbombrd', 'cybots', 'ddtod', 'ddsom', 'spf2t', 'sgemf', 'mpang', 'pzloop2', 'pang3', 'ffight', 'strider', 'ghouls', 'dino', 'punisher',
                     'avsp', 'armwar', '19xx', 'qndream', 'forgottn', 'csclub'):
            self.assertIn(name, self.fewer)

    def test_a_clone_goes_with_its_parent(self):
        for name, game in {**self.six, **self.fewer}.items():
            parent = game.get('parent')
            if parent in self.six or parent in self.fewer:
                self.assertEqual(name in self.six, parent in self.six, f'{name} and {parent}')


if __name__ == '__main__':
    unittest.main()
