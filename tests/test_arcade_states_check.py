"""The damaged copies tools/arcade_states_check.py offers a converted game: each differs from the state, one a field of its header. No ROM."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import arcade_states_check as check


class DamagedCopies(unittest.TestCase):
    def test_every_copy_differs_and_every_field_of_the_header_is_hit(self):
        state = bytes(range(256)) * 4
        copies = check.damaged(state)
        self.assertEqual(len(copies), 15)
        self.assertNotIn(state, copies.values())
        flipped = {name: [at for at, (a, b) in enumerate(zip(state, copy)) if a != b] for name, copy in copies.items() if name.endswith('flipped')}
        self.assertEqual({name: at for name, at in flipped.items() if name != 'payload flipped'},
                         {f'{name} flipped': [at] for name, at in check.FIELDS.items()})
        self.assertTrue(flipped['payload flipped'][0] >= check.HEADER)

    def test_the_header_is_the_one_the_player_writes(self):
        source = (Path(__file__).resolve().parents[1] / 'native/console16_state.c').read_text(encoding='utf-8')
        self.assertIn(f'#define HEADER_BYTES {check.HEADER}', source)
        self.assertIn('memcpy(header+32,RR16_STATE_ROM,64); memcpy(header+96,RR16_STATE_ABI,64);', source)


if __name__ == '__main__':
    unittest.main()
