"""« Online games » (M2, Arthur's go of 7 December 2026): the window's side of the online list. Contract:
.build/next-version/M2-contract.md, draft 5 (approved by the lead on 7 December); the requests are netplay/online_rooms'.

`OnlineService` belongs to the Multiplayer window: one thread steps the list's reader, this PC's published room and its one
ask, each at the pace the site gives (netplay/online_rooms). The list is read only while the « Online games » page is shown
and the window is not minimised; a published room lives while the window's Internet room is open and has something to offer.

`MultiplayerOnline` is the « Online games » page and the « Publish » card of an Internet room's lobby:
* the page: the open rooms (console, game, players, mode, host, and for a Public room its ping and spectators), « Only my
  games » (matched on this PC's own exports by machine and dump), a console filter, « Ask to play » and, for a Public room,
  « Watch ». An accepted ask joins the room as a pasted key would, under the account's pseudonym;
* the card: « Publish in the online list », off by default and greyed with the reason while the room is not reachable or
  this converter is not signed in; « On request » (the default: the address goes only to the players accepted) or
  « Public » (the address is in the list, visible to anyone who reads it); an optional max ping; spectators in Public;
* the host is asked « Lucas asks to play » and answers by name (accept, refuse, or refuse and block that account); in Public
  a watch ask is answered alone while a watch slot is free. Each accepted ask gets its own pass, sealed with the room's key
  for that asker alone: the room names the member by the asking account's pseudonym and, for a watch ask, lets it watch
  only, until the host invites it to play (netplay/lan_online, review B4). An account the host blocked is refused without
  a question; the room is then published again at once with the new block list (online_rooms: a change of what a publish
  says withdraws and republishes the room).

Nothing from the site is shown but the pseudonym and the game's name, as plain text, after online_list's filter. Threads write
plain attributes; Tk reads them in its own timer. Nothing here changes a firewall or a system setting.
"""
from __future__ import annotations

import secrets
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk

from . import tk_later
from .themes import PALETTE as COLORS

STEP_SECONDS = 0.5
DRAW_MS = 500
PINGS_AT_ONCE = 16                  # Public rooms probed in one round, one probe per address (review S5)
REACHABLE = ('upnp', 'ipv6', 'typed', 'site')
REACHABLE_IPV4 = ('upnp', 'typed', 'site')       # Public needs an IPv4 route (contract §9): the list gives IPv4 addresses only
PENDING_WATCH = 300.0               # seconds a watch ask, answered yes, counts against the free watch slots until it arrives
BLOCKED_KEPT = 150                  # online_list.MAX_BLOCKED
NEEDS = {'forward_needed': 'mp_publish_need_port', 'cgnat': 'mp_publish_need_cgnat', 'probing': 'mp_publish_need_wait',
         'waiting': 'mp_publish_need_wait', None: 'mp_publish_need_wait'}
ASK_WORDS = {'accepted': 'mp_online_accepted', 'expired': 'mp_online_expired', 'cancelled': 'mp_online_cancelled'}
REFUSED_WORDS = {'full': 'mp_online_refused_full', 'closed': 'mp_online_refused', 'refused': 'mp_online_refused'}
FAILED_WORDS = {'sign_in': 'mp_online_sign_in', 'blocked': 'mp_online_blocked', 'room_full': 'mp_online_room_full',
                'watch_closed': 'mp_online_watch_closed', 'room_gone': 'mp_online_gone', 'unreadable': 'mp_online_unreadable',
                'busy': 'mp_online_busy', 'outdated': 'mp_online_newer', 'paused': 'mp_online_paused',
                'closed': 'mp_online_closed'}
PUBLISH_WORDS = {'sign_in': 'mp_publish_need_account', 'outdated': 'mp_online_newer', 'lost': 'mp_publish_lost',
                 'refused': 'mp_publish_refused', 'paused': 'mp_publish_paused'}


