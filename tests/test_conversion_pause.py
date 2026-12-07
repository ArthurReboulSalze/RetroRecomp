"""The window's Pause (U13, 7 December 2026, and the review that followed): a suspended process only waits, only a conversion's
processes are suspended, the time paused counts in no limit, and nothing is left frozen when the converter ends or dies.
Real processes, a real compiler; no ROM, no window. Each test fails when its part of the mechanism is taken out."""
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import unittest
from pathlib import Path

from retrorecomp import conversion_pause, core, core_budget

ROOT = Path(__file__).resolve().parents[1]

# A writer: a long deterministic stream, a little at a time, so that its file grows while it runs. `parent` starts a second
# writer under it first (a two-level tree).
WRITER = r'''
import hashlib, subprocess, sys, time
def write(path, seed, count):
    with open(path, 'wb') as out:
        block = hashlib.sha256(seed.encode()).digest()
        for index in range(count):
            block = hashlib.sha256(block + index.to_bytes(4, 'little')).digest()
            out.write(block * 8)
            out.flush()
            time.sleep(0.002)
if sys.argv[1] == 'parent':
    child = subprocess.Popen([sys.executable, __file__, 'child', sys.argv[3], sys.argv[4]])
    write(sys.argv[2], 'parent', int(sys.argv[4]))
    sys.exit(child.wait())
write(sys.argv[2], sys.argv[1], int(sys.argv[3]))
'''


def expected(seed, count=1500):
    data, block = bytearray(), hashlib.sha256(seed.encode()).digest()
    for index in range(count):
        block = hashlib.sha256(block + index.to_bytes(4, 'little')).digest()
        data += block * 8
    return bytes(data)


def registered(process):
    """Count `process` as a conversion's step, as core.run_process does."""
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


class Folder(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix='rr-pause-'))
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        self.addCleanup(conversion_pause.resume_all)
        self.script = self.folder / 'writer.py'
        self.script.write_text(WRITER, encoding='utf-8')
        core.reset_stop()

    def writer(self, name, count=1500, register=True, parent=False):
        out = self.folder / f'{name}.bin'
        args = [sys.executable, '-I', str(self.script)] + (['parent', str(out), str(self.folder / f'{name}-child.bin'), str(count)]
                                                          if parent else [name, str(out), str(count)])
        process = subprocess.Popen(args)
        self.addCleanup(lambda: (process.poll() is None and process.kill(), process.wait()))
        if register:
            registered(process)
            self.addCleanup(unregistered, process)
        return process, out

    def grows(self, path, seconds=0.6):
        before = size(path)
        time.sleep(seconds)
        return size(path) > before

    def wait_size(self, *paths, least=50_000, within=20):
        until = time.monotonic() + within
        while any(size(path) < least for path in paths) and time.monotonic() < until:
            time.sleep(0.02)


class Descendants(Folder):
    def test_a_tree_parents_first_and_nothing_outside_it(self):
        parents = {10: 1, 11: 10, 12: 11, 13: 10, 20: 1, 21: 20, 30: 30}
        created = {10: 100, 11: 110, 12: 120, 13: 130, 20: 50, 21: 60, 30: 10}
        self.assertEqual(conversion_pause.descendants({10: 100}, parents, created, 1000), [10, 11, 13, 12])
        self.assertEqual(conversion_pause.descendants({30: 10}, parents, created, 1000), [30])            # its own parent: no loop

    def test_a_stale_parent_pid_and_a_reused_pid_are_left_out(self):
        # 5000 reports 4000 as its parent, but is older than 4000: Windows kept the pid of its dead parent, 4000 reused it
        parents = {4000: 900, 4010: 4000, 5000: 4000, 5001: 5000, 6000: 4010}
        created = {4000: 200, 4010: 210, 5000: 100, 5001: 120, 6000: 5000}
        self.assertEqual(conversion_pause.descendants({4000: 200}, parents, created, 1000), [4000, 4010])
        # 6000 was born after the list was read: the pid was reused meanwhile
        self.assertNotIn(6000, conversion_pause.descendants({4000: 200}, parents, created, 1000))


