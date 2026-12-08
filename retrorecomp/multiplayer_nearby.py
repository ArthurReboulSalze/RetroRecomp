"""« Visible » and « Nearby » (M1, Arthur's decisions of 6 December 2026): the converter's side of netplay/nearby_transport.

`NearbyService` belongs to the converter's window. While the « Visible » switch beside the Multiplayer button is on, this PC
answers the searches of the PCs on its network and rings when one calls: « Accept Lucas? », with that PC's name and address
(Arthur chose acceptance by name, knowing someone nearby can give the same name). With a Local room open here, yes hands the
caller this room's invitation, sealed for it. With no room, yes tells the caller to wait and opens the Multiplayer window on
the host's page; the room the player opens there is handed over as soon as it is open. The switch is off at every start. A
quiet search every `SEARCH_EVERY_MS` keeps the count on the Multiplayer button.

`MultiplayerNearby` is the window's « Nearby » page: the PCs that answered, a Call button on each, and the addresses added by
hand (Tailscale carries no broadcast). An accepted call joins the room as a pasted invitation would.

Roles (Arthur, 7 December 2026). The call dialog asks « Host » (chosen) or « Join ». Host: the called PC reads « Arthur
invites you to play <game> »; on its yes this PC opens a Local room with that game and sends it to that PC, which joins it by
itself (the usual game and stamp check). Join: « Arthur wants to join your game », on a PC with a game ready (a Local room
open, or a game chosen on the host's page): its yes opens the room there by itself; a PC with none says so to both players.
A no, or no answer, ends the call on both sides; a room opened for a call nobody came into is closed.

Threads write results into plain attributes; Tk reads them in its own timers (`tk_later`), as the rest of the window does.
Nothing here opens a socket itself, changes a firewall or a system setting.
"""
from __future__ import annotations

import secrets
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from . import tk_later
from .themes import PALETTE as COLORS

TICK_MS = 500
NO_GAME_NOTICE_S = 60
SEARCH_EVERY_MS = 20000
FRIENDS_MAX = 16


def _addresses():
    from .netplay import adapters
    return adapters.system_addresses()


def pc_name() -> str:
    import socket
    try:
        return socket.gethostname()
    except OSError:
        return ''


