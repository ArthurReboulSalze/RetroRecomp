"""The saves of the arcade player: their checks run when a C compiler is available (tools/arcade_saves_selftest.py)."""
from pathlib import Path
import tempfile
import unittest

from tools import arcade_saves_selftest


class ArcadeSavesTests(unittest.TestCase):
    def test_the_pieces_of_a_cabinet_are_kept_whole_and_never_written_over(self):
        from retrorecomp.core import toolchain
        try:
            toolchain()
        except Exception as error:      # no compiler in this installation
            self.skipTest(f'no C toolchain: {error}')
        with tempfile.TemporaryDirectory() as folder:
            result = arcade_saves_selftest.run_checks(Path(folder))
        self.assertEqual(result['failed'], 0)
        self.assertGreaterEqual(result['passed'], 20)


if __name__ == '__main__':
    unittest.main()
