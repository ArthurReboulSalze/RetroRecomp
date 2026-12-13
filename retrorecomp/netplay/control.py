"""The room's control stream (TCP, after the handshake): framed, tagged messages, and the display names. Pure.

    length u16 (payload only, <= 1024) | type u8 | sealed payload | tag 16
    ChaCha20-Poly1305 under K_tcp_dir (protocol 4, `sealing`): the nonce is seq (counts from 0 per direction, never sent),
    length and type are the associated data, in clear and covered by the tag

A wrong tag, a length above the limit, an unknown or unexpected type, a payload of the wrong size for its type or
bytes left over: `FrameError`, and the transport closes the connection with no detail to the peer. The reader keeps
at most 2,048 bytes. Every message is of a fixed size or has each variable field length-prefixed and bounded, and
`decode` accepts only the canonical form: a message that decodes encodes back to the same bytes (the fuzz test holds it).

The lobby (types 10 to 17; `lobby.py` holds its rules) rides the same stream and has its own version, `LOBBY_VERSION`, in
the host's ROSTER: a host of another lobby version is a stream that breaks the rules and the guest leaves. Host to guests:
ROSTER (the seats in order, the host first), CHAT (already stamped with the sender's name), SELECT (the game the host chose,
with what a guest compares), NOTICE (one short code, to one guest), BACK (the match is over, everybody is in the lobby again).
Guest to host: SAY (a line of chat), READY, ANSWER (what the guest's own library says about the host's pick).

The host's save (lobby version 4; Arthur, 17 November 2026: the host's saves are what everyone plays on, for that match only):
every LAUNCH is preceded by SAVE_HEAD (the size of the host game's save image, 0 for none, and its SHA-256), then SAVE_DATA
chunks in order, at most MAX_SAVE bytes in all. The guest's game plays on those bytes in memory and never writes them.

A match that runs takes a player or a spectator (lobby version 7, session ABI 11). A room holds up to its capacity of members
who may play and MAX_WATCHERS more who may only watch (guest ids below MAX_MEMBERS); a member that arrives during a match is
« waiting » (`Player.role`), and may ASK to play or to watch, which the host only sees. When the host lets one in, it gets
LAUNCH_LATE (the LAUNCH, its seat or spectator id, the image's frame, the match token and the seat mapper's state before that
frame), the host's save as for any launch, then STATE_HEAD (the image's size, at most MAX_STATE, and its SHA-256) and
STATE_DATA chunks in order. The image is checked again by the guest (size, SHA-256, the kit's header) and by the kit.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import hmac
import re
import struct
import unicodedata

from . import input_records as wire
from . import sealing

MAX_PAYLOAD = 1024
READ_BUFFER = 2048
WELCOME, REJECT, HELLO, LAUNCH, LAUNCHED, END, PING, PONG, BYE = range(1, 10)
ROSTER, CHAT, SELECT, NOTICE, BACK, SAY, READY, ANSWER = range(10, 18)
SAVE_HEAD, SAVE_DATA = 18, 19
LAUNCH_LATE, STATE_HEAD, STATE_DATA, ASK = 20, 21, 22, 23
LOBBY_VERSION = 8                           # 2: the LAUNCH carries the tier byte (the rollback cap); 3: a chat line may be a phrase;
                                            # 4: the host's save precedes every LAUNCH (SAVE_HEAD, SAVE_DATA); 5: the pick says how
                                            # its light guns are played (Game.gun_mode, gun_modes.py); 6: a check may say "found
                                            # without its report" (CHECK_NO_REPORT) or "its report was rebuilt" (CHECK_REBUILT);
                                            # 7: members during a match, roles, ASK, LAUNCH_LATE and the state image (session ABI 11)
                                            #    (extended before its release for M2: REJECT_PING with its figure, and a HELLO
                                            #    may end with an online ask's pass, PASS_BYTES)
                                            # 8: the pick and an answer carry their run options in clear (Game.run_options,
                                            #    Answer.run_options), so a room names the option that differs (Arthur, 7 Dec)
MAX_RUN_OPTIONS = 255                       # the bytes of a record's run options as ASCII JSON (simulation_identity.run_options)
MAX_SAVE = 2 * 1024 * 1024                  # the largest save image a host sends (session_pipe.MAX_SAVE)
SAVE_CHUNK = 1000                          # the bytes of one SAVE_DATA
MAX_GUN_MODE = 3                            # gun_modes.TWO_GUNS
MAX_PHRASE = 6                              # the in-game chat's ready-made phrases (session_pipe.PHRASES), sent by number
PHASE_LOBBY, PHASE_LAUNCHING, PHASE_PLAYING = 0, 1, 2
LOBBY_PHASES = range(3)
# CHECK_NO_REPORT: this PC has an export of the dump (its executable carries the dump's marker) but no conversion report beside
# it, and the collection could not recreate one. CHECK_REBUILT: the report beside it was rebuilt from the executable (its
# `rebuilt` key), which does not say what the check compares (lobby_check). Neither can be compared: the player is told what
# to copy or to reconvert.
CHECK_NONE, CHECK_ASKING, CHECK_SAME, CHECK_OTHER, CHECK_MISSING, CHECK_FAILED, CHECK_NO_REPORT, CHECK_REBUILT = range(8)
ANSWER_STATUSES = (CHECK_SAME, CHECK_OTHER, CHECK_MISSING, CHECK_FAILED, CHECK_NO_REPORT, CHECK_REBUILT)
SHARINGS = (0, 1, 2, 3)                     # seat_map.SHARINGS: one controller per player, input sharing "everyone", "turns",
                                            # the handhelds' link cable
MODE_PORTABLE, MODE_FULL = 0, 1             # what a guest compares: the identity without the learned paths, or the full one
NOTICE_CHAT_FAST, NOTICE_BAD_TEXT, NOTICE_BUSY = 1, 2, 3
NOTICES = range(1, 4)
BACK_REASONS = range(1, 13)                 # lobby.BACK_CODES: why a match ended, as the host saw it
MAX_CHAT_CHARS = 80
MAX_CHAT_BYTES = 320
MAX_TITLE_BYTES = 96
MAX_REASONS = 0x7f                          # the check's reason bits (lobby_check)
REJECT_FULL, REJECT_VERSION, REJECT_BUSY, REJECT_KICKED = 1, 2, 3, 4
REJECT_PING = 5                             # lobby 7, extended before its release (the lead, 7 Dec 2026): the link is above the
                                            # room's max ping (M2, the online list); the REJECT carries the figure (u16, ms)
MAX_PING_FIGURE = 60000
LAUNCHED_READY, LAUNCHED_NOT_OWNED, LAUNCHED_OTHER_STAMP, LAUNCHED_FAILED = 0, 1, 2, 3
BYE_REASONS = range(1, 5)       # the control BYE: 1 left, 2 room closed, 3 kicked, 4 error
MAX_NAME_BYTES = 48
MAX_NAME_CHARS = 16
MAX_SEATS = 4
MAX_WATCHERS = wire.MAX_WATCHERS            # members of a room who may only watch, beyond its capacity
MAX_MEMBERS = MAX_SEATS + MAX_WATCHERS      # guest ids are below this (the host is 0)
MAX_STATE = 16 * 1024 * 1024                # session_pipe.MAX_STATE, the kit's own bound: what a machine may hand over is measured
                                            # per machine (the late-join proof) and refused before a join when it is larger
STATE_CHUNK = 1000                          # the bytes of one STATE_DATA
ROLE_NONE, ROLE_WAITING, ROLE_JOINING, ROLE_WATCHING = 0, 1, 2, 3     # a member during a match (none: in the lobby, or in_match)
ROLES = range(4)
ASK_NONE, ASK_PLAY, ASK_WATCH = 0, 1, 2     # what a waiting member asked the host (shown to the host, never acted on alone)
ASKS = range(3)
MAX_OPTIONS = 512
MAX_ROLLBACK = 8                            # the tier byte of a LAUNCH: 0 the delay tier, 1 to 8 the rollback tier with that prediction cap
MAX_MACHINE = 16
_MACHINE = re.compile(r'[A-Za-z0-9_.+-]{1,16}')
_FROM_GUEST = frozenset((HELLO, LAUNCHED, END, PING, PONG, BYE, SAY, READY, ANSWER, ASK))
_FROM_HOST = frozenset((WELCOME, REJECT, LAUNCH, END, PING, PONG, BYE, ROSTER, CHAT, SELECT, NOTICE, BACK, SAVE_HEAD, SAVE_DATA,
                        LAUNCH_LATE, STATE_HEAD, STATE_DATA))
FROM_GUEST, FROM_HOST = _FROM_GUEST, _FROM_HOST


class FrameError(ValueError):
    """The stream broke the rules: the connection is closed."""


class OtherVersion(FrameError):
    """A ROSTER of another lobby version: the host runs another Retro-Recomp (the window says « update on both PCs »)."""


# ---- the messages ----

@dataclass(frozen=True)
class Welcome:
    guest_id: int
    capacity: int


@dataclass(frozen=True)
class Reject:
    reason: int
    figure: int = 0                 # REJECT_PING: the link the host measured, in ms


PASS_BYTES = 16                     # internet_key.PASS_BYTES: an online-list ask's pass (lobby 7, extended before its release)


@dataclass(frozen=True)
class Hello:
    version: tuple
    name: str
    passcode: bytes = b''           # the pass of the online ask that let this member in (PASS_BYTES), or none


@dataclass(frozen=True)
class Launch:
    match_id: int
    seat: int
    seats: int
    delay: int
    digest_every: int
    redundancy: int
    machine: str
    stamp: bytes
    rom_sha: bytes
    names: tuple
    options: str
    sharing: int = 0                # the input mode of the match (`seat_map`): one controller per player, everyone, turns
    rollback: int = 0               # the tier byte: 0 the delay tier, 1 to MAX_ROLLBACK the rollback tier with that prediction cap


@dataclass(frozen=True)
class LaunchLate:
    """A match that runs takes this guest: `launch` names its seat, or its spectator id (seats to seats + MAX_WATCHERS - 1) when
    `watch`; its game starts from the state before `start_frame`, which the image names with `token`; `seat_state` is the seat
    mapper's (sharing, token holder, previous control bits per seat) before that frame."""
    launch: Launch
    start_frame: int
    token: int
    watch: bool
    seat_state: tuple


