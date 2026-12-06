"""The Retro-Recomp window: the Application class assembled from its mixins, the single-instance
check, the start-up picture and the entry point (launch).

The code of the window lives in the gui_*.py modules, one responsibility each (docs/ARCHITECTURE.md).
Every name the module had before the split is still importable from here."""
from __future__ import annotations

import functools
import collections
import os
import queue
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk

from . import __version__, core_budget, online, tk_later
from .batch import BatchItem
from .packing import compression_from_preferences
from .paths import (
    ROOT, ASSETS, APP_NAME, load_preferences, save_preferences, preferred_games_root, selected_bios_path,
    feedback_search_paths, console_options,
)
from .i18n import tr, extended_default, game_boy_validation_default
from .languages import LANGUAGE_NAMES, language_code, language_name
from .tooltips import Tooltip
from .ui_fonts import load_fonts, family, scaled
from .dialogs import fit_screen, place_window, screen_room, watch_windows, work_area
from .windows import set_converter_identity
from .artwork import ICON_SIZES
from .systems import discover_roms
from .branding import make_icon, ICON_PATHS
from . import themes
from .themes import PALETTE as COLORS, apply_theme, wordmark_rectangles
from .rounded_skin import apply_rounded_theme, rounded_default
# The helpers and constants of gui_common and gui_drawing, re-exported under their old names.
from .gui_common import (
    mono_family,
    PROFILES, LOCAL_PLATFORM, PLATFORMS, HELP_URL, UPX_SOURCE_URL, update_error_text, UPSTREAM_CREDITS,
    typed_pseudonym, SENDING_AVAILABLE, SEND_EVERY, UPDATE_CHECK_EVERY, base_is_newer, CLOSING_SEND, BUSY_SEND_RETRY,
    INTERFACE_PREFERENCES, EDGE, STATUS_MARK,
)
from . import gui_icons
from .gui_icons import HERO_CONVERT
from .gui_drawing import (
    HATCH_SPACING, HEADER_SCALE, HEADER_HEIGHT, PORTRAIT_SIZE, NUMBER_MARKS, compact_number, _scaled_photo,
    _portrait_photo, frame_side, _framed, _portrait_picture, _tint, _colour, NAME_GOLD, NAME_AMBER, NAME_LIGHT,
    SPARKLE_PERIOD, SPARKLE_FRAME, name_colours, _glyphs, _font, elide, draw_styled_text, sparkle_frame,
    start_sparkle, PIN, PIN_CELL, PIN_SIZE, PIN_COLOURS, draw_pin, _rounded, BADGE_HEIGHT, badges_width,
    _badge_label, draw_badges, HEADER_THEMES, header_theme, TROPHY, BADGE_COLOR, CARTRIDGE, CLOUD,
    _FOLDER_PLUS, _toolbar_styles,
)
from .gui_window import WindowMixin
from .gui_queue import QueueMixin
from .gui_titles import TitlesMixin
from .gui_conversion import ConversionMixin
from .gui_collection import CollectionMixin
from .gui_updates import UpdatesMixin
from .gui_options import OptionsMixin, FIRMWARE_ROWS
from .gui_firmware import FirmwareSearchMixin
from .gui_sharing import SharingMixin
from .gui_reports import ReportsMixin
from .gui_account import AccountMixin
from .gui_leaderboard import LeaderboardMixin
from .gui_covers import MissingCoversMixin
from .gui_estimates import EstimatesMixin
from .gui_welcome import WelcomeMixin
from .gui_front_end import FrontEndMixin
from .gui_multiplayer import MultiplayerMixin
from .gui_object_store import ObjectStoreMixin


# The .ico read once per process (Application.__init__): Tk keeps every icon it reads from a file.
ICO_GIVEN: list = []


def warm_modules():
    """Import, in a worker, the modules the window loads on first use (the collection and its multiplayer check)."""
    import importlib
    for name in ('retrorecomp.compiled_games_view', 'retrorecomp.game_card_view'):
        try:
            importlib.import_module(name)
        except Exception:          # the first use imports it again, on Tk's thread, and says what went wrong
            pass


