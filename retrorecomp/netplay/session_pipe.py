"""The pipe between the netplay worker and a game in a session: its messages, encoded and decoded.

The specification is `native/hostkit/hostkit_session.h` (RRHK_SESSION_ABI). Every message, both ways, is
`u16 type, u16 payload length, payload`, little-endian, at most MAX_PAYLOAD bytes. The numbers below repeat the
header's; `tests/test_netplay_lockstep.py` compares each of them with the header, so the two cannot drift apart.
"""
from __future__ import annotations

from dataclasses import dataclass
import struct
import unicodedata

ABI = 11                     # 2: restart for everyone (SYS_RESTART in LOCAL, RUN_RESET in RUN); 3: the chat and the turn notices;
                             # 4: the host's quick save and load for everyone (SYS_STATE_*, RUN_STATE_*); 5: a driven machine with
                             # snapshots takes silent RUNs (rollback for every machine); 6: HELLO carries the game's run-changing
                             # options (the host's go to every seat); 7: the sticks travel (LOCAL and RUN carry AXES int8 values);
                             # 8: the host's save travels (HELLO says its size, SAVE_OUT gives it, SAVE_IN hands it to a guest);
                             # 9: the host changes an option in a match (RELAUNCH, STOP_RELAUNCH) and types on a computer (LOCAL
                             # and RUN carry its keys: CAP_KEYBOARD, SYS_KEYBOARD, RUN_KEYS); the shared controls from the game
                             # (SYS_PASS, SYS_SHARE_*: pass them, give them, switch the mode) and who holds them (TURNS);
                             # 10: the light guns and the mice travel (HELLO's pointer port, LOCAL's and RUN's pointers:
                             # CAP_POINTER, RUN_POINTER); 11: joining a match that runs and watching one (EXPORT, STATE_OUT,
                             # STATE_IN, SETUP_LATE, SETUP_WATCH, NOTICE_SEAT)
MAX_PAYLOAD = 4096
MAX_RING = 64
MAX_OPTIONS = 1024           # RRHK_SESSION_MAX_OPTIONS: the run-changing options a HELLO may carry
ENV = 'RETRORECOMP_NETPLAY_PIPE'
# A link session's game is started with this in its environment (the consoles it may run: SETUP's ports say how many it has):
# a machine that builds its consoles before HELLO (the Game Boy Advance's engine) learns it there; the others read SETUP_LINK.
LINK_ENV = 'RETRORECOMP_NETPLAY_LINK'
HOST_ENV = 'RETRORECOMP_NETPLAY_HOST'        # 1: this game is the match's host, whose own save every seat plays on (rrhk_arcade.c match_guns)
MAX_PLAYERS = 4              # RRHK_MAX_PLAYERS: the port words a RUN may carry

# game -> worker
MSG_HELLO, MSG_LOCAL, MSG_DONE, MSG_DIGEST_OF, MSG_REFUSED, MSG_EXIT, MSG_CHAT_OUT, MSG_SAVE_OUT = 1, 2, 3, 4, 5, 6, 7, 8
MSG_RELAUNCH = 9
MSG_STATE_OUT = 10           # the host's state image after an EXPORT (session ABI 11)
# worker -> game
MSG_SETUP, MSG_RUN, MSG_SAVE, MSG_LOAD, MSG_DIGEST, MSG_PAUSE, MSG_NOTICE, MSG_PACE, MSG_STOP, MSG_CHAT_SHOW, MSG_SAVE_IN = range(32, 43)
MSG_TURNS = 43
MSG_EXPORT, MSG_STATE_IN = 44, 45                       # session ABI 11
MAX_STATE = 16 * 1024 * 1024 # RRHK_SESSION_MAX_STATE: the largest state image a game sends or takes
STATE_MAGIC = b'RRS1'
STATE_HEADER = 33            # RRHK_STATE_HEADER: the kit's header of a state image, without the machine's name
MAX_SAVE = 2 * 1024 * 1024   # RRHK_SESSION_MAX_SAVE: the largest save image a game gives or takes
SAVE_CHUNK = 4000            # the data of one SAVE_OUT / SAVE_IN

