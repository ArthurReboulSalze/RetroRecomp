"""The online games list (M2, Arthur's go of 7 December 2026): the pure half. No socket, no clock, no file; `online_rooms`
moves the bytes. The contract with the site is .build/next-version/M2-contract.md, draft 5, approved by the lead on 7 December.

What is here:

* the bounds of every field, checked both ways: what this converter sends is refused before it leaves (ValueError), and what
  the site sends is checked again when read. A room of the list that breaks a bound is dropped on its own; a bad answer to a
  call is `None` (the caller counts it as a failure). Nothing read from the site ever becomes a path, a file name, a format
  string, a URL or markup: the pseudonym and the game's name are plain text, filtered (`clean_text`);
* the three static files the site serves (the list, a room's inbox, an ask's watch file) and the answers of the five calls;
* sealing the room's key for one asker: a fresh X25519 pair per ask on the asker's side, a fresh ephemeral pair per answer on
  the host's, HKDF-SHA256 and ChaCha20-Poly1305 from `cryptography` (the room already uses it). The site only ever holds the
  sealed bytes, which it cannot open;
* `Pace`, one kind of request's timing: the interval the site gives (clamped to the contract's range, never faster), and the
  back-off after a failure (doubling, with jitter, `Retry-After` as a floor).
"""
from __future__ import annotations

from dataclasses import dataclass
import ipaddress
import json
import math
import re
import unicodedata

from . import sealing

VERSION = 1
LIST_FORMAT, INBOX_FORMAT, WATCH_FORMAT = 'rr-rooms', 'rr-inbox', 'rr-watch'

LIST_LIMIT = 256 * 1024             # the list file, decompressed
FILE_LIMIT = 1024                   # an inbox or watch file, and the body of any 404
ANSWER_LIMIT = 16 * 1024            # an API answer
PUBLISH_BODY = 4096
BODY = 1024
ROOMS_KEPT = 200                    # the site's cap is 50 (contract §8); a larger list is read up to this many valid rooms

ID = re.compile(r'[A-Za-z0-9_-]{22}')
TAG = re.compile(r'[0-9a-f]{16}')
SYSTEM = re.compile(r'[a-z0-9]{1,16}')
IDENTITY = re.compile(r'[0-9a-f]{64}')
CONVERTER = re.compile(r'[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}')     # ASCII digits only (\d takes any script's)
PUBKEY = re.compile(r'[A-Za-z0-9_-]{43}')
BASE64URL = re.compile(r'[A-Za-z0-9_-]+')
SEALED_BYTES = (64, 128)
SEALED_CHARS = 172

MODES = ('delay', 'rollback', 'auto')
KINDS = ('on_request', 'public')
STATES = ('lobby', 'playing')
ROLES = ('play', 'watch')
REASONS = ('refused', 'full', 'closed')
ASK_STATES = ('waiting', 'accepted', 'refused', 'expired')
WATCH_STATES = ('waiting', 'answered')

MAX_SEATS = 4                       # control.MAX_SEATS
MAX_WATCH = 8                       # input_records.MAX_WATCHERS
MAX_BLOCKED = 150
GAME_CHARS = 80
NAME_CHARS = (3, 32)
PING_MS = (10, 1000)
PORTS = (1024, 65535)
AGE_MAX = 600
EPOCH = (1_700_000_000, 4_000_000_000)

# (lowest, highest, default) in seconds: what the site may ask (the switch's « slow » and « slower » included) and what this
# converter uses when it says nothing. The converter never goes below the lowest.
REFRESH = (10, 600, 20)
BEAT = (30, 240, 60)
LOOK_INBOX = (5, 120, 10)
LOOK_WATCH = (3, 30, 5)
FRESH_BEATS = 3                     # a room older than 3 beats (180 s at the default) is dropped (contract §5)

# Back-off ceilings (contract §7): the list's reads, and a room's beats and inbox reads.
LIST_BACKOFF = 600
ROOM_BACKOFF = 60
LIST_FAILURES = 5                   # in a row: the list stops and the page offers « Try again »
RETRY_AFTER_MAX = 600               # a longer Retry-After is held at this (review N6)
MAX_DOUBLINGS = 16                  # 2^16 × any interval is past every ceiling (review N1: math.pow overflowed at 1024)

