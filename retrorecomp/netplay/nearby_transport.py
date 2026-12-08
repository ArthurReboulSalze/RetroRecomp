"""The sockets of « Visible » (M1): a visible PC's listening sockets, the search for the PCs nearby, and one call. The packets and
every rule are `nearby`'s; this module only moves bytes.

Its own UDP port, `DISCOVERY_PORT` (24612), beside the rooms' 24611: a room keeps its socket to itself (SO_EXCLUSIVEADDRUSE),
and the converter's firewall rule is a program rule (the installer's optional one), so it covers this port too. Each socket is
bound to one of this PC's local addresses (`invitation.LAN_NETWORKS`), never a wildcard: on Linux a socket bound to a unicast
address does not get broadcasts, so a visible PC there also binds its network's broadcast address and answers from the
unicast socket of that network. The search sends one QUERY to each network's broadcast address, to 255.255.255.255 and to the
addresses the player added by hand (Tailscale carries no broadcast), from a socket of its own; answers come back to that socket.
Nothing here touches a firewall, a network profile or a system setting.

Threads: one for a visible PC (a selector with a short timeout: no busy loop); the search and the call run in the caller's
thread (the window gives them one) and end on their own. A HOST call the called PC said yes to goes on sending this PC's room
(its INVITE, sealed for that PC) until the window says a guest came in (`cancel`) or `nearby.INVITE_WAIT_SECONDS` run out.
"""
from __future__ import annotations

import ipaddress
import secrets
import selectors
import socket
import sys
import threading
import time
from typing import Callable

from . import adapters, invitation, nearby

DISCOVERY_PORT = 24612
SEARCH_SECONDS = 1.5
CALL_REPEAT_SECONDS = 1.5
CALL_SECONDS = nearby.RING_SECONDS + 5.0
TICK = 0.25
READ_SIZE = 512
MAX_READS = 64                  # datagrams read in one turn, so a flood cannot hold the thread
MAX_HEARD = 32                  # PCs a search keeps (one per address): a host that answers with many ids cannot flood the list


def usable(found: list[adapters.LocalAddress], tests: bool = False) -> list[adapters.LocalAddress]:
    """The addresses « Visible » listens on and searches from: the local ones (a VPN between friends included)."""
    return [item for item in found if invitation.is_lan_address(item.address, tests)]


def _udp(address: str, port: int, broadcast: bool = False) -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        if sys.platform == 'win32':
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        if broadcast:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.bind((address, port))
        sock.setblocking(False)
    except OSError:
        sock.close()
        raise
    return sock


def _network_of(target: str, found: list[adapters.LocalAddress]) -> adapters.LocalAddress | None:
    try:
        ip = ipaddress.IPv4Address(target)
    except ValueError:
        return None
    for item in found:
        if ip in ipaddress.IPv4Network(f'{item.address}/{item.prefix}', strict=False):
            return item
    return found[0] if found else None


