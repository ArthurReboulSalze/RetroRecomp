"""Pause and resume the running conversions (U13, Arthur's Q8: « a paused conversion keeps its memory and resumes at once »).

The lead's way (7 December 2026): no checkpoint in a converter. A pause suspends the process trees of the conversions: every
build, validation or helper process core registered (core._PROCESSES: the steps of core.run_process, which every converter's
process now goes through, and the pipe workers of a conversion, core.core_process) and the processes under them. A suspended
process only waits: it keeps its memory, its files and its pipes, and a resumed one goes on from the instruction it stopped at
(tests/test_conversion_pause.py suspends a compiler and a two-level tree mid-run, their CPU time standing still, and compares
their output byte for byte). The time paused counts in no step limit and in no timing (core._work_clock, timings), and nothing
new starts meanwhile (core_budget.pause holds the batch's admission and every phase and step that asks).

Only processes tied to a conversion are touched (the review of 7 December 2026, B1). A root is a process core started and
holds; a child is taken only if its creation time lies between its parent's and the moment the process list was read, the
parent being a process this pause holds a handle to (Windows keeps a dead parent's pid in its children: an older « child » is a
stranger that got a free pid, and is left alone, as psutil does). Every process is suspended through a handle opened on it
and kept to the resume (Windows), or a pidfd (Linux): a pid freed meanwhile can never point at another process.

A converter that dies while paused (a kill, a crash) leaves nothing frozen: on Windows every suspended process is in a job that
kills it when the converter's handles close (the flag is cleared before a normal resume); on Linux a small `sh` watcher, fed
the pids, kills them when its input closes without « resume ». The conversions are lost either way (as after Stop); nothing
was published. A converter killed together with its watcher (a kill of the whole process group on Linux) leaves the stopped
processes behind: they end with the session or a kill. A normal exit, an exception out of the window's loop, or the end of
the interpreter resumes everything first: gui.launch's finally around the window's loop (atexit alone would come too late,
after the interpreter joined the batch's threads, which wait for the resume), and atexit for a process without that loop.

Interface only: no conversion reads this module (stamp_inputs.INTERFACE_MODULES).
"""
from __future__ import annotations

import atexit
import os
import subprocess
import sys
import threading

from . import core_budget

SWEEP_SECONDS = 0.5
_ACTIVE: set = set()                # the pauses that hold now, resumed at exit
_ACTIVE_LOCK = threading.Lock()
_JOB = None                         # Windows: the converter's one job object (R1), made at the first pause
_JOB_LOCK = threading.Lock()
_FAR = 1 << 62


def _roots() -> dict[int, object]:
    """The build, validation and helper processes the conversions run now: pid -> its Popen (which holds a handle on it)."""
    from . import core
    with core._PROCESSES_LOCK:
        processes = list(core._PROCESSES)
    return {process.pid: process for process in processes if process.poll() is None}


def descendants(roots: dict[int, int], parents: dict[int, int], created: dict[int, int], seen_at: int) -> list[int]:
    """The roots (pid -> creation time) and every process under them, parents before their children (a parent stopped first
    starts nothing new). `parents`: pid -> the parent pid the system reports; `created`: pid -> creation time (a pid that cannot
    be opened is absent); `seen_at`: when the list was read. A child counts only when it was created after its parent and
    before the list was read: a stale parent pid (an older process) or a pid reused since is left out. Pure, for the tests."""
    children: dict[int, list[int]] = {}
    for pid, parent in parents.items():
        if pid != parent:
            children.setdefault(parent, []).append(pid)
    order, born = [], dict(roots)
    queue = sorted(roots)
    while queue:
        pid = queue.pop(0)
        if pid in order:
            continue
        order.append(pid)
        for child in sorted(children.get(pid, ())):
            when = created.get(child)
            if child in born or when is None or when < born[pid] or when > seen_at:
                continue
            born[child] = when
            queue.append(child)
    return order


