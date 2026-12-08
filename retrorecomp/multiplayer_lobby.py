"""The Multiplayer window's lobby (multiplayer_view.py): its cards (game, players, chat, action, invitation,
details), what each button does, and how the room's model is drawn (seats and checks, the light gun's modes, turns of the
shared controls, the link cable). A mixin of `MultiplayerWindow`. Interface module: no game reads it."""

from __future__ import annotations

import sys
import tkinter as tk
from tkinter import messagebox, ttk

from .themes import PALETTE as COLORS
from .dialogs import center_dialog
from .ui_fonts import scaled
from .rounded_ui import RoundButton
from . import tk_later
from .netplay import late_join, seat_map
from .multiplayer_common import (CHAT_MAX, SHARINGS, GUN_MODES, LINK, MODES, CHECKS, BLOCKING_CHECKS, BACKS, NOTICES,
                                 REASONS, ERRORS, PHRASES, FIREWALL_CAUSES, REACH, PATHS, CARD, CARD2, DEEP, BG,
                                 SEAT_COLOURS, STATE_DOTS, open_firewall_settings, handheld, shared_only,
                                 refused_setting, scroll_column)


class MultiplayerLobby:
    """The lobby of `MultiplayerWindow`: Arthur's proposal A (19 Nov 2026)."""

    # ---- the lobby: proposal A ----

    def build_lobby(self):
        page = self.page('lobby')
        room_row, self.room_line = self.head(page, text='')
        # a match that runs: its open seats and spectators, plain muted text beside the title (lobby 7)
        self.late_count = self.label(room_row, text='', muted=True, size=10)
        self.late_count.pack(side='left', padx=(12, 0), pady=(4, 0))
        # the room's notice (« the match is over »...) sits in the title row, between the title and the mode chip: it takes
        # no height from the columns, so the players and the chat stay whole (interface review, 7 Dec 2026); a long one wraps
        # at the room it has there
        # the host's pick converted with a forced standard, said early in the title row (draw_forced): no height taken
        self.forced_row = tk.Frame(room_row, bg=BG)
        self.banner_card = ttk.Frame(room_row, style='MpBanner.TFrame', padding=(12, 5))
        self.banner = tk.Label(self.banner_card, text='', bg=COLORS['selected'], fg=COLORS['text'],
                               font=(self.font, 10, 'bold'), anchor='w', justify='left', wraplength=scaled(page, 360))
        self.banner.pack(fill='x')
        self.banner_card.bind('<Configure>', lambda event: self.banner.configure(
            wraplength=max(scaled(page, 120), event.width - 2 * scaled(page, 12))), add='+')
        # Arthur's room window (7 Dec 2026): the game cell smaller with the round button smaller at its right; the key at
        # the top of the right column; every column scrolls rather than cutting anything off
        columns = self.lobby_columns = tk.Frame(page, bg=BG)
        columns.pack(fill='both', expand=True, pady=(12, 0))
        right = tk.Frame(columns, bg=BG, width=scaled(columns, 300))
        right.pack(side='right', fill='y', padx=(14, 0))
        right.pack_propagate(False)
        ttk.Button(right, text=self.tr('mp_leave'), style='MpGhostBg.TButton', command=self.ask_leave).pack(
            side='bottom', fill='x', pady=(8, 0))
        scroller, column = scroll_column(right, BG)
        scroller.pack(side='top', fill='both', expand=True)
        self.right_scroller = scroller
        left = tk.Frame(columns, bg=BG)
        left.pack(side='left', fill='both', expand=True)
        # The chat is packed first, at the bottom: it always keeps its messages, its entry and Send. A short window takes its
        # height from the game and the players, which scroll (Arthur, 7 Dec 2026: the « match over » notice had squeezed the
        # chat to a strip and cut its entry). At 900 x 740 two players show whole; a third or a fourth scrolls the column,
        # on purpose.
        self.build_chat_card(left)
        scroller, upper = scroll_column(left, BG, max_height=scaled(left, 2000))     # as tall as its content, or scrolls
        scroller.pack(side='top', fill='both')
        self.left_scroller = scroller
        top = tk.Frame(upper, bg=BG)
        top.pack(fill='x')
        action = tk.Frame(top, bg=BG)
        action.pack(side='right', fill='y', padx=(10, 0))
        self.build_action_card(action)
        self.build_game_card(top)
        self.build_players_card(upper)
        self.build_invite_card(column)

    def build_game_card(self, parent):
        card = self.card(parent)
        card.pack(side='left', fill='both', expand=True)
        self.heading(card, 'mp_game').pack(anchor='w')
        row = tk.Frame(card, bg=CARD)
        row.pack(fill='x', pady=(6, 0))
        # the host's: the console, then one of its games (choosing a console alone leaves the room's game as it is)
        self.lobby_console = tk.StringVar()
        self.lobby_console_box = ttk.Combobox(row, textvariable=self.lobby_console, state='readonly', width=16)
        self.lobby_console_box.bind('<<ComboboxSelected>>', lambda event: (self.fill_games(
            self.lobby_game_box, self.lobby_game, self.system_of(self.lobby_console), placeholder=self.tr('mp_pick_game')),
            self.draw_sharing_choice(self.lobby_sharing_buttons, self.lobby_sharing_note, self.lobby_sharing,
                                     self.system_of(self.lobby_console))))
        self.lobby_game = tk.StringVar()
        self.lobby_game_box = ttk.Combobox(row, textvariable=self.lobby_game, state='readonly', width=22)
        self.lobby_game_box.bind('<<ComboboxSelected>>', lambda event: self.pick(
            self.chosen_entry(self.lobby_game, self.lobby_console)))
        self.lobby_game_text = self.label(row, text='', size=13, bold=True, bg=CARD)
        self.game_machine = self.label(row, text='', muted=True, size=9, bg=CARD)
        self.game_row = row
        # the controls: a guest reads them; the host's box is always there (Arthur, 19 Nov 2026: no fold for one setting)
        line = tk.Frame(card, bg=CARD)
        line.pack(fill='x', pady=(6, 0))
        self.lobby_mode_text = self.label(line, text='', muted=True, size=9, bg=CARD)
        self.lobby_mode_text.pack(side='left')
        self.mode_frame = tk.Frame(card, bg=CARD)
        self.label(self.mode_frame, 'mp_sharing', muted=True, bg=CARD).pack(anchor='w')
        choices = tk.Frame(self.mode_frame, bg=CARD)
        choices.pack(anchor='w', fill='x', pady=(2, 0))
        self.lobby_sharing = tk.StringVar(value='per_player')
        self.lobby_sharing_buttons, self.lobby_sharing_note = self.sharing_choice(
            choices, self.lobby_sharing, command=lambda: self.set_sharing(self.lobby_sharing.get()), wrap=scaled(card, 215))
        self.mode_line = line
        # a light-gun game: how its guns are played (gun_modes.py), and the host's own choice for a game the table does not know
        self.gun_frame = tk.Frame(card, bg=CARD)
        self.gun_text = self.label(self.gun_frame, text='', size=10, bold=True, bg=CARD, colour=COLORS['gold_hover'])
        self.gun_text.pack(anchor='w')
        self.gun_choice = tk.Frame(self.gun_frame, bg=CARD)
        self.gun_mode = tk.StringVar(value='turns')
        self.gun_buttons = {}
        for mode in GUN_MODES:
            self.gun_buttons[mode] = ttk.Radiobutton(
                self.gun_choice, text=self.tr('mp_gun_mode_' + mode), value=mode, variable=self.gun_mode,
                style='MpCard.TRadiobutton', command=lambda: self.set_gun_mode(self.gun_mode.get()))
        # why a mode is not offered: the game reads two guns, one gun only, or no pad beside its gun (gun_modes.note)
        self.gun_note = self.label(self.gun_frame, text='', muted=True, size=9, bg=CARD, wrap=560)
        # during a match with shared controls: who holds them (turns), the host's « Give to » and its Everyone / Turns switch
        self.turn_slot = tk.Frame(card, bg=CARD)
        self.turn_slot.pack(side='bottom', fill='x')

        self.turn_row = tk.Frame(self.turn_slot, bg=CARD)
        self.turn_line = self.label(self.turn_row, text='', size=10, bold=True, bg=CARD, colour=COLORS['gold_hover'])
        self.turn_line.pack(anchor='w')
        self.turn_actions = tk.Frame(self.turn_row, bg=CARD)
        self.turn_actions.pack(anchor='w', fill='x', pady=(4, 0))
        self.turn_drawn = None

    def build_players_card(self, parent):
        card = self.card(parent)
        card.pack(fill='x', pady=(10, 0))
        self.players_heading = self.heading(card, 'mp_players')
        self.players_heading.pack(anchor='w', pady=(0, 6))
        # four players and eight spectators do not fit: past about four rows the list scrolls
        scroller, self.seat_box = scroll_column(card, CARD, max_height=scaled(card, 196))
        scroller.pack(fill='x')
        self.seat_rows = []

    def build_chat_card(self, parent):
        card = self.card(parent)
        card.pack(side='bottom', fill='both', expand=True, pady=(10, 0))   # packed first: its own height, always, and the rest
        self.heading(card, 'mp_chat').pack(anchor='w', pady=(0, 6))
        say = tk.Frame(card, bg=CARD)
        say.pack(side='bottom', fill='x', pady=(8, 0))
        self.chat_entry = tk.StringVar()
        tk_later.follow(self.window, self.chat_entry, lambda *unused: self.bound_chat())
        field = self.deep_entry(say, self.chat_entry)
        field.pack(side='left', fill='x', expand=True, padx=(0, 8))
        field.entry.bind('<Return>', lambda event: self.send_chat())
        ttk.Button(say, text=self.tr('mp_send'), style='MpSoft.TButton', command=self.send_chat).pack(side='left')
        box = ttk.Frame(card, style='MpDeep.TFrame', padding=(10, 8))
        box.pack(fill='both', expand=True)
        self.chat_text = tk.Text(box, height=3, width=10, wrap='word', bg=DEEP, fg=COLORS['text'], relief='flat',
                                 font=(self.font, 10), state='disabled', highlightthickness=0, padx=2, pady=2)
        self.chat_text.tag_configure('name', foreground=COLORS['gold_hover'], font=(self.font, 10, 'bold'))
        self.chat_text.tag_configure('note', foreground=COLORS['muted'], font=(self.font, 9, 'italic'))
        self.chat_text.pack(fill='both', expand=True)

    def build_action_card(self, parent):
        card = self.card(parent, padding=(10, 10))
        card.pack(fill='both', expand=True)
        self.ready = tk.BooleanVar()
        # a guest blocked by a video standard: the one click that reconverts its game as the host's (draw_fix)
        self.fix_button = ttk.Button(card, text='', style='MpSoft.TButton')
        # Arthur's pick A (7 Dec 2026): the pixel button, centred in its cell and a bit bigger; the link line at the cell's bottom
        self.action = RoundButton(card, diameter=scaled(card, 132), bg=CARD, font=self.font, caption_width=scaled(card, 190),
                                  command=self.press_action)
        self.action.pack(expand=True)
        # a guest's « Ready automatically »: ready as soon as the host picks a game this PC has (Arthur, 19 Nov 2026),
        # remembered in the converter's preferences
        self.auto_ready = tk.BooleanVar(value=bool(getattr(self.app, 'multiplayer_auto_ready', False)))
        self.auto_readied = None            # the pick (selection, last match) this window already said ready for
        self.auto_ready_box = ttk.Checkbutton(card, text=self.tr('mp_auto_ready'), variable=self.auto_ready,
                                              style='MpCard.TCheckbutton', command=self.auto_ready_changed)
        # a match that runs takes a member (lobby 7): the host keeps seats open (only a proven machine, never a link cable:
        # hidden otherwise, never greyed), a waiting guest asks to play or to watch (the host only sees it)
        self.keep_open = tk.BooleanVar(value=True)
        self.keep_open_offered = False
        self.keep_open_box = ttk.Checkbutton(card, text=self.tr('mp_keep_open'), variable=self.keep_open,
                                             style='MpCard.TCheckbutton', command=lambda: self.draw_lobby(self.controller.model)
                                             if self.controller is not None else None)
        self.ask_row = tk.Frame(card, bg=CARD)
        self.ask_buttons = {}
        for want in ('play', 'watch'):
            self.ask_buttons[want] = ttk.Button(self.ask_row, text=self.tr('mp_ask_' + want), style='MpSoft.TButton',
                                                command=lambda w=want: self.ask_host(w))
        self.late_view = {'vacant': 0, 'watchers': 0, 'notes': set(), 'free': 0, 'offered': False}
        row = tk.Frame(card, bg=CARD)
        row.pack(side='bottom', anchor='w', fill='x', pady=(6, 0))
        self.link_bars = tk.Label(row, bg=CARD)
        self.link_bars.pack(side='left', anchor='n', pady=(2, 0))
        self.link_line = self.label(row, text='', muted=True, size=9, bg=CARD, wrap=170)
        self.link_line.pack(side='left', padx=(6, 0))

    def build_invite_card(self, parent):
        card = self.invite_card = self.card(parent)
        card.pack(fill='x')                     # its top on the game and button cells' tops (Arthur, 7 Dec 2026)
        # the host: the invitation (the LAN text or the Internet key), Copy, the address and code fold
        host = self.invite_host = tk.Frame(card, bg=CARD)
        self.invite_heading = self.heading(host, 'mp_key', icon='shield')
        self.invite_heading.pack(anchor='w')
        box = ttk.Frame(host, style='MpDeep.TFrame', padding=(10, 8))
        box.pack(fill='x', pady=(8, 6))
        self.invite_shown = tk.StringVar()
        tk.Label(box, textvariable=self.invite_shown, bg=DEEP, fg=COLORS['gold_hover'], font=('Consolas', 10, 'bold'),
                 wraplength=scaled(box, 240), justify='left', anchor='w').pack(fill='x')
        row = self.invite_actions = tk.Frame(host, bg=CARD)
        row.pack(fill='x')
        ttk.Button(row, text=self.tr('mp_copy'), style='MpGold.TButton', compound='left', command=self.copy_invitation,
                   image=self.picture('icon', 'copy', COLORS['gold_text'], COLORS['gold'], 14)).pack(side='left')
        self.details_link = self.fold(row, 'mp_by_address', self.toggle_details)
        self.details_link.pack(side='right')
        self.reach_row = tk.Frame(host, bg=CARD)
        self.reach_dot = tk.Label(self.reach_row, bg=CARD)
        self.reach_dot.pack(side='left', anchor='n', pady=(3, 0))
        lines = tk.Frame(self.reach_row, bg=CARD)
        lines.pack(side='left', padx=(6, 0), fill='x')
        self.public_line = self.label(lines, text='', size=9, bold=True, bg=CARD, wrap=240)   # the address found, or not
        self.public_line.pack(anchor='w')
        self.reach_line = self.label(lines, text='', size=9, bg=CARD, wrap=240)
        self.reach_line.pack(anchor='w')
        # the firewall blocks guests (lobby_client's firewall_check, read once the room is open): why, said while it lasts,
        # with the button to Windows' own firewall page (the converter changes nothing there)
        self.firewall_host = tk.Frame(host, bg=CARD)
        self.firewall_line = self.label(self.firewall_host, 'mp_notice_firewall_blocked', size=9, bg=CARD, wrap=240,
                                        colour=COLORS['error'])
        self.firewall_line.pack(anchor='w')
        if sys.platform == 'win32':
            ttk.Button(self.firewall_host, text=self.tr('mp_firewall_open'), style='MpSoft.TButton',
                       command=open_firewall_settings).pack(anchor='w', pady=(6, 0))
        self.build_details(host)
        # a guest: the room's mode and where it is, what happens next
        guest = self.invite_guest = tk.Frame(card, bg=CARD)
        self.heading(guest, 'mp_kind', icon='home').pack(anchor='w')
        self.guest_room = self.label(guest, text='', muted=True, size=9, bg=CARD, wrap=250)
        self.guest_room.pack(anchor='w', pady=(6, 0))
        self.launch_hint = self.label(guest, text='', muted=True, size=9, bg=CARD, wrap=250)
        self.launch_hint.pack(anchor='w', pady=(6, 0))

    def build_details(self, parent):
        """« Address and code »: a small window of its own over the room (the right column has no room for it): the address
        (public on the Internet), a hand-typed one, the port, the code hidden like a password (Show / Copy), the port-forward
        help. Built once, hidden; the link under the invitation shows it."""
        dialog = self.details = tk.Toplevel(self.window)
        dialog.withdraw()
        dialog.title(self.tr('mp_by_address'))
        dialog.configure(bg=BG)
        dialog.transient(self.window)
        dialog.protocol('WM_DELETE_WINDOW', self.toggle_details)
        card = self.card(dialog, padding=18)
        card.pack(fill='both', expand=True, padx=14, pady=14)
        self.heading(card, 'mp_by_address', icon='shield').pack(anchor='w')
        self.detail_address = self.label(card, text='', bg=CARD)
        self.detail_address.pack(anchor='w', pady=(10, 0))
        # typing the address is a fallback: open at once when none was found, else behind a fold
        self.manual_fold = self.fold(card, 'mp_public_other', self.toggle_manual)
        self.manual_open = False
        self.manual_label = self.label(card, 'mp_public_fallback', muted=True, size=9, bg=CARD, wrap=440)
        self.manual_row = tk.Frame(card, bg=CARD)
        self.typed_live = tk.StringVar()
        self.deep_entry(self.manual_row, self.typed_live, width=22, mono=True, hint='203.0.113.7').pack(
            side='left', fill='x', expand=True)
        ttk.Button(self.manual_row, text=self.tr('mp_use'), style='MpSoft.TButton', command=self.use_typed_address).pack(
            side='left', padx=(8, 0))
        code = tk.Frame(card, bg=CARD)
        code.pack(fill='x', pady=(12, 0))
        self.detail_code = self.label(code, text='', bg=CARD, colour=COLORS['text'])
        self.detail_code.configure(font=('Consolas', 11))
        self.detail_code.pack(side='left')
        buttons = tk.Frame(card, bg=CARD)
        buttons.pack(fill='x', pady=(6, 0))
        self.code_toggle = ttk.Button(buttons, text=self.tr('mp_show'), style='MpSoft.TButton', command=self.toggle_code)
        self.code_toggle.pack(side='left')
        ttk.Button(buttons, text=self.tr('mp_copy'), style='MpSoft.TButton', command=self.copy_code).pack(side='left',
                                                                                                         padx=(6, 0))
        self.label(card, 'mp_code_note', muted=True, size=9, bg=CARD, wrap=440).pack(anchor='w', pady=(6, 0))
        self.help_link = self.fold(card, 'mp_port_help', self.toggle_help)
        self.help_text = self.label(card, text='', muted=True, size=9, bg=CARD, wrap=440)
        ttk.Button(dialog, text=self.tr('mp_close'), style='MpGhostBg.TButton', command=self.toggle_details).pack(
            side='bottom', anchor='e', padx=14, pady=(0, 14))

    # ---- the lobby's actions ----

    def press_action(self):
        """The round button: the host's Launch, a guest's Ready (the button refuses a press in its grey or blocked looks)."""
        if self.role == 'host':
            self.launch()
        elif self.role == 'guest':
            self.toggle_ready()

    def toggle_ready(self):
        """Ready: the other state at once (the roster confirms it), the same controller.ready(bool) call."""
        if self.controller is None or self.role != 'guest' or not self.action.pressable:
            return
        self.ready.set(not self.ready.get())
        self.draw_guest_action(phase='lobby', usable=True, check='same')
        self.controller.ready(self.ready.get())

    def auto_ready_changed(self):
        """Remembered at once; ticked in a lobby with a pick this PC has, the guest is ready now."""
        remember = getattr(self.app, 'remember_multiplayer', None)
        if remember is not None:
            remember(auto_ready=self.auto_ready.get())
        if self.auto_ready.get():
            self.auto_readied = None
            self.version = -1                   # the next poll draws the lobby again, and says ready if it can

    def toggle_details(self):
        self.details_open = not self.details_open
        self.fold_state(self.details_link, self.details_open)
        if not self.details_open:
            self.details.withdraw()
        elif not self.hidden:                   # tests build it and read it, never show it
            self.details.update_idletasks()
            center_dialog(self.details, self.window, max(scaled(self.details, 500), self.details.winfo_reqwidth()), self.details.winfo_reqheight(), measured=True)
            self.details.deiconify()
            self.details.lift()

    def fit_details(self):
        """The window of « Address and code » is as tall as its content (the port-forward help, or a longer language, opens it
        up): a fixed 400 px cut the Close button off. Same place, new size."""
        if not self.details_open or self.hidden:
            return
        self.details.update_idletasks()
        self.details.geometry(f'{max(scaled(self.details, 500), self.details.winfo_reqwidth())}x{self.details.winfo_reqheight()}')

    def toggle_help(self):
        self.help_open = not self.help_open
        self.fold_state(self.help_link, self.help_open)
        if self.help_open:
            self.help_text.pack(anchor='w', pady=(4, 0))
        else:
            self.help_text.pack_forget()
        self.fit_details()

    def toggle_code(self):
        self.code_shown = not self.code_shown
        self.code_toggle.configure(text=self.tr('mp_hide' if self.code_shown else 'mp_show'))
        self.draw_details()
        self.fit_details()

    def use_typed_address(self):
        text = self.typed_live.get().strip()
        hook = getattr(self.controller, 'set_public_address', None)
        if text and hook is not None:
            hook(text)

    def bound_chat(self):
        text = self.chat_entry.get()
        if len(text) > CHAT_MAX:
            self.chat_entry.set(text[:CHAT_MAX])

    def clip(self, text):
        self.window.clipboard_clear()
        self.window.clipboard_append(text)

    def copy_invitation(self):
        self.clip(self.invite_shown.get())

    def copy_code(self):
        self.clip(self.room_code_text())

    def pick(self, entry):
        if entry is None or self.controller is None:
            return
        refusal = self.controller.pick(entry)
        if refusal and entry.executable in getattr(self, 'stale_games', ()):
            self.drawn_game, self.version = None, -1
            self.ask_reconvert(entry)
            return
        elif refusal:
            self.note_line(self.tr('mp_pick_refused'))
            self.drawn_game, self.version = None, -1        # the next poll shows the room's game again
            return
        self.draw_forced(entry)

    def forced_of(self, entry):
        """The video standard this PC's export was forced to when it was converted (None: Auto)."""
        from .compiled_games import read_json
        from .simulation_identity import forced_in
        try:
            return forced_in(read_json(entry.report)) if getattr(entry, 'report', None) else None
        except (OSError, ValueError, TypeError):
            return None

    def draw_forced(self, entry):
        """Said early (Arthur, 7 Dec 2026): the host's pick was converted with a forced video standard, in one line under the
        game, with the one click that reconverts it in Auto; nothing when it was converted in Auto."""
        forced = self.forced_of(entry) if entry is not None and getattr(self, 'reconverting', None) is None else None
        for child in self.forced_row.winfo_children():
            child.destroy()
        if not forced:
            self.forced_row.pack_forget()
            return
        self.label(self.forced_row, text=self.tr('mp_forced_note', value=self.option_value(forced)), muted=True, size=9,
                   bg=BG).pack(side='left')
        ttk.Button(self.forced_row, text=self.tr('mp_reconvert_as', value=self.option_value('auto')), style='MpGhostBg.TButton',
                   command=lambda: self.reconvert_entry(entry, None, repick=True)).pack(side='left', padx=(8, 0))
        self.forced_row.pack(side='left', padx=(16, 0))

    def ask_reconvert(self, entry):
        """An export of an earlier version was picked: reconvert it now (only it; the room stays open), then pick it again."""
        if not messagebox.askyesno(self.tr('mp_title'), self.tr('mp_pick_stale_ask', title=entry.title), parent=self.window):
            return
        reconvert = getattr(self.app, 'reconvert_games', None)
        if reconvert is None:
            return
        from pathlib import Path
        report = Path(entry.report) if getattr(entry, 'report', None) else None
        try:
            stamp = report.stat().st_mtime_ns if report is not None else None
        except OSError:
            stamp = None
        self.stale_wait = (report, stamp, entry)
        reconvert([entry])
        self.note_line(self.tr('mp_stale_reconverting', title=entry.title))

    def watch_stale(self):
        """From the window's poll: the export reconverted from the room was written again: the games are read again (it is no
        longer « to reconvert ») and it is picked."""
        waiting = getattr(self, 'stale_wait', None)
        if waiting is None:
            return
        report, stamp, entry = waiting
        try:
            now = report.stat().st_mtime_ns if report is not None else None
        except OSError:
            now = None
        if now is None or now == stamp or getattr(self.app, 'busy', False):
            return
        self.stale_wait = None
        self.stale_games = set(self.stale_games) - {entry.executable}
        self.fill_games(self.lobby_game_box, self.lobby_game, entry.system, entry)
        if self.role == 'host' and self.controller is not None:
            self.pick(entry)

    def set_sharing(self, mode):
        """The host's control mode for the room: one of SHARINGS ('per_player' on a handheld with a cable is its link cable)."""
        if self.controller is not None and mode in MODES:
            self.controller.set_sharing(mode)

    def move_seat(self, guest, target):
        if self.controller is not None and guest and 1 <= target < max(2, self.seats_max):
            self.controller.move(guest, target)

    def send_chat(self):
        text = ' '.join(self.chat_entry.get().split())[:CHAT_MAX]
        if text and self.controller is not None:
            self.controller.say(text)
            self.chat_entry.set('')

    def launch(self):
        if self.controller is None:
            return
        refusal = self.controller.launch({}, need_ready=True, keep_open=self.keep_open_offered and self.keep_open.get())
        if refusal:
            self.note_line(self.tr('mp_launch_refused'))

    def let_in(self, guest):
        if self.controller is not None and self.role == 'host':
            self.controller.let_in(guest)

    def let_watch(self, guest):
        if self.controller is not None and self.role == 'host':
            self.controller.watch(guest)

    def ask_host(self, want):
        """A waiting guest's ask: pressed, the same button withdraws it."""
        if self.controller is None:
            return
        mine = next((p for p in self.controller.model.players if p.get('guest') == self.controller.model.me), {})
        self.controller.ask('none' if mine.get('asked') == want else want)

    def note_line(self, text):
        self.chat_text.configure(state='normal')
        self.chat_text.insert('end', text + '\n', 'note')
        self.chat_text.configure(state='disabled')
        self.chat_text.see('end')

    def phrase(self, number):
        """A ready-made chat phrase (the games' six, RRHK_PHRASE_*) in the window's language, from the games' catalogue."""
        from .i18n import catalog
        english = PHRASES[number - 1]
        language = getattr(self.app, 'language', 'en')
        return english if language == 'en' else catalog(language).get('runtime', {}).get(english, english)

    def option_label(self, name, machine=None):
        """An option of the identity as the player reads it: the video standard, or the label its machine's profile gives it."""
        if name == 'standard':
            return self.tr('mp_option_standard')
        from .systems import ALL_PROFILES
        for profile in ALL_PROFILES:
            if machine in (None, profile.id):
                key = next((key for key in profile.option_keys if key.name == name), None)
                if key is not None:
                    return self.tr(key.label) if key.label else name
        return name

    def option_value(self, value):
        if value is None or value == 'auto':
            return self.tr('mp_value_auto')
        if isinstance(value, bool):                 # a machine's switch: in the window's language, never « True »
            return self.tr('front_end_yes' if value else 'front_end_no')
        return value.upper() if isinstance(value, str) and len(value) <= 5 else str(value)

    def differences_text(self, differs, machine=None, guest_name=None):
        """« Standard vidéo : PAL ici, NTSC chez l'hôte » (a guest's own row), « … chez Lucas » (the host's row of a guest)."""
        key = 'mp_option_differs_guest' if guest_name else 'mp_option_differs_host'
        return '\n'.join(self.tr(key, option=self.option_label(name, machine), here=self.option_value(here),
                                  there=self.option_value(there), name=guest_name or '')
                          for name, here, there in differs)

    def check_text(self, check, detail=None, differs=None, machine=None, guest_name=None):
        """One player's check, worded from the fields (status, reason bits), never from the English log line. `differs`: the
        run options that differ, named (lobby 8), said instead of a bare « (options) »."""
        if check == 'other' and differs:
            from .netplay.lobby_check import R_OPTIONS, reason_names
            reasons = (detail or {}).get('reasons') or 0
            others = [self.tr(REASONS[name]) for name in reason_names(reasons & ~R_OPTIONS) if name in REASONS]
            named = self.differences_text(differs, machine, guest_name)
            return (self.tr('mp_check_other', parts=', '.join(others)) + '\n' + named) if others else named
        if check == 'other':
            from .netplay.lobby_check import reason_names
            names = [self.tr(REASONS[name]) for name in reason_names((detail or {}).get('reasons') or 0) if name in REASONS]
            return self.tr('mp_check_other', parts=', '.join(names)) if names else self.tr('mp_check_other_plain')
        return self.tr('mp_check_' + check) if check in CHECKS else ''

    # ---- drawing the lobby ----

    def draw_lobby(self, model):
        with model.lock:
            players, me, seats_max = [dict(p) for p in model.players], model.me, model.seats_max
            game, sharing, phase, selection = model.game, model.sharing, model.phase, model.selection
            checks = {guest: dict(value) for guest, value in model.checks.items()}
            chat = list(model.chat)
            notices = list(model.notices)
            address, back = model.address, model.last_back
            invite = getattr(model, 'key', None) or model.invitation or self.invitation_text
            errors = list(model.errors)
            matches = [dict(match) for match in model.matches]
            vacant, late_events = getattr(model, 'vacant', 0), list(getattr(model, 'late', ()))
            firewall = getattr(model, 'firewall', None)
            why, network = getattr(model, 'firewall_cause', ''), getattr(model, 'firewall_network', '')
            self.room_fields = {'address': address, 'public': getattr(model, 'public', None),
                                'code': getattr(model, 'code', None), 'reach': getattr(model, 'reach', None),
                                'invitation': model.invitation or self.invitation_text}
        host = self.role == 'host'
        self.phase = phase
        self.seats_max = seats_max
        host_name = next((p.get('name', '') for p in players if p.get('seat', -1) == 0), '')
        self.room_line.configure(text=self.tr('mp_your_room') if host else self.tr('mp_room_joined', host=host_name))
        self.late_view = self.late_state(players, vacant, late_events)
        # a machine that takes nobody during a match (not proven, a link cable): no Let in / Watch / Ask, and the lobby says
        # that a member who arrives plays from the next start
        self.late_view['offered'] = late_join.offers_late_join((game or {}).get('machine'),
                                                               seat_map.BY_NAME.get(sharing, seat_map.LINK))
        parts = []
        if phase == 'playing' and not self.late_view['offered']:
            if any(p.get('role') == 'waiting' for p in players):
                parts.append(self.tr('mp_late_next_start'))
        elif phase == 'playing':
            watchers = self.late_view['watchers']
            if vacant:
                parts.append(self.tr('mp_late_open_one') if vacant == 1 else self.tr('mp_late_open', n=vacant))
            if watchers >= late_join.MAX_WATCHERS:
                parts.append(self.tr('mp_late_full'))
            elif watchers:
                parts.append(self.tr('mp_late_watchers_one') if watchers == 1 else self.tr('mp_late_watchers', n=watchers))
        self.late_count.configure(text=' · '.join(parts))
        self.draw_game(game, sharing, phase, seats_max, host)
        self.draw_gun(game, players, host, phase)
        self.pick_record = game if isinstance(game, dict) else None     # the pick as the room said it (run options...)
        self.draw_seats(players, me, seats_max, checks, host, phase)
        if host:
            self.auto_ready_box.pack_forget()
        elif not self.auto_ready_box.winfo_manager():
            self.auto_ready_box.pack(after=self.action, pady=(4, 0))
        self.draw_fix(host, players, me, checks)
        machine = (game or {}).get('machine')
        self.keep_open_offered = (host and phase == 'lobby'
                                  and late_join.offers_late_join(machine, seat_map.BY_NAME.get(sharing, seat_map.LINK)))
        if self.keep_open_offered and not self.keep_open_box.winfo_manager():
            self.keep_open_box.pack(after=self.action, pady=(4, 0))
        elif not self.keep_open_offered:
            self.keep_open_box.pack_forget()
        mine = next((p for p in players if p.get('guest') == me), {}) if not host else {}
        role = mine.get('role', 'none') if phase != 'lobby' else 'none'
        if role in ('waiting', 'watching') and self.late_view['offered']:
            asked = mine.get('asked', 'none')
            for want, button in self.ask_buttons.items():
                button.pack_forget()
                if want == 'play' or role == 'waiting':
                    button.pack(fill='x', pady=(0, 4))       # stacked: the card is narrow
                    button.state(['pressed'] if asked == want else ['!pressed'])
            if not self.ask_row.winfo_manager():
                self.ask_row.pack(after=self.action, pady=(4, 0), fill='x', padx=20)
        else:
            self.ask_row.pack_forget()
        # the invitation card: the host's key and details, or a guest's room
        if host:
            self.invite_guest.pack_forget()
            self.invite_host.pack(fill='x')
            self.invite_heading.text.configure(text=self.tr('mp_key' if self.room_mode == 'internet' else 'mp_invitation').upper())
            self.invite_shown.set(invite)
            self.draw_details()
            if firewall in ('blocked', 'doubt'):
                words = {'network': self.tr('mp_network_' + network)} if network else {}
                self.firewall_line.configure(text=self.tr(FIREWALL_CAUSES.get(why, 'mp_notice_firewall_blocked'), **words),
                                             fg=COLORS['error' if firewall == 'blocked' else 'gold_hover'])
                self.firewall_host.pack(fill='x', pady=(8, 0))
            else:
                self.firewall_host.pack_forget()
        else:
            self.invite_host.pack_forget()
            self.invite_guest.pack(fill='x')
            where = f'{address[0]}:{address[1]}' if address else ''
            mode = self.tr('mp_mode_' + self.room_mode)
            self.guest_room.configure(text=f'{mode} · {where}' if where else mode)
        self.draw_link()
        self.draw_turns()
        # the room's refusals (a launch that failed, a call refused): one line each in the chat
        from .i18n import STRINGS
        self.chat_text.configure(state='normal')
        for error in errors[self.errors_seen:]:
            code, key, detail = error.get('code'), refused_setting(error.get('detail')), error.get('detail')
            if isinstance(detail, str) and detail.startswith('mp_gun_refused_') and detail in STRINGS:
                line = self.tr(detail)              # a gun mode the game cannot play (gun_modes.refusal), in its own words
            else:
                line = self.refusal_text(key) if key else self.tr('mp_errnote_' + code if code in ERRORS else 'mp_launch_refused')
            self.chat_text.insert('end', line + '\n', 'note')
        self.errors_seen = len(errors)
        # a match a game ended because it refused one of the host's settings: what to change, once per match
        for match in matches:
            key = refused_setting(match.get('detail')) if match.get('outcome') == 'refused' else None
            if key and match.get('match_id') not in self.refusals_seen:
                self.refusals_seen.add(match.get('match_id'))
                self.chat_text.insert('end', self.refusal_text(key) + '\n', 'note')
        last = matches[-1] if matches else {}
        refusal = refused_setting(last.get('detail')) if last.get('outcome') == 'refused' else None
        # the chat: the lines not shown yet, and the notices
        for line in chat[self.chat_seen:] if len(chat) >= self.chat_seen else chat:
            self.chat_text.insert('end', (line.get('name') or '') + ' : ', 'name')
            phrase = line.get('phrase') or 0
            self.chat_text.insert('end', (self.phrase(phrase) if 1 <= phrase <= len(PHRASES) else line.get('text') or '') + '\n')
        self.chat_seen = len(chat)
        for notice in notices[self.notices_seen:]:
            code = notice.get('code')
            if code in NOTICES:
                self.chat_text.insert('end', self.tr('mp_notice_' + code, **(notice.get('words') or {})) + '\n', 'note')
        self.notices_seen = len(notices)
        self.chat_text.configure(state='disabled')
        self.chat_text.see('end')
        # the match: in progress, or how the last one ended
        if role in ('waiting', 'joining', 'watching'):      # a guest during a match it does not play (yet)
            words = {'waiting': 'mp_late_wait_host', 'joining': 'mp_late_joining_you', 'watching': 'mp_late_watching_you'}
            self.show_banner(self.tr(words[role]), COLORS['selected'])
        elif phase in ('launching', 'playing'):
            self.show_banner(self.tr('mp_match_running'), COLORS['selected'])
        elif refusal:
            self.show_banner(self.refusal_text(refusal), COLORS['selected'])
        elif back:
            reason = back.get('reason')
            self.show_banner(self.tr('mp_back_' + reason) if reason in BACKS else self.tr('mp_back_error'), COLORS['selected'])
        else:
            self.banner_card.pack_forget()
        # the round button
        if host:
            self.draw_host_action(players, game, seats_max, phase)
        else:
            mine = next((p for p in players if p.get('guest') == me), {})
            self.ready.set(bool(mine.get('ready')))
            check = mine.get('check')
            # ready automatically: once per pick (and again after each match), never against a « not ready » the player
            # clicked for this pick
            moment = (selection, (back or {}).get('match_id'))
            if mine.get('ready'):
                self.auto_readied = moment
            elif (self.auto_ready.get() and game and phase == 'lobby' and check == 'same' and self.auto_readied != moment
                  and self.controller is not None):
                self.auto_readied = moment
                self.ready.set(True)
                self.controller.ready(True)
            self.draw_guest_action(phase=phase, usable=phase == 'lobby' and check == 'same', check=check,
                                   detail=checks.get(me), watching=phase == 'lobby' and mine.get('role') == 'watching',
                                   differs=self.row_differences(mine, me, me, False, checks))
            self.launch_hint.configure(text=self.tr('mp_wait_host') if phase == 'lobby' else '')

    def show_banner(self, text, colour):
        self.banner.configure(text=text)
        self.banner_card.pack(side='left', fill='x', expand=True, padx=(16, 12))

    def draw_game(self, game, sharing, phase, seats_max, host):
        title = (game or {}).get('title') or self.tr('mp_no_game')
        machine = (game or {}).get('machine')
        self.game_machine.configure(text=self.tr('mp_machine_seats', machine=self.console_name(machine), seats=seats_max)
                                    if machine and seats_max and not host else '')
        if host:
            self.lobby_game_text.pack_forget()
            self.lobby_console_box.pack(anchor='w')         # one above the other: the game cell is narrow (7 Dec 2026)
            self.lobby_game_box.pack(anchor='w', pady=(4, 0))
            # the boxes follow the room's game when it changes, not at every model change: a console chosen in the box
            # stays while the host looks for a game in it
            shown = (game.get('title'), game.get('machine')) if game else None
            if game and shown != self.drawn_game:
                for entry, picked in self.games:
                    if picked.title == game.get('title') and picked.machine == game.get('machine'):
                        self.lobby_console.set(self.console_name(entry.system))
                        self.fill_games(self.lobby_game_box, self.lobby_game, entry.system, entry)
                        break
            self.drawn_game = shown
            for box in (self.lobby_console_box, self.lobby_game_box):
                box.state(['!disabled'] if phase == 'lobby' else ['disabled'])
            # the room says 'link' for « one controller per player » on a handheld with a cable: the same radio button
            self.lobby_sharing.set(sharing if sharing in SHARINGS else 'per_player')
            # the console chosen in the box, while the host looks for one of its games (the PlayStation chosen after a GBA game
            # no longer shows the GBA's cable note: Arthur, 20 Nov 2026)
            chosen = (self.system_of(self.lobby_console) if phase == 'lobby' else None) or machine
            # a light-gun game plays in its gun mode's input mode (gun_modes.py): the three modes are greyed for it
            moved = self.draw_sharing_choice(self.lobby_sharing_buttons, self.lobby_sharing_note, self.lobby_sharing, chosen,
                                             usable=phase == 'lobby' and (game or {}).get('gun_mode', 'none') == 'none')
            if moved and phase == 'lobby' and self.sharing_moved != (game or {}).get('title'):
                self.sharing_moved = (game or {}).get('title')      # once per game: the room plays it shared anyway
                self.set_sharing('everyone')
            self.mode_line.pack_forget()
            if phase == 'lobby':
                self.mode_frame.pack(fill='x', pady=(8, 0), before=self.turn_slot)
            else:                   # in a match the turn row says it and switches it: the chat keeps its room
                self.mode_frame.pack_forget()
        else:
            self.lobby_console_box.pack_forget()
            self.lobby_game_box.pack_forget()
            self.lobby_game_text.configure(text=title)
            self.lobby_game_text.pack(anchor='w')
            self.mode_frame.pack_forget()
            self.mode_line.pack(fill='x', pady=(6, 0))
            shown = 'per_player' if sharing == LINK else sharing
            shown = 'everyone' if shown == 'per_player' and shared_only(machine) else shown
            text = self.tr('mp_sharing') + ' : ' + self.tr('mp_sharing_' + shown) if shown in SHARINGS else ''
            if text and shown == 'per_player' and handheld(machine)[1]:
                text += ' · ' + self.tr('mp_sharing_link')        # « link cable »: how a handheld plays it
            self.lobby_mode_text.configure(text=text)
        self.game_machine.pack(anchor='w', pady=(3, 0))

    def draw_gun(self, game, players, host, phase):
        """A light-gun game: who aims, as the room plays it (one gun turn by turn, a gun and a pad, two guns at once), and the
        host's choice of mode in the lobby; nothing for any other game."""
        mode = (game or {}).get('gun_mode', 'none')
        if mode not in GUN_MODES:
            self.gun_frame.pack_forget()
            return
        names = {p.get('seat'): p.get('name', '') for p in players}

        def seat(number):
            return names.get(number) or f'P{number + 1}'
        text = (self.tr('mp_gun_turns', name=seat(0)) if mode == 'turns' else
                self.tr('mp_gun_and_pad', gun=seat(0), pad=seat(1)) if mode == 'gun_and_pad' else self.tr('mp_gun_two'))
        self.gun_text.configure(text=text)
        if host and phase == 'lobby':
            self.gun_mode.set(mode)
            # only the modes the game can play (gun_modes.choices); a worker before them sends none: the one in force
            offered = [name for name in (game.get('gun_choices') or [mode]) if name in GUN_MODES]
            for name, button in self.gun_buttons.items():
                button.pack_forget()
                if name in offered:
                    button.pack(side='left', padx=(0, 10))
            self.gun_choice.pack(anchor='w', pady=(4, 0))
            note = game.get('gun_note')
            if isinstance(note, str) and note.startswith('mp_gun_note_'):
                self.gun_note.configure(text=self.tr(note))
                self.gun_note.pack(anchor='w', pady=(2, 0), after=self.gun_choice)
            else:
                self.gun_note.pack_forget()
        else:
            self.gun_choice.pack_forget()
            if game.get('gun_note') == 'mp_gun_note_third':      # every seat reads it: it is about one of them, not about the host's choice
                self.gun_note.configure(text=self.tr('mp_gun_note_third'))
                self.gun_note.pack(anchor='w', pady=(2, 0), after=self.gun_text)
            else:
                self.gun_note.pack_forget()
        if not self.gun_frame.winfo_manager():
            self.gun_frame.pack(fill='x', pady=(8, 0), before=self.turn_slot)

    def set_gun_mode(self, mode):
        if self.controller is not None and self.role == 'host':
            self.controller.set_gun_mode(mode)

    def own_answer(self):
        """A guest's latest answer to the current pick (lobby_client.answers), or None."""
        controller = self.controller
        answers = getattr(controller, 'answers', None) if controller is not None else None
        if not answers:
            return None
        record = answers[-1]
        return record if record.get('selection') == getattr(controller.model, 'selection', None) else None

    def row_differences(self, player, guest, me, host, checks):
        """The run options that differ for this row, named: the host compares a guest's answer with its own pick, a guest
        reads its own answer; [] when nothing is known (a converter before lobby 8)."""
        if player.get('check') != 'other':
            return []
        from .netplay import lobby_check
        game = getattr(self, 'pick_record', None) or {}
        if host:
            # « here » is the host's own value: the guest's options stand for « the other side »
            return lobby_check.option_differences((checks.get(guest) or {}).get('run_options') or '', game.get('run_options') or '')
        if guest == me:
            answer = self.own_answer()
            return list((answer or {}).get('differs') or [])
        return []

    def reconvert_choice(self, differs):
        """The standard a « Reconvert » gives this PC's game, as the host's runs (None: no such fix). Only the video standard
        has a one-click fix; another option is said, not changed."""
        if getattr(self, 'reconverting', None) is not None:
            return None
        there = next((there for name, _here, there in differs if name == 'standard'), 'none')
        if there == 'none':
            return None
        from .systems import get_profile
        machine = (getattr(self, 'pick_record', None) or {}).get('machine')
        try:
            modes = get_profile(machine).video_modes
        except (KeyError, ValueError):
            return None
        return there if there in modes else 'auto' if there is None else None

    def draw_fix(self, host, players, me, checks):
        """A guest whose game runs at another video standard than the host's: « Reconvertir en NTSC » under the round
        button (Arthur, 7 Dec 2026), hidden otherwise."""
        mine = next((p for p in players if p.get('guest') == me), {}) if not host else {}
        fix = self.reconvert_choice(self.row_differences(mine, me, me, False, checks)) if mine else None
        if fix is None:
            self.fix_button.pack_forget()
            self.action.set_caption_lines(3)
            return
        self.fix_button.configure(text=self.tr('mp_reconvert_as', value=self.option_value(fix)),
                                  command=lambda value=fix: self.reconvert_like_host(value))
        self.auto_ready_box.pack_forget()           # « ready automatically » cannot act while the game differs
        self.action.set_caption_lines(2)            # the named difference is one or two lines: the button right under it
        if not self.fix_button.winfo_manager():
            self.fix_button.pack(after=self.action, pady=(2, 0))

    def reconvert_like_host(self, standard):
        """This PC's export of the pick, reconverted with the host's standard (only for this game: the Options stay as they
        are); the room checks again by itself once it is done (`watch_reconvert`)."""
        answer = self.own_answer()
        self.reconvert_entry((answer or {}).get('entry'), None if standard == 'auto' else standard)

    def reconvert_entry(self, entry, standard, repick=False):
        """Reconvert one export of this PC with `standard` (None: Auto) for this game only; `repick`: the host's pick, taken
        again once it is done (its identity changed)."""
        reconvert = getattr(self.app, 'reconvert_games', None)
        if entry is None or reconvert is None:
            return
        from pathlib import Path
        report = Path(entry.report) if getattr(entry, 'report', None) else None
        try:
            stamp = report.stat().st_mtime_ns if report is not None else None
        except OSError:
            stamp = None
        self.app.reconvert_standard = {**(getattr(self.app, 'reconvert_standard', None) or {}), entry.identity: standard}
        self.reconverting = (report, stamp, entry if repick else None)
        reconvert([entry])
        self.seats_drawn = None
        self.draw_forced(None)
        self.note_line(self.tr('mp_reconverting'))

    def watch_reconvert(self):
        """From the window's poll: the reconversion asked from the room ended (its report was written again): the pick is
        checked again, as the guest's answer must say the new export."""
        waiting = getattr(self, 'reconverting', None)
        if waiting is None or self.controller is None:
            return
        report, stamp, repick = waiting
        try:
            now = report.stat().st_mtime_ns if report is not None else None
        except OSError:
            now = None
        if now is not None and now != stamp and not getattr(self.app, 'busy', False):
            self.reconverting = None
            self.seats_drawn = None
            if repick is not None:                  # the host: its pick again, with the identity of the new export
                self.pick(repick)
                return
            recheck = getattr(self.controller, 'recheck', None)
            if recheck is not None:
                recheck()

    def draw_seats(self, players, me, seats_max, checks, host, phase):
        """One rounded row per player: a coloured disc, P1.., the name, the check, the state; the host's moves in the fold.
        Built again only when what they show changed (a chat line redrew them all before)."""
        listed = self.online_listed() if host and hasattr(self, 'online_listed') else {}      # let in from the online list
        drawn = repr((players, me, seats_max, checks, host, phase, self.late_view, listed, self.own_answer(),
                      (getattr(self, 'pick_record', None) or {}).get('run_options'), getattr(self, 'reconverting', None)))
        if drawn == self.seats_drawn:
            return
        self.seats_drawn = drawn
        for row in self.seat_rows:
            row.destroy()
        self.seat_rows = []
        # during a match the count is of those who play (a member waiting or watching holds no seat)
        count = len([p for p in players if phase == 'lobby' or p.get('in_match')])
        self.players_heading.text.configure(text=(self.tr('mp_players') + (f'  {count} / {seats_max}' if seats_max else '')).upper())
        ordered = sorted(players, key=lambda p: p.get('seat', 0))
        guests = [p.get('seat', 0) for p in ordered if p.get('seat', 0)]
        for player in ordered:
            seat, guest = player.get('seat', 0), player.get('guest', 0)
            role = player.get('role', 'none') if phase != 'lobby' else 'none'
            if player.get('in_match'):
                state, kind = self.tr('mp_state_playing'), 'playing'
            elif role in ('waiting', 'joining', 'watching'):        # lobby 7: a member during a match it does not play (yet)
                state = self.tr({'waiting': 'mp_late_waiting', 'joining': 'mp_late_joining', 'watching': 'mp_late_watching'}[role])
                if role == 'waiting' and player.get('asked') in ('play', 'watch'):
                    state += ' ' + self.tr('mp_late_asks_' + player['asked'])
                kind = 'waiting'
            elif seat == 0:
                state, kind = self.tr('mp_state_host'), 'host'
            elif phase == 'lobby' and player.get('role') == 'watching':      # let in from the online list to watch only
                state, kind = self.tr('mp_late_watching'), 'waiting'
            elif player.get('check') in BLOCKING_CHECKS:
                state, kind = self.tr('mp_state_waiting'), 'other'
            elif player.get('ready'):
                state, kind = self.tr('mp_state_ready'), 'ready'
            else:
                state, kind = self.tr('mp_state_waiting'), 'waiting'
            differs = self.row_differences(player, guest, me, host, checks)
            machine = (getattr(self, 'pick_record', None) or {}).get('machine')
            check = '' if seat == 0 else self.check_text(player.get('check'), checks.get(guest), differs, machine,
                                                         player.get('name', '') if host else None)
            name = player.get('name', '') + ('  ' + self.tr('mp_you') if guest == me or (host and seat == 0) else '')
            seat_text = ('' if role in ('waiting', 'joining', 'watching') else
                         f'P{seat + 1}' if not seats_max or seat < seats_max else self.tr('mp_seat_spare'))
            row = ttk.Frame(self.seat_box, style='MpSeat.TFrame', padding=(10, 6))
            row.pack(fill='x', pady=2)
            row.values = (seat_text, name, state, check)
            row.key = f'{seat}:{guest}'
            disc = tk.Canvas(row, width=30, height=30, bg=CARD2, highlightthickness=0)
            disc.create_image(15, 15, image=self.picture('avatar', SEAT_COLOURS[seat % len(SEAT_COLOURS)], CARD2, 30))
            disc.create_text(15, 15, text=(player.get('name') or '?')[:1].upper(), fill='#191919', font=(self.font, 11, 'bold'))
            disc.pack(side='left')
            text = tk.Frame(row, bg=CARD2)
            text.pack(side='left', fill='x', expand=True, padx=(10, 0))
            top = tk.Frame(text, bg=CARD2)
            top.pack(anchor='w')
            tk.Label(top, text=seat_text, bg=CARD2, fg=COLORS['muted'], font=(self.font, 9, 'bold')).pack(side='left')
            tk.Label(top, text=name, bg=CARD2, fg=COLORS['text'], font=(self.font, 10, 'bold')).pack(side='left', padx=(6, 0))
            if check:
                tk.Label(text, text=check, bg=CARD2, fg=COLORS['error'] if kind == 'other' else COLORS['muted'],
                         font=(self.font, 9), justify='left', anchor='w', wraplength=scaled(row, 330)).pack(anchor='w')
            chip = tk.Frame(row, bg=CARD2)
            chip.pack(side='right')
            tk.Label(chip, image=self.picture('dot', STATE_DOTS[kind], CARD2, 12), bg=CARD2).pack(side='left')
            tk.Label(chip, text=state, bg=CARD2, fg=COLORS['muted'] if kind == 'waiting' else COLORS['text'],
                     font=(self.font, 9, 'bold')).pack(side='left', padx=(5, 0))
            if role in ('waiting', 'watching') and guest in self.late_view['notes']:
                tk.Label(text, text=self.tr('mp_late_dropped'), bg=CARD2, fg=COLORS['muted'], font=(self.font, 9),
                         anchor='w').pack(anchor='w')
            if host and phase == 'playing' and role in ('waiting', 'watching') and self.late_view['offered'] \
                    and player.get('check') == 'same':        # only a member that holds the game, in the same version
                # the one button that moves into play is gold, « Watch » soft; a button that cannot act is hidden
                actions = tk.Frame(row, bg=CARD2)
                actions.pack(side='right', padx=(0, 10))
                if self.late_view['free'] > 0:
                    ttk.Button(actions, text=self.tr('mp_let_in' if role == 'waiting' else 'mp_invite_play'),
                               style='MpRowGold.TButton', command=lambda g=guest: self.let_in(g)).pack(side='left')
                if role == 'waiting' and self.late_view['watchers'] < late_join.MAX_WATCHERS:
                    ttk.Button(actions, text=self.tr('mp_let_watch'), style='MpRowSoft.TButton',
                               command=lambda g=guest: self.let_watch(g)).pack(side='left', padx=(8, 0))   # two pills, read as two
            if host and guest and (phase == 'lobby' and player.get('role') == 'watching' or guest in listed):
                online = tk.Frame(row, bg=CARD2)          # the online list's members: invite one who watches, block an account
                online.pack(side='right', padx=(0, 10))
                if phase == 'lobby' and player.get('role') == 'watching':
                    ttk.Button(online, text=self.tr('mp_invite_play'), style='MpRowGold.TButton',
                               command=lambda g=guest: self.invite_to_play(g)).pack(side='left')
                if guest in listed:
                    ttk.Button(online, text=self.tr('mp_online_block'), style='MpRowSoft.TButton',
                               command=lambda g=guest, n=player.get('name', ''): self.online_block_member(g, n)).pack(
                        side='left', padx=(8, 0))
            if host and seat and phase == 'lobby' and len(guests) > 1:     # the host's moves, once two guests can swap
                moves = tk.Frame(row, bg=CARD2)
                moves.pack(side='right', padx=(0, 10))
                for icon, step in (('up', -1), ('down', 1)):
                    button = ttk.Button(moves, style='MpSeatButton.TButton', command=lambda g=guest, t=seat + step:
                                        self.move_seat(g, t),
                                        image=self.picture('icon', icon, COLORS['text'], CARD, 12))
                    button.pack(side='left', padx=(0, 2))
                    if (step < 0 and seat <= 1) or (step > 0 and seat >= max(guests)):
                        button.state(['disabled'])
            self.seat_rows.append(row)

    @staticmethod
    def late_state(players, vacant, events):
        """What the rows of a match that runs need: the open seats not being taken, the spectators, and the members whose
        latest let-in did not go through (their muted line, gone at their next change)."""
        joining = sum(1 for p in players if p.get('role') == 'joining')
        watchers = sum(1 for p in players if p.get('role') == 'watching')
        latest = {}
        for event in events:
            latest[event.get('guest')] = event.get('what')
        notes = {guest for guest, what in latest.items() if what in ('dropped', 'refused')}
        return {'vacant': vacant, 'watchers': watchers, 'notes': notes, 'free': max(0, vacant - joining)}

    def seat_values(self):
        """The rows as (seat, name, state, check), in seat order (tests)."""
        return [row.values for row in self.seat_rows]

    def draw_host_action(self, players, game, seats_max, phase):
        # the launch takes the guests who have the game, in seat order, up to the game's seats: those must be ready
        having = sorted((p for p in players if p.get('seat', 0) and p.get('check') == 'same'), key=lambda p: p['seat'])
        having = having[:max(1, seats_max - 1)]
        ready = bool(game) and bool(having) and all(p.get('ready') for p in having) and phase == 'lobby'
        alone = bool(game) and not having and phase == 'lobby' and self.keep_open_offered and self.keep_open.get()
        if phase in ('launching', 'playing'):
            self.action.set(look='grey', icon='play', text=self.tr('mp_state_playing'), caption=self.tr('mp_match_running'))
        elif alone:                 # lobby 7: the host starts alone, a seat kept open for a friend
            self.action.set(look='gold', icon='play', text=self.tr('mp_launch'), caption=self.tr('mp_go_alone_note'))
        elif ready:
            self.action.set(look='gold', icon='play', text=self.tr('mp_launch'), caption=self.tr('mp_go_note'))
        else:
            waiting = [p.get('name', '') for p in having if not p.get('ready')]
            caption = (self.tr('mp_launch_wait_game') if not game else self.tr('mp_launch_wait_guest') if not having
                       else self.tr('mp_wait_for', names=', '.join(waiting)) if waiting else self.tr('mp_launch_wait_ready'))
            self.action.set(look='grey', icon='wait', text=self.tr('mp_launch'), caption=caption)

    def draw_guest_action(self, *, phase, usable, check, detail=None, watching=False, differs=None):
        if watching:                # admitted to watch from the online list (M2): « Ready » waits for the host's invitation
            self.action.set(look='grey', icon='wait', text=self.tr('mp_ready_go'), caption=self.tr('mp_watch_only_note'))
        elif phase in ('launching', 'playing'):
            self.action.set(look='grey', icon='play', text=self.tr('mp_state_playing'), caption=self.tr('mp_match_running'))
        elif check in BLOCKING_CHECKS:
            # an option named (lobby 8): the caption says which and how, right above its « Reconvertir en … »
            caption = (self.differences_text(differs, (getattr(self, 'pick_record', None) or {}).get('machine'))
                       if differs else self.tr('mp_ready_blocked'))
            self.action.set(look='refused', icon='stop', text=self.tr('mp_blocked'), caption=caption)
        elif not usable:
            self.action.set(look='grey', icon='wait', text=self.tr('mp_ready_go'),
                            caption=self.check_text(check, detail, differs, (getattr(self, 'pick_record', None) or {}).get('machine')))
        elif self.ready.get():
            self.action.set(look='green', icon='tick', text=self.tr('mp_ready_on'), caption=self.tr('mp_ready_cancel_note'))
        else:
            self.action.set(look='gold', icon='tick', text=self.tr('mp_ready_go'), caption=self.tr('mp_ready_note'))

    def room_code_text(self):
        """The room's code: the Internet room's own, or the LAN invitation's secret in the same alphabet."""
        fields = getattr(self, 'room_fields', {})
        if fields.get('code'):
            return fields['code']
        from .netplay import invitation
        try:
            return invitation.encode_secret(invitation.parse(fields.get('invitation') or '').secret)
        except (invitation.InvitationError, ValueError, AttributeError):
            return ''

    def draw_details(self):
        fields = getattr(self, 'room_fields', {})
        internet = self.room_mode == 'internet'
        address = fields.get('address')
        port = address[1] if address else ''
        reach = fields.get('reach')
        where = (fields.get('public') or self.public_state(reach)) if internet else (address[0] if address else '-')
        label = self.tr('mp_public_address' if internet else 'mp_address')
        self.detail_address.configure(text=f'{label} : {where}   ·   {self.tr("mp_port")} : {port}')
        code = self.room_code_text()
        self.detail_code.configure(text=self.tr('mp_code') + ' : ' + (code if self.code_shown else '•' * min(len(code), 27)))
        if internet:
            # the field is offered when no address was found (or one was typed); a found one keeps it behind the fold
            missing = not fields.get('public') and reach not in (None, 'probing')
            opened = missing or reach == 'typed' or self.manual_open
            if missing or reach == 'typed':
                self.manual_fold.pack_forget()
            else:
                self.fold_state(self.manual_fold, self.manual_open)
                self.manual_fold.pack(anchor='w', pady=(10, 0), after=self.detail_address)
            if opened:
                self.manual_label.pack(anchor='w', pady=(10, 4), after=self.manual_fold if self.manual_fold.winfo_manager()
                                       else self.detail_address)
                self.manual_row.pack(fill='x', after=self.manual_label)
            else:
                self.manual_label.pack_forget()
                self.manual_row.pack_forget()
            self.help_link.pack(anchor='w', pady=(8, 0))
            lan = address[0] if address else ''      # the address the room listens on, not the first of the PC
            self.help_text.configure(text=self.tr('mp_port_help_text', address=lan, port=port))
            self.public_line.configure(text=f'{label} : {where}')
        else:
            self.manual_fold.pack_forget()
            self.manual_label.pack_forget()
            self.manual_row.pack_forget()
            self.help_link.pack_forget()
            self.help_text.pack_forget()
        if internet:
            # nothing found at all ('waiting' with no address): what to do, not « waiting for players »
            key, colour = (('mp_reach_none', 'gold') if reach == 'waiting' and not fields.get('public') else
                           REACH.get(reach, ('mp_reach_probing', 'muted')))
            self.reach_dot.configure(image=self.picture('dot', COLORS[colour] if colour != 'muted' else COLORS['muted'], CARD, 10))
            self.reach_line.configure(text=self.tr(key, port=port), fg=COLORS['error'] if colour == 'error' else
                                      COLORS['success'] if colour == 'green' else COLORS['gold_hover'] if colour == 'gold'
                                      else COLORS['muted'])
            self.reach_row.pack(fill='x', pady=(8, 0), after=self.invite_actions)
        else:
            self.reach_row.pack_forget()

    def public_state(self, reach):
        """An Internet room's public address not known: still searched, or not found."""
        return self.tr('mp_public_searching' if reach in (None, 'probing') else 'mp_public_not_found')

    def toggle_manual(self):
        self.manual_open = not self.manual_open
        self.draw_details()
        self.fit_details()

    def refusal_text(self, key):
        """What to change when a game refused the host's option `key`: the Neo Geo's AES / MVS system has its own line."""
        return self.tr('mp_refused_system') if key == 'system' else self.tr('mp_refused_setting', setting=key)

    def turn_state(self):
        """(sharing, holder seat, names by seat) of the match in progress: the worker's status (who holds the controls changes
        without a model change) and the names of the launch; None outside a match."""
        controller = self.controller
        if controller is None or getattr(self, 'phase', 'lobby') not in ('launching', 'playing'):
            return None
        status = getattr(getattr(controller, 'worker', None), 'status', None) or {}
        with controller.model.lock:
            launch = dict(getattr(controller.model, 'last_launch', None) or {})
        names = [str(name) for name in (launch.get('names') or [])]
        token = status.get('token')
        return status.get('sharing') or launch.get('sharing'), token if isinstance(token, int) else None, names

    def draw_turns(self):
        """In a match with shared controls: « Holding the controller: Nadia » (or « Your turn ») in turns, and for the host one
        button per other seat to give them, and the switch to Everyone at once / Take turns. Built again only when it changed."""
        state = self.turn_state()
        sharing, holder, names = state if state else (None, None, [])
        host = self.role == 'host'
        drawn = (sharing, holder, tuple(names), host)
        if drawn == self.turn_drawn:
            return
        self.turn_drawn = drawn
        for child in self.turn_actions.winfo_children():
            child.destroy()
        if sharing not in ('everyone', 'turns'):
            self.turn_row.pack_forget()
            return
        self.turn_row.pack(fill='x', pady=(8, 0))
        mine = self.my_seat()
        if sharing == 'turns' and holder is not None and 0 <= holder < len(names):
            self.turn_line.configure(text=self.tr('mp_turn_you') if holder == mine else
                                     self.tr('mp_turn_holder', name=names[holder]))
        else:
            self.turn_line.configure(text=self.tr('mp_sharing_everyone'))
        if not host:
            return
        if sharing == 'turns':
            self.label(self.turn_actions, 'mp_turn_give', muted=True, size=9, bg=CARD).pack(side='left', padx=(0, 6))
            for seat, name in enumerate(names):
                if seat == holder:
                    continue
                ttk.Button(self.turn_actions, text=f'P{seat + 1} {name}', style='MpSoft.TButton',
                           command=lambda to=seat: self.give_turn(to)).pack(side='left', padx=(0, 4))
        switch = 'everyone' if sharing == 'turns' else 'turns'
        ttk.Button(self.turn_actions, text=self.tr('mp_turn_to_' + switch), style='MpSoft.TButton',
                   command=lambda: self.set_share(switch)).pack(side='right')

    def my_seat(self):
        """This PC's seat in the match: the host's 0, a guest's from the roster."""
        if self.role == 'host':
            return 0
        controller = self.controller
        if controller is None:
            return None
        with controller.model.lock:
            me, players = controller.model.me, list(controller.model.players)
        return next((p.get('seat') for p in players if p.get('guest') == me), None)

    def give_turn(self, seat):
        hook = getattr(self.controller, 'pass_token', None)
        if hook is not None:
            hook(seat)

    def set_share(self, mode):
        from .netplay import seat_map
        hook = getattr(self.controller, 'set_share_mode', None)
        if hook is not None:
            hook(seat_map.SHARED_TURNS if mode == 'turns' else seat_map.SHARED_ALL)

    def draw_link(self):
        """« Link: … » from the controller: the tier and cap of the launch, the delay the match applies (None until the
        driver chose it), a slow link the host applied, and the path (LAN, Internet IPv4 or IPv6); bars beside it."""
        link = (self.controller.link() if self.controller is not None else None) or {}
        level = 0
        if link.get('slow'):
            text, level = self.tr('mp_link_slow', frames=link['slow']), 1
        elif link.get('tier') == 'rollback':
            text, level = self.tr('mp_link_rollback', frames=link.get('prediction') or 0), 3
        elif link.get('tier') and link.get('delay') is not None:
            delay = link['delay']
            text, level = self.tr('mp_link_delay', frames=delay), 4 if delay <= 2 else 3 if delay <= 4 else 2
        else:
            text = self.tr('mp_link_unknown')
        path = link.get('path') or (None if self.controller is None else 'lan' if self.room_mode == 'local' else None)
        if path in PATHS:
            text += ' · ' + self.tr('mp_path_' + path)
        if self.link_line.cget('text') != text:
            self.link_line.configure(text=text)
        bars = self.picture('bars', level, COLORS['green'], COLORS['subtle_border'], CARD, 14)
        if self.link_bars.cget('image') != str(bars):
            self.link_bars.configure(image=bars)
