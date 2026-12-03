"""The main window: header, background, buttons, language, help, credits and legal notices."""
from __future__ import annotations

from pathlib import Path
import threading
import tkinter as tk
import webbrowser
from tkinter import font as tkfont, messagebox, ttk

from . import __version__, online
from .batch import system_output
from .paths import ASSETS, APP_NAME, save_preferences, save_game_language
from .i18n import STRINGS, tr
from .languages import LANGUAGES, LANGUAGE_NAMES, language_name
from .tooltips import Tooltip
from .ui_fonts import family, scaled
from .systems import get_profile
from .console_menu import field_characters, popdown_extra
from .branding import make_icon
from . import themes
from .themes import PALETTE as COLORS, apply_theme
from .rounded_skin import apply_rounded_theme
from .rounded_skin import skin_of
from .dialogs import center_dialog, fit_screen, screen_room, fit_size
from . import gui_icons   # registers the toolbar's and the queue's pictures in ICON_PATHS
from .gui_icons import GLYPHS, HERO_CONVERT, glyph_picture, hero_picture
from .gui_common import (EDGE, FAQ_FALLBACK_URL, HELP_URL, MULTIPLAYER_URL, PLATFORMS, PROFILES, SENDING_AVAILABLE, UPSTREAM_CREDITS,
                         UPSTREAM_CREDIT_NOTES, UPX_SOURCE_URL)
from .gui_drawing import (
    HATCH_SPACING, HEADER_HEIGHT, PIN_SIZE, PORTRAIT_SIZE, badges_width, draw_badges, draw_pin, draw_styled_text,
    BADGE_COLOR, header_theme, name_colours, _scaled_photo, _tint, _toolbar_styles,
)
from . import tk_later


# The help is a dark scene whatever the theme ('#141414', cards '#202020'): its text reads there (themes.scene_ink, from ink_on).
HELP_INK = themes.scene_ink('#141414', '#202020')

