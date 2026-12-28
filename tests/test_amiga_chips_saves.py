"""A last session of a floppy game on RR-Chips never goes over a newer saved disk: what the session says of its save folder (rr_amiga_saves_mark) is
what the host compares at the next start (native/hostkit/shell/rrhk_last_session.inc). The disks, the boot ROM and the game are written here."""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from tests.test_amiga_vamiga_display import PINNED, at_pin

ROOT = Path(__file__).resolve().parents[1]
SAVED = 'disk1.rrdisk'


def tools() -> bool:
    from retrorecomp.core import toolchain
    try:
        toolchain()
        return True
    except Exception:
        return False


@unittest.skipUnless(at_pin() and tools(), 'the pinned vAmiga (its Moira) or the build tools are not in this tree')
class SavedDiskTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from retrorecomp import amiga_vamiga_session
        from retrorecomp.core import run, toolchain
        from retrorecomp.platforms import build_executable, cmake_target_args
        spec = importlib.util.spec_from_file_location('rr_chips_floppy', ROOT / 'native/amiga_chips/check/floppy.py')
        floppy = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(floppy)
        cls.folder = Path(cls.enterClassContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True)))
        cls.install = floppy.install(cls.folder / 'install')
        moira = amiga_vamiga_session.adapt(PINNED.parent, cls.folder / 'vamiga') / 'Components/CPU/Moira'
        cmake, generator = toolchain()
        build = cls.folder / 'build'
        run([cmake, '-S', ROOT / 'native/amiga_chips/session', '-B', build, '-G', generator, *cmake_target_args(), f'-DRR_NATIVE={(ROOT / "native").as_posix()}',
             f'-DRR_MOIRA={moira.as_posix()}', f'-DRR_SESSION_CHECK={(ROOT / "tests/amiga_chips_saves_harness.cpp").as_posix()}'], log=build.with_suffix('.log'))
        run([cmake, '--build', build, '--parallel', str(max(1, (os.cpu_count() or 2) // 4))], log=build.with_suffix('.log'), timeout=1800)
        cls.program = build_executable(build, 'session_check')

    def setUp(self):
        self.saves = Path(self.enterContext(tempfile.TemporaryDirectory(dir=self.folder, ignore_cleanup_errors=True)))

    def play(self, frames: int, saves: Path | None = None) -> tuple[str, str]:
        """The marks of one run of the game, at its start and at its end."""
        flags = {'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {}
        done = subprocess.run([self.program, 'RUN', self.install, saves or self.saves, str(frames)], capture_output=True, text=True, timeout=600, **flags)
        self.assertEqual(done.returncode, 0, done.stderr)
        start, end = (line.split(None, 1)[1] for line in done.stdout.splitlines())
        return start, end

    def newer(self):
        flags = {'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {}
        done = subprocess.run([self.program, 'NEWER', self.install, self.saves], capture_output=True, text=True, timeout=60, **flags)
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_a_newer_saved_disk_changes_the_mark(self):
        empty, left = self.play(700)
        self.assertTrue((self.saves / SAVED).is_file())
        self.assertNotEqual(left, empty)
        self.assertEqual(self.play(0)[0], left)         # nobody saved since: the last session goes on
        self.newer()
        self.assertNotEqual(self.play(0)[0], left)      # something else did: it is set aside

    def test_the_mark_holds_what_is_not_in_the_file_yet(self):
        """Wherever the player leaves the game, its mark is the folder's at the next start."""
        for frames in range(200, 700, 20):
            with tempfile.TemporaryDirectory(dir=self.folder, ignore_cleanup_errors=True) as saves:
                left = self.play(frames, Path(saves))[1]
                self.assertEqual(self.play(0, Path(saves))[0], left, frames)

    def test_a_disk_set_aside_is_no_save(self):
        empty = self.play(700)[0]
        whole = (self.saves / SAVED).read_bytes()
        (self.saves / SAVED).write_bytes(whole[:-1])
        self.assertEqual(self.play(0)[0], empty)
        self.assertFalse((self.saves / SAVED).exists())
        self.assertTrue((self.saves / (SAVED + '.damaged')).is_file())

    @unittest.skipUnless(os.name == 'nt', 'a file another program holds is of Windows')
    def test_a_disk_that_cannot_be_saved_is_told(self):
        def held(free: int) -> str:
            return subprocess.run([self.program, 'HELD', self.install, self.saves, str(free)], capture_output=True, text=True, timeout=600, creationflags=subprocess.CREATE_NO_WINDOW).stdout.strip()
        self.assertEqual(held(0), '1 0')            # to the end: once, and not as a save held at the start, which would set the last session aside
        self.assertEqual((self.saves / SAVED).stat().st_size, 0)
        self.assertFalse((self.saves / 'disk2.rrdisk').exists())        # nothing was written on that one
        (self.saves / SAVED).unlink()
        self.assertEqual(held(740), '0 0')          # a moment: the write reaches the file, and nobody is told
        self.assertGreater((self.saves / SAVED).stat().st_size, 0)

    @unittest.skipUnless(os.name == 'nt', 'a file another program holds is of Windows')
    def test_a_held_disk_says_nothing(self):
        import ctypes
        self.play(700)
        kernel = ctypes.windll.kernel32
        kernel.CreateFileW.restype = ctypes.c_void_p
        held = kernel.CreateFileW(str(self.saves / SAVED), 0x80000000, 0, None, 3, 0, None)     # shared with nobody
        try:
            self.assertEqual(self.play(0)[0].split()[0], '0')
        finally:
            kernel.CloseHandle(ctypes.c_void_p(held))


if __name__ == '__main__':
    unittest.main()