INFO = b'RR-M2-answer-1'

_REFUSED_CATEGORIES = frozenset(('Cc', 'Cf', 'Cs', 'Co', 'Cn', 'Zl', 'Zp'))


# ---- small checks --------------------------------------------------------------------------------------------------------

def _int(value, low: int, high: int) -> int | None:
    """An integer in [low, high] (a JSON boolean is not one)."""
    return value if type(value) is int and low <= value <= high else None


def _bool(value) -> bool | None:
    return value if type(value) is bool else None


def digits(text, most: int) -> int | None:
    """The number written by 1..`most` ASCII digits, or None. str.isdigit is true for characters int() refuses (superscripts,
    other scripts' digits): a field of the site's is never read with it (review B3, 7 Dec 2026)."""
    if not isinstance(text, str) or not 1 <= len(text) <= most or not text.isascii() or not text.isdigit():
        return None
    return int(text)


def retry_after(value) -> int | None:
    """A `Retry-After` in seconds (the header, or a 429's `detail`): ASCII digits only, held at RETRY_AFTER_MAX; None for
    anything else, which then gets the default back-off."""
    number = digits(value.strip() if isinstance(value, str) else value, 6)
    return None if number is None or number < 1 else min(number, RETRY_AFTER_MAX)


def _choice(value, choices):
    return value if isinstance(value, str) and value in choices else None


def _match(value, pattern):
    return value if isinstance(value, str) and pattern.fullmatch(value) else None


def clean_text(value, low: int, high: int) -> str | None:
    """A name or a title as this converter shows it: NFC, trimmed, `low`..`high` code points, and no control, format (bidi
    overrides among them), surrogate, private-use, unassigned or line/paragraph separator character, and no < or >. None
    otherwise: the text is refused, never repaired, so what is shown is what the site sent."""
    if not isinstance(value, str):
        return None
    text = unicodedata.normalize('NFC', value).strip()
    if not low <= len(text) <= high or '<' in text or '>' in text:
        return None
    if any(unicodedata.category(character) in _REFUSED_CATEGORIES for character in text):
        return None
    return text


_BLANK_LETTERS = frozenset('\u115f\u1160\u3164\uffa0\u2800')     # letters (or braille) that draw nothing
MAX_MARKS = 3                       # combining marks in a row on one letter


UNNAMED = '?'                       # a pseudonym that draws nothing: the window says « (no visible name) »


def clean_name(value) -> str | None:
    """A pseudonym as this converter shows it (the list's host, an ask's name): `clean_text`, and at least one character
    that draws something, and no pile of combining marks (review N2). Look-alikes are the site's pseudonym rule.

    Since 7 Dec 2026 the site refuses such names for a NEW pseudonym, but one chosen before stays as it is: it is shown as
    UNNAMED (the room or the ask is still listed, the host still answers it), never as what it was. None only for a text that
    `clean_text` refuses."""
    text = clean_text(value, *NAME_CHARS)
    if text is None:
        return None
    marks = 0
    visible = False
    for character in text:
        if unicodedata.category(character).startswith('M'):
            marks += 1
            if marks > MAX_MARKS:
                return UNNAMED
            continue
        marks = 0
        if not character.isspace() and character not in _BLANK_LETTERS:
            visible = True
    return text if visible else UNNAMED


def fit_text(value, high: int) -> str:
    """A title as this converter SENDS it: refused characters dropped, white space collapsed, cut to `high` code points."""
    if not isinstance(value, str):
        return ''
    text = unicodedata.normalize('NFC', value).replace('<', ' ').replace('>', ' ')
    text = ''.join(c for c in text if unicodedata.category(c) not in _REFUSED_CATEGORIES)
    return ' '.join(text.split())[:high].strip()