CAP_SNAPSHOT, CAP_DIGEST, CAP_POINTER, CAP_AXES, CAP_KEYBOARD, CAP_DRIVEN, CAP_LINK = 1, 2, 4, 8, 16, 32, 64
CAP_GUN_PAD = 128            # a one-gun game still reads port 2's pad beside the gun: « a gun and a pad » can play
SETUP_GUEST, SETUP_LINK, SETUP_LATE, SETUP_WATCH = 1, 2, 4, 8
WATCH_SEAT = 0xff            # SETUP's seat for a spectator
RUN_SILENT, RUN_RESET, RUN_STATE_SAVE, RUN_STATE_LOAD, RUN_AXES, RUN_KEYS = 1, 2, 4, 8, 16, 32
RUN_POINTER = 64             # the RUN carries every port's pointer after the keys (session ABI 10)
# A pointer (session ABI 10): i16 x, i16 y, u8 bits. A gun's x and y are its picture position (-1 off the picture), a computer's
# mouse the movement of the frame. A peer's values are clamped to +-POINTER_LIMIT and its unknown bits dropped, here as in the kit.
POINTER_BYTES = 5
POINTER_LIMIT = 1023
PTR_FIRE, PTR_AUX, PTR_SECONDARY, PTR_START, PTR_PAUSE, PTR_TURBO, PTR_OFFSCREEN = 1, 2, 4, 8, 16, 32, 64
PTR_BITS = 127
NO_POINTER = (-1, -1, PTR_OFFSCREEN)        # off the picture, no button: a seat that does not aim
MAX_GUNS = 2                 # HELLO: the guns a game reads (0: none, or a computer's mouse with CAP_POINTER)
KEY_BYTES = 16               # RRHK_KEY_BYTES: the keys the host types on a computer, one bit per key (session ABI 9)
NO_KEYS = bytes(KEY_BYTES)
AXES = 4                     # RRHK_AXES: LX, LY, RX, RY per player, int8 (-127..127) in LOCAL and RUN
NO_AXES = (0,) * AXES
RUN_ACTIONS = (0, RUN_RESET, RUN_STATE_SAVE, RUN_STATE_LOAD)       # at most one of them before a frame
SYS_PAUSE, SYS_RESTART, SYS_STATE_SAVE, SYS_STATE_LOAD, SYS_KEYBOARD = 1, 2, 4, 8, 16
SYS_PASS, SYS_SHARE_ALL, SYS_SHARE_TURNS = 32, 64, 128     # the shared controls: pass (to a seat), the host's mode switch
SYS_PASS_TO_SHIFT, SYS_PASS_TO_MASK = 8, 0x0700            # with SYS_PASS, the host's target seat + 1 (0: the next seat)
SHARING_PER_PLAYER, SHARING_EVERYONE, SHARING_TURNS, SHARING_LINK = 0, 1, 2, 3      # TURNS: the mode in force
REFUSED_OPTION, REFUSED_SNAPSHOT, REFUSED_COMMAND = 1, 2, 3
EXIT_CLOSED, EXIT_LOST, EXIT_STOPPED, EXIT_FAILED = 1, 2, 3, 4
NOTICE_WAITING, NOTICE_RESUMED, NOTICE_LEFT, NOTICE_TURN, NOTICE_YOUR_TURN, NOTICE_CHAT_SLOW, NOTICE_SEAT = 1, 2, 3, 4, 5, 6, 7
CHAT_MAX_TEXT, CHAT_MAX_NAME = 80, 16
PHRASE_GG, PHRASE_READY, PHRASE_AGAIN, PHRASE_PAUSE, PHRASE_MOMENT, PHRASE_THANKS = 1, 2, 3, 4, 5, 6
PHRASE_COUNT = 6
# The phrases a player sends with one press, by number (every game shows them in its own language; the lobby too).
PHRASES = {PHRASE_GG: 'GG', PHRASE_READY: 'Ready?', PHRASE_AGAIN: 'Again?', PHRASE_PAUSE: 'Pause please',
           PHRASE_MOMENT: 'One moment', PHRASE_THANKS: 'Thanks!'}
STOP_HOST_CLOSED, STOP_DESYNC, STOP_ENDED, STOP_BOOT_MISMATCH, STOP_RELAUNCH = 1, 2, 3, 4, 5
STOP_RESTART = 6             # session ABI 11: the host's restart after a late join relaunches the match (late_join.RESTART_FROM_BOOT)
PACE_LIMIT = 20000           # parts per million, either way

