"""The converter's Multiplayer window (stage 3 of the network play, STAGE3_WINDOW.md section 1): host or join a room on the
local network or over the Internet, the lobby (seats, each player's check, the input mode, the chat), the launch, the match
in progress and its end.

The layout is Arthur's proposal A, « Tableau de bord » (19 Nov 2026): rounded cards (retrorecomp/rounded_ui.py), the room's
game, players and chat on the left; on the right the big round action button (the host's Launch, a guest's Ready), the link
line, the invitation card and Leave. The first page asks where to play: Local (chosen at every opening) or Internet, which
shows three warnings to confirm first (Arthur's decision of 19 Nov 2026).

A `tk.Toplevel` of its own like the Credits, one at a time. Everything the room does goes through a `LobbyController` and
its worker (retrorecomp/netplay/lobby_client.py): the window never opens a socket, never reads a report itself, never changes a
firewall, a router or any system setting (at most a button that opens Windows' own firewall page). The worker's events arrive
on its reader thread and are folded into `controller.model`; the window reads that model on Tk's thread, every POLL_MS, when
its version changed.

What the netplay package gives, the window takes as it is: `lobby_client.host_config` / `guest_config` and the controller's
`start` / `close` / `link` for the room, `invitation.parse` / `DEFAULT_PORT` for the join fields, `local_networks` for the
host's adapters, `LocalLibrary.hostable` for the games a host can pick. The Internet room's fields (agreed with the
multiplayer specialist, 19 Nov 2026) are read with defaults, so the window runs before they exist: `lobby_client.INTERNET`
(Internet offered only when True), `host_config(..., internet=, public_address=)`, `guest_config_manual`, the model's `key`,
`code`, `public` and `reach`, `controller.set_public_address`, the link's `path`. Every reason the room gives comes as a code
(`room_code`, the errors' `code`, an InvitationError's `code`) and is said in the interface language; the English detail is
only for the logs.
"""

from __future__ import annotations

import threading
import tkinter as tk
from tkinter import font as tkfont, messagebox, ttk

from .themes import PALETTE as COLORS
from .dialogs import center_dialog, fit_size
from .ui_fonts import scaled
from .rounded_ui import Look, repaint
from . import tk_later

# The window's constants and helpers (multiplayer_common), its entry and setup pages (multiplayer_setup) and its lobby
# (multiplayer_lobby) are parts of this module (docs/STANDARDS.md rule 12): every name stays importable from here.
from .multiplayer_common import (  # noqa: F401
    POLL_MS, CHAT_MAX, INTROS, SHARINGS, GUN_MODES, LINK, MODES, CHECKS, BLOCKING_CHECKS, BACKS, NOTICES,
    REFUSED_OPTION, REASONS, ERRORS, PHRASES, ADDRESSES_S, ADAPTER_KINDS, FIREWALL_CAUSES, JOIN_WAIT_S, REACH, PATHS,
    KEY_ERRORS, WIDTH, HEIGHT, CARD, CARD2, DEEP, BG, WARN, SEAT_COLOURS, STATE_DOTS, room_configs, internet_ready,
    open_firewall_settings, handheld, shared_only, refused_setting)
from .multiplayer_setup import MultiplayerSetup
from .multiplayer_lobby import MultiplayerLobby
from .multiplayer_nearby import MultiplayerNearby
from .multiplayer_online import MultiplayerOnline