@dataclass(frozen=True)
class StateHead:
    size: int                       # 1 to MAX_STATE
    sha256: bytes


@dataclass(frozen=True)
class StateData:
    offset: int
    data: bytes


@dataclass(frozen=True)
class Ask:
    want: int                       # ASK_PLAY, ASK_WATCH, or ASK_NONE (withdrawn)


@dataclass(frozen=True)
class SaveHead:
    size: int                       # 0: the host's game has no save; at most MAX_SAVE
    sha256: bytes


@dataclass(frozen=True)
class SaveData:
    offset: int
    data: bytes


@dataclass(frozen=True)
class Launched:
    match_id: int
    status: int


@dataclass(frozen=True)
class End:
    match_id: int
    reason: int
    who: int


@dataclass(frozen=True)
class Ping:
    time_ms: int


@dataclass(frozen=True)
class Pong:
    time_ms: int


@dataclass(frozen=True)
class Bye:
    reason: int


@dataclass(frozen=True)
class Player:
    """One seat of the roster, in seat order (the index is the seat; the host is seat 0, guest 0)."""
    guest: int
    name: str
    ready: bool = False
    in_match: bool = False
    check: int = CHECK_NONE
    role: int = ROLE_NONE           # during a match: waiting, being let in, or watching (lobby 7)
    asked: int = ASK_NONE           # a waiting member's ASK, for the host to see