# The header's names, for the test that compares the two.
HEADER_NAMES = {
    'RRHK_MSG_HELLO': MSG_HELLO, 'RRHK_MSG_LOCAL': MSG_LOCAL, 'RRHK_MSG_DONE': MSG_DONE,
    'RRHK_MSG_DIGEST_OF': MSG_DIGEST_OF, 'RRHK_MSG_REFUSED': MSG_REFUSED, 'RRHK_MSG_EXIT': MSG_EXIT,
    'RRHK_MSG_CHAT_OUT': MSG_CHAT_OUT, 'RRHK_MSG_CHAT_SHOW': MSG_CHAT_SHOW, 'RRHK_MSG_SAVE_OUT': MSG_SAVE_OUT,
    'RRHK_MSG_SAVE_IN': MSG_SAVE_IN, 'RRHK_MSG_RELAUNCH': MSG_RELAUNCH, 'RRHK_MSG_TURNS': MSG_TURNS,
    'RRHK_SYS_PASS': SYS_PASS, 'RRHK_SYS_SHARE_ALL': SYS_SHARE_ALL, 'RRHK_SYS_SHARE_TURNS': SYS_SHARE_TURNS,
    'RRHK_SHARING_PER_PLAYER': SHARING_PER_PLAYER, 'RRHK_SHARING_EVERYONE': SHARING_EVERYONE,
    'RRHK_SHARING_TURNS': SHARING_TURNS, 'RRHK_SHARING_LINK': SHARING_LINK, 'RRHK_CAP_LINK': CAP_LINK,
    'RRHK_CAP_GUN_PAD': CAP_GUN_PAD,
    'RRHK_SETUP_LINK': SETUP_LINK,
    'RRHK_MSG_SETUP': MSG_SETUP, 'RRHK_MSG_RUN': MSG_RUN, 'RRHK_MSG_SAVE': MSG_SAVE, 'RRHK_MSG_LOAD': MSG_LOAD,
    'RRHK_MSG_DIGEST': MSG_DIGEST, 'RRHK_MSG_PAUSE': MSG_PAUSE, 'RRHK_MSG_NOTICE': MSG_NOTICE,
    'RRHK_MSG_PACE': MSG_PACE, 'RRHK_MSG_STOP': MSG_STOP,
    'RRHK_CAP_SNAPSHOT': CAP_SNAPSHOT, 'RRHK_CAP_DIGEST': CAP_DIGEST, 'RRHK_CAP_POINTER': CAP_POINTER,
    'RRHK_CAP_AXES': CAP_AXES, 'RRHK_CAP_KEYBOARD': CAP_KEYBOARD, 'RRHK_CAP_DRIVEN': CAP_DRIVEN,
    'RRHK_SETUP_GUEST': SETUP_GUEST, 'RRHK_RUN_SILENT': RUN_SILENT, 'RRHK_RUN_RESET': RUN_RESET,
    'RRHK_RUN_STATE_SAVE': RUN_STATE_SAVE, 'RRHK_RUN_STATE_LOAD': RUN_STATE_LOAD, 'RRHK_RUN_AXES': RUN_AXES,
    'RRHK_RUN_KEYS': RUN_KEYS, 'RRHK_SYS_KEYBOARD': SYS_KEYBOARD, 'RRHK_RUN_POINTER': RUN_POINTER,
    'RRHK_POINTER_BYTES': POINTER_BYTES, 'RRHK_POINTER_LIMIT': POINTER_LIMIT, 'RRHK_PTR_FIRE': PTR_FIRE,
    'RRHK_PTR_AUX': PTR_AUX, 'RRHK_PTR_SECONDARY': PTR_SECONDARY, 'RRHK_PTR_START': PTR_START, 'RRHK_PTR_PAUSE': PTR_PAUSE,
    'RRHK_PTR_TURBO': PTR_TURBO, 'RRHK_PTR_OFFSCREEN': PTR_OFFSCREEN, 'RRHK_PTR_BITS': PTR_BITS,
    'RRHK_SYS_PAUSE': SYS_PAUSE, 'RRHK_SYS_RESTART': SYS_RESTART,
    'RRHK_SYS_STATE_SAVE': SYS_STATE_SAVE, 'RRHK_SYS_STATE_LOAD': SYS_STATE_LOAD,
    'RRHK_REFUSED_OPTION': REFUSED_OPTION, 'RRHK_REFUSED_SNAPSHOT': REFUSED_SNAPSHOT,
    'RRHK_REFUSED_COMMAND': REFUSED_COMMAND,
    'RRHK_EXIT_CLOSED': EXIT_CLOSED, 'RRHK_EXIT_LOST': EXIT_LOST, 'RRHK_EXIT_STOPPED': EXIT_STOPPED,
    'RRHK_EXIT_FAILED': EXIT_FAILED,
    'RRHK_NOTICE_WAITING': NOTICE_WAITING, 'RRHK_NOTICE_RESUMED': NOTICE_RESUMED, 'RRHK_NOTICE_LEFT': NOTICE_LEFT,
    'RRHK_NOTICE_TURN': NOTICE_TURN, 'RRHK_NOTICE_YOUR_TURN': NOTICE_YOUR_TURN, 'RRHK_NOTICE_CHAT_SLOW': NOTICE_CHAT_SLOW,
    'RRHK_PHRASE_GG': PHRASE_GG, 'RRHK_PHRASE_READY': PHRASE_READY, 'RRHK_PHRASE_AGAIN': PHRASE_AGAIN,
    'RRHK_PHRASE_PAUSE': PHRASE_PAUSE, 'RRHK_PHRASE_MOMENT': PHRASE_MOMENT, 'RRHK_PHRASE_THANKS': PHRASE_THANKS,
    'RRHK_PHRASE_COUNT': PHRASE_COUNT,
    'RRHK_STOP_HOST_CLOSED': STOP_HOST_CLOSED, 'RRHK_STOP_DESYNC': STOP_DESYNC, 'RRHK_STOP_ENDED': STOP_ENDED,
    'RRHK_STOP_BOOT_MISMATCH': STOP_BOOT_MISMATCH, 'RRHK_STOP_RELAUNCH': STOP_RELAUNCH, 'RRHK_STOP_RESTART': STOP_RESTART,
    'RRHK_MSG_STATE_OUT': MSG_STATE_OUT, 'RRHK_MSG_EXPORT': MSG_EXPORT, 'RRHK_MSG_STATE_IN': MSG_STATE_IN,
    'RRHK_SETUP_LATE': SETUP_LATE, 'RRHK_SETUP_WATCH': SETUP_WATCH, 'RRHK_NOTICE_SEAT': NOTICE_SEAT,
}