class Visible:
    """This PC while « Visible » is on. `on_call(call)` is told of each new call (from the thread, never under the lock);
    `accept` / `refuse` answer it."""

    def __init__(self, presence: nearby.Presence, on_call: Callable[[nearby.Call], None], port: int = DISCOVERY_PORT,
                 tests: bool = False, clock: Callable[[], float] = time.monotonic):
        self.port, self.tests, self.clock, self.on_call = port, tests, clock, on_call
        self.responder = nearby.Responder(presence, tests)
        self._lock = threading.Lock()
        self._selector: selectors.BaseSelector | None = None
        self._answer_from: dict[socket.socket, socket.socket] = {}      # a broadcast socket answers from its network's own
        self._sources: dict[str, tuple[socket.socket, int]] = {}         # a caller's address: the socket to answer from, its port
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.bound: list[str] = []
        self.errors: list[str] = []

    def open(self, found: list[adapters.LocalAddress]) -> list[str]:
        """Bind every usable address; the addresses bound (an address whose port is taken is skipped and kept in `errors`)."""
        self._selector = selectors.DefaultSelector()
        for item in usable(found, self.tests):
            try:
                sock = _udp(item.address, self.port)
            except OSError as error:
                self.errors.append(f'{item.address}: {error.strerror or error}')
                continue
            self._selector.register(sock, selectors.EVENT_READ)
            self._answer_from[sock] = sock
            self.bound.append(item.address)
            spread = item.broadcast()
            if not sys.platform.startswith('win') and spread != item.address:
                try:
                    listener = _udp(spread, self.port)
                except OSError as error:
                    self.errors.append(f'{spread}: {error.strerror or error}')
                else:
                    self._selector.register(listener, selectors.EVENT_READ)
                    self._answer_from[listener] = sock
        if self.bound:
            self._thread = threading.Thread(target=self._run, name='nearby-visible', daemon=True)
            self._thread.start()
        return list(self.bound)

    def set_presence(self, presence: nearby.Presence) -> None:
        with self._lock:
            self.responder.presence = presence

    def _run(self) -> None:
        while not self._stop.is_set():
            for key, _events in self._selector.select(TICK):
                self._read(key.fileobj)
            with self._lock:
                self.responder.expire(self.clock())        # a call ends on time even when nothing more arrives

    def _read(self, sock: socket.socket) -> None:
        for _ in range(MAX_READS):
            try:
                data, (source, port) = sock.recvfrom(READ_SIZE)
            except (BlockingIOError, InterruptedError):
                return
            except OSError:            # an ICMP port unreachable, or a socket that fails: the next turn reads again
                return
            with self._lock:
                before = self.responder.ringing()
                out = self.responder.handle(data, source, self.clock())
                after = self.responder.ringing()
                reply_sock = self._answer_from.get(sock, sock)
                # The route to the caller: only from the ringing call's own CALL (not its search, not another call of it).
                if after is not None and after.source == source and nearby.parse_call(data, source) == after:
                    self._sources = {source: (reply_sock, port)}
            if out is not None:
                try:
                    reply_sock.sendto(out, (source, port))
                except OSError:
                    pass
            if after is not None and after is not before:
                self.on_call(after)

    def _answer(self, packet: bytes | None, call: nearby.Call) -> bool:
        if packet is None:
            return False
        with self._lock:
            sock, port = self._sources.get(call.source, (None, 0))
        if sock is not None:
            try:
                sock.sendto(packet, (call.source, port))
            except OSError:
                pass
        return True

    def is_ringing(self, call: nearby.Call) -> bool:
        """Whether this call still waits for this PC's answer (a dialog for a call that ended is not shown)."""
        with self._lock:
            self.responder.expire(self.clock())
            return self.responder.ringing() == call

    def accept(self, call: nearby.Call, invitation_text: str) -> bool:
        """Yes to this call: its caller gets the invitation, sealed for it (now and at its next repeat)."""
        with self._lock:
            packet = self.responder.accept(call, secrets.token_bytes(32), invitation_text, self.clock())
        return self._answer(packet, call)

    def call_address(self, call: nearby.Call) -> str | None:
        """This PC's address the call came to: the caller only takes an invitation for that address (`nearby.open_invitation`)."""
        with self._lock:
            sock, _port = self._sources.get(call.source, (None, 0))
        try:
            return sock.getsockname()[0] if sock is not None else None
        except OSError:
            return None

    def prepare(self, call: nearby.Call) -> bool:
        """Yes, but this PC has no room yet: the caller waits (`nearby.PREPARE_SECONDS`) for `accept`."""
        with self._lock:
            packet = self.responder.prepare(call, self.clock())
        return self._answer(packet, call)

    def refuse(self, call: nearby.Call) -> bool:
        with self._lock:
            packet = self.responder.refuse(call, self.clock())
        return self._answer(packet, call)

    def accept_host(self, call: nearby.Call) -> bool:
        """Yes to a HOST call: the caller hears it, then sends its room; `take_invitation` gives it once it came."""
        with self._lock:
            packet = self.responder.accept_host(call, secrets.token_bytes(32), self.clock())
        return self._answer(packet, call)

    def take_invitation(self, call: nearby.Call) -> invitation.Invitation | None:
        """The room a HOST call this PC said yes to sent (once), or None while it has not come."""
        with self._lock:
            self.responder.expire(self.clock())
            return self.responder.invited.pop((call.source, call.call_id), None)

    def is_waiting(self, call: nearby.Call) -> bool:
        """Whether a HOST call this PC said yes to may still send its room."""
        with self._lock:
            self.responder.expire(self.clock())
            key = (call.source, call.call_id)
            return key in self.responder.invited or key in self.responder.joining()

    def no_game(self, call: nearby.Call) -> bool:
        """A JOIN call with no game ready here: it ends at once, and the caller is told so (not a refusal)."""
        with self._lock:
            packet = self.responder.no_game(call, self.clock())
        return self._answer(packet, call)

    def drop(self, call: nearby.Call) -> bool:
        """The call cannot be served here (the room is on another network): it ends without counting as a refusal."""
        with self._lock:
            packet = self.responder.drop(call, self.clock())
        return self._answer(packet, call)

    def close(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(2.0)
        if self._selector is not None:
            for key in list(self._selector.get_map().values()):
                self._selector.unregister(key.fileobj)
                key.fileobj.close()
            self._selector.close()
            self._selector = None


def search(found: list[adapters.LocalAddress], friends: tuple[str, ...] = (), own: bytes = b'',
           port: int = DISCOVERY_PORT, seconds: float = SEARCH_SECONDS, tests: bool = False,
           clock: Callable[[], float] = time.monotonic) -> list[tuple[str, nearby.Presence]]:
    """The PCs that answer, as (address, presence), in the order they answered; this PC's own answer (`own`, its ident) is
    left out. Never raises: a network that cannot be searched is skipped."""
    nonce = secrets.token_bytes(nearby.ID_BYTES)
    packet = nearby.query(nonce)
    selector = selectors.DefaultSelector()
    sockets = []
    try:
        for item in usable(found, tests):
            try:
                sock = _udp(item.address, 0, broadcast=True)
            except OSError:
                continue
            sockets.append(sock)
            selector.register(sock, selectors.EVENT_READ)
            targets = [item.broadcast(), '255.255.255.255'] + [friend for friend in friends
                                                                if invitation.is_lan_address(friend, tests)]
            for target in dict.fromkeys(targets):
                try:
                    sock.sendto(packet, (target, port))
                except OSError:
                    pass
        heard, seen = [], set()
        deadline = clock() + seconds
        while sockets and (left := deadline - clock()) > 0:
            for key, _events in selector.select(min(left, TICK)):
                for _ in range(MAX_READS):
                    try:
                        data, (source, _p) = key.fileobj.recvfrom(READ_SIZE)
                    except (BlockingIOError, InterruptedError):
                        break
                    except OSError:
                        break
                    if not invitation.is_lan_address(source, tests) or source in seen or len(heard) >= MAX_HEARD:
                        continue
                    presence = nearby.parse_answer(data, nonce)
                    if presence is None or presence.ident == own:
                        continue
                    seen.add(source)
                    heard.append((source, presence))
        return heard
    finally:
        for sock in sockets:
            selector.unregister(sock)
            sock.close()
        selector.close()


def local_address(found: list[adapters.LocalAddress], target: str, tests: bool = False) -> str | None:
    """This PC's address on the network of `target`: the one a call to it comes from, so the one a room invited to it names."""
    if not invitation.is_lan_address(target, tests):
        return None
    local = _network_of(target, usable(found, tests))
    return local.address if local is not None else None


def call(found: list[adapters.LocalAddress], target: str, name: str, pc_name: str, port: int = DISCOVERY_PORT,
         on_state: Callable[[int], None] | None = None, cancel: threading.Event | None = None, tests: bool = False,
         clock: Callable[[], float] = time.monotonic, role: int = nearby.JOIN, game: str = '', machine: str = '',
         room_text: Callable[[], str | None] | None = None) -> tuple[int | None, invitation.Invitation | None]:
    """Call the PC at `target`: (its last state, the invitation when it accepted). None: no answer, cancelled or no network.
    `on_state` hears RINGING once, PREPARING when the PC said yes and opens a room, then the outcome.

    A HOST call (`role`, with its `game` and `machine`): once the PC said yes (`on_state` hears ACCEPTED), this PC's room text
    (`room_text()`, None while the room opens) is sent to it, sealed, until `cancel` is set (a guest came in: ACCEPTED is
    returned) or `nearby.INVITE_WAIT_SECONDS` run out (None: the window closes the room it opened)."""
    if not invitation.is_lan_address(target, tests):
        return None, None
    local = _network_of(target, usable(found, tests))
    if local is None:
        return None, None
    try:
        sock = _udp(local.address, 0)
    except OSError:
        return None, None
    caller = nearby.Caller(secrets.token_bytes(nearby.ID_BYTES), secrets.token_bytes(32), name, pc_name, target, tests,
                           role, game, machine)
    selector = selectors.DefaultSelector()
    selector.register(sock, selectors.EVENT_READ)
    told, prepared = None, False
    try:
        deadline, next_send = clock() + CALL_SECONDS, 0.0
        while clock() < deadline and not (cancel is not None and cancel.is_set()):
            now = clock()
            if now >= next_send:
                try:
                    sock.sendto(caller.packet, (target, port))
                except OSError:
                    pass
                next_send = now + CALL_REPEAT_SECONDS
            for _key, _events in selector.select(min(TICK, max(0.0, next_send - clock()))):
                for _ in range(MAX_READS):
                    try:
                        data, (source, _p) = sock.recvfrom(READ_SIZE)
                    except (BlockingIOError, InterruptedError):
                        break
                    except OSError:
                        break
                    state = caller.take(data, source)
                    if state is None or state == told:
                        continue
                    told = state
                    if on_state is not None:
                        on_state(state)
                    if state == nearby.PREPARING and not prepared:     # the wait is lengthened once, never re-armed
                        prepared, deadline = True, clock() + nearby.PREPARE_SECONDS
                    elif state == nearby.ACCEPTED and caller.role == nearby.HOST:
                        return _send_room(sock, caller, (target, port), room_text, cancel, clock)
                    elif state not in (nearby.RINGING, nearby.PREPARING):
                        return state, caller.found
        return told, None
    except Exception:                  # never a dead thread with the window still saying « calling »
        return None, None
    finally:
        selector.unregister(sock)
        selector.close()
        sock.close()


def _send_room(sock: socket.socket, caller: nearby.Caller, to: tuple[str, int], room_text, cancel, clock) -> tuple:
    """The HOST call's yes: this PC's room, sealed, every CALL_REPEAT_SECONDS until a guest came in or the wait ran out."""
    wait = cancel if cancel is not None else threading.Event()
    deadline, next_send = clock() + nearby.INVITE_WAIT_SECONDS, 0.0
    while clock() < deadline:
        if wait.is_set():
            return nearby.ACCEPTED, None
        text = room_text() if room_text is not None else None
        packet = caller.invite(text) if text else None
        if packet is not None and clock() >= next_send:
            try:
                sock.sendto(packet, to)
            except OSError:
                pass
            next_send = clock() + CALL_REPEAT_SECONDS
        wait.wait(TICK)                     # sleeps, woken at once by a guest that came in
    return (nearby.ACCEPTED, None) if wait.is_set() else (None, None)