@dataclass(frozen=True)
class Roster:
    revision: int                   # counts the changes the host made (16 bits, wraps)
    phase: int
    seats_max: int                  # the players the chosen game takes (0 when no game is chosen)
    selection: int                  # the number of the host's current pick (0: none)
    players: tuple
    sharing: int = 0                # the input mode the room is set to (`seat_map`), as the host's pick makes it effective
    vacant: int = 0                 # the seats of the match that runs nobody holds (a player may be let in; lobby 7)


@dataclass(frozen=True)
class Chat:
    sender: int                     # 0 the host, 1.. a guest (below MAX_MEMBERS)
    name: str                       # stamped by the host
    text: str                       # '' for a phrase
    phrase: int = 0                 # 1..MAX_PHRASE: a ready-made phrase, each player reads it in their language


@dataclass(frozen=True)
class Game:
    """The host's pick as a guest compares it with its own library (`lobby_check`). Digests are 32 bytes, 32 zero bytes
    meaning "none". `mode` says what is compared: the identity without the learned paths (PORTABLE, for a machine whose
    mixed-build gate passed) or the full simulation identity (FULL: `sources` is compared as well)."""
    mode: int
    schema: int
    seats_max: int
    machine: str
    converter: tuple
    rom: bytes
    engine: bytes
    options: bytes
    sources: bytes
    firmware: bytes
    title: str
    game_options: str = ''
    gun_mode: int = 0                # gun_modes.NONE / TURNS / GUN_AND_PAD / TWO_GUNS: how its light guns are played (lobby 5)
    # The host's own: its one gun is port 2's (gun_modes.gun_on_port2), so « a gun and a pad » is not offered. Not on the wire, not
    # in the digest nor in a comparison: a guest's copy of the pick says False, and only the host chooses the mode.
    gun_port2: bool = field(default=False, compare=False)
    # lobby 8: the identity's run options in clear (ASCII JSON, sorted keys), so a guest whose `options` digest differs can say
    # which option and how; never in the digest (the `options` digest already counts them); '' when they do not fit
    run_options: str = ''

    def digest(self) -> bytes:
        """The identity the LAUNCH carries as its stamp: what is compared in this mode, never the title or the options the
        host pushes (they have their own field)."""
        parts = [str(self.mode).encode(), str(self.schema).encode(), self.machine.encode('ascii'),
                 '.'.join(str(number) for number in self.converter).encode(), self.rom, self.engine, self.options, self.firmware]
        if self.mode == MODE_FULL:
            parts.append(self.sources)
        value = hashlib.sha256(b'retro-recomp-lobby-game\0')
        for part in parts:
            value.update(len(part).to_bytes(2, 'little') + part)
        return value.digest()


@dataclass(frozen=True)
class Select:
    ident: int                      # the number of this pick (16 bits, from 1): an answer names it, an old answer is ignored
    game: Game | None               # None: the host chose nothing (any more)


@dataclass(frozen=True)
class Notice:
    code: int


@dataclass(frozen=True)
class Back:
    match_id: int
    reason: int


@dataclass(frozen=True)
class Say:
    text: str                       # '' for a phrase
    phrase: int = 0


@dataclass(frozen=True)
class Ready:
    ready: bool


@dataclass(frozen=True)
class Answer:
    selection: int
    status: int
    reasons: int
    version: tuple                  # the converter version of the guest's own export (0.0.0 when it has none)
    run_options: str = ''           # lobby 8: the run options of that export in clear (as Game.run_options), '' for none


def _run_options_ok(text) -> bool:
    """Run options as they travel: ASCII JSON of a record (or ''), at most MAX_RUN_OPTIONS bytes."""
    if not isinstance(text, str) or len(text) > MAX_RUN_OPTIONS or not text.isascii():
        return False
    if not text:
        return True
    import json
    try:
        return isinstance(json.loads(text), dict)
    except ValueError:
        return False


