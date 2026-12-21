"""The numbers two converters compare before they play, in one table (review of 20 December 2026, N15).

Each number lives with its format. What this file adds is the rule that ties them: a change of a format raises its number, and
a format whose number is compared nowhere raises the one that is. A number that moves fails here until its row says so, with
the release that moved it in mind: two versions that differ do not meet.
"""
import importlib
import unittest

# module, constant, value, where another value is refused, what raises it
NUMBERS = (
    ('handshake', 'PROTO', 4, 'the first message: « update Retro-Recomp on both PCs »', 'the handshake, the sealing of frames and datagrams'),
    ('control', 'LOBBY_VERSION', 8, 'the roster: « update Retro-Recomp on both PCs »', 'a message of the control stream; input_records.PROTO'),
    ('datagram', 'PROTO', 4, 'nowhere in words: the datagram is dropped', 'the head of a match datagram: raise handshake.PROTO with it'),
    ('input_records', 'PROTO', 5, 'nowhere: it does not travel', 'the body of a match datagram: raise control.LOBBY_VERSION with it'),
    ('session_pipe', 'ABI', 11, 'the game and its own converter, at HELLO; the image of a late join', 'the pipe between them (moves every stamp)'),
    ('nearby', 'VERSION', 1, 'the packet is dropped', 'a search or a call nearby'),
    ('ping_probe', 'VERSION', 1, 'the probe is dropped', 'the probe of a Public room'),
    ('online_list', 'VERSION', 1, 'the window: « a newer version »', 'the list and the asks (the site has the same number)'),
    ('internet_key', 'VERSION', 1, 'the key is « from another version »', 'the bytes of an RR2 key'),
    ('internet_key', 'VERSION_V6', 2, 'the same (up to 1.15.6: every key of IPv6 alone)', 'the bytes of an RR2 key'),
)
# The numbers compared nowhere, with the one that stands for them at the moment both were last raised.
TOGETHER = {('input_records', 'PROTO', 5): ('control', 'LOBBY_VERSION', 8), ('datagram', 'PROTO', 4): ('handshake', 'PROTO', 4)}


class ProtocolNumberTests(unittest.TestCase):
    def test_every_number_is_the_one_of_the_table(self):
        for module, name, value, refused, raised_by in NUMBERS:
            found = getattr(importlib.import_module(f'retrorecomp.netplay.{module}'), name)
            self.assertEqual(found, value, f'{module}.{name} moved ({raised_by}; another value: {refused}): update its row, and TOGETHER')

    def test_a_number_nobody_compares_moves_with_one_that_is(self):
        rows = {row[:3] for row in NUMBERS}
        self.assertEqual({row[:3] for row in NUMBERS if row[3].startswith('nowhere')}, set(TOGETHER))
        for silent, spoken in TOGETHER.items():
            self.assertLessEqual({silent, spoken}, rows, f'{silent[0]}.{silent[1]} moved without {spoken[0]}.{spoken[1]}')


if __name__ == '__main__':
    unittest.main()
