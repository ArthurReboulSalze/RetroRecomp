"""No program the bridge starts sees the window's pipe: git waited on it for ever (the 1.15.0 beta, 12 December 2026)."""
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHILD = '''
import subprocess, sys, threading, time
sys.path.insert(0, sys.argv[1])
from retrorecomp.ui_bridge import private_stdin
reader = private_stdin()
lines = []
thread = threading.Thread(target=lambda: lines.append(reader.readline()), daemon=True)
thread.start()
time.sleep(0.3)                       # the read is waiting on the pipe, as in the bridge
flags = subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
# What git does as it starts: ask what the standard input is. Then read it: it must be empty, not the window's requests.
ask = 'import msvcrt, ctypes, sys; ' if sys.platform == 'win32' else 'import sys; '
ask += 'ctypes.windll.kernel32.GetFileType(ctypes.c_void_p(msvcrt.get_osfhandle(0))); ' if sys.platform == 'win32' else ''
done = subprocess.run([sys.executable, '-c', ask + 'print(len(sys.stdin.buffer.read()))'], stdout=subprocess.PIPE, timeout=20,
                      creationflags=flags)
print('child', done.stdout.decode().strip(), flush=True)
thread.join(20)
print('request', lines[0].decode().strip(), flush=True)
'''


class BridgeStdinTests(unittest.TestCase):
    def test_a_child_gets_an_empty_input_and_the_requests_still_arrive(self):
        flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        with subprocess.Popen([sys.executable, '-B', '-c', CHILD, str(ROOT)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, creationflags=flags) as process:
            try:
                self.assertEqual(process.stdout.readline().decode().strip(), 'child 0')     # before anything is sent
                process.stdin.write(b'{"op": "hello"}\n')
                process.stdin.flush()
                self.assertEqual(process.stdout.readline().decode().strip(), 'request {"op": "hello"}')
            finally:
                process.kill()


if __name__ == '__main__':
    unittest.main()