class SuspendedProcessesOnlyWait(Folder):
    def test_a_two_level_tree_stops_and_writes_the_same_bytes(self):
        process, first = self.writer('tree', parent=True)
        second = self.folder / 'tree-child.bin'
        self.wait_size(first, second)
        pause = conversion_pause.Pause()
        pause.start()
        try:
            time.sleep(0.3)
            self.assertIn(process.pid, pause.suspended())
            self.assertGreaterEqual(len(pause.suspended()), 2)                       # the grandchild too
            held = size(first), size(second)
            time.sleep(0.8)
            self.assertEqual((size(first), size(second)), held)                      # nothing written while paused
            self.assertIsNone(process.poll())
            asked = []
            phase = threading.Thread(target=lambda: asked.append(core_budget.share()))
            phase.start()
            phase.join(0.3)
            self.assertTrue(phase.is_alive() and not asked)                          # a phase waits for the resume
        finally:
            pause.stop()
        phase.join(5)
        self.assertEqual(len(asked), 1)
        self.assertEqual(process.wait(60), 0)
        self.assertEqual(first.read_bytes(), expected('parent'))
        self.assertEqual(second.read_bytes(), expected('child'))
        self.assertFalse(core_budget.paused())

    def test_a_process_outside_the_conversions_runs_on_beside_a_suspended_one(self):
        root, root_out = self.writer('root', count=4000)
        outsider, outsider_out = self.writer('outsider', count=4000, register=False)
        self.wait_size(root_out, outsider_out)
        pause = conversion_pause.Pause()
        pause.start()
        try:
            time.sleep(0.3)
            self.assertIn(root.pid, pause.suspended())
            self.assertNotIn(outsider.pid, pause.suspended())
            self.assertFalse(self.grows(root_out))
            self.assertTrue(self.grows(outsider_out))                               # never touched
        finally:
            pause.stop()

    def test_a_conversion_process_started_during_the_pause_is_taken_by_the_sweeper(self):
        pause = conversion_pause.Pause()
        pause.start()
        try:
            late, late_out = self.writer('late', count=4000)                         # a step already past the gate
            self.wait_size(late_out, least=1, within=10)
            until = time.monotonic() + 5
            while late.pid not in pause.suspended() and time.monotonic() < until:
                time.sleep(0.05)
            self.assertIn(late.pid, pause.suspended())
            self.assertFalse(self.grows(late_out))
        finally:
            pause.stop()
        self.assertTrue(self.grows(late_out))

    def test_a_compiler_paused_mid_build_stands_still_and_gives_the_same_object(self):
        compiler = clang()
        if compiler is None:
            self.skipTest('no C compiler here (the portable toolchain is not installed)')
        source = self.folder / 'big.c'
        source.write_text('\n'.join(
            f'unsigned f{n}(unsigned x) {{ for (unsigned i = 0; i < {n % 97 + 3}u; ++i) x = x * {2 * n + 1}u + (x >> {n % 13 + 1}); '
            f'return x ^ {n}u; }}' for n in range(16000)) + '\nint main(void) { return (int)f5(3u); }\n', encoding='utf-8')
        deterministic = ['-mno-incremental-linker-compatible'] if os.name == 'nt' else []    # no build time in the object
        command = lambda out: [str(compiler), '-O2', *deterministic, '-c', str(source), '-o', str(out)]
        plain, again, paused = self.folder / 'plain.o', self.folder / 'again.o', self.folder / 'paused.o'
        started = time.monotonic()
        subprocess.run(command(plain), check=True, cwd=self.folder, timeout=900)
        alone = time.monotonic() - started
        subprocess.run(command(again), check=True, cwd=self.folder, timeout=900)
        self.assertEqual(again.read_bytes(), plain.read_bytes())                  # the baseline: the build is deterministic
        self.assertGreater(alone, 1.5, 'the build is too short to be paused in its middle')
        process = subprocess.Popen(command(paused), cwd=self.folder)
        registered(process)
        self.addCleanup(unregistered, process)
        self.addCleanup(lambda: process.poll() is None and process.kill())
        time.sleep(alone / 3)
        pause = conversion_pause.Pause()
        pause.start()
        try:
            time.sleep(0.3)
            self.assertIn(process.pid, pause.suspended())
            spent = conversion_pause.cpu_time(process.pid)
            time.sleep(alone)                                                     # longer than the whole build
            self.assertIsNone(process.poll())
            if os.name == 'nt' or spent > 0:
                self.assertEqual(conversion_pause.cpu_time(process.pid), spent)  # it does not run at all
        finally:
            pause.stop()
        self.assertEqual(process.wait(900), 0)
        self.assertEqual(paused.read_bytes(), plain.read_bytes())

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

    def test_a_second_pause_never_opens_the_first(self):
        core_budget.pause()
        core_budget.pause()
        core_budget.resume()
        self.assertTrue(core_budget.paused())
        core_budget.resume()
        self.assertFalse(core_budget.paused())

    def test_held_counts_the_conversions_that_wait(self):
        from retrorecomp import timings
        core_budget.pause()
        try:
            started = threading.Event()
            def conversion():
                recorder, token = timings.start()
                try:
                    started.set()
                    core_budget.wait_resumed()
                finally:
                    timings.stop(token)
            worker = threading.Thread(target=conversion)
            worker.start()
            started.wait(5)
            until = time.monotonic() + 5
            while core_budget.held() != (1, 1) and time.monotonic() < until:
                time.sleep(0.02)
            self.assertEqual(core_budget.held(), (1, 1))
        finally:
            core_budget.resume()
        worker.join(5)
        self.assertEqual(core_budget.held(), (0, 0))


