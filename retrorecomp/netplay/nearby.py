"""Finding the PCs nearby and calling one (M1, Arthur's decisions of 6 December 2026). Pure: no socket, no clock, no randomness of
its own; `nearby_transport` moves the bytes.

While the « Visible » switch is on, a PC answers the QUERY of a PC on the same local network or VPN (`invitation.LAN_NETWORKS`):
who it is (the name its player chose, or « PC » and four hex digits of a random id), whether a room is open on it (its port, the
machine and the seats) or a match runs. Nothing else: never the PC's name, an account, the game's title or the room's secret.

A CALL says its role (Arthur, 7 December 2026: the caller chooses, hosting by default). HOST: « Arthur invites you to play
<game> »; the called PC that says yes answers ACCEPTED with its own key and an acknowledgement, the caller opens its room and
sends the room's invitation in an INVITE sealed for the called PC, which joins it. JOIN (the flow below): the called PC hosts;
one with no game ready answers NO_GAME at once. A JOIN call asks to join. The called PC shows « Accept Lucas? » with what
identifies the caller: the name it gives, its PC's name and
its address (Arthur chose acceptance by name, knowing that someone nearby can give the same name; the risk is written in
docs/MULTIPLAYER.md). A PC with no room that says yes answers PREPARING while its player opens one (`PREPARE_SECONDS`).
Accepted, the called PC answers with its room's invitation sealed for the caller: both sides make a fresh
X25519 key for the call, so a PC that only listens learns nothing. Then the caller joins through the room's own handshake,
unchanged. A refusal, a busy PC or silence ends the call.

Guards: a source outside the local ranges is ignored; an answer is never longer than what asked for it (a QUERY is padded to
`QUERY_SIZE`, a CALL to `CALL_SIZE`); answers and calls are rate-limited per source and in all; one call rings at a time; a
source refused `REFUSALS_BEFORE_SILENCE` times is ignored for `SILENCE_SECONDS`. Every parser takes any bytes and returns None
for what is not one of its packets (tests/test_netplay_nearby.py feeds it random and truncated data).
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import struct
import unicodedata

from . import invitation, sealing
from .limits import TokenBucket

MAGIC = b'RRN'
VERSION = 1
QUERY, ANSWER, CALL, REPLY, INVITE = 1, 2, 3, 4, 5     # INVITE: the calling host's room, sealed for the called PC
QUERY_SIZE = 96                 # a query is padded to this, and an answer is never longer
CALL_SIZE = 160                 # the same for a call and its replies
NAME_BYTES = 24                 # a player's or a PC's name in a packet: printable ASCII, at most this
MACHINE_BYTES = 12              # a machine id ('nes', 'megadrive'...)
GAME_BYTES = 40                 # the game a calling host invites to play (its title, folded to printable ASCII)
ID_BYTES = 4

FREE, ROOM, MATCH = 0, 1, 2                             # what the answering PC is doing
RINGING, ACCEPTED, REFUSED, BUSY, PREPARING, NO_GAME = 0, 1, 2, 3, 4, 5   # a call's state, in a REPLY (PREPARING: yes, a room
                                                                         # is opening; NO_GAME: asked to host, nothing ready)
JOIN, HOST = 0, 1                                        # the caller's role: it joins the called PC, or it hosts and invites it
HOST_ACK = b'host'                                       # what a yes to a HOST call seals (the caller checks the called PC's key)

ANSWERS_PER_SOURCE, ANSWER_BURST = 2.0, 4               # a second, per source
ANSWERS_IN_ALL, ANSWERS_IN_ALL_BURST = 50.0, 100        # a second, all sources
CALL_PACKETS_PER_SOURCE, CALL_BURST = 2.0, 6            # a caller repeats its CALL until it hears back
RING_SECONDS = 30.0                                      # a call nobody answers ends
PREPARE_SECONDS = 180.0                                  # a PC with no room said yes: it has this long to open one
KEEP_ANSWER_SECONDS = 30.0                               # an accepted or refused call's reply is repeated this long
INVITE_WAIT_SECONDS = 60.0                               # a yes to a HOST call waits this long for the caller's room
REFUSALS_BEFORE_SILENCE = 3
SILENCE_SECONDS = 300.0
SOURCES_REMEMBERED = 256                                 # the tables cannot grow past this (a flood from many addresses)

_HEADER = struct.Struct('<3sBB')        # magic, version, kind
_KEY_LABEL = b'rr-nearby-call-1'


def _head(kind: int) -> bytes:
    return _HEADER.pack(MAGIC, VERSION, kind)


def _pad(data: bytes, size: int) -> bytes:
    assert len(data) <= size, (len(data), size)
    return data + bytes(size - len(data))


def clean(text, limit: int = NAME_BYTES) -> str:
    """A name as it may travel: accents folded, printable ASCII, white space collapsed, at most `limit` characters."""
    if not isinstance(text, str):
        return ''
    folded = unicodedata.normalize('NFKD', text)
    kept = ''.join(c if 32 <= ord(c) < 127 else ' ' for c in folded if not unicodedata.combining(c))
    return ' '.join(kept.split())[:limit]


def _put_text(text: str, limit: int) -> bytes:
    data = clean(text, limit).encode('ascii')
    return bytes([len(data)]) + data


def _get_text(data: bytes, at: int, limit: int) -> tuple[str, int] | None:
    if at >= len(data):
        return None
    length = data[at]
    end = at + 1 + length
    if length > limit or end > len(data):
        return None
    raw = data[at + 1:end]
    if any(byte < 32 or byte >= 127 for byte in raw):
        return None
    return raw.decode('ascii'), end


def _kind(data) -> int | None:
    if not isinstance(data, (bytes, bytearray)) or len(data) < _HEADER.size:
        return None
    magic, version, kind = _HEADER.unpack_from(data)
    return kind if magic == MAGIC and version == VERSION else None


def is_local(source_ip: str, tests: bool = False) -> bool:
    return invitation.is_lan_address(source_ip, tests)


# ---- what a visible PC says about itself ----

@dataclass(frozen=True)
class Presence:
    """A visible PC, as it answers: `ident` is random per switch-on (four bytes), `name` empty when the player chose none."""
    ident: bytes
    name: str = ''
    state: int = FREE
    port: int = 0                   # the open room's port (0: none)
    machine: str = ''
    seats_taken: int = 0
    seats: int = 0

    def shown_name(self) -> str:
        return self.name or 'PC ' + self.ident[:2].hex().upper()


def query(nonce: bytes) -> bytes:
    """A QUERY: four random bytes the answers echo, padded to QUERY_SIZE."""
    assert len(nonce) == ID_BYTES
    return _pad(_head(QUERY) + nonce, QUERY_SIZE)


def parse_query(data) -> bytes | None:
    """The nonce of a QUERY of the right size, or None."""
    if _kind(data) != QUERY or len(data) != QUERY_SIZE:
        return None
    return bytes(data[_HEADER.size:_HEADER.size + ID_BYTES])


def answer(nonce: bytes, presence: Presence) -> bytes:
    state = presence.state if presence.state in (FREE, ROOM, MATCH) else FREE
    body = (nonce + presence.ident + struct.pack('<BHBB', state, presence.port & 0xFFFF, min(presence.seats_taken, 255),
                                                  min(presence.seats, 255))
            + _put_text(presence.name, NAME_BYTES) + _put_text(presence.machine, MACHINE_BYTES))
    packet = _head(ANSWER) + body
    assert len(packet) <= QUERY_SIZE
    return packet


def parse_answer(data, nonce: bytes) -> Presence | None:
    """The presence in an ANSWER to the QUERY of `nonce`, or None."""
    if _kind(data) != ANSWER or len(data) > QUERY_SIZE:
        return None
    at = _HEADER.size
    if len(data) < at + 2 * ID_BYTES + 5 or bytes(data[at:at + ID_BYTES]) != nonce:
        return None
    ident = bytes(data[at + ID_BYTES:at + 2 * ID_BYTES])
    state, port, taken, seats = struct.unpack_from('<BHBB', data, at + 2 * ID_BYTES)
    name = _get_text(data, at + 2 * ID_BYTES + 5, NAME_BYTES)
    if name is None or state not in (FREE, ROOM, MATCH) or taken > seats:
        return None
    machine = _get_text(data, name[1], MACHINE_BYTES)
    if machine is None or machine[1] != len(data):
        return None
    if state == FREE and (port or seats):
        return None
    if state != FREE and not (invitation.MIN_PORT <= port <= invitation.MAX_PORT):
        return None
    return Presence(ident, name[0], state, port, machine[0], taken, seats)


# ---- the call ----

def _call_key(shared: bytes, call_id: bytes, caller_public: bytes, called_public: bytes) -> bytes:
    return hashlib.blake2b(shared + call_id + caller_public + called_public, digest_size=sealing.KEY_SIZE,
                           person=_KEY_LABEL).digest()


@dataclass(frozen=True)
class Call:
    """A CALL as the called PC sees it. `source` is the address it came from: the one the window shows. `role`: JOIN (the
    caller joins this PC's room) or HOST (the caller hosts `game`, a `machine`'s, and invites this PC)."""
    call_id: bytes
    public: bytes = field(repr=False)
    name: str
    pc_name: str
    source: str
    role: int = JOIN
    game: str = ''
    machine: str = ''

    def shown_name(self) -> str:
        return self.name or self.pc_name or self.source


def call(call_id: bytes, public: bytes, name: str, pc_name: str, role: int = JOIN, game: str = '', machine: str = '') -> bytes:
    """A CALL. Only a HOST call says a game: the one its player chose to invite the called PC to (never in an ANSWER)."""
    role = HOST if role == HOST else JOIN
    body = call_id + public + _put_text(name, NAME_BYTES) + _put_text(pc_name, NAME_BYTES) + bytes([role])
    if role == HOST:
        body += _put_text(game, GAME_BYTES) + _put_text(machine, MACHINE_BYTES)
    return _pad(_head(CALL) + body, CALL_SIZE)


def parse_call(data, source: str) -> Call | None:
    if _kind(data) != CALL or len(data) != CALL_SIZE:
        return None
    at = _HEADER.size
    call_id, public = bytes(data[at:at + ID_BYTES]), bytes(data[at + ID_BYTES:at + ID_BYTES + sealing.KEY_SIZE])
    name = _get_text(data, at + ID_BYTES + sealing.KEY_SIZE, NAME_BYTES)
    pc_name = _get_text(data, name[1], NAME_BYTES) if name else None
    if pc_name is None or pc_name[1] >= len(data):
        return None
    role, end = data[pc_name[1]], pc_name[1] + 1
    game = machine = ''
    if role == HOST:
        found_game = _get_text(data, end, GAME_BYTES)
        found_machine = _get_text(data, found_game[1], MACHINE_BYTES) if found_game else None
        if found_machine is None or not found_game[0]:
            return None
        game, machine, end = found_game[0], found_machine[0], found_machine[1]
    elif role != JOIN:
        return None
    if any(data[end:]):
        return None
    return Call(call_id, public, name[0], pc_name[0], source, role, game, machine)


def reply(call_id: bytes, state: int, public: bytes = b'', sealed: bytes = b'') -> bytes | None:
    """A REPLY, or None for an ACCEPTED one that would not fit (never longer than the CALL it answers)."""
    body = call_id + bytes([state])
    if state == ACCEPTED:
        if len(public) != sealing.KEY_SIZE or not 0 < len(sealed) <= 255:
            return None
        body += public + bytes([len(sealed)]) + sealed
    packet = _head(REPLY) + body
    return packet if len(packet) <= CALL_SIZE else None


def parse_reply(data, call_id: bytes) -> tuple[int, bytes, bytes] | None:
    """(state, the called PC's public key, the sealed invitation) of a REPLY to `call_id`, or None."""
    if _kind(data) != REPLY or len(data) > CALL_SIZE:
        return None
    at = _HEADER.size
    if len(data) < at + ID_BYTES + 1 or bytes(data[at:at + ID_BYTES]) != call_id:
        return None
    state = data[at + ID_BYTES]
    rest = bytes(data[at + ID_BYTES + 1:])
    if state in (RINGING, REFUSED, BUSY, PREPARING, NO_GAME):
        return (state, b'', b'') if not rest else None
    if state != ACCEPTED or len(rest) < sealing.KEY_SIZE + 1:
        return None
    public, length = rest[:sealing.KEY_SIZE], rest[sealing.KEY_SIZE]
    sealed = rest[sealing.KEY_SIZE + 1:]
    return (ACCEPTED, public, sealed) if length == len(sealed) and length > sealing.TAG_SIZE else None


def seal_invitation(private: bytes, call: Call, text: str) -> tuple[bytes, bytes] | None:
    """The called PC's side: (its public key, the invitation sealed for this call), or None for a caller key that is not one."""
    key, public = sealing.keypair(private)
    shared = sealing.shared(key, call.public)
    if shared is None:
        return None
    secret = _call_key(shared, call.call_id, call.public, public)
    return public, sealing.seal(secret, 0, text.encode('ascii'), call.call_id)


def seal_host_ack(private: bytes, call: Call) -> tuple[bytes, bytes] | None:
    """The called PC's yes to a HOST call: (its public key, HOST_ACK sealed for the caller), or None for a caller key that is
    not one. The same key then opens the caller's INVITE (counter 1)."""
    key, public = sealing.keypair(private)
    shared = sealing.shared(key, call.public)
    if shared is None:
        return None
    return public, sealing.seal(_call_key(shared, call.call_id, call.public, public), 0, HOST_ACK, call.call_id)


def invite(call_id: bytes, private: bytes, called_public: bytes, text: str) -> bytes | None:
    """The calling host's INVITE: its room's invitation sealed for the called PC that said yes (counter 1: the yes was 0)."""
    key, public = sealing.keypair(private)
    shared = sealing.shared(key, called_public)
    if shared is None:
        return None
    sealed = sealing.seal(_call_key(shared, call_id, public, called_public), 1, text.encode('ascii'), call_id)
    packet = _head(INVITE) + call_id + bytes([len(sealed)]) + sealed
    return packet if len(sealed) <= 255 and len(packet) <= CALL_SIZE else None


def parse_invite(data, call_id: bytes) -> bytes | None:
    """The sealed invitation of an INVITE for `call_id`, or None."""
    if _kind(data) != INVITE or len(data) > CALL_SIZE:
        return None
    at = _HEADER.size
    if len(data) < at + ID_BYTES + 1 or bytes(data[at:at + ID_BYTES]) != call_id:
        return None
    length, sealed = data[at + ID_BYTES], bytes(data[at + ID_BYTES + 1:])
    return sealed if length == len(sealed) and length > sealing.TAG_SIZE else None


def open_invite(private: bytes, call: Call, sealed: bytes, source: str, tests: bool = False) -> invitation.Invitation | None:
    """The called PC's side: the calling host's invitation, or None. It must name the address the INVITE came from (the
    caller's own room: an INVITE cannot send this PC to another one)."""
    key, public = sealing.keypair(private)
    shared = sealing.shared(key, call.public)
    if shared is None:
        return None
    plain = sealing.open_(_call_key(shared, call.call_id, call.public, public), 1, sealed, call.call_id)
    if plain is None:
        return None
    try:
        found = invitation.parse(plain.decode('ascii'), tests)
    except (UnicodeDecodeError, invitation.InvitationError):
        return None
    return found if found.address == source == call.source else None


def open_invitation(private: bytes, call_id: bytes, called_public: bytes, sealed: bytes, source: str,
                    tests: bool = False) -> invitation.Invitation | None:
    """The caller's side: the invitation in an accepted REPLY, or None. It must name the address the reply came from: a
    REPLY cannot send the caller to another PC."""
    key, public = sealing.keypair(private)
    shared = sealing.shared(key, called_public)
    if shared is None:
        return None
    plain = sealing.open_(_call_key(shared, call_id, public, called_public), 0, sealed, call_id)
    if plain is None:
        return None
    try:
        found = invitation.parse(plain.decode('ascii'), tests)
    except (UnicodeDecodeError, invitation.InvitationError):
        return None
    return found if found.address == source else None


# ---- the called PC: one object answers every packet ----

DECIDED_KEPT = 8                                                                  # decided calls whose reply is repeated


@dataclass
class _Ringing:
    call: Call
    started: float
    state: int = RINGING
    decided: float = 0.0


class Responder:
    """A visible PC's answers. `handle` takes one datagram and returns what to send back (at most one packet, to the source);
    `ringing` is the call to show; `prepare`, `accept`, `refuse` and `drop` are the player's answer to that very call (the
    `Call` object, so an answer can never go to another caller that reused its id). The clock is the caller's: `expire` is
    called with it on every packet and every timer, so a call ends on time even when nothing more arrives."""

    def __init__(self, presence: Presence, tests: bool = False):
        self.presence, self.tests = presence, tests
        self._buckets: dict[str, TokenBucket] = {}
        self._call_buckets: dict[str, TokenBucket] = {}
        self._all: TokenBucket | None = None
        self._refusals: dict[str, list[float]] = {}
        self._silenced: dict[str, float] = {}
        self._decided: dict[tuple[str, bytes], tuple[bytes, float]] = {}     # (source, call id) -> (reply, when)
        self.current: _Ringing | None = None
        self.counters = {'answered': 0, 'dropped': 0, 'calls': 0}
        # HOST calls this PC said yes to: (source, call id) -> (call, private key, when); their INVITE opens with that key
        self._joining: dict[tuple[str, bytes], tuple[Call, bytes, float]] = {}
        self.invited: dict[tuple[str, bytes], invitation.Invitation] = {}        # what those INVITEs carried

    @staticmethod
    def _bounded(table: dict) -> None:
        while len(table) >= SOURCES_REMEMBERED:          # the oldest goes: a flood cannot wipe every entry at once
            table.pop(next(iter(table)))

    def _bucket(self, table: dict, source: str, rate: float, burst: int, now: float) -> TokenBucket:
        bucket = table.get(source)
        if bucket is None:
            self._bounded(table)
            bucket = table[source] = TokenBucket(rate, burst, now)
        return bucket

    def _allowed(self, source: str, now: float, calls: bool) -> bool:
        if self._all is None:
            self._all = TokenBucket(ANSWERS_IN_ALL, ANSWERS_IN_ALL_BURST, now)
        until = self._silenced.get(source)
        if until is not None and now < until:
            return False
        table, rate, burst = ((self._call_buckets, CALL_PACKETS_PER_SOURCE, CALL_BURST) if calls
                              else (self._buckets, ANSWERS_PER_SOURCE, ANSWER_BURST))
        return self._bucket(table, source, rate, burst, now).take(now) and self._all.take(now)

    def _refused_by(self, source: str, now: float) -> None:
        """A refusal, or a ring nobody answered: three in five minutes silence the source for five minutes."""
        times = [t for t in self._refusals.pop(source, []) if now - t < SILENCE_SECONDS] + [now]
        self._bounded(self._refusals)
        self._refusals[source] = times
        if len(times) >= REFUSALS_BEFORE_SILENCE:
            self._silenced.pop(source, None)
            self._bounded(self._silenced)
            self._silenced[source] = now + SILENCE_SECONDS

    def handle(self, data, source: str, now: float) -> bytes | None:
        self.expire(now)
        kind = _kind(data)
        if kind is None or not is_local(source, self.tests):
            self.counters['dropped'] += 1
            return None
        if kind == QUERY:
            nonce = parse_query(data)
            if nonce is None or not self._allowed(source, now, False):
                self.counters['dropped'] += 1
                return None
            self.counters['answered'] += 1
            return answer(nonce, self.presence)
        if kind == CALL:
            found = parse_call(data, source)
            if found is None or not self._allowed(source, now, True):
                self.counters['dropped'] += 1
                return None
            kept = self._decided.get((source, found.call_id))
            if kept is not None:
                return kept[0]                                  # the caller repeats: the answer it was given
            ringing = self.current
            if ringing is not None and ringing.call == found:
                return reply(found.call_id, ringing.state)
            if ringing is not None:
                return reply(found.call_id, BUSY)
            self.current = _Ringing(found, now)
            self.counters['calls'] += 1
            return reply(found.call_id, RINGING)
        if kind == INVITE:
            if not self._allowed(source, now, True):
                self.counters['dropped'] += 1
                return None
            return self._invite(data, source, now)
        self.counters['dropped'] += 1
        return None

    def _invite(self, data, source: str, now: float) -> None:
        """The calling host's room, for a HOST call this PC said yes to: kept in `invited` (nothing is sent back)."""
        for (where, call_id), (call, private, _when) in list(self._joining.items()):
            if where != source or (where, call_id) in self.invited:
                continue
            sealed = parse_invite(data, call_id)
            found = open_invite(private, call, sealed, source, self.tests) if sealed is not None else None
            if found is not None:
                self.invited[(where, call_id)] = found
                return None
        self.counters['dropped'] += 1
        return None

    def accept_host(self, call: Call, private: bytes, now: float) -> bytes | None:
        """The player said yes to a HOST call: the REPLY with this PC's key and the sealed acknowledgement; the caller's
        INVITE then opens with `private`, kept for INVITE_WAIT_SECONDS."""
        self.expire(now)
        current = self._is(call, RINGING)
        if current is None or call.role != HOST:
            return None
        sealed = seal_host_ack(private, call)
        if sealed is None:
            return self._decide(current, reply(call.call_id, REFUSED), now)
        while len(self._joining) >= DECIDED_KEPT:
            self._joining.pop(next(iter(self._joining)))
        self._joining[(call.source, call.call_id)] = (call, private, now)
        return self._decide(current, reply(call.call_id, ACCEPTED, *sealed), now)

    def joining(self) -> list[tuple[str, bytes]]:
        """The HOST calls this PC said yes to whose room has not come yet: (source, call id)."""
        return [key for key in self._joining if key not in self.invited]

    def no_game(self, call: Call, now: float) -> bytes | None:
        """A JOIN call to a PC with no game ready to host: it ends at once and the caller is told so (not a refusal)."""
        self.expire(now)
        current = self._is(call, RINGING)
        return self._decide(current, reply(call.call_id, NO_GAME), now) if current is not None else None

    def ringing(self) -> Call | None:
        """The call waiting for this PC's answer: ringing, or said yes to while a room opens."""
        current = self.current
        return current.call if current is not None else None

    def _is(self, call: Call, *states: int) -> _Ringing | None:
        current = self.current
        return current if current is not None and current.call == call and current.state in states else None

    def _decide(self, current: _Ringing, packet: bytes, now: float) -> bytes:
        self.current = None
        while len(self._decided) >= DECIDED_KEPT:
            self._decided.pop(next(iter(self._decided)))
        self._decided[(current.call.source, current.call.call_id)] = (packet, now)
        return packet

    def prepare(self, call: Call, now: float) -> bytes | None:
        """The player said yes but has no room: the caller is told to wait while one opens."""
        self.expire(now)
        current = self._is(call, RINGING)
        if current is None:
            return None
        current.state, current.decided = PREPARING, now
        return reply(call.call_id, PREPARING)

    def accept(self, call: Call, private: bytes, invitation_text: str, now: float) -> bytes | None:
        """The player said yes: the REPLY that carries the sealed invitation (sent now, and again to the caller's repeats)."""
        self.expire(now)
        current = self._is(call, RINGING, PREPARING)
        if current is None:
            return None
        sealed = seal_invitation(private, call, invitation_text)
        packet = reply(call.call_id, ACCEPTED, *sealed) if sealed is not None else None
        return self._decide(current, packet or reply(call.call_id, REFUSED), now)

    def refuse(self, call: Call, now: float) -> bytes | None:
        """The player said no: counted towards silencing that source."""
        self.expire(now)
        current = self._is(call, RINGING, PREPARING)
        if current is None:
            return None
        self._refused_by(call.source, now)
        return self._decide(current, reply(call.call_id, REFUSED), now)

    def drop(self, call: Call, now: float) -> bytes | None:
        """The call cannot be served (the room is on another network): it ends, without counting as a refusal."""
        self.expire(now)
        current = self._is(call, RINGING, PREPARING)
        return self._decide(current, reply(call.call_id, REFUSED), now) if current is not None else None

    def expire(self, now: float) -> None:
        current = self.current
        if current is not None:
            if current.state == RINGING and now - current.started > RING_SECONDS:
                self.current = None
                self._refused_by(current.call.source, now)          # a ring left unanswered counts as a no
            elif current.state == PREPARING and now - current.decided > PREPARE_SECONDS:
                self.current = None
        for key in [key for key, (_packet, when) in self._decided.items() if now - when > KEEP_ANSWER_SECONDS]:
            del self._decided[key]
        for key in [key for key, (_call, _private, when) in self._joining.items() if now - when > INVITE_WAIT_SECONDS]:
            del self._joining[key]
            self.invited.pop(key, None)


# ---- the calling PC ----

class Caller:
    """One call from this PC: `packet` is the CALL to repeat until `take` returns an outcome. A HOST call that is accepted
    keeps the called PC's key (`called_public`) for `invite`."""

    def __init__(self, call_id: bytes, private: bytes, name: str, pc_name: str, target: str, tests: bool = False,
                 role: int = JOIN, game: str = '', machine: str = ''):
        self.call_id, self.private, self.target, self.tests = call_id, private, target, tests
        self.role = HOST if role == HOST else JOIN
        self.packet = call(call_id, sealing.keypair(private)[1], name, pc_name, self.role, game, machine)
        self.state = None               # None until the first reply, then RINGING, PREPARING, ACCEPTED, REFUSED, BUSY, NO_GAME
        self.found: invitation.Invitation | None = None
        self.called_public = b''
        self._invited = ''              # the one room text an INVITE seals (counter 1 is used for nothing else)

    def invite(self, text: str) -> bytes | None:
        """The INVITE that hands this PC's room to the called PC (an accepted HOST call only)."""
        if self.role != HOST or self.state != ACCEPTED or not self.called_public or self._invited not in ('', text):
            return None
        self._invited = text
        return invite(self.call_id, self.private, self.called_public, text)

    def take(self, data, source: str) -> int | None:
        """A datagram from `source`: the call's new state, or None when it is not this call's reply."""
        if source != self.target:
            return None
        parsed = parse_reply(data, self.call_id)
        if parsed is None:
            return None
        state, public, sealed = parsed
        if state == ACCEPTED and self.role == HOST:
            key, mine = sealing.keypair(self.private)
            shared = sealing.shared(key, public)
            plain = (sealing.open_(_call_key(shared, self.call_id, mine, public), 0, sealed, self.call_id)
                     if shared is not None else None)
            if plain != HOST_ACK:
                return None
            self.called_public = public
        elif state == ACCEPTED:
            found = open_invitation(self.private, self.call_id, public, sealed, source, self.tests)
            if found is None:
                return None
            self.found = found
        elif state == NO_GAME and self.role != JOIN:
            return None
        self.state = state
        return state