def global_ipv4(text) -> str | None:
    """A global unicast IPv4 address in dotted form (no private, loopback, link-local, multicast, reserved or CGNAT one)."""
    try:
        address = ipaddress.IPv4Address(text)
    except (ipaddress.AddressValueError, ValueError, TypeError):
        return None
    if not address.is_global or address.is_multicast or address.is_reserved or address.is_unspecified:
        return None
    return str(address)


def _address(value):
    """A Public room's `address`: ('a.b.c.d', port) for a global IPv4 address, False for a well-formed IPv6 one (accepted and
    ignored: rooms listen on IPv4 only for now), None for anything else."""
    if not isinstance(value, str) or len(value) > 64:
        return None
    if value.startswith('['):
        host, _, port = value[1:].partition(']:')
        try:
            ipaddress.IPv6Address(host)
        except (ipaddress.AddressValueError, ValueError):
            return None
        return False if _int(digits(port, 5), *PORTS) is not None else None
    host, colon, port = value.rpartition(':')
    if not colon:
        return None
    number = _int(digits(port, 5), *PORTS)
    host = global_ipv4(host)
    return (host, number) if host is not None and number is not None else None


def b64url(data: bytes) -> str:
    import base64
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode('ascii')


def unb64url(text, low: int, high: int) -> bytes | None:
    """The bytes of an unpadded base64url string, when there are `low`..`high` of them."""
    import base64
    import binascii
    if not isinstance(text, str) or not text or len(text) > (high * 4 + 2) // 3 or not BASE64URL.fullmatch(text):
        return None
    if len(text) % 4 == 1:
        return None
    try:
        data = base64.urlsafe_b64decode(text + '=' * (-len(text) % 4))
    except (binascii.Error, ValueError):
        return None
    if b64url(data) != text:                # one spelling only (no stray bits in the last character)
        return None
    return data if low <= len(data) <= high else None


def load_json(data, limit: int):
    """A JSON object read from at most `limit` bytes, or None."""
    if not isinstance(data, (bytes, bytearray)) or len(data) > limit:
        return None
    try:
        value = json.loads(bytes(data).decode('utf-8'))
    except (UnicodeDecodeError, ValueError, RecursionError):
        return None
    return value if isinstance(value, dict) else None


def clamp(value, bounds) -> int:
    """The interval the site gives, held in the contract's range; its default when it gave none."""
    low, high, default = bounds
    number = _int(value, 0, 1 << 30)
    return default if number is None else min(max(number, low), high)


# ---- what the site serves --------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Room:
    room: str
    system: str
    identity: str
    game: str
    host: str
    converter: str
    seats_total: int
    seats_free: int
    mode: str
    kind: str
    late: bool
    state: str
    ping_max_ms: int | None
    spectators: int | None
    watching: int | None
    age: int
    address: tuple | None           # ('a.b.c.d', port), Public rooms on IPv4 only

    @property
    def public(self) -> bool:
        return self.kind == 'public'

    def offers(self, role: str) -> bool:
        if role == 'watch':
            return self.public and (self.spectators or 0) > (self.watching or 0)
        return self.seats_free > 0


def parse_room(raw) -> Room | None:
    """One room of the list, or None when any field breaks the contract (§4)."""
    if not isinstance(raw, dict):
        return None
    total = _int(raw.get('seats_total'), 2, MAX_SEATS)
    kind = _choice(raw.get('kind'), KINDS)
    if total is None or kind is None:
        return None
    ping = raw.get('ping_max_ms')
    ping = None if ping is None else _int(ping, *PING_MS)
    if raw.get('ping_max_ms') is not None and ping is None:
        return None
    public = kind == 'public'
    spectators = raw.get('spectators')
    watching = raw.get('watching')
    address = raw.get('address')
    if public:
        spectators = 0 if spectators is None else _int(spectators, 0, MAX_WATCH)
        if spectators is None:
            return None
        watching = 0 if watching is None else _int(watching, 0, spectators)
        if watching is None:
            return None
        address = _address(address)
        if address is None:
            return None
        address = address or None        # a well-formed IPv6 address: kept as no address
    elif spectators is not None or watching is not None or address is not None:
        return None
    values = dict(
        room=_match(raw.get('room'), ID), system=_match(raw.get('system'), SYSTEM),
        identity=_match(raw.get('identity'), IDENTITY), game=clean_text(raw.get('game'), 1, GAME_CHARS),
        host=clean_name(raw.get('host')), converter=_match(raw.get('converter'), CONVERTER),
        seats_total=total, seats_free=_int(raw.get('seats_free'), 0, total), mode=_choice(raw.get('mode'), MODES),
        kind=kind, late=_bool(raw.get('late')), state=_choice(raw.get('state'), STATES), age=_int(raw.get('age'), 0, AGE_MAX))
    if any(value is None for value in values.values()):
        return None
    return Room(ping_max_ms=ping, spectators=spectators if public else None, watching=watching if public else None,
                address=address if public else None, **values)


