"""Pause and resume the running conversions (U13, Arthur's Q8: « a paused conversion keeps its memory and resumes at once »).

The lead's way (7 December 2026): no checkpoint in a converter, so no stamp moves. A pause suspends the process trees of the
conversions: every build or validation process core registered while it runs (core._PROCESSES, the ones Stop kills) and all
their descendants. A suspended process only waits: it keeps its memory, its files and its pipes as they were, and a resumed one
goes on from the instruction it stopped at, so what it writes is what it would have written (tests/test_conversion_pause.py
suspends a compiler and a two-level tree mid-run and compares their output byte for byte).

- Windows: NtSuspendProcess / NtResumeProcess on a handle held from the suspension to the resume (a pid cannot be reused
  meanwhile); the tree from a Toolhelp snapshot.
- Linux: SIGSTOP / SIGCONT; the tree from /proc/<pid>/stat.

While paused a sweeper looks again every SWEEP_SECONDS: a process a conversion started just before the pause (a phase already
past core_budget's gate) is suspended in turn. The games the player starts are never in core._PROCESSES, nor under them, so
they are never paused. Nothing new starts meanwhile: core_budget.pause() holds the batch's admission and every phase that asks
the budget.

Time paused counts nowhere (the lead's choice B, 7 December 2026): core's step limits (120 s to 2 h) and the conversion timings
read a clock that stops while paused (core._work_clock, timings, core_budget.paused_seconds), so a step held for twenty minutes
goes on at the resume and no report figure counts the pause. The processes a converter starts outside core.run_process (UPX, the
Z80 chain's headless runs, the compiled-code cache) are not registered, so never suspended: they run to their end during a pause
(their own limits never trip) and the conversion then waits at its next step (core.run_process and the budget wait while paused).
The validation runs count frames, never the wall clock, and the frame rates in the reports are the machines' nominal ones: a
suspended run sees only a long frame.

Interface only: no conversion reads this module (stamp_inputs.INTERFACE_MODULES).
"""
from __future__ import annotations

import os
import threading

from . import core_budget

SWEEP_SECONDS = 0.5
PROCESS_SUSPEND_RESUME = 0x0800
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def _roots() -> set[int]:
    """The pids of the build and validation processes the conversions run now."""
    from . import core
    with core._PROCESSES_LOCK:
        processes = list(core._PROCESSES)
    return {process.pid for process in processes if process.poll() is None}


def descendants(roots: set[int], parents: dict[int, int]) -> list[int]:
    """`roots` and every process under them, parents before their children (a parent stopped first starts nothing new).
    `parents` maps each pid to its parent's. Pure, for the tests."""
    children: dict[int, list[int]] = {}
    for pid, parent in parents.items():
        if pid != parent:
            children.setdefault(parent, []).append(pid)
    order, seen, queue = [], set(), [pid for pid in sorted(roots) if pid in parents]
    while queue:
        pid = queue.pop(0)
        if pid in seen:
            continue
        seen.add(pid)
        order.append(pid)
        queue.extend(sorted(children.get(pid, ())))
    return order