class Refused(Exception):
    """This game cannot play in the session asked (another ABI, no digest, controls outside the pad words)."""


class Broken(Exception):
    """A message from the game broke the rules of the pipe."""


@dataclass(frozen=True)
class Hello:
    abi: int
    players: int
    caps: int
    snap_bound: int
    frame_rate_millihertz: int
    name: str
    options: str = ''           # this PC's run-changing options, "key=value" lines (the host's go to every seat)
    save_size: int = 0          # the size of the game's save image it gives next (SAVE_OUT), 0: none (session ABI 8)
    guns: int = 0               # the light guns it reads (session ABI 10): one is played turn by turn, two at once
    image_bound: int = 0        # the largest state it hands to another process when that is not its snapshot (session ABI 11:
                                # the machine's image_* hooks); 0: its snapshot is that state

    @property
    def image_size(self) -> int:
        """The largest state image this game hands over (what the late-join cap reads)."""
        return self.image_bound or self.snap_bound

    @property
    def frame_seconds(self) -> float:
        return 1000.0 / self.frame_rate_millihertz if self.frame_rate_millihertz else 1.0 / 60.0


def frame(kind: int, payload: bytes = b'') -> bytes:
    if len(payload) > MAX_PAYLOAD:
        raise ValueError('a pipe message of more than MAX_PAYLOAD bytes')
    return struct.pack('<HH', kind, len(payload)) + payload


class MessageReader:
    """Whole messages out of the bytes read so far; a length above the limit or a type 0 breaks the pipe."""

    def __init__(self):
        self.buffer = b''

    def feed(self, chunk: bytes) -> list[tuple[int, bytes]]:
        self.buffer += chunk
        messages = []
        while len(self.buffer) >= 4:
            kind, size = struct.unpack_from('<HH', self.buffer)
            if size > MAX_PAYLOAD or not kind:
                raise Broken(f'message type {kind}, {size} bytes')
            if len(self.buffer) < 4 + size:
                break
            messages.append((kind, self.buffer[4:4 + size]))
            self.buffer = self.buffer[4 + size:]
        return messages


def printable(raw: bytes) -> str:
    """Bytes 32 to 126 only: a text that came through the game (a name, an option line it refused) never carries a
    control character into the converter's window or log."""
    return bytes(b for b in raw if 32 <= b < 127).decode('ascii')


# ---- game -> worker ----

