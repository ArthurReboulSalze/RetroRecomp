"""Conversion mode's layout (Arthur's sheet 01, version C, 6 December 2026): a panel at the left, the list at the right over a log
the player pulls open.

* The left panel carries what runs: the big drawn buttons (Convert all, Convert, Stop, Retry), then the indicator (a small
  spinning circle and « 3 running · 7/11 », the count of the conversions) and, just below it, the window's ONE informative text.
* The log (the terminal) is folded to its caption by default; a click on the caption or a drag of the bar opens it.
* The text that used to stand in three places (a status line, the selected game's line, a bar's caption) is one label: the status
  and the game's line, one under the other, in `info`.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from . import gui_icons, tk_later
from .gui_spinner import Spinner
from .gui_common import EDGE
from .themes import PALETTE as COLORS
from .ui_fonts import font_file, scaled, toolbar_scale, ui_scale

PANEL_WIDTH = 214            # the left panel, design pixels at 100 %
LOG_OPEN_HEIGHT = 190        # the log pulled open the first time, design pixels
HANDLE_HEIGHT = 24           # the log's caption bar, the part that stays when it is folded
SASH = 7

# The panel's buttons: attribute, their drawn picture, the word under it, the picture's size (design pixels at 100 %), whether
# the picture is the gold of Convert (the others are light), the row.
PANEL_BUTTONS = (
    ('start_button', 'convert_fan', 'start_all_word', 48, True),
    ('selected_button', 'convert_one', 'start_word', 40, False),
    ('stop_button', 'stop', 'stop', 26, False),
    ('retry_button', 'retry_failed', 'retry_word', 26, False),
)


class ConversionPanelMixin:
    """The queue area of the window: left panel, list over the folded log, indicator and information text."""

    # --- the area ------------------------------------------------------------------------------------------------------

    def queue_area_create(self, body):
        """Create the area at row 1 of `body`; returns the frame the list goes in (the top pane)."""
        area = self.queue_area = ttk.Frame(body)
        area.grid(row=1, column=0, sticky='nsew', padx=EDGE)
        area.columnconfigure(1, weight=1)
        area.rowconfigure(0, weight=1)
        panel = self.side_panel = ttk.Frame(area, width=scaled(self.app, PANEL_WIDTH))
        panel.grid(row=0, column=0, sticky='ns', padx=(0, 14))
        panel.grid_propagate(False)
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(5, weight=1)
        split = self.queue_split = tk.PanedWindow(area, orient='vertical', sashwidth=scaled(self.app, SASH), sashrelief='flat',
                                                  bg=COLORS['subtle_border'], borderwidth=0, opaqueresize=True,
                                                  showhandle=False, sashcursor='sb_v_double_arrow')
        split.grid(row=0, column=1, sticky='nsew')
        top = ttk.Frame(split)
        split.add(top, stretch='always', minsize=scaled(self.app, 120))
        self.log_folded = True
        self.log_opened_height = scaled(self.app, LOG_OPEN_HEIGHT)
        split.bind('<Configure>', lambda event: tk_later.later(split, 'idle', self.log_settle), add='+')
        split.bind('<ButtonRelease-1>', lambda event: self.log_dragged(), add='+')
        return top

    def panel_buttons_create(self):
        """The panel's big buttons, the indicator and the information text, in the order of the sheet. The buttons are made by the
        caller (gui.py: their commands live there); this places them."""
        panel = self.side_panel
        self.start_button.grid(in_=panel, row=0, column=0, sticky='ew')
        self.selected_button.grid(in_=panel, row=1, column=0, sticky='ew', pady=(8, 0))
        small = self.panel_small = ttk.Frame(panel)
        small.grid(row=2, column=0, sticky='ew', pady=(8, 0))
        for column in range(3):
            small.columnconfigure(column, weight=1, uniform='small')
        self.panel_small_buttons = [self.stop_button, self.retry_button]
        self.panel_small_place()
        self.queue_pill_create(panel)
        self.queue_pill.grid(row=3, column=0, sticky='w', pady=(14, 0))
        self.queue_pill.grid_remove()
        self.info = tk.StringVar()
        label = self.info_label = ttk.Label(panel, textvariable=self.info, wraplength=scaled(self.app, PANEL_WIDTH) - 6,
                                            justify='left', anchor='nw')
        label.grid(row=4, column=0, sticky='new', pady=(8, 0))
        tk_later.follow(label, self.status, lambda *_: self.info_refresh())
        tk_later.follow(label, self.detail, lambda *_: self.info_refresh())
        panel.bind('<Configure>', lambda event: label.configure(wraplength=max(60, event.width - 6)), add='+')
        self.info_refresh()

    def panel_small_place(self):
        for column, button in enumerate(self.panel_small_buttons):
            button.grid(in_=self.panel_small, row=0, column=column, sticky='ew', padx=(0 if column == 0 else 4, 0))
            button.lift()           # a slave gridded in another master stands above it, or it hides behind

    def info_refresh(self):
        """The window's informative text: the status line, then (a blank line below) the selected game's line."""
        status, detail = self.status.get().strip(), self.detail.get().strip()
        self.info.set(status + ('\n\n' + detail if status and detail else detail if detail else ''))

    # --- the big drawn buttons -----------------------------------------------------------------------------------------

    def panel_faces_update(self):
        """Each panel button's picture with its word under it, in the interface language (gui_icons.convert_face): the gold
        picture of Convert all, light ones for the others, all greyed when the button is; the text stays the word, for the
        screen reader and the hint."""
        if getattr(self, 'start_button', None) is None:
            return
        from PIL import ImageTk
        base = toolbar_scale(self.app)
        pixels = round(9 * 96 / 72 * ui_scale(self.app))      # the toolbar's 9 pt
        path = font_file(self.language)
        for attribute, name, word, size, gold in PANEL_BUTTONS:
            button = getattr(self, attribute, None)
            if button is None:
                continue
            text = self.tr(word)
            icon, ink = (COLORS['gold'], COLORS['text']) if gold else (COLORS['text'], COLORS['text'])
            faces = tuple(ImageTk.PhotoImage(gui_icons.convert_face(text, colour, ink2, path, pixels, round(size * base), name),
                                             master=self.app)
                          for colour, ink2 in ((icon, ink), (COLORS['disabled'], COLORS['disabled'])))
            self.button_images[(name, 'panel')] = faces
            try:
                button.configure(image=(faces[0], 'disabled', faces[1]), compound='image', text=text)
            except tk.TclError:
                pass

    # --- the indicator (the conversions' count, with the spinner) ---------------------------------------------------------

    def queue_pill_create(self, parent):
        """The indicator: the small spinning circle and « 3 running · 7/11 » in a small pill (update_queue_pill writes the text from
        the running line and the front-end's box-art searches). It shows only while the circle turns or the text has something to
        say. `progress` is the circle: the window's one moving thing, as in Play mode."""
        self.queue_pill_text = ''
        pill = self.queue_pill = tk.Frame(parent, bg=COLORS['button'], highlightthickness=1,
                                          highlightbackground=COLORS['subtle_border'], padx=7, pady=4)
        self.progress = Spinner(pill, size=scaled(self.app, 14), background=COLORS['button'], on_change=self.queue_pill_sync)
        self.progress.pack(side='left')
        self.queue_pill_label = tk.Label(pill, text='', bg=COLORS['button'], fg=COLORS['text'], font=(self.ui_font, 9))
        self.queue_pill_label.pack(side='left', padx=(6, 0))

    def queue_pill_sync(self):
        """Show the indicator when the circle turns or the text is not empty, hide it otherwise (nothing moves around it)."""
        pill = getattr(self, 'queue_pill', None)
        if pill is None:
            return
        if self.queue_pill_text or self.progress.running:
            if not pill.winfo_ismapped():
                pill.grid()
        else:
            pill.grid_remove()

    def show_queue_pill(self, text):
        """Write the indicator's text; nothing is redrawn when the text is the same."""
        pill = getattr(self, 'queue_pill', None)
        if pill is None or text == self.queue_pill_text:
            return
        self.queue_pill_text = text
        self.queue_pill_label.configure(text=text)
        self.queue_pill_sync()

    # --- the log, folded by default ---------------------------------------------------------------------------------------

    def log_pane_create(self, parent_split):
        """The bottom pane: a caption bar (always shown) over the log text. Returns the frame the text goes in."""
        pane = self.log_pane = tk.Frame(parent_split, bg=COLORS['background'])
        height = scaled(self.app, HANDLE_HEIGHT)
        bar = self.log_handle = tk.Frame(pane, bg=COLORS['button'], height=height, cursor='hand2',
                                         highlightthickness=1, highlightbackground=COLORS['subtle_border'])
        bar.pack(fill='x', side='top')
        bar.pack_propagate(False)
        self.log_chevron = tk.Label(bar, text='▸', bg=COLORS['button'], fg=COLORS['gold'], font=(self.ui_font, 9))
        self.log_chevron.pack(side='left', padx=(8, 4))
        self.log_caption = tk.Label(bar, text=self.tr('log_pane'), bg=COLORS['button'], fg=COLORS['muted'],
                                    font=(self.ui_font, 9))
        self.log_caption.pack(side='left')
        for widget in (bar, self.log_chevron, self.log_caption):
            widget.bind('<Button-1>', lambda event: self.log_toggle(), add='+')
        parent_split.add(pane, stretch='never', minsize=height + 2)
        return pane

    def log_height(self):
        """The log pane's present height, from the bar between the panes (right as soon as the bar moves), 0 before the window
        is laid out."""
        split = self.queue_split
        try:
            if split.winfo_height() <= 1:
                return 0
            return split.winfo_height() - split.sash_coord(0)[1] - scaled(self.app, SASH)
        except (tk.TclError, IndexError):
            return 0

    def log_is_folded(self):
        return 0 < self.log_height() <= scaled(self.app, HANDLE_HEIGHT) + 6

    def log_fold(self, folded):
        """Fold the log to its caption bar, or pull it open to the height it had (or the first one)."""
        self.log_folded = bool(folded)
        split = self.queue_split
        total = split.winfo_height()
        if total <= 1:
            return                                  # not laid out yet: log_settle does it when it is
        bar = scaled(self.app, HANDLE_HEIGHT) + 2
        pane = bar if folded else max(bar + 40, self.log_opened_height)
        split.sash_place(0, 0, max(scaled(self.app, 120), total - pane - scaled(self.app, SASH)))
        self.log_chevron.configure(text='▸' if folded else '▾')

    def log_toggle(self):
        self.log_fold(not self.log_is_folded())

    def log_settle(self):
        """The area was laid out or resized: a folded log stays at its caption (the list takes the room)."""
        if self.log_folded and not self.log_is_folded() and self.log_height():
            self.log_fold(True)

    def log_dragged(self):
        """The bar was dragged: remember the height the player gave it, and show the chevron that fits."""
        folded = self.log_is_folded()
        self.log_folded = folded
        if not folded:
            self.log_opened_height = self.log_height()
        self.log_chevron.configure(text='▸' if folded else '▾')