def _take_run_options(cursor) -> str:
    length = cursor.unpack('<B')
    try:
        text = cursor.take(length).decode('ascii')
    except UnicodeDecodeError:
        raise FrameError('run options that are not ASCII') from None
    if not _run_options_ok(text):
        raise FrameError('run options that are not a record')
    return text


def _text_field(text: str, limit: int, what: str) -> bytes:
    raw = text.encode('utf-8')
    if not 0 < len(raw) <= limit:
        raise ValueError(f'{what} outside the rules')
    return raw


def _line(text: str, phrase: int) -> bytes:
    """A chat line on the wire: u8 phrase, then the text (u16 size, UTF-8) only when the phrase is 0."""
    if not 0 <= phrase <= MAX_PHRASE or (phrase and text):
        raise ValueError('a chat line outside the rules')
    if phrase:
        return struct.pack('<B', phrase)
    raw = _text_field(text, MAX_CHAT_BYTES, 'a line')
    return struct.pack('<BH', 0, len(raw)) + raw


def _read_line(cursor) -> tuple[str, int]:
    phrase = cursor.unpack('<B')
    if phrase > MAX_PHRASE:
        raise FrameError('a phrase the rules do not allow')
    return ('' if phrase else cursor.text('<H', MAX_CHAT_BYTES)), phrase


def _encode_lobby(message) -> tuple[int, bytes]:
    if isinstance(message, Roster):
        if not (message.phase in LOBBY_PHASES and 0 <= message.seats_max <= MAX_SEATS and 0 <= message.selection <= 0xffff
                and 0 <= message.revision <= 0xffff and 1 <= len(message.players) <= MAX_MEMBERS and message.sharing in SHARINGS
                and 0 <= message.vacant <= MAX_SEATS
                and all(0 <= player.guest < MAX_MEMBERS and player.role in ROLES and player.asked in ASKS
                        for player in message.players)):
            raise ValueError('a roster outside the rules')
        body = b''
        for player in message.players:
            raw = _text_field(player.name, MAX_NAME_BYTES, 'a name')
            body += struct.pack('<BBBBBBB', player.guest, int(player.ready), int(player.in_match), player.check, player.role,
                                player.asked, len(raw)) + raw
        return ROSTER, struct.pack('<BHBBBHB', LOBBY_VERSION, message.revision, message.phase, message.seats_max, message.sharing,
                                   message.selection, len(message.players)) + body + struct.pack('<B', message.vacant)
    if isinstance(message, Chat):
        if not 0 <= message.sender < MAX_MEMBERS:
            raise ValueError('a chat line outside the rules')
        name = _text_field(message.name, MAX_NAME_BYTES, 'a name')
        return CHAT, struct.pack('<BB', message.sender, len(name)) + name + _line(message.text, message.phrase)
    if isinstance(message, Select):
        game = message.game
        if not 0 < message.ident <= 0xffff:
            raise ValueError('a selection number outside the rules')
        if game is None:
            return SELECT, struct.pack('<HB', message.ident, 0)
        if (not _MACHINE.fullmatch(game.machine) or game.mode not in (MODE_PORTABLE, MODE_FULL) or not 0 <= game.seats_max <= MAX_SEATS
                or not 0 <= game.schema <= 255 or len(game.converter) != 3 or not all(0 <= number <= 0xffff for number in game.converter)
                or any(len(digest) != 32 for digest in (game.rom, game.engine, game.options, game.sources, game.firmware))
                or len(game.game_options) > MAX_OPTIONS or not game.game_options.isascii()
                or not (isinstance(game.gun_mode, int) and 0 <= game.gun_mode <= MAX_GUN_MODE)
                or not _run_options_ok(game.run_options)):
            raise ValueError('a game outside the rules')
        title, machine = _text_field(game.title, MAX_TITLE_BYTES, 'a title'), game.machine.encode('ascii')
        options = game.game_options.encode('ascii')
        return SELECT, b''.join((struct.pack('<HBBBB', message.ident, 1, game.mode, game.schema, game.seats_max),
                                 struct.pack('<B', len(machine)), machine, struct.pack('<3H', *game.converter),
                                 game.rom, game.engine, game.options, game.sources, game.firmware,
                                 struct.pack('<B', len(title)), title, struct.pack('<H', len(options)), options,
                                 struct.pack('<B', game.gun_mode), struct.pack('<B', len(game.run_options)),
                                 game.run_options.encode('ascii')))
    if isinstance(message, Notice):
        return NOTICE, struct.pack('<B', message.code)
    if isinstance(message, Back):
        return BACK, struct.pack('<IB', message.match_id, message.reason)
    if isinstance(message, Say):
        return SAY, _line(message.text, message.phrase)
    if isinstance(message, Ready):
        return READY, struct.pack('<B', int(bool(message.ready)))
    if isinstance(message, Ask):
        if message.want not in ASKS:
            raise ValueError('an ask outside the rules')
        return ASK, struct.pack('<B', message.want)
    if not (0 <= message.reasons <= MAX_REASONS and len(message.version) == 3 and all(0 <= number <= 0xffff for number in message.version)
            and 0 < message.selection <= 0xffff and _run_options_ok(message.run_options)):
        raise ValueError('an answer outside the rules')
    return ANSWER, struct.pack('<HBB3HB', message.selection, message.status, message.reasons, *message.version,
                               len(message.run_options)) + message.run_options.encode('ascii')