if os.name == 'nt':
    import ctypes
    from ctypes import wintypes

    PROCESS_TERMINATE, PROCESS_SET_QUOTA = 0x0001, 0x0100
    PROCESS_SUSPEND_RESUME, PROCESS_QUERY_LIMITED_INFORMATION = 0x0800, 0x1000
    KILL_ON_JOB_CLOSE, EXTENDED_LIMIT_INFORMATION = 0x2000, 9

    class _Entry(ctypes.Structure):
        _fields_ = [('dwSize', wintypes.DWORD), ('cntUsage', wintypes.DWORD), ('th32ProcessID', wintypes.DWORD),
                    ('th32DefaultHeapID', ctypes.c_size_t), ('th32ModuleID', wintypes.DWORD), ('cntThreads', wintypes.DWORD),
                    ('th32ParentProcessID', wintypes.DWORD), ('pcPriClassBase', ctypes.c_long), ('dwFlags', wintypes.DWORD),
                    ('szExeFile', ctypes.c_wchar * 260)]

    class _Counters(ctypes.Structure):
        _fields_ = [(name, ctypes.c_uint64) for name in ('ReadOperationCount', 'WriteOperationCount', 'OtherOperationCount',
                                                         'ReadTransferCount', 'WriteTransferCount', 'OtherTransferCount')]

    class _Basic(ctypes.Structure):
        _fields_ = [('PerProcessUserTimeLimit', ctypes.c_int64), ('PerJobUserTimeLimit', ctypes.c_int64),
                    ('LimitFlags', wintypes.DWORD), ('MinimumWorkingSetSize', ctypes.c_size_t),
                    ('MaximumWorkingSetSize', ctypes.c_size_t), ('ActiveProcessLimit', wintypes.DWORD),
                    ('Affinity', ctypes.c_size_t), ('PriorityClass', wintypes.DWORD), ('SchedulingClass', wintypes.DWORD)]

    class _Extended(ctypes.Structure):
        _fields_ = [('BasicLimitInformation', _Basic), ('IoInfo', _Counters), ('ProcessMemoryLimit', ctypes.c_size_t),
                    ('JobMemoryLimit', ctypes.c_size_t), ('PeakProcessMemoryUsed', ctypes.c_size_t),
                    ('PeakJobMemoryUsed', ctypes.c_size_t)]

    _API = None

    def _api():
        global _API
        if _API is None:
            kernel = ctypes.WinDLL('kernel32', use_last_error=True)
            ntdll = ctypes.WinDLL('ntdll')
            filetime = ctypes.POINTER(ctypes.c_uint64)
            for library, name, result, arguments in (
                    (kernel, 'CreateToolhelp32Snapshot', wintypes.HANDLE, [wintypes.DWORD, wintypes.DWORD]),
                    (kernel, 'Process32FirstW', wintypes.BOOL, [wintypes.HANDLE, ctypes.POINTER(_Entry)]),
                    (kernel, 'Process32NextW', wintypes.BOOL, [wintypes.HANDLE, ctypes.POINTER(_Entry)]),
                    (kernel, 'OpenProcess', wintypes.HANDLE, [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]),
                    (kernel, 'CloseHandle', wintypes.BOOL, [wintypes.HANDLE]),
                    (kernel, 'GetProcessTimes', wintypes.BOOL, [wintypes.HANDLE, filetime, filetime, filetime, filetime]),
                    (kernel, 'GetSystemTimeAsFileTime', None, [filetime]),
                    (kernel, 'CreateJobObjectW', wintypes.HANDLE, [ctypes.c_void_p, wintypes.LPCWSTR]),
                    (kernel, 'SetInformationJobObject', wintypes.BOOL, [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p,
                                                                        wintypes.DWORD]),
                    (kernel, 'AssignProcessToJobObject', wintypes.BOOL, [wintypes.HANDLE, wintypes.HANDLE]),
                    (ntdll, 'NtSuspendProcess', ctypes.c_long, [wintypes.HANDLE]),
                    (ntdll, 'NtResumeProcess', ctypes.c_long, [wintypes.HANDLE])):
                function = getattr(library, name)
                function.restype, function.argtypes = result, arguments
            _API = kernel, ntdll
        return _API

    def _now() -> int:
        value = ctypes.c_uint64()
        _api()[0].GetSystemTimeAsFileTime(ctypes.byref(value))
        return value.value

    def _parents() -> tuple[dict[int, int], int]:
        """pid -> parent pid, and when the list was read (100 ns since 1601, the unit of a creation time)."""
        kernel, _ = _api()
        snapshot = kernel.CreateToolhelp32Snapshot(0x2, 0)      # TH32CS_SNAPPROCESS
        seen_at = _now()
        if not snapshot or snapshot == wintypes.HANDLE(-1).value:
            return {}, seen_at
        parents = {}
        try:
            entry = _Entry()
            entry.dwSize = ctypes.sizeof(_Entry)
            more = kernel.Process32FirstW(snapshot, ctypes.byref(entry))
            while more:
                parents[entry.th32ProcessID] = entry.th32ParentProcessID
                more = kernel.Process32NextW(snapshot, ctypes.byref(entry))
        finally:
            kernel.CloseHandle(snapshot)
        return parents, seen_at

    def _times(handle) -> list[int]:
        values = [ctypes.c_uint64() for _ in range(4)]
        if not _api()[0].GetProcessTimes(handle, *(ctypes.byref(value) for value in values)):
            return []
        return [value.value for value in values]

    def _open(pid: int):
        """(a handle on the process, its creation time), or None. The handle keeps the pid ours until it is closed."""
        kernel, _ = _api()
        handle = kernel.OpenProcess(PROCESS_SUSPEND_RESUME | PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_SET_QUOTA |
                                    PROCESS_TERMINATE, False, pid)
        if not handle:
            handle = kernel.OpenProcess(PROCESS_SUSPEND_RESUME | PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return None
        times = _times(handle)
        if not times:
            kernel.CloseHandle(handle)
            return None
        return handle, times[0]

    def _close(handle) -> None:
        _api()[0].CloseHandle(handle)

    def cpu_time(pid: int) -> int:
        """Kernel plus user time of a process, 100 ns (the tests read it: a suspended process's stands still)."""
        found = _open(pid)
        if not found:
            return -1
        times = _times(found[0])
        _close(found[0])
        return times[2] + times[3] if times else -1

    def _job():
        """The converter's one job object, made once for the life of this process (the second review's R1: a process once in a
        job stays in it, and a second job made at a later pause could refuse it, error 5). Every process a pause holds enters
        it; its kill flag is on only while a pause holds (`_job_kill`), so the converter's death kills only frozen processes."""
        global _JOB
        with _JOB_LOCK:
            if _JOB is None:
                _JOB = _api()[0].CreateJobObjectW(None, None) or 0
                if not _JOB:
                    print('[pause] no job object: a crash of the converter during a pause would leave its processes frozen',
                          file=sys.stderr)
            return _JOB

    def _job_kill(job, kill: bool) -> bool:
        limits = _Extended()
        limits.BasicLimitInformation.LimitFlags = KILL_ON_JOB_CLOSE if kill else 0
        return bool(_api()[0].SetInformationJobObject(job, EXTENDED_LIMIT_INFORMATION, ctypes.byref(limits),
                                                      ctypes.sizeof(limits)))

    def _suspend(handle, job) -> bool:
        kernel, ntdll = _api()
        if job:
            kernel.AssignProcessToJobObject(job, handle)       # if it fails, a hard kill of the converter leaves it frozen
        return ntdll.NtSuspendProcess(handle) == 0

    def _resume(handle) -> None:
        _api()[1].NtResumeProcess(handle)
else:
    import signal

    def _stat(pid: int):
        """(parent pid, start time in clock ticks since boot) from /proc, or None."""
        try:
            with open(f'/proc/{pid}/stat', 'rb') as stat:
                fields = stat.read().rsplit(b')', 1)[1].split()
            return int(fields[1]), int(fields[19])
        except (OSError, IndexError, ValueError):
            return None

    def _parents() -> tuple[dict[int, int], int]:
        parents = {}
        try:
            names = os.listdir('/proc')
        except OSError:
            return parents, _FAR
        for name in names:
            if name.isdigit():
                found = _stat(int(name))
                if found:
                    parents[int(name)] = found[0]
        return parents, _FAR            # Linux gives a dead parent's children to another: no stale parent; the start times decide

    def _open(pid: int):
        """(a pidfd on the process, its start time), or None: the pidfd keeps the process ours until it is closed."""
        try:
            handle = os.pidfd_open(pid)
        except (OSError, AttributeError):
            return None
        found = _stat(pid)
        if not found:
            os.close(handle)
            return None
        return handle, found[1]

    def _close(handle) -> None:
        try:
            os.close(handle)
        except OSError:
            pass

    def cpu_time(pid: int) -> int:
        try:
            with open(f'/proc/{pid}/stat', 'rb') as stat:
                fields = stat.read().rsplit(b')', 1)[1].split()
            return int(fields[11]) + int(fields[12])
        except (OSError, IndexError, ValueError):
            return -1

    def _job():
        return None

    def _job_kill(job, kill: bool) -> bool:
        return True

    def _signal(handle, number) -> bool:
        try:
            signal.pidfd_send_signal(handle, number)
            return True
        except OSError:
            return False

    def _suspend(handle, job) -> bool:
        return _signal(handle, signal.SIGSTOP)

    def _resume(handle) -> None:
        _signal(handle, signal.SIGCONT)


class Pause:
    """The window's one pause: `start()` suspends the conversions' trees and keeps suspending what appears under them, `stop()`
    resumes everything it suspended. Both are quick and may be called from the window's thread."""

    def __init__(self, roots=_roots):
        self._roots = roots
        self._held: dict[int, tuple[object, int]] = {}      # pid -> (its handle, its creation time)
        self._lock = threading.Lock()
        self._on = threading.Event()
        self._ended = threading.Event()
        self._sweeper = None
        self._job = None
        self._watcher = None
        self._settled = False

    @property
    def active(self) -> bool:
        return self._on.is_set()

    def suspended(self) -> list[int]:
        with self._lock:
            return list(self._held)

    def settled(self) -> bool:
        """Every process of the conversions is suspended: the last sweep found nothing new to take."""
        return self._on.is_set() and self._settled

    def start(self) -> None:
        if self._on.is_set():
            return
        core_budget.pause()             # first: nothing new starts while the trees are taken
        with _ACTIVE_LOCK:
            _ACTIVE.add(self)
            self._job = _job()
            if self._job and not _job_kill(self._job, True):
                print('[pause] the job could not be set to end frozen processes with the converter', file=sys.stderr)
        self._watcher = _watcher() if os.name != 'nt' else None
        self._ended.clear()
        self._settled = False
        self._on.set()
        try:
            self.sweep()
        except Exception as error:
            print(f'[pause] the first sweep failed: {error!r}', file=sys.stderr)
        self._sweeper = threading.Thread(target=self._sweep_while_on, name='conversion-pause', daemon=True)
        self._sweeper.start()

    def stop(self) -> None:
        if not self._on.is_set():
            return
        self._on.clear()
        self._ended.set()
        try:
            sweeper, self._sweeper = self._sweeper, None
            if sweeper is not None and sweeper is not threading.current_thread():
                sweeper.join(timeout=5)
            with self._lock:
                held, self._held = self._held, {}
            # a normal resume kills nothing: the flag goes first (kept while another pause holds); the job itself lives on.
            # Under the lock, once out of _ACTIVE: two pauses ending together, or one starting meanwhile, never lose the flag.
            with _ACTIVE_LOCK:
                _ACTIVE.discard(self)
                if self._job and not _ACTIVE and not _job_kill(self._job, False):
                    print('[pause] the job\'s kill flag could not be cleared: even a normal exit of the converter would end '
                          'these processes', file=sys.stderr)
            if self._watcher is not None:
                _watcher_resume(self._watcher)  # « resume » first: nothing between can make the watcher kill them
            for handle, _ in reversed(list(held.values())):     # children first, then their parents
                try:
                    _resume(handle)
                finally:
                    _close(handle)
        finally:
            self._job = self._watcher = None
            with _ACTIVE_LOCK:
                _ACTIVE.discard(self)
            core_budget.resume()

    def sweep(self) -> int:
        """Suspend every process of the trees not suspended yet; returns how many were taken now. While every root is held
        nothing can be born under them (they are suspended), so only a new root makes the next sweep read the process list."""
        roots = [pid for pid in self._roots() if pid != os.getpid()]
        with self._lock:
            if all(pid in self._held for pid in roots) and self._settled:
                return 0
        if not roots:
            self._settled = True
            return 0
        parents, seen_at = _parents()
        opened: dict[int, tuple[object, int]] = {}
        try:
            with self._lock:
                times = {pid: when for pid, (_, when) in self._held.items()}
            born = {}
            for pid in roots:
                if pid in times:
                    born[pid] = times[pid]
                    continue
                found = _open(pid)       # a root is a Popen core holds: its pid cannot be another process
                if found:
                    opened[pid] = found
                    times[pid] = born[pid] = found[1]
            self._open_children(roots, parents, seen_at, times, opened)
            taken = 0
            with self._lock:
                for pid in descendants(born, parents, times, seen_at):
                    if not self._on.is_set() or pid in self._held or pid not in opened:
                        continue
                    handle, when = opened.pop(pid)
                    if _suspend(handle, self._job):
                        self._held[pid] = (handle, when)
                        taken += 1
                        if self._watcher is not None:
                            _watcher_add(self._watcher, pid)
                    else:
                        _close(handle)
            self._settled = taken == 0
            return taken
        finally:
            for handle, _ in opened.values():
                _close(handle)

    @staticmethod
    def _open_children(roots, parents, seen_at, times, opened) -> None:
        """Open the children of what is accepted, one level after another, and keep one only if it was born after its parent
        and before the list was read; a stranger (an older process with a free pid as « parent ») is closed at once."""
        children: dict[int, list[int]] = {}
        for pid, parent in parents.items():
            if pid != parent:
                children.setdefault(parent, []).append(pid)
        stack, seen = list(roots), set(roots)
        while stack:
            parent = stack.pop()
            for child in children.get(parent, ()):
                if child == os.getpid() or child in seen:
                    continue
                seen.add(child)
                if child in times:
                    stack.append(child)
                    continue
                found = _open(child)
                if not found:
                    continue
                if found[1] < times.get(parent, _FAR) or found[1] > seen_at:
                    _close(found[0])
                    continue
                opened[child] = found
                times[child] = found[1]
                stack.append(child)

    def _sweep_while_on(self) -> None:
        while self._on.is_set():
            try:
                self.sweep()
            except Exception as error:        # a sweep that fails is said and tried again: the pause holds
                print(f'[pause] a sweep failed: {error!r}', file=sys.stderr)
            self._ended.wait(SWEEP_SECONDS)


def resume_all() -> None:
    """Every pause that holds, resumed: the exit paths (atexit, the window's loop ending in an exception)."""
    with _ACTIVE_LOCK:
        pauses = list(_ACTIVE)
    for pause in pauses:
        try:
            pause.stop()
        except Exception as error:      # the others are still resumed
            from .game_logs import swallowed
            swallowed('pause', error)
    core_budget.resume(every=True)


atexit.register(resume_all)


# --- Linux: the watcher that kills what this converter left stopped if it dies (on Windows the job does it) -----------------

_WATCHER = 'pids=""; while read -r p; do [ "$p" = resume ] && exit 0; pids="$pids $p"; done; [ -n "$pids" ] && kill -9 $pids'


def _watcher():
    try:
        return subprocess.Popen(['sh', '-c', _WATCHER], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, start_new_session=True, text=True, encoding='utf-8', errors='replace')
    except OSError:
        return None


def _watcher_add(watcher, pid: int) -> None:
    try:
        watcher.stdin.write(f'{pid}\n')
        watcher.stdin.flush()
    except (OSError, ValueError):
        pass


def _watcher_resume(watcher) -> None:
    try:
        watcher.stdin.write('resume\n')
        watcher.stdin.close()
        watcher.wait(timeout=5)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
