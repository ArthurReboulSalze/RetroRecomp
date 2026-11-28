"""The self-heal bridge against the force-interpreter (tools/gba_bridge_selftest.py), when the pinned engine and a compiler are there. No ROM, no BIOS."""
import importlib.util
import tempfile
import unittest
from pathlib import Path

from retrorecomp import gba_engine, gba_patches

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('gba_bridge_selftest', ROOT / 'tools' / 'gba_bridge_selftest.py')
tool = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(tool)


class PatchSetTests(unittest.TestCase):
    def test_the_bridge_patches_are_carried(self):
        self.assertEqual(sum(note.startswith(tool.FIX_MARK) for *_, note in gba_patches.PATCHES), 3)


class EngineTests(unittest.TestCase):
    def test_a_bridged_routine_runs_as_the_interpreter_runs_it(self):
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
