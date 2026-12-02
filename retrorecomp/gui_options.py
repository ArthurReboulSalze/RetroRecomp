"""The options window and its pages."""
from __future__ import annotations

import importlib
import threading
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, ttk

from . import core_budget
from . import online, tk_later
from .paths import APP_NAME, save_preferences, selected_bios_path, console_options
from .i18n import STRINGS, log_text
from .languages import language_code
from .cover_settings import (
    FIELDS as COVER_FIELDS, load_settings as load_cover_settings, save_settings as save_cover_settings,
)
from .cover_keyring import KeyringError
from .cover_sources import PROVIDERS as COVER_PROVIDERS
from .themes import PALETTE as COLORS
from .gui_common import EDGE, PROFILES, RESTART_OPTIONS, SENDING_AVAILABLE, restart_needed

# How each machine's options page is laid out. The page itself is built from the profile (build_console_tab);
# only the look that differs between machines is listed here, and a machine missing from the table gets the
# plain look: a note that does not wrap, no extra checkbox. The note wraps per machine and not at one common
# width on purpose (1.6.3: no visible change). 'note' is the interface key of the note when it is not
# 'options_<id>_note'; 'extended' adds the Sega mapper checkbox (the "extended" native coverage setting).
PAGE_LAYOUT = {
    'gbc': {'note': 'options_gb_note'},      # the Game Boy's deep validation, same words
    'sms': {'note': 'options_sega_note', 'extended': True},
    'gg': {'note': 'options_sega_note', 'extended': True},
    'md': {'wraplength': 590},
    'snes': {'wraplength': 590},
    'ng': {'wraplength': 880, 'justify': 'left', 'pady': (0, 20)},
    'cps1': {'wraplength': 880, 'justify': 'left', 'pady': (0, 14)},
    'cps2': {'wraplength': 880, 'justify': 'left', 'pady': (0, 14)},
    'konami': {'wraplength': 880, 'justify': 'left', 'pady': (0, 14)},
    'x68': {'wraplength': 840, 'justify': 'left', 'pady': (0, 14)},
}
# A firmware row (OptionKey kind 'path'): the space above its label, the file types of Browse, the title of the
# dialog ('browse', or the option's own label), whether the saved path is shown resolved against the export
# folder ('resolve'; the X68000's two files are still shown as saved, as in 1.6.2) and, for a firmware the
# window can verify, the (module, function) that does it: the row then has a Check button and a status line.
# 'folder' adds a second Browse button for a folder (the Amiga Kickstart row takes a file or a folder); 'text' says that the
# check function returns the status text itself (it is given the interface language) instead of an identity to report.
FIRMWARE_ROWS_DEFAULT = {'pady': (8, 4), 'title': 'browse', 'resolve': False,
                         'filetypes': [('ROM / DAT', '*.dat *.rom *.bin'), ('All files', '*.*')]}
FIRMWARE_ROWS = {
    'ng_bios': {'pady': (0, 8), 'title': 'label', 'filetypes': [('ZIP', '*.zip')], 'resolve': True,
                'check': ('neogeo', 'validate_bios')},
    'qsound_rom': {'pady': (8, 8), 'title': 'label', 'filetypes': [('ZIP / BIN', '*.zip *.bin'), ('All files', '*.*')], 'resolve': True,
                   'check': ('cps1_qsound', 'validate_dsp_rom')},
    'amiga_kickstart': {'pady': (0, 8), 'title': 'label', 'filetypes': [('Kickstart', '*.rom *.bin'), ('All files', '*.*')],
                        'resolve': True, 'folder': True, 'text': True, 'check': ('amiga_kickstart', 'validate_kickstarts')},
    'a1200_kickstart': {'pady': (0, 8), 'title': 'label', 'filetypes': [('Kickstart', '*.rom *.bin'), ('All files', '*.*')],
                            'resolve': True, 'folder': True, 'text': True, 'check': ('amiga_kickstart', 'validate_kickstarts')},
    # The Atari ST TOS: a file or a folder like the Kickstart, but without a Check button (the conversion reads it by content).
    'atarist_tos': {'pady': (0, 8), 'title': 'label', 'filetypes': [('TOS', '*.img *.rom'), ('All files', '*.*')],
                    'resolve': True, 'folder': True},
    # The MSX BIOS: one file (a 32 KiB main ROM), optional; without it the machine boots C-BIOS. No Check button (read by content).
    'msx_bios': {'pady': (0, 8), 'title': 'label', 'filetypes': [('MSX BIOS', '*.rom *.bin'), ('All files', '*.*')],
                 'resolve': True},
    # The MSX2 BIOS pair: the main ROM and its 16 KiB sub-ROM, both optional; without them the machine boots C-BIOS's MSX2 images.
    'msx2_bios': {'pady': (0, 8), 'title': 'label', 'filetypes': [('MSX2 BIOS', '*.rom *.bin'), ('All files', '*.*')],
                  'resolve': True},
    'msx2_subrom': {'pady': (0, 8), 'title': 'label', 'filetypes': [('MSX2 sub-ROM', '*.rom *.bin'), ('All files', '*.*')],
                    'resolve': True},
}


