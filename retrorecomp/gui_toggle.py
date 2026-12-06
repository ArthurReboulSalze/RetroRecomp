"""A small on/off toggle in the window's own look: a pill track with a knob, and its word beside it.

It replaces the plain ttk check box that stood right of the Multiplayer button for « Visible » (Arthur, 6 December 2026, sheet 01
version C). It keeps what the check box offered: a variable, a command called after each change, `invoke()`, `configure(text=,
state=)`, a click and the space bar. Off: a dark track with a grey knob at the left; on: a gold track with a dark knob at the right."""
from __future__ import annotations

import tkinter as tk

from . import tk_later
from .themes import PALETTE as COLORS
from .ui_fonts import scaled

TRACK_WIDTH, TRACK_HEIGHT = 32, 18


class Toggle(tk.Frame):
    def __init__(self, master, text, variable, command=None, font=None):
        super().__init__(master, bg=COLORS['background'], cursor='hand2', takefocus=True, highlightthickness=1,
                         highlightbackground=COLORS['background'], highlightcolor=COLORS['gold'])
        self.variable, self.command, self.enabled = variable, command, True
        self.width, self.height = scaled(self, TRACK_WIDTH), scaled(self, TRACK_HEIGHT)
        self.track = tk.Canvas(self, width=self.width, height=self.height, bg=COLORS['background'], highlightthickness=0,
                               borderwidth=0, cursor='hand2')
        self.track.pack(side='left', padx=(2, 6), pady=2)
        self.label = tk.Label(self, text=text, bg=COLORS['background'], fg=COLORS['muted'], font=font, cursor='hand2')
        self.label.pack(side='left', padx=(0, 4))
        for widget in (self, self.track, self.label):
            widget.bind('<Button-1>', lambda event: self.invoke(), add='+')
            widget.bind('<Enter>', lambda event: self.hover(True), add='+')
            widget.bind('<Leave>', lambda event: self.hover(False), add='+')
        self.bind('<space>', lambda event: self.invoke(), add='+')
        tk_later.follow(self, variable, lambda *_: self.draw())
        self.draw()

    def on(self):
        return bool(self.variable.get())

    def invoke(self):
        """Flip the variable and call the command, as a click does; nothing when the toggle is disabled."""
        if not self.enabled:
            return
        self.variable.set(not self.on())
        if self.command:
            self.command()

    def hover(self, inside):
        if self.enabled:
            self.label.configure(fg=COLORS['text'] if inside or self.on() else COLORS['muted'])

    def draw(self):
        on, track, h = self.on(), self.track, self.height
        track.delete('all')
        fill = COLORS['gold'] if on else COLORS['button']
        edge = COLORS['gold'] if on else COLORS['border']
        if not self.enabled:
            fill, edge = COLORS['panel'], COLORS['border']
        # the pill: two round ends and the bar between them
        track.create_oval(1, 1, h - 1, h - 1, fill=fill, outline=edge)
        track.create_oval(self.width - h, 1, self.width - 1, h - 1, fill=fill, outline=edge)
        track.create_rectangle(h / 2, 1, self.width - h / 2, h - 1, fill=fill, outline=fill)
        track.create_line(h / 2, 1, self.width - h / 2, 1, fill=edge)
        track.create_line(h / 2, h - 1, self.width - h / 2, h - 1, fill=edge)
        margin = 4
        knob = h - 2 * margin
        x = self.width - margin - knob if on else margin
        track.create_oval(x, margin, x + knob, margin + knob, outline='',
                          fill=COLORS['gold_text'] if on else (COLORS['muted'] if self.enabled else COLORS['disabled']))
        self.label.configure(fg=(COLORS['text'] if on else COLORS['muted']) if self.enabled else COLORS['disabled'])

    def configure(self, cnf=None, **options):
        if cnf:
            options = {**cnf, **options}
        if 'text' in options:
            self.label.configure(text=options.pop('text'))
        if 'state' in options:
            self.enabled = str(options.pop('state')) != 'disabled'
            self.draw()
        if options:
            super().configure(**options)

    config = configure

    def cget(self, key):
        if key == 'text':
            return self.label.cget('text')
        if key == 'state':
            return 'normal' if self.enabled else 'disabled'
        return super().cget(key)
