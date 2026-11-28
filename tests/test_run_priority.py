"""« Convert at low priority » (run_priority): what runs inside the line is below normal, the rest is not."""
import os
import subprocess
import sys
import threading
import unittest

from retrorecomp import run_priority

# What a process started from inside the line sees: its priority class on Windows, its niceness elsewhere.
CHILD = ('import os,sys\n'
         'if os.name == "nt":\n'
         '    import ctypes\n'
         '    k = ctypes.WinDLL("kernel32"); k.GetCurrentProcess.restype = ctypes.c_void_p\n'
         '    k.GetPriorityClass.argtypes = [ctypes.c_void_p]\n'
         '    print(k.GetPriorityClass(k.GetCurrentProcess()))\n'
         'else:\n'
         '    print(os.nice(0))\n')


def child(**options) -> int:
    return int(subprocess.run([sys.executable, '-I', '-c', CHILD], capture_output=True, text=True, check=True,
                              timeout=60, **options).stdout)


class RunPriorityTests(unittest.TestCase):
    def line(self, low):
        """The child of a thread running the line, and the flags a player's game would get meanwhile."""
        seen = {}

        def run():
            with run_priority.conversions(low):
                seen['conversion'] = child()
                seen['player'] = child(creationflags=run_priority.player_flags())
        thread = threading.Thread(target=run)
        thread.start()
        thread.join(120)
        return seen

    def test_off_changes_nothing(self):
        own = child()
        self.assertEqual(self.line(False), {'conversion': own, 'player': own})
        self.assertEqual(run_priority.player_flags(), 0)

    @unittest.skipUnless(os.name == 'nt', 'Windows priority classes')
    def test_windows_conversions_are_below_normal_and_the_player_games_are_not(self):
        before = child()
        if before != run_priority.NORMAL_CLASS:
            self.skipTest('this test process does not run at normal priority')
        kernel = run_priority._kernel()
        window = kernel.OpenThread(0x20 | 0x40, False, threading.main_thread().native_id)
        self.addCleanup(kernel.CloseHandle, window)
        former = kernel.GetThreadPriority(window)
        seen = {}

        def run():
            with run_priority.conversions(True):
                seen.update(conversion=child(), player=child(creationflags=run_priority.player_flags()),
                            process=kernel.GetPriorityClass(kernel.GetCurrentProcess()),
                            window=kernel.GetThreadPriority(window))
        thread = threading.Thread(target=run)
        thread.start()
        thread.join(120)
        self.assertEqual(seen, {'conversion': run_priority.BELOW_NORMAL_CLASS, 'player': run_priority.NORMAL_CLASS,
                                'process': run_priority.BELOW_NORMAL_CLASS, 'window': run_priority.THREAD_HIGHEST})
        self.assertEqual(kernel.GetPriorityClass(kernel.GetCurrentProcess()), run_priority.NORMAL_CLASS)
        self.assertEqual(kernel.GetThreadPriority(window), former)
        self.assertEqual((child(), run_priority.player_flags()), (before, 0))

    @unittest.skipIf(os.name == 'nt', 'Linux niceness')
    def test_linux_only_the_line_thread_is_niced(self):
        own = os.nice(0)
        seen = self.line(True)
        self.assertEqual(seen, {'conversion': min(own + 10, 19), 'player': min(own + 10, 19)})
        # The window's thread (this one) and what it starts keep their priority.
        self.assertEqual((os.nice(0), child(), run_priority.player_flags()), (own, own, 0))


if __name__ == '__main__':
    unittest.main()
