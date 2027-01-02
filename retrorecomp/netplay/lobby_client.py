"""The converter's side of the lobby: what the future Multiplayer window will hold and call (no window here).

* `LobbyModel` folds the events of a room's worker (`lobby.EVENTS` and the room's own) into the state a window draws: the
  roster, the host's pick, each player's check, the chat (bounded), the notices, the last launch and the last match end. It is
  pure: `apply(event)` is its only input, so a test (or the window) can replay a list of events.
* `LobbyController` ties a `WorkerProcess` to this PC's library: it answers the host's pick by looking in the converter's own
  compiled games (`lobby_check.LocalLibrary`), keeps the executable it found for the launch, resolves the host's launch to that
  executable (a guest never runs anything the host named), and gives the host's window the calls it needs (pick, move, chat,
  launch). Nothing here opens a socket or a window; it runs on the converter's threads, and the library is read on a thread of
  its own so that a big report never holds the worker's event stream.

    controller = LobbyController(LocalLibrary(inventory))
    worker = WorkerProcess(config, resolve=controller.resolve, on_event=controller.on_event)
    controller.attach(worker)
    worker.start()
    ...
    controller.model            # what to draw; `controller.model.version` changes with every event it took
"""
from __future__ import annotations

import collections
from dataclasses import replace
from pathlib import Path
import threading
from typing import Callable

from . import control, firewall_check, gun_modes, internet_key, invitation, ipv6_address, limits, lobby_check, reach, room_ipv6
from .lobby import game_dict, game_from_dict
from .lobby_check import LocalLibrary, game_config
from .worker_client import WorkerProcess, worker_command

# The Internet room (INTERNET_PLAN.md): on since Arthur's two-PC test over a phone's connection (19 Nov 2026, « ça marche en local
# et par internet, sans lag ni bug »); False would grey the window's Internet choice with « bientôt ».
INTERNET = True
CHAT_KEPT = 200
NOTICES_KEPT = 50
ROOM_CAPACITY = 4                  # the host and up to three guests
FIREWALL_RECHECK = 15.0            # seconds between two reads of a firewall that said blocked or doubtful (a rule added meanwhile)
RENEW_RETRY = 60.0                 # the box did not renew the port's mapping: asked again after this
RENEW_FLOOR = 60.0                 # and never sooner than this, whatever lease the box grants
FIREWALL_SOON = 2.0                # the window came back to the front (from Windows' firewall page): read again after this


def host_config(address: str, port: int, name: str, sharing: str, log_dir, tests: bool = False, internet: bool = False,
                public_address: str | None = None, address6: str | None = None, typed_here: str | None = None) -> tuple[dict, str]:
    """A host's worker config and the invitation for the port asked (the room may bind another one if it is taken: the
    model's `invitation`, made when the room opened, is the one to show). Raises ValueError for an address that is not
    on a local network. The secret is new for every room and lives only in this config and the invitation.

    `internet`: an Internet room, still bound to this local address (the box's port leads to it). Its invitation is the RR2
    key, made with `public_address` (what the host typed, or what was found); '' until an address is known. `address6`: the
    IPv6 address of this PC it listens on too (ipv6_address.for_room), known without asking anyone. `typed_here`: the public address
    the host typed is another one of this PC's own (`own_address`): the room is asked to listen on it too, and it is in the key once it
    does. The room's own address typed there changes nothing: the public one is searched for, as when the field is left empty."""
    invitation.check_bind_address(address, tests)
    secret = invitation.new_secret()
    log = Path(log_dir)
    config = {'room': {'role': 'host', 'address': address, 'port': int(port), 'secret': secret.hex(), 'capacity': ROOM_CAPACITY,
                       'name': name, 'log': str(log / 'room.log'), 'sharing': sharing, 'internet': bool(internet)},
              'tests': tests}
    if internet:
        if address6:
            config['room']['address6'] = address6
        if typed_here and typed_here != address:
            config['typed_here'] = typed_here
            return config, ''
        return config, (_key(public_address, int(port), secret, tests) if public_address else '')
    return config, invitation.format_invitation(address, int(port), secret, tests)


def _key(public: str | None, port: int, secret: bytes, tests: bool, public6: str | None = None) -> str:
    """The RR2 key of a public IPv4 address, of this PC's IPv6 one or of both; '' when there is none a player can join."""
    if not public and not public6:
        return ''
    try:
        return internet_key.format_key(port, secret, ipv4=public.strip() if public else None, ipv6=public6, tests=tests)
    except ValueError:
        return ''


def joinable_address(public: str | None, tests: bool = False) -> bool:
    """Whether the IPv4 address a host typed is one a guest can join. This PC's IPv6 address is never typed: it is known."""
    return bool(_key(public, invitation.DEFAULT_PORT, bytes(invitation.SECRET_BYTES), tests))


def own_address(public: str | None) -> str | None:
    """The address a host typed when it is one of this PC's (its VPN's, another adapter's), else None: an address of the box, which
    leads here by its port, or anything else. Whether a room may listen there is the room's to say (`invitation.check_bind_address`:
    not on Radmin VPN's 26.x or Hamachi's 25.x, which are public ranges): one that may not is refused, and the host is told."""
    import ipaddress
    from . import adapters
    from .lan_transport import local_addresses
    try:
        address = str(ipaddress.IPv4Address((public or '').strip()))
        mine = [found.address for found in adapters.system_addresses() if found.kind != adapters.LOOPBACK]
        return address if address in (mine or local_addresses()) else None
    except (OSError, ValueError):
        return None