@dataclass(frozen=True)
class ListView:
    rooms: tuple
    refresh: int
    beat: int
    paused: bool
    stale: bool = False             # no room is alive: the file was not rebuilt for 3 beats
    newer: bool = False             # a later version of the list: « update Retro-Recomp to see the list »
    dropped: int = 0                # rooms that broke the contract or were too old


def parse_list(data, date: float | None) -> ListView | None:
    """The list file, read at the HTTP `date` of its answer (or of the 304 that kept it). None for a file that is not one."""
    raw = load_json(data, LIST_LIMIT)
    if raw is None or raw.get('format') != LIST_FORMAT:
        return None
    version = _int(raw.get('version'), 1, 1 << 16)
    if version is None:
        return None
    refresh, beat = clamp(raw.get('refresh'), REFRESH), clamp(raw.get('beat'), BEAT)
    if version > VERSION:
        return ListView((), refresh, beat, False, newer=True)
    paused = _bool(raw.get('paused'))
    generated = _int(raw.get('generated_utc'), *EPOCH)
    rooms = raw.get('rooms')
    if paused is None or generated is None or not isinstance(rooms, list):
        return None
    if paused:
        return ListView((), refresh, beat, True)
    limit = FRESH_BEATS * beat
    file_age = max(0.0, date - generated) if date is not None else 0.0
    if file_age > limit:
        return ListView((), refresh, beat, False, stale=True, dropped=len(rooms))
    kept, seen, dropped = [], set(), 0
    for item in rooms:
        if len(kept) >= ROOMS_KEPT:
            break
        try:
            room = parse_room(item)
        except Exception as error:          # one bad row never takes the list down: it is dropped alone (review B3)
            from ..game_logs import swallowed
            swallowed('room row', error)
            room = None
        if room is None or room.room in seen or file_age + room.age > limit:
            dropped += 1
            continue
        seen.add(room.room)
        kept.append(room)
    return ListView(tuple(kept), refresh, beat, False, dropped=dropped)


def parse_inbox(data) -> tuple | None:
    """(n, paused) of a room's inbox file, or None. `n` is a change marker (the room's sequence on the site, contract
    draft 7; INT UNSIGNED on the site, draft 8), compared for difference only."""
    raw = load_json(data, FILE_LIMIT)
    if raw is None or raw.get('format') != INBOX_FORMAT or raw.get('version') != VERSION:
        return None
    count, paused = _int(raw.get('n'), 0, (1 << 32) - 1), _bool(raw.get('paused'))
    return None if count is None or paused is None else (count, paused)


def parse_watch(data) -> str | None:
    """The state of an ask's watch file ('waiting' or 'answered'), or None."""
    raw = load_json(data, FILE_LIMIT)
    if raw is None or raw.get('format') != WATCH_FORMAT or raw.get('version') != VERSION:
        return None
    return _choice(raw.get('state'), WATCH_STATES)


# ---- the answers of the five calls --------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Ask:
    ask: str
    tag: str
    name: str
    role: str
    pubkey: bytes
    age: int