# The exit paths: a converter that ends normally resumes what it paused; one killed hard leaves nothing frozen.
HELPER = textwrap.dedent(r'''
    import subprocess, sys, time
    sys.path.insert(0, sys.argv[1])
    from retrorecomp import conversion_pause, core
    writer = subprocess.Popen([sys.executable, '-I', sys.argv[2], 'held', sys.argv[3], '4000'],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)      # a frozen writer must not hold the test's output
    with core._PROCESSES_LOCK:
        core._PROCESSES.add(writer)
    time.sleep(0.4)
    pause = conversion_pause.Pause()
    pause.start()
    time.sleep(0.4)
    print(writer.pid, flush=True)
    if sys.argv[4] == 'twice':           # a second pause of the same converter (the second review's R1): the same job
        pause.stop()
        time.sleep(0.3)
        # A newer process with a lower pid: the sweep takes pids in order, so it enters the job before the older one, the
        # order in which a second job refused the older process (error 5) and a hard kill left it frozen.
        for attempt in range(40):
            newer = subprocess.Popen([sys.executable, '-I', sys.argv[2], 'newer', sys.argv[3] + '.newer', '4000'],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if newer.pid < writer.pid or attempt == 39:
                break
            newer.kill()
            newer.wait()
        with core._PROCESSES_LOCK:
            core._PROCESSES.add(newer)
        time.sleep(0.4)
        pause = conversion_pause.Pause()
        pause.start()
        time.sleep(0.4)
        print(writer.pid, newer.pid, newer.pid < writer.pid, flush=True)
    if sys.argv[4] == 'exit':
        sys.exit(0)                      # atexit resumes it
    time.sleep(120)                      # the test kills this process hard meanwhile
''')


