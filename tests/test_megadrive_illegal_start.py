"""A cartridge that starts through the illegal-instruction exception of its first word (megadrive.illegal_start).

Authored images only: the vectors and a few words, no byte of any game."""
import unittest

from retrorecomp import megadrive, megadrive_bus
from retrorecomp.core import ConversionError

REFUSED_STACK, REFUSED_ENTRY = 'reset stack is an odd address', 'not a valid ROM entry'


class Image:
    def __init__(self, data):
        self.data = data


def image(ssp=0x444E4C44, pc=0, illegal=0x200, size=0x1000, others=0x200):
    data = bytearray(size)
    for offset in range(8, 0x100, 4):
        data[offset:offset + 4] = others.to_bytes(4, 'big')
    data[0:4] = ssp.to_bytes(4, 'big')
    data[4:8] = pc.to_bytes(4, 'big')
    data[0x10:0x14] = illegal.to_bytes(4, 'big')
    return Image(bytes(data))


class IllegalStartTests(unittest.TestCase):
    def test_the_program_starts_at_the_illegal_instruction_vector(self):
        found = megadrive.vectors(image(illegal=0x300))
        self.assertEqual((found['entry'], found['ssp'], found['illegal_start']), (0x300, 0x444E4C44, True))
        self.assertIn(0x300, found['roots'])
        self.assertNotIn(0, found['roots'])

    def test_every_neg_w_of_an_address_register_is_that_instruction(self):
        for word in range(0x4448, 0x4450):
            self.assertEqual(megadrive.illegal_start(image(ssp=word << 16).data), 0x200, hex(word))

    def test_any_other_first_word_is_refused_as_before(self):
        # NEG.W D0 and NEG.W (A0) are instructions; the others are not the reviewed case.
        for word in (0x4440, 0x4447, 0x4450, 0x4408, 0x4488, 0x4E71):
            with self.subTest(word=hex(word)), self.assertRaisesRegex(ConversionError, REFUSED_ENTRY):
                megadrive.vectors(image(ssp=word << 16 | 0x4C44))
        # ILLEGAL ($4AFC) as the high word is not the reviewed case either: the reset vector 0 is what is refused.
        with self.assertRaisesRegex(ConversionError, REFUSED_ENTRY):
            megadrive.vectors(image(ssp=0x4AFC4C44))

    def test_an_odd_stack_or_a_bad_vector_is_refused(self):
        with self.assertRaisesRegex(ConversionError, REFUSED_STACK):
            megadrive.vectors(image(ssp=0x444E4C45))
        for bad in (dict(illegal=0), dict(illegal=0x1FE), dict(illegal=0x201), dict(illegal=0x1000), dict(illegal=0xFF0000)):
            with self.subTest(**bad), self.assertRaisesRegex(ConversionError, REFUSED_ENTRY):
                megadrive.vectors(image(**bad))

    def test_the_refusal_of_a_bad_entry_gives_its_numbers(self):
        # A player's report had only the sentence: the next one says which vector, and how long the cartridge is.
        with self.assertRaisesRegex(ConversionError, r'reset vector \$000301, 4096 bytes') as caught:
            megadrive.vectors(image(ssp=0xFFFE00, pc=0x301))
        self.assertIn(REFUSED_ENTRY, str(caught.exception))

    def test_a_reset_pc_other_than_zero_is_an_ordinary_cartridge(self):
        # Its stack is then a value the program loads again before it uses it, or not: the test runs say which.
        with self.assertRaisesRegex(ConversionError, REFUSED_ENTRY):
            megadrive.vectors(image(pc=2))
        for pc in (8, 0x200):
            found = megadrive.vectors(image(pc=pc))
            self.assertEqual((found['entry'], found['ssp'], 'illegal_start' in found), (pc, 0x444E4C44, False))
        with self.assertRaisesRegex(ConversionError, REFUSED_ENTRY):
            megadrive.vectors(image(ssp=0xFFFE00))
        self.assertNotIn('illegal_start', megadrive.vectors(image(ssp=0xFFFE00, pc=0x200)))

    def test_the_game_starts_in_the_state_the_exception_leaves(self):
        line = '        uint32_t entry = m68k_read32(4) & 0xFFFFFFu;   /* 68K reset vector */\n'
        adapted = megadrive_bus.illegal_start(line)
        taken, ordinary = adapted.split('#else\n')
        self.assertTrue(taken.startswith('#ifdef RR_MD_ILLEGAL_START\n'))
        for statement in ('entry = RR_MD_ENTRY;', 'g_cpu.A[7] -= 6;',
                          'g_audio_cycle_counter += 34u; g_cycle_accumulator += 34u;'):
            self.assertIn(statement, taken)
        self.assertEqual(ordinary, line + '#endif\n')


if __name__ == '__main__':
    unittest.main()
