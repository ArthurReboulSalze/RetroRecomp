"""The sound Z80 of the arcade boards (retrorecomp/z80_boards.py): its declaration rules, and the checks of tools/z80_boards_selftest.py when a C
compiler and the pinned Geolith are here. The vectors run when their sample is cached (tools/fetch_z80_vectors.py): a test downloads nothing."""
import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from retrorecomp import z80_boards
from retrorecomp.z80_boards import BoardZ80

import z80_boards_selftest as selftest


class DeclarationTests(unittest.TestCase):
    def test_a_board_is_numbered_from_zero_and_its_ranges_lie_apart(self):
        self.assertEqual(len(z80_boards.check((BoardZ80(0), BoardZ80(1)))), 2)
        for wrong in ((), (BoardZ80(1),), (BoardZ80(0), BoardZ80(0)), (BoardZ80(0), BoardZ80(1), BoardZ80(2)),
                      (BoardZ80(0, swept=((0, 0x8000),), observed=((0x7fff, 0x9000),)),), (BoardZ80(0, swept=((4, 4),)),),
                      (BoardZ80(0, ram=((0xe000, 0x10001),)),), (BoardZ80(0, ram=((0xe000, 0xf000), (0xe800, 0x10000))),)):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                z80_boards.check(wrong)


class NativeTests(unittest.TestCase):
    def setUp(self):
        try:
            from retrorecomp.core import toolchain
            toolchain()
        except Exception as error:      # no compiler in this installation
            self.skipTest(f'no C toolchain: {error}')
        if not (ROOT / '.deps/geolith-libretro').is_dir():
            self.skipTest('Geolith is not here: a conversion of an arcade game fetches it')

    def run_part(self, part, *arguments):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            problems = part(*arguments)
        self.assertEqual(problems, [], output.getvalue())

    def test_the_paths_the_slices_and_the_states_agree_and_the_symbols_are_closed(self):
        with tempfile.TemporaryDirectory() as folder:
            self.run_part(selftest.board, Path(folder), 3, 400000)
            self.run_part(selftest.audit, Path(folder))

    def test_the_bodies_are_the_cps1s(self):
        with tempfile.TemporaryDirectory() as folder:
            self.run_part(selftest.same_bodies, Path(folder))

    def test_the_vectors(self):
        if not any((ROOT / '.deps/z80-vectors').glob('*.json')):
            self.skipTest('the Z80 vectors are not cached (tools/fetch_z80_vectors.py)')
        with tempfile.TemporaryDirectory() as folder:
            self.run_part(selftest.vectors, Path(folder))


if __name__ == '__main__':
    unittest.main()
