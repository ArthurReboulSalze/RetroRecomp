"""Patch a name of the window wherever its code lives (tests and self-tests).

The window is split by responsibility into `retrorecomp/gui.py` and `retrorecomp/gui_*.py`
(docs/ARCHITECTURE.md). A name such as `save_preferences` or `SENDING_AVAILABLE` is looked up in
the module of the code that uses it, so patching it in one module would miss the others.
`patch_gui(name, ...)` takes the arguments of `unittest.mock.patch`, replaces the name in every
window module that has it, with one shared replacement, and works as a context manager and
through `start()` / `stop()`.
"""
from __future__ import annotations

import contextlib
import importlib
import os
from pathlib import Path
from unittest.mock import DEFAULT, patch

PACKAGE = Path(__file__).resolve().parents[1] / 'retrorecomp'


def gui_module_names() -> list[str]:
    """`retrorecomp.gui` and its `gui_*` modules, by name."""
    return ['retrorecomp.gui'] + sorted('retrorecomp.' + path.stem for path in PACKAGE.glob('gui_*.py'))


def gui_modules() -> list:
    return [importlib.import_module(name) for name in gui_module_names()]


def gui_source() -> str:
    """The source of the whole window: gui.py and every gui_*.py, for tests that read the code."""
    paths = [PACKAGE / 'gui.py'] + sorted(PACKAGE.glob('gui_*.py'))
    return '\n'.join(path.read_text(encoding='utf-8') for path in paths)


class patch_gui:
    def __init__(self, name, new=DEFAULT, **options):
        self.name, self.new, self.options = name, new, options
        self._stack = None

    def start(self):
        stack = contextlib.ExitStack()
        owners = [module for module in gui_modules() if hasattr(module, self.name)]
        if not owners:
            raise AttributeError(f'no window module has {self.name!r}')
        value, options = self.new, self.options
        try:
            for module in owners:
                result = stack.enter_context(patch.object(module, self.name, value, **options))
                if value is DEFAULT:
                    value, options = result, {}   # the other modules share the mock made for the first
        except BaseException:
            stack.close()
            raise
        self._stack = stack
        return value

    def stop(self):
        stack, self._stack = self._stack, None
        if stack is not None:
            stack.close()

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.stop()
        return False


_INVISIBLE = []


def _hide(window) -> None:
    """Fully transparent at once, before Tk draws the window; on Windows also no taskbar button for a main window."""
    try:
        window.wm_attributes('-alpha', 0.0)
        if os.name == 'nt' and window.master is None:
            window.wm_attributes('-toolwindow', True)
    except Exception:     # a window destroyed in its own constructor, a display without the attribute
        pass


def keep_windows_invisible() -> None:
    """Every Tk window this process creates from now on is really mapped but never seen (lead, 28 November 2026).

    A test or smoke that maps a window (deiconify, geometry, update) needs its geometry, winfo_* and events, so the
    window is not withdrawn: each tk.Tk and tk.Toplevel is made fully transparent in its constructor, before the
    event loop can draw it, and a main window gets no taskbar button on Windows. Arthur works at this PC while the
    suites run. Idempotent; the module of every test that creates a window calls it at import
    (tests/test_hidden_windows.py checks that). On X11 the transparency needs a compositor: run such tests without
    a display or under Xvfb there."""
    if _INVISIBLE:
        return
    import tkinter as tk

    def wrap(cls):
        original = cls.__init__

        def __init__(self, *args, **kwargs):
            original(self, *args, **kwargs)
            _hide(self)
        __init__.__wrapped__ = original
        cls.__init__ = __init__

    for cls in (tk.Tk, tk.Toplevel):
        wrap(cls)
    _INVISIBLE.append(True)


def keep_window_data_in(test, folder: Path) -> None:
    """For a test that opens a real window: its preferences and its list of converted games stay in `folder`.

    Without this, closing Options writes Retro-Recomp.json and the collection's refresh thread writes
    compiled-games.json into the player's real Export/datas. Starts the patches and stops them at the test's cleanup."""
    for patcher in (patch_gui('save_preferences'), patch_gui('data_directory', return_value=folder),
                    patch('retrorecomp.compiled_games.data_directory', return_value=folder),
                    patch('retrorecomp.game_logs.logs_folder', return_value=folder / 'logs')):
        patcher.start()
        test.addCleanup(patcher.stop)
