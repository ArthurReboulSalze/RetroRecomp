"""The window's Pause (U13, 7 December 2026): a suspended process only waits. A real tree of two processes and a real compiler are
suspended in the middle of their work, held, resumed, and what they wrote is byte for byte what they write without a pause.
No ROM, no window."""
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

from retrorecomp import conversion_pause, core, core_budget

# A child that starts a grandchild and both write a long deterministic stream, a little at a time: their files grow while they
# run, so a pause that holds shows as files that stop growing.
WRITER = r'''
import hashlib, subprocess, sys, time
def write(path, seed):
    with open(path, 'wb') as out:
        block = hashlib.sha256(seed.encode()).digest()
        for index in range(1500):
            block = hashlib.sha256(block + index.to_bytes(4, 'little')).digest()
            out.write(block * 8)
            out.flush()
            time.sleep(0.002)
if sys.argv[1] == 'parent':
    child = subprocess.Popen([sys.executable, __file__, 'child', sys.argv[3]])
    write(sys.argv[2], 'parent')
    sys.exit(child.wait())
write(sys.argv[2], 'child')
'''


def expected(seed):
    data, block = bytearray(), hashlib.sha256(seed.encode()).digest()
    for index in range(1500):
        block = hashlib.sha256(block + index.to_bytes(4, 'little')).digest()
        data += block * 8
    return bytes(data)


def registered(process):
    """Count `process` as a conversion's build process, as core.run_process does."""
    with core._PROCESSES_LOCK:
        core._PROCESSES.add(process)


def unregistered(process):
    with core._PROCESSES_LOCK:
        core._PROCESSES.discard(process)


def size(path):
    try:
        return path.stat().st_size
    except OSError:
        return 0


def clang():
    if os.name == 'nt':
        from retrorecomp import toolchain
        path = toolchain.tools_directory() / 'llvm-mingw' / 'bin' / 'clang.exe'
        return path if path.is_file() else None
    found = shutil.which('clang') or shutil.which('cc')
    return Path(found) if found else None


class Descendants(unittest.TestCase):
    def test_a_tree_parents_first_and_nothing_outside_it(self):
        parents = {10: 1, 11: 10, 12: 11, 13: 10, 20: 1, 21: 20, 30: 30}
        self.assertEqual(conversion_pause.descendants({10}, parents), [10, 11, 13, 12])
        self.assertEqual(conversion_pause.descendants({99}, parents), [])               # gone already
        self.assertEqual(conversion_pause.descendants({30}, parents), [30])            # its own parent: no loop


class SuspendedProcessesOnlyWait(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix='rr-pause-'))
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        self.addCleanup(core_budget.resume)

    def test_a_two_level_tree_stops_growing_and_writes_the_same_bytes(self):
        script = self.folder / 'writer.py'
        script.write_text(WRITER, encoding='utf-8')
        first, second = self.folder / 'parent.bin', self.folder / 'child.bin'
        process = subprocess.Popen([sys.executable, '-I', str(script), 'parent', str(first), str(second)])
        registered(process)
        self.addCleanup(unregistered, process)
        self.addCleanup(lambda: process.poll() is None and process.kill())
        until = time.monotonic() + 20
        while (size(first) < 50_000 or size(second) < 50_000) and time.monotonic() < until:
            time.sleep(0.02)
        self.assertGreater(size(second), 0, 'the grandchild never started')
        pause = conversion_pause.Pause()
        pause.start()
        try:
            time.sleep(0.2)
            self.assertIn(process.pid, pause.suspended())
            self.assertGreaterEqual(len(pause.suspended()), 2)                       # the grandchild too
            held = size(first), size(second)
            time.sleep(0.8)
            self.assertEqual((size(first), size(second)), held)                      # nothing written while paused
            self.assertIsNone(process.poll())
            # a phase that asks the budget meanwhile waits for the resume (from a conversion's thread, never the window's)
            asked = []
            phase = threading.Thread(target=lambda: asked.append(core_budget.share()))
            phase.start()
            phase.join(0.3)
            self.assertTrue(phase.is_alive() and not asked)
        finally:
            pause.stop()
        phase.join(5)
        self.assertEqual(len(asked), 1)
        self.assertEqual(process.wait(60), 0)
        self.assertEqual(first.read_bytes(), expected('parent'))
        self.assertEqual(second.read_bytes(), expected('child'))
        self.assertFalse(core_budget.paused())

    def test_a_compiler_paused_mid_build_gives_the_same_object(self):
        compiler = clang()
        if compiler is None:
            self.skipTest('no C compiler here (the portable toolchain is not installed)')
        source = self.folder / 'big.c'
        source.write_text('\n'.join(
            f'unsigned f{n}(unsigned x) {{ for (unsigned i = 0; i < {n % 97 + 3}u; ++i) x = x * {2 * n + 1}u + (x >> {n % 13 + 1}); '
            f'return x ^ {n}u; }}' for n in range(6000)) + '\nint main(void) { return (int)f5(3u); }\n', encoding='utf-8')
        # a COFF object carries its build time unless asked not to: without it, two builds are the same bytes
        deterministic = ['-mno-incremental-linker-compatible'] if os.name == 'nt' else []
        command = lambda out: [str(compiler), '-O2', *deterministic, '-c', str(source), '-o', str(out)]
        plain, again, paused = self.folder / 'plain.o', self.folder / 'again.o', self.folder / 'paused.o'
        started = time.monotonic()
        subprocess.run(command(plain), check=True, cwd=self.folder, timeout=600)
        alone = time.monotonic() - started
        subprocess.run(command(again), check=True, cwd=self.folder, timeout=600)
        self.assertEqual(again.read_bytes(), plain.read_bytes())                  # the baseline: the build is deterministic
        process = subprocess.Popen(command(paused), cwd=self.folder)
        registered(process)
        self.addCleanup(unregistered, process)
        self.addCleanup(lambda: process.poll() is None and process.kill())
        time.sleep(min(0.4, alone / 3))
        pause = conversion_pause.Pause()
        pause.start()
        try:
            time.sleep(0.2)
            if process.poll() is None:
                self.assertIn(process.pid, pause.suspended())
                time.sleep(1.0)
                self.assertIsNone(process.poll())                                 # held: it does not finish while paused
        finally:
            pause.stop()
        self.assertEqual(process.wait(600), 0)
        self.assertEqual(paused.read_bytes(), plain.read_bytes())
        self.assertGreater(alone, 0.3, 'the build is too short to be paused in its middle')

    def test_the_players_games_and_other_processes_are_never_suspended(self):
        outsider = subprocess.Popen([sys.executable, '-I', '-c', 'import time; time.sleep(30)'])
        self.addCleanup(lambda: (outsider.kill(), outsider.wait()))
        pause = conversion_pause.Pause(roots=lambda: set())
        pause.start()
        try:
            time.sleep(0.2)
            self.assertNotIn(outsider.pid, pause.suspended())
            self.assertEqual(pause.suspended(), [])
        finally:
            pause.stop()

    def test_the_admission_lets_no_new_conversion_start_while_paused(self):
        core_budget.pause()
        entered = []
        def conversion():
            with core_budget.admission('sms'):
                entered.append(True)
        worker = threading.Thread(target=conversion)
        worker.start()
        worker.join(0.8)
        self.assertTrue(worker.is_alive() and not entered)
        core_budget.resume()
        worker.join(5)
        self.assertEqual(entered, [True])