def parse_hello(payload: bytes) -> Hello:
    if len(payload) < 13:
        raise Broken('a short HELLO')
    abi, players, caps, bound, rate, length = struct.unpack_from('<HBBIIB', payload)
    if len(payload) < 13 + length:
        raise Broken('a HELLO of the wrong length')
    name, rest = printable(payload[13:13 + length]), payload[13 + length:]
    options, save_size, guns, image = '', 0, 0, 0
    if rest:                     # session ABI 6: u16 length, the options; ABI 8: then u32 the save's size (absent: none);
        if len(rest) < 2:        # ABI 10: then u8 the pointer's port; ABI 11: then u32 the image's bound (only with image_*)
            raise Broken('a HELLO of the wrong length')
        length = struct.unpack_from('<H', rest)[0]
        tail = rest[2 + length:]
        if length > MAX_OPTIONS or len(rest) < 2 + length or len(tail) not in (0, 4, 5, 9):
            raise Broken('a HELLO of the wrong length')
        raw = rest[2:2 + length]
        if tail:
            save_size = struct.unpack_from('<I', tail)[0]
            if save_size > MAX_SAVE:
                raise Broken('a save larger than a session carries')
        if len(tail) >= 5:
            guns = tail[4]
            if guns > MAX_GUNS or (guns and not caps & CAP_POINTER):
                raise Broken('a HELLO whose guns are not a pointer')
        if len(tail) == 9:
            image = struct.unpack_from('<I', tail, 5)[0]
            if image == 0:
                raise Broken('a HELLO whose state image is empty')
            # above MAX_STATE the game still plays every session: the driver refuses its joins (late_join's cap), no more
        if any(not (32 <= byte < 127 or byte == 10) for byte in raw):
            raise Broken('HELLO options that are not plain text')
        options = raw.decode('ascii')
    return Hello(abi, players, caps, bound, rate, name, options, save_size, guns, image)


def parse_save_out(payload: bytes) -> tuple[int, bytes]:
    """(offset, data) of one SAVE_OUT: a part of the game's save image, in order."""
    if not 4 < len(payload) <= 4 + SAVE_CHUNK:
        raise Broken('a SAVE_OUT of the wrong length')
    return struct.unpack_from('<I', payload)[0], payload[4:]


def save_in(data: bytes) -> list[bytes]:
    """The SAVE_IN messages that hand `data` (the host's save image) to a guest's game before its SETUP: u32 total, u32
    offset, the data; an empty image is one message with no data (the game then plays with no save)."""
    if len(data) > MAX_SAVE:
        raise ValueError('a save larger than a session carries')
    if not data:
        return [frame(MSG_SAVE_IN, struct.pack('<II', 0, 0))]
    return [frame(MSG_SAVE_IN, struct.pack('<II', len(data), offset) + data[offset:offset + SAVE_CHUNK])
            for offset in range(0, len(data), SAVE_CHUNK)]


PADS_IN = 'ports=pads'           # a run option: a game that can take two guns plays this match with its pads (the Sega Saturn's adapter)


def check_hello(hello: Hello, seats: int, shared: bool = False, link: bool = False, turns: bool = False, options: str = '') -> None:
    """Refuses what the delay tier of stage 1 cannot do; the reason is a sentence for the lobby. In input sharing the seats
    all drive the same controls, so the game's own players only have to be one: the seats are bounded by the room, not by it.
    `options`: the match's, the host's on every seat; the game's own where none came."""
    if hello.abi != ABI:
        raise Refused(f'the game speaks session ABI {hello.abi}, this Retro-Recomp speaks {ABI}')
    if not hello.caps & CAP_DIGEST:
        raise Refused('the game gives no digest: two copies could not be compared')
    # The light guns (Arthur, 28 Nov 2026; the modes of .build/next-version/gun-games.md): one gun is played turn by turn (only
    # the holder aims, no two mice fight over it) or, a gun-and-pad game (Duck Hunt), one controller per player (seat 1 aims,
    # seat 2 plays its pad) when the machine still reads port 2's pad beside the gun (CAP_GUN_PAD: not the Mega Drive or the
    # Super Nintendo, whose gun takes port 2); never with everyone on the same controls. Two guns at once: one controller per
    # player (seat 1 aims gun 1, seat 2 gun 2). Which mode a game plays in is the lobby's (gun_modes.choices); this is the net.
    if hello.guns == 1 and shared and not turns:
        raise Refused('a game with one light gun is played turn by turn: choose « turns » for the match')
    if hello.guns == 1 and not shared and not link and not hello.caps & CAP_GUN_PAD:
        raise Refused('this game reads one light gun and no pad beside it: it is played turn by turn')
    if hello.guns == 2 and (shared or link) and PADS_IN not in (options or hello.options).splitlines():
        raise Refused('a game with two light guns is played one controller per player')
    if link:                     # the link cable: one console per seat, the game says it runs linked consoles
        if not hello.caps & CAP_LINK:
            raise Refused('this export cannot play over the link cable (convert it again)')
        if not 2 <= seats <= MAX_PLAYERS:
            raise Refused(f'{seats} seats asked, a link plays 2 to {MAX_PLAYERS} consoles')
    elif shared:
        if not (1 <= seats <= MAX_PLAYERS and hello.players >= 1):
            raise Refused(f'{seats} seats asked, a room seats 1 to {MAX_PLAYERS}')
    elif not 1 <= seats <= min(hello.players, MAX_PLAYERS):
        raise Refused(f'{seats} seats asked, the game has {hello.players} players')
    if not hello.frame_rate_millihertz:
        raise Refused('the game gives no frame rate')