def fit_combobox(box, values=None, least=6):
    """Widen a list so that its longest value shows whole in every language: ttk counts its width in average digits of its
    font, which a Japanese or Chinese text (each character about two digits wide) overran (« 自動（12 », 29 November 2026).
    Measured with the list's own font; never narrower than `least` or than the width it was given."""
    from tkinter import font as tkfont
    values = [str(value) for value in (values if values is not None else box.cget('values'))]
    if not values:
        return box
    try:
        name = ttk.Style(box).lookup('TCombobox', 'font') or 'TkDefaultFont'
        face = tkfont.Font(root=box, font=name)
    except tk.TclError:
        face = tkfont.nametofont('TkDefaultFont', root=box)
    digit = max(1, face.measure('0'))
    needed = max(-(-face.measure(value) // digit) for value in values) + 2
    try:
        given = int(str(box.cget('width')) or 0)
    except ValueError:
        given = 0
    box.configure(width=max(least, given, needed))
    return box


class OptionsMixin:
    """The options window and its pages."""

    def build_theme_row(self, parent):
        """The colour theme: a list of the presets (themes.py) and, under it, the note that a change shows after a restart."""
        from . import themes
        row = ttk.Frame(parent)
        row.pack(anchor='w', pady=(4, 2))
        ttk.Label(row, text=self.tr('theme')).pack(side='left', padx=(0, 10))
        names = {name: self.tr(themes.NAME_KEYS[name]) for name in themes.PRESETS}
        shown = tk.StringVar(value=names.get(self.theme.get(), names[themes.DEFAULT]))
        box = fit_combobox(ttk.Combobox(row, textvariable=shown, values=list(names.values()), width=24, state='readonly'))
        box.pack(side='left')
        self.wheel_guard(box)
        box.bind('<<ComboboxSelected>>', lambda _event: self.theme.set(
            next(name for name, text in names.items() if text == shown.get())))
        self.option_controls.append((box, 'readonly'))
        self.hint(box, 'tip_theme')
        ttk.Label(parent, text=self.tr('theme_note'), style='Muted.TLabel', wraplength=760,
                  justify='left').pack(anchor='w', padx=(24, 0), pady=(0, 8))

    def apply_rounded_corners(self):
        """Options, « Rounded corners »: the styles and the cards of every open window change now, then what the converter draws
        itself with the shape (the player's badges in the header) is drawn again."""
        from .rounded_skin import set_rounded
        if set_rounded(self.app, bool(self.rounded_corners.get())):
            self.render_player()

    def wheel_guard(self, control):
        """Over a list or a number field, the wheel scrolls the page rather than changing the value under the pointer by accident.
        Bound where the control is made (it was a walk of the whole notebook after the build)."""
        for sequence in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
            control.bind(sequence, lambda event: (self.options_wheel(event), 'break')[1])

    def build_scan_options(self, page, console):
        """Scan level, pass limit and frame budget for one console, with a short
        note on what is recommended and why."""
        from .scan_levels import LEVELS
        section = ttk.LabelFrame(page, text=self.tr('scan_section'), padding=10)
        section.pack(fill='x', pady=(0, 12))
        ttk.Label(section, text=self.tr('scan_note_' + console), style='Muted.TLabel',
                  wraplength=840, justify='left').pack(anchor='w', pady=(0, 8))
        row = ttk.Frame(section)
        row.pack(anchor='w')
        labels = {level: self.tr('scan_' + level) for level in LEVELS}
        shown = tk.StringVar(value=labels[self.scan_level[console].get()])
        ttk.Label(row, text=self.tr('scan_level')).grid(row=0, column=0, sticky='w', padx=(0, 22))
        level_box = fit_combobox(ttk.Combobox(row, textvariable=shown, values=list(labels.values()), width=16,
                                              state='readonly'))
        level_box.grid(row=1, column=0, sticky='w', padx=(0, 22), pady=(5, 0))
        self.wheel_guard(level_box)

        # The time one game usually takes at the chosen level on the reference PC (gui_estimates.py).
        timing = tk.StringVar(value=self.level_estimate_text(console))
        self.level_timings[console] = timing     # written again when the language changes (render_level_estimates)

        def pick(_event=None, console=console, shown=shown, labels=labels, timing=timing):
            for level, label in labels.items():
                if label == shown.get():
                    self.scan_level[console].set(level)
            timing.set(self.level_estimate_text(console))
        level_box.bind('<<ComboboxSelected>>', pick)
        self.option_controls.append((level_box, 'readonly'))
        self.hint(level_box, 'tip_scan_level')
        for column, (key, variables, limit, shared) in enumerate((
                ('scan_passes', self.scan_passes, 10, self.passes.get()),
                ('scan_frames', self.scan_frames, 10000, self.frames.get()),
                ('scan_jobs', self.scan_jobs, core_budget.max_conversions(),
                 core_budget.resolve_conversions(self.jobs.get()))), start=1):
            ttk.Label(row, text=self.tr(key, default=shared)).grid(row=0, column=column, sticky='w', padx=(0, 22))
            control = ttk.Spinbox(row, textvariable=variables[console], from_=1, to=limit, width=8)
            control.grid(row=1, column=column, sticky='w', padx=(0, 22), pady=(5, 0))
            self.wheel_guard(control)
            self.option_controls.append((control, 'normal'))
            self.hint(control, 'tip_' + key)
        ttk.Label(section, textvariable=timing, style='Muted.TLabel', wraplength=840,
                  justify='left').pack(anchor='w', pady=(8, 0))

    def show_options(self):
        if self.busy:
            return
        if self.options_panel is not None and self.options_panel.winfo_exists():
            self.close_options()
            return
        if getattr(self, 'front_end_visible', False):
            self.leave_front_end(then='queue')
        if self.collection_visible:
            self.toggle_compiled_games()
        # The options live inside the main window, in place of the queue, like
        # the compiled-games view: no second window to find or close.
        panel = ttk.Frame(self.body)
        self.options_panel = panel
        self.option_controls = []
        self.level_timings = {}
        self.option_tooltips_start = len(self.tooltips)
        for widget in self.compiler_widgets:
            widget.grid_remove()
        self.queue_actions.pack_forget()
        self.body.rowconfigure(1, weight=1, minsize=100)
        self.body.rowconfigure(7, weight=0, minsize=0)
        # Same side margins as the queue table and the log below it.
        panel.grid(row=1, column=0, rowspan=7, sticky='nsew', padx=EDGE, pady=(0, 12))
        try:
            self.options_button.state(['selected'])
        except (AttributeError, tk.TclError):
            pass

        notebook = ttk.Notebook(panel)
        notebook._retro_tab_keys = {}
        notebook.pack(fill='both', expand=True, padx=0, pady=(6, 4))

        # Every tab scrolls when the window is shorter than its content: a
        # light scrollbar appears, and the wheel scrolls anywhere on the page.
        self.option_scrollers = []
        # bind_all's commands are nobody's widget's: tkinter never deletes them, so close_options does (three per opening otherwise).
        self.option_wheel_commands = [panel.bind_all(sequence, self.options_wheel)
                                      for sequence in ('<MouseWheel>', '<Button-4>', '<Button-5>')]

        def tab(key):
            page = ttk.Frame(notebook)
            notebook.add(page, text=self.tr(key))
            notebook._retro_tab_keys[str(page)] = key
            return self.scrolled_page(page)

        def checkbox(parent, key, variable, hint):
            control = ttk.Checkbutton(parent, text=self.tr(key), variable=variable)
            control.pack(anchor='w', pady=(0, 8))
            self.option_controls.append((control, 'normal'))
            if hint:
                self.hint(control, hint)
            return control

        # Common holds the shared settings, the account and box art, in two columns that fill the window's width (Arthur,
        # 29 November 2026: « qu'on remplisse l'espace vide sur la droite »). Left: where games go, what they carry and what
        # is fetched or shown at start, then firmware, the account and disk space. Right: how conversions run and how the
        # window looks, then box art. Below the width two columns need, the right one goes under the left (small screens,
        # large fonts): place_common_columns.
        common = tab('options_common')
        # Four blocks: the settings of each column, then its sections, so that the sections of both columns start on one
        # line (Arthur: « aligner BIOS et jaquette, quitte à laisser un petit peu de vide sous la sélection du thème »).
        left, right, left_low, right_low = (ttk.Frame(common) for _ in range(4))
        self.options_columns = (left, right, left_low, right_low)
        ttk.Label(left, text=self.tr('output')).pack(anchor='w', pady=(0, 8))
        self.custom_output_control = ttk.Checkbutton(left, text=self.tr('custom_output'),
            variable=self.custom_output, command=self.change_output_mode)
        self.custom_output_control.pack(anchor='w', pady=(0, 8))
        self.option_controls.append((self.custom_output_control, 'normal'))
        self.hint(self.custom_output_control, 'tip_custom_output')
        output_row = ttk.Frame(left)
        output_row.pack(fill='x', pady=(0, 16))
        output_row.columnconfigure(0, weight=1)
        self.output_field = ttk.Entry(output_row, textvariable=self.output)
        self.output_field.grid(row=0, column=0, sticky='ew')
        self.output_field.bind('<FocusOut>', lambda event: self.reload_queue())
        self.hint(self.output_field, 'tip_output')
        self.output_browse = ttk.Button(output_row, text=self.tr('browse'), command=self.choose_output)
        self.output_browse.grid(row=0, column=1, padx=(8, 0))
        self.hint(self.output_browse, 'tip_output')
        self.update_output_controls()

        self.icon_tags_control = None
        for key, variable, hint in (('icon', self.use_cover, 'tip_icon'),
                                     ('icon_tags', self.icon_tags, 'tip_icon_tags'),
                                     ('online', self.online, 'tip_online'),
                                     ('use_shared_base', self.use_shared_base, 'tip_use_shared_base'),
                                     ('startup_update_check', self.check_at_startup, 'tip_startup_update_check')):
            control = checkbox(left, key, variable, hint)
            if key == 'icon_tags':
                self.icon_tags_control = control
        self.front_end_start_options(left, checkbox)
        self.front_end_menu_row(left)

        for key, variable, hint in (('overwrite', self.overwrite, 'tip_overwrite'),
                                     ('force', self.force, 'tip_force'),
                                     ('low_priority', self.low_priority, 'tip_low_priority'),
                                     ('compress_games', self.compress_games, 'compress_games_note')):
            checkbox(right, key, variable, hint)
        # Why the option exists, in plain sight (not only in the hint): Windows Defender.
        ttk.Label(right, text=self.tr('compress_games_note'), style='Muted.TLabel', wraplength=760,
                  justify='left').pack(anchor='w', padx=(24, 0), pady=(0, 8))
        limits = ttk.Frame(right)
        limits.pack(anchor='w', pady=(4, 14))
        for column, (key, variable, hint, limit, kind) in enumerate((
                ('passes', self.passes, 'tip_passes', 10, 'combo'),
                ('frames', self.frames, 'tip_frames', 10000, 'spin'),
                ('jobs', self.jobs, 'tip_jobs', core_budget.max_conversions(), 'jobs'))):
            ttk.Label(limits, text=self.tr(key)).grid(row=0, column=column, sticky='w', padx=(0, 22))
            if kind == 'jobs':
                control = self.jobs_choice(limits, variable, limit)
            elif kind == 'combo':
                control = ttk.Combobox(limits, textvariable=variable, values=list(range(1, limit + 1)),
                                       width=6, state='readonly')
            else:
                control = ttk.Spinbox(limits, textvariable=variable, from_=1, to=limit, width=8)
            control.grid(row=1, column=column, sticky='w', padx=(0, 22), pady=(5, 0))
            self.wheel_guard(control)
            self.option_controls.append((control, 'readonly' if kind in ('combo', 'jobs') else 'normal'))
            self.hint(control, hint)
        control = self.rounded_corners_control = checkbox(right, 'rounded_corners', self.rounded_corners,
                                                          'tip_rounded_corners')
        # The choice applies at once to every open window (rounded_skin.set_rounded); the note says what the option is.
        tk_later.follow(control, self.rounded_corners, lambda *args: self.apply_rounded_corners())
        self.rounded_corners_note = ttk.Label(right, text=self.tr('rounded_corners_note'), style='Muted.TLabel',
                                              wraplength=760, justify='left')
        self.rounded_corners_note.pack(anchor='w', padx=(24, 0), pady=(0, 8))
        self.build_theme_row(right)

        # BIOS and firmware: one search that fills the firmware paths of every machine from a folder (gui_firmware.py),
        # after a review; the machines' pages keep only their own path fields.
        firmware = self.firmware_frame = ttk.LabelFrame(left_low, text=self.tr('options_firmware'), padding=(12, 8))
        firmware.pack(fill='x', pady=(10, 0))
        self.build_firmware_search_button(firmware).pack(anchor='w')
        self.firmware_explain = ttk.Label(firmware, text=self.tr('firmware_search_explain'), style='Muted.TLabel',
                                          wraplength=760, justify='left')
        self.firmware_explain.pack(anchor='w', pady=(8, 0))
        # The Retro-Recomp account and disk space under the firmware; box art under the right column's settings.
        account = self.account_frame = ttk.LabelFrame(left_low, text=self.tr('options_account'), padding=(12, 8))
        account.pack(fill='x', pady=(14, 0))
        self.build_account_options(account)
        covers = self.covers_frame = ttk.LabelFrame(right_low, text=self.tr('options_boxart'), padding=(12, 8))
        covers.pack(fill='x', pady=(10, 0))
        self.build_cover_options(covers, checkbox)
        # Disk space: the build folders that earlier conversions left (left column, under the account: the box-art section is
        # the tallest one).
        disk = self.disk_frame = ttk.LabelFrame(left_low, text=self.tr('options_disk_space'), padding=(12, 8))
        disk.pack(fill='x', pady=(14, 0))
        self.build_disk_options(disk)
        self.place_common_columns(common)
        for column in self.options_columns:
            column.bind('<Configure>', lambda _event, column=column: tk_later.later(column, 'idle', self.fit_notes, column),
                        add='+')

        # One page per machine, built from its profile (build_console_tab), all in a second tab: a list at the top picks
        # the machine whose page shows below (one tab per machine no longer fitted the window).
        self.build_console_pages(notebook, checkbox)

        buttons = ttk.Frame(panel)
        # Reserve the footer first: Tk otherwise gives a tall notebook all
        # available height on Linux, clipping the Close button to a few pixels.
        buttons.pack(side='bottom',before=notebook,fill='x',padx=0,pady=(0,6))
        ttk.Button(buttons, text=self.tr('close_options'), width=-26,
                   command=self.close_options).pack(side='right', pady=(2, 0), ipady=2)
        # To its left, « Save and restart Retro-Recomp »: enabled once an option that shows only at the next start changed.
        self.restart_button = ttk.Button(buttons, text=self.tr('restart_options'), width=-26, command=self.save_and_restart)
        self.restart_button.pack(side='right', padx=(0, 10), pady=(2, 0), ipady=2)
        self.hint(self.restart_button, lambda: 'tip_restart_options' if self.restart_ready() else 'tip_restart_options_off')
        for name in RESTART_OPTIONS:
            tk_later.follow(self.restart_button, getattr(self, name), self.update_restart_button)
        self.update_restart_button()
        self.queue_background(self.body)

    # Options › Common: the width two columns need (at 96 dpi; ui_fonts.scaled follows the screen's scaling), and the room
    # between them. Below it the right column goes under the left one.
    TWO_COLUMNS = 900
    COLUMN_GAP = 28

    def place_common_columns(self, page):
        """Grid Common's two columns side by side when the page is wide enough (each one's settings on the first row, its
        sections on the second, so both columns' sections start on one line), else everything in one column: the left
        settings, the right settings, then the sections. Again each time the page's width crosses that line."""
        from .ui_fonts import scaled
        left, right, left_low, right_low = self.options_columns

        def place(_event=None):
            wide = page.winfo_width() >= scaled(page, self.TWO_COLUMNS) or page.winfo_width() <= 1
            if getattr(page, '_retro_wide', None) == wide:
                return
            page._retro_wide = wide
            gap = scaled(page, self.COLUMN_GAP)
            if wide:
                page.columnconfigure(0, weight=1, uniform='common')
                page.columnconfigure(1, weight=1, uniform='common')
                for frame, row, column in ((left, 0, 0), (right, 0, 1), (left_low, 1, 0), (right_low, 1, 1)):
                    frame.grid(row=row, column=column, sticky='new', pady=0,
                               padx=(0, gap // 2) if column == 0 else (gap // 2, 0))
            else:
                page.columnconfigure(0, weight=1, uniform='')
                page.columnconfigure(1, weight=0, uniform='', minsize=0)
                for row, frame in enumerate((left, right, left_low, right_low)):
                    frame.grid(row=row, column=0, sticky='new', padx=0, pady=(18, 0) if row == 1 else 0)
        page.bind('<Configure>', place, add='+')
        self.place_common = place          # the layout again (tests, a font change)
        place()

    def fit_notes(self, column):
        """The explanatory notes of one Common column wrap at its width, not at a fixed one (the columns follow the window)."""
        width = column.winfo_width()
        if width <= 1:
            return
        stack = list(column.winfo_children())
        while stack:
            widget = stack.pop()
            stack.extend(widget.winfo_children())
            if widget.winfo_class() != 'TLabel':
                continue
            try:
                wrap = int(str(widget.cget('wraplength')) or 0)
            except (tk.TclError, ValueError):
                continue
            if wrap <= 0:
                continue
            # Its left edge inside the column (the managers' layout), and the right edge each frame it sits in leaves: a
            # section's border and padding, as wide on the right as its first child stands from the left.
            left, insets, parent = widget.winfo_x(), 0, widget.master
            while parent is not None and parent is not column:
                inner = [child.winfo_x() for child in parent.winfo_children() if child.winfo_manager()]
                insets += min(inner, default=0)
                left += parent.winfo_x()
                parent = parent.master
            room = max(160, width - left - insets - 6)
            if abs(room - wrap) > 2:
                widget.configure(wraplength=room)

    def restart_option_values(self):
        """The options of RESTART_OPTIONS as the window holds them now."""
        return {name: getattr(self, name).get() for name in RESTART_OPTIONS}

    def restart_ready(self):
        """True once an option that shows only at the next start differs from the value the window started with."""
        started = getattr(self, 'started_options', None)       # set at the end of Application.__init__
        return started is not None and restart_needed(started, self.restart_option_values())

    def update_restart_button(self, *_args):
        button = getattr(self, 'restart_button', None)
        try:
            if button is not None and button.winfo_exists():
                button.state(['!disabled'] if self.restart_ready() else ['disabled'])
        except tk.TclError:
            pass

    def save_and_restart(self):
        """Options › « Save and restart Retro-Recomp »: save like « Save and close the options », then close through the
        normal quit path (Application.close: a running batch, an open multiplayer room and the closing card ask first, as
        when quitting), which starts the converter again just before the window goes (start_restart_process)."""
        if not self.restart_ready() or not self.close_options():
            return
        self.restart_after_close = True
        self.close()
        try:
            open_still = bool(self.app.winfo_exists())
        except tk.TclError:
            open_still = False
        # A question answered « stay » keeps the window and cancels the restart; a close left waiting (the batch stopping,
        # the recompile or the send of the closing card) restarts when it happens.
        if open_still and not (self.close_when_idle or self.closing_send
                               or getattr(self, 'closing_send_deadline', None) is not None):
            self.restart_after_close = False

    def start_restart_process(self):
        """The new converter, started just before this window closes; it opens once this process exited
        (updater.start_restart). False when it could not start: the window then stays open."""
        from .updater import start_restart
        try:
            start_restart()
        except OSError as error:
            self.restart_after_close = False
            messagebox.showerror(APP_NAME, self.tr('restart_failed', error=error))
            return False
        return True

    def build_console_pages(self, notebook, checkbox):
        """The Consoles tab: a read-only list of the machines, then the options page of the one chosen. The list opens
        on the machine chosen in the queue's system list (else the last page shown, else the first)."""
        holder = ttk.Frame(notebook)
        notebook.add(holder, text=self.tr('options_consoles'))
        notebook._retro_tab_keys[str(holder)] = 'options_consoles'
        top = ttk.Frame(holder, padding=(18, 14, 18, 0))
        top.pack(fill='x')
        stack = ttk.Frame(holder)
        stack.pack(fill='both', expand=True)
        # (profile id, page title key, frame). A machine's page is built the first time it is shown (build_console_page):
        # building all 27 when Options opened took about a second and a half on the owner's PC (27 November 2026), and
        # closing Options destroyed them all again.
        pages = [(profile.id, profile.options_tab, ttk.Frame(stack)) for profile in PROFILES]
        built = set()

        def build(index):
            """Build the page of machine `index` if it is not yet (a page another part of the window needs, a test)."""
            if index in built or not 0 <= index < len(pages):
                return
            built.add(index)
            frame = pages[index][2]
            first = len(self.option_controls)
            self.build_console_tab(PROFILES[index], lambda key, frame=frame: self.scrolled_page(frame), checkbox)
            if self.busy or getattr(self, 'updating', False):      # what set_controls(False) did to the pages already built
                for control, _ in self.option_controls[first:]:
                    control.configure(state='disabled')
        self.build_console_page = build
        picker = ttk.Combobox(top, state='readonly', width=36, values=[self.tr(key) for _, key, _ in pages])
        picker._retro_value_keys = [key for _, key, _ in pages]   # retranslated by refresh_language
        picker.pack(side='left')
        self.wheel_guard(picker)
        self.options_console_picker = picker
        self.options_console_pages = pages

        def show(index, build_page=True):
            if build_page:
                build(index)
            for position, (_, _, frame) in enumerate(pages):
                if position == index:
                    frame.pack(fill='both', expand=True)
                else:
                    frame.pack_forget()
            picker.current(index)
            self.options_console_index = index

        picker.bind('<<ComboboxSelected>>', lambda event: show(picker.current()))
        self.show_console_page = show
        ids = [system for system, _, _ in pages]
        chosen = getattr(self, 'system_mode', 'auto')
        index = ids.index(chosen) if chosen in ids else getattr(self, 'options_console_index', 0)
        # The Common tab is the one shown at opening: the chosen machine's page is built when the Consoles tab is first shown.
        show(index if 0 <= index < len(pages) else 0, build_page=False)

        def consoles_shown(_event=None):
            try:
                if notebook.select() == str(holder):
                    build(self.options_console_index)
            except tk.TclError:
                pass
        notebook.bind('<<NotebookTabChanged>>', consoles_shown, add='+')

    def build_console_tab(self, profile, tab, checkbox):
        """The options page of one machine, read from its profile: the scan level, the on/off options it declares
        (OptionKey 'flag' with a label), its note, the firmware files and choices it declares ('path', 'choice'),
        the long tasks it offers ('action'), then the ROM and feedback folders. Only how the page is laid out comes
        from PAGE_LAYOUT."""
        layout = PAGE_LAYOUT.get(profile.id, {})
        page = tab(profile.options_tab)
        self.build_scan_options(page, profile.id)
        if layout.get('extended'):
            self.extended_control = checkbox(page, 'extended', self.extended, 'tip_extended')
        for key in profile.option_keys:
            if key.kind == 'flag' and key.label:
                control = checkbox(page, key.label, getattr(self, key.name), key.hint)
                setattr(self, key.name + '_control', control)
                if key.name == 'gb_deep_validation':
                    self.gb_deep_control = control   # the name the checks of the window use
        note = {name: layout[name] for name in ('wraplength', 'justify') if name in layout}
        ttk.Label(page, text=self.tr(layout.get('note', 'options_' + profile.id + '_note')), style='Muted.TLabel',
                  **note).pack(anchor='w', **({'pady': layout['pady']} if 'pady' in layout else {}))
        for key in profile.option_keys:
            if key.kind == 'path':
                self.build_firmware_row(page, key)
        for key in profile.option_keys:
            if key.kind == 'choice':
                self.build_choice_row(page, key)
        for key in profile.option_keys:
            if key.kind == 'action':
                self.build_action_row(page, profile, key)
        self.build_feedback_options(page, profile.id)

    def option_text(self, label):
        """The label of an option: an interface string key, or the text itself where no key exists."""
        return self.tr(label) if label in STRINGS else label

    def build_firmware_row(self, page, key):
        """A file the player supplies (a console's firmware): a label, the field and Browse, and the Check button
        and status line of a firmware the window can verify."""
        row_style = {**FIRMWARE_ROWS_DEFAULT, **FIRMWARE_ROWS.get(key.name, {})}
        variable = getattr(self, key.name)
        ttk.Label(page, text=self.option_text(key.label or key.name)).pack(anchor='w', pady=row_style['pady'])
        row = ttk.Frame(page)
        row.pack(fill='x')
        field = ttk.Entry(row, textvariable=variable)
        field.pack(side='left', fill='x', expand=True)
        setattr(self, key.name + '_field', field)
        self.option_controls.append((field, 'normal'))
        browse = ttk.Button(row, text=self.tr('browse'), command=lambda name=key.name: self.choose_firmware(name))
        browse.pack(side='left', padx=(8, 0))
        self.option_controls.append((browse, 'normal'))
        if row_style.get('folder'):
            folder = ttk.Button(row, text=self.tr('browse_folder'),
                                command=lambda name=key.name: self.choose_firmware(name, folder=True))
            folder.pack(side='left', padx=(8, 0))
            self.option_controls.append((folder, 'normal'))
        if row_style.get('check'):
            check = ttk.Button(row, text=self.tr(key.name + '_check'),
                               command=lambda name=key.name: self.check_firmware(name))
            check.pack(side='left', padx=(8, 0))
            self.option_controls.append((check, 'normal'))
            ttk.Label(page, textvariable=getattr(self, key.name + '_status'), style='Muted.TLabel',
                      wraplength=880).pack(anchor='w', pady=(12, 0))

    def build_choice_row(self, page, key):
        """One of a few values (the X68000's RAM size): a label and a read-only list. A value with a string `<name>_choice_<value>` is shown in
        the interface's language; the option keeps the value itself."""
        ttk.Label(page, text=self.option_text(key.label or key.name)).pack(anchor='w', pady=(12, 4))
        variable = getattr(self, key.name)
        names = {value: self.tr(f'{key.name}_choice_{value}') if f'{key.name}_choice_{value}' in STRINGS else str(value) for value in key.choices}
        if all(name == str(value) for value, name in names.items()):
            control = ttk.Combobox(page, textvariable=variable, values=key.choices, width=8, state='readonly')
        else:
            values = {name: value for value, name in names.items()}
            shown = tk.StringVar(value=names.get(variable.get(), str(variable.get())))
            control = fit_combobox(ttk.Combobox(page, textvariable=shown, values=list(values), width=8, state='readonly'))
            control.bind('<<ComboboxSelected>>', lambda _event: variable.set(values[shown.get()]))
            # The option's variable outlives the page: the trace goes with the control (one per opening otherwise, each
            # setting a dead page's label).
            tk_later.follow(control, variable, lambda *_: shown.set(names.get(variable.get(), str(variable.get()))))
            self.option_choice_views = getattr(self, 'option_choice_views', []) + [shown]
        control.pack(anchor='w')
        self.wheel_guard(control)
        self.option_controls.append((control, 'readonly'))

    def build_action_row(self, page, profile, key):
        """A long task a machine offers (OptionKey 'action'; the strings are named after its label): a note, a button, then
        what it is doing and how it ended. It runs off Tk, so the window stays usable; reopening the options finds it running."""
        section = ttk.LabelFrame(page, text=self.tr(key.label), padding=12)
        section.pack(fill='x', pady=(12, 0))
        ttk.Label(section, text=self.tr(key.label + '_note'), style='Muted.TLabel', wraplength=840,
                  justify='left').pack(anchor='w', pady=(0, 10))
        row = ttk.Frame(section)
        row.pack(fill='x')
        button = ttk.Button(row, text=self.tr(key.label + '_button'),
                            command=lambda: self.start_option_action(profile, key))
        button.pack(side='left')
        self.hint(button, key.hint)
        bar = ttk.Progressbar(row, mode='indeterminate', length=180)
        status = tk.StringVar()
        ttk.Label(section, textvariable=status, style='Muted.TLabel', wraplength=840,
                  justify='left').pack(anchor='w', pady=(8, 0))
        self.option_action_rows[key.name] = (button, bar, status)
        self.render_option_actions()

    def start_option_action(self, profile, key):
        """The button of an 'action' option: what it needs is what a conversion needs, so the build tools come first."""
        state = self.option_actions.get(key.name)
        if self.busy or self.updating or (state and state['phase'] == 'working'):
            return
        if not self.ensure_build_tools(lambda: self.start_option_action(profile, key)):
            return
        state = self.option_actions[key.name] = {'phase': 'working', 'key': key.label + '_working', 'values': {}, 'error': ''}

        def step(text_key, **values):
            state.update(key=text_key, values=values)

        def worker():
            try:
                state.update(key=profile.run_option_action(key.name, step), values={}, phase='done')
            except Exception as exc:         # the window says what stopped it: never a worker that ends in silence
                state.update(error=str(exc) or type(exc).__name__, phase='failed')

        logged = [None]

        def poll():
            text = self.option_action_text(state)
            if text != logged[0]:
                logged[0] = text
                self.messages.put(('log', text))
                self.render_option_actions()
            if state['phase'] == 'working':
                self.app.after(250, poll)
            else:
                self.render_option_actions()

        threading.Thread(target=worker, daemon=True).start()
        poll()

    def option_action_text(self, state):
        if state['phase'] == 'failed':
            return log_text(state['error'], self.language)
        return self.tr(state['key'], **state['values'])

    def render_option_actions(self):
        """The buttons of the 'action' options, from their state (after a change of language or of what is allowed too)."""
        for name, (button, bar, status) in getattr(self, 'option_action_rows', {}).items():
            state = self.option_actions.get(name)
            working = bool(state) and state['phase'] == 'working'
            try:
                if not button.winfo_exists():
                    continue
                status.set(self.option_action_text(state) if state else '')
                button.configure(state='disabled' if working or self.busy or self.updating else 'normal')
                if working:
                    bar.pack(side='left', padx=(12, 0))
                    bar.start(12)
                else:
                    bar.stop()
                    bar.pack_forget()
            except tk.TclError:
                pass

    def build_feedback_options(self, page, system):
        section = ttk.LabelFrame(page,text=self.tr('rom_folder'),padding=10)
        section.pack(fill='x',pady=(12,0))
        ttk.Label(section,text=self.tr('rom_folder_note'),style='Muted.TLabel',
                  wraplength=840).pack(anchor='w',pady=(0,6))
        row = ttk.Frame(section)
        row.pack(fill='x')
        entry = ttk.Entry(row,textvariable=self.rom_paths[system])
        entry.pack(side='left',fill='x',expand=True)
        self.option_controls.append((entry,'normal'))
        def choose_roms():
            chosen=filedialog.askdirectory(parent=self.options_panel,title=self.tr('rom_folder'))
            if chosen:self.rom_paths[system].set(chosen)
        for label,command in (('browse',choose_roms),('feedback_default',lambda:self.rom_paths[system].set(''))):
            button=ttk.Button(row,text=self.tr(label),command=command)
            button.pack(side='left',padx=(8,0))
            self.option_controls.append((button,'normal'))
        section = ttk.LabelFrame(page, text=self.tr('feedback_folder'), padding=12)
        section.pack(fill='x', pady=(12, 0))
        ttk.Label(section, text=self.tr('feedback_folder_note'), style='Muted.TLabel',
                  wraplength=840, justify='left').pack(anchor='w', pady=(0, 10))
        row = ttk.Frame(section)
        row.pack(fill='x')
        entry = ttk.Entry(row, textvariable=self.feedback_paths[system])
        entry.pack(side='left', fill='x', expand=True)
        self.option_controls.append((entry, 'normal'))
        def choose():
            selected = filedialog.askdirectory(parent=self.options_panel, title=self.tr('feedback_folder'))
            if selected:
                self.feedback_paths[system].set(selected)
        for label, command in (('browse', choose), ('feedback_default', lambda: self.feedback_paths[system].set(''))):
            button = ttk.Button(row, text=self.tr(label), command=command)
            button.pack(side='left', padx=(8, 0))
            self.option_controls.append((button, 'normal'))
        actions = ttk.Frame(section)
        actions.pack(fill='x', pady=(12, 0))
        button = ttk.Button(actions, text=self.tr('feedback_import'),
                            command=lambda: self.import_feedback(system))
        button.pack(side='left')
        self.feedback_import_buttons[system] = button
        self.option_controls.append((button, 'normal'))
        if system in self.feedback_importing:
            button.configure(state='disabled')
        ttk.Label(actions, textvariable=self.feedback_status[system], style='Muted.TLabel',
                  wraplength=560, justify='left').pack(side='left', padx=(12, 0))

    def import_feedback(self, system):
        if self.busy or self.updating or system in self.feedback_importing:
            return
        # Capture Tk values on the UI thread. The worker never touches widgets.
        preferences = {'output': self.output.get(), 'custom_output': self.custom_output.get(),
            'feedback_paths': {key: value.get().strip() for key, value in self.feedback_paths.items()}}
        self.feedback_importing.add(system)
        self.feedback_import_buttons[system].configure(state='disabled')
        self.feedback_status[system].set(self.tr('feedback_import_busy'))
        def worker():
            from .feedback import import_saved_feedback
            try:
                report = import_saved_feedback(system, preferences,
                    emit=lambda message: self.messages.put(('log', message)))
                self.messages.put(('feedback_import', system, report, None))
            except Exception as exc:
                self.messages.put(('feedback_import', system, None, str(exc)))
        threading.Thread(target=worker, daemon=True).start()

    def choose_firmware(self, name, folder=False):
        """Browse for a firmware file (or, for a row that takes one, a folder); one the window can verify is checked at once."""
        row_style = {**FIRMWARE_ROWS_DEFAULT, **FIRMWARE_ROWS.get(name, {})}
        key = next(key for _, key in console_options('path') if key.name == name)
        title = self.tr('browse' if row_style['title'] == 'browse' else key.label)
        if folder:
            path = filedialog.askdirectory(parent=self.options_panel, title=title)
        else:
            path = filedialog.askopenfilename(parent=self.options_panel, title=title, filetypes=row_style['filetypes'])
        if path:
            getattr(self, name).set(path)
            if row_style.get('check'):
                self.check_firmware(name)

    def check_firmware(self, name):
        """Verify a firmware file and say so in its status line (the Neo Geo BIOS archive)."""
        module, function = FIRMWARE_ROWS[name]['check']
        validate = getattr(importlib.import_module('.' + module, __package__), function)
        status = getattr(self, name + '_status')
        path = selected_bios_path(getattr(self, name).get())
        if path is None:
            status.set(self.tr(name + '_missing'))
            return False
        if FIRMWARE_ROWS[name].get('text'):
            status.set(validate(path, self.language))
            return True
        try:
            info = validate(path)
            status.set(self.tr(name + ('_dual' if 'aes' in info else '_valid')))
            return True
        except ValueError as exc:
            status.set(self.tr(name + '_invalid', error=str(exc)))
            return False

    def build_account_options(self, page):
        """The Retro-Recomp account in Options: who is signed in, sign in or
        out, and the account page of the site."""
        self.account_status = tk.StringVar()
        ttk.Label(page, textvariable=self.account_status, wraplength=600).pack(anchor='w', pady=(0, 8))
        row = self.account_buttons = ttk.Frame(page)
        row.pack(anchor='w')
        self.account_sign_button = ttk.Button(row, command=self.account_sign_toggle)
        self.account_sign_button.pack(side='left')
        self.account_site_button = ttk.Button(row, text=self.tr('account_open_site'),
            command=self.open_account_site)
        self.account_site_button.pack(side='left', padx=(8, 0))
        # Signed in: the RR coins, spent in the site's shop (titles, name
        # styles, badges, pins, frames, header themes); the converter only
        # draws what the account equips.
        self.account_rewards = ttk.Frame(page)
        self.account_balance = tk.StringVar()
        ttk.Label(self.account_rewards, textvariable=self.account_balance).pack(side='left')
        shop = ttk.Button(self.account_rewards, text=self.tr('account_shop_site'),
                          command=self.open_account_shop)
        shop.pack(side='left', padx=(12, 0))
        self.hint(shop, 'tip_account_shop')
        items = ttk.Button(self.account_rewards, text=self.tr('account_items_site'),
                           command=self.open_account_items)
        items.pack(side='left', padx=(8, 0))
        self.hint(items, 'tip_account_items')
        # Signed in: this player's discoveries sent after each batch. Using the
        # published base needs no account: its option is in Options > Common.
        self.account_sync = ttk.Frame(page)
        for key, variable in (('send_after_batch', self.send_after_batch),):
            control = ttk.Checkbutton(self.account_sync, text=self.tr(key), variable=variable)
            control.pack(anchor='w', pady=(0, 6))
            self.option_controls.append((control, 'normal'))
            self.hint(control, 'tip_' + key)
        self.update_account_options()

    def update_account_options(self):
        if getattr(self, 'account_status', None) is None:
            return
        try:
            current = online.account() if SENDING_AVAILABLE else None
            if not SENDING_AVAILABLE:
                self.account_status.set(self.tr('account_coming'))
            elif current:
                self.account_status.set(self.tr('account_signed_as', email=current.get('email', '')))
            else:
                self.account_status.set(self.tr('account_invite'))
            self.account_sign_button.configure(text=self.tr('account_sign_out' if current else 'account_sign_in'),
                                               state='normal' if SENDING_AVAILABLE else 'disabled')
            self.account_site_button.configure(state='normal' if SENDING_AVAILABLE else 'disabled')
            if current:
                profile = (getattr(self, 'player', None) or {}).get('profile') or {}
                coins = self.coin_balance(profile)
                text = self.tr('account_balance', coins='–' if coins is None else self.count_text(coins))
                if self.title_name(profile.get('title')):
                    text += ' · ' + self.tr('account_title', title=self.title_name(profile.get('title')))
                self.account_balance.set(text)
                self.account_rewards.pack(anchor='w', pady=(0, 8), before=self.account_buttons)
                self.account_sync.pack(anchor='w', pady=(0, 4), before=self.account_buttons)
            else:
                self.account_rewards.pack_forget()
                self.account_sync.pack_forget()
        except tk.TclError:
            pass

    def build_disk_options(self, page):
        """Options › Common › Disk space: the per-game build folders earlier
        conversions left under .build (retrorecomp/build_cleanup.py), measured
        in a worker when the options open, removed only after a confirmation."""
        ttk.Label(page, text=self.tr('disk_space_note'), style='Muted.TLabel',
                  wraplength=600, justify='left').pack(anchor='w', pady=(0, 8))
        row = ttk.Frame(page)
        row.pack(anchor='w', fill='x')
        self.disk_button = ttk.Button(row, command=self.free_disk_space)
        self.disk_button.pack(side='left')
        self.hint(self.disk_button, 'tip_disk_space')
        self.disk_status = tk.StringVar()
        ttk.Label(row, textvariable=self.disk_status, style='Muted.TLabel',
                  wraplength=460, justify='left').pack(side='left', padx=(12, 0))
        if getattr(self, 'disk_state', {}).get('phase') == 'working':
            self.render_disk_space()      # a removal started earlier is still running
        else:
            self.measure_disk_space(page)
        # The build tools and compiler caches of a packaged installation: the
        # documented way to leave nothing behind before removing Retro-Recomp
        # (or its Debian package, which cannot ask).
        self.tools_row = tools = ttk.Frame(page)
        self.tools_note = ttk.Label(tools, text=self.tr('tools_space_note'), style='Muted.TLabel',
                                    wraplength=600, justify='left')
        self.tools_note.pack(anchor='w', pady=(0, 8))
        tools_line = ttk.Frame(tools)
        tools_line.pack(anchor='w', fill='x')
        self.tools_button = ttk.Button(tools_line, command=self.remove_tool_space)
        self.tools_button.pack(side='left')
        self.hint(self.tools_button, 'tip_tools_space')
        self.tools_status = tk.StringVar()
        ttk.Label(tools_line, textvariable=self.tools_status, style='Muted.TLabel',
                  wraplength=460, justify='left').pack(side='left', padx=(12, 0))
        if getattr(self, 'tools_state', {}).get('phase') == 'working':
            self.render_disk_space()
        else:
            self.measure_tool_space(page)
        # The count of each game's discoveries is cached; emptying it loses
        # nothing (the next count reads every game again).
        # The compiled-code cache (gui_object_store.py): its size, what it takes, « Clear the cache ».
        self.build_object_store_options(page)
        cache = ttk.Frame(page)
        cache.pack(anchor='w', fill='x', pady=(14, 0))
        ttk.Label(cache, text=self.tr('discoveries_cache_note'), style='Muted.TLabel',
                  wraplength=600, justify='left').pack(anchor='w', pady=(0, 8))
        cache_line = ttk.Frame(cache)
        cache_line.pack(anchor='w', fill='x')
        button = ttk.Button(cache_line, text=self.tr('discoveries_cache_clear'),
                            command=self.clear_discoveries_cache)
        button.pack(side='left')
        self.hint(button, 'tip_discoveries_cache')
        self.cache_status = tk.StringVar()
        ttk.Label(cache_line, textvariable=self.cache_status, style='Muted.TLabel',
                  wraplength=460, justify='left').pack(side='left', padx=(12, 0))

    def clear_discoveries_cache(self):
        """Options › Common › Disk space: forget the cached count of each game's
        discoveries, after a confirmation; never while a count or send runs."""
        if self.busy or getattr(self, 'sending_count', 0):
            self.cache_status.set(self.tr('discoveries_cache_busy'))
            return
        if not messagebox.askyesno(APP_NAME, self.tr('discoveries_cache_confirm'), parent=self.app):
            return
        from .knowledge_exchange import clear_discoveries_cache
        try:
            removed = clear_discoveries_cache()
        except OSError as error:
            self.cache_status.set(self.tr('discoveries_cache_error', error=error))
            return
        self.cache_status.set(self.tr('discoveries_cache_done' if removed else 'discoveries_cache_empty'))

    MEASURE_DELAY = 300      # ms after the panel is drawn: the walk of the disk must not compete with Tk's thread for the interpreter

    def measure_later(self, page, start):
        """Start a measuring worker once `page` is drawn (idle, then MEASURE_DELAY ms), not while Options is being built."""
        tk_later.later(page, 'idle', tk_later.later, page, self.MEASURE_DELAY, start)

    def measure_tool_space(self, page=None):
        """Measure datas/tools, .deps and .build off Tk; the section only
        exists for a packaged installation. With `page` (Options opening) the worker starts once the panel is drawn, and the
        last result of this session stays shown meanwhile."""
        from . import build_cleanup
        root = build_cleanup.managed_root()
        self.tools_root = root
        cancel = self.tools_cancel = threading.Event()
        if root is None:
            self.tools_state = {'phase': 'unavailable'}
        elif page is None or getattr(self, 'tools_state', {}).get('phase') != 'measured':
            self.tools_state = {'phase': 'measuring'}
        self.render_disk_space()
        if root is None:
            return
        def worker():
            try:
                self.messages.put(('tools_space_measured', cancel, build_cleanup.tool_folders(root, cancel=cancel), None))
            except InterruptedError:
                pass
            except Exception as exc:
                self.messages.put(('tools_space_measured', cancel, None, str(exc)))
        if page is None:
            threading.Thread(target=worker, daemon=True).start()
        else:
            self.measure_later(page, lambda: None if cancel.is_set() else threading.Thread(target=worker, daemon=True).start())

    def remove_tool_space(self):
        state = getattr(self, 'tools_state', {})
        folders = state.get('folders') or []
        root = getattr(self, 'tools_root', None)
        if self.busy or self.updating or state.get('phase') != 'measured' or not folders or root is None:
            return
        size = self.size_text(sum(folder.size for folder in folders))
        if not messagebox.askyesno(APP_NAME, self.tr('tools_space_confirm', size=size),
                                   icon='warning', default='no', parent=self.app):
            return
        # No conversion starts while the folders are removed.
        self.busy = True
        self.set_controls(False)
        self.stop_button.configure(state='disabled')
        self.tools_state = {'phase': 'working'}
        self.render_disk_space()
        def worker():
            from .build_cleanup import remove_tool_folders
            try:
                outcome = remove_tool_folders(root, emit=lambda text: self.messages.put(('log', text)))
                self.messages.put(('tools_space_removed', outcome, None))
            except Exception as exc:
                self.messages.put(('tools_space_removed', None, str(exc)))
        threading.Thread(target=worker, daemon=True).start()

    def measure_disk_space(self, page=None):
        """Measure off Tk: a long-used workspace holds thousands of folders. With `page` (Options opening) the worker starts once
        the panel is drawn, and the last result of this session is shown at once and replaced when the new one arrives."""
        cancel = self.disk_cancel = threading.Event()
        if page is None or getattr(self, 'disk_state', {}).get('phase') != 'measured':
            self.disk_state = {'phase': 'measuring'}
        self.render_disk_space()
        def worker():
            from .build_cleanup import leftover_projects
            try:
                self.messages.put(('disk_space_measured', cancel, leftover_projects(cancel=cancel), None))
            except InterruptedError:
                pass
            except Exception as exc:
                self.messages.put(('disk_space_measured', cancel, None, str(exc)))
        if page is None:
            threading.Thread(target=worker, daemon=True).start()
        else:
            self.measure_later(page, lambda: None if cancel.is_set() else threading.Thread(target=worker, daemon=True).start())

    def size_text(self, count):
        """Megabytes under a gigabyte, else gigabytes, as the language writes them."""
        megabytes = count / 1048576
        if megabytes < 1024:
            return self.tr('size_megabytes', value=str(max(1, round(megabytes)) if count else 0))
        value = f'{megabytes / 1024:.1f}'
        if language_code(self.language) in ('fr', 'it', 'es', 'de', 'ru'):
            value = value.replace('.', ',')
        return self.tr('size_gigabytes', value=value)

    def render_disk_space(self):
        """The Disk space line and button, from self.disk_state (also after a
        language change)."""
        button, state = getattr(self, 'disk_button', None), getattr(self, 'disk_state', None)
        try:
            if button is None or state is None or not button.winfo_exists():
                return
        except tk.TclError:
            return
        phase = state['phase']
        projects = state.get('projects') or []
        removable = [project for project in projects if not project.in_use]
        kept = [project for project in projects if project.in_use]
        size = lambda chosen: self.size_text(sum(project.size for project in chosen))
        if phase == 'measured':
            text = (self.tr('disk_space_found', count=len(removable), size=size(removable)) if removable else
                    '' if kept else self.tr('disk_space_none'))
            if kept:
                text = (text + ' ' if text else '') + self.tr('disk_space_in_use', count=len(kept), size=size(kept))
        elif phase == 'done':
            outcome = state['outcome']
            text = self.tr('disk_space_done', size=self.size_text(outcome['freed']), count=outcome['removed'])
            if outcome['kept'] or outcome['errors']:
                text += ' ' + self.tr('disk_space_not_removed', count=outcome['kept'] + len(outcome['errors']))
        elif phase == 'error':
            text = self.tr('disk_space_error', error=state['error'])
        else:
            text = self.tr('disk_space_measuring' if phase == 'measuring' else 'disk_space_working')
        try:
            self.disk_status.set(text)
            ready = phase == 'measured' and bool(removable)
            button.configure(text=self.tr('disk_space_free_size', size=size(removable)) if ready
                             else self.tr('disk_space_free'),
                             state='normal' if ready and not self.busy and not self.updating else 'disabled')
        except tk.TclError:
            pass
        self.render_tool_space()

    def render_tool_space(self):
        """The build tools and caches line and button (hidden outside a
        packaged installation), from self.tools_state."""
        button, state = getattr(self, 'tools_button', None), getattr(self, 'tools_state', None)
        try:
            if button is None or state is None or not button.winfo_exists():
                return
            if state['phase'] == 'unavailable':
                self.tools_row.pack_forget()
                return
            if not self.tools_row.winfo_manager():
                self.tools_row.pack(anchor='w', fill='x', pady=(14, 0))
        except tk.TclError:
            return
        phase = state['phase']
        folders = state.get('folders') or []
        total = sum(folder.size for folder in folders)
        if phase == 'measured':
            text = self.tr('tools_space_found', size=self.size_text(total)) if folders else self.tr('tools_space_none')
        elif phase == 'done':
            outcome = state['outcome']
            text = self.tr('tools_space_done', size=self.size_text(outcome['freed']))
            if outcome['kept'] or outcome['errors']:
                text += ' ' + self.tr('disk_space_not_removed', count=outcome['kept'] + len(outcome['errors']))
        elif phase == 'error':
            text = self.tr('tools_space_error', error=state['error'])
        else:
            text = self.tr('tools_space_measuring' if phase == 'measuring' else 'tools_space_working')
        try:
            self.tools_status.set(text)
            ready = phase == 'measured' and bool(folders)
            button.configure(text=self.tr('tools_space_remove_size', size=self.size_text(total)) if ready
                             else self.tr('tools_space_remove'),
                             state='normal' if ready and not self.busy and not self.updating else 'disabled')
            self.tools_note.configure(text=self.tr('tools_space_note'))
        except tk.TclError:
            pass

    def free_disk_space(self):
        state = getattr(self, 'disk_state', {})
        removable = [project for project in state.get('projects') or [] if not project.in_use]
        if self.busy or self.updating or state.get('phase') != 'measured' or not removable:
            return
        size = self.size_text(sum(project.size for project in removable))
        if not messagebox.askyesno(APP_NAME, self.tr('disk_space_confirm', count=len(removable), size=size),
                                   icon='warning', default='no', parent=self.app):
            return
        # No conversion starts while folders are removed; there is nothing to stop.
        self.busy = True
        self.set_controls(False)
        self.stop_button.configure(state='disabled')
        self.disk_state = {'phase': 'working'}
        self.render_disk_space()
        def worker():
            from .build_cleanup import remove_projects
            try:
                outcome = remove_projects(removable, emit=lambda text: self.messages.put(('log', text)))
                self.messages.put(('disk_space_freed', outcome, None))
            except Exception as exc:
                self.messages.put(('disk_space_freed', None, str(exc)))
        threading.Thread(target=worker, daemon=True).start()

    def account_sign_toggle(self):
        if online.account():
            self.sign_out()
        else:
            self.sign_in_from_header()
        self.update_account_options()

    def build_cover_options(self, page, checkbox):
        self.cover_settings = load_cover_settings()
        self.cover_3d = tk.BooleanVar(value=self.cover_settings['box_3d'])
        checkbox(page, 'cover_box_3d', self.cover_3d, 'tip_cover_box_3d')
        checkbox(page, 'cover_ask_option', self.ask_missing_cover, 'tip_cover_ask_option')
        ttk.Label(page, text=self.tr('cover_sources_note'), style='Muted.TLabel',
                  wraplength=610).pack(anchor='w', pady=(0, 12))
        providers = list(COVER_PROVIDERS)
        self.cover_source = tk.StringVar(value=COVER_PROVIDERS[providers[0]][0])
        selector = ttk.Combobox(page, textvariable=self.cover_source,
            values=[COVER_PROVIDERS[p][0] for p in providers], state='readonly', width=24)
        selector.pack(anchor='w', pady=(0, 8))
        self.wheel_guard(selector)
        self.option_controls.append((selector, 'readonly'))
        host = ttk.Frame(page)
        host.pack(fill='both', expand=True)
        self.cover_accounts = {}
        cards = {}
        for provider in providers:
            card = ttk.Frame(host)
            cards[provider] = card
            ttk.Label(card, text=self.tr('cover_note_' + provider), style='Muted.TLabel',
                      wraplength=610).pack(anchor='w', pady=(0, 10))
            fields = ttk.Frame(card)
            fields.pack(fill='x')
            fields.columnconfigure(1, weight=1)
            self.cover_accounts[provider] = {}
            for row, field in enumerate(COVER_FIELDS.get(provider, ())):
                variable = tk.StringVar(value=self.cover_settings['accounts'][provider][field])
                self.cover_accounts[provider][field] = variable
                ttk.Label(fields, text=self.tr('cover_field_' + field)).grid(
                    row=row, column=0, sticky='w', padx=(0, 14), pady=4)
                entry = ttk.Entry(fields, textvariable=variable,
                    show='' if field in ('devid', 'ssid', 'client_id') else '•')
                entry.grid(row=row, column=1, sticky='ew', pady=4)
                self.option_controls.append((entry, 'normal'))
            link = ttk.Button(card, text=self.tr('cover_api_link'),
                command=lambda url=COVER_PROVIDERS[provider][1]: webbrowser.open(url))
            link.pack(anchor='w', pady=(10, 0))
            self.option_controls.append((link, 'normal'))

        def select(_event=None):
            for provider, card in cards.items():
                card.pack_forget()
                if self.cover_source.get() == COVER_PROVIDERS[provider][0]:
                    card.pack(fill='both', expand=True)
        selector.bind('<<ComboboxSelected>>', select)
        select()
        ttk.Label(page, text=self.tr('cover_secrets_note'), style='Muted.TLabel',
                  wraplength=610).pack(anchor='w', pady=(8, 0))
        if self.cover_settings.get('credential_error'):
            ttk.Label(page, text=self.tr('cover_unlock_failed'), wraplength=610).pack(anchor='w')

    def jobs_choice(self, parent, variable, most):
        """Games converted at once: "Automatic (n)" (saved as 0), then every number up to what this PC may run."""
        automatic = self.tr('jobs_automatic', count=core_budget.automatic_conversions())
        values = [automatic, *map(str, range(1, most + 1))]
        shown = tk.StringVar(parent, value=automatic if variable.get() <= 0 else str(min(variable.get(), most)))
        box = fit_combobox(ttk.Combobox(parent, textvariable=shown, values=values, width=8, state='readonly'))
        box.shown = shown       # the variable lives as long as its list
        box.bind('<<ComboboxSelected>>',
                 lambda _event: variable.set(0 if shown.get() == automatic else int(shown.get())))
        return box

    def close_options(self):
        """Save the options and close the panel; True once saved (an invalid field or a locked keyring keeps it open)."""
        panel = self.options_panel
        if panel is None or not panel.winfo_exists():
            return False
        try:
            options = self.preferences()
            if (not 1 <= options['passes'] <= 10 or not 1 <= options['frames'] <= 10000
                    or options['jobs'] < 0 or not options['output'].strip()):
                raise ValueError(self.tr('invalid_limits'))
            save_preferences(options)
            covers = {'box_3d': self.cover_3d.get(), 'accounts': {
                provider: {field: variable.get().strip() for field, variable in fields.items()}
                for provider, fields in self.cover_accounts.items() if fields}}
            previous = {key: self.cover_settings[key] for key in ('box_3d', 'accounts')}
            if covers != previous:
                covers['credential_error'] = self.cover_settings.get('credential_error', False)
                save_cover_settings(covers)
        except KeyringError:
            messagebox.showerror(APP_NAME, self.tr('cover_unlock_failed'), parent=panel)
            return False
        except (ValueError, tk.TclError, OSError) as exc:
            messagebox.showerror(APP_NAME, str(exc), parent=panel)
            return False
        for hint in self.tooltips[self.option_tooltips_start:]:
            hint.hide()
        del self.tooltips[self.option_tooltips_start:]
        for sequence in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
            panel.unbind_all(sequence)
        for command in getattr(self, 'option_wheel_commands', ()):
            try:
                self.app.deletecommand(command)
            except tk.TclError:
                pass
        self.option_wheel_commands = []
        self.option_scrollers = []
        if getattr(self, 'disk_cancel', None) is not None:
            self.disk_cancel.set()      # a measurement still running stops
        self.disk_button = self.restart_button = None
        panel.grid_remove()
        panel.destroy()
        self.options_panel = None
        self.output_field = self.output_browse = None
        self.option_controls = []
        self.body.rowconfigure(1, weight=4, minsize=100)
        self.body.rowconfigure(7, weight=2, minsize=52)
        for widget in self.compiler_widgets:
            widget.grid()
        self.queue_actions.pack(side='left', padx=(12, 0), after=self.compiled_button)
        self.selection_changed()     # the queue's estimate follows the levels and numbers chosen
        try:
            self.options_button.state(['!selected'])
        except (AttributeError, tk.TclError):
            pass
        self.queue_background(self.body)
        return True

    def scrolled_page(self, parent, padding=18):
        """A frame inside parent that scrolls vertically once its content is
        taller than the room: a light scrollbar appears only then."""
        canvas = tk.Canvas(parent, bg=COLORS['background'], highlightthickness=0, borderwidth=0,
                           yscrollincrement=20)
        bar = ttk.Scrollbar(parent, orient='vertical', command=canvas.yview, style='Slim.Vertical.TScrollbar')
        canvas.configure(yscrollcommand=bar.set)
        canvas.pack(side='left', fill='both', expand=True)
        inner = ttk.Frame(canvas, padding=padding)
        item = canvas.create_window(0, 0, window=inner, anchor='nw')
        def fit(event=None):
            width, height = canvas.winfo_width(), inner.winfo_reqheight()
            canvas.itemconfigure(item, width=width)
            canvas.configure(scrollregion=(0, 0, width, height))
            if height <= canvas.winfo_height():
                if bar.winfo_ismapped():
                    bar.pack_forget()
                canvas.yview_moveto(0)
            elif not bar.winfo_ismapped():
                bar.pack(side='right', fill='y', padx=(0, 2), pady=2, before=canvas)
        canvas.bind('<Configure>', fit)
        inner.bind('<Configure>', fit)
        canvas._retro_scroll_bar = bar
        self.option_scrollers.append(canvas)
        return inner

    def options_wheel(self, event):
        """The wheel scrolls the options page under the pointer, wherever it
        is on that page (labels, fields, frames), when the page overflows."""
        try:
            widget = self.app.winfo_containing(event.x_root, event.y_root)
        except (KeyError, tk.TclError):
            return
        while widget is not None and widget not in self.option_scrollers:
            widget = getattr(widget, 'master', None)
        if widget is None or not widget._retro_scroll_bar.winfo_ismapped():
            return
        if getattr(event, 'num', None) in (4, 5):
            step = -1 if event.num == 4 else 1
        else:
            step = -1 if event.delta > 0 else 1
        widget.yview_scroll(step * 3, 'units')
