"""The X68000's keyboard table: which scan codes each host key sends (native/x68000_machine/input.c), one key at a time.

The scan codes are the machine's own: the main keys 0x01 to 0x3e, the numeric keypad 0x3f to 0x51, XF1 to XF5 0x55 to 0x59.
"""
import unittest

from tests.x68000_base_harness import GEOLITH, MACHINE, build_and_run

KEY_0, UNDERSCORE, XF = 'key48', 'key95', ('key294', 'key295', 'key296', 'key313', 'key319')


class KeyboardTableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.build, cls.cases = build_and_run('x68000_keyboard_harness.c', [], includes=[GEOLITH / 'libretro', MACHINE])

    @classmethod
    def tearDownClass(cls):
        cls.build.cleanup()

    def test_a_host_key_is_one_key_of_the_machine(self):
        several = {name: case for name, case in self.cases.items() if name.startswith('key') and ',' in case['make']}
        self.assertEqual(several, {})
        for name, case in self.cases.items():
            if name.startswith('key'):
                self.assertEqual(case['make'], case['break'], name)

    def test_zero_and_underscore_are_two_keys(self):
        self.assertEqual((self.cases[KEY_0]['make'], self.cases[UNDERSCORE]['make']), ('0b', '34'))

    def test_xf1_to_xf5_have_host_keys_and_leave_the_others_alone(self):
        self.assertEqual([self.cases[name]['make'] for name in XF], ['55', '56', '57', '58', '59'])
        self.assertEqual(self.cases['left_then_xf1'], {'make': '3b,55', 'break': '3b,55'})

    def test_the_keypad_is_reachable(self):
        keypad = [self.cases[f'key{key}']['make'] for key in (12, *range(256, 273))]
        self.assertEqual(keypad, ['3f', '4f', '4b', '4c', '4d', '47', '48', '49', '43', '44', '45', '51', '40', '41', '42', '46',
                                  '4e', '4a'])


if __name__ == '__main__':
    unittest.main()