def guest_config(invitation_text: str, name: str, log_dir, tests: bool = False) -> dict:
    """A guest's worker config; raises `invitation.InvitationError` (a sentence) when the text is not an invitation. A guest
    keeps a room log too, of its matches only (how each ended and its game's reason line), and its games' own lines beside
    it (game_logs); the worker's own text goes to `start(log=...)`."""
    from .. import __version__
    from .room_cli import version_numbers
    text = invitation_text.strip() if isinstance(invitation_text, str) else invitation_text
    internet_key.parse_any(text, tests)          # a local invitation or an Internet key; InvitationError with its code
    return {'room': {'role': 'guest', 'invitation': text, 'name': name, 'version': list(version_numbers(__version__)),
                     'log': str(Path(log_dir) / 'room.log')},
            'tests': tests}


def guest_config_manual(address: str, port, code: str, name: str, log_dir, tests: bool = False) -> dict:
    """The typed form of an Internet room (address, port, code): the same worker config as its key."""
    room = internet_key.parse_manual(address, port, code, tests)
    ip = room.address
    text = internet_key.format_key(room.port, room.secret, ipv6=ip, tests=tests) if ':' in ip else \
        internet_key.format_key(room.port, room.secret, ipv4=ip, tests=tests)
    return guest_config(text, name, log_dir, tests)