def clean_pointer(pointer) -> tuple:
    """A pointer as the kit cleans one (rrhk_pointer_unpack): x and y within +-POINTER_LIMIT, the known bits only."""
    x, y, bits = pointer
    return (max(-POINTER_LIMIT, min(POINTER_LIMIT, int(x))), max(-POINTER_LIMIT, min(POINTER_LIMIT, int(y))),
            int(bits) & PTR_BITS)


def pack_pointer(pointer) -> bytes:
    return struct.pack('<hhB', *clean_pointer(pointer))


def unpack_pointer(data: bytes, offset: int = 0) -> tuple:
    return clean_pointer(struct.unpack_from('<hhB', data, offset))


def parse_local(payload: bytes, caps: int | None = None) -> tuple:
    """(frame about to run, word, system bits, sticks, keys, pointer): the sticks are this PC's AXES int8 values for a game with
    sticks (CAP_AXES), None otherwise; the keys its KEY_BYTES for a computer (CAP_KEYBOARD, session ABI 9), None otherwise; the
    pointer its (x, y, bits) for a game with a gun or a mouse (CAP_POINTER, session ABI 10), None otherwise. Given the HELLO's
    `caps`, the LOCAL must have exactly their parts; without them its length says (no two shapes have the same length)."""
    size = len(payload)
    shapes = {8 + (AXES if a else 0) + (KEY_BYTES if k else 0) + (POINTER_BYTES if p else 0): (a, k, p)
              for a in (False, True) for k in (False, True) for p in (False, True)}
    if size not in shapes:
        raise Broken('a LOCAL of the wrong length')
    sticks, typed, aimed = shapes[size]
    if caps is not None and (sticks, typed, aimed) != (bool(caps & CAP_AXES), bool(caps & CAP_KEYBOARD),
                                                       bool(caps & CAP_POINTER)):
        raise Broken('a LOCAL whose parts are not the game\'s')
    frame_number, word, system = struct.unpack_from('<IHH', payload)
    axes = keys = pointer = None
    offset = 8
    if sticks:
        axes = tuple(max(-127, value) for value in struct.unpack_from(f'<{AXES}b', payload, offset))
        offset += AXES
    if typed:
        keys = bytes(payload[offset:offset + KEY_BYTES])
        offset += KEY_BYTES
    if aimed:
        pointer = unpack_pointer(payload, offset)
    return frame_number, word, system, axes, keys, pointer


def parse_relaunch(payload: bytes) -> str:
    """The host's run-changing options now (session ABI 9): it changed one in the match, which starts again with them."""
    if len(payload) < 2:
        raise Broken('a RELAUNCH of the wrong length')
    length = struct.unpack_from('<H', payload)[0]
    raw = payload[2:]
    if length > MAX_OPTIONS or len(raw) != length or any(not (32 <= byte < 127 or byte == 10) for byte in raw):
        raise Broken('a RELAUNCH that is not plain options')
    return raw.decode('ascii')


def parse_done(payload: bytes) -> tuple[int, int]:
    if len(payload) != 8:
        raise Broken('a DONE of the wrong length')
    return struct.unpack('<II', payload)


def parse_digest_of(payload: bytes) -> tuple[int, int]:
    """(last frame run, digest)"""
    if len(payload) != 12:
        raise Broken('a DIGEST_OF of the wrong length')
    return struct.unpack('<IQ', payload)


