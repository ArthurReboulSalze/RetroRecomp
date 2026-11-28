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
35 MB step index of a CPS-1 build and 326 MB on a 7 MB Game Boy Advance unit; a build's other units under 200 MB.
"""
from __future__ import annotations

import contextlib
import ctypes
import os
import threading

# Memory counted for one compiler job: typical large units fit; a build has at most a unit or two beyond it.
COMPILE_JOB_MB = 512
# A build cannot use more jobs than this from the environment variable.
MAX_REQUESTED_JOBS = 64

# Memory one whole conversion may hold at its largest moment, MB, by machine: the cartridges of the 8-bit machines are
# light; the 16-bit machines and the computers hold larger builds and several game processes; the others (CPS, Neo Geo's
# kind of sizes aside, 32 and 64 bits, discs) are heavy. See MEASURED below.
LIGHT_MB, MEDIUM_MB, HEAVY_MB = 1024, 2048, 4096
LIGHT = ('sms', 'gg', 'gb', 'gbc', 'nes', 'sg1000', 'coleco', 'msx', 'msx2', 'msx2plus', 'zxs', 'cpc', 'scummvm')
MEDIUM = ('md', 'snes', 'pce', 'x68', 'amiga', 'a1200', 'atarist', 'ng')
# Machines whose runs share one graphics card: no more than this many conversions at once until an A/B is measured.
GPU_BOUND = {'n64': 4}
# Conversions together may count on this share of the physical memory.
MEMORY_SHARE = 0.75

_LOCK = threading.Lock()
_RUNNING = 0
_ADMITTED: list[str] = []
_ADMISSION = threading.Condition()


def enter() -> None:
    """A conversion starts."""
    global _RUNNING
    with _LOCK:
        _RUNNING += 1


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
    if _RUNNING:
        return max(1, platforms.available_cpus() // _RUNNING)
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


@contextlib.contextmanager
def admission(system_id: str, stopped=lambda: False):
    """Hold one conversion of `system_id` until the memory (and the graphics card) have room for it beside the ones
    running. `stopped()` true lets it through at once: the conversion then stops by itself."""
    with _ADMISSION:
        while not stopped() and not _fits(system_id):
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