def parse_ask_entry(raw) -> Ask | None:
    if not isinstance(raw, dict):
        return None
    key = raw.get('pubkey')
    values = dict(ask=_match(raw.get('ask'), ID), tag=_match(raw.get('tag'), TAG), name=clean_name(raw.get('name')),
                  role=_choice(raw.get('role'), ROLES), pubkey=unb64url(key, 32, 32) if _match(key, PUBKEY) else None,
                  age=_int(raw.get('age'), 0, AGE_MAX))
    return None if any(value is None for value in values.values()) else Ask(**values)


def parse_publish_answer(raw) -> dict | None:
    """{'room', 'inbox', 'beat', 'look', 'expires'} of a publish, or None."""
    if not isinstance(raw, dict):
        return None
    values = dict(room=_match(raw.get('room'), ID), inbox=_match(raw.get('inbox'), ID),
                  expires=_int(raw.get('expires_utc'), *EPOCH))
    if any(value is None for value in values.values()):
        return None
    return dict(values, beat=clamp(raw.get('beat_seconds'), BEAT), look=clamp(raw.get('look'), LOOK_INBOX))


def parse_beat_answer(raw) -> dict | None:
    """{'beat', 'look', 'expires', 'asks'} of a beat, or None. An ask that breaks a bound is left out on its own (the host's
    converter never shows it); more than the room's cap of pending asks is not read."""
    if not isinstance(raw, dict) or _int(raw.get('expires_utc'), *EPOCH) is None:
        return None
    asks = raw.get('asks', [])
    if not isinstance(asks, list):
        return None
    found, seen = [], set()
    for item in asks[:10]:
        try:
            entry = parse_ask_entry(item)
        except Exception as error:          # dropped alone, as a room of the list
            from ..game_logs import swallowed
            swallowed('ask row', error)
            entry = None
        if entry is not None and entry.ask not in seen:
            seen.add(entry.ask)
            found.append(entry)
    return dict(beat=clamp(raw.get('beat_seconds'), BEAT), look=clamp(raw.get('look'), LOOK_INBOX),
                expires=raw['expires_utc'], asks=tuple(found))


def parse_ask_answer(raw) -> dict | None:
    """{'ask', 'watch', 'look', 'expires'} of an ask, or None."""
    if not isinstance(raw, dict):
        return None
    values = dict(ask=_match(raw.get('ask'), ID), watch=_match(raw.get('watch'), ID), expires=_int(raw.get('expires_utc'), *EPOCH))
    if any(value is None for value in values.values()):
        return None
    return dict(values, look=clamp(raw.get('look'), LOOK_WATCH))


def parse_ask_state(raw) -> dict | None:
    """{'state', 'sealed', 'reason'} of the GET of an ask, or None. `sealed` only with 'accepted', `reason` only with
    'refused' (a refusal without one reads as 'refused')."""
    if not isinstance(raw, dict):
        return None
    state = _choice(raw.get('state'), ASK_STATES)
    if state is None:
        return None
    sealed = reason = None
    if state == 'accepted':
        sealed = unb64url(raw.get('sealed'), *SEALED_BYTES)
        if sealed is None:
            return None
    elif state == 'refused':
        reason = _choice(raw.get('reason'), REASONS) or 'refused'
    return dict(state=state, sealed=sealed, reason=reason)


# ---- what this converter sends ------------------------------------------------------------------------------------------

def _body(payload: dict, limit: int) -> dict:
    size = len(json.dumps(payload, separators=(',', ':'), ensure_ascii=False).encode('utf-8'))
    if size > limit:
        raise ValueError('body too large')
    return payload