class OnlineService:
    """The list, this PC's published room and its ask, stepped on one thread (`STEP_SECONDS`)."""

    def __init__(self, site=None, public_site=None, clock=time.monotonic):
        from .netplay import online_rooms
        self.rooms = online_rooms
        self.site = site or online_rooms.Site()
        # The list's reader carries no token; it holds the same Retry-After as the calls (review B1: a floor for every kind)
        self.reader = online_rooms.ListReader(public_site or online_rooms.Site(token=lambda: None, floor=self.site.floor))
        self.listing = None
        self.flow = None
        self.shown = False                  # the page is in front and the window is not minimised
        self.clock = clock
        self.stop_event = threading.Event()
        self.thread = None
        self.lock = threading.Lock()
        self.asks = []                      # asks heard by the listing's thread, taken by the window
        self.pings = {}                     # room id -> ms of a Public room's probe

    def start(self) -> None:
        if self.thread is None:
            self.thread = threading.Thread(target=self.run, name='online-list', daemon=True)
            self.thread.start()

    def run(self) -> None:
        while not self.stop_event.wait(STEP_SECONDS):
            now = self.clock()
            for step in (lambda: self.reader.step(now, self.shown),
                         lambda: self.listing is not None and self.listing.step(now),
                         lambda: self.flow is not None and self.flow.step(now)):
                try:
                    step()
                except Exception:           # a bug here never ends the thread: the list and the room go on
                    pass

    def publish(self, describe) -> None:
        with self.lock:
            if self.listing is None:
                self.listing = self.rooms.HostListing(self.site, describe, self._heard)
            self.listing.describe = describe
            self.listing.start()

    def unpublish(self) -> None:
        listing = self.listing
        if listing is not None:
            listing.stop()

    def _heard(self, ask) -> None:
        with self.lock:
            self.asks.append(ask)

    def take_asks(self) -> list:
        with self.lock:
            asks, self.asks = self.asks, []
        return asks

    def ask(self, room, role: str) -> None:
        if self.flow is not None:
            self.flow.cancel()
        self.flow = self.rooms.AskFlow(self.site, room, role, secrets.token_bytes(32), time.time)

    def close(self) -> None:
        """The window closes (or the converter exits): the room withdrawn once (2 s, no retry; this waits for it, so that the
        converter does not end before it left: review S2), the ask forgotten, the thread ended."""
        self.stop_event.set()
        if self.flow is not None:
            self.flow.cancel()
        listing = self.listing
        if listing is not None and (listing.room is not None or listing.publish.busy):
            thread = threading.Thread(target=listing.withdraw_now, name='online-withdraw', daemon=True)
            thread.start()
            thread.join(self.rooms.EXIT_TIMEOUT + 0.5)

    def sign_out(self) -> None:
        """The account signs out: the room withdrawn with the token while it still exists (call it before the token goes;
        it waits at most 2 s), the ask forgotten. A new publish after a new sign-in starts afresh."""
        if self.flow is not None:
            self.flow.cancel()
        listing, self.listing = self.listing, None
        if listing is not None:
            listing.withdraw_now()


def measure_ping(address, timeout: float = 1.0) -> int | None:
    """One probe of a Public room's port (netplay/ping_probe): the round trip in ms, or None."""
    import socket
    from .netplay import ping_probe
    nonce = secrets.token_bytes(ping_probe.NONCE_SIZE)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(timeout)
            started = time.monotonic()
            sock.sendto(ping_probe.probe(nonce), address)
            while True:
                data, source = sock.recvfrom(64)
                if source[0] == address[0] and ping_probe.is_echo(data, nonce):
                    return max(1, int((time.monotonic() - started) * 1000))
    except OSError:
        return None