class NothingLeftFrozen(Folder):
    def helper(self, mode):
        script = self.folder / 'helper.py'
        script.write_text(HELPER, encoding='utf-8')
        out = self.folder / 'held.bin'
        process = subprocess.Popen([sys.executable, '-B', str(script), str(ROOT), str(self.script), str(out), mode],
                                   stdout=subprocess.PIPE, text=True)
        self.addCleanup(lambda: (process.poll() is None and process.kill(), process.wait(), process.stdout.close()))
        pid = int(process.stdout.readline())
        self.addCleanup(self.end, pid)                       # a writer left frozen (the failure this class looks for) ends here
        return process, pid, out

    def end(self, pid):
        if self.alive(pid):
            try:
                os.kill(pid, 9 if os.name != 'nt' else 15)
            except OSError:
                pass

    def alive(self, pid):
        return conversion_pause.cpu_time(pid) >= 0 if os.name == 'nt' else os.path.exists(f'/proc/{pid}')

    def test_a_normal_exit_resumes_what_it_paused(self):
        process, pid, out = self.helper('exit')
        process.wait(30)
        until = time.monotonic() + 30
        while self.alive(pid) and time.monotonic() < until:
            time.sleep(0.1)
        self.assertFalse(self.alive(pid))
        self.assertEqual(out.read_bytes(), expected('held', 4000))                 # resumed, not killed: it wrote it all

    @unittest.skipUnless(os.name == 'nt', 'the job object is Windows only (Linux has the watcher)')
    def test_every_pause_of_a_converter_uses_its_one_job(self):
        # R1: a process once in a job stays in it; a new job at a later pause could refuse it (error 5 measured by the review).
        # The job outlives the resume with its process in it (a job closed at each resume, its handle value given again to the
        # next one, failed here), and the next pause puts its new process in that same job.
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.IsProcessInJob.argtypes = [wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL)]
        kernel.IsProcessInJob.restype = wintypes.BOOL

        def in_job(process, job):
            inside = wintypes.BOOL()
            return bool(kernel.IsProcessInJob(int(process._handle), job, ctypes.byref(inside))) and bool(inside.value)

        def held(pause, *processes):
            until = time.monotonic() + 10
            while any(process.pid not in pause.suspended() for process in processes) and time.monotonic() < until:
                time.sleep(0.05)
            self.assertTrue(all(process.pid in pause.suspended() for process in processes))

        older, _ = self.writer('older', count=4000)
        first = conversion_pause.Pause()
        first.start()
        try:
            held(first, older)
            job = first._job
        finally:
            first.stop()
        self.assertTrue(job)
        self.assertTrue(in_job(older, job), 'the job did not outlive the resume')
        newer, _ = self.writer('newer', count=4000)
        second = conversion_pause.Pause()
        second.start()
        try:
            held(second, older, newer)
            self.assertEqual(second._job, job)
            self.assertTrue(in_job(older, job) and in_job(newer, job))
        finally:
            second.stop()

    def test_a_converter_killed_hard_in_its_second_pause_leaves_nothing_frozen(self):
        process, pid, out = self.helper('twice')
        again, newer, lower = process.stdout.readline().split()           # held again by the second pause, with a newer one
        newer = int(newer)
        self.addCleanup(self.end, newer)
        self.assertEqual(int(again), pid)
        self.assertTrue(self.alive(pid) and self.alive(newer))
        process.kill()
        process.wait(30)
        until = time.monotonic() + 15
        while (self.alive(pid) or self.alive(newer)) and time.monotonic() < until:
            time.sleep(0.1)
        self.assertFalse(self.alive(pid), 'the older writer held by the second pause was left frozen'
                         + ('' if lower == 'True' else ' (the newer writer got no lower pid)'))
        self.assertFalse(self.alive(newer), 'the newer writer was left frozen')

    def test_a_converter_killed_hard_while_paused_leaves_nothing_frozen(self):
        process, pid, out = self.helper('kill')
        self.assertTrue(self.alive(pid))
        process.kill()                                                            # TerminateProcess / SIGKILL: no atexit
        process.wait(30)
        until = time.monotonic() + 15
        while self.alive(pid) and time.monotonic() < until:
            time.sleep(0.1)
        self.assertFalse(self.alive(pid), 'the suspended writer was left frozen')