class LobbyModel:
    def __init__(self):
        self.lock = threading.Lock()
        self.version = 0                    # counts the events taken: a window redraws when it changed
        self.room: str = 'connecting'       # connecting, open (a host), joined (a guest), error, closed, host_gone
        self.room_detail: str = ''
        self.room_code: str = ''            # the same in a word, for the window's own language (`lan_transport.room_code`)
        self.secret: bytes | None = None    # a host's: the invitation is made with the port the room really bound
        self.tests = False
        self.invitation: str = ''
        # An Internet room's host (the window's contract of 19 November 2026): the key and the typed code, the public address
        # in them, and how it was found (`reach.Reach`'s states: probing, upnp, site, typed, forward_needed, cgnat, waiting, proven).
        self.internet = False
        self.key: str = ''
        self.code: str = ''
        self.public: str | None = None
        self.reach: str | None = None
        # Beside it, the IPv6 address of this PC the room listens on, and what its box said of it (room_ipv6: probing, opened,
        # needed; proven once a guest came in by it); None: the room is over IPv4 alone.
        self.public6: str | None = None
        self.reach6: str | None = None
        self.path: str | None = None            # a guest's: the family it joined by (lan, ipv4, ipv6)
        self.families: dict = {}                # a host's: guest -> whether it came by IPv6
        self.link: dict | None = None       # {tier, prediction, delay, slow, path} of the match being launched or played
        # A host's room: whether this PC's firewall lets guests in (`firewall_check`: open, blocked, doubt, unknown; None
        # before it was read), why not in words for a log, and in a word for the window with the kind of network (`Verdict`).
        # A blocked room also leaves the notice `firewall_blocked`.
        self.firewall: str | None = None
        self.firewall_detail = self.firewall_cause = self.firewall_network = ''
        self.address: tuple | None = None   # a host's address and port, for its invitation text
        self.phase = 'lobby'
        self.revision: int | None = None
        self.seats_max = 0
        self.sharing = 'per_player'         # the input mode in force: per_player, everyone or turns (`seat_map.NAMES`)
        self.me: int | None = None
        self.players: list[dict] = []
        self.selection = 0
        self.game: dict | None = None
        self.checks: dict[int, dict] = {}   # guest -> {status, reasons, version, text}, the host's view of each answer
        self.chat: collections.deque = collections.deque(maxlen=CHAT_KEPT)
        self.notices: collections.deque = collections.deque(maxlen=NOTICES_KEPT)
        self.starting = False               # the host: its own game was started for a launch and has not answered yet
        self.last_launch: dict | None = None
        self.last_back: dict | None = None
        self.matches: list[dict] = []       # match_over events, in order (bounded by the worker's event list)
        self.errors: collections.deque = collections.deque(maxlen=NOTICES_KEPT)
        # A match that runs takes a member (lobby 7): the open seats, what waiting members asked, how each let-in went.
        self.vacant = 0
        self.asks: dict[int, str] = {}      # guest -> 'play' / 'watch' (shown to the host only)
        self.listed: dict[int, str] = {}    # guest -> the tag of the online account that asked (host only: « Block »)
        self.late: collections.deque = collections.deque(maxlen=NOTICES_KEPT)     # late_join events, in order

    def apply(self, event: dict) -> None:
        name = event.get('event') if isinstance(event, dict) else None
        with self.lock:
            self.version += 1
            handler = getattr(self, '_on_' + str(name), None)
            if handler is not None:
                handler(event)

    # ---- the lobby's events ----

    def _on_lobby_roster(self, event: dict) -> None:
        self.revision, self.phase, self.seats_max = event.get('revision'), event.get('phase', 'lobby'), event.get('seats_max', 0)
        self.sharing = event.get('sharing', 'per_player')
        self.selection, self.players, self.me = event.get('selection', 0), list(event.get('players', [])), event.get('me', self.me)
        self.vacant = event.get('vacant', 0)
        self.asks = {player['guest']: player['asked'] for player in self.players if player.get('asked', 'none') != 'none'}

    def _on_lobby_ask(self, event: dict) -> None:
        if event.get('want') == 'none':
            self.asks.pop(event.get('guest'), None)
        else:
            self.asks[event.get('guest')] = event.get('want')

    def _on_late_join(self, event: dict) -> None:
        self.late.append(dict(event))

    def _on_lobby_selection(self, event: dict) -> None:
        self.selection, self.game = event.get('selection', 0), event.get('game')
        self.checks = {}

    def _on_lobby_check(self, event: dict) -> None:
        if event.get('selection') == self.selection:
            self.checks[event.get('guest')] = {key: event.get(key) for key in ('name', 'status', 'reasons', 'version', 'text',
                                                                                 'run_options')}

    def _on_lobby_chat(self, event: dict) -> None:
        line = {key: event.get(key) for key in ('sender', 'name', 'text', 'ascii')}
        line['phrase'] = event.get('phrase') or 0     # 1-6: a ready-made phrase, shown in the window's language
        self.chat.append(line)

    def _on_lobby_notice(self, event: dict) -> None:
        self.notices.append({'code': event.get('code'), 'detail': event.get('detail', '')})

    def _on_lobby_launch(self, event: dict) -> None:
        self.last_launch = {key: event.get(key) for key in ('match_id', 'seats', 'names', 'left_out', 'sharing')}

    def _on_lobby_back(self, event: dict) -> None:
        self.last_back = {'match_id': event.get('match_id'), 'reason': event.get('reason')}
        self.phase = 'lobby'
        self.link = None

    def _on_lobby_error(self, event: dict) -> None:
        self.errors.append({'call': event.get('call'), 'code': 'lobby_error', 'detail': event.get('detail', '')})

    # ---- the room's own events ----

    def _on_room_open(self, event: dict) -> None:
        self.room, self.address = 'open', (event.get('address'), event.get('port'))
        if self.secret is not None and self.internet:
            self.code = internet_key.format_code(self.secret)
            self.public6 = event.get('address6')
            self.reach6 = room_ipv6.PROBING if self.public6 else None
            self._make_key()
        elif self.secret is not None:
            self.invitation = invitation.format_invitation(event.get('address'), event.get('port'), self.secret, self.tests)

    def _make_key(self) -> None:
        """The key as the two addresses are now. Not before the IPv4 search is over: a key of IPv6 alone is one that a converter of
        1.15.6 cannot join. Without the IPv4 address when it is known to lead nowhere and there is an IPv6 one."""
        if self.secret is None or self.address is None:
            return
        looking = not self.public and self.reach in (None, reach.PROBING)
        public = None if self.public6 and self.reach == reach.CGNAT else self.public
        self.key = self.invitation = '' if looking else _key(public, self.address[1], self.secret, self.tests, self.public6)

    def set_ipv6(self, address: str | None, state: str | None) -> None:
        """What `room_ipv6` says of this PC's IPv6 address and of the box in front of it. Another address is another key, said once."""
        with self.lock:
            self.version += 1
            before = self.public6
            if state == room_ipv6.reach6.NEEDED and self.reach6 == reach.PROVEN and address == before:
                return                          # a guest is in by it: whatever the box says
            self.public6, self.reach6 = address, state
            self._make_key()
            if state == room_ipv6.REFUSED:
                self.reach6 = None
                self.notices.append({'code': 'ipv6_refused', 'detail': ''})
            elif before is not None and address != before:
                self.families = {}
                self.notices.append({'code': 'ipv6_changed' if address else 'ipv6_lost', 'detail': ''})

    def _path(self) -> str:
        if not self.internet:
            return 'lan'
        return self.path or ('ipv6' if self.families and all(self.families.values()) else 'ipv4')

    def set_public(self, address: str | None, reach: str) -> None:
        """The public address of an Internet room's host (found, or typed: `reach` says which); the key follows it."""
        with self.lock:
            self.version += 1
            self.public, self.reach = (address.strip() if isinstance(address, str) and address.strip() else None), reach
            self._make_key()

    def set_firewall(self, state: str, detail: str = '', cause: str = '', network: str = '') -> None:
        """What `firewall_check` read for this host's room. A room that becomes blocked is said once in the notices; one that
        was blocked and reads open now (the player added a rule meanwhile) says so once too. Read again and the same: nothing."""
        with self.lock:
            self.version += 1
            before = self.firewall
            self.firewall, self.firewall_detail = state, detail
            self.firewall_cause, self.firewall_network = cause, network
            if state == firewall_check.BLOCKED and before != firewall_check.BLOCKED:
                self.notices.append({'code': 'firewall_blocked', 'detail': detail})
            elif state == firewall_check.OPEN and before in (firewall_check.BLOCKED, firewall_check.DOUBT):
                self.notices.append({'code': 'firewall_ok', 'detail': ''})

    def _on_joined(self, event: dict) -> None:
        """The host's room: a guest got in. A firewall read as blocking guests is then wrong (Windows let this one through):
        the warning goes and a notice says so. A rule that lets in the local network only still keeps Internet guests out, so
        a guest from this network does not lift that one. An Internet room whose port nobody is known to have opened is
        proven reachable by the first guest from outside."""
        import ipaddress
        came_from = str(event.get('address') or '')
        try:
            local = not ipaddress.ip_address(came_from).is_global
        except ValueError:
            return
        self.families[event.get('guest')] = ':' in came_from
        if ':' in came_from:
            # a PC of this network has a global address of the same /64: it did not come through the box
            local = local or bool(self.public6) and limits.source_of(came_from) == limits.source_of(self.public6)
            if not local and self.public6:
                self.reach6 = reach.PROVEN
        elif self.internet and not local and self.public and self.reach in (reach.SITE, reach.FORWARD_NEEDED, reach.CGNAT):
            self.reach = reach.PROVEN
        if self.firewall not in (firewall_check.BLOCKED, firewall_check.DOUBT):
            return
        if local and self.firewall_cause == 'remote':
            return
        self.firewall, self.firewall_detail, self.firewall_cause = firewall_check.OPEN, 'a guest got in', ''
        self.notices.append({'code': 'firewall_ok', 'detail': ''})

    def _on_left(self, event: dict) -> None:
        self.families.pop(event.get('guest'), None)

    def _on_joined_room(self, event: dict) -> None:
        self.room, self.me, self.path = 'joined', event.get('guest'), event.get('path')

    def _on_room_error(self, event: dict) -> None:
        self.room, self.room_detail, self.room_code = 'error', event.get('detail', ''), event.get('code', 'other')

    def _on_room_closed(self, event: dict) -> None:
        self.room = 'closed'

    def _on_host_gone(self, event: dict) -> None:
        self.room, self.room_detail, self.room_code = 'host_gone', event.get('detail', ''), event.get('code', 'other')
        ping = event.get('ping')
        if self.room_code == 'too_far' and isinstance(ping, int) and not isinstance(ping, bool):
            self.room_detail = str(ping)        # the room's max ping turned this PC away: the window says the figure

    def _on_listed(self, event: dict) -> None:
        """A member let in by an online ask's pass (host): its account's tag, which the host may block (M2)."""
        guest, tag = event.get('guest'), event.get('tag')
        if isinstance(guest, int) and not isinstance(guest, bool) and isinstance(tag, str):
            self.listed[guest] = tag
            for old in list(self.listed)[:-64]:         # members come and go: the last 64 are kept
                self.listed.pop(old, None)

    def _on_ping_refused(self, event: dict) -> None:
        """The host's room turned a member away: its link was above the room's max ping (M2, the online list)."""
        words = {'name': str(event.get('name') or '?'), 'ping': int(event.get('ping') or 0), 'max': int(event.get('max') or 0)}
        self.notices.append({'code': 'ping_refused', 'detail': '', 'words': words})

    def _on_match_over(self, event: dict) -> None:
        self.matches.append({key: event.get(key) for key in ('match_id', 'outcome', 'detail')})
        del self.matches[:-NOTICES_KEPT]
        self.link = None
        quiet = event.get('udp_closed')
        if isinstance(quiet, dict):             # it never started: the game's UDP port is closed somewhere (the host and the guest say so)
            names = [control.display_name(name, '?') for name in quiet.get('names') or () if isinstance(name, str)]
            self.notices.append({'code': 'udp_closed', 'detail': '', 'words': {'name': ', '.join(names), 'port': str(quiet.get('port') or '?')}})

    # The link line: the tier and cap the launch says, the delay the match applies (from the worker's status, `controller
    # .link()`), and `slow` when the host applied a delay above the slow-link threshold (the owner's decision: applied, said).
    def _on_host_starting(self, _event: dict) -> None:
        self.starting = True

    def _on_launching(self, event: dict) -> None:
        self.starting = False
        self.link = {'tier': event.get('tier', 'delay'), 'prediction': event.get('prediction'), 'delay': None, 'slow': None,
                     'path': self._path()}

    def _on_launch_request(self, event: dict) -> None:
        # A guest's launch (the host's lobby_launch never reaches a guest): the seats and their names, for the window's
        # « À la manette » line in turns.
        self.last_launch = {'match_id': event.get('match_id'), 'seats': event.get('seats'), 'names': event.get('names'),
                            'left_out': [], 'sharing': None}
        self.link = {'tier': event.get('tier', 'delay'), 'prediction': event.get('prediction'), 'delay': None, 'slow': None,
                     'path': self._path()}

    def _on_slow_link(self, event: dict) -> None:
        if self.link is None:
            self.link = {'tier': None, 'prediction': None, 'delay': None, 'slow': None, 'path': self._path()}
        self.link['slow'] = event.get('delay')

    # Launch errors: `code` is the event's name (launch_error: this PC could not start it, launch_slow: not in time; launch_failed: a seat did not start;
    # launch_refused: this guest's game cannot play it; late_listed, late_machine: this PC takes no match in progress from a
    # room of the online list, or on that machine), the detail an English sentence for a log.
    def _on_launch_error(self, event: dict) -> None:
        self.starting = False
        code = 'launch_slow' if event.get('code') == 'launch_slow' else 'launch_error'
        self.errors.append({'call': 'launch', 'code': code, 'detail': event.get('detail', '')})

    def _on_launch_failed(self, event: dict) -> None:
        self.errors.append({'call': 'launch', 'code': 'launch_failed', 'detail': event.get('detail', '')})

    def _on_launch_refused(self, event: dict) -> None:
        code = event.get('code') if event.get('code') in ('late_listed', 'late_machine') else 'launch_refused'
        self.errors.append({'call': 'launch', 'code': code, 'detail': event.get('detail', '')})


