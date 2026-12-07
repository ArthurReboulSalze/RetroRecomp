"""The start-up picture's heartbeat while the window builds (Arthur, 6 December 2026: the cartridge bounces).

The window is built on Tk's own thread, so nothing can be drawn by a timer meanwhile, and a second Tk interpreter in another thread
is out of the question (tk_threads frees every Tk object on the main thread). Instead the build calls `tick()` from places it passes
through all the time (each module imported, each skin picture and icon made); at most every INTERVAL seconds the splash draws its
next frame from the clock, so the motion keeps its pace whatever the gaps. Without a splash, `tick()` costs a test and returns.
Measured on the maintainer's PC (6 December 2026, development figure): the same start with and without ticks, about 20 frames a
second, one gap of 0.16 s (an import) before the import hook."""
from __future__ import annotations

import importlib.abc
import sys
import threading
import time

INTERVAL = 0.033
_callback = None
_last = 0.0


def tick() -> None:
    global _last
    callback = _callback
    if callback is None or threading.current_thread() is not threading.main_thread():
        return                  # Tk is this thread's: an import on another thread gives no beat
    now = time.perf_counter()
    if now - _last < INTERVAL:
        return
    _last = now
    try:
        callback()
    except Exception:           # a splash that fails to draw never stops the start
        stop()


class _ImportTick(importlib.abc.MetaPathFinder):
    """A finder that finds nothing: it only gives the splash a beat each time a module is looked for."""

    def find_spec(self, name, path=None, target=None):
        tick()
        return None


_FINDER = _ImportTick()


def start(callback) -> None:
    global _callback, _last
    _callback, _last = callback, 0.0
    if _FINDER not in sys.meta_path:
        sys.meta_path.insert(0, _FINDER)


def stop() -> None:
    global _callback
    _callback = None
    try:
        sys.meta_path.remove(_FINDER)
    except ValueError:
        pass