def publish_body(*, system: str, identity: str, game: str, converter: str, seats_total: int, seats_free: int, mode: str,
                 kind: str, late: bool, state: str, ping_max_ms: int | None = None, port: int | None = None,
                 spectators: int | None = None, watching: int | None = None, blocked=()) -> dict:
    """The body of a publish; ValueError for anything out of the contract's bounds (nothing is sent then)."""
    title = fit_text(game, GAME_CHARS)
    checks = (_match(system, SYSTEM), _match(identity, IDENTITY), title or None, _match(converter, CONVERTER),
              _int(seats_total, 2, MAX_SEATS), _choice(mode, MODES), _choice(kind, KINDS), _bool(late),
              _choice(state, STATES))
    if any(value is None for value in checks) or _int(seats_free, 0, seats_total) is None:
        raise ValueError('a field is out of bounds')
    body = dict(v=VERSION, system=system, identity=identity, game=title, converter=converter, seats_total=seats_total,
                seats_free=seats_free, mode=mode, kind=kind, late=late, state=state)
    if ping_max_ms is not None:
        if _int(ping_max_ms, *PING_MS) is None:
            raise ValueError('ping_max_ms')
        body['ping_max_ms'] = ping_max_ms
    if kind == 'public':
        if _int(port, *PORTS) is None or _int(spectators, 0, MAX_WATCH) is None or _int(watching, 0, spectators) is None:
            raise ValueError('a Public room needs its port and watch slots')
        body.update(port=port, spectators=spectators, watching=watching)
    elif port is not None or spectators or watching:
        raise ValueError('an On request room sends no port and no watch slots')
    tags = [tag for tag in blocked if _match(tag, TAG)]
    if tags:
        body['blocked'] = list(dict.fromkeys(tags))[-MAX_BLOCKED:]
    return _body(body, PUBLISH_BODY)


def beat_body(*, seats_free: int, state: str, watching: int | None = None) -> dict:
    if _int(seats_free, 0, MAX_SEATS) is None or _choice(state, STATES) is None:
        raise ValueError('a field is out of bounds')
    body = dict(v=VERSION, seats_free=seats_free, state=state)
    if watching is not None:
        if _int(watching, 0, MAX_WATCH) is None:
            raise ValueError('watching')
        body['watching'] = watching
    return _body(body, BODY)


def ask_body(*, role: str, pubkey: bytes) -> dict:
    if _choice(role, ROLES) is None or not isinstance(pubkey, bytes) or len(pubkey) != 32:
        raise ValueError('a field is out of bounds')
    return _body(dict(v=VERSION, role=role, pubkey=b64url(pubkey)), BODY)


def answer_body(*, accept: bool, sealed: bytes | None = None, reason: str = 'refused') -> dict:
    if accept:
        if not isinstance(sealed, bytes) or not SEALED_BYTES[0] <= len(sealed) <= SEALED_BYTES[1]:
            raise ValueError('sealed')
        return _body(dict(v=VERSION, accept=True, sealed=b64url(sealed)), BODY)
    if _choice(reason, REASONS) is None:
        raise ValueError('reason')
    return _body(dict(v=VERSION, accept=False, reason=reason), BODY)


_FIELD_NAME = re.compile(r'[a-z_]{1,32}')


def _unknown(body: dict, known) -> str | None:
    """The first field the contract does not name, as `detail` may say it: its name when it looks like one, else 'field'
    (a detail never echoes arbitrary text; the web specialist's rule, 7 Dec 2026)."""
    extra = sorted(str(name) for name in set(body) - set(known))
    if not extra:
        return None
    return extra[0] if _FIELD_NAME.fullmatch(extra[0]) else 'field'


_PUBLISH_FIELDS = frozenset(('v', 'system', 'identity', 'game', 'converter', 'seats_total', 'seats_free', 'mode', 'kind', 'late',
                             'state', 'ping_max_ms', 'port', 'spectators', 'watching', 'blocked'))