class NearbyService:
    """« Visible » for the converter `app` (its `app.app` is the Tk root, `app.tr` the words)."""

    def __init__(self, app, *, addresses=None, transport=None):
        from .netplay import nearby_transport
        self.app = app
        self.addresses = addresses or _addresses
        self.transport = transport or nearby_transport
        self.visible = None
        self.ident = b''
        self.count = 0
        self.on_count = None                # the badge: told the number of PCs nearby
        self.calls: list = []               # calls heard by the transport's thread, taken by `tick` on Tk's thread
        self.pending = None                 # (call, local address): yes was said, the room is being opened
        self.joining = None                 # a HOST call this PC said yes to: its room is awaited
        self.no_game_told = {}              # calling PC -> when this PC last said « none ready » for it
        self.found_count = None             # the background search's result, taken by `tick`
        self.searching = False
        self.search_at = 0
        self.job = None

    # ---- on and off ----

    def is_on(self) -> bool:
        return self.visible is not None

    def start(self) -> bool:
        """The switch turned on: True when at least one local network listens."""
        if self.visible is not None:
            return True
        self.ident = secrets.token_bytes(4)
        visible = self.transport.Visible(self.presence(), self.calls.append)
        try:
            bound = visible.open(self.addresses())
        except OSError:
            bound = []
        if not bound:
            visible.close()
            return False
        self.visible = visible
        self.search_at = 0
        self.job = tk_later.later(self.app.app, TICK_MS, self.tick)
        return True

    def stop(self) -> None:
        visible, self.visible, self.pending, self.joining = self.visible, None, None, None
        if self.job is not None:
            tk_later.cancel(self.app.app, self.job)
            self.job = None
        if visible is not None:
            threading.Thread(target=visible.close, name='nearby-close', daemon=True).start()
        self.count = 0
        if self.on_count is not None:
            self.on_count(0)

    # ---- what this PC says ----

    def room(self):
        """(model, window) of this PC's Local room as host, open, or (None, window)."""
        window = getattr(self.app, 'multiplayer_window', None)
        if window is None or getattr(window, 'closing', True) or window.role != 'host' or window.controller is None:
            return None, window
        model = window.controller.model
        if model.room != 'open' or model.internet or not model.invitation or not model.address:
            return None, window
        return model, window

    def presence(self):
        """A free PC says no name (« PC » and four letters): the account's pseudonym is never sent by itself. A host says the
        name its room shows, the one its player saw and kept when opening it."""
        from .netplay import nearby
        model, window = self.room()
        if model is None:
            return nearby.Presence(self.ident)
        name = nearby.clean(window.player_name()) if hasattr(window, 'player_name') else ''
        game = model.game or {}
        taken = 1 + sum(1 for player in model.players if player.get('guest') is not None)
        seats = max(model.seats_max, taken)
        state = nearby.MATCH if model.phase not in ('lobby', None) else nearby.ROOM
        return nearby.Presence(self.ident, name, state, int(model.address[1]), str(game.get('machine') or ''),
                               min(taken, seats), seats)

    # ---- Tk's side ----

    def tick(self):
        self.job = None
        visible = self.visible
        if visible is None:
            return
        visible.set_presence(self.presence())
        while self.calls:
            call = self.calls.pop(0)
            if visible.is_ringing(call):           # a call that ended meanwhile is not shown
                self.ask(call)
            if self.visible is None:
                return
        self.hand_over()
        self.take_room()
        if self.found_count is not None:
            self.count, self.found_count = self.found_count, None
            if self.on_count is not None:
                self.on_count(self.count)
        now = self.app.app.tk.call('clock', 'milliseconds')
        if not self.searching and now - self.search_at >= SEARCH_EVERY_MS:
            self.search_at = now
            self.searching = True
            friends = tuple(getattr(self.app, 'nearby_friends', ()) or ())

            def work():
                try:
                    heard = self.transport.search(self.addresses(), friends, own=self.ident)
                except OSError:
                    heard = []
                self.found_count, self.searching = len(heard), False
            threading.Thread(target=work, name='nearby-count', daemon=True).start()
        self.job = tk_later.later(self.app.app, TICK_MS, self.tick)

    def parent(self):
        """Where a call's question shows: over the Multiplayer window when it is open, else over the converter."""
        window = getattr(self.app, 'multiplayer_window', None)
        try:
            if window is not None and not getattr(window, 'closing', True) and window.window.winfo_exists():
                return window.window
        except (AttributeError, tk.TclError):
            pass
        return self.app.app

    @staticmethod
    def ready_game(window):
        """The game this PC is ready to host with no room open: the one chosen on the host's page of an open window."""
        if window is None or getattr(window, 'closing', True) or window.role is not None or not window.loaded:
            return None
        return window.chosen_entry(window.game_choice)

    def answer(self, call, key, **values):
        """The player's yes or no; None when the call ended while the question was open. No is the default: the dialog
        comes when another PC chooses, and a key pressed at that moment must not let it in."""
        tr = self.app.tr
        text = tr(key, name=call.shown_name(), pc=call.pc_name or '?', address=call.source, **values)
        yes = messagebox.askyesno(tr('mp_call_title'), text, parent=self.parent(), default='no')
        visible = self.visible
        if visible is None or not visible.is_ringing(call):
            return None                             # the caller gave up, or the ring ran out, while the question was open
        if not yes:
            visible.refuse(call)
        return yes

    def ask(self, call):
        """A PC calls. It hosts: yes joins its room once it comes. It wants to join: with no game ready here both players
        are told so; yes with a room open hands it over, yes with a game chosen opens the room by itself."""
        from .netplay import nearby
        if call.role == nearby.HOST:
            self.ask_host(call)
            return
        tr = self.app.tr
        model, window = self.room()
        if model is None and self.ready_game(window) is None:
            self.visible.no_game(call)
            # told once a minute per calling PC: the same PC calling again does not stack the same notice
            now = self.app.app.tk.call('clock', 'seconds') if hasattr(self.app.app, 'tk') else 0
            if now - self.no_game_told.get(call.source, -NO_GAME_NOTICE_S) >= NO_GAME_NOTICE_S:
                self.no_game_told[call.source] = now
                messagebox.showinfo(tr('mp_call_title'), tr('mp_call_no_game_here', name=call.shown_name()),
                                    parent=self.parent())
            return
        if not self.answer(call, 'mp_call_ask'):
            return
        visible = self.visible
        model, window = self.room()
        if model is not None:
            if not self.give(call, model):
                messagebox.showinfo(tr('mp_call_title'), tr('mp_call_other_network'), parent=self.parent())
            return
        if self.ready_game(window) is None:         # the game was unchosen, or a room started opening, meanwhile
            visible.no_game(call)
            return
        window = self.app.show_multiplayer()
        try:
            window.mode.set('local')
            window.show('host')
            window.choose_address(visible.call_address(call))
            window.open_room()                      # the room opens by itself; `hand_over` gives it once it is open
        except (AttributeError, tk.TclError):
            pass
        if getattr(window, 'role', None) != 'host':
            visible.no_game(call)                   # it could not open (its page says why): the caller is told at once
            return
        visible.prepare(call)
        self.pending = call
        try:
            window.host_status.configure(text=tr('mp_call_open_room', name=call.shown_name()), fg=COLORS['gold_hover'])
        except (AttributeError, tk.TclError):
            pass

    def ask_host(self, call):
        """A PC invites this one to its game: yes, and its room is joined as soon as it comes."""
        window = getattr(self.app, 'multiplayer_window', None)
        if window is not None and not getattr(window, 'closing', True) and window.role is not None:
            self.visible.drop(call)                 # in a room already: the caller hears no, this PC is not asked
            return
        if not self.answer(call, 'mp_call_ask_host', game=call.game):
            return
        self.visible.accept_host(call)
        self.joining = call
        window = self.app.show_multiplayer()
        try:
            window.mode.set('local')
            window.show('join')
            window.join_status.configure(text=self.app.tr('mp_call_waiting_room', name=call.shown_name()),
                                         fg=COLORS['gold_hover'])
        except (AttributeError, tk.TclError):
            pass

    def take_room(self):
        """The room of a HOST call this PC said yes to: joined as soon as it came; « No answer » when it never does."""
        call, visible = self.joining, self.visible
        if call is None or visible is None:
            return
        found = visible.take_invitation(call)
        if found is None and visible.is_waiting(call):
            return
        self.joining = None
        window = getattr(self.app, 'multiplayer_window', None)
        if window is None or getattr(window, 'closing', True):
            return                                  # the player closed the window: the invitation is not followed
        if found is not None:
            window.nearby_join(found)
            return
        try:
            window.join_status.configure(text=self.app.tr('mp_call_none'), fg=COLORS['muted'])
        except (AttributeError, tk.TclError):
            pass

    def give(self, call, model) -> bool:
        """The room's invitation to the caller, when the room is on the network the call came from."""
        visible = self.visible
        if visible is None:
            return False
        if model.address[0] != visible.call_address(call):
            visible.drop(call)                      # not a refusal: the caller is not counted towards silence
            return False
        return visible.accept(call, model.invitation)

    def hand_over(self):
        """The room asked for by a pending call is open: give it."""
        call = self.pending
        if call is None:
            return
        if self.visible is None or not self.visible.is_ringing(call):
            self.pending = None             # the caller gave up, or the wait ran out
            return
        model, window = self.room()
        if model is None and (window is None or getattr(window, 'closing', True) or window.role is None):
            self.pending = None
            self.visible.drop(call)         # the room failed or was closed: the caller stops waiting
            return
        if model is not None:
            self.pending = None
            if not self.give(call, model):
                messagebox.showinfo(self.app.tr('mp_call_title'), self.app.tr('mp_call_other_network'), parent=self.parent())