class OnlyTheBatchsConversions(Folder):
    """The second review's R3: the window's own work (a cover applied, the ScummVM pack from Options) is no conversion's: Pause and
    Stop leave its processes alone, even while a batch converts."""

    def test_the_windows_own_work_runs_through_a_pause(self):
        from unittest import mock
        with mock.patch('retrorecomp.core_budget.counted', return_value=True):     # a batch converts meanwhile
            core_budget.pause()
            try:
                done = []
                def own_work():
                    with core.outside_conversions():
                        done.append(core.conversion_run([sys.executable, '-I', '-c', 'print(7)'], capture_output=True, timeout=30))
                def conversion_step():
                    done.append(core.conversion_run([sys.executable, '-I', '-c', 'print(8)'], capture_output=True, timeout=30))
                outside, inside = threading.Thread(target=own_work), threading.Thread(target=conversion_step)
                outside.start(); inside.start()
                outside.join(20)
                inside.join(1.0)
                self.assertFalse(outside.is_alive())
                self.assertEqual(done[0].stdout.strip(), b'7')                 # ran through the pause
                self.assertTrue(inside.is_alive())                            # a conversion's step waits for the resume
            finally:
                core_budget.resume()
            inside.join(20)
            self.assertEqual(len(done), 2)

    def test_stop_never_kills_the_windows_own_work(self):
        from unittest import mock
        with mock.patch('retrorecomp.core_budget.counted', return_value=True):
            result = {}
            def own_work():
                with core.outside_conversions():
                    result['done'] = core.conversion_run([sys.executable, '-I', '-c', 'import time; time.sleep(1.5); print(9)'],
                                                         capture_output=True, timeout=30)
            worker = threading.Thread(target=own_work)
            worker.start()
            time.sleep(0.4)
            try:
                core.stop_processes()                                       # « Stop now » of the batch
            finally:
                worker.join(20)
                core.reset_stop()
            self.assertEqual(result['done'].stdout.strip(), b'9')

    def test_a_helper_outside_the_conversions_is_not_registered(self):
        process = subprocess.Popen([sys.executable, '-I', '-c', 'import time; time.sleep(5)'])
        self.addCleanup(lambda: (process.kill(), process.wait()))
        core.core_process(process)                                          # no batch converting: not a conversion's
        self.assertNotIn(process, core._PROCESSES)
        from unittest import mock
        with mock.patch('retrorecomp.core_budget.counted', return_value=True):
            got = []
            worker = threading.Thread(target=lambda: (core.core_process(process), got.append(process in core._PROCESSES)))
            worker.start(); worker.join(5)                                  # a pool's thread of a conversion: registered (R2)
        self.assertEqual(got, [True])
        core.core_process(process, False)

    def test_the_windows_thread_never_registers_a_helper(self):
        # The third review's B1: a disc identified on the window's thread (its CHD reader) while a batch converts would be
        # frozen by the Pause with the window waiting on its pipe, and nothing could resume it.
        from unittest import mock
        process = subprocess.Popen([sys.executable, '-I', '-c', 'import time; time.sleep(5)'])
        self.addCleanup(lambda: (process.kill(), process.wait()))
        with mock.patch('retrorecomp.core_budget.counted', return_value=True):          # a batch converts meanwhile
            core.core_process(process)
            self.assertNotIn(process, core._PROCESSES)
        core.core_process(process, False)

    def test_a_helper_started_on_the_windows_thread_during_a_pause_runs_to_completion(self):
        from unittest import mock
        with mock.patch('retrorecomp.core_budget.counted', return_value=True):
            pause = conversion_pause.Pause()
            pause.start()
            ending = threading.Timer(8.0, pause.stop)      # a helper frozen by the pause would only finish after this
            ending.start()
            try:
                started = time.monotonic()
                done = core.run_process([sys.executable, '-I', '-c', 'import time; time.sleep(1.0); print(5)'],
                                        capture_output=True, timeout=30)
                took = time.monotonic() - started
                again = core.conversion_run([sys.executable, '-I', '-c', 'print(6)'], capture_output=True, timeout=30,
                                            progress=True)
            finally:
                ending.cancel()
                pause.stop()
        self.assertEqual((done.stdout.strip(), again.stdout.strip()), (b'5', b'6'))
        self.assertLess(took, 6.0, 'the window\'s own helper was held by the pause')

    def test_the_windows_marked_work_passes_the_gate_and_a_stop(self):
        # S1: the ScummVM pack from Options builds its SDL step through core.run, so run_process itself: on a marked thread it
        # is a plain run, through a pause and after « Stop now », and never registered.
        core_budget.pause()
        core.stop_processes()
        try:
            result, seen = {}, []
            def own_work():
                with core.outside_conversions():
                    try:
                        result['done'] = core.run_process([sys.executable, '-I', '-c', 'import time; time.sleep(0.5); print(4)'],
                                                          capture_output=True, timeout=30, progress=True)
                    except BaseException as error:
                        result['error'] = error
            watcher = threading.Thread(target=lambda: [seen.append(bool(core._PROCESSES)) or time.sleep(0.05)
                                                       for _ in range(8)])
            worker = threading.Thread(target=own_work)
            worker.start(); watcher.start()
            worker.join(20); watcher.join(5)
            self.assertFalse(worker.is_alive(), 'held at the pause\'s gate')
        finally:
            core.reset_stop()
            core_budget.resume()
        self.assertNotIn('error', result, result.get('error'))
        self.assertEqual(result['done'].stdout.strip(), b'4')
        self.assertNotIn(True, seen)


