"""The window's « Convert at low priority » option (Options; off unless the player turns it on).

While the conversion line runs, what converts yields the processor to the player's other programs:

- Windows: the converter process takes the below-normal class, which the compilers, packers and games it starts
  inherit; the class it had comes back when the line ends. The window's own thread is raised within that class to a
  normal thread's priority, and the games the player starts meanwhile are given the normal class (`player_flags`).
- Linux: the line's thread is niced; the threads and processes it starts inherit that, the window's thread keeps its own.

CPU priority only: disk and memory priority are unchanged. Interface only: no conversion reads this.
"""
from __future__ import annotations

import contextlib
import os
import threading

NORMAL_CLASS, IDLE_CLASS, BELOW_NORMAL_CLASS = 0x20, 0x40, 0x4000
THREAD_HIGHEST = 2              # in the below-normal class: the base priority of a normal program's thread
THREAD_BELOW_NORMAL = -1
_lowered = False


def player_flags() -> int:
    """`creationflags` for a game the player starts: the normal class while a low-priority line runs, else 0."""
    return NORMAL_CLASS if _lowered else 0


def background_thread():
    """Lower the calling thread, one the window started for work it does not wait on (the front-end's scan of a machine):
    below normal on Windows, niced on Linux. For a thread that ends with its work: nothing is restored."""
    if os.name == 'nt':
        with contextlib.suppress(OSError, AttributeError):
            kernel = _kernel()
            thread = kernel.OpenThread(0x20 | 0x40, False, threading.get_native_id())
            if thread:
                kernel.SetThreadPriority(thread, THREAD_BELOW_NORMAL)
                kernel.CloseHandle(thread)
    else:
        with contextlib.suppress(OSError):
            os.nice(10)         # this thread only on Linux


@contextlib.contextmanager
def conversions(low: bool):
    """Run the conversion line inside this, on the line's own thread. One line runs at a time."""
    if not low:
        yield
    elif os.name == 'nt':
        with _below_normal_process():
            yield
    else:
        with contextlib.suppress(OSError):
            os.nice(10)         # this thread only on Linux; it ends with the line, so nothing is restored
        yield


def _kernel():
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    for name, result, arguments in (
            ('GetCurrentProcess', wintypes.HANDLE, []),
            ('GetPriorityClass', wintypes.DWORD, [wintypes.HANDLE]),
            ('SetPriorityClass', wintypes.BOOL, [wintypes.HANDLE, wintypes.DWORD]),
            ('OpenThread', wintypes.HANDLE, [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]),
            ('GetThreadPriority', ctypes.c_int, [wintypes.HANDLE]),
            ('SetThreadPriority', wintypes.BOOL, [wintypes.HANDLE, ctypes.c_int]),
            ('CloseHandle', wintypes.BOOL, [wintypes.HANDLE])):
        function = getattr(kernel, name)
        function.restype, function.argtypes = result, arguments
    return kernel


@contextlib.contextmanager
def _below_normal_process():
    global _lowered
    kernel = _kernel()
    process = kernel.GetCurrentProcess()
    before = kernel.GetPriorityClass(process)
    if before in (0, IDLE_CLASS, BELOW_NORMAL_CLASS) or not kernel.SetPriorityClass(process, BELOW_NORMAL_CLASS):
        yield           # already low (--low-priority), or Windows refused: nothing to restore
        return
    _lowered = True
    window = kernel.OpenThread(0x20 | 0x40, False, threading.main_thread().native_id)       # set and query information
    former = kernel.GetThreadPriority(window) if window else None
    try:
        if window:
            kernel.SetThreadPriority(window, THREAD_HIGHEST)
        yield
    finally:
        _lowered = False
        kernel.SetPriorityClass(process, before)
        if window:
            kernel.SetThreadPriority(window, former)
            kernel.CloseHandle(window)
