"""One CPU budget for the conversions running now.

How many compiler jobs build a game, or how many processes check it side by side, never changes what is built or checked:
only how long it takes. So this module is in no stamp (stamp_inputs.INTERFACE_MODULES).

Every conversion of a batch or of the queue is counted from its start to its end (timings.start and timings.stop, which
batch._convert_one calls around each game). Each phase asks again when it starts: a lone conversion, or the last one of a
batch, gets the whole PC; eight at once get an eighth each. Nothing is cached, so a conversion that began alone and is
joined by others keeps its running phase and takes its smaller share from the next one on.

- ``share()``: logical CPUs // conversions running (at least 1). Outside a counted conversion (a tool, a test, the shared
  builds a batch makes before its workers) it is the static share of ``platforms.compilation_budget``, else every CPU.
- ``workers(units, per_worker_mb=0)``: for an inner pool of ``units`` independent processes:
  ``replay_routes(rows, run, workers=core_budget.workers(len(rows), per_worker_mb=...))``.
- ``compile_jobs()``: the -j of a compiler build. RETRO_RECOMP_BUILD_JOBS still wins, within the share.

Memory bounds the answers: the free physical memory, divided between the conversions running, must hold every process
asked for. The figures were measured on 28 November 2026 (Windows, llvm-mingw): clang's largest process 737 MB on the
35 MB step index of a CPS-1 build and 326 MB on a 7 MB Game Boy Advance unit; a build's other units under 200 MB. Only
those two machines and one Nintendo 64 run were measured: the memory classes of ``LIGHT_MB``, ``MEDIUM_MB`` and ``HEAVY_MB``
below are estimates for the others (the PlayStation is in the 4 GB class with no measured figure).

Two edges of the share rule are accepted: a phase keeps the share it started with, so a lone conversion compiling at -j 24
that eleven others join overlaps them until its phase ends (bounded by the free-memory read and the phase's length); and the
divisor counts conversions, not demand, so twelve running with six in a one-thread stretch still give -j 2 to each compiler.

Pause (U13, the window's Pause button, 7 December 2026): ``pause()`` and ``resume()``. While paused, the admission lets no new
conversion start, every phase of a conversion that asks the budget (``share``, ``workers``, ``compile_jobs``) waits on its own
thread for the resume, and the paused conversions hold no share: the processes they run are suspended (conversion_pause), so the
CPUs are the PC's again, and they take their share back with the next phase after the resume. Asked from the main thread (the
window, a tool) nothing ever waits.

``admission_limit(system_id)`` says how many conversions of a machine the memory (and the graphics card) let run at once
(the time estimate divides by it); a conversion kept waiting for more than ``WAIT_NOTICE_SECONDS`` is told to the listeners
of ``wait_notices`` (the queue's log line "waiting for memory").
"""
from __future__ import annotations

import contextlib
import ctypes
import os
import threading
import time

# Memory counted for one compiler job: typical large units fit; a build has at most a unit or two beyond it.
COMPILE_JOB_MB = 512
# A build cannot use more jobs than this from the environment variable.
MAX_REQUESTED_JOBS = 64

# Memory one whole conversion may hold at its largest moment, MB, by machine (estimates, see the module docstring): the
# cartridges of the 8-bit machines are light; the 16-bit machines, Neo Geo and the computers hold larger builds and several
# game processes (medium); every other machine (CPS-1 and CPS-2, the 32- and 64-bit ones, the discs) is heavy.
LIGHT_MB, MEDIUM_MB, HEAVY_MB = 1024, 2048, 4096
LIGHT = ('sms', 'gg', 'gb', 'gbc', 'nes', 'sg1000', 'coleco', 'msx', 'msx2', 'msx2plus', 'zxs', 'cpc', 'scummvm', 'gnw')
MEDIUM = ('md', 'snes', 'pce', 'x68', 'amiga', 'a1200', 'atarist', 'ng')
# The Commodore 64 stays in the default heavy class: its C++ core has no measured figure yet.
# Machines whose runs share one graphics card: no more than this many conversions at once until an A/B is measured.
GPU_BOUND = {'n64': 4}
# Conversions together may count on this share of the physical memory.
MEMORY_SHARE = 0.75
# A conversion kept waiting by the admission for this long is told to the listeners of wait_notices (once).
WAIT_NOTICE_SECONDS = 5.0