class TheWindowsOwnWorkDuringAPause(unittest.TestCase):
    """The fourth review's N2 and N3: the window's own work never waits for the batch's share of the cores, and its build steps
    keep the « still writing » extension of the conversions' (a slow PC's long build)."""

    def test_a_marked_thread_takes_its_share_through_a_pause(self):
        core_budget.pause()
        try:
            got = []
            def own_work():
                with core.outside_conversions():
                    got.append(core_budget.compile_jobs())
            worker = threading.Thread(target=own_work)
            worker.start()
            worker.join(5)
            self.assertFalse(worker.is_alive(), 'the window\'s own build waited for the resume')
        finally:
            core_budget.resume()
            worker.join(10)
        self.assertGreaterEqual(got[0], 1)

    def test_a_marked_build_step_still_writing_goes_past_its_limit_and_no_stop_ends_it(self):
        writer = 'import sys, time\nfor n in range(6):\n    print(n, flush=True); time.sleep(0.2)\nprint("done")'
        result = {}
        def own_work():
            with core.outside_conversions():
                try:
                    result['done'] = core.run_process([sys.executable, '-I', '-c', writer], stdout=subprocess.PIPE,
                                                      stderr=subprocess.STDOUT, encoding='utf-8', timeout=0.5, progress=True)
                except BaseException as error:
                    result['error'] = error
        core.stop_processes()                               # a « Stop now » of the batch meanwhile
        try:
            worker = threading.Thread(target=own_work)
            worker.start()
            worker.join(30)
        finally:
            core.reset_stop()
        self.assertNotIn('error', result, result.get('error'))
        self.assertEqual(result['done'].stdout.split(), ['0', '1', '2', '3', '4', '5', 'done'])