def request_problem(kind: str, body) -> str | None:
    """The first field of a request body that breaks the contract, as the site must check it (400 `bad_field` with that name
    in `detail`; 'v' for 400 `unsupported_version`, 'body' for a body that is not an object or too large); None for a body the
    site takes. The shared vectors (tests/fixtures/m2_contract_vectors.json) and the fake site use it."""
    if not isinstance(body, dict):
        return 'body'
    size = len(json.dumps(body, separators=(',', ':'), ensure_ascii=False).encode('utf-8'))
    if size > (PUBLISH_BODY if kind == 'publish' else BODY):
        return 'body'
    if body.get('v') != VERSION or type(body.get('v')) is not int:
        return 'v'
    if kind == 'publish':
        unknown = _unknown(body, _PUBLISH_FIELDS)
        if unknown:
            return unknown
        total = _int(body.get('seats_total'), 2, MAX_SEATS)
        public = body.get('kind') == 'public'
        checks = (('system', _match(body.get('system'), SYSTEM)), ('identity', _match(body.get('identity'), IDENTITY)),
                  ('game', clean_text(body.get('game'), 1, GAME_CHARS)), ('converter', _match(body.get('converter'), CONVERTER)),
                  ('seats_total', total), ('seats_free', _int(body.get('seats_free'), 0, total or 0)),
                  ('mode', _choice(body.get('mode'), MODES)), ('kind', _choice(body.get('kind'), KINDS)),
                  ('late', _bool(body.get('late'))), ('state', _choice(body.get('state'), STATES)))
        for name, value in checks:
            if value is None:
                return name
        if 'ping_max_ms' in body and body['ping_max_ms'] is not None and _int(body['ping_max_ms'], *PING_MS) is None:
            return 'ping_max_ms'
        if public:
            if _int(body.get('port'), *PORTS) is None:
                return 'port'
            if _int(body.get('spectators'), 0, MAX_WATCH) is None:
                return 'spectators'
            if _int(body.get('watching'), 0, body['spectators']) is None:
                return 'watching'
        else:
            for name in ('port', 'spectators', 'watching'):
                if body.get(name) is not None:
                    return name
        blocked = body.get('blocked', [])
        if not isinstance(blocked, list) or len(blocked) > MAX_BLOCKED or not all(_match(tag, TAG) for tag in blocked):
            return 'blocked'
        return None
    if kind == 'beat':
        if _unknown(body, ('v', 'seats_free', 'state', 'watching')):
            return _unknown(body, ('v', 'seats_free', 'state', 'watching'))
        if _int(body.get('seats_free'), 0, MAX_SEATS) is None:
            return 'seats_free'
        if _choice(body.get('state'), STATES) is None:
            return 'state'
        if body.get('watching') is not None and _int(body['watching'], 0, MAX_WATCH) is None:
            return 'watching'
        return None
    if kind == 'ask':
        if _unknown(body, ('v', 'role', 'pubkey')):
            return _unknown(body, ('v', 'role', 'pubkey'))
        if _choice(body.get('role'), ROLES) is None:
            return 'role'
        if not _match(body.get('pubkey'), PUBKEY) or unb64url(body['pubkey'], 32, 32) is None:
            return 'pubkey'
        return None
    if kind == 'answer':
        if _unknown(body, ('v', 'accept', 'sealed', 'reason')):
            return _unknown(body, ('v', 'accept', 'sealed', 'reason'))
        accept = _bool(body.get('accept'))
        if accept is None:
            return 'accept'
        if accept:
            if 'reason' in body:
                return 'reason'
            if not isinstance(body.get('sealed'), str) or len(body['sealed']) > SEALED_CHARS \
                    or unb64url(body['sealed'], *SEALED_BYTES) is None:
                return 'sealed'
            return None
        if 'sealed' in body:
            return 'sealed'
        if 'reason' in body and _choice(body['reason'], REASONS) is None:
            return 'reason'
        return None
    return 'body'


# ---- sealing the room's key for one asker (contract §10) ---------------------------------------------------------------

def ask_keys(private: bytes):
    """The asker's pair for ONE ask, from 32 random bytes (the caller's generator): (private key object, public bytes)."""
    return sealing.keypair(private)


def _answer_key(shared: bytes, room: str, ask: str, eph_public: bytes, asker_public: bytes) -> bytes:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    info = INFO + room.encode('ascii') + ask.encode('ascii') + eph_public + asker_public
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=info).derive(shared)


_ZERO_NONCE = bytes(12)


def _seal_once(key: bytes, payload: bytes) -> bytes:
    """ChaCha20-Poly1305 with the zero nonce, the cipher made for this one use: sealing's own cache keeps a key in memory
    after use, which a single-use answer key has no reason to do (review N4)."""
    from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
    return ChaCha20Poly1305(key).encrypt(_ZERO_NONCE, payload, INFO)