_LOCK = threading.Lock()
_RUNNING = 0
_ADMITTED: list[str] = []
_ADMISSION = threading.Condition()
_LISTENERS: list = []


_RESUMED = threading.Event()
_RESUMED.set()
_PAUSES = 0                        # the pauses that hold now (a count: a second one never opens the first)
_PAUSED_TOTAL = 0.0                # seconds paused before the present pause
_PAUSED_SINCE: float | None = None
_PARKED: dict = {}                 # what waits for the resume: a conversion's recorder (or a thread) -> its waiting threads


def pause() -> None:
    """The window's Pause: no conversion starts, no phase begins (see the module's docstring)."""
    global _PAUSED_SINCE, _PAUSES
    with _LOCK:
        _PAUSES += 1
        if _PAUSED_SINCE is None:
            _PAUSED_SINCE = time.monotonic()
        _RESUMED.clear()


def resume(every: bool = False) -> None:
    """The window's Resume: what waited goes on at once, once the last pause that holds ends (`every`: all of them, for the
    exit paths)."""
    global _PAUSED_TOTAL, _PAUSED_SINCE, _PAUSES
    with _LOCK:
        _PAUSES = 0 if every else max(0, _PAUSES - 1)
        if _PAUSES:
            return
        if _PAUSED_SINCE is not None:
            _PAUSED_TOTAL += time.monotonic() - _PAUSED_SINCE
            _PAUSED_SINCE = None
        _RESUMED.set()
    with _ADMISSION:
        _ADMISSION.notify_all()


def _conversion_key():
    """Which conversion the calling thread works for: its timings recorder (a pool worker shares it), else the thread."""
    from . import timings
    recorder = timings.current()
    return recorder if recorder is not None else threading.get_ident()


@contextlib.contextmanager
def parked():
    """Around a wait that holds a conversion still while paused: the gate below, a step's wait on a registered (suspended)
    process, a pipe worker's answer. `held()` counts the conversions with such a wait."""
    key = _conversion_key()
    with _LOCK:
        _PARKED[key] = _PARKED.get(key, 0) + 1
    try:
        yield
    finally:
        with _LOCK:
            left = _PARKED[key] - 1
            if left:
                _PARKED[key] = left
            else:
                del _PARKED[key]


def held() -> tuple[int, int]:
    """(conversions counted now, those of them waiting for the resume): the window says « Paused » only when they are equal."""
    with _LOCK:
        return _RUNNING, sum(1 for key in _PARKED if not isinstance(key, int))


def paused() -> bool:
    return not _RESUMED.is_set()


def paused_seconds() -> float:
    """The seconds the conversions were held by the Pause since this process started, the present pause included: core's step
    limits and the conversion timings count only the time the work could run (core._work_clock, timings.Recorder)."""
    with _LOCK:
        return _PAUSED_TOTAL + (time.monotonic() - _PAUSED_SINCE if _PAUSED_SINCE is not None else 0.0)


def wait_resumed() -> None:
    """core.run_process before a new step: waits while paused, on a conversion's thread only. StopRequested when « Stop now » or
    the window's close came meanwhile: core looked at Stop before the wait, and a step started after it is one nothing kills."""
    from . import core
    _wait_resumed()
    if core.stop_requested() and not _window_own():
        raise core.StopRequested('Arrêt demandé.')


def hold_while_paused() -> None:
    """The batch's scheduling loop: waits while paused and never raises, it looks at Stop itself and still collects its results."""
    _wait_resumed()


