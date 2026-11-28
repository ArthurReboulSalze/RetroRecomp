"""The three fixes carried from upstream mstan/gbarecomp (retrorecomp/gba_patches.py): the engine run of tools/gba_upstream_fixes_selftest.py when the
pinned engine and a compiler are there; always, that the patches are in the set. No ROM, no BIOS."""
import importlib.util
import tempfile
import unittest
from pathlib import Path

from retrorecomp import gba_engine, gba_patches

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('gba_upstream_fixes_selftest', ROOT / 'tools' / 'gba_upstream_fixes_selftest.py')
tool = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(tool)


class PatchSetTests(unittest.TestCase):
    def test_the_three_fixes_are_carried(self):
        notes = [note for *_, note in gba_patches.PATCHES]
        for mark in ('b8602ad22', 'c0f3e81ac', 'HALT wake'):
            self.assertTrue(any(mark in note for note in notes), mark)


class EngineTests(unittest.TestCase):
    def test_the_patched_engine_passes_the_checks(self):
        if not (gba_engine.checkout_path() / 'CMakeLists.txt').is_file():
            self.skipTest('the pinned engine is not cached on this machine')
        from retrorecomp.core import toolchain
        try:
            toolchain()
        except Exception as error:      # no compiler in this installation
            self.skipTest(f'no C toolchain: {error}')
        with tempfile.TemporaryDirectory() as folder:
            code, output = tool.build_and_run(Path(folder), True)
        self.assertEqual(code, 0, output)
        self.assertNotIn('FAIL', output)
