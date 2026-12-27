import unittest

from retrorecomp.nes_refusal import explain, header_numbers


def header(*fields: int) -> bytes:
    return bytes([0x4E, 0x45, 0x53, 0x1A, *fields]).ljust(16, b'\0')


class NesRefusalTests(unittest.TestCase):
    def test_a_mapper_the_engine_refuses_is_named(self):
        said = explain('Commande interrompue (1).\n[cyc] unsupported mapper 188; see runner/cyc/MAPPERS.md')
        self.assertIn('Karaoke', said)
        self.assertIn('mapper 6', explain('[cyc] unsupported mapper 6; see x').lower())
        self.assertEqual(explain('[cyc] unsupported mapper 999; see x'), 'Mapper 999 is not supported by this version.')

    def test_a_copier_image_and_an_undocumented_board_are_named_on_both_paths(self):
        # The engine looks at the header's fields before it looks for the board: most of these numbers come by the second line.
        for number, word in ((6, 'Magic Card'), (8, 'Magic Card'), (17, 'Magic Card'), (547, 'no public documentation'), (268, 'multicart')):
            for line in (f'[cyc] unsupported mapper {number}; see runner/cyc/MAPPERS.md',
                         f'[cyc] unsupported cartridge metadata for mapper {number} submapper 1',
                         f'[cyc] unsupported cartridge metadata for mapper {number} submapper 0'):
                with self.subTest(line=line):
                    said = explain(line, header(2, 1))
                    self.assertTrue(said.startswith(f'Mapper {number} '), said)
                    self.assertIn(word, said)

    def test_a_refused_submapper_is_named_and_any_other_combination_carries_the_header_numbers(self):
        self.assertIn('Nantettatte', explain('[cyc] unsupported cartridge metadata for mapper 68 submapper 1'))
        # NES 2.0: PRG 8 x 16 KiB, CHR 16 x 8 KiB, PRG NVRAM 8 KiB (0x70 -> 64 << 7), CHR RAM 8 KiB beside CHR ROM.
        data = header(8, 16, 0x12, 0x08, 0x00, 0x00, 0x70, 0x07, 0x00)
        said = explain('[cyc] unsupported cartridge metadata for mapper 1 submapper 0', data)
        self.assertIn('mapper 1, submapper 0', said)
        self.assertIn('PRG NVRAM 8192 bytes', said)
        self.assertIn('CHR RAM 8192 bytes', said)
        self.assertIn('battery yes', said)

    def test_the_header_numbers_of_an_ines_header_and_of_garbage(self):
        self.assertEqual(header_numbers(header(2, 1, 0x09, 0x00)),
                         'iNES header: PRG 32 KiB, CHR 8 KiB, flags 09 00, four-screen yes.')
        self.assertEqual(header_numbers(b'not a header at all'), '')

    def test_other_failures_are_left_alone(self):
        self.assertIsNone(explain('a compiler error that has nothing to do with a board'))


if __name__ == '__main__':
    unittest.main()
