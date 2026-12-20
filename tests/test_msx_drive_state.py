"""An MSX quick state and the disk in drive A: its checks run when a C compiler is available (tools/msx_drive_state_selftest.py),
and the converter marks the states of a game of several disks (those of before are refused, a cartridge keeps its own)."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('msx_drive_state_selftest', ROOT / 'tools' / 'msx_drive_state_selftest.py')
selftest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(selftest)


class DriveStateTests(unittest.TestCase):
    def test_a_state_goes_back_on_its_own_disk(self):
        try:
            from retrorecomp.core import toolchain
            toolchain()
        except Exception as error:      # no compiler in this installation
            self.skipTest(f'no C toolchain: {error}')
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            result = selftest.run_checks(Path(folder))
        self.assertEqual(result['failed'], 0)
        self.assertGreaterEqual(result['passed'], 25)

    def test_only_a_game_of_several_disks_has_new_states(self):
        from retrorecomp.msx_conversion import state_binding
        guess = SimpleNamespace(mapper='none', base=0x4000, mirrored=False)
        one = state_binding(b'bios', guess, 'ntsc', 'msx2plus', 512)
        self.assertEqual(state_binding(b'bios', guess, 'ntsc', 'msx2plus', 512, disks=1), one)
        self.assertNotEqual(state_binding(b'bios', guess, 'ntsc', 'msx2plus', 512, disks=2), one)


if __name__ == '__main__':
    unittest.main()
