"""The jumps to ARM code, the full call-return stack the thread switches and the CPSR's mode bits of the generated code against the interpreter (tools/gba_dispatch_selftest.py), when the pinned engine
and a compiler are there. No ROM, no BIOS of the player."""
import importlib.util
import tempfile
import unittest
from pathlib import Path

from retrorecomp import gba_engine, gba_patches

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('gba_dispatch_selftest', ROOT / 'tools' / 'gba_dispatch_selftest.py')
tool = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(tool)


class PatchSetTests(unittest.TestCase):
    def test_the_patches_of_the_four_rules_are_carried(self):
        carried = {rule: sum(note.startswith(mark) for *_, note in gba_patches.PATCHES) for rule, mark in tool.MARKS.items()}
        self.assertEqual(carried, {'alignment': 10, 'stack': 9, 'switch': 9, 'mode': 2})


class EngineTests(unittest.TestCase):
    def test_the_generated_code_runs_as_the_interpreter_does(self):
        if not (gba_engine.checkout_path() / 'CMakeLists.txt').is_file():
            self.skipTest('the pinned engine is not cached on this machine')
        from retrorecomp.core import toolchain
        try:
            toolchain()
        except Exception as error:      # no compiler in this installation
            self.skipTest(f'no C toolchain: {error}')
        with tempfile.TemporaryDirectory() as folder:
            code, output = tool.build_and_run(Path(folder))
        self.assertEqual(code, 0, output)