# A step that prints a long deterministic stream for about a second: run under core.run_process with a 2 s limit, held 3 s by
# the Pause in its middle, it must still finish and print the same bytes (the paused time counts in no limit).
PRINTER = r"""
import hashlib, sys, time
block = hashlib.sha256(b'step').digest()
for index in range(400):
    block = hashlib.sha256(block + index.to_bytes(4, 'little')).digest()
    sys.stdout.buffer.write(block.hex().encode() + b'\n')
    sys.stdout.buffer.flush()
    time.sleep(0.0025)
"""


def printed():
    out, block = bytearray(), hashlib.sha256(b'step').digest()
    for index in range(400):
        block = hashlib.sha256(block + index.to_bytes(4, 'little')).digest()
        out += block.hex().encode() + b'\n'
    return bytes(out)


class PausedTimeCountsInNoLimit(unittest.TestCase):
    """The lead's choice B (7 December 2026): a step held longer than its own limit goes on at the resume."""

    def setUp(self):
        self.addCleanup(core_budget.resume)
        core.reset_stop()

    def held_step(self, progress):
        result, failure = {}, {}
        def step():
            try:
                result['done'] = core.run_process([sys.executable, '-I', '-c', PRINTER], timeout=2, capture_output=True,
                                                  progress=progress)
            except BaseException as error:
                failure['error'] = error
        worker = threading.Thread(target=step)
        started = time.monotonic()
        worker.start()
        time.sleep(0.4)                                   # in the middle of its work
        pause = conversion_pause.Pause()
        pause.start()
        try:
            time.sleep(0.2)
            self.assertTrue(pause.suspended(), 'the step was not suspended')
            time.sleep(3.0)                               # longer than its 2 s limit
        finally:
            pause.stop()
        worker.join(30)
        self.assertFalse(worker.is_alive())
        self.assertNotIn('error', failure, failure.get('error'))
        self.assertGreater(time.monotonic() - started, 3.0)          # past its limit by the wall clock
        self.assertEqual(result['done'].returncode, 0)
        self.assertEqual(result['done'].stdout, printed())

    def test_a_step_held_past_its_limit_finishes_with_the_same_output(self):
        self.held_step(progress=False)

    def test_a_step_that_writes_held_past_its_limit_finishes_too(self):
        self.held_step(progress=True)                     # _run_with_progress, the build and generation steps' runner

    def test_the_paused_time_is_counted_and_a_new_step_waits_for_the_resume(self):
        before = core_budget.paused_seconds()
        core_budget.pause()
        try:
            started = []
            worker = threading.Thread(target=lambda: started.append(core.run_process(
                [sys.executable, '-I', '-c', 'pass'], timeout=5, capture_output=True)))
            worker.start()
            worker.join(0.5)
            self.assertTrue(worker.is_alive() and not started)          # no new step while paused
            time.sleep(0.3)
        finally:
            core_budget.resume()
        worker.join(30)
        self.assertEqual(len(started), 1)
        self.assertGreaterEqual(core_budget.paused_seconds() - before, 0.75)

    def test_the_timings_leave_the_pause_out(self):
        from retrorecomp import timings
        recorder = timings.Recorder()
        core_budget.pause()
        time.sleep(0.6)
        core_budget.resume()
        self.assertLess(recorder.snapshot()['total'], 0.3)


if __name__ == '__main__':
    unittest.main()
