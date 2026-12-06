"""The small spinning circle of the window: one drawing, used wherever the window shows that something runs.

Conversion mode (the indicator under the left panel's buttons) and Play mode (beside the status line of Compiled Games) show the
same circle at the same kind of place; it replaces the yellow bar and the moving yellow square (Arthur, 6 December 2026, sheet 01
version C). It is a gold arc of three quarters of a circle that turns until `stop`; stopped, it is blank and keeps its room, so
nothing around it moves. `start` and `stop` take the place of the ttk progress bar's, which the call sites already used."""
from __future__ import annotations

import tkinter as tk

from . import tk_later
from .themes import PALETTE as COLORS

SIZE = 14           # design pixels at 100 %
STEP_MS = 60        # one turn of the arc every 12 steps
STEP_DEGREES = 30
SWEEP = 270


class Spinner(tk.Canvas):
    """A gold arc that turns while `running`; blank otherwise."""

    def __init__(self, master, size=SIZE, background=None, colour=None, step_ms=STEP_MS, on_change=None):
        self.size = max(8, int(size))
        super().__init__(master, width=self.size, height=self.size, highlightthickness=0, borderwidth=0,
                         bg=background or COLORS['background'])
        self.colour = colour or COLORS['gold']
        self.step_ms = step_ms
        self.running = False
        self.on_change = on_change         # called after start and stop (the indicator shows itself while the circle turns)
        self.angle = 0
        self._job = None

    def start(self, interval=None):
        """Turn (the argument is the old bar's step, ignored). Starting a spinner that turns leaves it as it is."""
        if self.running:
            return
        self.running = True
        self._turn()
        if self.on_change:
            self.on_change()

    def stop(self):
        self.running = False
        tk_later.cancel(self, self._job)
        self._job = None
        self.delete('spinner')
        if self.on_change:
            self.on_change()

    def _turn(self):
        if not self.running:
            return
        edge = max(1, round(self.size / 7))
        self.delete('spinner')
        self.create_arc(edge, edge, self.size - edge, self.size - edge, start=self.angle, extent=SWEEP, style='arc',
                        outline=self.colour, width=max(2, round(self.size / 7)), tags='spinner')
        self.angle = (self.angle - STEP_DEGREES) % 360
        self._job = tk_later.later(self, self.step_ms, self._turn)
