"""What the Multiplayer windows share with no interface: the Tk window (multiplayer_view.py and its parts) and the Rust one's
services (ui_bridge_multiplayer.py, ui_bridge_nearby.py) both read the room, the online list and the PCs nearby through these.

* the room: its configs and Internet switch from lobby_client, a machine's handheld flags, the option a game refused, the code
  of the room, the label of a run option, the rows of a match that runs (`late_state`);
* the online list: `OnlineService` (the reader, this PC's published room and its ask, stepped on one thread), a Public room's
  ping (`measure_ping`), why a room cannot be published (`publish_reason`) and what the list says of it (`publish_fields`);
* « Visible »: what this PC says of itself to the PCs nearby (`presence_of`).

No tkinter here (themes, dialogs and widgets stay in the Tk modules): the bridge imports this module without a display."""
from __future__ import annotations

import re
import secrets
import threading
import time

from .game_logs import swallowed

# ---- the room ----

# A game that refused one of the host's options (RRHK_REFUSED_OPTION, its text the option key), as the match driver says it
# (lockstep.py: « the game refused (1): <key> »), in a match_over or a launch event's detail.
REFUSED_OPTION = re.compile(r'the game refused \(1\): (\S+)')


def room_configs():
    """(host_config, guest_config, start, close): lobby_client's (a gallery or a test passes its own)."""
    from .netplay import lobby_client
    return (lobby_client.host_config, lobby_client.guest_config, lobby_client.LobbyController.start,
            lobby_client.LobbyController.close)


def internet_ready():
    """True once the netplay package says its Internet room works (`lobby_client.INTERNET`)."""
    from .netplay import lobby_client
    return getattr(lobby_client, 'INTERNET', False) is True


def handheld(machine):
    """(a handheld, its link proven) for a machine id: a handheld (GB, GG, GBA) has one set of controls (its profile's
    netplay_shared_only); « one console per player » needs its link cable, offered once the profile gives its link seats
    (netplay_link_seats > 0, the multiplayer specialist's LINK_CONTRACT; 0 until it exists)."""
    from .systems import get_profile
    try:
        profile = get_profile(machine)
    except (KeyError, ValueError, TypeError):
        return False, False
    shared = bool(getattr(profile, 'netplay_shared_only', False))
    seats = getattr(profile, 'netplay_link_seats', 0)
    return shared, shared and isinstance(seats, int) and seats > 0


def shared_only(machine):
    """A handheld whose « one console per player » is not offered (its link not proven): input sharing only."""
    shared, link = handheld(machine)
    return shared and not link


def refused_setting(detail):
    """The host's option key a game refused, or None."""
    found = REFUSED_OPTION.search(detail or '')
    return found.group(1) if found else None


def open_firewall_settings():
    """Windows' own firewall page; the converter changes nothing there (the lead's rule). Nothing elsewhere."""
    import subprocess
    import sys
    if sys.platform == 'win32':
        subprocess.Popen(['control.exe', 'firewall.cpl'], creationflags=subprocess.CREATE_NO_WINDOW)


def room_code(fields: dict) -> str:
    """The room's code: the Internet room's own, or the LAN invitation's secret in the same alphabet."""
    if fields.get('code'):
        return fields['code']
    from .netplay import invitation
    try:
        return invitation.encode_secret(invitation.parse(fields.get('invitation') or '').secret)
    except (invitation.InvitationError, ValueError, AttributeError):
        return ''


def option_label(name, machine=None):
    """An option of the identity as the player reads it: ('key', interface key) for the video standard or the label its
    machine's profile gives it, ('text', name) for an option no profile labels."""
    if name == 'standard':
        return 'key', 'mp_option_standard'
    from .machine_cores import LABEL_KEY, identity_label, option_names
    if identity_label(name) is not None:
        return 'text', identity_label(name)
    if name in option_names():
        return 'key', LABEL_KEY               # « Core »: a machine of several cores, on a core that is not its primary one
    from .systems import ALL_PROFILES
    for profile in ALL_PROFILES:
        if machine in (None, profile.id):
            key = next((key for key in profile.option_keys if key.name == name), None)
            if key is not None:
                return ('key', key.label) if key.label else ('text', name)
    return 'text', name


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


