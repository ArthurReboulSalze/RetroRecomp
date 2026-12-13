"""The Sega 32X adapter: the boot programs written here, and the board's checks on an authored cartridge. No ROM, no firmware."""
import importlib.util
import tempfile
import unittest
from pathlib import Path

from retrorecomp import s32x_board, sh2_core, sh2_decode

ROOT = Path(__file__).resolve().parents[1]
ROM = bytes(0x18E) + b'\x00\x01' + bytes(0x14) + (0x3FF).to_bytes(4, 'big') + bytes(0x58) + b'\x01\x02' * 0x200      # summed from $200 to $3FF


class BootTests(unittest.TestCase):
    def test_the_sizes_are_the_machines(self):
        self.assertEqual([len(image) for image in (s32x_board.master(ROM), s32x_board.slave(), s32x_board.vectors())], [2048, 1024, 256])

    def test_the_sum_stops_where_the_header_says_and_is_none_for_a_header_without_one(self):
        self.assertEqual(s32x_board.summed_words(ROM), 0x100)
        self.assertEqual(s32x_board.summed_words(ROM[:0x18E] + bytes(2) + ROM[0x190:]), 0)
        self.assertEqual(s32x_board.summed_words(ROM[:0x300]), 0x80)
        self.assertEqual(s32x_board.summed_words(ROM[:0x100] + bytes(0x100)), 0)

    def test_the_programs_are_sh2_code_from_the_reset_to_the_jump(self):
        for image in (s32x_board.master(ROM), s32x_board.slave()):
            at, jump = int.from_bytes(image[:4], 'big'), 0x442B
            names = []
            while True:
                word = int.from_bytes(image[at:at + 2], 'big')
                names.append(sh2_decode.decode(word))
                self.assertIsNotNone(names[-1], f'{at:x}: {word:04x}')
                if word == jump:
                    break
                at += 2
            self.assertLess(len(names), 96)

    def test_the_two_programs_never_share_an_address(self):
        """A conversion keeps one word an address for both SH-2."""
        master, slave = s32x_board.master(ROM), s32x_board.slave()
        self.assertLessEqual(len(master.rstrip(bytes(1))), int.from_bytes(slave[:4], 'big'))

    def test_the_68000_vectors(self):
        table = s32x_board.vectors()
        self.assertEqual(int.from_bytes(table[:8], 'big'), 0x880200)
        self.assertEqual(int.from_bytes(table[0x78:0x7C], 'big'), 0x880200 + 6 * 29)
        self.assertEqual(table[0xC0:0xC2] + table[-2:], b'\x4e\x75\x4e\x75')

    def test_the_images_do_not_change_by_themselves(self):
        self.assertEqual(s32x_board.master(ROM), s32x_board.master(ROM))
        self.assertNotIn(b'SEGA', s32x_board.master(ROM) + s32x_board.slave() + s32x_board.vectors())


class CompiledTests(unittest.TestCase):
    def test_the_board_on_an_authored_cartridge(self):
        from retrorecomp.core import toolchain
        if not sh2_core.present():
            self.skipTest('the pinned SH-2 core is not in .deps (the self-test fetches it)')
        try:
            toolchain()
        except Exception as error:      # no compiler in this installation
            self.skipTest(f'no C toolchain: {error}')
        spec = importlib.util.spec_from_file_location('s32x_board_selftest', ROOT / 'tools' / 's32x_board_selftest.py')
        tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tool)
        with tempfile.TemporaryDirectory() as folder:
            answers, wrong = tool.run_checks(Path(folder))
        self.assertEqual(wrong, [])
        self.assertGreater(answers, 80)


if __name__ == '__main__':
    unittest.main()
