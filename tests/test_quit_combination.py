"""The pad's Quit combination is defined twice (1.15.2 coherence pass, #8): by the games (native/game_options.h: RR_OPTIONS_QUIT_PAD
held RR_COMBO_HOLD_MS, HOST_KIT D16 and D67) and by the front-end's wall (retrorecomp/front_end.py: L3 and R3 held QUIT_HOLD), which
learns it from the games. This test ties the two: the same two buttons, the same half second."""
import re
import unittest
from pathlib import Path

from retrorecomp import front_end

ROOT = Path(__file__).resolve().parent.parent
# SDL2's SDL_GameControllerButton, in its order: the bit of each button as native/player_gamepad.c reports it
SDL_BUTTONS = ('A', 'B', 'X', 'Y', 'BACK', 'GUIDE', 'START', 'LEFTSTICK', 'RIGHTSTICK', 'LEFTSHOULDER', 'RIGHTSHOULDER',
               'DPAD_UP', 'DPAD_DOWN', 'DPAD_LEFT', 'DPAD_RIGHT')
FRONT_NAMES = {'a': 'A', 'b': 'B', 'x': 'X', 'y': 'Y', 'back': 'BACK', 'start': 'START', 'l3': 'LEFTSTICK', 'r3': 'RIGHTSTICK',
               'lb': 'LEFTSHOULDER', 'rb': 'RIGHTSHOULDER', 'up': 'DPAD_UP', 'down': 'DPAD_DOWN', 'left': 'DPAD_LEFT',
               'right': 'DPAD_RIGHT'}


class QuitCombination(unittest.TestCase):
    def setUp(self):
        self.options = (ROOT / 'native' / 'game_options.h').read_text(encoding='utf-8')

    def test_the_front_ends_buttons_are_sdls(self):
        for name, sdl in FRONT_NAMES.items():
            self.assertEqual(front_end.BUTTONS[name], SDL_BUTTONS.index(sdl), name)

    def test_the_same_two_buttons(self):
        quit_pad = re.search(r'#define RR_OPTIONS_QUIT_PAD \((.*)\)\n', self.options).group(1)
        buttons = {SDL_BUTTONS.index(name) for name in re.findall(r'SDL_CONTROLLER_BUTTON_(\w+)', quit_pad)}
        self.assertEqual(buttons, {front_end.BUTTONS['l3'], front_end.BUTTONS['r3']})
        # the wall's own check holds those two
        source = (ROOT / 'retrorecomp' / 'front_end.py').read_text(encoding='utf-8')
        self.assertIn("both = 1 << BUTTONS['l3'] | 1 << BUTTONS['r3']", source)

    def test_the_same_hold(self):
        hold = int(re.search(r'#define RR_COMBO_HOLD_MS (\d+)', self.options).group(1))
        self.assertEqual(hold, round(front_end.QUIT_HOLD * 1000))
        # the games' Quit row holds that time with that combination
        row = re.search(r'\{\{L"quit_key0", L"quit_key1", L"quit_key2"\}, L"quit_pad", (\w+), \w+, (\w+),', self.options)
        self.assertEqual(row.groups(), ('RR_OPTIONS_QUIT_PAD', 'RR_COMBO_HOLD_MS'))


if __name__ == '__main__':
    unittest.main()