if os.name == 'nt':
    import ctypes
    from ctypes import wintypes

    class _Entry(ctypes.Structure):
        _fields_ = [('dwSize', wintypes.DWORD), ('cntUsage', wintypes.DWORD), ('th32ProcessID', wintypes.DWORD),
                    ('th32DefaultHeapID', ctypes.c_size_t), ('th32ModuleID', wintypes.DWORD), ('cntThreads', wintypes.DWORD),
                    ('th32ParentProcessID', wintypes.DWORD), ('pcPriClassBase', ctypes.c_long), ('dwFlags', wintypes.DWORD),
                    ('szExeFile', ctypes.c_wchar * 260)]

    def _api():
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        ntdll = ctypes.WinDLL('ntdll')
        for library, name, result, arguments in (
                (kernel, 'CreateToolhelp32Snapshot', wintypes.HANDLE, [wintypes.DWORD, wintypes.DWORD]),
                (kernel, 'Process32FirstW', wintypes.BOOL, [wintypes.HANDLE, ctypes.POINTER(_Entry)]),
                (kernel, 'Process32NextW', wintypes.BOOL, [wintypes.HANDLE, ctypes.POINTER(_Entry)]),
                (kernel, 'OpenProcess', wintypes.HANDLE, [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]),
                (kernel, 'CloseHandle', wintypes.BOOL, [wintypes.HANDLE]),
                (ntdll, 'NtSuspendProcess', ctypes.c_long, [wintypes.HANDLE]),
                (ntdll, 'NtResumeProcess', ctypes.c_long, [wintypes.HANDLE])):
            function = getattr(library, name)
            function.restype, function.argtypes = result, arguments
        return kernel, ntdll

    def _parents() -> dict[int, int]:
        kernel, _ = _api()
        snapshot = kernel.CreateToolhelp32Snapshot(0x2, 0)      # TH32CS_SNAPPROCESS
        if not snapshot or snapshot == wintypes.HANDLE(-1).value:
            return {}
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
        return parents

    def _suspend(pid: int):
        kernel, ntdll = _api()
        handle = kernel.OpenProcess(PROCESS_SUSPEND_RESUME | PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return None
        if ntdll.NtSuspendProcess(handle) != 0:
            kernel.CloseHandle(handle)
            return None
        return handle

    def _resume(pid: int, handle) -> None:
        kernel, ntdll = _api()
        ntdll.NtResumeProcess(handle)
        kernel.CloseHandle(handle)
else:
    import signal

    def _parents() -> dict[int, int]:
        parents = {}
        try:
            names = os.listdir('/proc')
        except OSError:
            return parents
        for name in names:
            if not name.isdigit():
                continue
            try:
                with open(f'/proc/{name}/stat', 'rb') as stat:
                    fields = stat.read().rsplit(b')', 1)[1].split()
                parents[int(name)] = int(fields[1])
            except (OSError, IndexError, ValueError):
                continue
        return parents

    def _suspend(pid: int):
        try:
            os.kill(pid, signal.SIGSTOP)
        except OSError:
            return None
        return pid

    def _resume(pid: int, handle) -> None:
        try:
            os.kill(pid, signal.SIGCONT)
        except OSError:
            pass


class Pause:
    """The window's one pause: `start()` suspends the conversions' trees and keeps suspending what appears under them,
    `stop()` resumes everything it suspended. Both are quick and may be called from the window's thread."""

    def __init__(self, roots=_roots):
        self._roots = roots
        self._held: dict[int, object] = {}
        self._lock = threading.Lock()
        self._on = threading.Event()
        self._ended = threading.Event()
        self._sweeper = None

    @property
    def active(self) -> bool:
        return self._on.is_set()

    def suspended(self) -> list[int]:
        with self._lock:
            return list(self._held)

    def start(self) -> None:
        if self._on.is_set():
            return
        core_budget.pause()             # first: nothing new starts while the trees are taken
        self._ended.clear()
        self._on.set()
        self.sweep()
        self._sweeper = threading.Thread(target=self._sweep_while_on, name='conversion-pause', daemon=True)
        self._sweeper.start()

    def stop(self) -> None:
        if not self._on.is_set():
            return
        self._on.clear()
        self._ended.set()
        sweeper, self._sweeper = self._sweeper, None
        if sweeper is not None and sweeper is not threading.current_thread():
            sweeper.join(timeout=5)
        with self._lock:
            held, self._held = self._held, {}
        for pid, handle in reversed(list(held.items())):      # children first, then their parents
            _resume(pid, handle)
        core_budget.resume()

    def sweep(self) -> int:
        """Suspend every process of the trees not suspended yet; returns how many were taken now."""
        roots = self._roots()
        if not roots:
            return 0
        taken = 0
        for pid in descendants(roots, _parents()):
            with self._lock:
                if not self._on.is_set() or pid in self._held or pid == os.getpid():
                    continue
                handle = _suspend(pid)
                if handle is not None:
                    self._held[pid] = handle
                    taken += 1
        return taken

    def _sweep_while_on(self) -> None:
        while self._on.is_set():
            self.sweep()
            self._ended.wait(SWEEP_SECONDS)
