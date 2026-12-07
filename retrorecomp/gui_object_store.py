"""Options › Common › Disk space: the compiled-code cache (retrorecomp/object_store.py).

One line beside the disk-space tools: keep compiled code or not, the cache's size (the player's choice, 5 GB by default, no
low upper limit; a size larger than the free disk space is said, never refused), what it takes now, and « Clear the cache ».
The size and the switch are preferences the conversions read when they start (object_store.settings); measuring and
clearing run off Tk, their result is read back on Tk's thread by a short poll.
"""
from __future__ import annotations

import threading
import tkinter as tk
from tkinter import messagebox, ttk

from . import tk_later
from .paths import APP_NAME

POLL_MS = 200
SIZE_LIMIT = 1_000_000        # GB: the spin box's top, not a rule (the player may choose any size the disk holds)


class ObjectStoreMixin:
    def build_object_store_options(self, page):
        block = ttk.Frame(page)
        block.pack(anchor='w', fill='x', pady=(14, 0))
        top = ttk.Frame(block)
        top.pack(anchor='w', fill='x')
        check = ttk.Checkbutton(top, text=self.tr('object_store_enabled'), variable=self.object_store)
        check.pack(side='left')
        self.hint(check, 'tip_object_store')
        self.option_controls.append((check, 'normal'))
        self.option_note(top, 'object_store_note').pack(side='left', padx=(8, 0))
        line = ttk.Frame(block)
        line.pack(anchor='w', fill='x', pady=(6, 0))
        ttk.Label(line, text=self.tr('object_store_size')).pack(side='left', padx=(0, 6))
        size = ttk.Spinbox(line, textvariable=self.object_store_gb, from_=1, to=SIZE_LIMIT, width=7)
        size.pack(side='left')
        self.wheel_guard(size)
        self.hint(size, 'tip_object_store')
        self.option_controls.append((size, 'normal'))
        self.object_store_button = ttk.Button(line, text=self.tr('object_store_clear'), command=self.clear_object_store)
        self.object_store_button.pack(side='left', padx=(12, 0))
        self.object_store_status = tk.StringVar()
        self.object_store_label = ttk.Label(block, textvariable=self.object_store_status, style='Muted.TLabel', wraplength=260,
                                            justify='left')
        self.object_store_label.pack(anchor='w', pady=(6, 0))
        tk_later.follow(size, self.object_store_gb, lambda *args: self.object_store_size_changed())
        self.measure_object_store(page)

    def object_store_gb_value(self) -> int | None:
        """The size typed in Options, or None while it is not a whole number of at least 1."""
        try:
            value = int(str(self.object_store_gb.get()).strip())
        except (ValueError, tk.TclError):
            return None
        return value if value >= 1 else None

    def object_store_size_changed(self):
        """A new size: say at once if the disk cannot hold it, and bring the cache under it in a moment (the oldest go)."""
        self.render_object_store()
        value = self.object_store_gb_value()
        if value is None:
            return
        job = getattr(self, 'object_store_trim_job', None)
        if job is not None:
            tk_later.cancel(self.app, job)
        self.object_store_trim_job = tk_later.later(self.app, 1500, self.trim_object_store, value)

    def trim_object_store(self, value):
        self.object_store_trim_job = None
        if self.object_store_gb_value() != value:
            return
        from . import object_store

        def worker():
            try:
                object_store.apply_cap(value)
            except Exception:
                pass
        threading.Thread(target=worker, daemon=True).start()

    def measure_object_store(self, page=None):
        """What the cache takes and the free disk space, measured off Tk."""
        from . import object_store
        state = self.object_store_state = {'phase': 'measuring'}
        self.render_object_store()

        def worker():
            try:
                state.update(used=object_store.usage(), free=object_store.free_bytes(), available=object_store.supported())
                state['phase'] = 'measured'
            except Exception as exc:
                state.update(phase='error', error=str(exc))
        if page is None:
            threading.Thread(target=worker, daemon=True).start()
        else:
            self.measure_later(page, lambda: threading.Thread(target=worker, daemon=True).start())
        self.poll_object_store(state)

    def poll_object_store(self, state):
        """Read the worker's result on Tk's thread; stop once it is there or the panel is gone. The job belongs to the panel's
        status line: closing Options cancels it, so a measure that never started (Options closed before its page was drawn)
        leaves no timer behind for the rest of the session."""
        if state is not getattr(self, 'object_store_state', None):
            return
        label = getattr(self, 'object_store_label', None)
        try:
            alive = label is not None and bool(label.winfo_exists())
        except tk.TclError:
            alive = False
        if not alive:
            return
        if state['phase'] in ('measuring', 'clearing'):
            tk_later.later(label, POLL_MS, self.poll_object_store, state)
        self.render_object_store()

    def render_object_store(self):
        status, state = getattr(self, 'object_store_status', None), getattr(self, 'object_store_state', None)
        if status is None or state is None:
            return
        from . import object_store
        phase = state['phase']
        if phase == 'measuring':
            text = self.tr('object_store_measuring')
        elif phase == 'clearing':
            text = self.tr('object_store_clearing')
        elif phase == 'error':
            text = self.tr('disk_space_error', error=state['error'])
        elif not state.get('available'):
            text = self.tr('object_store_unavailable')
        else:
            text = self.tr('object_store_used', size=self.size_text(state.get('used', 0)))
            if phase == 'cleared':
                text = self.tr('object_store_cleared', size=self.size_text(state.get('freed', 0)))
            value = self.object_store_gb_value()
            free = state.get('free')
            if value is not None and free is not None and object_store.cap_bytes(value) > free + state.get('used', 0):
                text += ' ' + self.tr('object_store_too_large', size=self.size_text(free))
        try:
            status.set(text)
            button = getattr(self, 'object_store_button', None)
            if button is not None and button.winfo_exists():
                ready = phase in ('measured', 'cleared') and state.get('used', 0) > 0
                button.configure(state='normal' if ready and not self.busy and not self.updating else 'disabled')
        except tk.TclError:
            pass

    def clear_object_store(self):
        """« Clear the cache »: after a confirmation, never while a conversion runs."""
        state = getattr(self, 'object_store_state', {})
        if self.busy or self.updating:
            self.object_store_status.set(self.tr('object_store_busy'))
            return
        if not messagebox.askyesno(APP_NAME, self.tr('object_store_clear_confirm',
                                                     size=self.size_text(state.get('used', 0))), parent=self.app):
            return
        from . import object_store
        state = self.object_store_state = {'phase': 'clearing', 'available': True}

        def worker():
            try:
                freed = object_store.clear()
                state.update(freed=freed, used=object_store.usage(), free=object_store.free_bytes())
                state['phase'] = 'cleared'
            except Exception as exc:
                state.update(phase='error', error=str(exc))
        threading.Thread(target=worker, daemon=True).start()
        self.poll_object_store(state)