class LobbyController:
    """One per room. `library` is this PC's `LocalLibrary`; `game_for(entry)` gives the worker's `game` record of an inventory
    entry (`lobby_check.game_config` unless the window adds its environment and log files)."""
    worker_class: type[WorkerProcess] | None = None     # what runs the room's worker, with its interface; None: WorkerProcess

    def __init__(self, library: LocalLibrary, *, game_for: Callable = game_config, model: LobbyModel | None = None,
                 on_answer: Callable[[dict], None] | None = None):
        self.library, self.game_for, self.model = library, game_for, model or LobbyModel()
        self.on_answer = on_answer
        self.worker = None
        self._lock = threading.Lock()
        self._checking = threading.Lock()           # one look in the library at a time, in the order asked
        self._picking = threading.Lock()            # the host's picks reach the worker in the order they were made
        self.converting: Callable[[str, str], bool] | None = None      # whether this PC converts that game (machine, ROM) now
        self._game: control.Game | None = None      # the host's current pick, as this PC checked it
        self._selection = 0
        self._found = None                          # the inventory entry this PC would launch for it
        self._entry = None                          # the host: the entry it picked
        self.answers: list[dict] = []               # this PC's answers, in order (tests, the window's own check line)
        # An Internet room's host: how its public address is searched and its box's port released (`reach`; a test gives
        # its own), and what the search found (released when the room closes).
        self.search, self.unmap, self.extend = reach.search, reach.unmap, reach.extend
        self._left = threading.Event()              # the room is over: the port's mapping is no longer renewed
        self.read6 = ipv6_address.for_room          # this PC's IPv6 address for a room on that local address (a test gives its own)
        self.ipv6: room_ipv6.RoomIPv6 | None = None
        self.ipv6_hooks: dict = {}                  # tests: the box of `room_ipv6`
        self.own_address = own_address              # (a test gives its own)
        self._typed_here: str | None = None         # an address of this PC the host typed, until the room listens on it
        self._chosen: str | None = None             # the address the host's room was opened on
        self._searched = False                      # the public address was searched for (once in a room), and the box's port with it
        # A host's room: Windows' firewall is read once it is open (read-only; a test gives its own or none).
        self.firewall = firewall_check.check
        self._reach_found: 'reach.Reach | None' = None

    def attach(self, worker) -> None:
        self.worker = worker

    def set_public_address(self, text: str) -> None:
        """The public address the host typed for its Internet room (always taken over a found one): the key follows it. One no
        guest could join (IPv6, a name) changes nothing and is said."""
        if not joinable_address(text, self.model.tests):
            with self.model.lock:
                self.model.version += 1
                self.model.notices.append({'code': 'ipv4_only', 'detail': ''})
            return
        here = self.own_address(text) if self.model.internet else None
        self._typed_here = here = here if here != self._chosen else None        # the room listens on its own already
        opened = self.worker is not None and self.model.address is not None
        if here is None:
            self.model.set_public(text, 'typed')
            if opened:
                self._start_search()                            # an address of the box leads here by the port the search asks for
                self._follow_firewall(self.model.address[0])
        elif opened:
            self.worker.call('room_also', address=here)         # `_on_also` puts it in the key: not before a guest can join by it

    def start(self, config: dict, log=None) -> WorkerProcess:
        """Starts the room's worker for `config` (`host_config` / `guest_config`), wired to this controller."""
        room = config.get('room', {})
        self._typed_here = config.get('typed_here')         # listened on as soon as the room is open
        self._chosen, self._searched = room.get('address'), False
        with self.model.lock:
            self.model.secret = bytes.fromhex(room['secret']) if room.get('role') == 'host' else None
            self.model.tests = config.get('tests') is True
            text = room.get('invitation', '')
            self.model.internet = room.get('internet') is True or (isinstance(text, str) and text.strip()[:3].upper() == 'RR2')
            if self.model.internet and room.get('role') == 'host' and self.model.reach is None:
                self.model.reach = 'probing'
        worker = (self.worker_class or WorkerProcess)(config, log=Path(log) if log else None, on_event=self.on_event, resolve=self.resolve)
        self.attach(worker)
        self._closed, self._left = False, threading.Event()
        return worker.start()

    def close(self, timeout: float = 15.0) -> None:
        """Leaves (a guest) or closes (the host) the room and ends its worker. Any thread, any number of times."""
        with self._lock:
            worker, closed = self.worker, getattr(self, '_closed', False)
            self._closed = True
            self._left.set()
            ipv6, self.ipv6 = self.ipv6, None
        with self._lock:
            found, self._reach_found = self._reach_found, None
        if found is not None and found.mapped:
            try:                                   # the box's port goes when the room goes (a lease ends it anyway)
                self.unmap(found)
            except Exception as error:
                from ..game_logs import swallowed
                swallowed('closing the port', error)
        if ipv6 is not None:
            # its own thread puts the box's IPv6 firewall back; waited for, a while at most (the IPv4 rule went first): a room that
            # closes takes its rules back before the converter may exit, and a box that does not answer does not hold it for ever
            ipv6.stop(room_ipv6.STOP_WAIT)
        if worker is None or closed:
            return
        try:
            worker.call('close_room')
            worker.join(timeout)
        finally:
            worker.cleanup()

    def link(self) -> dict | None:
        """The link line of the match: the model's, with the delay the driver applies now (None before it is chosen)."""
        with self.model.lock:
            line = dict(self.model.link) if self.model.link else None
        if line is not None and self.worker is not None:
            status = getattr(self.worker, 'status', None) or {}
            line['delay'] = status.get('delay')
        return line

    # ---- the worker's events ----

    def on_event(self, event: dict) -> None:
        self.model.apply(event)
        if event.get('event') == 'room_open' and self.model.internet and self.model.secret is not None:
            if self._typed_here:                    # also after a public one typed before it: the key keeps that one until then
                self.worker.call('room_also', address=self._typed_here)
            elif self.model.reach != 'typed':
                self._start_search()
        if event.get('event') == 'room_also':
            self._on_also(event)
        if event.get('event') == 'room_open' and self.model.internet and self.model.secret is not None:
            self._start_ipv6(event.get('address'), event.get('port'), event.get('address6'))
        if event.get('event') == 'room_ipv6' and self.ipv6 is not None:
            self.ipv6.moved(event.get('address'), event.get('refused') is True)
        if (event.get('event') == 'room_open' and self.model.secret is not None and not self.model.tests
                and self.firewall is not None):
            self._read_firewall(event.get('address'), event.get('port'))
        if event.get('event') == 'lobby_check_request':
            threading.Thread(target=self._check, args=(event,), name='lobby-check', daemon=True).start()

    def _start_ipv6(self, address: str, port: int, address6: str | None) -> None:
        """The room's IPv6 half: watched even when this PC has none now (the line may give it one during the evening)."""
        if self.model.tests and not self.ipv6_hooks:
            return
        watch = room_ipv6.RoomIPv6(self.model.set_ipv6, lambda found: self.worker.call('room_ipv6', address=found or ''),
                                   lambda current: self.read6(address, current), **self.ipv6_hooks)
        with self._lock:
            if getattr(self, '_closed', False):
                return
            self.ipv6 = watch
            watch.start(address6, address, port)

    def _start_search(self) -> None:
        """The search of the public address and of the box's port, once in a room: two would ask the box for one port twice."""
        with self._lock:
            started, self._searched = self._searched, True
        if not started:
            threading.Thread(target=self._search, args=self.model.address, name='room-reach', daemon=True).start()

    def _on_also(self, event: dict) -> None:
        """The room listens on the address of this PC the host typed (then the key names it), or could not. The host may have typed
        something else meanwhile: that one counts."""
        address = event.get('address')
        if self._typed_here != address or self.model.address is None:
            return
        self._typed_here = None
        if not event.get('refused'):
            self.model.set_public(address, 'typed')
            self._follow_firewall(address)          # that adapter's network may have other rules
            return
        with self.model.lock:
            self.model.version += 1
            self.model.notices.append({'code': 'typed_refused', 'detail': '', 'words': {'address': address}})
        self._start_search()                        # typed before the room opened: nothing was looked for yet

    def _follow_firewall(self, address: str) -> None:
        """The firewall is read for the address of this PC the key leads to: the room's own behind a box, or the one typed."""
        if self.firewall is not None and not self.model.tests and (address, self.model.address[1]) != self._firewall_where:
            self._read_firewall(address, self.model.address[1])

    def _read_firewall(self, address: str, port: int) -> None:
        self._firewall_where, self._firewall_reading = (address, port), True
        threading.Thread(target=self._firewall, args=self._firewall_where, name='room-firewall', daemon=True).start()

    def _search(self, address: str, port: int) -> None:
        """An Internet room's host: ask the box (then the site, said in the window) for the public address and the port.
        An address the host typed meanwhile is kept; the mapping is kept to release it when the room closes."""
        try:
            found = self.search(address, port)
        except Exception:                            # a search never ends the room: the host can still type the address
            found = reach.Reach(reach.WAITING)
        with self._lock:
            closed = getattr(self, '_closed', False)
            if not closed:
                self._reach_found = found
        if closed:
            if found.mapped:
                self.unmap(found)
            return
        if self.model.reach != 'typed':
            self.model.set_public(found.ipv4, found.state)
        if found.mapped and found.lease > 0:
            self._keep_port(found, address)

    def _keep_port(self, found: 'reach.Reach', address: str) -> None:
        """The box's mapping asked again at half its lease, for as long as the room is open (the search's own thread). A box that
        refuses is asked again every RENEW_RETRY; once the lease is over the port is shut, and the room says it is to be opened."""
        left = self._left
        ends, wait = self._clock() + found.lease, max(found.lease / 2, RENEW_FLOOR)
        while not left.wait(wait):
            try:
                granted = self.extend(found, address)
            except Exception as error:
                from ..game_logs import swallowed
                swallowed('keeping the port', error)
                granted = 0
            if left.is_set():
                if granted:
                    self.unmap(found)           # the room closed, and released the port, while it was asked
                return
            now, state = self._clock(), None
            if granted:
                ends, wait, state = now + granted, max(granted / 2, RENEW_FLOOR), reach.UPNP
            else:
                wait = RENEW_RETRY
                if now >= ends:
                    state = reach.FORWARD_NEEDED
            if state is not None and state != self.model.reach and self.model.reach in (reach.UPNP, reach.FORWARD_NEEDED):
                self.model.set_public(self.model.public, state)

    def _firewall(self, address: str, port: int) -> None:
        """A host's room: can guests get through this PC's firewall to the worker that holds the port? Never raises."""
        try:
            verdict = self.firewall(worker_command()[0], address or '', int(port or 0), self.model.internet)
        except Exception as error:
            verdict = firewall_check.Verdict(firewall_check.UNKNOWN, type(error).__name__)
        if (address, port) != (self._firewall_where or (address, port)):
            return                                  # another address is being read since: its answer counts
        if not getattr(self, '_closed', False):
            self.model.set_firewall(*verdict)
        self._firewall_read_at, self._firewall_reading = self._clock(), False

    _firewall_where = None
    _firewall_reading = False
    _firewall_read_at = 0.0

    @staticmethod
    def _clock() -> float:
        import time
        return time.monotonic()

    def recheck_firewall(self, soon: bool = False) -> bool:
        """The firewall read again while the room is open and its last reading said blocked or doubtful (Arthur, 7 Dec 2026:
        he set his firewall up during the test, the warning stayed): every FIREWALL_RECHECK seconds from the window's poll, or
        FIREWALL_SOON after the window comes back to the front (`soon`: from Windows' firewall page). One read at a time,
        on a thread; True when one starts."""
        where = self._firewall_where
        if (where is None or self._firewall_reading or getattr(self, '_closed', False) or self.firewall is None
                or self.model.firewall not in (firewall_check.BLOCKED, firewall_check.DOUBT)):
            return False
        if self._clock() - self._firewall_read_at < (FIREWALL_SOON if soon else FIREWALL_RECHECK):
            return False
        self._firewall_reading = True
        threading.Thread(target=self._firewall, args=where, name='room-firewall', daemon=True).start()
        return True

    def _check(self, event: dict, quiet: bool = False) -> None:
        """A guest: look for the host's pick in this PC's library and answer it. Never raises: a pick this PC cannot read is
        answered as one it could not check. `quiet`: an answer already given is not given again (the copy it would play is
        still taken), nor one to a pick that is no longer the host's."""
        with self._checking:
            if quiet and event.get('selection') != self.model.selection:
                return
            self._look(event, quiet)

    def _look(self, event: dict, quiet: bool) -> None:
        selection, asked = event.get('selection'), event.get('game')
        if self.converting is not None and isinstance(asked, dict) and self.converting(asked.get('machine'), asked.get('rom')):
            with self._lock:                # neither its old version nor its new one: answered by a `recheck` once it is converted
                self._game, self._selection, self._found = None, selection, None
            return
        try:
            game = game_from_dict(event['game'])
            answer = self.library.check(game)
            status, reasons, version, found = answer.status, answer.reasons, answer.version, answer.found
            run_options, entry = answer.run_options, answer.entry
        except Exception as error:      # said to the host as "could not check"; the converter goes on
            game, found, status, reasons, version = None, None, control.CHECK_FAILED, 0, (0, 0, 0)
            run_options, entry = '', None
            answer_text = f'could not check ({type(error).__name__})'
        else:
            answer_text = answer.text
        with self._lock:
            self._game, self._selection, self._found = game, selection, found if status == control.CHECK_SAME else None
        # lobby 8: what differs, named (« Standard vidéo : PAL ici, NTSC chez l'hôte »), and the export it is about (its
        # « reconvert » button)
        differs = lobby_check.option_differences(game.run_options, run_options) if game is not None else []
        record = {'selection': selection, 'status': status, 'reasons': reasons, 'version': list(version), 'text': answer_text,
                  'run_options': run_options, 'differs': differs, 'entry': entry}
        last = self.answers[-1] if self.answers else {}
        if quiet and all(last.get(key) == record[key] for key in ('selection', 'status', 'reasons', 'version', 'run_options')):
            self.answers[-1] = record
            return
        self.answers.append(record)
        del self.answers[:-NOTICES_KEPT]
        if self.worker is not None:
            self.worker.call('lobby_answer', selection=selection, status=status, reasons=reasons, version=list(version),
                             run_options=run_options)
        if self.on_answer is not None:
            self.on_answer(record)

    def recheck(self, quiet: bool = False) -> None:
        """A guest reconverted (or added) its game: the same pick is looked up again and answered again (`quiet`: only when the
        answer is another one)."""
        with self.model.lock:
            game, selection = self.model.game, self.model.selection
        if game is not None:
            self._check({'event': 'lobby_check_request', 'selection': selection, 'game': game}, quiet)

    def resolve(self, event: dict):
        """The host's LAUNCH reached this guest's worker: the executable is the one found for the pick, or the launch is refused."""
        with self._lock:
            game, found = self._game, self._found
        if (found is None or game is None or event.get('machine') != game.machine or event.get('rom') != game.rom.hex()
                or event.get('stamp') != game.digest().hex()):
            return {'call': 'launch_refused', 'match_id': event.get('match_id'), 'status': control.LAUNCHED_NOT_OWNED}
        return {'call': 'launch', 'match_id': event.get('match_id'), 'game': self.game_for(found)}

    # ---- what the host's window calls ----

    def pick(self, entry, game_options: str = '') -> str:
        """The host picks one of its compiled games. '' when sent, else why not (a sentence for a log)."""
        candidate = self.library.game_of(entry, game_options)
        if candidate.game is None:
            return candidate.reason or 'this game cannot be picked'
        with self._picking:
            with self._lock:
                self._entry = entry
            self.worker.call('lobby_select', game=game_dict(candidate.game))
        return ''

    @property
    def picked(self):
        """The host: the inventory entry it picked, None without a pick."""
        with self._lock:
            return self._entry

    def repick(self, entry) -> str:
        """The host's picked game changed on this PC (converted again, moved): 'same' when it is still the game the room has (the copy
        it will start is taken), 'sent' when it was picked again, the gun mode the host chose kept where the game still plays it,
        'unreadable' when its executable and report are not both there (yet), or when the room still shows another game than the one
        picked (nothing is changed then, nor when the player picks during this look), 'refused' when it can no longer be picked: the pick
        is then taken back."""
        if self.library._read(entry) is None:
            return 'unreadable'
        with self.model.lock:
            shown = self.model.game
        picked = self.picked
        try:
            before = game_from_dict(shown)
        except (TypeError, ValueError):
            return 'unreadable'             # the room has no pick at this moment
        if picked is None or any(copy.identity != before.rom.hex() for copy in (picked, entry)):
            return 'unreadable'
        game = self.library.game_of(entry, before.game_options).game
        if game is not None and before.gun_mode in gun_modes.choices(game.gun_mode, game.machine, game.gun_port2):
            game = replace(game, gun_mode=before.gun_mode)
        with self._picking:
            with self._lock:
                if self._entry is not picked:
                    return 'unreadable'
                self._entry = entry if game is not None else None
            if game == before:
                return 'same'
            self.worker.call('lobby_select', game=game_dict(game))
        return 'sent' if game is not None else 'refused'

    def clear_pick(self) -> None:
        with self._picking:
            with self._lock:
                self._entry = None
            self.worker.call('lobby_select', game=None)

    def say(self, text: str) -> None:
        self.worker.call('lobby_chat', text=text)

    def ready(self, ready: bool) -> None:
        self.worker.call('lobby_ready', ready=bool(ready))

    def move(self, guest: int, seat: int) -> None:
        self.worker.call('lobby_move', guest=guest, seat=seat)

    def set_sharing(self, mode: str) -> None:
        """The host's input mode: 'per_player', 'everyone' or 'turns' (a handheld's game is played in input sharing whatever is
        chosen; the roster says the mode in force)."""
        self.worker.call('lobby_sharing', mode=mode)

    def set_gun_mode(self, mode: str) -> None:
        """The host's choice for the picked light-gun game: 'turns', 'gun_and_pad' or 'two_guns' (gun_modes.py)."""
        self.worker.call('lobby_gun_mode', mode=mode)

    def pass_token(self, to: int | None = None) -> None:
        """In a match shared in "turns": pass the turn to the next seat (the holder), or to seat `to` (the host)."""
        self.worker.pass_token(to)

    def set_share_mode(self, mode: int) -> None:
        """In a shared match, the host: `seat_map.SHARED_ALL` ("everyone") or `seat_map.SHARED_TURNS`."""
        self.worker.share_mode(mode)

    def launch(self, settings: dict | None = None, need_ready: bool = False, keep_open: bool = False) -> str:
        """The host starts the match of its pick with the guests who have it (`keep_open`: seats kept open for a member who
        arrives, on a proven machine). '' when asked, else why not."""
        with self._lock:
            entry = self._entry
        if entry is None:
            return 'no game is picked'
        self.worker.call('lobby_launch', game={**self.game_for(entry), 'report': str(entry.report or '')}, settings=settings or {}, need_ready=need_ready,
                         keep_open=bool(keep_open))
        return ''

    def let_in(self, guest: int) -> None:
        """The host lets a waiting member (or invites a spectator) into the match that runs: the lowest open seat."""
        self.worker.call('lobby_let_in', guest=int(guest))

    def watch(self, guest: int) -> None:
        """The host lets a waiting member watch the match that runs."""
        self.worker.call('lobby_watch', guest=int(guest))

    def invite_to_play(self, guest: int) -> None:
        """The host invites a member who watches only (let in from the online list) to play: in the lobby, its « Ready »
        and the next launch count it again."""
        self.worker.call('lobby_watch_only', guest=int(guest), on=False)

    def kick(self, guest: int) -> None:
        """The host removes a member, who stays out while this room is open."""
        self.worker.call('kick', guest=int(guest))

    def block(self, tag: str) -> None:
        """The host blocked an account of the online list: its member leaves, and stays out while this room is open."""
        self.worker.call('online_block', tag=tag)

    def ask(self, want: str) -> None:
        """A waiting member asks the host to play or to watch ('none' withdraws): the host only sees it."""
        self.worker.call('lobby_ask', want=want)
