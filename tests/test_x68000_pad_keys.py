"""The X68000's reviewed pad keys of a game whose controls are keys (native/x68000_reference/pad_keys.json).

Pinball Pinball reads no joystick: its flippers are Z and « _ » (Arthur's play test, 7 December 2026). The list names, per exact disk
set, what each control of the pad presses by default; the converter writes it into the payload and rrhk_x68k.inc reads it at start
(its reader is checked in tests/x68000_controls_harness.c). No ROM is needed.
"""
import json
import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from retrorecomp.paths import ASSETS
from retrorecomp.x68000 import PAD_KEYS_LIST, listed_pad_keys
from retrorecomp.x68000_conversion import pad_keys_define

ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / 'native/hostkit/adapters/rrhk_x68k.inc'
PINBALL = '43a3bfac697a2a3a830c7fda556eba1876c3556083959effc5a7b852ea72971f'


def adapter_names():
    """The control names (x_actions and the six key rows) and the key labels (x_guest_keys) of the X68000's host table."""
    text = ADAPTER.read_text(encoding='utf-8')
    actions = re.search(r'x_actions\[X_ACTIONS\] = \{(.*?)RRHK_KEY_ACTIONS', text, re.S).group(1)
    controls = set(re.findall(r'\{"([^"]+)", L"', actions)) | {f'Key {n}' for n in range(1, 7)}
    table = re.search(r'x_guest_keys\[\] = \{(.*?)\};', text, re.S).group(1)
    labels = {json.loads(f'"{label}"') for label in re.findall(r'\{"((?:[^"\\]|\\.)*)", (?:NULL|")', table)}
    return controls, labels


class PadKeysListTests(unittest.TestCase):
    def test_the_shipped_list_names_controls_and_keys_the_adapter_has(self):
        data = json.loads((ASSETS / PAD_KEYS_LIST).read_text(encoding='utf-8'))
        self.assertEqual(data['schema'], 1)
        controls, labels = adapter_names()
        self.assertIn('Button A', controls)
        self.assertIn('_', labels)
        for identity, entry in data['games'].items():
            self.assertRegex(identity, r'^[0-9a-f]{64}$')
            self.assertEqual(set(entry), {'title', 'why', 'keys'})
            self.assertTrue(entry['keys'])
            self.assertLessEqual(set(entry['keys']), controls, entry['title'])
            self.assertLessEqual(set(entry['keys'].values()), labels, entry['title'])
            self.assertEqual(listed_pad_keys(SimpleNamespace(sha256=identity)), entry['keys'])

    def test_pinball_pinball_has_both_flippers_on_the_pad(self):
        keys = listed_pad_keys(SimpleNamespace(sha256=PINBALL))
        self.assertEqual((keys['Button A'], keys['Key 3']), ('Z', 'Z'))        # the left flippers: A and L1
        self.assertEqual((keys['Button B'], keys['Key 4']), ('_', '_'))        # the right flippers: B and R1
        self.assertEqual((keys['Key 1'], keys['Start']), ('SH', 'SPC'))        # the plunger on X; Start starts a game

    def test_only_plain_ascii_entries_of_a_readable_list_count(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            game = lambda value: SimpleNamespace(sha256=value * 64)
            with patch('retrorecomp.x68000.ASSETS', root):
                self.assertEqual(listed_pad_keys(game('a')), {})
                path = root / PAD_KEYS_LIST
                path.parent.mkdir(parents=True)
                path.write_text(json.dumps({'schema': 1, 'games': {
                    'a' * 64: {'title': 'Keys', 'why': '', 'keys': {'Button A': 'Z', 'Button B': 'é', 'Key\t1': 'X', 'Key 2': ''}},
                    'b' * 64: {'title': 'Odd', 'why': '', 'keys': ['Button A', 'Z']}}}), encoding='utf-8')
                self.assertEqual(listed_pad_keys(game('a')), {'Button A': 'Z'})
                self.assertEqual(listed_pad_keys(game('b')), {})
                self.assertEqual(listed_pad_keys(game('c')), {})
                path.write_text('not json', encoding='utf-8')
                self.assertEqual(listed_pad_keys(game('a')), {})

    def test_the_payload_line_is_a_c_string_of_tab_separated_lines(self):
        line = pad_keys_define({'Button A': 'Z', 'Button B': '_', 'Key 1': '\\', 'Key 2': '"'})
        prefix = '#define RR_X68K_PAD_KEYS '
        self.assertTrue(line.startswith(prefix))
        self.assertTrue(line.isascii() and '\n' not in line)
        self.assertEqual(json.loads(line[len(prefix):]), 'Button A\tZ\nButton B\t_\nKey 1\t\\\nKey 2\t"\n')


if __name__ == '__main__':
    unittest.main()