class MultiplayerOnline:
    """The window's « Online games » page and the lobby's « Publish » card (a part of MultiplayerWindow)."""

    online = None                           # the OnlineService, made when the page or the card first needs it
    online_rows = ()
    online_drawn = None
    online_pinging = False
    online_ping_at = 0.0
    online_pending_watch = ()               # when each watch ask answered yes was answered (PENDING_WATCH)
    online_ping_round = 0
    online_pass = None                      # (the key, the pass) of an accepted ask, for join_room
    publish_snapshot = None                 # the card's choices, copied on Tk's thread for the listing's thread

    # ---- the service ----

    def online_service(self) -> OnlineService:
        if self.online is None:
            self.online = OnlineService()
            self.online.start()
            tk_later.later(self.window, DRAW_MS, self.online_poll)
        return self.online

    def online_close(self) -> None:
        if self.online is not None:
            self.online.close()

    # ---- the page ----

    def build_online(self):
        page = self.page('online')
        self.head(page, 'mp_online_card')
        self.label(page, 'mp_online_note', muted=True, wrap=840).pack(anchor='w', pady=(4, 8))
        filters = tk.Frame(page, bg=self.page_bg())
        filters.pack(fill='x', pady=(0, 8))
        self.online_mine = tk.BooleanVar(value=True)
        ttk.Checkbutton(filters, text=self.tr('mp_online_mine'), variable=self.online_mine, style='MpBg.TCheckbutton',
                        command=self.online_draw).pack(side='left')
        self.online_console = tk.StringVar(value=self.tr('mp_online_console_all'))
        self.online_consoles = ttk.Combobox(filters, textvariable=self.online_console, state='readonly', width=22)
        self.online_consoles.pack(side='left', padx=(12, 0))
        self.online_consoles.bind('<<ComboboxSelected>>', lambda event: self.online_draw())
        card = self.card(page)
        card.pack(fill='both', expand=True)
        self.online_list = tk.Frame(card, bg=self.card_bg())
        self.online_list.pack(fill='both', expand=True)
        self.online_status = self.label(card, text='', muted=True, bg=self.card_bg(), wrap=780)
        self.online_status.pack(anchor='w', pady=(8, 0))
        self.online_try = ttk.Button(card, text=self.tr('mp_online_try'), style='MpSoft.TButton', command=self.online_retry)
        row = self.bottom(page)
        ttk.Button(row, text=self.tr('mp_back'), style='MpGhostBg.TButton', command=self.online_leave).pack(side='left')
        self.online_cancel_button = ttk.Button(row, text=self.tr('mp_online_cancel'), style='MpGhostBg.TButton',
                                               command=self.online_cancel)

    def online_open(self):
        self.online_service()
        self.show('online')
        self.online_drawn = None

    def online_leave(self):
        self.show('entry')

    def online_create(self):
        """« Create » in the Online games cell: the host's page, and the room it opens goes to the list as soon as it can
        (« On request », the card's default). Internet only, as the cell."""
        if self.mode.get() != 'internet':
            return
        self.publish_wanted = True
        self.show('host')

    def online_retry(self):
        self.online_service().reader.retry()

    def online_shown(self) -> bool:
        try:
            return self.current == 'online' and not self.closing and self.window.state() not in ('iconic', 'withdrawn')
        except tk.TclError:
            return False

    def online_poll(self):
        """Tk's thread: what the threads found, drawn; the asks the host answers."""
        if self.closing or self.online is None:
            return
        service = self.online
        service.shown = self.online_shown()
        reader = service.reader
        key = (id(reader.view), reader.closed, reader.stopped, reader.last, self.online_mine.get(), self.online_console.get(),
               tuple(sorted(service.pings.items())), self.online_ask_state())
        if service.shown and key != self.online_drawn:
            self.online_drawn = key
            self.online_draw()
        if service.shown:
            self.online_measure()
        for ask in service.take_asks():
            self.online_heard(ask)
        self.publish_draw()
        tk_later.later(self.window, DRAW_MS, self.online_poll)

    def online_ask_state(self):
        flow = self.online.flow if self.online is not None else None
        return None if flow is None else (flow.state, flow.reason, flow.last)

    def online_owned(self) -> set:
        """(machine, dump SHA-256) of this PC's own exports."""
        owned = set()
        for _entry, game in getattr(self, 'games', None) or ():      # (inventory entry, control.Game), games_loaded
            machine, rom = getattr(game, 'machine', None), getattr(game, 'rom', None)
            if isinstance(machine, str) and isinstance(rom, bytes):
                owned.add((machine, rom.hex()))
        return owned

    def online_visible_rooms(self):
        view = self.online.reader.view if self.online is not None else None
        rooms = list(view.rooms) if view is not None else []
        consoles = sorted({room.system for room in rooms})
        names = [self.tr('mp_online_console_all')] + [self.console_name(system) for system in consoles]
        if list(self.online_consoles.cget('values') or ()) != names:
            self.online_consoles.configure(values=names)
        chosen = self.online_console.get()
        if chosen != names[0]:
            rooms = [room for room in rooms if self.console_name(room.system) == chosen]
        owned = self.online_owned()
        if self.online_mine.get():
            rooms = [room for room in rooms if (room.system, room.identity) in owned]
        pings = self.online.pings if self.online is not None else {}
        rooms.sort(key=lambda room: (pings.get(room.room) is None, pings.get(room.room) or 0, room.age))
        return rooms, owned

    def online_draw(self):
        for child in self.online_list.winfo_children():
            child.destroy()
        reader = self.online.reader
        view = reader.view
        bg = self.card_bg()
        rooms, owned = self.online_visible_rooms()
        for room in rooms:
            self.online_row(room, (room.system, room.identity) in owned, bg)
        status, colour = self.online_status_text(reader, view, rooms)
        self.online_status.configure(text=status, fg=colour)
        if reader.stopped:
            self.online_try.pack(anchor='w', pady=(6, 0))
        else:
            self.online_try.pack_forget()
        flow = self.online.flow
        if flow is not None and flow.state in ('asking', 'waiting'):
            self.online_cancel_button.pack(side='right')
        else:
            self.online_cancel_button.pack_forget()
        self.repaint()

    def online_status_text(self, reader, view, rooms):
        flow = self.online.flow
        if flow is not None:
            host = self.online_name(flow.target.host)
            if flow.state in ('asking', 'waiting'):
                return self.tr('mp_online_waiting', host=host), COLORS['gold_hover']
            if flow.state == 'refused':
                return self.tr(REFUSED_WORDS.get(flow.reason, 'mp_online_refused'), host=host), COLORS['error']
            if flow.state == 'failed':
                return self.tr(FAILED_WORDS.get(flow.last, 'mp_online_failed'), host=host), COLORS['error']
            if flow.state in ASK_WORDS and flow.state != 'accepted':
                return self.tr(ASK_WORDS[flow.state], host=host), COLORS['muted']
        if reader.closed:
            return self.tr('mp_online_closed'), COLORS['muted']
        if reader.stopped:
            return self.tr('mp_online_unreachable'), COLORS['error']
        if view is None:
            return self.tr('mp_online_busy' if reader.last == 'busy' else 'mp_online_loading'), COLORS['muted']
        if view.newer:
            return self.tr('mp_online_newer'), COLORS['muted']
        if view.paused:
            return self.tr('mp_online_paused'), COLORS['muted']
        if view.stale:
            return self.tr('mp_online_stale'), COLORS['muted']
        if not rooms:
            return self.tr('mp_online_empty_mine' if self.online_mine.get() and view.rooms else 'mp_online_empty'), COLORS['muted']
        return '', COLORS['muted']

    def online_row(self, room, mine, bg):
        row = tk.Frame(self.online_list, bg=bg)
        row.pack(fill='x', pady=3)
        self.label(row, text=self.console_name(room.system), muted=True, bg=bg).pack(side='left')
        self.label(row, text='  ' + room.game, bold=True, bg=bg).pack(side='left')
        taken = room.seats_total - room.seats_free
        parts = [self.tr('mp_online_players', taken=taken, seats=room.seats_total), self.tr('mp_online_mode_' + room.mode),
                 self.online_name(room.host)]
        if room.state == 'playing':
            parts.append(self.tr('mp_online_playing'))
        if room.public:
            ping = self.online.pings.get(room.room)
            parts.append(self.tr('mp_online_ping', ms=ping) if ping else self.tr('mp_online_ping_unknown'))
            parts.append(self.tr('mp_online_watching', n=room.watching or 0, max=room.spectators or 0))
        if not mine:
            parts.append(self.tr('mp_online_not_mine'))
        self.label(row, text='   ' + '   ·   '.join(parts), muted=True, bg=bg).pack(side='left')
        busy = self.online.flow is not None and self.online.flow.state in ('asking', 'waiting')
        if room.offers('watch'):
            button = ttk.Button(row, text=self.tr('mp_online_watch'), style='MpSoft.TButton',
                                command=lambda r=room: self.online_ask(r, 'watch'))
            button.pack(side='right', padx=(6, 0))
            if busy or not mine:
                button.state(['disabled'])
        if room.offers('play'):
            button = ttk.Button(row, text=self.tr('mp_online_ask'), style='MpGold.TButton',
                                command=lambda r=room: self.online_ask(r, 'play'))
            button.pack(side='right')
            if busy or not mine:
                button.state(['disabled'])

    def online_measure(self):
        """A Public room's ping, while the page is shown: one probe per address (a list with fifty rooms at one address
        sends one), at most PINGS_AT_ONCE a round, a round at the list's own `refresh` (review S5). The probes stop as soon
        as the page is left or the window minimised; the figures of rooms no longer listed are dropped."""
        service = self.online
        view = service.reader.view if service is not None else None
        now = time.monotonic()
        if view is None or self.online_pinging or now - self.online_ping_at < view.refresh:
            return
        listed = {room.room for room in view.rooms}
        for room in [key for key in service.pings if key not in listed]:
            service.pings.pop(room, None)
        targets = {}
        for room in self.online_visible_rooms()[0]:
            if room.public and room.address:
                targets.setdefault(room.address, []).append(room.room)
        if not targets:
            return
        self.online_pinging, self.online_ping_at = True, now
        pings = service.pings
        order = list(targets.items())           # a different start each round: past PINGS_AT_ONCE, every room gets a turn (F9)
        start = self.online_ping_round % len(order)
        self.online_ping_round += 1
        round_targets = (order[start:] + order[:start])[:PINGS_AT_ONCE]

        def work():
            try:
                for address, rooms in round_targets:
                    if not service.shown:
                        break
                    figure = measure_ping(address)
                    for room in rooms:
                        pings[room] = figure
            finally:
                self.online_pinging = False
        threading.Thread(target=work, name='online-ping', daemon=True).start()

    def online_ask(self, room, role):
        if not self.internet_ok():                  # the Internet warnings come first, as for a pasted key
            self.mode.set('internet')
            self.show('entry')
            return
        self.online_service().ask(room, role)
        self.online_role = role
        self.online_drawn = None
        tk_later.later(self.window, DRAW_MS, self.online_wait)

    def online_cancel(self):
        if self.online is not None and self.online.flow is not None:
            self.online.flow.cancel()
        self.online_drawn = None

    def online_wait(self):
        """An accepted ask: the room is joined as a pasted key would be, under the account's pseudonym."""
        flow = self.online.flow if self.online is not None else None
        if self.closing or flow is None:
            return
        if flow.state in ('asking', 'waiting'):
            tk_later.later(self.window, DRAW_MS, self.online_wait)
            return
        if flow.state == 'accepted' and flow.invitation is not None:
            from .netplay import internet_key
            found = flow.invitation
            ipv4 = next((a for a in found.addresses if ':' not in a), None)
            ipv6 = next((a for a in found.addresses if ':' in a), None)
            key = internet_key.format_key(found.port, found.secret, ipv4=ipv4, ipv6=ipv6, tests=flow.tests)
            # The host's room names this member by the account's pseudonym (the pass says which ask let it in): the name
            # typed on this PC is left as it is (review N7).
            self.online_pass = (key, flow.passcode)
            self.mode.set('internet')
            self.show('join')
            self.join_by.set('key')
            self.invite.set(key)
            self.join_room()
            if self.role != 'guest':            # the join did not start: the room's key does not stay in the field
                self.invite.set('')
                self.online_pass = None

    @staticmethod
    def online_pseudonym() -> str:
        from . import online_account
        current = online_account.account() or {}
        name = current.get('pseudonym')
        return name if isinstance(name, str) else ''

    # ---- the host: publish, and the asks ----

    def build_online_publish(self, parent, after):
        bg = self.card_bg()
        card = self.publish_card = self.card(parent)
        card.pack(fill='x', pady=(10, 0), after=after)
        self.publish_on = tk.BooleanVar(value=False)            # off by default, at every room
        self.publish_box = ttk.Checkbutton(card, text=self.tr('mp_publish'), variable=self.publish_on,
                                           style='MpCard.TCheckbutton', command=self.publish_changed)
        self.publish_box.pack(anchor='w')
        kinds = tk.Frame(card, bg=bg)
        kinds.pack(anchor='w', pady=(4, 0))
        self.publish_kind = tk.StringVar(value='on_request')
        for kind, key in (('on_request', 'mp_publish_request'), ('public', 'mp_publish_public')):
            ttk.Radiobutton(kinds, text=self.tr(key), value=kind, variable=self.publish_kind, style='MpCard.TRadiobutton',
                            command=self.publish_kind_changed).pack(side='left', padx=(0, 10))
        options = tk.Frame(card, bg=bg)                         # one choice a line: nothing cut off at the column's width
        options.pack(anchor='w', fill='x', pady=(4, 0))
        self.label(options, 'mp_publish_max_ping', muted=True, size=9, bg=bg).pack(side='left')
        self.publish_ping = tk.StringVar()
        ttk.Entry(options, textvariable=self.publish_ping, width=6).pack(side='left', padx=(6, 0))
        self.publish_watch = tk.BooleanVar(value=True)
        self.publish_watch_box = ttk.Checkbutton(card, text=self.tr('mp_publish_spectators'), variable=self.publish_watch,
                                                 style='MpCard.TCheckbutton')
        self.publish_watch_box.pack(anchor='w', pady=(4, 0))
        self.publish_note = self.label(card, text='', muted=True, size=9, bg=bg, wrap=240)
        self.publish_note.pack(anchor='w', pady=(4, 0))
        tk_later.follow(self.window, self.publish_ping, lambda *unused: self.publish_apply())
        tk_later.follow(self.window, self.publish_watch, lambda *unused: self.publish_apply())
        self.publish_kind_changed()

    def publish_kind_changed(self):
        public = self.publish_kind.get() == 'public'
        if public and self.publish_on.get() and not messagebox.askyesno(
                self.tr('mp_publish'), self.tr('mp_publish_note_public'), parent=self.window, default='no'):
            self.publish_kind.set('on_request')
            public = False
        self.publish_watch_box.state(['!disabled'] if public else ['disabled'])
        self.publish_apply()

    def publish_reason(self, model) -> str | None:
        """Why this room cannot be published, as an interface key; None when it can. Public needs an IPv4 route: the list
        gives IPv4 addresses only, so a room reachable over IPv6 alone is offered « On request » (review S1)."""
        if self.role != 'host' or model is None or not model.internet or model.room != 'open':
            return 'mp_publish_need_internet'
        if not self.online_pseudonym():
            return 'mp_publish_need_account'
        if model.firewall == 'blocked':
            return 'mp_publish_need_firewall'
        if model.reach not in REACHABLE or not model.key:
            return NEEDS.get(model.reach, 'mp_publish_need_wait')
        if self.publish_kind.get() == 'public' and not self.publish_ipv4(model):
            return 'mp_publish_need_ipv4'
        return None

    @staticmethod
    def publish_ipv4(model) -> bool:
        public = getattr(model, 'public', None)
        return model.reach in REACHABLE_IPV4 and isinstance(public, str) and bool(public) and ':' not in public

    def publish_changed(self):
        if self.publish_on.get() and self.publish_kind.get() == 'public' and not messagebox.askyesno(
                self.tr('mp_publish'), self.tr('mp_publish_note_public'), parent=self.window, default='no'):
            self.publish_on.set(False)
        self.publish_apply()

    def publish_ping_ms(self):
        text = self.publish_ping.get().strip()
        return int(text) if text.isdigit() and 10 <= int(text) <= 1000 else None

    def publish_apply(self):
        """The box, the kind, the max ping and the spectators, told to the service and to the room."""
        controller = self.controller
        model = controller.model if controller is not None else None
        on = self.publish_copy(model)
        public = on and self.publish_kind.get() == 'public'
        worker = getattr(controller, 'worker', None)
        if worker is not None and self.role == 'host':
            worker.call('online_probes', on=public)
            worker.call('online_max_ping', ms=self.publish_ping_ms() if on else None)
        if on:
            self.online_service().publish(self.publish_describe)
        elif self.online is not None:
            self.online.unpublish()

    def publish_copy(self, model) -> bool:
        """The card's choices, read on Tk's thread into `publish_snapshot`, the only thing the listing's thread reads
        (publish_describe); True when the room is to be listed."""
        on = bool(self.publish_on.get()) and self.publish_reason(model) is None
        self.publish_snapshot = {'on': on, 'public': self.publish_kind.get() == 'public', 'watch': bool(self.publish_watch.get()),
                                 'ping': self.publish_ping_ms(), 'late': bool(getattr(self, 'late_view', {}).get('offered')),
                                 'blocked': self.online_blocked(), 'pending': self.online_pending()}
        return on

    def publish_describe(self):
        """The room as the list shows it, read on the listing's thread; None when it has nothing to offer."""
        controller, choices = self.controller, self.publish_snapshot
        if controller is None or self.closing or not choices or not choices['on']:
            return None
        model = controller.model
        with model.lock:
            game, players, seats_max, phase = model.game, list(model.players), model.seats_max, model.phase
            vacant, address, internet = model.vacant, model.address, model.internet
        if not game or not internet:
            return None                     # a Local room is never listed, whatever the card said (Arthur, 7 Dec 2026)
        seats = max(2, min(4, int(game.get('seats_max') or seats_max or 2)))
        guests = [p for p in players if p.get('guest')]
        watching = sum(1 for p in guests if p.get('role') == 'watching')
        playing = 1 + sum(1 for p in guests if p.get('role') != 'watching' and (phase == 'lobby' or p.get('in_match')))
        free = max(0, seats - playing) if phase == 'lobby' else vacant
        public = choices['public']
        slots = 8 if public and choices['watch'] else 0
        watching = min(slots, watching + choices.get('pending', 0))     # answered yes, not arrived yet (review N8)
        if free == 0 and watching >= slots:
            return None                     # nothing to offer: the room is withdrawn at once
        converter = '.'.join(str(n) for n in (game.get('converter') or (0, 0, 0))[:3])
        fields = dict(system=game.get('machine', ''), identity=str(game.get('rom', '')), game=str(game.get('title', '')),
                      converter=converter, seats_total=seats, seats_free=min(free, seats - 1), mode='auto', kind='public' if public else 'on_request',
                      late=choices['late'], state='lobby' if phase == 'lobby' else 'playing', ping_max_ms=choices['ping'],
                      blocked=choices['blocked'])
        if public:
            fields.update(port=int(address[1]) if address else 0, spectators=slots, watching=min(watching, slots))
        return fields

    def publish_draw(self):
        if not hasattr(self, 'publish_card'):
            return
        controller = self.controller
        model = controller.model if controller is not None else None
        show = self.role == 'host' and model is not None and model.internet
        if not show:
            if self.publish_card.winfo_ismapped():
                self.publish_card.pack_forget()
            return
        if not self.publish_card.winfo_manager():       # hidden once (the room was not an Internet one yet): back under the key
            self.publish_card.pack(fill='x', pady=(10, 0), after=self.invite_card)
        if getattr(self, 'publish_wanted', False):
            self.publish_wanted = False         # opened from « Create »: the box is ticked once, the player can untick it
            self.publish_on.set(True)
        reason = self.publish_reason(model)
        on = self.publish_copy(model)           # a room that stopped being reachable, a late join now offered...
        if on and (self.online is None or self.online.listing is None):
            self.online_service().publish(self.publish_describe)   # signed in again with the box still ticked (F11)
        self.publish_box.state(['disabled'] if reason else ['!disabled'])
        listing = self.online.listing if self.online is not None else None
        if reason:
            text, colour = self.tr(reason), COLORS['muted']
        elif listing is not None and listing.state in PUBLISH_WORDS:
            text, colour = self.tr(PUBLISH_WORDS[listing.state], code=listing.last or ''), COLORS['error']
        elif self.publish_on.get() and listing is not None and listing.room:
            text, colour = self.tr('mp_publish_listed'), COLORS['green']
        else:
            text = self.tr('mp_publish_note_public' if self.publish_kind.get() == 'public' else 'mp_publish_note_request')
            colour = COLORS['muted']
        if self.publish_note.cget('text') != text:
            self.publish_note.configure(text=text, fg=colour)

    def online_heard(self, ask):
        # (Tk's thread: publish_describe reads only the snapshot, so it may be called here too)
        """An ask for this PC's published room. An account the host blocked is refused without a question. A play ask is put
        to the host by name (accept, refuse, refuse and block); in Public a watch ask is answered alone while a watch slot
        is free (an answer without the host's click: the room then guards its seats, lan_online)."""
        listing = self.online.listing if self.online is not None else None
        controller = self.controller
        if listing is None or listing.room is None or controller is None:
            return
        if ask.tag in self.online_blocked():
            self.online_answer(listing, controller, ask, False)
            return
        auto = ask.role == 'watch'
        if auto:
            self.publish_copy(controller.model)
            fields = self.publish_describe()
            accept = bool(fields) and fields.get('kind') == 'public' and fields.get('watching', 0) < fields.get('spectators', 0)
        else:
            choice = self.online_question(self.online_name(ask.name))
            if choice == 'block':
                self.online_block(ask.tag)
            accept = choice == 'accept'
        self.online_answer(listing, controller, ask, accept, auto)

    def online_name(self, name) -> str:
        """A pseudonym from the site as shown: one that draws nothing (online_list.UNNAMED) says so in words."""
        from .netplay import online_list
        return self.tr('mp_online_unnamed') if name == online_list.UNNAMED else name

    def online_question(self, name) -> str:
        """« Lucas asks to play »: 'accept', 'refuse' or 'block' (refuse, and refuse that account from now on)."""
        bg = self.page_bg()
        dialog = tk.Toplevel(self.window)
        dialog.withdraw()                   # placed over the window first, then shown (a mapped one goes back to 0,0)
        dialog.title(self.tr('mp_online_card'))
        dialog.transient(self.window)
        dialog.configure(bg=bg)
        choice = ['refuse']

        def answer(value):
            choice[0] = value
            dialog.destroy()
        self.label(dialog, text=self.tr('mp_online_ask_play', name=name), bg=bg, wrap=380).pack(anchor='w', padx=16, pady=(16, 10))
        row = tk.Frame(dialog, bg=bg)
        row.pack(fill='x', padx=16, pady=(0, 14))
        ttk.Button(row, text=self.tr('mp_online_accept'), style='MpGold.TButton', command=lambda: answer('accept')).pack(side='left')
        ttk.Button(row, text=self.tr('mp_online_refuse'), style='MpSoft.TButton',
                   command=lambda: answer('refuse')).pack(side='left', padx=(8, 0))
        ttk.Button(row, text=self.tr('mp_online_refuse_block'), style='MpGhostBg.TButton',
                   command=lambda: answer('block')).pack(side='left', padx=(8, 0))
        dialog.protocol('WM_DELETE_WINDOW', lambda: answer('refuse'))
        # over the Multiplayer window, as every dialog (Arthur, 7 Dec 2026: it opened at the screen's top left corner)
        from .dialogs import center_dialog
        dialog.update_idletasks()
        center_dialog(dialog, self.window, dialog.winfo_reqwidth(), dialog.winfo_reqheight(), measured=True)
        dialog.deiconify()
        try:
            dialog.grab_set()
        except tk.TclError:
            pass
        self.window.wait_window(dialog)
        return choice[0]

    def online_answer(self, listing, controller, ask, accept, auto=False):
        """The answer to one ask. Accepted: a pass for this ask alone (internet_key.online_payload), told to the room first
        (lan_online.admit, with the account's pseudonym, the role and its tag), then sealed with the room's key for the
        asker's public key."""
        from .netplay import internet_key, online_list
        if not accept:
            listing.answer(ask.ask, online_list.answer_body(accept=False, reason='refused'))
            return
        passcode = secrets.token_bytes(internet_key.PASS_BYTES)
        try:
            payload = internet_key.online_payload(controller.model.key, passcode, controller.model.tests)
        except Exception:
            payload = None
        sealed = online_list.seal_key(listing.room, ask.ask, ask.pubkey, payload, secrets.token_bytes(32)) if payload else None
        worker = getattr(controller, 'worker', None)
        if sealed is None or worker is None:
            listing.answer(ask.ask, online_list.answer_body(accept=False, reason='closed'))
            return
        worker.call('online_admit', **{'pass': passcode.hex()}, pseudonym=self.online_name(ask.name), role=ask.role, tag=ask.tag,
                    auto=auto)       # « (no visible name) » in the roster too (F6)
        if ask.role == 'watch':
            self.online_pending_watch = tuple(self.online_pending_watch) + (time.monotonic(),)
        listing.answer(ask.ask, online_list.answer_body(accept=True, sealed=sealed))

    def online_pending(self) -> int:
        """Watch asks answered yes in the last PENDING_WATCH seconds whose member has not arrived (review N8)."""
        now = time.monotonic()
        recent = tuple(when for when in self.online_pending_watch if now - when < PENDING_WATCH)
        self.online_pending_watch = recent
        controller = self.controller
        arrived = len(getattr(getattr(controller, 'model', None), 'listed', {}) or {}) if controller is not None else 0
        return max(0, len(recent) - arrived)

    # ---- the host's block list (review S4) ----

    def online_blocked(self) -> tuple:
        """The block list as kept: a hand-edited entry that is not a tag is left out, never sent (F13)."""
        from .netplay import online_list
        blocked = getattr(self.app, 'online_blocked', ()) or ()
        return tuple(tag for tag in blocked if online_list._match(tag, online_list.TAG))[-BLOCKED_KEPT:]

    def online_block(self, tag) -> None:
        """Blocks an account (its tag for this host's rooms): asked again, it is refused without a question; the site learns
        it at the room's next publish. Kept in the converter's preferences (the most recent BLOCKED_KEPT)."""
        from .netplay import online_list
        if not online_list._match(tag, online_list.TAG):
            return
        blocked = [item for item in self.online_blocked() if item != tag] + [tag]
        remember = getattr(self.app, 'remember_online_blocked', None)
        if remember is not None:
            remember(blocked[-BLOCKED_KEPT:])
        else:
            self.app.online_blocked = tuple(blocked[-BLOCKED_KEPT:])

    def online_listed(self) -> dict:
        """guest -> tag of the members this room let in from the online list (the host's « Block »)."""
        model = getattr(self.controller, 'model', None) if self.controller is not None else None
        return dict(getattr(model, 'listed', {}) or {})

    def online_block_member(self, guest, name) -> None:
        tag = self.online_listed().get(guest)
        if tag and messagebox.askyesno(self.tr('mp_online_card'), self.tr('mp_online_block_confirm', name=name),
                                       parent=self.window, default='no'):
            self.online_block(tag)

    def invite_to_play(self, guest) -> None:
        """The host invites a member who watches only to play (the lobby's « Invite to play »)."""
        invite = getattr(self.controller, 'invite_to_play', None)
        if invite is not None and self.role == 'host':
            invite(guest)