def _open_once(key: bytes, box: bytes) -> bytes | None:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
    if len(box) < 16:
        return None
    try:
        return ChaCha20Poly1305(key).decrypt(_ZERO_NONCE, box, INFO)
    except InvalidTag:
        return None


def seal_key(room: str, ask: str, asker_public: bytes, payload: bytes, ephemeral: bytes) -> bytes | None:
    """The room's key (`internet_key.key_payload`) sealed for the asker whose public key is `asker_public`, with a fresh
    ephemeral private key (`ephemeral`, 32 random bytes from the caller). None when the asker's key is not one."""
    if not _match(room, ID) or not _match(ask, ID) or not 1 <= len(payload) <= SEALED_BYTES[1] - 48:
        return None
    key, eph_public = sealing.keypair(ephemeral)
    shared = sealing.shared(key, asker_public)
    if shared is None:
        return None
    # The derived key is used once, so the zero nonce (counter 0) is never used twice with it.
    return eph_public + _seal_once(_answer_key(shared, room, ask, eph_public, asker_public), payload)


def open_key(room: str, ask: str, private, asker_public: bytes, sealed: bytes) -> bytes | None:
    """The room's key payload from `sealed`, with the asker's private key object; None when it does not open."""
    if not isinstance(sealed, bytes) or not SEALED_BYTES[0] <= len(sealed) <= SEALED_BYTES[1]:
        return None
    eph_public, box = sealed[:32], sealed[32:]
    shared = sealing.shared(private, eph_public)
    if shared is None:
        return None
    return _open_once(_answer_key(shared, room, ask, eph_public, asker_public), box)


# ---- timing --------------------------------------------------------------------------------------------------------------

class Floor:
    """The site's `Retry-After`, shared by every kind of request of one converter (review B1): until it expires, no Pace
    that holds it is due, whichever kind of request was refused."""

    def __init__(self):
        self.until = 0.0

    def hold(self, now: float, seconds) -> None:
        if seconds:
            self.until = max(self.until, now + seconds)

    def holds(self, now: float) -> bool:
        return now < self.until


class Pace:
    """When one kind of request may go next: every `interval` seconds (as the site says, held in `bounds`), later after a
    failure (`interval × 2^failures` up to `ceiling`, ±25 % jitter, never before a `Retry-After`). One request of a kind is
    in flight at a time: the caller marks it with `start` and ends it with `ok` or `failed`. A back-off ends only with a
    success of the same kind (`ok`): an event (`soon`) never shortens it. `floor`, shared with the other kinds, holds every
    one of them until a `Retry-After` expires."""

    def __init__(self, bounds, ceiling: int, jitter=None, floor: Floor | None = None):
        self.floor = floor if floor is not None else Floor()
        self.bounds = bounds
        self.interval = bounds[2]
        self.ceiling = ceiling
        self.failures = 0
        self.next_at = 0.0
        self.busy = False
        if jitter is None:
            import random
            jitter = random.random
        self.jitter = jitter

    def set(self, seconds) -> None:
        self.interval = clamp(seconds, self.bounds)

    def due(self, now: float) -> bool:
        return not self.busy and now >= self.next_at and not self.floor.holds(now)

    def start(self) -> None:
        self.busy = True

    def ok(self, now: float, interval=None) -> None:
        if interval is not None:
            self.set(interval)
        self.busy, self.failures = False, 0
        self.next_at = now + self.interval

    def soon(self, now: float) -> None:
        """Due at once (an event: the inbox moved, the seats changed), unless a back-off holds it."""
        if self.failures == 0:
            self.next_at = min(self.next_at, now)

    def failed(self, now: float, retry_after=None) -> None:
        self.busy = False
        self.failures += 1
        wait = min(self.ceiling, self.interval * math.pow(2, min(self.failures, MAX_DOUBLINGS)))
        wait *= 0.75 + 0.5 * self.jitter()
        floor = retry_after if _int(retry_after, 1, 1 << 30) is not None else None
        floor = min(floor, RETRY_AFTER_MAX) if floor else None
        self.floor.hold(now, floor)
        self.next_at = now + max(wait, floor or 0)
