"""The neutral chip modules of the arcade boards (native/upd7759, native/rf5c68, native/ym_opn, native/sega_arcade): their checks run when a
C compiler is available, and the pins they share with the CPS-1 stay the same."""
import contextlib
import importlib.util
import io
from pathlib import Path
import unittest

from retrorecomp import cps1_build, ym_opm, ym_opn

ROOT = Path(__file__).resolve().parents[1]


class ArcadeChipTests(unittest.TestCase):
    def run_tool(self, name):
        try:
            from retrorecomp.core import toolchain
            toolchain()
        except Exception as error:      # no compiler in this installation
            self.skipTest(f'no C toolchain: {error}')
        spec = importlib.util.spec_from_file_location(name, ROOT / 'tools' / (name + '.py'))
        tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tool)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = tool.main()
        self.assertEqual(code, 0, output.getvalue())

    def test_the_upd7759(self):
        self.run_tool('upd7759_selftest')

    def test_the_rf5c68_and_the_315_5296(self):
        self.run_tool('sega_chips_selftest')

    def test_the_315_5195_and_the_picture_of_the_16_bit_boards(self):
        self.run_tool('sega16_selftest')

    def test_the_encrypted_processors_and_the_8051(self):
        self.run_tool('sega_protection_selftest')

    def test_the_ym3438(self):
        if not (ROOT / '.deps/ymfm').is_dir():
            self.skipTest('ymfm is not here: a conversion of an arcade game fetches it')
        self.run_tool('ym_opn_selftest')

    def test_the_ym2151_text_is_the_cps1s(self):
        ymfm = ROOT / '.deps/ymfm/src'
        if not ymfm.is_dir():
            self.skipTest('ymfm is not here: a conversion of an arcade game fetches it')
        self.assertEqual(ym_opm.YMFM_FILES, cps1_build.YMFM_FILES)
        code = lambda text: [line for line in text.splitlines() if not line.strip().startswith('// Retro-Recomp')]
        for name in ym_opm.YMFM_FILES:
            original = (ymfm / name).read_text(encoding='utf-8')
            with self.subTest(name=name):
                self.assertEqual(code(ym_opm.ymfm_text(name, original)), code(cps1_build.ymfm_source(name, original)))

    def test_one_ymfm_revision_for_both_chips(self):
        self.assertEqual((ym_opm.REVISION, ym_opn.REVISION), (cps1_build.YMFM_REVISION,) * 2)


if __name__ == '__main__':
    unittest.main()
