"""Conversion mode's layout (Arthur's sheet 01, version C, 6 December 2026, tightened on 7 December 2026): a panel at the left, the
list at the right over the log, a small grab handle between them.

* The left panel carries what runs: Convert all and Convert, narrow, with Pause, Stop and Retry in one compact column beside them
  (Arthur, 7 December 2026), then the indicator (a small spinning circle and « 3 running · 7/11 ») and, just below it, the window's
  ONE informative text.
* The log (the terminal) is never folded: a small handle between the list and it (no caption, no toggle) moves the split up and
  down, half and half by default, and the window remembers where the player left it (`log_split` in the preferences).
* The text that used to stand in three places (a status line, the selected game's line, a bar's caption) is one label: the status
  and the game's line, one under the other, in `info`.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from . import gui_icons, tk_later
from .gui_spinner import Spinner
from .gui_common import EDGE
from .tooltips import Tooltip
from .themes import PALETTE as COLORS
from .ui_fonts import font_file, scaled, toolbar_scale, ui_scale

PANEL_GAP = 6                # between the big buttons and the small column, design pixels
DAILY_TIPS = 20             # daily_tip_1 to daily_tip_20 (i18n): the tips at the foot of the left panel
SPLIT_DEFAULT = 0.5          # the list's share of the area above the handle, the first time
HANDLE = 9                   # the handle's height, design pixels; its grip is a short line in its middle
GRIP = 36                    # the grip's length
LIST_MIN, LOG_MIN = 120, 60  # the least the list and the log keep, design pixels
# A shorter window (Arthur, 7 December 2026): below this height of the queue area (the window at about 700), the tip at the foot
# of the left panel is hidden first, and the log gives way, the list keeping its share of this height (gui_window.LEAST_HEIGHT).
TALL_AREA = 520
TIP_AREA = 560               # the tip's own threshold, above TALL_AREA: it is gone before the log starts giving way

# The panel's buttons: attribute, their drawn picture, their word, the picture's size (design pixels at 100 %), whether the
# picture is the gold of Convert (the others are light), whether the word is drawn under it. Convert all and Convert in the first
# column, with their word; the small ones (Pause, Stop, Retry) stacked in the second, their picture alone and bigger, filling the
# button (Arthur, 7 December 2026): their name stays the button's text, for the screen reader and the hint.
PANEL_MIN = 136             # the panel's least width, design pixels: the English panel's when the small buttons had words
PANEL_BUTTONS = (
    ('start_button', 'convert_fan', 'start_all_word', 38, True, True),
    ('selected_button', 'convert_one', 'start_word', 30, False, True),
    ('pause_button', 'pause', 'pause_word', 26, False, False),
    ('stop_button', 'stop', 'stop', 26, False, False),
    ('retry_button', 'retry_failed', 'retry_word', 26, False, False),
)


class ConversionPanelMixin:
    """The queue area of the window: left panel, list over the folded log, indicator and information text."""

    # --- the area ------------------------------------------------------------------------------------------------------

    def queue_area_create(self, body):
        """Create the area at row 1 of `body`; returns the frame the list goes in (the top of the split)."""
        area = self.queue_area = ttk.Frame(body)
        area.grid(row=1, column=0, sticky='nsew', padx=EDGE)
        area.columnconfigure(1, weight=1)
        area.rowconfigure(0, weight=1)
        panel = self.side_panel = ttk.Frame(area)
        panel.grid(row=0, column=0, sticky='ns', padx=(0, 12))
        panel.rowconfigure(4, weight=1)
        # The split: the list, the handle and the log placed by one share (log_split), so a resize keeps it.
        split = self.queue_split = tk.Frame(area, bg=COLORS['background'], height=scaled(self.app, LIST_MIN + LOG_MIN + HANDLE))
        split.grid(row=0, column=1, sticky='nsew')
        top = ttk.Frame(split)
        handle = self.log_handle = tk.Canvas(split, height=scaled(self.app, HANDLE), bg=COLORS['background'], highlightthickness=0,
                                             cursor='sb_v_double_arrow')
        self.log_share = self.saved_log_split()
        self.list_pane = top
        handle.bind('<Configure>', lambda event: self.log_grip_draw(), add='+')
        handle.bind('<ButtonPress-1>', lambda event: setattr(self, 'log_moved', False), add='+')
        handle.bind('<B1-Motion>', self.log_drag, add='+')
        handle.bind('<ButtonRelease-1>', lambda event: self.log_drag_end(), add='+')
        handle.bind('<Enter>', lambda event: self.log_grip_draw(lit=True), add='+')
        handle.bind('<Leave>', lambda event: self.log_grip_draw(), add='+')
        split.bind('<Configure>', lambda event: self.log_place(), add='+')
        return top

    def panel_buttons_create(self):
        """The panel's buttons, the indicator and the information text, in the order of the sheet. The buttons are made by the
        caller (gui.py: their commands live there); this places them: Convert all over Convert in the first column, Pause,
        Stop and Retry stacked in the second, as high as the first."""
        panel = self.side_panel
        big = self.panel_big = ttk.Frame(panel)
        big.grid(row=0, column=0, sticky='nsew')
        big.columnconfigure(0, weight=1)
        big.rowconfigure(0, weight=3)           # the two columns end level: the big buttons share what the small column adds
        big.rowconfigure(1, weight=2)
        self.start_button.grid(in_=big, row=0, column=0, sticky='nsew')
        self.selected_button.grid(in_=big, row=1, column=0, sticky='nsew', pady=(6, 0))
        small = self.panel_small = ttk.Frame(panel)
        small.grid(row=0, column=1, sticky='nsew', padx=(scaled(self.app, PANEL_GAP), 0))
        small.columnconfigure(0, weight=1)
        self.panel_small_buttons = [self.pause_button, self.stop_button, self.retry_button]
        self.panel_small_place()
        for button in (self.start_button, self.selected_button):
            button.lift()           # a slave gridded in another master stands above it, or it hides behind
        self.queue_pill_create(panel)
        self.queue_pill.grid(row=2, column=0, columnspan=2, sticky='w', pady=(12, 0))
        self.queue_pill.grid_remove()
        self.info = tk.StringVar()
        # What the label shows: the whole text, or on a short window its first lines and « … », the whole text in its hover hint.
        self.info_shown, self.info_elided = tk.StringVar(), False
        label = self.info_label = ttk.Label(panel, textvariable=self.info_shown, wraplength=scaled(self.app, 150),
                                            justify='left', anchor='nw')
        self.tooltips.append(Tooltip(label, lambda: self.info.get() if self.info_elided else ''))
        tk_later.follow(label, self.info, lambda *_: self.info_changed())
        label.grid(row=3, column=0, columnspan=2, sticky='new', pady=(8, 0))
        # At the foot of the panel, under its text and the room it keeps (row 4 stretches), Arthur's window of 7 December 2026: a tip,
        # then the selected game's video timing (it stood in the toolbar).
        self.tips_create(panel).grid(row=5, column=0, columnspan=2, sticky='sew', pady=(scaled(self.app, 8), 0))
        # the foot is fitted again whenever the area, the text or the indicator changes height (S1)
        self.queue_area.bind('<Configure>', lambda event: self.tips_fit_later(), add='+')
        label.bind('<Configure>', lambda event: self.tips_fit_later(), add='+')
        self.video_box.grid(in_=panel, row=6, column=0, columnspan=2, sticky='sw', pady=(8, 0))
        tk_later.follow(label, self.status, lambda *_: self.info_refresh())
        tk_later.follow(label, self.detail, lambda *_: self.info_refresh())
        # the text wraps at the buttons' width: they set the panel's, never the text
        for frame in (big, small):
            frame.bind('<Configure>', lambda event: self.info_wrap(), add='+')
        self.info_refresh()

    def queue_actions_show(self, shown):
        """The queue's toolbar buttons: shown with the queue, hidden with Compiled Games, the front-end and Options (the video
        timing and the tip, at the foot of the left panel, go with the queue area)."""
        if shown:
            self.queue_actions.pack(side='left', padx=(12, 0), after=self.compiled_button)
        else:
            self.queue_actions.pack_forget()

    def video_box_create(self, panel):
        """The selected game's video timing: a small screen in front of its list (Auto, PAL, NTSC), with the hint the word used
        to carry. Made here, placed at the foot of the panel by panel_buttons_create (Arthur, 7 December 2026)."""
        video = self.video_box = ttk.Frame(panel)
        self.video_icon = gui_icons.pixel_picture(self.app, 'screen', COLORS['muted'])   # kept: Tk drops a picture nobody holds
        self.video_label = ttk.Label(video, text=self.tr('video_timing'), compound='image', image=self.video_icon)
        self.name_picture(self.video_label, 'video_timing')
        self.video_label.pack(side='left', padx=(0, 6))
        self.hint(self.video_label, 'tip_video_timing', 'video_timing')
        self.video_name = tk.StringVar(value=self.tr('auto'))
        self.video_field = ttk.Combobox(video, textvariable=self.video_name,
                                        values=(self.tr('auto'), 'PAL', 'NTSC'), width=8, state='disabled')
        self.video_field.pack(side='left')
        self.video_field.bind('<<ComboboxSelected>>', self.change_video)
        self.hint(self.video_field, self.video_hint_key)        # greyed: says why (one game at a time, not while converting)
        return video

    def tips_create(self, panel):
        """A tip, always there, never asking anything: one picked at random at each start, « › » shows the next. Its text follows
        the language with the window's others (refresh_language finds it by its caption)."""
        pad_x, pad_y, gap, size = scaled(self.app, 8), scaled(self.app, 6), scaled(self.app, 6), scaled(self.app, 12)
        cell = self.tips_cell = tk.Frame(panel, bg=COLORS['field'], highlightthickness=1, highlightbackground=COLORS['subtle_border'],
                                         padx=pad_x, pady=pad_y)
        # the text has no padding of its own: the cell's width is its wrap plus these fixed parts, never more (review S2): the ring,
        # the padding, the gap, the arrow and its own focus ring
        self.tip_chrome = 2 * 1 + 2 * pad_x + gap + size + 2 * 1
        self.tip_label = tk.Label(cell, text='', bg=COLORS['field'], fg=COLORS['muted'], font=(self.ui_font, 9), justify='left',
                                  anchor='nw', wraplength=scaled(self.app, 120), padx=0, pady=0, bd=0, highlightthickness=0)
        self.tip_label.pack(side='left', fill='both', expand=True)
        # the arrow to the next tip: a drawn chevron (« › » is in no font subset the window ships) on a label named « Next tip » (its
        # text, kept in the interface language like the picture buttons'), focusable, a gold ring while it has the focus
        from PIL import Image, ImageDraw, ImageTk
        picture = Image.new('RGBA', (size * 4, size * 4), (0, 0, 0, 0))
        ImageDraw.Draw(picture).line([(size * 1.2, size * 0.6), (size * 3.0, size * 2.0), (size * 1.2, size * 3.4)],
                                     fill=COLORS['gold'], width=max(6, size // 2), joint='curve')
        self.tip_arrow_picture = ImageTk.PhotoImage(picture.resize((size, size), Image.LANCZOS), master=self.app)
        arrow = self.tip_arrow = tk.Label(cell, text=self.tr('daily_tip_next'), image=self.tip_arrow_picture, compound='none',
                                          bg=COLORS['field'], cursor='hand2', bd=0, padx=0, pady=0, takefocus=1,
                                          highlightthickness=1, highlightbackground=COLORS['field'], highlightcolor=COLORS['gold'])
        self.name_picture(arrow, 'daily_tip_next')
        arrow.pack(side='right', anchor='s', padx=(gap, 0))
        arrow.bind('<Button-1>', lambda event: self.tip_show(self.tip_index + 1))
        for key in ('<Return>', '<space>'):
            arrow.bind(key, lambda event: self.tip_show(self.tip_index + 1))
        self.hint(arrow, 'daily_tip_next')
        self.tip_show(self.tip_first())
        return cell

    def tip_first(self):
        """The start's tip, at random (one place, so the window tests can fix it, review S5)."""
        import random
        return random.Random().randrange(DAILY_TIPS)

    def tips_fit(self):
        """The panel's foot on a short window (review S1; Arthur, 7 December 2026): the video timing must stay reachable. First the
        tip gives way: hidden below TIP_AREA (before the log gives way, below TALL_AREA) or while the panel, with it, would be taller than the queue
        area; shown again once there is room. Then a long information text keeps its first lines and « … », the whole text in its
        hover hint. Measured from the rows' own requests, never the panel's (laid out later)."""
        cell, area = getattr(self, 'tips_cell', None), getattr(self, 'queue_area', None)
        if cell is None or area is None or getattr(self, 'info_label', None) is None:
            return
        available = area.winfo_height()
        if available <= 1:
            return
        label, full = self.info_label, self.info.get()
        if self.info_shown.get() != full:
            self.info_shown.set(full)
        self.info_elided = False
        others = self.panel_rows_height(skip=(label, cell))
        text = scaled(self.app, 8) + label.winfo_reqheight()               # the text and its gap above
        tip = cell.winfo_reqheight() + scaled(self.app, 8)                 # the tip and its gap above
        if others + text + tip <= available and available >= scaled(self.app, TIP_AREA):
            if cell.winfo_manager() != 'grid':
                cell.grid()
            return
        if cell.winfo_manager() == 'grid':
            cell.grid_remove()
        if others + text > available:
            self.info_elide(full, available - others - scaled(self.app, 8))

    def panel_rows_height(self, skip=()):
        """The left panel's height from its rows' requests (each row: its tallest slave with its vertical padding), without the
        slaves in `skip`; a slave taken out (grid_remove) counts for nothing."""
        rows = {}
        for slave in self.side_panel.grid_slaves():
            if slave in skip:
                continue
            info = slave.grid_info()
            pady = sum(int(value) for value in str(info.get('pady', 0)).strip('()').replace(',', ' ').split())
            row = int(info['row'])
            rows[row] = max(rows.get(row, 0), slave.winfo_reqheight() + pady)
        return sum(rows.values())

    def info_elide(self, full, room):
        """The longest start of `full`, cut between words and ended by « … », whose label is at most `room` high (its first line at
        least, whatever the room)."""
        import re
        label, words = self.info_label, re.split(r'(\s+)', full)
        def fits(count):
            self.info_shown.set(''.join(words[:count]).rstrip() + ' …')
            return label.winfo_reqheight() <= room
        low, high = 1, len(words)
        while low < high:                                   # the largest count that fits (the first word always shown)
            middle = (low + high + 1) // 2
            if fits(middle):
                low = middle
            else:
                high = middle - 1
        fits(low)
        self.info_elided = True

    def info_changed(self):
        """The information text changed: fitted at once (never a frame of the whole text over the video timing), and again at
        idle once the rows are laid out."""
        self.info_shown.set(self.info.get())
        self.info_elided = False
        self.tips_fit()
        self.tips_fit_later()

    def tips_fit_later(self):
        tk_later.later(self.side_panel, 'idle', self.tips_fit)

    def tip_show(self, index):
        self.tip_index = index % DAILY_TIPS
        self.tip_label.configure(text=self.tr(f'daily_tip_{self.tip_index + 1}'))
        self.tips_fit_later()

    def info_wrap(self):
        width = self.panel_big.winfo_reqwidth() + self.panel_small.winfo_reqwidth() + scaled(self.app, PANEL_GAP)
        self.info_label.configure(wraplength=max(60, width - 2))
        tip = getattr(self, 'tip_label', None)            # the tip wraps inside its cell, beside its arrow: never wider (S2)
        if tip is not None:
            tip.configure(wraplength=max(60, width - self.tip_chrome - 1))
        # the indicator too: « Paused · 3 running · 6/11 » wraps rather than widening the panel (the list never moves)
        label = getattr(self, 'queue_pill_label', None)
        if label is not None:
            label.configure(wraplength=max(60, width - scaled(self.app, 44)), justify='left')

    def panel_small_place(self):
        for row, button in enumerate(self.panel_small_buttons):
            self.panel_small.rowconfigure(row, weight=1, uniform='small')
            button.grid(in_=self.panel_small, row=row, column=0, sticky='nsew', pady=(0 if row == 0 else 4, 0))
            button.lift()

    def info_refresh(self):
        """The window's informative text: the status line, then (a blank line below) the selected game's line."""
        status, detail = self.status.get().strip(), self.detail.get().strip()
        self.info.set(status + ('\n\n' + detail if status and detail else detail if detail else ''))

    # --- the big drawn buttons -----------------------------------------------------------------------------------------

    def panel_faces_update(self):
        """Each panel button's picture, with its word under it for Convert all and Convert, in the interface language
        (gui_icons.convert_face): the gold picture of Convert all, light ones for the others, all greyed when the button is; the
        text stays the word, for the screen reader and the hint. The small buttons show their picture alone, all the same size:
        turning Pause into Resume never moves the list."""
        if getattr(self, 'start_button', None) is None:
            return
        from PIL import ImageTk
        base = toolbar_scale(self.app)
        pixels = round(9 * 96 / 72 * ui_scale(self.app))      # the toolbar's 9 pt
        path = font_file(self.language)
        for attribute, name, word, size, gold, worded in PANEL_BUTTONS:
            button = getattr(self, attribute, None)
            if button is None:
                continue
            if attribute == 'pause_button' and self.conversions_paused():
                name, word = 'resume', 'resume_word'        # U13: the same button resumes
            text = self.tr(word)
            icon, ink = (COLORS['gold'], COLORS['text']) if gold else (COLORS['text'], COLORS['text'])
            faces = tuple(ImageTk.PhotoImage(gui_icons.convert_face(text if worded else '', colour, ink2, path, pixels,
                                                                    round(size * base), name),
                                             master=self.app)
                          for colour, ink2 in ((icon, ink), (COLORS['disabled'], COLORS['disabled'])))
            self.button_images[(name, 'panel')] = faces
            try:
                button.configure(image=(faces[0], 'disabled', faces[1]), compound='image', text=text)
            except tk.TclError:
                pass
        # The panel never narrower than PANEL_MIN, whatever the language's Convert words: the small column takes the rest, so the
        # text, the indicator and the tip under the buttons keep their width (« 3 running · 6/11 » on one line).
        small, big = getattr(self, 'panel_small', None), getattr(self, 'panel_big', None)
        if small is not None and big is not None:
            self.app.update_idletasks()
            room = scaled(self.app, PANEL_MIN) - big.winfo_reqwidth() - scaled(self.app, PANEL_GAP)
            small.columnconfigure(0, minsize=max(0, room))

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
        if hasattr(self, 'tips_cell'):
            self.tips_fit_later()

    def show_queue_pill(self, text):
        """Write the indicator's text; nothing is redrawn when the text is the same."""
        pill = getattr(self, 'queue_pill', None)
        if pill is None or text == self.queue_pill_text:
            return
        self.queue_pill_text = text
        self.queue_pill_label.configure(text=text)
        self.queue_pill_sync()

    def body_rows_queue(self):
        """The body's rows as the window makes them (gui.py): row 1 (the queue area, or the view put in its place) takes the
        height. Every mode switch sets them so, there and back, so the queue area, and the split inside it, come back to the very
        size they had (Arthur's window of 7 December 2026: the rows of the former layout, a log in row 7, came back and moved the
        handle, leaving a band under the list)."""
        self.body.rowconfigure(1, weight=1, minsize=100)
        self.body.rowconfigure(7, weight=0, minsize=0)

    # --- the log, under a handle -----------------------------------------------------------------------------------------

    def saved_log_split(self):
        """The list's share the player left last time (0.15 to 0.85), else half and half."""
        try:
            value = float(getattr(self, 'start_preferences', {}).get('log_split', SPLIT_DEFAULT))
        except (TypeError, ValueError):
            value = SPLIT_DEFAULT
        return min(0.85, max(0.15, value)) if value == value else SPLIT_DEFAULT

    def log_pane_create(self, parent_split):
        """The log's pane, under the handle; returns the frame the text goes in. Never folded, nothing to click: the handle
        alone moves it."""
        self.log_pane = tk.Frame(parent_split, bg=COLORS['background'])
        self.log_place()
        return self.log_pane

    def log_place(self):
        """Place the list, the handle and the log by the share, kept within the least each keeps."""
        split = self.queue_split
        pane = getattr(self, 'log_pane', None)
        if pane is None:
            return
        total = split.winfo_height()
        handle = scaled(self.app, HANDLE)
        share = self.log_share
        if total > 1:
            least, most = scaled(self.app, LIST_MIN), total - handle - scaled(self.app, LOG_MIN)
            top = min(max(round(self.split_reference(total - handle) * share), least), max(least, most))
        else:
            top = None
        if top is None:
            self.list_pane.place(in_=split, x=0, y=0, relwidth=1, relheight=share)
            self.log_handle.place(in_=split, x=0, rely=share, relwidth=1, height=handle)
            pane.place(in_=split, x=0, rely=share, y=handle, relwidth=1, relheight=1 - share, height=-handle)
            return
        self.list_pane.place(in_=split, x=0, y=0, relwidth=1, relheight=0, height=top)
        self.log_handle.place(in_=split, x=0, y=top, rely=0, relwidth=1, height=handle)
        pane.place(in_=split, x=0, y=top + handle, rely=0, relwidth=1, relheight=0, height=max(1, total - top - handle))

    def split_reference(self, room):
        """The height the list's share is taken of: the room above and below the handle, never less than it is when the queue area
        is TALL_AREA high, so on a shorter window the log gives way (the list keeps its share of that height), down to LOG_MIN."""
        return max(room, scaled(self.app, TALL_AREA) - scaled(self.app, HANDLE))

    def log_drag(self, event):
        """The handle dragged: the share follows the pointer, within the least the list and the log keep."""
        split = self.queue_split
        total = split.winfo_height() - scaled(self.app, HANDLE)
        if total <= 1:
            return
        top = event.y_root - split.winfo_rooty() - scaled(self.app, HANDLE) // 2
        self.log_moved = True
        self.log_share = min(0.95, max(0.05, top / self.split_reference(total)))
        self.log_place()

    def log_drag_end(self):
        """Let go: the share as placed (bounds applied) is what the window remembers; a click that did not move the handle changes
        nothing. On a short window where the log is held at LOG_MIN, the pointer's share is kept, not the list's held height (it
        would shrink the list the player chose once the window is taller again)."""
        if not getattr(self, 'log_moved', False):
            return
        self.log_moved = False
        split = self.queue_split
        total = split.winfo_height() - scaled(self.app, HANDLE)
        if total > 1:
            reference = self.split_reference(total)
            held = total < reference and self.log_height() <= scaled(self.app, LOG_MIN)
            share = self.log_share if held else self.list_pane.winfo_height() / reference
            self.log_share = min(0.85, max(0.15, share))
        self.log_place()
        try:
            from .paths import save_preferences
            save_preferences(self.preferences())
        except (OSError, ValueError, tk.TclError):
            pass                                    # remembered at the next save (closing, a batch's start)

    def log_height(self):
        """The log's present height, 0 before the window is laid out."""
        try:
            return self.log_pane.winfo_height() if self.queue_split.winfo_height() > 1 else 0
        except tk.TclError:
            return 0

    def log_grip_draw(self, lit=False):
        """The handle's grip: a short rounded line in its middle, lighter under the pointer."""
        canvas = self.log_handle
        canvas.delete('grip')
        width, height = canvas.winfo_width(), canvas.winfo_height()
        if width <= 1:
            return
        half, thick = scaled(self.app, GRIP) // 2, max(2, scaled(self.app, 3))
        y = height // 2
        canvas.create_line(width // 2 - half, y, width // 2 + half, y, width=thick, capstyle='round',
                           fill=COLORS['text'] if lit else COLORS['muted'], tags='grip')