class TheWindowsWorkersAreMarked(unittest.TestCase):
    """R3 and S2: the window's three workers (a cover applied, an Options action such as the ScummVM pack, the import scan and
    its first detection build) run with the outside mark. Taking the `with` out of any of them fails its test."""

    @staticmethod
    def mark():
        return getattr(core._OUTSIDE, 'on', False)

    def test_the_cover_worker(self):
        import queue
        from unittest import mock
        from retrorecomp import cover_apply, gui_covers
        seen = []

        class Covers(gui_covers.MissingCoversMixin):
            def __init__(self):
                self.messages = queue.Queue()
            def tr(self, key, **values):
                return key
            def cover_game_busy(self, game):
                return False
            def cover_apply_reason(self, outcome):
                return ''

        window = Covers()
        def apply(game, image, **options):
            seen.append(self.mark())
            return cover_apply.Outcome(game, True)
        with mock.patch('retrorecomp.cover_apply.apply_cover', side_effect=apply):
            window.start_cover_apply([('game', b'image')])
            until = time.monotonic() + 10
            while ('collection_changed',) not in list(window.messages.queue) and time.monotonic() < until:
                time.sleep(0.02)
        self.assertEqual(seen, [True])

    def test_the_options_action_worker(self):
        import queue
        from types import SimpleNamespace
        from retrorecomp import gui_options
        seen = []

        class Options(gui_options.OptionsMixin):
            busy = updating = False
            def __init__(self):
                self.option_actions, self.messages = {}, queue.Queue()
                self.app = SimpleNamespace(after=lambda *args: None)
            def ensure_build_tools(self, again):
                return True
            def option_action_text(self, state):
                return ''
            def render_option_actions(self):
                pass

        window = Options()
        profile = SimpleNamespace(run_option_action=lambda name, step: seen.append(self.mark()) or 'done_key')
        window.start_option_action(profile, SimpleNamespace(name='pack', label='pack'))
        until = time.monotonic() + 10
        while window.option_actions['pack']['phase'] == 'working' and time.monotonic() < until:
            time.sleep(0.02)
        self.assertEqual(seen, [True])

    def scanned(self, paths, folder):
        """What the import scan saw: (marked, on the window's thread), once per scan; the window's own reading is a fake."""
        import queue
        from types import SimpleNamespace
        from retrorecomp import gui_queue
        seen = []

        class Queue(gui_queue.QueueMixin):
            items, line, system_mode = {}, None, 'auto'
            def __init__(self):
                self.cancel, self.messages = threading.Event(), queue.Queue()
                self.progress = SimpleNamespace(start=lambda: None, stop=lambda: None)
                self.output = SimpleNamespace(get=lambda: str(folder))
                self.app = SimpleNamespace(after=lambda *args: None)
            def may_add(self):
                return True
            def set_controls(self, on):
                pass
            def set_status(self, *args, **values):
                pass
            def tr(self, key, **values):
                return key
            def _finish_adding(self):
                pass
            def offer_compiled(self, added):
                pass
            def _expand_paths(self, paths, found, cancel, notice, suspects):
                seen.append((TheWindowsWorkersAreMarked.mark(), threading.current_thread() is threading.main_thread()))
                return [], []                                  # where the scan builds a detection runtime

        Queue().import_paths(paths)
        until = time.monotonic() + 10
        while not seen and time.monotonic() < until:
            time.sleep(0.02)
        return seen

    def test_the_import_scan_worker(self):
        folder = Path(tempfile.mkdtemp(prefix='rr-scan-'))
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        self.assertEqual(self.scanned([folder], folder), [(True, False)])     # a folder: the scan goes to its worker

    def test_a_dropped_chd_is_read_on_the_scans_worker(self):
        # The fourth review's N1: a CHD's reader is built under the shared-setup lock, which a paused conversion may hold; read
        # on the window's thread it would freeze the window. One plain CHD goes to the worker, as a folder does.
        folder = Path(tempfile.mkdtemp(prefix='rr-scan-'))
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        disc = folder / 'Game (Europe).chd'
        disc.write_bytes(b'MComprHD')
        self.assertEqual(self.scanned([disc], folder), [(True, False)])

    def test_a_built_chd_reader_takes_no_setup_lock(self):
        from unittest import mock
        from retrorecomp import chd_native
        folder = Path(tempfile.mkdtemp(prefix='rr-chd-'))
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        reader = folder / 'reader.exe'
        reader.write_bytes(b'')
        with mock.patch.object(chd_native, 'tool_path', return_value=reader), \
             mock.patch.object(chd_native, 'ensure_tool', side_effect=AssertionError('the setup lock was taken')), \
             mock.patch.object(chd_native.subprocess, 'Popen', side_effect=OSError('no reader here')):
            with self.assertRaises(OSError):              # reached the reader's start, never ensure_tool
                chd_native.ChdHunks(folder / 'Game.chd', emit=lambda text: None)