class MultiplayerNearby:
    """The window's « Nearby » page (a part of MultiplayerWindow)."""

    nearby_found = None                     # the search's result, taken by `nearby_poll`
    nearby_searching = False
    nearby_call_state = None                # (number, state[, invitation]) of the call under way, taken by `nearby_poll`
    nearby_cancel = None
    nearby_calls = 0                        # numbers the calls: news of an older one is dropped
    nearby_hosting = None                   # the HOST call under way: {'entry', 'address', 'opened', 'text'}

    def build_nearby(self):
        page = self.page('nearby')
        self.head(page, 'mp_nearby_card')
        self.label(page, 'mp_nearby_card_note', muted=True, wrap=840).pack(anchor='w', pady=(4, 10))
        card = self.card(page)
        card.pack(fill='both', expand=True)
        self.nearby_list = tk.Frame(card, bg=self.card_bg())
        self.nearby_list.pack(fill='both', expand=True)
        self.nearby_status = self.label(card, text='', muted=True, bg=self.card_bg(), wrap=780)
        self.nearby_status.pack(anchor='w', pady=(8, 0))
        friends = tk.Frame(page, bg=self.page_bg())
        friends.pack(fill='x', pady=(10, 0))
        self.label(friends, 'mp_nearby_friend', muted=True).pack(side='left')
        self.nearby_friend = tk.StringVar()
        ttk.Entry(friends, textvariable=self.nearby_friend, width=18).pack(side='left', padx=(8, 6))
        ttk.Button(friends, text=self.tr('mp_nearby_add'), style='MpGhostBg.TButton', command=self.nearby_add).pack(side='left')
        row = self.bottom(page)
        ttk.Button(row, text=self.tr('mp_back'), style='MpGhostBg.TButton', command=self.nearby_leave).pack(side='left')
        self.nearby_search_button = ttk.Button(row, text=self.tr('mp_nearby_search'), style='MpGold.TButton',
                                               command=self.nearby_search)
        self.nearby_search_button.pack(side='right')

    def card_bg(self):
        from .multiplayer_common import CARD
        return CARD

    def page_bg(self):
        from .multiplayer_common import BG
        return BG

    def nearby_open(self):
        self.show('nearby')
        self.nearby_search()

    def nearby_leave(self):
        if self.nearby_cancel is not None:
            self.nearby_cancel.set()
        self.nearby_end_hosting()
        self.show('entry')

    def nearby_friends(self):
        return tuple(getattr(self.app, 'nearby_friends', ()) or ())

    def nearby_add(self):
        from .netplay import invitation
        text = self.nearby_friend.get().strip()
        if not invitation.is_lan_address(text):
            self.nearby_status.configure(text=self.tr('mp_nearby_friend_bad'), fg=COLORS['error'])
            return
        friends = [address for address in self.nearby_friends() if address != text] + [text]
        remember = getattr(self.app, 'remember_nearby_friends', None)
        if remember is not None:
            remember(friends[-FRIENDS_MAX:])
        else:
            self.app.nearby_friends = friends[-FRIENDS_MAX:]
        self.nearby_friend.set('')
        self.nearby_search()

    def nearby_search(self):
        from .netplay import nearby_transport
        self.nearby_search_button.state(['disabled'])
        self.nearby_searching = True
        self.nearby_status.configure(text=self.tr('mp_nearby_searching'), fg=COLORS['muted'])
        service = getattr(self.app, 'nearby', None)
        own = service.ident if service is not None and service.is_on() else b''
        friends = self.nearby_friends()

        def work():
            try:
                found = nearby_transport.search(_addresses(), friends, own=own)
            except OSError:
                found = []
            self.nearby_found = found
        self.nearby_found = None
        threading.Thread(target=work, name='nearby-search', daemon=True).start()
        tk_later.later(self.window, 200, self.nearby_poll)

    def nearby_row_text(self, presence):
        from .netplay import nearby
        if presence.state == nearby.FREE:
            return self.tr('mp_nearby_free')
        key = 'mp_nearby_match' if presence.state == nearby.MATCH else 'mp_nearby_room'
        return self.tr(key, machine=self.console_name(presence.machine) if presence.machine else '?',
                       taken=presence.seats_taken, seats=presence.seats)

    def nearby_draw(self, found):
        for child in self.nearby_list.winfo_children():
            child.destroy()
        bg = self.card_bg()
        for address, presence in found:
            row = tk.Frame(self.nearby_list, bg=bg)
            row.pack(fill='x', pady=3)
            self.label(row, text=presence.shown_name(), bold=True, bg=bg).pack(side='left')
            self.label(row, text=f'  {self.nearby_row_text(presence)}   ·   {address}', muted=True, bg=bg).pack(side='left')
            button = ttk.Button(row, text=self.tr('mp_nearby_call'), style='MpGold.TButton',
                                command=lambda a=address, p=presence: self.nearby_call(a, p))
            button.pack(side='right')
        if not found:
            self.nearby_status.configure(text=self.tr('mp_nearby_none'), fg=COLORS['muted'])
        else:
            self.nearby_status.configure(text='')
        self.repaint()

    def nearby_call(self, address, presence):
        """The call dialog: « Host » (chosen) with one of this PC's games, or « Join »; Call places it."""
        from .dialogs import center_dialog
        from .multiplayer_common import CARD
        open_one = getattr(self, 'nearby_dialog', None)
        try:
            if open_one is not None and open_one.winfo_exists():
                open_one.lift()                     # one call dialog at a time: the open one comes forward
                getattr(open_one, 'call_button', open_one).focus_set()
                return open_one
        except tk.TclError:
            pass
        dialog = self.nearby_dialog = tk.Toplevel(self.window)
        dialog.withdraw()                   # placed over the window first, then shown (a mapped one goes back to 0,0)
        dialog.title(self.tr('mp_call_dialog_title', name=presence.shown_name()))
        dialog.configure(bg=CARD)
        dialog.transient(self.window)
        dialog.resizable(False, False)
        box = tk.Frame(dialog, bg=CARD, padx=18, pady=16)
        box.pack(fill='both', expand=True)
        hostable = self.role is None and bool(self.games)
        role = dialog.role = tk.StringVar(value='host' if hostable else 'join')
        console, game = dialog.console, dialog.game = tk.StringVar(), tk.StringVar()
        system = self.system_of(self.console_choice) or (self.console_list[0][0] if self.console_list else None)
        console.set(self.console_name(system) if system else '')
        host = ttk.Radiobutton(box, text=self.tr('mp_call_role_host'), value='host', variable=role, style='MpCard.TRadiobutton')
        host.grid(row=0, column=0, columnspan=2, sticky='w')
        consoles = ttk.Combobox(box, textvariable=console, state='readonly', width=22,
                                values=[name for _system, name in self.console_list])
        games = ttk.Combobox(box, textvariable=game, state='readonly', width=34)
        consoles.grid(row=1, column=0, sticky='w', padx=(22, 6), pady=(4, 2))
        games.grid(row=1, column=1, sticky='w', pady=(4, 2))
        if system:
            self.fill_games(games, game, system, self.chosen_entry(self.game_choice))
        consoles.bind('<<ComboboxSelected>>', lambda event: self.fill_games(games, game, self.system_of(console)))
        note = self.label(box, 'mp_call_no_games', muted=True, size=9, bg=CARD)
        if not hostable:
            host.state(['disabled'])
            note.grid(row=2, column=0, columnspan=2, sticky='w', padx=(22, 0))
        ttk.Radiobutton(box, text=self.tr('mp_call_role_join'), value='join', variable=role,
                        style='MpCard.TRadiobutton').grid(row=3, column=0, columnspan=2, sticky='w', pady=(10, 0))

        bar = tk.Frame(box, bg=CARD)
        bar.grid(row=4, column=0, columnspan=2, sticky='ew', pady=(16, 0))
        call = dialog.call_button = ttk.Button(bar, text=self.tr('mp_nearby_call'), style='MpGold.TButton')

        def draw(*unused):
            hosting = role.get() == 'host'
            for widget in (consoles, games):
                widget.state(['!disabled', 'readonly'] if hosting else ['disabled'])
            # Host with no game picked (a console changed, say): Call is greyed rather than doing nothing
            ready = not hosting or self.chosen_entry(game, console) is not None
            call.state(['!disabled'] if ready else ['disabled'])
        tk_later.follow(call, role, draw)
        tk_later.follow(call, game, draw)
        tk_later.follow(call, console, draw)
        draw()

        def go(event=None):
            entry = self.chosen_entry(game, console) if role.get() == 'host' else None
            if role.get() == 'host' and entry is None:
                return
            dialog.destroy()
            self.nearby_place(address, presence, entry)
        dialog.go = go
        call.configure(command=go)
        ttk.Button(bar, text=self.tr('mp_back'), style='MpSoft.TButton', command=dialog.destroy).pack(side='left')
        call.pack(side='right')
        dialog.bind('<Escape>', lambda event: dialog.destroy())
        dialog.bind('<Return>', go)
        center_dialog(dialog, self.window, *self.nearby_dialog_size(dialog), measured=True)
        dialog.deiconify()
        call.focus_set()                            # Return or Space calls at once; Tab reaches the choices
        try:
            dialog.grab_set()                       # modal, as the window's other small dialogs
        except tk.TclError:
            pass
        return dialog

    @staticmethod
    def nearby_dialog_size(dialog):
        dialog.update_idletasks()
        return dialog.winfo_reqwidth(), dialog.winfo_reqheight()

    def nearby_place(self, address, presence, entry=None):
        """One call at a time: a new one ends the one before (its thread stops at its next turn). `entry`: the game this PC
        hosts (a HOST call), or None to join the called PC."""
        from .netplay import nearby, nearby_transport
        if self.nearby_cancel is not None:
            self.nearby_cancel.set()
        self.nearby_end_hosting()
        cancel = self.nearby_cancel = threading.Event()
        self.nearby_calls += 1
        number = self.nearby_calls
        name = presence.shown_name()
        self.nearby_call_name = name
        self.nearby_status.configure(text=self.tr('mp_call_ringing', name=name), fg=COLORS['muted'])
        self.nearby_call_state = None
        player = self.player_name()
        hosting = self.nearby_hosting = {'entry': entry, 'address': None, 'opened': False, 'text': None} if entry else None

        def heard(state):
            if not cancel.is_set():
                self.nearby_call_state = (number, state)

        def work():
            found = _addresses()
            role, game, machine = nearby.JOIN, '', ''
            if hosting is not None:
                hosting['address'] = nearby_transport.local_address(found, address)
                role, game, machine = nearby.HOST, entry.title, entry.system
            state, room = nearby_transport.call(found, address, player, pc_name(), on_state=heard, cancel=cancel, role=role,
                                                game=game, machine=machine,
                                                room_text=(lambda: hosting['text']) if hosting is not None else None)
            if not cancel.is_set():
                self.nearby_call_state = (number, state, room)
        threading.Thread(target=work, name='nearby-call', daemon=True).start()
        tk_later.later(self.window, 200, self.nearby_poll)

    def nearby_host_room(self):
        """The called PC said yes to this PC's game: its Local room opens, on the network of the call."""
        hosting = self.nearby_hosting
        hosting['opened'] = True
        if self.role is not None:
            return                                  # a room is open or opening here already: it is the one handed over
        entry = hosting['entry']
        self.mode.set('local')
        self.console_choice.set(self.console_name(entry.system))
        self.fill_games(self.game_box, self.game_choice, entry.system, entry)
        self.draw_host_sharing()
        self.choose_address(hosting['address'])
        self.show('host')
        self.open_room()
        if self.role is None and self.nearby_cancel is not None:
            self.nearby_cancel.set()                # the room could not open (its page says why): the call ends

    def nearby_watch_room(self):
        """While a HOST call sends this PC's room: its text once open, and the end of the call once a guest came in."""
        hosting, cancel = self.nearby_hosting, self.nearby_cancel
        controller = self.controller if self.role == 'host' else None
        if controller is None:
            if cancel is not None:
                cancel.set()                        # the room was closed: nothing to send any more
            return
        model = controller.model
        if model.room == 'open' and not model.internet and model.address and model.address[0] == hosting['address']:
            hosting['text'] = model.invitation
        if any(player.get('guest') is not None for player in model.players):
            self.nearby_hosting = None
            if cancel is not None:
                cancel.set()                        # the guest came in: the room has done its work

    def nearby_end_hosting(self, close=False):
        """The HOST call is over. `close`: nobody came, and the room it opened is closed (nothing is left open)."""
        hosting, self.nearby_hosting = self.nearby_hosting, None
        if close and hosting is not None and hosting['opened'] and self.role == 'host' and self.controller is not None:
            model = self.controller.model
            if not any(player.get('guest') is not None for player in model.players):
                self.leave_room()
                self.show('nearby')

    def nearby_poll(self):
        """The search's or the call's news, on Tk's thread."""
        from .netplay import nearby
        if self.closing:
            if self.nearby_cancel is not None:
                self.nearby_cancel.set()        # a call under way ends with the window
            return
        again = False
        if self.nearby_found is not None:
            found, self.nearby_found, self.nearby_searching = self.nearby_found, None, False
            self.nearby_search_button.state(['!disabled'])
            self.nearby_draw(found)
        elif self.nearby_searching:
            again = True
        news = self.nearby_call_state
        if news is not None and news[0] != self.nearby_calls:
            self.nearby_call_state = news = None        # an older call's news
        if news is not None and len(news) == 2 and self.nearby_cancel is not None and self.nearby_cancel.is_set():
            self.nearby_call_state = news = None        # a call ended here (left, or its guest came in): nothing more to say
        if news is not None:
            name = getattr(self, 'nearby_call_name', '')
            news = news[1:]
            state = news[0]
            words = {nearby.RINGING: 'mp_call_ringing', nearby.PREPARING: 'mp_call_preparing', nearby.REFUSED: 'mp_call_refused',
                     nearby.BUSY: 'mp_call_busy', nearby.NO_GAME: 'mp_call_no_game', nearby.ACCEPTED: 'mp_call_opening',
                     None: 'mp_call_none'}
            if len(news) == 2:
                self.nearby_call_state = None
                if state == nearby.ACCEPTED and news[1] is not None:
                    self.nearby_join(news[1])
                else:
                    self.nearby_end_hosting(close=True)
                    self.nearby_status.configure(text=self.tr(words.get(state, 'mp_call_none'), name=name),
                                                 fg=COLORS['muted'])
            else:
                if state == nearby.ACCEPTED and self.nearby_hosting is not None and not self.nearby_hosting['opened']:
                    self.nearby_host_room()
                self.nearby_status.configure(text=self.tr(words.get(state, 'mp_call_ringing'), name=name),
                                             fg=COLORS['muted'])
                again = True
        if self.nearby_hosting is not None and self.nearby_hosting['opened']:
            self.nearby_watch_room()
            again = True
        if again:
            tk_later.later(self.window, 200, self.nearby_poll)

    def nearby_join(self, found):
        """An accepted call: join its room as a pasted invitation would."""
        from .netplay import invitation
        self.mode.set('local')
        self.show('join')
        self.invite.set(invitation.format_invitation(found.address, found.port, found.secret))
        self.join_room()