def parse_refused(payload: bytes) -> tuple[int, str]:
    if len(payload) < 3 or len(payload) != 3 + payload[2]:
        raise Broken('a REFUSED of the wrong length')
    return struct.unpack_from('<H', payload)[0], printable(payload[3:])


def parse_chat_out(payload: bytes) -> tuple[int, str]:
    """(phrase, text) of a line the player typed in the game: a phrase number (1 to PHRASE_COUNT) with no text, or 0 with 1 to
    CHAT_MAX_TEXT printable ASCII characters. Anything else breaks the rules (the kit never sends it)."""
    if len(payload) < 2 or len(payload) != 2 + payload[1]:
        raise Broken('a CHAT_OUT of the wrong length')
    phrase, text = payload[0], payload[2:]
    if phrase > PHRASE_COUNT or (phrase and text) or (not phrase and not 1 <= len(text) <= CHAT_MAX_TEXT):
        raise Broken('a CHAT_OUT out of its bounds')
    if any(not 32 <= b < 127 for b in text):
        raise Broken('a CHAT_OUT that is not printable ASCII')
    return phrase, text.decode('ascii')


def parse_exit(payload: bytes) -> int:
    if len(payload) != 2:
        raise Broken('an EXIT of the wrong length')
    return struct.unpack('<H', payload)[0]


# ---- worker -> game ----

def clean_name(name: str) -> bytes:
    """A player's name as a game can draw it: ASCII, accents folded, at most 16 characters."""
    folded = unicodedata.normalize('NFKD', name)
    text = ''.join(c if 32 <= ord(c) < 127 else '?' for c in folded if not unicodedata.combining(c))
    return text.strip()[:16].encode('ascii') or b'?'


def setup(seat: int, ports: int, ring_depth: int = 0, guest: bool = False, options: str = '', link: bool = False,
          late_token: int | None = None, watch: bool = False) -> bytes:
    """SETUP. `late_token`: the game starts from the STATE_IN image, which must name this token (session ABI 11); `watch`: a
    spectator (its seat is WATCH_SEAT). Both are a guest's."""
    text = options.encode('ascii')
    flags = ((SETUP_GUEST if guest or late_token is not None or watch else 0) | (SETUP_LINK if link else 0) |
             (SETUP_LATE if late_token is not None else 0) | (SETUP_WATCH if watch else 0))
    payload = struct.pack('<BBBBH', WATCH_SEAT if watch else seat, ports, ring_depth, flags, len(text)) + text
    if late_token is not None:
        payload += struct.pack('<Q', late_token & 0xffffffffffffffff)
    return frame(MSG_SETUP, payload)


def export(frame_number: int, token: int) -> bytes:
    """The host's game sends the state before `frame_number` (now, or its ring's snapshot), with this match token."""
    return frame(MSG_EXPORT, struct.pack('<IQ', frame_number, token & 0xffffffffffffffff))


def parse_state_out(payload: bytes) -> tuple[int, int, bytes]:
    """(total, offset, data) of a STATE_OUT, or ValueError."""
    if not 8 < len(payload) <= 8 + SAVE_CHUNK:
        raise ValueError('a STATE_OUT of a wrong size')
    total, offset = struct.unpack_from('<II', payload)
    data = payload[8:]
    if not 0 < total <= MAX_STATE or offset + len(data) > total:
        raise ValueError('a STATE_OUT out of its image')
    return total, offset, data


def state_in(image: bytes) -> list[bytes]:
    """The STATE_IN frames that hand a late player's game the state image, in order."""
    if not 0 < len(image) <= MAX_STATE:
        raise ValueError('a state image of a wrong size')
    return [frame(MSG_STATE_IN, struct.pack('<II', len(image), offset) + image[offset:offset + SAVE_CHUNK])
            for offset in range(0, len(image), SAVE_CHUNK)]


def state_header(image: bytes) -> dict | None:
    """The kit's header of a state image (`hostkit_session.h`), or None: what the worker checks before it forwards one."""
    if len(image) < STATE_HEADER or image[:4] != STATE_MAGIC:
        return None
    abi, head, frame_number, bound, length, token, checksum, name_length = struct.unpack_from('<HHIIIQIB', image, 4)
    if head != STATE_HEADER + name_length or head + length != len(image) or not 0 < length <= bound:
        return None
    return {'abi': abi, 'frame': frame_number, 'bound': bound, 'length': length, 'token': token, 'checksum': checksum,
            'name': printable(image[STATE_HEADER:head])}