def _window_own() -> bool:
    """The window's thread, or a thread of the window's own work (core.outside_conversions: a cover, the ScummVM pack, the
    scan of dropped games): never held by the Pause, which only the conversions wait for (the fourth review's N2)."""
    from . import core
    return core._window_own()


def _wait_resumed() -> None:
    """A conversion's phase starting while paused waits here (never the window's own work: the window asks the budget too)."""
    if not _RESUMED.is_set() and not _window_own():
        with parked():
            _RESUMED.wait()


def enter() -> None:
    """A conversion starts. Its builds go through the compiled-code cache as Options says (object_store.activate: the
    variables every CMake build of the conversion inherits; like this budget, it changes how long a build takes, never
    what it builds)."""
    global _RUNNING
    with _LOCK:
        _RUNNING += 1
    from . import object_store
    try:
        object_store.activate()
    except (OSError, ValueError):
        pass                             # an unreadable preferences file or tools folder: builds go on without the cache


def leave() -> None:
    """A conversion ended."""
    global _RUNNING
    with _LOCK:
        _RUNNING = max(0, _RUNNING - 1)


def counted() -> bool:
    """Whether a conversion is counted now (a batch or the queue is converting)."""
    return _RUNNING > 0


def running() -> int:
    """The conversions running now, at least 1."""
    return max(1, _RUNNING)


