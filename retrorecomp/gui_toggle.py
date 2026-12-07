"""A small on/off toggle in the window's own look: an upright pill track with a knob, and a small picture beside it.

It replaces the plain ttk check box that stood right of the Multiplayer button for « Visible » (Arthur, 6 December 2026, sheet 01
version C), and stands upright since Arthur's screenshot of 7 December 2026: as high as the toolbar's buttons, on = the knob up,
no word beside it, only a picture (gui_icons, greyed while off); what it does is said by its hint. It keeps what the check box
offered: a variable, a command called after each change, `invoke()`, `configure(text=, state=)` (the text stays its name, for
the screen reader and the hint), a click and the space bar. Off: a dark track with a grey knob at the bottom; on: a gold track
with a dark knob at the top."""
from __future__ import annotations

import tkinter as tk

from . import tk_later
from .themes import PALETTE as COLORS
from .ui_fonts import scaled

TRACK_WIDTH, TRACK_HEIGHT, PICTURE = 18, 34, 20       # design pixels; the height is the toolbar buttons' when given


class Toggle(tk.Frame):
    def __init__(self, master, text, variable, command=None, picture=None, height=None):
        super().__init__(master, bg=COLORS['background'], cursor='hand2', takefocus=True, highlightthickness=1,
                         highlightbackground=COLORS['background'], highlightcolor=COLORS['gold'])
        self.variable, self.command, self.enabled, self.text = variable, command, True, text
        self.picture_name, self.pictures, self.inside = picture, {}, False
        self.width = scaled(self, TRACK_WIDTH)
        self.height = height or scaled(self, TRACK_HEIGHT)
        self.track = tk.Canvas(self, width=self.width, height=self.height, bg=COLORS['background'], highlightthickness=0,
                               borderwidth=0, cursor='hand2')
        self.track.pack(side='left', padx=(2, 4))
        self.icon = tk.Label(self, bg=COLORS['background'], cursor='hand2', borderwidth=0, padx=0, pady=0)
        if picture:
            self.icon.pack(side='left', padx=(0, 2))
        for widget in (self, self.track, self.icon):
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
        self.inside = inside
        self.draw_picture()

    def picture_colour(self):
        """Gold while on, grey while off (lighter under the pointer), the disabled grey when the toggle is."""
        if not self.enabled:
            return COLORS['disabled']
        if self.on():
            return COLORS['gold']
        return COLORS['text'] if self.inside else COLORS['muted']

    def draw_picture(self):
        if not self.picture_name:
            return
        colour = self.picture_colour()
        if colour not in self.pictures:
            from PIL import ImageTk
            from .gui_icons import draw_picture
            self.pictures[colour] = ImageTk.PhotoImage(draw_picture(self.picture_name, colour, scaled(self, PICTURE)), master=self)
        self.icon.configure(image=self.pictures[colour])

    def draw(self):
        on, track, w, h = self.on(), self.track, self.width, self.height
        track.delete('all')
        fill = COLORS['gold'] if on else COLORS['button']
        edge = COLORS['gold'] if on else COLORS['border']
        if not self.enabled:
            fill, edge = COLORS['panel'], COLORS['border']
        # the upright pill: two round ends, the bar between them
        track.create_oval(1, 1, w - 1, w - 1, fill=fill, outline=edge)
        track.create_oval(1, h - w, w - 1, h - 1, fill=fill, outline=edge)
        track.create_rectangle(1, w / 2, w - 1, h - w / 2, fill=fill, outline=fill)
        track.create_line(1, w / 2, 1, h - w / 2, fill=edge)
        track.create_line(w - 1, w / 2, w - 1, h - w / 2, fill=edge)
        margin = 4
        knob = w - 2 * margin
        y = margin if on else h - margin - knob
        track.create_oval(margin, y, margin + knob, y + knob, outline='',
                          fill=COLORS['gold_text'] if on else (COLORS['muted'] if self.enabled else COLORS['disabled']))
        self.draw_picture()

    def configure(self, cnf=None, **options):
        if cnf:
            options = {**cnf, **options}
        if 'text' in options:
            self.text = options.pop('text')
        if 'state' in options:
            self.enabled = str(options.pop('state')) != 'disabled'
            self.draw()
        if options:
            super().configure(**options)

    config = configure

    def cget(self, key):
        if key == 'text':
            return self.text
        if key == 'state':
            return 'normal' if self.enabled else 'disabled'
        return super().cget(key)