def run(frame_number: int, words, silent: bool = False, reset: bool = False, action: int = 0, axes=None,
        keys: bytes | None = None, pointers=None) -> bytes:
    """`reset`: the machine restarts before this frame runs (the host's restart, on every seat at this frame). `action`: one of
    `RUN_ACTIONS`, done before the frame runs (the host's restart, or its save or load of the match's state)."""
    if action not in RUN_ACTIONS or (reset and action not in (0, RUN_RESET)):
        raise ValueError('one action at most before a frame')
    flags = (RUN_SILENT if silent else 0) | (RUN_RESET if reset else 0) | action
    payload = struct.pack(f'<IBB{len(words)}H', frame_number, flags, len(words), *words)
    if axes is not None:         # `axes`: one AXES-tuple per port, after the words (session ABI 7)
        if len(axes) != len(words) or any(len(port) != AXES for port in axes):
            raise ValueError('one set of sticks per port')
        payload = payload[:4] + bytes([payload[4] | RUN_AXES]) + payload[5:] + struct.pack(
            f'<{AXES * len(words)}b', *(max(-127, min(127, value)) for port in axes for value in port))
    if keys is not None:         # the host types (session ABI 9): its keys, for every seat's computer this frame
        if len(keys) != KEY_BYTES:
            raise ValueError('the keys are KEY_BYTES bytes')
        payload = payload[:4] + bytes([payload[4] | RUN_KEYS]) + payload[5:] + bytes(keys)
    if pointers is not None:     # `pointers`: one (x, y, bits) per port, after the keys (session ABI 10)
        if len(pointers) != len(words) or any(len(port) != 3 for port in pointers):
            raise ValueError('one pointer per port')
        payload = payload[:4] + bytes([payload[4] | RUN_POINTER]) + payload[5:] + b''.join(map(pack_pointer, pointers))
    return frame(MSG_RUN, payload)


def save(frame_number: int) -> bytes:
    """A snapshot of the state before `frame_number` runs, into the game's own ring (rollback tier)."""
    return frame(MSG_SAVE, struct.pack('<I', frame_number))


def load(frame_number: int) -> bytes:
    """Back to the snapshot taken before `frame_number`; the frames from it on are then run again."""
    return frame(MSG_LOAD, struct.pack('<I', frame_number))


def digest() -> bytes:
    return frame(MSG_DIGEST)


def pause(on: bool, name: str = '') -> bytes:
    text = clean_name(name) if on else b''
    return frame(MSG_PAUSE, bytes([1 if on else 0, len(text)]) + text)


def notice(code: int, name: str = '') -> bytes:
    text = clean_name(name) if name else b''
    return frame(MSG_NOTICE, struct.pack('<HB', code, len(text)) + text)


def chat_show(phrase: int, name: str, text: str = '') -> bytes:
    """A line of the room for this game: a phrase by its number, or free text already made ASCII by the lobby (`ascii_chat`),
    kept printable and at most CHAT_MAX_TEXT here too; the sender's name as `clean_name` makes it."""
    if not 0 <= phrase <= PHRASE_COUNT:
        raise ValueError('a phrase of 0 to PHRASE_COUNT')
    name_bytes = clean_name(name)[:CHAT_MAX_NAME]
    body = b'' if phrase else (bytes(b for b in text.encode('ascii', 'replace') if 32 <= b < 127)[:CHAT_MAX_TEXT] or b'?')
    return frame(MSG_CHAT_SHOW, bytes([phrase, len(name_bytes)]) + name_bytes + bytes([len(body)]) + body)


def turns(sharing: int, holder: int | None, names) -> bytes:
    """Who plays the shared controls (session ABI 9), at the match's start and whenever it changes: the mode in force
    (SHARING_*), the seat holding the controls in turns (none otherwise), and every seat's name, for the game's badge and its
    "give the controls to" list."""
    names = list(names)[:MAX_PLAYERS]
    body = bytes([sharing & 0xff, 0xff if holder is None else holder & 0xff, len(names)])
    for name in names:
        text = clean_name(name)[:CHAT_MAX_NAME]
        body += bytes([len(text)]) + text
    return frame(MSG_TURNS, body)


def pace(ppm: int) -> bytes:
    return frame(MSG_PACE, struct.pack('<i', max(-PACE_LIMIT, min(PACE_LIMIT, int(ppm)))))


def stop(reason: int) -> bytes:
    return frame(MSG_STOP, struct.pack('<H', reason))