def share() -> int:
    """The logical CPUs one conversion may use for the phase it starts now."""
    from . import platforms
    _wait_resumed()
    # the window's own work asking while paused: the conversions hold no share, their processes are suspended
    running = 0 if paused() and _window_own() else _RUNNING
    if running:
        return max(1, platforms.available_cpus() // running)
    budget = platforms._BUILD_BUDGET.get()
    return max(1, budget if budget is not None else platforms.available_cpus())


class _MemoryStatus(ctypes.Structure):
    _fields_ = [('dwLength', ctypes.c_uint32), ('dwMemoryLoad', ctypes.c_uint32)] + [(name, ctypes.c_uint64) for name in (
        'ullTotalPhys', 'ullAvailPhys', 'ullTotalPageFile', 'ullAvailPageFile', 'ullTotalVirtual', 'ullAvailVirtual',
        'ullAvailExtendedVirtual')]


def free_memory_mb() -> int | None:
    """The physical memory free for new processes, in MB; None when the system does not say."""
    try:
        if os.name == 'nt':
            status = _MemoryStatus(dwLength=ctypes.sizeof(_MemoryStatus))
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return None
            return status.ullAvailPhys >> 20
        with open('/proc/meminfo', encoding='ascii') as lines:
            for line in lines:
                if line.startswith('MemAvailable:'):
                    return int(line.split()[1]) >> 10
    except (OSError, ValueError, AttributeError):
        return None
    return None


def workers(units: int, per_worker_mb: int = 0) -> int:
    """How many of ``units`` independent processes to run side by side: the share, and the memory when ``per_worker_mb``
    (the peak of one process) is given. At least 1."""
    count = max(1, min(int(units), share()))
    if per_worker_mb and count > 1:
        free = free_memory_mb()
        if free is not None:
            count = max(1, min(count, free // running() // per_worker_mb))
    return count


def total_memory_mb() -> int | None:
    """The physical memory of the PC, in MB; None when the system does not say."""
    try:
        if os.name == 'nt':
            status = _MemoryStatus(dwLength=ctypes.sizeof(_MemoryStatus))
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return None
            return status.ullTotalPhys >> 20
        return os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES') >> 20
    except (OSError, ValueError, AttributeError):
        return None


def conversion_mb(system_id: str) -> int:
    return LIGHT_MB if system_id in LIGHT else MEDIUM_MB if system_id in MEDIUM else HEAVY_MB


def max_conversions() -> int:
    """The most conversions this PC may be asked to run at once: its logical CPUs, within the memory of light ones."""
    from . import platforms
    count, total = platforms.available_cpus(), total_memory_mb()
    if total is not None:
        count = min(count, int(total * MEMORY_SHARE) // LIGHT_MB)
    return max(1, count)


def automatic_conversions() -> int:
    """The "automatic" number: one conversion per physical core (half the logical CPUs), within the maximum. A conversion
    has stretches on one core (its code generation, its packing), so more conversions keep the cores busy; each still
    gets the CPUs of its share for its compiler and its runs, and the last ones get more."""
    from . import platforms
    return max(1, min(max_conversions(), platforms.available_cpus() // 2))


def resolve_conversions(value: int) -> int:
    """The number asked for (0: automatic), never above what this PC may run."""
    return automatic_conversions() if value <= 0 else min(value, max_conversions())


def _fits(system_id: str) -> bool:
    if not _ADMITTED:
        return True             # a conversion alone always runs, however large
    cap = GPU_BOUND.get(system_id)
    if cap is not None and _ADMITTED.count(system_id) >= cap:
        return False
    total = total_memory_mb()
    return total is None or sum(map(conversion_mb, _ADMITTED)) + conversion_mb(system_id) <= int(total * MEMORY_SHARE)


def admission_limit(system_id: str) -> int:
    """The most conversions of this machine the memory and the graphics card let run at once (at least 1): what the admission
    allows when only this machine is converting. The time estimate divides by the lesser of this and the jobs."""
    total = total_memory_mb()
    limit = max_conversions() if total is None else max(1, int(total * MEMORY_SHARE) // conversion_mb(system_id))
    cap = GPU_BOUND.get(system_id)
    return max(1, limit if cap is None else min(limit, cap))


@contextlib.contextmanager
def wait_notices(listener):
    """While inside, ``listener(system_id, running)`` is called once for each conversion that waits in the admission for more
    than WAIT_NOTICE_SECONDS, from the thread that waits (it must be quick and thread-safe); ``running`` is the conversions
    admitted now."""
    with _LOCK:
        _LISTENERS.append(listener)
    try:
        yield
    finally:
        with _LOCK:
            if listener in _LISTENERS:
                _LISTENERS.remove(listener)


def _tell_waiting(system_id: str, running: int) -> None:
    with _LOCK:
        listeners = list(_LISTENERS)
    for listener in listeners:
        try:
            listener(system_id, running)
        except Exception as error:       # a log line must never stop a conversion
            from .game_logs import swallowed
            swallowed('memory wait', error)


@contextlib.contextmanager
def admission(system_id: str, stopped=lambda: False):
    """Hold one conversion of `system_id` until the memory (and the graphics card) have room for it beside the ones
    running. `stopped()` true lets it through at once: the conversion then stops by itself. A wait longer than
    WAIT_NOTICE_SECONDS is told once to the wait_notices listeners. Nothing orders the waiters: a light game may pass a
    heavy one that waits."""
    with _ADMISSION:
        began, told = time.monotonic(), False
        while not stopped() and (paused() or not _fits(system_id)):
            if paused():
                began = time.monotonic()        # a pause is no wait for memory: the notice counts from the resume
            elif not told and time.monotonic() - began >= WAIT_NOTICE_SECONDS:
                told = True
                _tell_waiting(system_id, len(_ADMITTED))
            _ADMISSION.wait(0.5)
        _ADMITTED.append(system_id)
    try:
        yield
    finally:
        with _ADMISSION:
            _ADMITTED.remove(system_id)
            _ADMISSION.notify_all()


def compile_jobs() -> int:
    """The -j of a compiler build starting now."""
    requested = os.environ.get('RETRO_RECOMP_BUILD_JOBS')
    if requested:
        return max(1, min(MAX_REQUESTED_JOBS, int(requested), share()))
    return workers(share(), per_worker_mb=COMPILE_JOB_MB)