class RunAgainAfterAPause(unittest.TestCase):
    """The lead's R4: a conversion that failed after a pause held it is converted again once, unchanged, its imported discoveries
    kept; a second failure goes on to the usual retry."""

    def admitted(self, outcomes, paused):
        from unittest import mock
        from retrorecomp import batch
        calls = []
        def convert_one(*args):
            calls.append(args)
            if paused and len(calls) == 1:
                core_budget.pause(); core_budget.resume()                   # a pause during the first conversion
            return dict(outcomes[len(calls) - 1])
        item = mock.Mock(system='nes', sha256='ab' * 32, title='Game')
        args = (0, item, 1, None, None, None, None, None, lambda text: None)
        with mock.patch.object(batch, '_convert_one', convert_one), \
                mock.patch('retrorecomp.knowledge.recipe_directory', return_value=None), \
                mock.patch('retrorecomp.knowledge.imported_record', return_value=None), \
                mock.patch('retrorecomp.knowledge.imported_observations', return_value=None), \
                mock.patch('retrorecomp.knowledge.imported_game', return_value=None):
            result = batch._convert_admitted(1, *args)
        return result, calls

    def test_a_failure_after_a_pause_is_converted_again_once_unchanged(self):
        result, calls = self.admitted([{'status': 'error'}, {'status': 'success'}], paused=True)
        self.assertEqual(result['status'], 'success')
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0], calls[1])                                 # the same inputs

    def test_a_failure_without_a_pause_is_not_converted_again(self):
        result, calls = self.admitted([{'status': 'error'}, {'status': 'success'}], paused=False)
        self.assertEqual((result['status'], len(calls)), ('error', 1))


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


class PausedTimeCountsInNoLimit(Folder):
    """The lead's choice B (7 December 2026): a step held longer than its own limit goes on at the resume."""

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

    def test_a_new_step_waits_for_the_resume_and_the_pause_is_counted(self):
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

    def test_the_timings_leave_the_pause_out_and_the_report_says_it(self):
        from retrorecomp import timings
        recorder, token = timings.start()
        try:
            core_budget.pause()
            time.sleep(0.6)
            core_budget.resume()
            self.assertLess(recorder.snapshot()['total'], 0.3)
            self.assertGreaterEqual(timings.paused_seconds(), 0.55)
        finally:
            timings.stop(token)

    def test_a_library_lock_waited_for_through_a_pause_does_not_time_out(self):
        from retrorecomp.library import entry_lock
        entry = self.folder / 'entry'
        taken, outcome = threading.Event(), {}
        def holder():
            with entry_lock(entry, timeout=5):
                taken.set()
                time.sleep(2.0)                           # held across the pause, as a suspended conversion would
        def waiter():
            try:
                with entry_lock(entry, timeout=1):         # less than the time it waits, all of it paused but 0.5 s
                    outcome['got'] = True
            except TimeoutError as error:
                outcome['error'] = error
        first = threading.Thread(target=holder)
        first.start()
        taken.wait(5)
        core_budget.pause()
        second = threading.Thread(target=waiter)
        second.start()
        time.sleep(1.7)
        core_budget.resume()
        first.join(10)
        second.join(10)
        self.assertEqual(outcome, {'got': True})


if __name__ == '__main__':
    unittest.main()