def forced_standard(entry):
    """The video standard this PC's export was forced to when it was converted (None: Auto)."""
    from .compiled_games import read_json
    from .simulation_identity import forced_in
    try:
        return forced_in(read_json(entry.report)) if getattr(entry, 'report', None) else None
    except (OSError, ValueError, TypeError):
        return None


def report_stamp(entry):
    """(report path, its modification time) of an export: a reconversion is over once the time changed."""
    from pathlib import Path
    report = Path(entry.report) if getattr(entry, 'report', None) else None
    try:
        return report, report.stat().st_mtime_ns if report is not None else None
    except OSError:
        return report, None


def stamp_now(report):
    try:
        return report.stat().st_mtime_ns if report is not None else None
    except OSError:
        return None


# ---- the online list ----

STEP_SECONDS = 0.5
PINGS_AT_ONCE = 16                  # Public rooms probed in one round, one probe per address (review S5)
# A room is listed once its port is known open: by the box, on the player's word, or by a first guest from the Internet.
REACHABLE = ('upnp', 'typed', 'proven')
REACHABLE6 = ('opened', 'off', 'proven')       # the same over IPv6. A Public room needs the IPv4 one: the site lists IPv4 addresses only
# Watching from the online list, host and guest: off since 1.15.7, until the loaders of a running match are proven against a
# hostile image. The card's choice is kept and the window hides its box (gui/src/mp.rs, LIST_WATCHING: change both together).
LIST_WATCHING = False
PENDING_WATCH = 300.0               # seconds a watch ask, answered yes, counts against the free watch slots until it arrives
BLOCKED_KEPT = 150                  # online_list.MAX_BLOCKED
NEEDS = {'forward_needed': 'mp_publish_need_port', 'site': 'mp_publish_need_port', 'cgnat': 'mp_publish_need_cgnat', 'probing': 'mp_publish_need_wait',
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
        from .game_logs import swallowed
        while not self.stop_event.wait(STEP_SECONDS):
            now = self.clock()
            for step in (lambda: self.reader.step(now, self.shown),
                         lambda: self.listing is not None and self.listing.step(now),
                         lambda: self.flow is not None and self.flow.step(now)):
                try:
                    step()
                except Exception as error:  # a bug here never ends the thread: the list and the room go on
                    swallowed('online list', error)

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


def online_pseudonym() -> str:
    from . import online_account
    current = online_account.account() or {}
    name = current.get('pseudonym')
    return name if isinstance(name, str) else ''


def publish_reason(host: bool, model, public: bool, pseudonym=None) -> str | None:
    """Why this room cannot be published, as an interface key; None when it can."""
    if not host or model is None or not model.internet or model.room != 'open':
        return 'mp_publish_need_internet'
    if not (online_pseudonym() if pseudonym is None else pseudonym):
        return 'mp_publish_need_account'
    if model.firewall == 'blocked':
        return 'mp_publish_need_firewall'
    if model.key and model.reach in REACHABLE:
        return None
    reach6 = getattr(model, 'reach6', None)
    if model.key and reach6 in REACHABLE6:
        return 'mp_publish_need_ipv4' if public else None
    if model.reach == 'cgnat' and reach6 == 'needed':
        return 'mp_publish_need_port6'
    return NEEDS.get(model.reach, 'mp_publish_need_wait')


def ping_ms(text) -> int | None:
    """The card's « max ping » as typed: 10 to 1000 ms, else none."""
    text = str(text or '').strip()
    return int(text) if text.isdigit() and 10 <= int(text) <= 1000 else None


def publish_fields(model, choices) -> dict | None:
    """The room as the list shows it (read on the listing's thread from the card's `choices`, copied on the window's side);
    None when it has nothing to offer."""
    if not choices or not choices.get('on'):
        return None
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
    slots = 8 if LIST_WATCHING and public and choices['watch'] else 0
    watching = min(slots, watching + choices.get('pending', 0))     # answered yes, not arrived yet (review N8)
    if free == 0 and watching >= slots:
        return None                     # nothing to offer: the room is withdrawn at once
    converter = '.'.join(str(n) for n in (game.get('converter') or (0, 0, 0))[:3])
    fields = dict(system=game.get('machine', ''), identity=str(game.get('rom', '')), game=str(game.get('title', '')),
                  converter=converter, seats_total=seats, seats_free=min(free, seats - 1), mode='auto',
                  kind='public' if public else 'on_request', late=choices['late'],
                  state='lobby' if phase == 'lobby' else 'playing', ping_max_ms=choices['ping'], blocked=choices['blocked'])
    if public:
        fields.update(port=int(address[1]) if address else 0, spectators=slots, watching=min(watching, slots))
    return fields


def blocked_tags(blocked) -> tuple:
    """The block list as kept: a hand-edited entry that is not a tag is left out, never sent (F13)."""
    from .netplay import online_list
    return tuple(tag for tag in (blocked or ()) if online_list._match(tag, online_list.TAG))[-BLOCKED_KEPT:]


def with_blocked(blocked, tag) -> tuple | None:
    """The block list with `tag` added last (None: not a tag)."""
    from .netplay import online_list
    if not online_list._match(tag, online_list.TAG):
        return None
    return tuple([item for item in blocked_tags(blocked) if item != tag] + [tag])[-BLOCKED_KEPT:]


def answer_ask(listing, controller, ask, accept, auto, pseudonym) -> bool:
    """The answer to one ask of the online list. Accepted: a pass for this ask alone (internet_key.online_payload), told to
    the room first (lan_online.admit, with the account's pseudonym, the role and its tag), then sealed with the room's key
    for the asker's public key. True when it was accepted."""
    from .netplay import internet_key, online_list
    if not accept:
        listing.answer(ask.ask, online_list.answer_body(accept=False, reason='refused'))
        return False
    passcode = secrets.token_bytes(internet_key.PASS_BYTES)
    try:
        payload = internet_key.online_payload(controller.model.key, passcode, controller.model.tests)
    except Exception as error:
        swallowed('room key payload', error)
        payload = None
    sealed = online_list.seal_key(listing.room, ask.ask, ask.pubkey, payload, secrets.token_bytes(32)) if payload else None
    worker = getattr(controller, 'worker', None)
    if sealed is None or worker is None:
        listing.answer(ask.ask, online_list.answer_body(accept=False, reason='closed'))
        return False
    worker.call('online_admit', **{'pass': passcode.hex()}, pseudonym=pseudonym, role=ask.role, tag=ask.tag, auto=auto)
    listing.answer(ask.ask, online_list.answer_body(accept=True, sealed=sealed))
    return True


def accepted_key(flow) -> str:
    """The room's key an accepted ask brings (joined as a pasted key would be)."""
    from .netplay import internet_key
    found = flow.invitation
    ipv4 = next((a for a in found.addresses if ':' not in a), None)
    ipv6 = next((a for a in found.addresses if ':' in a), None)
    return internet_key.format_key(found.port, found.secret, ipv4=ipv4, ipv6=ipv6, tests=flow.tests)


# ---- « Visible » ----

def pc_name() -> str:
    import socket
    try:
        return socket.gethostname()
    except OSError:
        return ''


def system_addresses():
    from .netplay import adapters
    return adapters.system_addresses()


def presence_of(ident, model, name):
    """What this PC says to the PCs nearby. A free PC says no name (« PC » and four letters): the account's pseudonym is
    never sent by itself. A host (`model` of its open Local room) says the name its room shows."""
    from .netplay import nearby
    if model is None:
        return nearby.Presence(ident)
    game = model.game or {}
    taken = 1 + sum(1 for player in model.players if player.get('guest') is not None)
    seats = max(model.seats_max, taken)
    state = nearby.MATCH if model.phase not in ('lobby', None) else nearby.ROOM
    return nearby.Presence(ident, nearby.clean(name), state, int(model.address[1]), str(game.get('machine') or ''),
                           min(taken, seats), seats)


def open_local_room(model) -> bool:
    """A host's room that a PC nearby may be given: open, Local, with its invitation and address."""
    return model is not None and model.room == 'open' and not model.internet and bool(model.invitation) and bool(model.address)