def valid_tier_byte(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= MAX_ROLLBACK


def encode(message) -> tuple[int, bytes]:
    """(type, payload) of a message."""
    if isinstance(message, (Roster, Chat, Select, Notice, Back, Say, Ready, Answer, Ask)):
        return _encode_lobby(message)
    if isinstance(message, Welcome):
        if not (1 <= message.guest_id < MAX_MEMBERS and 2 <= message.capacity <= MAX_SEATS):
            raise ValueError('a welcome outside the rules')
        return WELCOME, struct.pack('<BB', message.guest_id, message.capacity)
    if isinstance(message, Reject):
        if message.reason == REJECT_PING:
            return REJECT, struct.pack('<BH', message.reason, min(max(message.figure, 0), MAX_PING_FIGURE))
        return REJECT, struct.pack('<B', message.reason)
    if isinstance(message, Hello):
        name = message.name.encode('utf-8')
        if not 0 < len(name) <= MAX_NAME_BYTES:
            raise ValueError('a name outside the rules')
        if message.passcode and len(message.passcode) != PASS_BYTES:
            raise ValueError('a pass outside the rules')
        return HELLO, struct.pack('<3HB', *message.version, len(name)) + name + bytes(message.passcode)
    if isinstance(message, Launch):
        return LAUNCH, _launch_body(message)
    if isinstance(message, LaunchLate):
        launch, state = message.launch, message.seat_state
        seated = 1 <= launch.seat < launch.seats if not message.watch else launch.seats <= launch.seat < launch.seats + MAX_WATCHERS
        if (not seated or not 2 <= launch.seats <= MAX_SEATS or not 1 <= message.start_frame <= 0xffffffff
                or not 0 <= message.token <= 0xffffffffffffffff or len(state) != 3 or state[0] not in SHARINGS
                or not 0 <= state[1] < MAX_SEATS or len(state[2]) != launch.seats
                or not all(0 <= bits <= 0xffff for bits in state[2])):
            raise ValueError('a late launch outside the rules')
        return LAUNCH_LATE, _launch_body(launch) + struct.pack('<IQBBB', message.start_frame, message.token, int(message.watch),
                                                               state[0], state[1]) + struct.pack(f'<{launch.seats}H', *state[2])
    if isinstance(message, StateHead):
        if not 0 < message.size <= MAX_STATE or len(message.sha256) != 32:
            raise ValueError('a state head outside the rules')
        return STATE_HEAD, struct.pack('<I', message.size) + message.sha256
    if isinstance(message, StateData):
        if not 0 < len(message.data) <= STATE_CHUNK or not 0 <= message.offset < MAX_STATE:
            raise ValueError('a state chunk outside the rules')
        return STATE_DATA, struct.pack('<I', message.offset) + message.data
    if isinstance(message, Launched):
        return LAUNCHED, struct.pack('<IB', message.match_id, message.status)
    if isinstance(message, SaveHead):
        if not 0 <= message.size <= MAX_SAVE or len(message.sha256) != 32:
            raise ValueError('a save head outside the rules')
        return SAVE_HEAD, struct.pack('<I', message.size) + message.sha256
    if isinstance(message, SaveData):
        if not 0 < len(message.data) <= SAVE_CHUNK or not 0 <= message.offset < MAX_SAVE:
            raise ValueError('a save chunk outside the rules')
        return SAVE_DATA, struct.pack('<I', message.offset) + message.data
    if isinstance(message, End):
        return END, struct.pack('<IBB', message.match_id, message.reason, message.who)
    if isinstance(message, Ping):
        return PING, struct.pack('<I', message.time_ms & 0xffffffff)
    if isinstance(message, Pong):
        return PONG, struct.pack('<I', message.time_ms & 0xffffffff)
    if isinstance(message, Bye):
        return BYE, struct.pack('<B', message.reason)
    raise TypeError('not a control message')


def _launch_body(message: Launch) -> bytes:
    if (not _MACHINE.fullmatch(message.machine) or len(message.names) > MAX_SEATS or len(message.options) > MAX_OPTIONS
            or message.sharing not in SHARINGS or not valid_tier_byte(message.rollback)
            or len(message.stamp) != 32 or len(message.rom_sha) != 32 or not message.options.isascii()
            or any(not 0 < len(name.encode('utf-8')) <= MAX_NAME_BYTES for name in message.names)):
        raise ValueError('a launch outside the rules')
    machine = message.machine.encode('ascii')
    names = b''.join(struct.pack('<B', len(raw)) + raw for raw in (name.encode('utf-8') for name in message.names))
    options = message.options.encode('ascii')
    return b''.join((struct.pack('<IBBBHBBB', message.match_id, message.seat, message.seats, message.delay,
                                 message.digest_every, message.redundancy, message.sharing, message.rollback),
                     struct.pack('<B', len(machine)), machine, message.stamp, message.rom_sha,
                     struct.pack('<B', len(message.names)), names, struct.pack('<H', len(options)), options))


def _decode_name(raw: bytes) -> str:
    if not raw or len(raw) > MAX_NAME_BYTES:
        raise FrameError('a name of the wrong size')
    try:
        return raw.decode('utf-8')
    except UnicodeDecodeError:
        raise FrameError('a name that is not UTF-8') from None


def decode(kind: int, payload: bytes):
    """The message of a frame, or `FrameError` (a wrong size, a field out of its range, bytes left over)."""
    try:
        return _decode(kind, payload)
    except (struct.error, IndexError):
        raise FrameError('a message cut short') from None


def _decode(kind: int, payload: bytes):
    size = len(payload)
    if kind == WELCOME and size == 2:
        guest_id, capacity = struct.unpack('<BB', payload)
        if 1 <= guest_id < MAX_MEMBERS and 2 <= capacity <= MAX_SEATS:
            return Welcome(guest_id, capacity)
    elif kind == REJECT and size == 1:
        if payload[0] in (REJECT_FULL, REJECT_VERSION, REJECT_BUSY, REJECT_KICKED):
            return Reject(payload[0])
    elif kind == REJECT and size == 3:
        reason, figure = struct.unpack('<BH', payload)
        if reason == REJECT_PING and figure <= MAX_PING_FIGURE:
            return Reject(reason, figure)
    elif kind == HELLO and size >= 7:
        major, minor, patch, length = struct.unpack_from('<3HB', payload)
        if size == 7 + length:
            return Hello((major, minor, patch), _decode_name(payload[7:]))
        if size == 7 + length + PASS_BYTES:
            return Hello((major, minor, patch), _decode_name(payload[7:7 + length]), bytes(payload[7 + length:]))
    elif kind == LAUNCH:
        launch, offset = _decode_launch(payload)
        if offset != len(payload):
            raise FrameError('a launch with bytes left over')
        return launch
    elif kind == LAUNCH_LATE:
        return _decode_late(payload)
    elif kind == STATE_HEAD and size == 36:
        total = struct.unpack_from('<I', payload)[0]
        if 0 < total <= MAX_STATE:
            return StateHead(total, payload[4:])
    elif kind == STATE_DATA and 4 < size <= 4 + STATE_CHUNK:
        offset = struct.unpack_from('<I', payload)[0]
        if offset < MAX_STATE:
            return StateData(offset, payload[4:])
    elif kind == SAVE_HEAD and size == 36:
        total = struct.unpack_from('<I', payload)[0]
        if total <= MAX_SAVE:
            return SaveHead(total, payload[4:])
    elif kind == SAVE_DATA and 4 < size <= 4 + SAVE_CHUNK:
        offset = struct.unpack_from('<I', payload)[0]
        if offset < MAX_SAVE:
            return SaveData(offset, payload[4:])
    elif kind == LAUNCHED and size == 5:
        match_id, status = struct.unpack('<IB', payload)
        if status <= LAUNCHED_FAILED:
            return Launched(match_id, status)
    elif kind == END and size == 6:
        match_id, reason, who = struct.unpack('<IBB', payload)
        if reason in BYE_REASONS_WIRE and (who < MAX_SEATS or who == 0xff):
            return End(match_id, reason, who)
    elif kind in (PING, PONG) and size == 4:
        return (Ping if kind == PING else Pong)(struct.unpack('<I', payload)[0])
    elif kind == BYE and size == 1:
        if payload[0] in BYE_REASONS:
            return Bye(payload[0])
    elif ROSTER <= kind <= ANSWER or kind == ASK:
        return _decode_lobby(kind, payload)
    raise FrameError('a message the rules do not allow')


BYE_REASONS_WIRE = range(1, 9)       # the datagram BYE reasons (input_records.BYE_*): an END carries one of them


def _flag(value: int) -> bool:
    if value > 1:
        raise FrameError('a flag that is neither 0 nor 1')
    return bool(value)


class _Cursor:
    """Bounded reading of a payload: a field that goes past the end is a `FrameError`, and `done` demands that nothing is left."""

    def __init__(self, payload: bytes):
        self.payload, self.offset = payload, 0

    def take(self, size: int) -> bytes:
        raw = self.payload[self.offset:self.offset + size]
        if len(raw) != size:
            raise FrameError('a message cut short')
        self.offset += size
        return raw

    def unpack(self, form: str):
        values = struct.unpack(form, self.take(struct.calcsize(form)))
        return values if len(values) > 1 else values[0]

    def text(self, size_form: str, limit: int) -> str:
        size = self.unpack(size_form)
        if not 0 < size <= limit:
            raise FrameError('a text field of the wrong size')
        try:
            return self.take(size).decode('utf-8')
        except UnicodeDecodeError:
            raise FrameError('a text field that is not UTF-8') from None

    def done(self) -> None:
        if self.offset != len(self.payload):
            raise FrameError('bytes left over')


def _decode_lobby(kind: int, payload: bytes):
    cursor = _Cursor(payload)
    if kind == ROSTER:
        version, revision, phase, seats_max, sharing, selection, count = cursor.unpack('<BHBBBHB')
        if version != LOBBY_VERSION:
            raise OtherVersion('a roster of another lobby version')
        if (phase not in LOBBY_PHASES or seats_max > MAX_SEATS or sharing not in SHARINGS
                or not 1 <= count <= MAX_MEMBERS):
            raise FrameError('a roster the rules do not allow')
        players = []
        for _ in range(count):
            guest, ready, in_match, check, role, asked = cursor.unpack('<BBBBBB')
            if guest >= MAX_MEMBERS or check > CHECK_REBUILT or role not in ROLES or asked not in ASKS:
                raise FrameError('a seat the rules do not allow')
            players.append(Player(guest, cursor.text('<B', MAX_NAME_BYTES), _flag(ready), _flag(in_match), check, role, asked))
        vacant = cursor.unpack('<B')
        cursor.done()
        if vacant > MAX_SEATS:
            raise FrameError('a roster the rules do not allow')
        return Roster(revision, phase, seats_max, selection, tuple(players), sharing, vacant)
    if kind == CHAT:
        sender, name_size = cursor.unpack('<BB')
        if sender >= MAX_MEMBERS or not 0 < name_size <= MAX_NAME_BYTES:
            raise FrameError('a chat line the rules do not allow')
        name = _decode_name(cursor.take(name_size))
        text, phrase = _read_line(cursor)
        cursor.done()
        return Chat(sender, name, text, phrase)
    if kind == SELECT:
        ident, present = cursor.unpack('<HB')
        if ident == 0 or present > 1:
            raise FrameError('a selection the rules do not allow')
        if not present:
            cursor.done()
            return Select(ident, None)
        mode, schema, seats_max, length = cursor.unpack('<BBBB')
        if mode not in (MODE_PORTABLE, MODE_FULL) or seats_max > MAX_SEATS or not 0 < length <= MAX_MACHINE:
            raise FrameError('a game the rules do not allow')
        try:
            machine = cursor.take(length).decode('ascii')
        except UnicodeDecodeError:
            raise FrameError('a machine id that is not ASCII') from None
        if not _MACHINE.fullmatch(machine):
            raise FrameError('a machine id that is not plain')
        converter = tuple(cursor.unpack('<3H'))
        digests = [cursor.take(32) for _ in range(5)]
        title = cursor.text('<B', MAX_TITLE_BYTES)
        options_size = cursor.unpack('<H')
        if options_size > MAX_OPTIONS:
            raise FrameError('options of the wrong size')
        try:
            options = cursor.take(options_size).decode('ascii')
        except UnicodeDecodeError:
            raise FrameError('options that are not ASCII') from None
        gun_mode = cursor.unpack('<B')
        if gun_mode > MAX_GUN_MODE:
            raise FrameError('a gun mode the rules do not know')
        run_options = _take_run_options(cursor)
        cursor.done()
        return Select(ident, Game(mode, schema, seats_max, machine, converter, *digests, title, options, gun_mode,
                                  run_options=run_options))
    if kind == NOTICE:
        code = cursor.unpack('<B')
        cursor.done()
        if code in NOTICES:
            return Notice(code)
    elif kind == BACK:
        match_id, reason = cursor.unpack('<IB')
        cursor.done()
        if reason in BACK_REASONS:
            return Back(match_id, reason)
    elif kind == SAY:
        text, phrase = _read_line(cursor)
        cursor.done()
        return Say(text, phrase)
    elif kind == READY:
        ready = _flag(cursor.unpack('<B'))
        cursor.done()
        return Ready(ready)
    elif kind == ASK:
        want = cursor.unpack('<B')
        cursor.done()
        if want in ASKS:
            return Ask(want)
    elif kind == ANSWER:
        selection, status, reasons, *version = cursor.unpack('<HBB3H')
        run_options = _take_run_options(cursor)
        cursor.done()
        if status in ANSWER_STATUSES and reasons <= MAX_REASONS and selection > 0:
            return Answer(selection, status, reasons, tuple(version), run_options)
    raise FrameError('a message the rules do not allow')


def _decode_late(payload: bytes) -> LaunchLate:
    launch, offset = _decode_launch(payload)
    start_frame, token, watch, sharing, holder = struct.unpack_from('<IQBBB', payload, offset)
    offset += 15
    previous = struct.unpack_from(f'<{launch.seats}H', payload, offset)
    offset += 2 * launch.seats
    seated = 1 <= launch.seat < launch.seats if not watch else launch.seats <= launch.seat < launch.seats + MAX_WATCHERS
    if (offset != len(payload) or watch > 1 or not seated or not 2 <= launch.seats <= MAX_SEATS or start_frame == 0
            or sharing not in SHARINGS or holder >= launch.seats):
        raise FrameError('a late launch the rules do not allow')
    return LaunchLate(launch, start_frame, token, bool(watch), (sharing, holder, tuple(previous)))


def _decode_launch(payload: bytes) -> tuple[Launch, int]:
    match_id, seat, seats, delay, digest_every, redundancy, sharing, rollback = struct.unpack_from('<IBBBHBBB', payload)
    offset = 12
    if sharing not in SHARINGS:
        raise FrameError('a launch with an input mode that does not exist')
    if rollback > MAX_ROLLBACK:
        raise FrameError('a launch with a prediction cap beyond the bound')
    length = payload[offset]
    offset += 1
    machine_raw = payload[offset:offset + length]
    offset += length
    if length > MAX_MACHINE or len(machine_raw) != length:
        raise FrameError('a launch with a machine id of the wrong size')
    try:
        machine = machine_raw.decode('ascii')
    except UnicodeDecodeError:
        raise FrameError('a launch with a machine id that is not ASCII') from None
    if not _MACHINE.fullmatch(machine):
        raise FrameError('a launch with a machine id that is not plain')
    stamp, rom_sha = payload[offset:offset + 32], payload[offset + 32:offset + 64]
    offset += 64
    count = payload[offset]
    offset += 1
    if len(stamp) != 32 or len(rom_sha) != 32 or count > MAX_SEATS:
        raise FrameError('a launch cut short')
    names = []
    for _ in range(count):
        size = payload[offset]
        raw = payload[offset + 1:offset + 1 + size]
        if len(raw) != size:
            raise FrameError('a launch cut short')
        names.append(_decode_name(raw))
        offset += 1 + size
    options_size, = struct.unpack_from('<H', payload, offset)
    offset += 2
    options_raw = payload[offset:offset + options_size]
    offset += options_size
    if options_size > MAX_OPTIONS or len(options_raw) != options_size:
        raise FrameError('a launch with options of the wrong size')
    try:
        options = options_raw.decode('ascii')
    except UnicodeDecodeError:
        raise FrameError('a launch with options that are not ASCII') from None
    return Launch(match_id, seat, seats, delay, digest_every, redundancy, machine, stamp, rom_sha, tuple(names), options, sharing,
                  rollback), offset


# ---- frames ----

class FrameWriter:
    """Seals messages in order: the sequence number is the count of frames sent, never put on the wire."""

    def __init__(self, key: bytes):
        self._key, self._seq = key, 0

    def seal(self, message) -> bytes:
        kind, payload = encode(message)
        if len(payload) > MAX_PAYLOAD:
            raise ValueError('a control message above the limit')
        head = struct.pack('<HB', len(payload), kind)
        sealed = sealing.seal(self._key, self._seq, payload, head)
        self._seq += 1
        return head + sealed


class FrameReader:
    """Whole, verified messages out of the bytes read so far. `allowed`: the types the peer may send."""

    def __init__(self, key: bytes, allowed: frozenset):
        self._key, self._allowed, self._seq = key, allowed, 0
        self._buffer = bytearray()

    def feed(self, data: bytes) -> list:
        """The messages now complete, in order; `FrameError` for anything that breaks the rules."""
        self._buffer += data
        messages = []
        while len(self._buffer) >= 3:
            length, kind = struct.unpack_from('<HB', self._buffer)
            if length > MAX_PAYLOAD or kind not in self._allowed:
                raise FrameError('a frame outside the rules')     # refused on its header, before the payload is read
            total = 3 + length + 16
            if len(self._buffer) < total:
                break
            payload = sealing.open_(self._key, self._seq, bytes(self._buffer[3:total]), bytes(self._buffer[:3]))
            if payload is None:
                raise FrameError('a frame that does not verify')
            self._seq += 1
            del self._buffer[:total]
            messages.append(decode(kind, payload))
        if len(self._buffer) > READ_BUFFER:
            raise FrameError('too many bytes waiting')
        return messages


# ---- names (the review's 2.8) ----

_REMOVED = frozenset(('Cc', 'Cf', 'Cs', 'Co', 'Cn'))


def display_name(raw, fallback: str = '') -> str:
    """A name as everyone sees it: strict UTF-8 (rejected, not repaired), NFC, control, format, surrogate, private-use
    and unassigned characters removed, runs of white space made one space, trimmed, at most 16 characters and 48 bytes.
    `fallback` when nothing is left (or the bytes were not UTF-8)."""
    if isinstance(raw, (bytes, bytearray)):
        try:
            text = bytes(raw[:MAX_NAME_BYTES * 2]).decode('utf-8')
        except UnicodeDecodeError:
            return fallback
    else:
        text = str(raw)[:MAX_NAME_BYTES * 2]
    text = unicodedata.normalize('NFC', text)
    spaced = ''.join(' ' if char.isspace() else char for char in text)
    kept = ''.join(char for char in spaced if unicodedata.category(char) not in _REMOVED)
    name = ' '.join(kept.split())[:MAX_NAME_CHARS].rstrip()
    while len(name.encode('utf-8')) > MAX_NAME_BYTES:
        name = name[:-1].rstrip()
    return name or fallback


def unique_name(name: str, taken) -> str:
    """`name`, or "name (2)", "name (3)"... the first that nobody has, still within 16 characters."""
    taken = {item.casefold() for item in taken}
    if name.casefold() not in taken:
        return name
    for number in range(2, 100):
        suffix = f' ({number})'
        candidate = name[:MAX_NAME_CHARS - len(suffix)].rstrip() + suffix
        if candidate.casefold() not in taken:
            return candidate
    return name[:MAX_NAME_CHARS - 4] + f'#{len(taken) % 1000}'