class WindowMixin:
    """The main window: header, background, buttons, language, help, credits and legal notices."""

    def fit_minimum_width(self):
        # French labels and a large ROM count must keep every action visible.
        app = self.app
        # Never wider or taller than the screen's room (dialogs.screen_room): a minimum the screen cannot hold pushed the
        # window's edge off it.
        room_width, room_height = screen_room(app)
        width = min(max(fit_screen(app, 1060, room_width), self.toolbar.winfo_reqwidth() + 72), room_width)
        app.minsize(width, fit_screen(app, 640, room_height))

    def layout_empty_state(self, event):
        # Keep the empty-list hint below the heading even on small screens.
        if event.height < 170:
            self.empty_art.pack_forget()
        elif not self.empty_art.winfo_manager():
            self.empty_art.pack(before=self.empty_state.winfo_children()[1])

    def layout_header(self, event=None):
        header_width = event.width if event is not None else self.header.winfo_width()
        self.queue_background(self.header)
        right = header_width - EDGE
        # The two selector rows keep the right end, each label above its
        # field; the player's account sits just left of them.
        field_height = self.system_field.winfo_reqheight()
        first = (HEADER_HEIGHT - 2 * field_height - 6) // 2
        for row, window in enumerate(self.header_windows):
            self.header.coords(window, right, first + row * (field_height + 6))
        divider = right - max(field.winfo_reqwidth() for field in self.header_fields) - 18
        self.header.coords(self.header_divider, divider, 14, divider, HEADER_HEIGHT - 14)
        self.header.coords(self.header_divider_tip, divider - 1, 14, divider + 2, 26)
        # Right to left: the two account buttons, the portrait, name and score.
        self.header.coords(self.player_window, divider - 16, HEADER_HEIGHT // 2)
        # A shop frame is wider than the portrait: its ring takes room on both sides.
        try:
            ring = max(0, (self.portrait.width() - PORTRAIT_SIZE) // 2) if self.portrait else 0
        except (AttributeError, tk.TclError):
            ring = 0
        account = divider - 16 - self.player_actions.winfo_reqwidth() - 12 - ring
        self.header.coords(self.portrait_item, account - PORTRAIT_SIZE / 2, HEADER_HEIGHT / 2)
        text = account - PORTRAIT_SIZE - 12 - ring
        # Name, title (when one is chosen) and score, centred as one block
        # (a styled name is measured on its plain item, drawn again after).
        self.header.itemconfigure(self.player_name, fill=self.header_ink['text'])
        lines = [item for item in (self.player_name, self.player_title, self.player_score)
                 if self.header.itemcget(item, 'text')]
        heights = {item: (lambda box: box[3] - box[1])(self.header.bbox(item) or (0, 0, 0, 0)) for item in lines}
        top = max(4, (HEADER_HEIGHT - sum(heights.values()) - 2 * max(0, len(lines) - 1)) // 2)
        for item in (self.player_name, self.player_title, self.player_score):
            self.header.coords(item, text, top)
            if item in heights:
                top += heights[item] + 2
        self.draw_player_extras()

    def draw_player_extras(self):
        """The equipped shop items around the account's text: the pseudonym in
        its name style and the pin beside the title (beside the name without
        a title). Nothing without a catalog or an equipped item."""
        header = self.header
        header.delete('player_extra')
        looks = getattr(self, 'looks', None) or {}
        name = header.itemcget(self.player_name, 'text')
        style = looks.get('name_style')
        header.itemconfigure(self.player_name, fill=self.header_ink['text'])
        target = self.player_title if header.itemcget(self.player_title, 'text') else self.player_name
        box = header.bbox(target)
        if name and name_colours(style, 1):
            # The plain item keeps its place (an empty fill hides it); the glyphs draw it.
            header.itemconfigure(self.player_name, fill='')
            x, y = header.coords(self.player_name)
            draw_styled_text(header, x, y, name, (self.ui_font, 10, 'bold'), style, anchor='ne',
                             tags=('player_extra',))
        # The badge shown (one; a first place's badge with its mark), left of the name.
        badges = looks.get('badges') or []
        name_box = header.bbox('player_extra') if name and name_colours(style, 1) else header.bbox(self.player_name)
        badge_left = None
        if badges and name and name_box:
            font = (self.ui_font, 7, 'bold')
            width = badges_width(header, badges[:1], font)
            badge_left = name_box[0] - 6 - width
            middle = (name_box[1] + name_box[3]) / 2
            draw_badges(header, badge_left, middle, badges[:1], font, tags=('player_extra', 'player_badge'),
                        top=online.top_badges((self.player or {}).get('profile')))
        pin = looks.get('pin')
        if pin and name and box:
            # Beside the title; beside the name without one, left of the badge.
            right = badge_left if badge_left is not None and target == self.player_name else box[0]
            draw_pin(header, right - 4 - PIN_SIZE, (box[1] + box[3]) // 2 - PIN_SIZE // 2, pin,
                     tags=('player_extra',))

    def draw_background(self, event):
        canvas = event.widget
        self.queue_background(canvas)

    def queue_background(self, canvas):
        pending = getattr(canvas, '_background_pending', None)
        if pending is not None:
            tk_later.cancel(canvas, pending)
        # Tk lays out the nested controls on its idle pass. A short delay also
        # coalesces resize events before we measure the text bounds.
        canvas._background_pending = tk_later.later(canvas, 20, lambda: self.paint_background(canvas))

    def protected_square_areas(self, canvas):
        """The header's text boxes, where a shop theme leaves no motif. Other canvases (the body) have none: their hatch is the same
        under every widget, so the old walk of every widget (its positions were only part of the cache key) is gone."""
        if canvas is not self.header:
            return ()
        padding = 10
        areas = []
        for label in (self.player_name, self.player_title, self.player_score, 'player_extra'):
            box = canvas.bbox(label)
            if box:
                areas.append((box[0]-padding, box[1]-padding,
                              box[2]+padding, box[3]+padding))
        return tuple(areas)

    def paint_background(self, canvas):
        canvas._background_pending = None
        if not canvas.winfo_exists():
            return
        width, height = canvas.winfo_width(), canvas.winfo_height()
        protected = self.protected_square_areas(canvas)
        theme = header_theme((getattr(self, 'looks', None) or {}).get('header_theme')) if canvas is self.header else None
        extent = (width, height, protected, theme)
        if extent == getattr(canvas, '_background_extent', None):
            return
        canvas._background_extent = extent
        canvas.delete('background_motif')
        if canvas is self.header:
            canvas.configure(bg=theme[1] if theme else COLORS['header'])
            self.apply_header_ink(theme[1] if theme else COLORS['header'])
            canvas.itemconfigure(self.header_divider_tip, fill=theme[3] if theme else COLORS['gold'])
            if theme:
                self.paint_header_theme(canvas, width, height, protected, *theme)
                return
        base = canvas.cget('bg')
        # Continuous, very quiet diagonal texture. The opaque table and terminal
        # keep their own flat surfaces, like the supplied identity board.
        hatch = _tint(base, '#bdbdbd', 0.035 if canvas is self.header else 0.012)
        first_offset = -((height + HATCH_SPACING - 1) // HATCH_SPACING) * HATCH_SPACING
        for offset in range(first_offset, width + HATCH_SPACING, HATCH_SPACING):
            canvas.create_line(offset, 0, offset + height, height,
                               fill=hatch, width=1,
                               tags=('background_motif', 'background_hatch'))
        canvas.tag_lower('background_motif')

    def apply_header_ink(self, band):
        """The header's own text (wordmark, tagline, the account's lines) in colours that read on `band`: a shop band is dark, so a
        light theme's dark text is replaced there by the default look's light one (themes.ink_on)."""
        ink = self.header_ink = themes.ink_on(band)
        header = self.header
        header.itemconfigure('wordmark_text', fill=ink['text'])
        header.itemconfigure('wordmark_hyphen', fill=ink['gold'])
        header.itemconfigure(self.brand_tagline, fill=ink['text'])
        header.itemconfigure(self.player_title, fill=ink['gold'])
        header.itemconfigure(self.player_score, fill=ink['muted'])
        # The pseudonym too (« Not signed in » before a sign-in), unless a name style hides the plain item behind its glyphs.
        if header.itemcget(self.player_name, 'fill'):
            header.itemconfigure(self.player_name, fill=ink['text'])

    @staticmethod
    def paint_header_theme(canvas, width, height, protected, kind, top, bottom, accent):
        """A shop header band: a vertical gradient and the theme's raster
        (neon grid, night stars, gold hatching), kept faint and away from the
        account's text so everything stays readable."""
        tags = ('background_motif', 'header_theme')
        for y in range(height):
            colour = _tint(top, bottom, y / max(1, height - 1))
            canvas.create_line(0, y, width, y, fill=colour, tags=tags)
        def clear(x, y):
            return not any(left <= x <= right and upper <= y <= lower for left, upper, right, lower in protected)
        if kind == 'neon':
            line = _tint(bottom, accent, 0.12)
            for x in range(0, width, 18):
                canvas.create_line(x, 0, x, height, fill=line, tags=tags)
            for y in range(6, height, 12):
                canvas.create_line(0, y, width, y, fill=line, tags=tags)
            canvas.create_line(0, height - 1, width, height - 1, fill=_tint(bottom, accent, 0.7), tags=tags)
        elif kind == 'night':
            import random
            stars = random.Random(7)
            for _ in range(max(1, width // 10)):
                x, y = stars.randrange(width), stars.randrange(height)
                if clear(x, y):
                    size = 2 if stars.random() < 0.15 else 1
                    canvas.create_rectangle(x, y, x + size, y + size, outline='', tags=tags,
                                            fill=_tint(top, accent if stars.random() < 0.5 else '#ffffff',
                                                       stars.uniform(0.3, 0.75)))
        else:
            hatch = _tint(bottom, accent, 0.08)
            first = -((height + HATCH_SPACING - 1) // HATCH_SPACING) * HATCH_SPACING
            for offset in range(first, width + HATCH_SPACING, HATCH_SPACING * 2):
                canvas.create_line(offset, 0, offset + height, height, fill=hatch, tags=tags)
            canvas.create_line(0, height - 1, width, height - 1, fill=_tint(bottom, accent, 0.6), tags=tags)
        canvas.tag_lower('background_motif')

    def hint(self, widget, key, name=None):
        """The hover hint `key` of `widget`; with a `name` (a key too) the hint starts with it, for buttons that show
        only their picture. Either may be a function returning the key, for a button whose meaning changes."""
        def text():
            shown = self.tr(key() if callable(key) else key)
            if name is None:
                return shown
            return self.tr(name() if callable(name) else name).rstrip('…') + '\n' + shown
        self.tooltips.append(Tooltip(widget, text))

    def set_status(self, key, **values):
        self.status_key, self.status_values = key, values
        self.render_status()

    def size_header_fields(self):
        """Console and language fields: wide enough for the longest menu label (the same width for both),
        and a drop-down list as wide as its longest entry (a ttk list is only as wide as its field)."""
        font = tkfont.Font(root=self.app, font=self.system_field.cget('font'))
        labels = (*self.system_choices(), *LANGUAGE_NAMES)
        width = field_characters(font, labels)
        for field in self.header_fields:
            field.configure(width=width, postcommand=lambda field=field: self.size_popdown(field))

    def size_popdown(self, field):
        font = tkfont.Font(root=self.app, font=field.cget('font'))
        extra = popdown_extra(font, field.cget('values'), field.winfo_width())
        # The list opens under the field and grows to its left (the field sits at the window's right edge).
        self.style.configure('Header.TCombobox', postoffset=(-extra, 0, extra, 0))

    def refresh_language(self):
        previous_font = self.ui_font
        self.ui_font = family(self.language)
        if self.ui_font != previous_font:
            self.style = apply_rounded_theme(self.app, self.ui_font)
            _toolbar_styles(self.style)
        self.language_name.set(language_name(self.language))
        self.system_field.configure(values=self.system_choices())
        self.system_name.set(self.system_display())
        self.version_label.configure(text=f'v{__version__} · {PLATFORMS[self.platform_id]}')
        self.header.itemconfigure(self.brand_tagline, text=self.tr('brand_tagline'))
        self.board_button.configure(text=self.tr('leaderboard'))
        self.render_player()
        reverse = {tr(key, code): key for key in STRINGS for code in LANGUAGES if '{' not in STRINGS[key][0]}
        def update(widget):
            if not widget.winfo_exists(): return
            if self.ui_font != previous_font:
                try:
                    spec = self.app.tk.splitlist(widget.cget('font'))
                    if spec and spec[0] == previous_font:
                        widget.configure(font=(self.ui_font, *spec[1:]))
                except tk.TclError: pass
                if isinstance(widget, tk.Canvas):
                    for item in widget.find_all():
                        if widget.type(item) == 'text':
                            spec = self.app.tk.splitlist(widget.itemcget(item, 'font'))
                            if spec and spec[0] == previous_font:
                                widget.itemconfigure(item, font=(self.ui_font, *spec[1:]))
            try:
                caption = widget.cget('text')
                if caption in reverse: widget.configure(text=self.tr(reverse[caption]))
            except tk.TclError: pass
            if isinstance(widget, ttk.Treeview):
                for column in widget['columns']:
                    caption = widget.heading(column, 'text')
                    if caption in reverse: widget.heading(column, text=self.tr(reverse[caption]))
            if isinstance(widget, ttk.Notebook):
                for page, key in getattr(widget, '_retro_tab_keys', {}).items():
                    widget.tab(page, text=self.tr(key))
            if isinstance(widget, ttk.Combobox) and getattr(widget, '_retro_value_keys', None):
                index = widget.current()
                widget.configure(values=[self.tr(key) for key in widget._retro_value_keys])
                if index >= 0:
                    widget.current(index)
            for child in widget.winfo_children(): update(child)
        update(self.app)
        # The buttons that show only a picture: their text (their name for the screen reader) follows the language by
        # its key, not through the reverse map above (a text another key shares, such as « Stop », could be taken for it).
        for widget, key in list(getattr(self, 'icon_names', {}).items()):
            try:
                widget.configure(text=self.tr(key))
            except tk.TclError:
                pass
        self.convert_face_update()          # Convert's word is drawn in its picture
        # After the fonts followed the language: the fields keep room for their longest entry.
        self.size_header_fields()
        self.layout_header()
        # Section titles whose English text another key shares ("Box art").
        for name, key in (('firmware_frame', 'options_firmware'), ('account_frame', 'options_account'),
                          ('covers_frame', 'options_boxart'), ('disk_frame', 'options_disk_space')):
            frame = getattr(self, name, None)
            try:
                if frame is not None and frame.winfo_exists():
                    frame.configure(text=self.tr(key))
            except tk.TclError:
                pass
        self.update_account_options()
        self.render_disk_space()
        self.render_option_actions()
        self.render_level_estimates()
        for panel in self.library_panels:
            if panel.winfo_exists(): panel.title(APP_NAME + ' - ' + self.tr('memory'))
        if self.credits_panel is not None and self.credits_panel.winfo_exists():
            self.credits_panel.title(APP_NAME + ' - ' + self.tr('credits'))
        for row, item in self.items.items():
            self.table.set(row, 'system', get_profile(item.system).name if item.system else self.tr('unknown_console'))
            self.table.set(row, 'video', self.video_display(item, self.results.get(row)))
            self.table.set(row, 'size', self.tr('size', value=item.size//1024) if item.size else '-')
            self.table.set(row, 'cover', self.tr('chosen' if item.cover else 'auto'))
            result = self.results.get(row, {})
            self.table.set(row, 'status', self.same_rom_text(row, result)
                if self.row_status[row] == 'duplicate' and result.get('duplicate_of')
                else self.tr(self.row_status[row]))
        self.label_queue_headings()      # the sorted column's caption keeps its arrow
        self.render_status()
        self.selection_changed()
        self.queue_background(self.header)
        self.queue_background(self.body)
        self.app.after_idle(self.layout_header)
        self.app.after_idle(self.fit_minimum_width)
        self.knowledge_button.configure(text=self.tr('knowledge') + ' \u25be')
        self.update_compiled_button()
        self.update_new_paths()
        if self.compiled_view is not None:
            self.compiled_view.localize()
            self.compiled_view.render()
        self.front_end_localize()

    def change_language(self, event=None):
        self.language = next((code for code, name in zip(LANGUAGES, LANGUAGE_NAMES)
                              if name == self.language_name.get()), 'en')
        for hint in self.tooltips: hint.hide()
        self.refresh_language()
        try:
            save_preferences(self.preferences())
            output = Path(self.output.get()).expanduser()
            for profile in PROFILES:
                folder = system_output(output, profile.id)
                if folder.is_dir():
                    save_game_language(folder, self.language)
        except (OSError, ValueError, tk.TclError) as exc:
            messagebox.showerror(APP_NAME, str(exc))

    def decorate_button(self, button, symbol, primary=False, accent=False, hero=False, feature=False):
        """The picture of `symbol` on `button`: dark on the gold primary buttons, gold on the accent ones (the toolbar's
        Multiplayer and Front-end) and on Convert, light on the others; a hero button (the main one of a row) has its own
        drawing. Since 3 December 2026 (Arthur: « l'orange nuit à la compréhension ») Add ROMs and Play game are drawn as the
        other buttons, a light picture on the dark face: gold is Convert's alone."""
        key = (symbol, 'hero') if hero else (symbol, 'feature') if feature else (symbol, 'accent') if accent else (symbol, primary)
        if key not in self.button_images:
            # Convert is gold line art on its dark face (Arthur's mock-up, 20 Nov 2026), the other heroes dark on the gold;
            # Help keeps the accent its « ? » always had (29 Nov 2026).
            colour = (COLORS['gold'] if accent or symbol in (HERO_CONVERT, 'help') else COLORS['gold_text'] if primary
                      else COLORS['text'])
            if feature:
                # Front-end and Multiplayer, in the middle of the bar (Arthur, 20 Nov 2026: « un peu plus grands »): their
                # gold picture at FEATURE_SIZE, two pixels thick, up to 125 % on a HiDPI screen.
                from .gui_icons import feature_picture
                self.button_images[key] = (feature_picture(self.app, symbol, COLORS['gold']),
                                           feature_picture(self.app, symbol, COLORS['disabled']))
            elif symbol == 'discord':
                # Discord's own white symbol (gui_icons.discord_picture), never redrawn and never greyed: the button stays
                # available. White on a dark button; on a light theme's button it takes the text colour. In the 24 px box
                # of the pictograms, as wide as their round shapes.
                from .gui_icons import DISCORD_WIDTH, GLYPH_BASE, discord_picture
                light = themes.contrast_ratio('#ffffff', COLORS['button']) < 3
                picture = (discord_picture(self.app, GLYPH_BASE, COLORS['text'] if light else None, DISCORD_WIDTH)
                           or glyph_picture(self.app, 'network', colour))
                self.button_images[key] = (picture, picture)
            elif hero:
                # Smooth pictures (gui_icons.hero_picture): dark on the gold; grey when greyed.
                self.button_images[key] = (hero_picture(self.app, symbol, colour),
                                           hero_picture(self.app, symbol, COLORS['disabled']))
            elif symbol in GLYPHS:
                # The pictograms of the toolbars: one smooth set, 24 px (gui_icons.GLYPHS), in the text colour; grey when greyed.
                self.button_images[key] = (glyph_picture(self.app, symbol, colour),
                                           glyph_picture(self.app, symbol, COLORS['disabled']))
            else:
                self.button_images[key] = (make_icon(self.app, symbol, colour),
                                           make_icon(self.app, symbol, COLORS['disabled']))
        normal, disabled = self.button_images[key]
        button.configure(image=(normal, 'disabled', disabled), compound='left')

    def button(self, parent, text, command, tip, primary=False):
        """A text button with its picture and its hover hint `tip` (a key of
        the strings: the hint follows the interface language)."""
        style = 'Primary.TButton' if primary else 'TButton'
        if str(parent).startswith(str(self.toolbar)):
            style = 'Toolbar.' + style
        button = ttk.Button(parent, text=text, command=command, style=style)
        symbol = {'choose_roms': 'folder', 'choose_directory': 'add_folder',
                  'remove_selected': 'remove', 'clear': 'clear', 'check_updates': 'download',
                  'show_options': 'options', 'show_credits': 'info', 'knowledge_menu': 'network',
                  'choose_cover': 'image', 'automatic_cover': 'auto'}.get(command.__name__)
        if symbol:
            self.decorate_button(button, symbol, primary)
        self.controls.append(button)
        self.hint(button, tip)
        return button

    def update_empty_state(self):
        if self.items:
            self.empty_state.place_forget()
        else:
            self.empty_state.place(relx=0.5, rely=0.5, y=18, anchor='center')

    def icon_button(self, parent, name, tip, command, symbol, *, managed=True, accent=False, primary=False,
                    hero=False):
        """A toolbar button showing only its picture; its hint starts with
        its name (the text stays set on the widget). Managed buttons follow
        set_controls like the others; an accent button has a gold picture
        and border, a primary one is gold with a dark picture. A hero one (the main button of a row: Convert / regenerate,
        Add ROMs, Play game of Compiled Games) has its own drawing; only Convert keeps a gold frame, the others are the plain
        dark button of the row with a light picture (Arthur, 3 December 2026)."""
        button = ttk.Button(parent, text=self.tr(name), command=command,
                            style='Convert.Toolbar.TButton' if hero and symbol == HERO_CONVERT else
                            'Feature.Toolbar.TButton' if accent else
                            'Toolbar.Primary.TButton' if primary else 'Toolbar.TButton')
        self.decorate_button(button, symbol, primary=primary, accent=accent, hero=hero)
        button.configure(compound='image')
        self.name_picture(button, name)
        if managed:
            self.controls.append(button)
        self.hint(button, tip, name)
        return button

    # --- the queue's counter (a pill on the detail row) ----------------------------------------------------------

    def queue_pill_create(self, parent):
        """The counter: a small rounded pill with a stack picture and « 4 in queue » (gui_conversion.update_queue_pill
        writes it from the running line and the front-end's box-art searches). Hidden while it has nothing to say."""
        self.queue_pill_text = ''
        # 14 px, smooth (gui_icons.PICTURES); kept: Tk drops an unheld picture
        self.queue_pill_icon = gui_icons.pixel_picture(self.app, 'queue_stack', COLORS['gold'])
        self.queue_pill_font = tkfont.Font(family=self.ui_font, size=9)
        self.queue_pill = tk.Canvas(parent, height=1, width=1, bg=COLORS['background'], highlightthickness=0,
                                    borderwidth=0)

    def place_queue_pill(self):
        """Where the counter stands, in one place so that it can move: right-aligned on the detail row (row 3 of the
        body), between Game memory (row 2) and Open folder (row 4), both on the right."""
        self.queue_pill.pack(in_=self.detail_row, side='right', anchor='n', padx=(12, 0))

    def show_queue_pill(self, text):
        """Draw the counter with `text`, or hide it for an empty text; nothing is redrawn when the text is the same."""
        pill = getattr(self, 'queue_pill', None)
        if pill is None or text == self.queue_pill_text:
            return
        self.queue_pill_text = text
        if not text:
            pill.pack_forget()
            return
        icon = self.queue_pill_icon.width()
        height = max(icon, self.queue_pill_font.metrics('linespace')) + 6
        width = 8 + icon + 5 + self.queue_pill_font.measure(text) + 10
        pill.configure(width=width, height=height)
        pill.delete('all')
        # A rounded pill: the usual smoothed polygon with doubled points (no picture file, the theme's colours).
        x1, y1, x2, y2, r = 0, 0, width - 1, height - 1, height / 2
        points = (x1 + r, y1, x1 + r, y1, x2 - r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y1 + r, x2, y2 - r,
                  x2, y2 - r, x2, y2, x2 - r, y2, x2 - r, y2, x1 + r, y2, x1 + r, y2, x1, y2, x1, y2 - r,
                  x1, y2 - r, x1, y1 + r, x1, y1 + r, x1, y1)
        pill.create_polygon(points, smooth=True, fill=COLORS['button'], outline=COLORS['subtle_border'])
        pill.create_image(8, height // 2, image=self.queue_pill_icon, anchor='w')
        pill.create_text(8 + icon + 5, height // 2, text=text, anchor='w', font=self.queue_pill_font,
                         fill=COLORS['text'])
        if not pill.winfo_manager():
            self.place_queue_pill()

    def convert_face_update(self):
        """Convert's picture with its word under it, in the interface language (gui_icons.convert_face): gold picture and light
        word, both greyed when the button is; its text stays the word, for the screen reader and the hint."""
        button = getattr(self, 'start_button', None)
        if button is None:
            return
        from PIL import ImageTk
        from .ui_fonts import font_file, toolbar_scale, ui_scale
        size = round(gui_icons.CONVERT_SIZE * toolbar_scale(self.app))
        pixels = round(9 * 96 / 72 * ui_scale(self.app))      # the toolbar's 9 pt
        word, path = self.tr('start_word'), font_file(self.language)
        pictures = tuple(ImageTk.PhotoImage(gui_icons.convert_face(word, icon, text, path, pixels, size), master=self.app)
                         for icon, text in ((COLORS['gold'], COLORS['text']), (COLORS['disabled'], COLORS['disabled'])))
        self.button_images[(HERO_CONVERT, 'hero')] = pictures
        try:
            button.configure(image=(pictures[0], 'disabled', pictures[1]), compound='image')
        except tk.TclError:
            pass

    def name_picture(self, widget, name):
        """Remember that `widget` shows only a picture and that its text is the string `name`, which refresh_language
        keeps in the interface language."""
        if not hasattr(self, 'icon_names'):
            self.icon_names = {}
        self.icon_names[widget] = name

    def badge_button(self, button, symbol, badge):
        """`button`'s picture of `symbol`, with the red dot at its corner while `badge` (the update button's and the
        new paths button's way of saying that something is new)."""
        compound = str(button.cget('compound'))
        if not badge:
            self.decorate_button(button, symbol)
        else:
            key = (symbol, 'badge')
            if key not in self.button_images:
                self.button_images[key] = (glyph_picture(self.app, symbol, COLORS['text'], badge=BADGE_COLOR),
                                           glyph_picture(self.app, symbol, COLORS['disabled'], badge=BADGE_COLOR))
            normal, disabled = self.button_images[key]
            button.configure(image=(normal, 'disabled', disabled))
        button.configure(compound=compound)

    def place_count_label(self):
        """The ROM count in the middle of the status line: the room its left and right texts leave, centred."""
        self.count_label.pack(side='left', expand=True)

    def show_credits(self):
        if self.credits_panel is not None and self.credits_panel.winfo_exists():
            self.credits_panel.lift()
            self.credits_panel.focus_set()
            return

        from .credits_demo import CreditsDemo
        self.credits_demo = CreditsDemo(self, UPSTREAM_CREDITS, UPSTREAM_CREDIT_NOTES)

    def show_legal_notices(self):
        """Show the complete bundled licenses without creating sidecar files."""
        parent = self.credits_panel if self.credits_panel and self.credits_panel.winfo_exists() else self.app
        resources = [ASSETS / 'LICENSE', ASSETS / 'THIRD_PARTY_NOTICES.md',
                     ASSETS / 'assets/credits/NOTICE.md']
        resources.extend(sorted((ASSETS / 'licenses').glob('*.md'), key=lambda path: path.name.lower()))
        resources = [path for path in resources if path.is_file()]
        panel = tk.Toplevel(parent)
        panel.title(APP_NAME + ' - ' + self.tr('credits_notices'))
        panel.configure(bg=COLORS['background'])
        center_dialog(panel, parent, 880, 630)
        panel.minsize(*fit_size(panel, 650, 420))
        panel.transient(parent)
        body = tk.Frame(panel, bg=COLORS['background'], padx=16, pady=16)
        body.pack(fill='both', expand=True)
        tk.Label(body, text=self.tr('credits_notices'), bg=COLORS['background'], fg=COLORS['text'],
                 font=(self.ui_font, 16, 'bold')).pack(anchor='w', pady=(0, 10))
        row = tk.Frame(body, bg=COLORS['background'])
        row.pack(fill='both', expand=True)
        listing = tk.Listbox(row, width=29, exportselection=False, bg=COLORS['panel'],
                             fg=COLORS['text'], selectbackground=COLORS['border'],
                             selectforeground='#ffffff', relief='flat',
                             highlightthickness=1, highlightbackground=COLORS['panel'], highlightcolor=COLORS['gold'],
                             font=(self.ui_font, 10))
        listing.pack(side='left', fill='y', padx=(0, 10))
        for path in resources:
            listing.insert('end', path.name)
        scrollbar = ttk.Scrollbar(row, orient='vertical')
        scrollbar.pack(side='right', fill='y')
        viewer = tk.Text(row, wrap='word', bg=COLORS['panel'], fg=COLORS['text'],
                         insertbackground=COLORS['text'], relief='flat', padx=10, pady=10,
                         font=('Consolas', 10), yscrollcommand=scrollbar.set)
        viewer.pack(side='left', fill='both', expand=True)
        scrollbar.configure(command=viewer.yview)

        def show_selected(_event=None):
            if not listing.curselection():
                return
            content = resources[listing.curselection()[0]].read_text(encoding='utf-8-sig')
            viewer.configure(state='normal')
            viewer.delete('1.0', 'end')
            viewer.insert('1.0', content)
            viewer.configure(state='disabled')
            viewer.yview_moveto(0)

        listing.bind('<<ListboxSelect>>', show_selected)
        if resources:
            listing.selection_set(0)
            show_selected()

        actions = tk.Frame(body, bg=COLORS['background'])
        actions.pack(fill='x', pady=(12, 0))

        ttk.Button(actions, text=self.tr('upx_source_link'),
                   command=lambda: webbrowser.open_new_tab(UPX_SOURCE_URL)).pack(side='left')

        def close():
            panel.grab_release()
            panel.destroy()
            if parent is self.credits_panel and parent.winfo_exists():
                parent.grab_set()

        ttk.Button(actions, text=self.tr('close'), command=close).pack(side='right')
        panel.protocol('WM_DELETE_WINDOW', close)
        panel.bind('<Escape>', lambda _event: close())
        panel.grab_set()
        panel.focus_set()

    def raise_existing(self, name):
        """One help page and one leaderboard at a time: a second click brings
        the open window to the front instead of opening another."""
        window = getattr(self, name, None)
        try:
            if window is not None and window.winfo_exists():
                window.deiconify()
                window.lift()
                window.focus_force()
                return True
        except tk.TclError:
            pass
        setattr(self, name, None)
        return False

    def open_faq(self):
        """The FAQ in the web browser: the site's page in the interface language when it answers (a quick look, off the window's
        thread), else docs/FAQ.md on GitHub."""
        address = online.site_page('faq', self.language)
        def check():
            target = FAQ_FALLBACK_URL
            if address:
                try:
                    import urllib.request
                    request = urllib.request.Request(address, method='HEAD', headers={'User-Agent': 'Retro-Recomp'})
                    with urllib.request.urlopen(request, timeout=4) as answer:
                        if answer.status == 200:
                            target = address
                except Exception:
                    pass
            try:
                self.app.after(0, lambda: webbrowser.open_new_tab(target))
            except Exception:
                pass
        threading.Thread(target=check, daemon=True).start()

    def help_multiplayer(self, parent, card, tile, background):
        """Help's Multiplayer card (Arthur, 20 Nov 2026): the same game in the same version, the three ways to meet (the local
        network, the Internet, a VPN between friends), the controller modes under the Multiplayer window's own names, and its
        guide. Returned unpacked: show_help reveals it after the keys."""
        section = tk.Frame(parent, bg=card, highlightthickness=1, highlightbackground=tile, padx=12, pady=10)
        tk.Label(section, text=self.tr('help_mp_title'), bg=card, fg=HELP_INK['gold'],
                 font=(self.ui_font, 9, 'bold')).pack(anchor='w')
        tk.Label(section, text=self.tr('help_mp_intro'), bg=card, fg=HELP_INK['text'], font=(self.ui_font, 9),
                 wraplength=560, justify='left').pack(anchor='w', pady=(3, 6))
        for key in ('help_mp_local', 'help_mp_internet', 'help_mp_vpn'):
            way = tk.Frame(section, bg=card)
            way.pack(fill='x', pady=(2, 3))
            tk.Frame(way, bg=HELP_INK['gold'], width=3).pack(side='left', fill='y', padx=(0, 9))
            text = tk.Frame(way, bg=card)
            text.pack(side='left', fill='x')
            tk.Label(text, text=self.tr(key), bg=card, fg=HELP_INK['text'], font=(self.ui_font, 9, 'bold')).pack(anchor='w')
            tk.Label(text, text=self.tr(key + '_text'), bg=card, fg=HELP_INK['muted'], font=(self.ui_font, 8),
                     wraplength=540, justify='left').pack(anchor='w')
        tk.Label(section, text=self.tr('help_mp_controls'), bg=card, fg=HELP_INK['text'],
                 font=(self.ui_font, 9, 'bold')).pack(anchor='w', pady=(6, 3))
        modes = tk.Frame(section, bg=card)
        modes.pack(fill='x')
        # three modes on every machine; on the handhelds one controller per player is their link cable (Arthur, 20 Nov 2026)
        for index, (mode, note) in enumerate((('mp_sharing_per_player', 'help_mp_link_note'), ('mp_sharing_everyone', ''),
                                              ('mp_sharing_turns', 'help_mp_turns_note'))):
            cell = tk.Frame(modes, bg=card)
            cell.grid(row=index // 2, column=index % 2, sticky='nw', padx=(0, 14), pady=(0, 4))
            tk.Label(cell, text=self.tr(mode), bg=background, fg=HELP_INK['gold'], font=(self.ui_font, 8, 'bold'),
                     padx=6, pady=1, highlightthickness=1, highlightbackground=tile).pack(anchor='w')
            if note:
                tk.Label(cell, text=self.tr(note), bg=card, fg=HELP_INK['muted'], font=(self.ui_font, 8),
                         wraplength=260, justify='left').pack(anchor='w', pady=(2, 0))
        ttk.Button(section, text=self.tr('help_mp_guide'),
                   command=lambda: webbrowser.open_new_tab(MULTIPLAYER_URL)).pack(anchor='w', pady=(6, 0))
        return section

    def show_help(self):
        """How Retro-Recomp works, in five steps and the keys every game
        shares, then how to play together; the full guides are one click away."""
        if self.raise_existing('help_window'):
            return
        # The credits page's look: its dark scene behind, '#202020' cards, the same gold.
        background, card, edge, tile = '#141414', '#202020', '#33302a', '#584b2a'
        window = tk.Toplevel(self.app)
        self.help_window = window
        window.withdraw()
        window.title(f"{APP_NAME} — {self.tr('help_title')}")
        window.configure(bg=background)
        window.transient(self.app)
        # The page scrolls when the screen is shorter than it (small laptops).
        frame = tk.Frame(window, bg=background, highlightthickness=1, highlightbackground=HELP_INK['gold'])
        frame.pack(fill='both', expand=True)
        scroller = tk.Canvas(frame, bg=background, highlightthickness=0, borderwidth=0)
        bar = ttk.Scrollbar(frame, orient='vertical', command=scroller.yview)
        scroller.configure(yscrollcommand=bar.set)
        scroller.pack(side='left', fill='both', expand=True)
        body = tk.Frame(scroller, bg=background, padx=24, pady=12)
        scroller.create_window(0, 0, window=body, anchor='nw')
        body.bind('<Configure>', lambda event: scroller.configure(scrollregion=scroller.bbox('all')))
        def wheel(event):
            if bar.winfo_ismapped():
                scroller.yview_scroll(-1 if event.delta > 0 else 1, 'units')
        window.bind('<MouseWheel>', wheel)
        window.pictures = []
        # The wordmark, drawn live as the main window's header draws it (no badge), in the ink that reads on this dark scene.
        ink = HELP_INK
        cell = 3
        mark = tk.Canvas(body, width=70 * cell, height=8 * cell + 1, bg=background, highlightthickness=0, borderwidth=0)
        for box, colour in themes.wordmark_rectangles(0, 0, cell):
            mark.create_rectangle(*box, fill=ink['gold'] if colour == COLORS['gold'] else ink['text'], outline='')
        mark.pack(anchor='w')
        tk.Label(body, text=self.tr('help_title').upper(), bg=background, fg=HELP_INK['gold'],
                 font=(self.ui_font, 13, 'bold')).pack(anchor='w', pady=(6, 2))
        tk.Label(body, text=self.tr('help_intro'), bg=background, fg=HELP_INK['text'], font=(self.ui_font, 10),
                 wraplength=600, justify='left').pack(anchor='w', pady=(0, 12))
        steps = tk.Frame(body, bg=background)
        steps.pack(fill='x')
        style = ttk.Style(window)
        # The thumb keeps the shared scrollbar colours (Vertical.TScrollbar): a darker one hardly showed on this scene.
        style.configure('Help.Vertical.TScrollbar', troughcolor=background, bordercolor=background, arrowcolor=HELP_INK['gold'])
        bar.configure(style='Help.Vertical.TScrollbar')
        if skin_of(bar):
            skin_of(bar).restyle(bar)     # a style set after the widget was built is skinned here
        # Each step shows the toolbar's own button it names, its picture in that button's colour on the dark face (Arthur,
        # 3 December 2026: « que ça corresponde aux icônes qu'on a »): Add ROMs, Convert (gold), Play game and the Front-end
        # (gold, the other way to play), New paths, Knowledge. Gold marks the same buttons as on the toolbar.
        steps_buttons = (('add_roms',), (HERO_CONVERT,), (gui_icons.HERO_PLAY, 'front_end'), ('new_paths',), ('network',))
        gold_buttons = {HERO_CONVERT, 'front_end'}
        face, rim = '#262626', '#4a4a4a'
        def button_picture(symbol, colour):
            from PIL import ImageTk
            if symbol in gui_icons.HERO_DRAWERS or symbol in GLYPHS:
                return ImageTk.PhotoImage(gui_icons.draw_picture(symbol, colour, 24), master=window)
            from .gui_drawing import hero_icon
            return hero_icon(window, symbol, colour)
        # Each step: its number and the buttons it names on the left, in one column (step 3's Play over the Front-end), its title
        # and text on the right, close to them (Arthur, 3 December 2026).
        rows = []
        for index, symbols in enumerate(steps_buttons, 1):
            row = tk.Frame(steps, bg=card, padx=10, pady=8, highlightthickness=1, highlightbackground=edge)
            badge = tk.Canvas(row, width=56, height=4 + 42 * len(symbols), bg=card, highlightthickness=0)
            badge.pack(side='left', anchor='n')
            badge.create_text(6, 9, text=str(index), fill=HELP_INK['gold'], font=(self.ui_font, 9, 'bold'))
            top = 2
            for symbol in symbols:
                gold = symbol in gold_buttons
                badge.create_rectangle(17, top, 53, top + 36, fill=face, outline=HELP_INK['gold'] if gold else rim,
                                       width=2 if gold else 1)
                picture = button_picture(symbol, HELP_INK['gold'] if gold else HELP_INK['text'])
                window.pictures.append(picture)
                badge.create_image(35, top + 18, image=picture)
                top += 42
            text = tk.Frame(row, bg=card)
            text.pack(side='left', fill='x', padx=(8, 0))
            tk.Label(text, text=self.tr(f'help_step{index}'), bg=card, fg=HELP_INK['text'],
                     font=(self.ui_font, 10, 'bold')).pack(anchor='w', pady=(2, 0))
            tk.Label(text, text=self.tr(f'help_step{index}_text'), bg=card, fg=HELP_INK['muted'],
                     font=(self.ui_font, 9), wraplength=560, justify='left').pack(anchor='w')
            rows.append(row)
        keys = tk.Frame(body, bg=card, highlightthickness=1, highlightbackground=tile, padx=12, pady=10)
        tk.Label(keys, text=self.tr('help_keys'), bg=card, fg=HELP_INK['gold'],
                 font=(self.ui_font, 9, 'bold')).grid(row=0, column=0, columnspan=8, sticky='w', pady=(0, 6))
        # The keys every game shares, checked against the host kit (3 December 2026): F2 and the pad's Home (Guide) button open
        # the same menu (game_options.h, the Options combination); Ctrl+Alt+K hands the keyboard to a computer (rrhk_computer.inc:
        # ZX Spectrum, CPC, MSX, Amiga, Atari ST, X68000). The key caps are not translated, as on the keyboard.
        for column, (caps, label) in enumerate(((('F1',), 'help_key_help'), (('F2',), 'help_key_menu'), (('Home',), 'help_key_pad'),
                                                (('F3',), 'help_key_filters'), (('F4',), 'help_key_fullscreen'),
                                                (('F8 F9',), 'help_key_states'), (('F12',), 'help_key_learning'),
                                                (('Ctrl+Alt+K',), 'help_key_keyboard'))):
            cell = tk.Frame(keys, bg=card)
            cell.grid(row=1, column=column, sticky='n', padx=(0, 0 if column == 7 else 16))   # one even gap, each key centred over its word
            line = tk.Frame(cell, bg=card)
            line.pack()
            for number, cap in enumerate(caps):
                tk.Label(line, text=cap, bg=background, fg=HELP_INK['gold'], font=(self.ui_font, 8, 'bold'),
                         padx=6, pady=1, highlightthickness=1, highlightbackground=tile).pack(side='left', padx=(4 if number else 0, 0))
            tk.Label(cell, text=self.tr(label), bg=card, fg=HELP_INK['text'],
                     font=(self.ui_font, 8)).pack(pady=(3, 0))
        tk.Label(keys, text=self.tr('help_keys_note'), bg=card, fg=HELP_INK['muted'], font=(self.ui_font, 8),
                 wraplength=600, justify='left').grid(row=2, column=0, columnspan=8, sticky='w', pady=(8, 0))
        players = self.help_multiplayer(body, card, tile, background)
        foot = tk.Frame(body, bg=background)
        tk.Label(foot, text=self.tr('help_private'), bg=background, fg=HELP_INK['muted'],
                 font=(self.ui_font, 8)).pack(side='left')
        ttk.Button(foot, text=self.tr('close'), command=window.destroy).pack(side='right')
        ttk.Button(foot, text=self.tr('help_guides'), command=lambda: webbrowser.open_new_tab(HELP_URL)).pack(
            side='right', padx=(0, 8))
        # The last line: the site's FAQ in the player's language (online.site_page), else docs/FAQ.md (Arthur, 3 December 2026).
        faq = tk.Label(body, text=self.tr('help_faq'), bg=background, fg=HELP_INK['gold'], cursor='hand2',
                       font=(self.ui_font, 9, 'underline'))
        faq.bind('<Button-1>', lambda event: self.open_faq())
        # A free-text report to the maintainer (needs the shared base's account).
        if SENDING_AVAILABLE:
            ttk.Button(foot, text=self.tr('report_title'), command=lambda: self.report_problem('manual')).pack(
                side='right', padx=(0, 8))
        window.bind('<Escape>', lambda event: window.destroy())
        # The steps arrive one after the other, then the keys and the buttons.
        def reveal(index=0):
            if not window.winfo_exists():return
            if index < len(rows):
                rows[index].pack(fill='x', pady=(0, 6))
                tk_later.later(window, 110, reveal, index + 1)
            else:
                keys.pack(fill='x', pady=(12, 0))
                players.pack(fill='x', pady=(10, 0))
                foot.pack(fill='x', pady=(14, 0))
                faq.pack(anchor='w', pady=(10, 0))
        for row in rows:
            row.pack(fill='x', pady=(0, 6))
        keys.pack(fill='x', pady=(12, 0))
        players.pack(fill='x', pady=(10, 0))
        foot.pack(fill='x', pady=(14, 0))
        faq.pack(anchor='w', pady=(10, 0))
        window.update_idletasks()
        width, height = body.winfo_reqwidth() + 2, body.winfo_reqheight() + 2
        for widget in (*rows, keys, players, foot, faq):
            widget.pack_forget()
        room_width, room_height = screen_room(self.app)
        if height > room_height:
            bar.pack(side='right', fill='y')
            width += bar.winfo_reqwidth()
        scroller.configure(width=body.winfo_reqwidth(), height=min(height, room_height))
        center_dialog(window, self.app, width, height, measured=True)
        window.minsize(min(width, scaled(window, 420)), min(height, scaled(window, 320)))
        window.deiconify()
        reveal()
