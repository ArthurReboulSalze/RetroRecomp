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

import ctypes
import os
import threading

# Memory counted for one compiler job: typical large units fit; a build has at most a unit or two beyond it.
COMPILE_JOB_MB = 512
# A build cannot use more jobs than this from the environment variable.
MAX_REQUESTED_JOBS = 64

_LOCK = threading.Lock()
_RUNNING = 0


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


def compile_jobs() -> int:
    """The -j of a compiler build starting now."""
    requested = os.environ.get('RETRO_RECOMP_BUILD_JOBS')
    if requested:
        return max(1, min(MAX_REQUESTED_JOBS, int(requested), share()))
    return workers(share(), per_worker_mb=COMPILE_JOB_MB)