class MultiplayerWindow(MultiplayerSetup, MultiplayerLobby, MultiplayerNearby, MultiplayerOnline):
    """One room at most. `app` is the converter's Application (tr, ui_font, the Tk root as app.app); `library` is this PC's
    `LocalLibrary`; `configs` (host_config, guest_config, start, close), `controller_class`, `addresses()` and `internet`
    (None: ask lobby_client) can be replaced (galleries, tests)."""

    def __init__(self, app, library, *, name='', addresses=None, configs=None, controller_class=None, pick=None,
                 hidden=False, internet=None, guest_manual=None):
        from .netplay.lobby_client import LobbyController
        self.app, self.library, self.tr = app, library, app.tr
        self.font = app.ui_font
        self.addresses = addresses
        self.configs = configs or room_configs()
        self.guest_manual = guest_manual
        self.controller_class = controller_class or LobbyController
        self.internet_ready = internet_ready() if internet is None else internet
        self.controller = None
        self.role = None                    # 'host' or 'guest' while a room is open or opening
        self.room_mode = 'local'            # the mode of the room open or opening
        self.invitation_text = ''
        self.version = -1
        self.games = []                     # (inventory entry, control.Game) a host can pick
        self.console_list = []              # (system, console name) of the consoles that have one, by name
        self.drawn_game = None              # the room's game the lobby's two boxes last showed (title, machine)
        self.seats_drawn = None             # what the player rows last showed (redrawn only when it changes)
        self.sharing_moved = None           # the handheld game whose « per player » the lobby moved to « Everyone »
        self.loaded = False                 # the games and the addresses were read
        self.networks = {}                  # what the address box shows -> the address
        self.addresses_thread = None        # reading them again, for the host's page
        self.addresses_at = 0
        self.chat_seen = 0
        self.joined_at = None
        self.seats_max = 0
        self.notices_seen = 0
        self.errors_seen = 0
        self.refusals_seen = set()          # the matches whose refused option is already in the chat
        self.current = 'entry'
        self.closing = False
        self.internet_confirmed = False     # the three warnings, confirmed in this window (Local again at every opening)
        self.code_shown = False
        self.details_open = False
        self.help_open = False
        self.pictures = {}
        self.action_role = None
        self.first_pick = pick              # an inventory entry chosen before the window opened (Compiled Games, right-click)
        self.hidden = hidden
        # datas/logs: the room log, the worker's own text and the games' lines (game_logs), where a player finds them
        from .game_logs import logs_folder
        self.log_dir = logs_folder()
        window = self.window = tk.Toplevel(app.app)
        if hidden:                          # tests: built and driven, never mapped
            window.withdraw()
        window.title(self.tr('mp_title'))
        window.configure(bg=BG)
        center_dialog(window, app.app, WIDTH, HEIGHT)
        # 900 x 740, at least 880 x 600 (small screens; Arthur wants short windows): below its natural height the room's left
        # and right columns scroll and its chat keeps its size, so nothing is cut off; narrower than 880, the game cell beside
        # the round button would cut its controls' names
        window.minsize(*fit_size(window, 880, 600))
        window.protocol('WM_DELETE_WINDOW', self.ask_close)
        # back to the front (from Windows' firewall page, say): a firewall read as blocking is read again soon
        window.bind('<FocusIn>', lambda event: self.firewall_focus(event), add='+')
        self.make_styles()
        self.mode = tk.StringVar(value='local')
        tk_later.follow(window, self.mode, lambda *unused: self.mode_changed())
        self.body = tk.Frame(window, bg=BG, padx=16, pady=14)
        self.body.pack(fill='both', expand=True)
        self.name = tk.StringVar(value=name)
        self.pages = {}
        self.chips = []
        self.build_entry()
        self.build_host()
        self.build_join()
        self.build_nearby()
        self.build_online()
        self.build_lobby()
        self.build_online_publish(self.invite_card.master, self.invite_card)
        self.show('host' if pick is not None else 'entry')
        self.load_games()
        tk_later.later(self.window, POLL_MS, self.poll)

    # ---- the look ----

    def make_styles(self):
        c = COLORS
        look = self.look = Look(self.window, c, self.font)
        look.card('MpCard', CARD, BG, 16)
        look.card('MpDeep', DEEP, CARD, 12)
        look.card('MpDeepBg', DEEP, BG, 16, outline=c['gold'])
        look.card('MpSeat', CARD2, CARD, 14)
        look.card('MpWarn', WARN, BG, 16, outline=c['gold'])
        look.card('MpBanner', c['selected'], BG, 12)
        look.card('MpChip', DEEP, BG, 12)
        look.pill_button('MpGold', c['gold'], c['gold_hover'], c['gold_text'], CARD, 12, bold=True)
        look.pill_button('MpGoldBg', c['gold'], c['gold_hover'], c['gold_text'], BG, 14, bold=True, size=11,
                         padding=(20, 7))
        look.pill_button('MpGoldWarn', c['gold'], c['gold_hover'], c['gold_text'], WARN, 12, bold=True)
        look.pill_button('MpGhostWarn', WARN, c['hover'], c['muted'], WARN, 12, outline=c['border'])
        look.pill_button('MpSoft', c['button'], c['hover'], c['text'], CARD, 12)
        look.pill_button('MpSeatButton', CARD, c['hover'], c['text'], CARD2, 9, padding=(4, 2))
        # a player row's small buttons (Block, Let in, Watch): small, their corners the row's colour (Arthur, 7 Dec 2026)
        look.pill_button('MpRowSoft', CARD2, c['hover'], c['text'], CARD2, 9, outline=c['border'], size=9, padding=(8, 2))
        look.pill_button('MpRowGold', c['gold'], c['gold_hover'], c['gold_text'], CARD2, 9, size=9, bold=True, padding=(8, 2))
        look.pill_button('MpGhostBg', BG, c['hover'], c['muted'], BG, 12, outline=c['border'])
        look.segment('MpSeg', DEEP, c['gold'], c['hover'])
        style = look.style
        style.configure('MpCard.TRadiobutton', background=CARD, foreground=c['text'], indicatorbackground=DEEP,
                        indicatorforeground=c['gold'], focuscolor=c['gold'])
        style.map('MpCard.TRadiobutton', background=[('active', CARD), ('disabled', CARD)],
                  foreground=[('disabled', c['disabled'])], indicatorbackground=[('selected', c['gold'])])
        style.configure('MpCard.TCheckbutton', background=CARD, foreground=c['text'], indicatorbackground=DEEP,
                        indicatorforeground=c['gold_text'], focuscolor=c['gold'])
        style.map('MpCard.TCheckbutton', background=[('active', CARD), ('disabled', CARD)],
                  foreground=[('disabled', c['disabled'])], indicatorbackground=[('selected', c['gold'])])
        style.configure('MpBg.TCheckbutton', background=BG, foreground=c['text'], indicatorbackground=DEEP,
                        indicatorforeground=c['gold_text'], focuscolor=c['gold'])
        style.map('MpBg.TCheckbutton', background=[('active', BG), ('disabled', BG)],
                  foreground=[('disabled', c['disabled'])], indicatorbackground=[('selected', c['gold'])])

    def picture(self, kind, *args):
        """A small picture, made once (dots, avatars, bars, icons)."""
        key = (kind,) + args
        if key not in self.pictures:
            self.pictures[key] = getattr(self.look, kind)(*args)
        return self.pictures[key]

    # ---- small builders ----

    def label(self, parent, key='', *, text=None, size=10, bold=False, muted=False, gold=False, wrap=0, bg=BG, colour=None):
        return tk.Label(parent, text=self.tr(key) if text is None else text, bg=bg,
                        fg=colour or (COLORS['gold_hover'] if gold else COLORS['muted'] if muted else COLORS['text']),
                        font=(self.font, size, 'bold' if bold else 'normal'), justify='left', anchor='w', wraplength=scaled(parent, wrap))

    @staticmethod
    def text_lines(label, text):
        """How many lines `text` takes in `label` (its font and wrap length)."""
        label.configure(text=text, height=0)
        label.update_idletasks()
        line = tkfont.Font(font=label.cget('font')).metrics('linespace')
        frame = 2 * (int(float(label.cget('bd'))) + int(float(label.cget('pady'))) + int(float(label.cget('highlightthickness'))))
        return max(1, round((label.winfo_reqheight() - frame) / line))

    def card(self, parent, style='MpCard', padding=14):
        return ttk.Frame(parent, style=f'{style}.TFrame', padding=padding)

    def heading(self, parent, key=None, *, text=None, icon=None, bg=CARD):
        row = tk.Frame(parent, bg=bg)
        if icon:
            tk.Label(row, image=self.picture('icon', icon, COLORS['gold_hover'], bg, 16), bg=bg).pack(side='left', padx=(0, 6))
        label = tk.Label(row, text=(self.tr(key) if text is None else text).upper(), bg=bg, fg=COLORS['gold_hover'],
                         font=(self.font, 9, 'bold'))
        label.pack(side='left')
        row.text = label
        return row

    def fold(self, parent, key, command, bg=CARD):
        """A « ▸ More » link that opens a fold (its arrow drawn, so every font shows it)."""
        row = tk.Frame(parent, bg=bg, cursor='hand2')
        arrow = tk.Label(row, image=self.picture('icon', 'fold_closed', COLORS['muted'], bg, 12), bg=bg)
        arrow.pack(side='left')
        text = tk.Label(row, text=self.tr(key), bg=bg, fg=COLORS['muted'], font=(self.font, 9, 'underline'))
        text.pack(side='left', padx=(3, 0))
        for widget in (row, arrow, text):
            widget.bind('<Button-1>', lambda event: command())
        row.arrow, row.bg = arrow, bg
        return row

    def fold_state(self, row, opened):
        row.arrow.configure(image=self.picture('icon', 'fold_open' if opened else 'fold_closed', COLORS['muted'], row.bg, 12))

    def deep_entry(self, parent, variable, *, show='', width=0, bg=CARD, mono=False, hint=''):
        """An entry on a dark rounded field. `hint`: an example written in grey while the field is empty (Arthur, 19 Nov
        2026: empty fields looked like blank cells); `set_hint` changes it."""
        frame = ttk.Frame(parent, style='MpDeep.TFrame' if bg == CARD else 'MpChip.TFrame', padding=(10, 5))
        font = ('Consolas', 11) if mono else (self.font, 10)
        entry = tk.Entry(frame, textvariable=variable, bg=DEEP, fg=COLORS['text'], insertbackground=COLORS['text'],
                         relief='flat', highlightthickness=0, font=font, show=show,
                         width=width or 20, disabledbackground=DEEP, readonlybackground=DEEP)
        entry.pack(fill='x', expand=True)
        frame.entry = entry
        ghost = frame.hint = tk.Label(frame, text=hint, bg=DEEP, fg=COLORS['disabled'], font=font, anchor='w', bd=0, padx=0,
                                      pady=0, cursor='xterm')
        ghost.bind('<Button-1>', lambda event: entry.focus_set())

        def sync(*unused):
            if variable.get() or not ghost.cget('text'):
                ghost.place_forget()
            else:
                ghost.place(in_=entry, x=1, rely=0.5, anchor='w')
        frame.sync_hint = sync
        tk_later.follow(frame, variable, sync)
        sync()
        return frame

    @staticmethod
    def set_hint(field, text):
        field.hint.configure(text=text)
        field.sync_hint()

    def page(self, name):
        frame = tk.Frame(self.body, bg=BG)
        self.pages[name] = frame
        return frame

    def show(self, name):
        if name == 'entry':
            self.publish_wanted = False     # « Create » is for the room opened from it, not for a later one
        for key, frame in self.pages.items():
            if key != name:
                frame.pack_forget()
        self.pages[name].pack(fill='both', expand=True)
        self.current = name
        self.draw_chips()
        self.repaint()

    def repaint(self):
        """The window's size changed (a card packed or removed, another page): geometry first, then every card drawn again."""
        if not self.closing:
            repaint(self.window, BG)

    def head(self, page, key=None, *, text=None):
        """A page's title row with the room mode on the right (a chip on the pages after the first)."""
        row = tk.Frame(page, bg=BG)
        row.pack(fill='x')
        title = tk.Label(row, text=self.tr(key) if text is None else text, bg=BG, fg=COLORS['text'],
                         font=(self.font, 16, 'bold'), anchor='w')
        title.pack(side='left')
        # the mode chip goes back to the Local-or-Internet choice (Arthur, 19 Nov 2026); with a room open it asks first
        chip = ttk.Frame(row, style='MpChip.TFrame', padding=(10, 4), cursor='hand2')
        chip.pack(side='right')
        chip.icon = tk.Label(chip, bg=DEEP, cursor='hand2')
        chip.icon.pack(side='left')
        chip.text = tk.Label(chip, bg=DEEP, fg=COLORS['gold_hover'], font=(self.font, 9, 'bold'), cursor='hand2')
        chip.text.pack(side='left', padx=(5, 0))
        chip.arrow = tk.Label(chip, image=self.picture('icon', 'fold_open', COLORS['gold_hover'], DEEP, 12), bg=DEEP,
                              cursor='hand2')
        chip.arrow.pack(side='left', padx=(4, 0))
        for widget in (chip, chip.icon, chip.text, chip.arrow):
            widget.bind('<Button-1>', lambda event: self.change_mode())
            widget.bind('<Enter>', lambda event, c=chip: c.text.configure(font=(self.font, 9, 'bold', 'underline')))
            widget.bind('<Leave>', lambda event, c=chip: c.text.configure(font=(self.font, 9, 'bold')))
        self.chips.append(chip)
        return row, title

    def change_mode(self):
        """The mode chip: back to the first page, where Local or Internet is chosen. A room open is left first, asked as
        Leave asks (a host closes it for everyone)."""
        if self.role is not None:
            if not messagebox.askyesno(self.tr('mp_title'), self.tr('mp_ask_leave_host' if self.role == 'host' else
                                                                     'mp_ask_leave'), parent=self.window):
                return False
            self.leave_room()
        self.show('entry')
        return True

    def draw_chips(self):
        mode = self.room_mode if self.role is not None else self.mode.get()
        for chip in self.chips:
            chip.icon.configure(image=self.picture('icon', 'globe' if mode == 'internet' else 'home', COLORS['gold_hover'],
                                                   DEEP, 14))
            chip.text.configure(text=self.tr('mp_mode_' + mode))

    def bottom(self, parent):
        row = tk.Frame(parent, bg=BG)
        row.pack(side='bottom', fill='x', pady=(12, 0))
        return row

    # ---- the room ----

    def start_room(self, config):
        self.controller = self.controller_class(self.library)
        self.version, self.chat_seen, self.notices_seen, self.errors_seen = -1, 0, 0, 0
        self.refusals_seen = set()
        self.code_shown = False
        self.drawn_game = self.seats_drawn = self.auto_readied = self.sharing_moved = self.turn_drawn = None
        self.phase = 'lobby'
        self.lobby_console.set(self.console_choice.get())
        self.fill_games(self.lobby_game_box, self.lobby_game, self.system_of(self.console_choice),
                        self.chosen_entry(self.game_choice))
        self.chat_text.configure(state='normal')
        self.chat_text.delete('1.0', 'end')
        self.chat_text.configure(state='disabled')
        _host, _guest, start, _close_room = self.configs
        try:
            start(self.controller, config, log=self.log_dir / 'worker.txt')
        except OSError as error:
            self.room_failed(str(error))

    def leave_room(self):
        """Close this PC's room (a host closes it for everyone; a guest leaves it). The worker stops on a thread."""
        controller, self.controller, self.role = self.controller, None, None
        self.publish_wanted = False
        self.invitation_text = ''
        if hasattr(self, 'publish_on'):         # the online list: a closed room is withdrawn, and the next room starts unpublished
            self.publish_on.set(False)
            if self.online is not None:
                self.online.unpublish()
            self.online_accepted = None
        if controller is not None:
            close_room = self.configs[3]
            threading.Thread(target=close_room, args=(controller,), name='multiplayer-close', daemon=True).start()
        if not self.closing:
            self.join_button.state(['!disabled'])
            self.update_open_button()

    def room_failed(self, detail, code=None, gone=False):
        """The room did not open, could not be joined, or the host closed it: back to the page it came from, with why.
        A reason the window knows (`code`) is said in the interface language; else the room's own words."""
        from .i18n import STRINGS
        page = 'host' if self.role == 'host' else 'join'
        was_in = self.current == 'lobby'
        self.leave_room()
        if code == 'too_far':
            reason = self.tr('mp_error_too_far', ping=detail if str(detail).isdigit() else '?')
        else:
            reason = self.tr('mp_error_' + code) if code and 'mp_error_' + code in STRINGS else detail or self.tr('mp_error_other')
        if gone and code == 'closed':
            text = self.tr('mp_host_closed_room')
        elif gone or was_in:
            text = self.tr('mp_room_lost', detail=reason)
        else:
            text = self.tr('mp_room_failed' if page == 'host' else 'mp_join_failed', detail=reason)
        (self.host_status if page == 'host' else self.join_status).configure(text=text, fg=COLORS['error'])
        if page == 'join' and not was_in and code in ('unreachable', 'timeout', 'port_closed'):
            self.firewall_row.pack(fill='x', pady=(8, 0))
        self.show(page)

    def firewall_focus(self, event):
        controller = self.controller
        if event.widget is self.window and self.role == 'host' and hasattr(controller, 'recheck_firewall'):
            controller.recheck_firewall(soon=True)

    def poll(self):
        """Tk's thread: redraw from the model when it changed; the room's own moves (open, joined, error, gone)."""
        if self.closing or not self.window.winfo_exists():
            return
        try:
            if hasattr(self, 'watch_reconvert'):
                self.watch_reconvert()          # a reconversion asked from the room: checked again once it is done
            if hasattr(self, 'watch_stale'):
                self.watch_stale()              # a game of an earlier version reconverted from the room: picked once done
            if self.found is not None and not self.loaded:
                self.games_loaded(*self.found)
                self.addresses_at = self.window.tk.call('clock', 'seconds')
            elif self.loaded:
                self.refresh_addresses()
            controller = self.controller
            if controller is not None:
                model = controller.model
                if self.role == 'host' and hasattr(controller, 'recheck_firewall'):
                    controller.recheck_firewall()      # a firewall read as blocking is read again while the room is open
                if model.version != self.version:
                    self.version = model.version
                    self.model_changed(model)
                elif self.current == 'lobby' and model.link:
                    self.draw_link()            # the delay comes from the worker's status, not from an event
                    self.draw_turns()           # so does who holds the controls in turns
                elif self.role == 'guest' and model.room == 'connecting' and self.joined_at is not None:
                    if self.window.tk.call('clock', 'seconds') - self.joined_at > JOIN_WAIT_S:
                        self.room_failed('', 'unreachable')
        finally:
            tk_later.later(self.window, POLL_MS, self.poll)

    def model_changed(self, model):
        with model.lock:
            room, code, detail = model.room, model.room_code, model.room_detail
        if room == 'error':
            self.room_failed(detail, code)
            return
        if room in ('open', 'joined') and self.current != 'lobby':
            self.show('lobby')
            if self.role == 'host' and getattr(self, 'pending_pick', None) is not None:
                self.pick(self.pending_pick)
                self.pending_pick = None
        if room in ('host_gone', 'closed') and self.role == 'guest':
            self.room_failed(detail, code if room == 'host_gone' else 'closed', gone=True)
            return
        if self.current == 'lobby':
            self.draw_lobby(model)
        if self.role == 'host':
            self.publish_draw()

    # ---- leaving and closing ----

    def ask_leave(self):
        if messagebox.askyesno(self.tr('mp_title'), self.tr('mp_ask_leave_host' if self.role == 'host' else 'mp_ask_leave'),
                               parent=self.window):
            self.leave_room()
            self.show('entry')

    def ask_close(self, app_closing=False):
        """Leave the room first, once the player said yes. `app_closing`: the converter itself is closing (its X), and the
        question says so: « Close the room? » alone read as closing this window only (Arthur, 8 Dec 2026: he went on to the
        closing card's « Recompile, then close » and the converter closed)."""
        if app_closing:
            key = 'mp_ask_close_app_host' if self.role == 'host' else 'mp_ask_close_app'
        else:
            key = 'mp_ask_leave_host' if self.role == 'host' else 'mp_ask_leave'
        if self.role is not None and not messagebox.askyesno(self.tr('mp_title'), self.tr(key), parent=self.window):
            return False
        self.close()
        return True

    def close(self):
        if self.closing:
            return
        self.closing = True
        self.leave_room()
        self.online_close()
        try:
            self.window.destroy()
        except tk.TclError:
            pass
