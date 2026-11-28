"""Timers and idle calls of the converter's windows, always scheduled on the main window.

tkinter's ``widget.after(ms, func)`` and ``widget.after_idle(func)`` register ``func`` as a Tcl command named after the
Python function's id (``1977300563776<lambda>``) and owned by ``widget``: destroying the widget deletes the command,
but the timer or idle script stays queued under that name. When it comes due it either fails (« invalid command
name ») or, when CPython has meanwhile given a new callback the same freed id, so the same name, runs THAT one: the
Stop dialog answered « Stop now » by itself (gui_smoke, 21 Nov 2026, the window placement check of a closed dialog).

``later`` schedules on the main window, which outlives every window, dialog, canvas and view, and skips the call when
the widget it is for no longer exists; ``cancel`` cancels such a job. Destroying the widget also cancels its queued jobs: a
queued job holds its function, and a window's bound ``poll`` holds the window, its pictures and their GDI handles, until the
job came due (the multiplayer window still alive just after closing, on the public CI's Windows runner, 28 Nov 2026). Every timer and idle call of a widget that can be
destroyed before it is due goes through here: tests/test_tk_later.py refuses a raw ``.after(`` or ``.after_idle(``
anywhere in retrorecomp/ except on the main window itself.

A variable's trace is the same kind of callback with a longer life: ``variable.trace_add`` registers it on the variable, not on
a widget, so destroying the window that uses it leaves it in Tcl, holding the callback and through it the window's object, its
pictures and their GDI handles, for as long as the session lasts (the multiplayer window: one more per opening, 22 Nov 2026).
``follow`` adds the trace for a widget's lifetime and removes it when that widget is destroyed; tests/test_tk_later.py refuses a
raw ``.trace_add(`` in retrorecomp/.
"""
from __future__ import annotations

import tkinter as tk

from . import tk_threads

# Every window module schedules through here, so importing it is the moment before any window exists: the Tk objects (variables,
# images, fonts, a root's interpreter) freed in another thread are released on the main thread instead (tk_threads), in the
# converter, the game collection and the test suite alike.
tk_threads.install()


_JOBS = '_retro_recomp_later_jobs'


def _jobs_of(widget: tk.Misc):
    """The jobs of ``later`` still queued for ``widget``, cancelled when it is destroyed (one <Destroy> binding per widget);
    None when it cannot be bound any more (destroyed already: its jobs are skipped when they come due)."""
    jobs = widget.__dict__.get(_JOBS)
    if jobs is not None:
        return jobs
    jobs, path, root = set(), str(widget), widget._root()

    def forget(event):
        if str(getattr(event, 'widget', '')) != path:   # a child's <Destroy> reaches a toplevel's binding too
            return
        queued = list(jobs)
        jobs.clear()
        for job in queued:
            try:
                root.after_cancel(job)                  # and its command, so the function and what it holds go now
            except (tk.TclError, ValueError, RuntimeError):
                pass
    try:
        widget.bind('<Destroy>', forget, add='+')
    except tk.TclError:
        return None
    widget.__dict__[_JOBS] = jobs
    return jobs


def later(widget: tk.Misc, delay, func, *args):
    """Call ``func(*args)`` after ``delay`` milliseconds, or when Tk is next idle (``delay='idle'``), for ``widget``:
    nothing happens when ``widget`` was destroyed first, and destroying it cancels the job at once, so the queued function
    (a window's bound ``poll``, and through it the window) is not held until it would have come due. Returns the job for
    ``cancel`` (None when the main window is gone already, as when the app is closing)."""
    root = widget._root()
    jobs = _jobs_of(widget)
    job = None

    def run():
        if jobs is not None:
            jobs.discard(job)
        try:
            alive = widget.winfo_exists()
        except tk.TclError:
            return
        if alive:
            func(*args)

    run.__name__ = getattr(func, '__name__', 'later')      # the Tcl command's name stays readable in a trace
    try:
        job = root.after_idle(run) if delay == 'idle' else root.after(delay, run)
    except (tk.TclError, RuntimeError):
        return None
    if jobs is not None:
        jobs.add(job)
    return job


def follow(widget: tk.Misc, variable: tk.Variable, callback, mode='write') -> str:
    """``variable.trace_add(mode, callback)`` while ``widget`` exists: the trace (and its Tcl command) goes when ``widget`` is
    destroyed. Returns the trace's name, as trace_add does."""
    name = variable.trace_add(mode, callback)
    path = str(widget)

    def forget(event):
        if str(getattr(event, 'widget', '')) != path:   # a child's <Destroy> reaches a toplevel's binding too
            return
        try:
            variable.trace_remove(mode, name)
        except (tk.TclError, ValueError):
            pass

    widget.bind('<Destroy>', forget, add='+')
    return name


def cancel(widget: tk.Misc, job) -> None:
    """Cancel a job of ``later`` (None does nothing). Through the main window, which owns its command."""
    if not job:
        return
    jobs = widget.__dict__.get(_JOBS)
    if jobs is not None:
        jobs.discard(job)
    try:
        widget._root().after_cancel(job)
    except (tk.TclError, ValueError, RuntimeError):
        pass