class Application(WindowMixin, QueueMixin, ConversionMixin, CollectionMixin, UpdatesMixin, OptionsMixin,
                 SharingMixin, ReportsMixin, AccountMixin, LeaderboardMixin, FirmwareSearchMixin, MissingCoversMixin,
                 EstimatesMixin, WelcomeMixin, FrontEndMixin, MultiplayerMixin, ObjectStoreMixin, TitlesMixin):
    """The window. Its methods live in the mixins above, one responsibility each; no name is
    defined twice, so the order of the bases decides nothing."""
    def __init__(self, app: tk.Tk):
        self.app = app
        self.items: dict[str, BatchItem] = {}
        self.results: dict[str, dict] = {}
        self.busy = False
        self.close_when_idle = False
        self.restart_after_close = False     # Options › « Save and restart Retro-Recomp » (gui_options.save_and_restart)
        self.closing_checked = self.closing_after_recompile = self.closing_send = False
        # A batch of the queue or a reconversion of Compiled Games is running
        # (`busy` also covers imports, exports, manual sends and ROM searches).
        self.converting = False
        self.collection_refreshing, self.collection_refreshed_at = False, 0.0
        self.updating = False
        self.cancel = threading.Event()
        self.stop_update = threading.Event()  # closing was confirmed during an update: its worker stops at its next step
        self.closing_update = None            # then, until when the window waits for that worker
        self.closing_timer = None
        self.stop_now = threading.Event()   # "Stop now" was chosen (not "wait for the running games")
        self.messages = queue.Queue()
        self.controls = []
        self.active_rows = []
        self.running_jobs: set[int] = set()
        self.completed_jobs = 0
        self.row_status, self.tooltips, self.library_panels = {}, [], []
        # Everything the log showed this session, for problem reports.
        self.session_log = collections.deque(maxlen=20000)
        self.reporting = False
        self.credits_panel = None
        self.options_panel = None
        self.output_field = None
        self.output_browse = None
        self.recovered_batch = None
        from .compiled_games import Inventory
        self.compiled_inventory = Inventory()
        self.compiled_view = None
        self.collection_visible = False
        self.front_end_visible = self.front_end_fullscreen = False
        self.front_end_view = None
        self.library_view = None
        self.status_key, self.status_values = 'ready', {}
        # Conversion time estimates (gui_estimates.py): what a first use still needs (None until looked at), the batch clock.
        self.first_use_state, self.batch_started, self.batch_estimate, self.job_started = None, None, None, {}
        preferences = load_preferences()
        self.language = language_code(preferences.get('language'))
        self.multiplayer_auto_ready = preferences.get('multiplayer_auto_ready') is True
        friends = preferences.get('nearby_friends')
        self.nearby_friends = tuple(str(item) for item in friends[:16]) if isinstance(friends, list) else ()
        app.title(APP_NAME)
        # Sizes are written for 96 dpi and follow the screen's scaling (1.0 on Windows), never beyond the room of the screen it opens
        # on (the work area, taskbar excluded): centred there, title bar and bottom on the screen (dialogs.place_window). Every window
        # is checked again once shown (watch_windows).
        room_width, room_height = screen_room(app)
        place_window(app, fit_screen(app, 1120, room_width), fit_screen(app, 940, room_height))
        app.minsize(fit_screen(app, 1060, room_width), fit_screen(app, 640, room_height))
        watch_windows(app)
        load_fonts()
        self.ui_font = family(self.language)
        # Rounded corners (Options, read at start: the skin is made once per window): off draws the theme's plain rectangles.
        self.rounded_at_start = preferences.get('rounded_corners', rounded_default()) is not False
        self.rounded_corners = tk.BooleanVar(value=self.rounded_at_start)
        # The colour theme (Options): themes.py applied it when the interface modules were imported, so what is saved now only
        # shows at the next start; the variable holds the preset's name.
        self.theme = tk.StringVar(value=themes.current)
        self.style = apply_rounded_theme(app, self.ui_font, rounded=self.rounded_at_start)
        _toolbar_styles(self.style)
        self.button_images = {}
        self.status = tk.StringVar(value=self.tr('ready'))
        self.count = tk.StringVar(value='0 ROM')
        self.detail = tk.StringVar(value=self.tr('shared'))
        chosen_output, custom_output = preferred_games_root(preferences)
        self.output = tk.StringVar(value=str(chosen_output))
        self.custom_output = tk.BooleanVar(value=custom_output)
        self.custom_output_path = chosen_output if custom_output else None
        self.system_mode = preferences.get('system_mode', 'auto')
        if self.system_mode not in ('auto', *(profile.id for profile in PROFILES)):
            self.system_mode = 'auto'
        self.platform_id = preferences.get('platform', LOCAL_PLATFORM)
        if self.platform_id not in PLATFORMS:
            self.platform_id = LOCAL_PLATFORM
        self.extended = tk.BooleanVar(value=extended_default(preferences))
        self.gb_deep_validation = tk.BooleanVar(value=game_boy_validation_default(preferences))
        # One discovery scan level per console, with optional pass and frame
        # overrides. The Mega Drive / NES switches of releases before 1.6.0 are not read any more.
        from .scan_levels import CONSOLES as SCAN_CONSOLES, normalize as normalize_scan
        saved_scan = normalize_scan(preferences.get('console_scan'))
        self.scan_level = {console: tk.StringVar(value=saved_scan.get(console, {}).get('level', 'standard'))
                           for console in SCAN_CONSOLES}
        self.scan_passes = {console: tk.StringVar(value=str(saved_scan.get(console, {}).get('passes') or ''))
                            for console in SCAN_CONSOLES}
        self.scan_frames = {console: tk.StringVar(value=str(saved_scan.get(console, {}).get('frames') or ''))
                            for console in SCAN_CONSOLES}
        self.passes = tk.IntVar(value=preferences.get('passes', 3) if isinstance(preferences.get('passes', 3), int) else 3)
        self.frames = tk.IntVar(value=preferences.get('frames', 3600) if isinstance(preferences.get('frames', 3600), int) else 3600)
        # Games converted at once: 0 is automatic (core_budget); a saved number stays, within what this PC may run.
        saved_jobs = preferences.get('jobs', 0)
        self.jobs = tk.IntVar(value=min(saved_jobs, core_budget.max_conversions())
                              if isinstance(saved_jobs, int) and saved_jobs >= 0 else 0)
        # Games converted at once per console; empty follows the shared value above.
        from .queue_state import normalize_console_jobs
        saved_console_jobs = normalize_console_jobs(preferences.get('console_jobs'))
        self.scan_jobs = {console: tk.StringVar(value=str(saved_console_jobs.get(console) or ''))
                          for console in SCAN_CONSOLES}
        self.use_cover = tk.BooleanVar(value=bool(preferences.get('use_cover', True)))
        self.overwrite = tk.BooleanVar(value=bool(preferences.get('overwrite', True)))
        self.force = tk.BooleanVar(value=False)
        # What each profile declares as an option (OptionKey): one variable per option, under the option's own
        # name (self.ng_bios, self.x68_ipl, self.x68_ram...). A file the player supplies is shown as saved, or
        # resolved against the export folder where FIRMWARE_ROWS says so (the Neo Geo BIOS); a firmware the
        # window can check has a status line (self.ng_bios_status).
        for _, key in console_options('path', 'choice', 'flag'):
            if key.kind == 'path':
                if FIRMWARE_ROWS.get(key.name, {}).get('resolve'):
                    saved = selected_bios_path(preferences.get(key.name))
                    variable = tk.StringVar(value=str(saved) if saved else '')
                else:
                    variable = tk.StringVar(value=preferences.get(key.name, ''))
            elif key.kind == 'choice':
                variable = (tk.IntVar if isinstance(key.default, int) else tk.StringVar)(
                    value=preferences.get(key.name, key.default))
            elif key.label and not hasattr(self, key.name):
                variable = tk.BooleanVar(value=bool(preferences.get(key.name, key.default)))
            else:
                continue
            setattr(self, key.name, variable)
        for _, key in console_options('path'):
            if FIRMWARE_ROWS.get(key.name, {}).get('check'):
                setattr(self, key.name + '_status', tk.StringVar(value=self.tr(
                    key.name + ('_not_checked' if getattr(self, key.name).get() else '_missing'))))
        feedback_folders = feedback_search_paths(preferences)
        self.feedback_paths = {profile.id: tk.StringVar(value=str(feedback_folders.get(profile.id, ''))) for profile in PROFILES}
        from .rom_sources import rom_folders
        rom_roots = rom_folders(preferences)
        self.rom_paths = {p.id:tk.StringVar(value=str(rom_roots.get(p.id,''))) for p in PROFILES}
        self.option_actions = {}        # the button of an option of kind 'action': its state, its controls
        self.option_action_rows = {}
        self.feedback_importing = set()
        self.feedback_import_buttons = {}
        self.feedback_status = {profile.id: tk.StringVar() for profile in PROFILES}
        self.icon_tags = tk.BooleanVar(value=bool(preferences.get('icon_tags', True)))
        self.online = tk.BooleanVar(value=bool(preferences.get('online_cover', True)))
        # Ask for a cover when a conversion finds none (gui_covers): on until the player turns it off (Options,
        # or « Don't ask again » in the window itself).
        self.ask_missing_cover = tk.BooleanVar(value=preferences.get('ask_missing_cover', True) is not False)
        # Conversions yield the processor to the player's other programs (run_priority.py): off unless turned on.
        self.low_priority = tk.BooleanVar(value=preferences.get('low_priority_conversions') is True)
        # Signed in to the shared base: its paths before each batch, and this
        # player's new discoveries sent after it (both on unless turned off).
        self.use_shared_base = tk.BooleanVar(value=preferences.get('use_shared_base', True) is not False)
        self.send_after_batch = tk.BooleanVar(value=preferences.get('send_after_batch', True) is not False)
        # Games are compressed with UPX unless the player turns it off (Windows Defender sometimes flags a
        # freshly built compressed game: packing.py). It applies to the conversions started afterwards.
        self.compress_games = tk.BooleanVar(value=compression_from_preferences(preferences))
        # The compiled-code cache (object_store.py): on, 5 GB, unless the player chose otherwise; read by each conversion.
        from . import object_store
        self.object_store = tk.BooleanVar(value=preferences.get(object_store.PREFERENCE_ENABLED, True) is not False)
        self.object_store_gb = tk.StringVar(value=str(object_store.settings(preferences)['gb']))
        # Look for a new version of the software and of the base when the window
        # opens (on unless turned off); `last_update_check` spaces the looks.
        self.check_at_startup = tk.BooleanVar(value=preferences.get('startup_update_check', True) is not False)
        # Start in the front-end, and then in full screen (gui_front_end); the second only counts with the first.
        self.start_front_end = tk.BooleanVar(value=preferences.get('start_front_end') is True)
        self.start_front_end_fullscreen = tk.BooleanVar(value=preferences.get('start_front_end_fullscreen') is True)
        # The front-end's actions menu: a wheel around the chosen row (the default) or the whole list (front_end_menu.py).
        self.front_end_menu = tk.StringVar(value='list' if preferences.get('front_end_menu') == 'list' else 'wheel')
        saved_check = preferences.get('last_update_check')
        self.last_update_check = (saved_check if isinstance(saved_check, (int, float))
                                  and not isinstance(saved_check, bool) else None)
        # What the looks found: the Update of the software, the check_base result.
        self.update_news = {'software': None, 'base': None}
        # Collecting and sending discoveries never run twice at once.
        self.knowledge_lock = threading.Lock()
        self.auto_sending = False
        # Sends are SEND_EVERY apart, between batches too: a batch that ends
        # sooner leaves its send waiting (and a send still waiting when the
        # window closes leaves then, or at the next start).
        self.last_sent_at = None
        self.deferred_send = None
        self.closing_send_deadline = None   # closing_send itself is the closing card's 'Send and close'
        self.discoveries_waiting = bool(preferences.get('discoveries_waiting'))
        tk_later.follow(self.app, self.send_after_batch, self.send_option_changed)
        self.manual_sending = False   # Knowledge › Sync (or the closing card's) send is on its way
        self.syncing = False          # Knowledge › Sync: the base update chains the send
        self.sync_line = ''           # its base result, shown with the send's
        # The player's corner: one reading of the account at a time (refresh_player).
        self.player_checked = None     # when the last reading started; None before the start-up one
        self.player_refreshing = False
        self.player_generation = 0     # readings started so far
        self.player_refresh_queued = False   # a forced reading asked for while one was running
        # After a send's claims: the first reading started from this generation on
        # logs the converted games waiting for their reward (None: nothing to log).
        self.report_queued = None
        self.site_opened = -1.0        # when a page of the site was last opened from here

        header = tk.Canvas(app, height=HEADER_HEIGHT, bg=COLORS['header'], highlightthickness=0,
                           borderwidth=0)
        self.header = header
        header.pack(fill='x')
        # The wordmark is drawn live in the theme's colours (themes.wordmark_rectangles: letters in the text colour, the hyphen in
        # the accent), no badge; the tagline sits under it, left-aligned with it.
        cell = round(5 * HEADER_SCALE)
        top = (HEADER_HEIGHT - (8 * cell + 6 + 11)) // 2
        for box, colour in wordmark_rectangles(EDGE, top, cell):
            header.create_rectangle(*box, fill=colour, outline='',
                                    tags=('wordmark', 'wordmark_hyphen' if colour == COLORS['gold'] else 'wordmark_text'))
        self.wordmark_right = max(header.coords(item)[2] for item in header.find_withtag('wordmark'))
        self.header_ink = {key: COLORS[key] for key in ('text', 'muted', 'gold')}
        self.brand_tagline = header.create_text(EDGE, top + 8 * cell + 6, text=self.tr('brand_tagline'),
            anchor='nw', fill=COLORS['text'], font=(self.ui_font, 8), tags='brand_tagline')
        if os.name != 'nt':
            self.app_icon = tk.PhotoImage(master=app, file=str(ASSETS / 'assets/Retro-Recomp-icon-64.png'))
            app.iconphoto(True, self.app_icon)
        # Tk on Windows never frees an icon it read from a .ico file (about 27 GDI and 9 USER handles per call, to the end of the
        # process), and -default sets the window class's icon, which every later root and toplevel of the process shows. So the
        # file is read by the process's first main window only: the converter has one, the test suite builds hundreds (they ran
        # Windows out of GDI handles, « Fail to allocate bitmap », 22 Nov 2026).
        if not ICO_GIVEN:
            try:
                icon_path = str(ASSETS / 'assets/Retro-Recomp.ico')
                app.iconbitmap(icon_path)
                app.iconbitmap(default=icon_path)
                ICO_GIVEN.append(icon_path)
            except (OSError, tk.TclError):
                pass
        try:
            self.window_icons = [tk.PhotoImage(file=str(ASSETS / f'assets/Retro-Recomp-icon-{size}.png'))
                                 for size in ICON_SIZES]
            app.iconphoto(False, *self.window_icons)
            app.iconphoto(True, *self.window_icons)
        except (OSError, tk.TclError):
            self.window_icons = []
        # Console format and language: two small fields, one under the other,
        # at the right end. They speak for themselves; their hint names them.
        self.system_name = tk.StringVar(value=self.system_display())
        self.system_field = ttk.Combobox(header, textvariable=self.system_name, style='Header.TCombobox',
            values=self.system_choices(), width=14, state='readonly', font=(self.ui_font, 8))
        self.system_field.bind('<<ComboboxSelected>>', self.change_system)
        self.language_name = tk.StringVar(value=language_name(self.language))
        self.language_field = ttk.Combobox(header, textvariable=self.language_name, style='Header.TCombobox',
                                           values=LANGUAGE_NAMES, width=14, state='readonly', font=(self.ui_font, 8))
        self.language_field.bind('<<ComboboxSelected>>', self.change_language)
        for field, name, tip in ((self.system_field, 'console_format', 'tip_console_format'),
                                 (self.language_field, 'language', 'tip_language')):
            self.tooltips.append(Tooltip(field, lambda name=name, tip=tip: f'{self.tr(name)}\n{self.tr(tip)}'))
        self.header_fields = (self.system_field, self.language_field)
        self.size_header_fields()
        self.header_windows = tuple(header.create_window(0, 28, window=field, anchor='ne')
                                    for field in self.header_fields)
        # The player's account: portrait, name, score and the board.
        self.player = {}
        self.portrait = None
        # A thin gold-tipped divider separates the account from the selectors.
        self.header_divider = header.create_line(0, 14, 0, HEADER_HEIGHT - 14, fill=COLORS['subtle_border'],
                                                 tags='divider')
        self.header_divider_tip = header.create_rectangle(0, 0, 0, 0, fill=COLORS['gold'], outline='',
                                                          tags='divider')
        # Centred: an equipped shop frame makes the picture larger than the
        # 44 px portrait, which stays in the same place.
        self.portrait_item = header.create_image(0, HEADER_HEIGHT // 2, anchor='center', tags='portrait')
        self.looks = online.looks({}, {})
        # The portrait opens the player's account page on the site, like the
        # Options button; signed out, it opens the sign-in instead.
        header.tag_bind('portrait', '<Button-1>', lambda event: self.portrait_clicked())
        header.tag_bind('portrait', '<Enter>', lambda event: header.configure(cursor='hand2' if SENDING_AVAILABLE else ''), add='+')
        header.tag_bind('portrait', '<Leave>', lambda event: header.configure(cursor=''), add='+')
        self.tooltips.append(Tooltip(header, lambda: self.tr('tip_portrait' if online.account() else 'tip_account')
                                     if SENDING_AVAILABLE else '', item='portrait'))
        self.player_name = header.create_text(0, 10, text='', anchor='ne', fill=COLORS['text'],
                                              font=(self.ui_font, 10, 'bold'), tags='player')
        # Right-click on the corner: the site's account page, the items, the pseudonym.
        for tag in ('portrait', 'player', 'player_extra'):
            header.tag_bind(tag, '<Button-3>', self.account_menu, add='+')
        # A generated pseudonym (none chosen yet): a click on the name asks for one.
        header.tag_bind('player', '<Button-1>', lambda event: self.pseudonym_clicked(), add='+')
        # The title chosen on the site, under the pseudonym.
        self.player_title = header.create_text(0, 24, text='', anchor='ne', fill=COLORS['gold'],
                                               font=(self.ui_font, 8), tags='player')
        self.player_score = header.create_text(0, 29, text='', anchor='ne', fill=COLORS['muted'], width=270,
                                               font=(self.ui_font, 8), justify='right', tags='player')
        self.player_actions = ttk.Frame(header)
        try:
            self.trophy_icon = _scaled_photo(ASSETS / 'assets/board-trophy.png', app, 17 / 72,
                                             accent=None if themes.current == themes.DEFAULT else COLORS['gold'])
        except (OSError, ValueError, tk.TclError):
            self.trophy_icon = ''
        self.board_button = ttk.Button(self.player_actions, text=self.tr('leaderboard'), style='Header.TButton',
                                       image=self.trophy_icon, compound='left', command=self.show_leaderboard)
        self.hint(self.board_button, 'tip_leaderboard')
        self.sign_in_button = ttk.Button(self.player_actions, text=self.tr('account_sign_in'),
                                         style='Header.TButton', command=self.sign_in_from_header)
        self.hint(self.sign_in_button, 'tip_account')
        self.player_window = header.create_window(0, HEADER_HEIGHT // 2, window=self.player_actions, anchor='e')
        self.render_player()
        header.bind('<Configure>', self.layout_header)
        stripe = tk.Canvas(app, height=2, bg=COLORS['subtle_border'], highlightthickness=0)
        self.header_stripe = stripe
        stripe.pack(fill='x')
        def gradient(event):
            stripe.delete('all')
            stripe.create_rectangle(EDGE, 0, self.wordmark_right, 2, fill=COLORS['gold'], outline='')
        stripe.bind('<Configure>', gradient)

        body = tk.Canvas(app, bg=COLORS['background'], highlightthickness=0, borderwidth=0)
        self.body = body
        body.bind('<Configure>', self.draw_background)
        body.pack(fill='both', expand=True)
        body.columnconfigure(0, weight=1)
        body.rowconfigure(1, weight=4, minsize=100)
        body.rowconfigure(7, weight=2, minsize=52)
        toolbar = ttk.Frame(body)
        self.toolbar = toolbar
        toolbar.grid(row=0, column=0, sticky='ew', padx=EDGE, pady=(16, 10))
        # The queue/collection switch never moves: it comes first, and the
        # buttons of the visible view follow it in their own frame.
        self.compiled_button = ttk.Button(toolbar, text=self.tr('compiled_games'),
            command=self.toggle_compiled_games, style='Compiled.Toolbar.TButton')
        # A picture of the view it leads to (update_compiled_button), its hint starts with that view's name.
        self.hint(self.compiled_button,
                  lambda: 'tip_conversion_queue' if self.collection_visible else 'tip_compiled_games',
                  lambda: 'conversion_queue' if self.collection_visible else 'compiled_games')
        self.compiled_button.pack(side='left')
        self.update_compiled_button()
        self.queue_actions = ttk.Frame(toolbar)
        self.queue_actions.pack(side='left', padx=(12, 0))
        self.collection_actions = ttk.Frame(toolbar)
        # The queue's main button, as Play is Compiled Games': gold, 40 x 34, its picture 24 px (Arthur, 29 Nov 2026).
        self.add_roms_button = self.icon_button(self.queue_actions, 'add_roms', 'tip_add_roms', self.choose_roms,
                                                'add_roms', hero=True)
        self.add_roms_button.pack(side='left')
        # Pictures only, named by their hints, to leave room for New paths.
        self.add_folder_button = self.icon_button(self.queue_actions, 'add_folder', 'tip_add_folder',
                                                  self.choose_directory, 'add_rom_folder')
        self.add_folder_button.pack(side='left', padx=(8, 0))
        # Removing rows lives in the table's right-click menu and on Delete;
        # only emptying the whole list keeps a toolbar button.
        self.icon_button(self.queue_actions, 'clear', 'tip_clear', self.clear, 'clear').pack(side='left', padx=(6, 0))
        # One button for both views, right after the visible view's buttons:
        # the same as recompiling at closing, for games with new paths only.
        self.new_paths_buttons = []
        self.new_paths_button(toolbar).pack(side='left', padx=(12, 0))
        # Pictures only, with their hover hints, so the bar fits every language; the right-hand end, from the edge:
        # a problem report (an account needed, like the one of the Help window), then the rarely used buttons. (The
        # ROM count moved to the middle of the status line, 20 Nov 2026.)
        self.report_button = self.icon_button(toolbar, 'report_title', 'tip_report_problem',
                                              lambda: self.report_problem('manual'), 'report', managed=False)
        if SENDING_AVAILABLE:
            self.report_button.pack(side='right', padx=(0, 12))
        self.credits_button = self.button(toolbar, self.tr('credits'), self.show_credits, 'tip_credits')
        self.credits_button.configure(compound='image')
        self.credits_button.pack(side='right', padx=(0, 12))
        # Help: how Retro-Recomp works, left of the credits and information.
        # A picture like the others of the row (smooth, gui_icons); its text stays « ? » for the screen reader.
        self.help_button = ttk.Button(toolbar, text='?', style='Toolbar.TButton', command=self.show_help)
        self.decorate_button(self.help_button, 'help')
        self.help_button.configure(compound='image')
        self.hint(self.help_button, 'tip_help')
        self.help_button.pack(side='right', padx=(0, 8))
        self.update_button = self.button(toolbar, self.tr('check_updates'), self.check_updates, 'tip_check_updates')
        self.update_button.configure(compound='image')
        self.update_button.pack(side='right', padx=(0, 8))
        # What is new (if anything) comes first in its hint, with the usual tip below.
        for hint in self.tooltips:
            if hint.widget is self.update_button:
                hint.text = self.update_tip
                break
        self.options_button = self.icon_button(toolbar, 'options', 'tip_options', self.show_options, 'options')
        self.options_button.pack(side='right', padx=(0, 8))
        # Shared discoveries: visible beside the queue and the collection (a brain; the menu opens under it).
        self.knowledge_button = self.icon_button(toolbar, 'knowledge', 'tip_knowledge', self.knowledge_menu, 'network')
        self.knowledge_button.pack(side='right', padx=(0, 8))
        # The community's Discord server, in the web browser: left of Knowledge (Arthur's placement, 21 Nov 2026).
        self.discord_button = self.icon_button(toolbar, 'discord', 'tip_discord', self.open_discord, 'discord', managed=False)
        self.discord_button.pack(side='right', padx=(0, 8))
        # The middle of the bar: the two buttons that bring the games together, in their own frame in the room left
        # between the buttons of the view (left) and the rarely used ones (right), so they stand apart and centred.
        self.toolbar_centre = ttk.Frame(toolbar)
        self.toolbar_centre.pack(side='left', expand=True)
        # The front-end: the compiled games as a wall of box art (gui_front_end), first of this pair (Arthur, 20 Nov 2026;
        # its Full screen button appears left of Knowledge while it is open).
        self.front_end_button_create(self.toolbar_centre, toolbar).pack(side='left')
        # Multiplayer: host or join a room (gui_multiplayer), right of the front-end.
        self.multiplayer_button_create(self.toolbar_centre).pack(side='left', padx=(8, 0))
        # « Visible » (M1), right of Multiplayer: this PC can be found and called on the local network; off at every start.
        self.visible_switch_create(self.toolbar_centre).pack(side='left', padx=(6, 0))

        table_frame = ttk.Frame(body)
        table_frame.grid(row=1, column=0, sticky='nsew', padx=EDGE)
        self.table = ttk.Treeview(table_frame, columns=('title', 'system', 'video', 'size', 'cover', 'status'), show='headings', selectmode='extended', height=3)
        for key, width in (('title', 350), ('system', 125), ('video', 115), ('size', 70), ('cover', 100), ('status', 210)):
            self.table.heading(key, command=lambda column=key: self.sort_queue(column))    # gui_queue: click to sort
            self.table.column(key, width=width, minwidth=60, stretch=key in ('title', 'status'))
        self.label_queue_headings()
        self.table.tag_configure('error', foreground=COLORS['error'])
        self.table.tag_configure('success', foreground=COLORS['success'])
        self.table.tag_configure('stopped', foreground=COLORS['muted'])
        scrollbar = ttk.Scrollbar(table_frame, orient='vertical', command=self.table.yview)
        self.table.configure(yscrollcommand=scrollbar.set)
        self.table.pack(side='left', fill='both', expand=True)
        self.hint(self.table, 'tip_table')
        scrollbar.pack(side='right', fill='y')
        self.table.bind('<<TreeviewSelect>>', lambda event: self.selection_changed())
        self.table.bind('<Double-1>', lambda event: self.play())
        self.table.bind('<Button-3>', self.queue_menu)
        self.table.bind('<Delete>', lambda event: self.remove_selected())
        self.table.bind('<Control-a>', lambda event: (self.select_all_rows(), 'break')[1])
        self.empty_state = tk.Frame(self.table, bg=COLORS['field'], cursor='hand2')
        self.empty_art = tk.Canvas(self.empty_state, width=72, height=48,
                                   bg=COLORS['field'], highlightthickness=0)
        self.empty_art.pack()
        # The outline of a gamepad, drawn at its size (gui_icons.PICTURES), centred; kept: Tk drops an unheld picture.
        self.empty_picture = gui_icons.pixel_picture(app, 'gamepad', COLORS['disabled'])
        self.empty_art.create_image(36, 24, image=self.empty_picture)
        ttk.Label(self.empty_state, text=self.tr('empty_title'), style='EmptyTitle.TLabel').pack(pady=(8, 2))
        ttk.Label(self.empty_state, text=self.tr('empty_hint'), style='Empty.TLabel').pack()
        for widget in (self.empty_state, *self.empty_state.winfo_children()):
            widget.bind('<Button-1>', lambda event: self.choose_roms())
        self.update_empty_state()
        self.table.bind('<Configure>', self.layout_empty_state, add='+')

        selection = ttk.Frame(body)
        selection.grid(row=2, column=0, sticky='ew', padx=EDGE, pady=(8, 12))
        # Pictures only, with their hints (the text stays set on each button).
        self.cover_button = self.icon_button(selection, 'choose_cover', 'tip_choose_cover', self.choose_cover,
                                             'cover_choose')
        self.cover_button.pack(side='left')
        self.auto_cover_button = self.icon_button(selection, 'auto_cover', 'tip_auto_cover', self.automatic_cover,
                                                  'cover_auto')
        self.auto_cover_button.pack(side='left', padx=8)
        self.play_button = self.icon_button(selection, 'play', 'tip_play', self.play, 'play_game', managed=False)
        self.play_button.configure(state='disabled')
        self.play_button.pack(side='left')
        # The video timing: a small screen in front of its list, carrying the hint the word used to.
        self.video_icon = gui_icons.pixel_picture(app, 'screen', COLORS['muted'])   # kept: Tk drops a picture nobody holds
        self.video_label = ttk.Label(selection, text=self.tr('video_timing'), compound='image', image=self.video_icon)
        self.name_picture(self.video_label, 'video_timing')
        self.video_label.pack(side='left', padx=(18, 6))
        self.hint(self.video_label, 'tip_video_timing', 'video_timing')
        self.video_name = tk.StringVar(value=self.tr('auto'))
        self.video_field = ttk.Combobox(selection, textvariable=self.video_name,
                                        values=(self.tr('auto'), 'PAL', 'NTSC'), width=8, state='disabled')
        self.video_field.pack(side='left')
        self.video_field.bind('<<ComboboxSelected>>', self.change_video)
        self.controls.append(self.video_field)
        self.hint(self.video_field, 'tip_video_timing')
        self.memory_button = self.icon_button(selection, 'memory', 'tip_memory', self.show_library, 'memory_chip',
                                              managed=False)
        self.memory_button.pack(side='right')
        # The detail row: the selected game's line, and on its right the queue's counter (place_queue_pill).
        self.detail_row = ttk.Frame(body)
        self.detail_row.grid(row=3, column=0, sticky='ew', padx=EDGE, pady=(0, 12))
        ttk.Label(self.detail_row, textvariable=self.detail, style='Muted.TLabel', wraplength=850).pack(
            side='left', fill='x', expand=True)
        self.queue_pill_create(body)

        actions = ttk.Frame(body)
        actions.grid(row=4, column=0, sticky='ew', padx=EDGE, pady=(0, 8))
        # Pictures only (the text stays set on each button, its hint starts with it): every row of the queue against
        # the selected rows, gold for the main one. Convert alone also says its word (a player's remark, 3 December 2026: the
        # one button everybody needs on this page), under a larger picture (Arthur's form B, the same evening); its hint keeps
        # the full name.
        self.start_button = self.icon_button(actions, 'start', 'tip_start', self.start, HERO_CONVERT, managed=False,
                                             hero=True)
        self.start_button.configure(text=self.tr('start_word'))
        self.name_picture(self.start_button, 'start_word')
        self.convert_face_update()
        self.start_button.pack(side='left')
        self.selected_button = self.icon_button(actions, 'start_selected', 'tip_start_selected',
                                                lambda: self.start(selected=True), 'convert_selected', managed=False)
        self.selected_button.configure(state='disabled')
        self.selected_button.pack(side='left', padx=(8, 0))
        self.stop_button = self.icon_button(actions, 'stop', 'tip_stop', self.stop, 'stop', managed=False)
        self.stop_button.configure(state='disabled')
        self.stop_button.pack(side='left', padx=8)
        # Retry: the rows that failed or were stopped, as one more batch.
        self.retry_button = self.icon_button(actions, 'retry', 'tip_retry', self.retry_failed, 'retry_failed',
                                             managed=False)
        self.retry_button.configure(state='disabled')
        self.retry_button.pack(side='left')
        open_button = self.icon_button(actions, 'open_folder', 'tip_open_folder', self.open_output, 'folder',
                                       managed=False)
        open_button.pack(side='right')
        self.progress = ttk.Progressbar(body, mode='determinate')
        self.progress.grid(row=5, column=0, sticky='ew', padx=EDGE, pady=(0, 8))
        ttk.Label(body, textvariable=self.status, wraplength=850).grid(row=6, column=0, sticky='ew', padx=EDGE, pady=(0, 8))
        log_frame = tk.Frame(body, bg=COLORS['field'], highlightthickness=1, highlightbackground=COLORS['border'])
        log_frame.grid(row=7, column=0, sticky='nsew', padx=EDGE)
        self.log = tk.Text(log_frame, height=2, font=(mono_family(self.app), 9), bg=COLORS['field'],
                           fg=COLORS['muted'], relief='flat', padx=10, pady=9,
                           state='disabled', wrap='word', insertbackground=COLORS['gold'])
        log_scroll = ttk.Scrollbar(log_frame, orient='vertical', command=self.log.yview)
        self.log.configure(yscrollcommand=log_scroll.set)
        log_scroll.pack(side='right', fill='y')
        self.log.pack(side='left', fill='both', expand=True)
        # A thin status line: one row of small text, tight margins, so the
        # queue and the log keep the height.
        footer = ttk.Frame(body)
        footer.grid(row=8, column=0, sticky='ew', padx=EDGE, pady=(4, EDGE - 2))
        status_dot = self.status_dot = tk.Canvas(footer, width=8, height=STATUS_MARK, bg=COLORS['background'],
                                                 highlightthickness=0)
        status_dot.create_oval(0, STATUS_MARK - 7, 7, STATUS_MARK, fill=COLORS['green'], outline='', tags='dot')
        status_dot.pack(side='left', padx=(0, 6))
        self.sending_count = 0
        self.footer_label = ttk.Label(footer, text=self.tr('footer'), style='Muted.TLabel',
                                      font=(self.ui_font, 8), padding=0)
        self.footer_label.pack(side='left')
        # Bottom right: the two gold squares in the corner, the version and
        # platform, then the motto.
        squares = tk.Canvas(footer, width=15, height=STATUS_MARK, bg=COLORS['background'], highlightthickness=0)
        for x, y, size in ((9, 6, 6), (0, 0, 7)):
            squares.create_rectangle(x, y, x + size, y + size, fill=COLORS['gold'], outline='')
        squares.pack(side='right')
        self.version_label = ttk.Label(footer, text=f'v{__version__} · {PLATFORMS[self.platform_id]}',
                                       style='Muted.TLabel', font=(self.ui_font, 8), padding=0)
        self.version_label.pack(side='right', padx=(0, 10))
        self.tagline = ttk.Label(footer, text=self.tr('tagline'), style='Muted.TLabel',
                                 font=(self.ui_font, 8), padding=0)
        self.tagline.pack(side='right', padx=(12, 14))
        # The queue's ROM count, in the middle of the status line between its two texts (Arthur, 20 Nov 2026: at the
        # toolbar's end it was out of place); the queue only, as before (Compiled Games and the front-end hide it).
        self.count_label = ttk.Label(footer, textvariable=self.count, style='Muted.TLabel', font=(self.ui_font, 8), padding=0)
        self.place_count_label()
        app.protocol('WM_DELETE_WINDOW', self.close)
        # Games played or converted elsewhere: rows re-read only if changed.
        app.after(1500, self.quiet_refresh_collection)
        if self.start_front_end.get():
            app.after(300, lambda: self.enter_front_end(fullscreen=self.start_front_end_fullscreen.get()))
        app.after(2500, self.refresh_player)
        # The collection's module and the multiplayer code it imports (about 0.3 s) are read in a worker once the window has
        # settled, so that the first Compiled Games does not wait for them on Tk's thread (27 November 2026). Reading a module
        # touches no widget, but holds the interpreter: at 2 s it slowed the window's first second, so it waits 10 s.
        app.after(10000, lambda: threading.Thread(target=warm_modules, name='warm-modules', daemon=True).start())
        app.after(2000, self.refresh_first_use)
        if self.discoveries_waiting:   # left waiting when the window last closed
            app.after(6000, self.send_new_discoveries)
        app.bind('<FocusIn>', lambda event: self.quiet_refresh_collection(every=20), add='+')
        app.bind('<FocusIn>', lambda event: self.focus_player(), add='+')
        self.file_drop = None
        app.after_idle(self.enable_drops)
        app.after_idle(self.fit_minimum_width)
        app.after(100, self.drain)
        self.compiler_widgets = [w for w in body.grid_slaves() if 1 <= int(w.grid_info()['row']) <= 7]
        # The log panel's welcome (gui_welcome): the logo, then the developer's message, until a real line is written.
        self.start_welcome()
        # What the options that show only at the next start are now (gui_common.RESTART_OPTIONS): « Save and restart » compares with it.
        self.started_options = self.restart_option_values()

    def tr(self, key, **values):
        return tr(key, self.language, **values)

    def close(self):
        if not self.update_may_close():
            return
        if self.busy:
            # A recompile chosen on the closing card runs to its end first;
            # otherwise closing means stopping now, once confirmed.
            if not self.closing_after_recompile and not self.cancel.is_set() and not self.stop():
                return
            self.close_when_idle = True
            return
        if not self.multiplayer_may_close():         # a room open asks first (leaving ends a match for this player)
            return
        if not self.closing_checked and self.offer_closing_card():
            return
        if self.send_before_closing():
            return
        try:
            save_preferences(self.preferences())
        except (OSError, tk.TclError, ValueError):
            pass
        if getattr(self, 'restart_after_close', False) and not self.start_restart_process():
            return
        if self.recovered_batch is not None:self.recovered_batch.close()
        self.app.destroy()

    def send_before_closing(self):
        """A send left waiting by the 15-minute spacing leaves with the window:
        it closes once the send ends, or after CLOSING_SEND seconds (then the
        next start sends it). True while the window waits for it."""
        if getattr(self, 'closing_send_deadline', None) is not None:
            if self.auto_sending and time.monotonic() < self.closing_send_deadline:
                self.app.after(200, self.close)
                return True
            return False
        if getattr(self, 'deferred_send', None) is None:
            return False
        self.app.after_cancel(self.deferred_send)
        self.deferred_send = None
        self.send_new_discoveries()
        if not self.auto_sending:
            return False
        self.closing_send_deadline = time.monotonic() + CLOSING_SEND
        self.app.after(200, self.close)
        return True


def instance_token():
    """One converter per installation folder; two installations may run."""
    import hashlib
    digest = hashlib.sha256(str(ROOT.resolve()).lower().encode('utf-8')).hexdigest()
    return digest[:16], 49152 + int(digest[:4], 16) % 16000


def claim_instance():
    """The first converter of an installation listens on a local port; a later
    start finds it, asks it to come to the front, and leaves. Returns the
    listening socket, None when another converter answered, or False when the
    port belongs to something else (then both run, as before)."""
    import socket
    token, port = instance_token()
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        server.bind(('127.0.0.1', port))
        server.listen(2)
        return server
    except OSError:
        server.close()
    try:
        with socket.create_connection(('127.0.0.1', port), timeout=1) as peer:
            peer.settimeout(1)
            peer.sendall(token.encode('ascii') + b'\n')
            if peer.recv(32).startswith(b'RR ' + token.encode('ascii')):
                return None
    except OSError:
        pass
    return False


def serve_instance(server, application):
    """Answer later starts: the token proves it is Retro-Recomp, the window is
    raised from the Tk thread through the message queue."""
    import socket
    token, _ = instance_token()
    def listen():
        while True:
            try:
                peer, _ = server.accept()
            except OSError:
                return
            with peer:
                try:
                    peer.settimeout(1)
                    if peer.recv(64).strip() == token.encode('ascii'):
                        peer.sendall(b'RR ' + token.encode('ascii'))
                        application.messages.put(('raise', None))
                except OSError:
                    pass
    threading.Thread(target=listen, daemon=True, name='retro-recomp-instance').start()


def close_splash():
    """The start-up picture shown by the packaged converter while it unpacks."""
    try:
        import pyi_splash
        if pyi_splash.is_alive():
            pyi_splash.close()
    except Exception:
        pass


SPLASH_STEPS = 4
SPLASH_SIZE = 200       # the start-up square (Arthur's 04 quater A, 6 December 2026)
SPLASH_GOLD = (224, 177, 63)
SPLASH_BACK = (27, 27, 27)
# Where things sit on the square (pixels from its top): the cartridge at rest, the wordmark, the circle, the step's text.
SPLASH_CART_TOP, SPLASH_WORD_TOP, SPLASH_RING_TOP, SPLASH_TEXT_TOP, SPLASH_RING = 22, 104, 130, 151, 16
SPLASH_RAIN_CELL = 11
SPLASH_RAIN_SPEEDS = (18, 30, 46)        # pixels a second of the three layers of falling 0 and 1
SPLASH_BOUNCE = 1.3                      # seconds of one bounce


def splash_bounce(seconds):
    """The cartridge's height above its rest at `seconds` (Arthur, 6 December 2026): it rises, falls, settles a pixel lower as it
    lands, makes a small second bounce, then rests; one loop every SPLASH_BOUNCE seconds. Whole pixels, so the art stays crisp:
    negative is up."""
    import math
    t = seconds % SPLASH_BOUNCE
    if t < 0.30:                                    # up, slowing
        return -round(14 * math.sin(t / 0.30 * math.pi / 2))
    if t < 0.60:                                    # down, faster and faster
        return -round(14 * math.cos((t - 0.30) / 0.30 * math.pi / 2))
    if t < 0.68:                                    # it lands: a pixel lower for a moment
        return 1
    if t < 0.86:                                    # the small second bounce
        return -round(4 * math.sin((t - 0.68) / 0.18 * math.pi))
    return 0


_SPLASH_GLYPHS = {}


def _splash_glyph(glyph, bright, level):
    """A 0 or a 1 of the rain, in gold or bright gold, at one of 16 levels of opacity: drawn once, pasted many times (drawing every
    glyph cost about 0.14 s at each start, 6 December 2026)."""
    key = (glyph, bright, level)
    if key not in _SPLASH_GLYPHS:
        from PIL import Image, ImageDraw, ImageFont
        cell = SPLASH_RAIN_CELL
        sprite = Image.new('RGBA', (cell, cell), (0, 0, 0, 0))
        mono = ImageFont.truetype(str(ASSETS / 'assets/RetroRecomp-Mono.ttf'), 9)
        colour = (255, 213, 74) if bright else (212, 167, 55)
        ImageDraw.Draw(sprite).text((cell // 2, cell // 2), glyph, font=mono, fill=colour + (min(255, level * 8 + 8),), anchor='mm')
        _SPLASH_GLYPHS[key] = sprite
    return _SPLASH_GLYPHS[key]


@functools.lru_cache(maxsize=None)
def _splash_rain(column):
    """One column of the falling 0 and 1, opaque on the square's colour (a partly transparent picture costs Tk about 30 ms to
    take), twice the square's height so it scrolls without a seam: a bright head, a fading tail, the rest faint. Its speed is its
    layer's (every third column), SPLASH_RAIN_SPEEDS. Made once per run."""
    from PIL import Image
    size, cell = SPLASH_SIZE, SPLASH_RAIN_CELL
    rows = size // cell + 1
    strip = Image.new('RGBA', (cell, rows * cell), SPLASH_BACK + (255,))
    seed = (column * 2654435761) & 0xffffffff
    length, head = 5 + (seed >> 8) % 8, (seed >> 16) % rows
    for row in range(rows):
        back = (head - row) % rows
        alpha = 14 + (seed >> (row % 24)) % 10
        if back < length:
            alpha += int(100 * (1 - back / length))
        glyph = '1' if ((seed >> (row % 31)) ^ (row * 7)) & 1 else '0'
        strip.alpha_composite(_splash_glyph(glyph, back == 0, max(0, min(15, (alpha - 8) // 8))), (0, row * cell))
    image = Image.new('RGB', (cell, 2 * rows * cell))
    image.paste(strip.convert('RGB'), (0, 0))
    image.paste(strip.convert('RGB'), (0, rows * cell))
    return image


SPLASH_COLUMNS = SPLASH_SIZE // SPLASH_RAIN_CELL + 1
# The band that holds the cartridge (its whole bounce), the wordmark, the circle and the text: the rain is not drawn behind it.
SPLASH_BAND = (6, SPLASH_CART_TOP - 18, SPLASH_SIZE - 6, SPLASH_TEXT_TOP + 34)


def _splash_front(text, version, language):
    """What does not move, opaque: the band that holds the content (the rain is not drawn behind it), the wordmark, the step's
    text and the version. RGB, the band's size."""
    from PIL import Image, ImageDraw, ImageFont
    from .branding import wordmark_rectangles
    left, top, right, bottom = SPLASH_BAND
    image = Image.new('RGB', (right - left, bottom - top), SPLASH_BACK)
    draw = ImageDraw.Draw(image)
    rectangles = list(wordmark_rectangles(0, 0, 2))
    width = max(box[2] for box, _ in rectangles)
    x = (SPLASH_SIZE - width) // 2 - left
    for (x0, y0, x1, y1), colour in rectangles:
        draw.rectangle((x + x0, SPLASH_WORD_TOP - top + y0, x + x1 - 1, SPLASH_WORD_TOP - top + y1 - 1), fill=colour)
    face = 'SC' if language_code(language) == 'zh' else 'JP'
    font = ImageFont.truetype(str(ASSETS / f'assets/RetroRecomp-UI-{face}.otf'), 12)
    middle = SPLASH_SIZE // 2 - left
    if text:
        draw.text((middle, SPLASH_TEXT_TOP - top + 8), text, font=font, fill=(235, 235, 235), anchor='mm')
    small = ImageFont.truetype(str(ASSETS / f'assets/RetroRecomp-UI-{face}.otf'), 11)
    draw.text((middle, SPLASH_TEXT_TOP - top + 25), 'v' + version, font=small, fill=(196, 158, 62), anchor='mm')
    return image


@functools.lru_cache(maxsize=None)
def _splash_cartridge():
    """The cartridge laid on the square's colour (it moves inside the band only, which is that colour): opaque, RGB."""
    from PIL import Image
    art = Image.open(ASSETS / 'assets/Retro-Recomp-splash.png').convert('RGBA')
    image = Image.new('RGBA', art.size, SPLASH_BACK + (255,))
    image.alpha_composite(art)
    return image.convert('RGB')


def startup_picture(step, text, version, transparent=False, language='en', seconds=None):
    """The start-up picture (Arthur's 04 quater A, 6 December 2026, and his bounce of the same evening) at one moment: a 200-pixel
    square with a gold top edge, the falling 0 and 1 (the website's look) in three speeds, the pixel-art RR cartridge
    (assets/Retro-Recomp-splash.png, tools/prepare_logo.py --splash) at its height in the bounce, the banner's wordmark, the
    loading circle, the step's text and the version. The same on Windows and Linux (`transparent` is kept for the callers and
    ignored). `seconds` is the moment (by default one per step, so each step differs): StartupSplash draws the same pictures on
    its canvas; the packaged converter's unpacking picture (tools/build_splash.py) is step 1."""
    from PIL import Image, ImageDraw
    seconds = step * 0.37 if seconds is None else seconds
    size, cell = SPLASH_SIZE, SPLASH_RAIN_CELL
    image = Image.new('RGB', (size, size), SPLASH_BACK)
    for column in range(SPLASH_COLUMNS):
        rain = _splash_rain(column)
        period = rain.height // 2
        offset = int(seconds * SPLASH_RAIN_SPEEDS[column % 3]) % period
        image.paste(rain.crop((0, period - offset, cell, period - offset + size)), (column * cell, 0))
    image.paste(_splash_front(text, version, language), SPLASH_BAND[:2])
    cartridge = _splash_cartridge()
    image.paste(cartridge, ((size - cartridge.width) // 2, SPLASH_CART_TOP + splash_bounce(seconds)))
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, size - 1, 2), fill=SPLASH_GOLD)
    box = ((size - SPLASH_RING) // 2, SPLASH_RING_TOP, (size + SPLASH_RING) // 2, SPLASH_RING_TOP + SPLASH_RING)
    draw.ellipse(box, outline=(58, 58, 58), width=3)
    begin = int(seconds * 400) % 360
    draw.arc(box, begin - 90, begin, fill=SPLASH_GOLD, width=3)
    return image.convert('RGBA')


class StartupSplash:
    """The start-up window once Python runs: the square of startup_picture as canvas layers that move, the cartridge bouncing, the
    rain falling and the circle turning, from the clock. While the window builds, the build gives the beats (splash_tick: each
    import, skin picture and icon); once Tk's loop runs, a timer does. A beat draws nothing while one of the window's own idle
    calls waits (update_idletasks would run it before the window is whole): the motion holds a moment, the window never changes."""
    def __init__(self, app, language):
        import time
        from PIL import ImageTk
        self.app, self.language = app, language
        self.transparent = False
        self.started = time.perf_counter()
        window = self.window = tk.Toplevel(app)
        window.overrideredirect(True)
        window.attributes('-topmost', True)
        back = '#%02x%02x%02x' % SPLASH_BACK
        window.configure(bg=back)
        size = SPLASH_SIZE
        canvas = self.canvas = tk.Canvas(window, width=size, height=size, bg=back, highlightthickness=0, borderwidth=0)
        canvas.pack()
        left, top, right, bottom = work_area(app)          # the screen it opens on, taskbar excluded
        window.geometry(f'{size}x{size}+{(left + right - size) // 2}+{(top + bottom - size) // 2}')
        self.rain = []
        for column in range(SPLASH_COLUMNS):
            picture = _splash_rain(column)
            photo = ImageTk.PhotoImage(picture, master=window)
            self.rain.append((canvas.create_image(column * SPLASH_RAIN_CELL, 0, image=photo, anchor='nw'), photo,
                              SPLASH_RAIN_SPEEDS[column % 3], picture.height // 2, column * SPLASH_RAIN_CELL))
        self.front_photo = None
        self.front = canvas.create_image(*SPLASH_BAND[:2], anchor='nw')
        self.cartridge_photo = ImageTk.PhotoImage(_splash_cartridge(), master=window)
        self.cartridge_x = (size - self.cartridge_photo.width()) // 2
        self.cartridge = canvas.create_image(self.cartridge_x, SPLASH_CART_TOP, image=self.cartridge_photo, anchor='nw')
        gold = '#%02x%02x%02x' % SPLASH_GOLD
        canvas.create_rectangle(0, 0, size, 2, fill=gold, outline=gold)
        box = ((size - SPLASH_RING) // 2 + 1, SPLASH_RING_TOP + 1, (size + SPLASH_RING) // 2 - 1, SPLASH_RING_TOP + SPLASH_RING - 1)
        canvas.create_oval(*box, outline='#3a3a3a', width=3)
        self.arc = canvas.create_arc(*box, start=0, extent=90, style='arc', outline=gold, width=3)
        self.closed = False

    def draw(self, seconds):
        """The layers at `seconds` (whole pixels)."""
        for item, _photo, speed, period, x in self.rain:
            self.canvas.coords(item, x, int(seconds * speed) % period - period)
        self.canvas.coords(self.cartridge, self.cartridge_x, SPLASH_CART_TOP + splash_bounce(seconds))
        self.canvas.itemconfigure(self.arc, start=-int(seconds * 400) % 360)

    # Idle calls a beat may run before the window is whole: they only place things and run again when it shows (<Configure>).
    IDLE_SAFE = ('layout_header',)

    def idle_calls_waiting(self):
        try:
            tcl = self.app.tk
            for job in tcl.splitlist(tcl.call('after', 'info')):
                script, kind = tcl.splitlist(tcl.call('after', 'info', job))[-2:]
                if kind == 'idle' and str(script).lstrip('0123456789') not in self.IDLE_SAFE:
                    return True
        except tk.TclError:
            return True
        return False

    def beat(self):
        """A beat from the build (splash_tick): the next frame, unless one of the window's idle calls waits."""
        import time
        if self.closed or self.idle_calls_waiting():
            return
        self.draw(time.perf_counter() - self.started)
        self.window.update_idletasks()

    def loop(self):
        """Once Tk's loop runs: a frame every 33 ms until the window shows."""
        import time
        if self.closed:
            return
        self.draw(time.perf_counter() - self.started)
        self.window.after(33, self.loop)

    def step(self, step, key):
        from PIL import ImageTk
        import time
        self.front_photo = ImageTk.PhotoImage(_splash_front(tr(key, self.language), __version__, self.language), master=self.window)
        self.canvas.itemconfigure(self.front, image=self.front_photo)
        self.draw(time.perf_counter() - self.started)
        self.window.update()

    def close(self):
        from . import splash_tick
        splash_tick.stop()
        self.closed = True
        try:
            self.window.destroy()
        except tk.TclError:
            pass


def launch(update_error: str | None = None):
    from .updater import use_installed_tools
    use_installed_tools()
    server = claim_instance()
    if server is None:
        close_splash()
        return
    set_converter_identity()
    load_fonts()
    # The class name is what Linux desktops match the launcher's
    # StartupWMClass against, to stop their "starting" cursor.
    # A Tk variable or image freed in a batch or download thread is released on this thread instead (no Tcl abort).
    from . import tk_threads
    tk_threads.install()
    app = tk.Tk(className='Retro-Recomp')
    app.withdraw()
    tk_threads.keep_draining(app)
    splash = None
    try:
        splash = StartupSplash(app, load_preferences().get('language', 'en'))
        splash.step(2, 'splash_starting')
    except Exception:
        splash = None
    # Our own picture is up at the same place: the unpacking one can go.
    close_splash()
    if splash:
        splash.step(3, 'splash_interface')
        from . import splash_tick
        splash_tick.start(splash.beat)     # the cartridge bounces while the window builds (each import, skin picture, icon)
    application = Application(app)
    if splash:
        splash_tick.stop()
    if server:
        serve_instance(server, application)
    roms = ROOT / 'ROMS'
    if not application.restore_queue() and roms.is_dir():
        application.add_paths(discover_roms(roms))
    app._retro_application = application
    # The developer's message to the players, read in a worker: it never delays the window.
    application.fetch_announcement()
    # A few seconds after the window opens, never before: the look for something new.
    app.after(4000, application.startup_update_check)
    app.after(8000, application.clean_update_leftovers)
    app.after(6000, application.send_kept_reports)      # problem reports the service could not take earlier
    if update_error:
        app.after(200, lambda: messagebox.showerror(APP_NAME,
            application.tr('update_failed', error=update_error)))
    if splash:
        splash.step(4, 'splash_ready')
        splash.loop()                       # Tk's loop runs from here: a timer moves it
        app.after(250, lambda: (splash.close(), app.deiconify()))
    else:
        app.deiconify()
    app.mainloop()
