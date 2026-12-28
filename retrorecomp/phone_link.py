"""The transfer of games to the Android app, from the computer's side (Arthur, 27 and 28 December 2026).

The phone's version of a game is made here (android_build) and kept (android_copies). The phone gets by itself those that were asked for here, newer ones
in the place of the older; for anything else its player ticks it on the page « My PC », and it is made then. Each file is checked at its arrival.

The phone listens while the app is on its screen, never while a game is played, and the computer calls it: a computer that listened would
need a rule in its firewall. The first time the phone shows a number, typed here once; it answers with a word both keep. Plain HTTP on the
player's own network, nothing encrypted (his choice): what is said can be overheard there. A stranger that only speaks gets nothing: the phone
takes a number once, and files only from a computer it knows; this computer says its word, and sends, only to a phone that has just proved
that it holds the same word at that very address, and the number, whose three last digits are the end of the phone's address, to that address only. The saves are in no request.

UDP PORT  computer: ASK with its own version, 32 hexadecimal digits      phone, to any version: {"rr": its version, "app", "id", "name", "proofs": [HMAC-SHA256(word, digits|address)...]}
TCP PORT  POST /pair {code, pc, rr}    {id, name, token, rr, app}, or 403
          GET  /have                   {games: [{system, identity, console, file, made, sha256, converted}], without: [machine:dump deleted there], room, contract, app}
          POST /games {pc, games}      {wanted, listed, page}: what the computer has; what comes: the rows with `send`, and what the player ticked (`tick`: ticked at first)
          GET  /wanted                 the same answer, asked every second or two; not `listed`: the app was opened since, and asks for the games again
          POST /told {console, file, state, why, step, lines}      `making`, `failed`; while it is made: 0 converted, 1 checked, 2 built for Android, and the log's new lines
          PUT  /file/<console>/<file>/<card|cover|game>      X-SHA256; 201 once the file is whole. The game comes last and puts the three in place.
                                       404: not wanted there (any more), 507: no room
Every answer but /pair's may be {"turn": false}: another computer is served now. `X-Waits: 1` in a call: this one has something for the phone.
"""
from __future__ import annotations

import contextlib
import hashlib
import hmac
import http.client
import json
import platform
import re
import secrets
import selectors
import socket
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote

PORT = 24613                        # 24611 and 24612 are the rooms' and « Nearby » (netplay)
VERSION = 3                         # of the requests: a phone answers a computer of any version, so that one of them can say which is to be updated
ASK = b'RETRO-RECOMP PHONE %d? ' % VERSION
SEARCH_SECONDS = 0.6
REACH_SECONDS = 4.0                 # to reach it: some phones (MIUI) say nothing at all when no page listens, and one that comes back must not wait for the old call's end
TIMEOUT = 20.0                      # a phone that writes a large file to its memory may take a moment to answer
LOST_SECONDS = 45.0                 # how long a phone that went silent is looked for before the transfer is given up
BLOCK = 1 << 18


class Refused(RuntimeError):
    """The phone said no: a wrong number (`code`), or a computer it does not know any more (`unknown`)."""


class Lost(RuntimeError):
    """The phone does not answer any more."""


class Unwanted(RuntimeError):
    """The phone does not ask for this game any more."""


class Stopped(RuntimeError):
    """The player stopped the conversions here: no other game of this request is made."""


@dataclass
class Phone:
    id: str
    name: str
    token: str = ''
    address: str = ''
    version: int = field(default=VERSION, compare=False)        # of its requests; never written down

    def kept(self) -> dict:
        return {name: getattr(self, name) for name in ('id', 'name', 'token', 'address')}


def this_computer() -> str:
    return (platform.node() or 'PC').split('.')[0][:40]


# ---- the phones this computer knows (datas/phones.json)

def _file() -> Path:
    from .paths import data_directory
    return data_directory() / 'phones.json'


def known(path: Path | None = None) -> list[Phone]:
    try:
        rows = json.loads((path or _file()).read_text(encoding='utf-8'))['phones']
        return [Phone(**{name: str(row.get(name) or '') for name in ('id', 'name', 'token', 'address')}) for row in rows if row.get('id') and row.get('token')]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []


def keep(phone: Phone, path: Path | None = None) -> None:
    from .library import atomic_json
    path = path or _file()
    others = [one for one in known(path) if one.id != phone.id]
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_json(path, {'schema': 1, 'phones': [one.kept() for one in (phone, *others)][:8]})


def forget(phone_id: str, path: Path | None = None) -> None:
    from .library import atomic_json
    path = path or _file()
    atomic_json(path, {'schema': 1, 'phones': [one.kept() for one in known(path) if one.id != phone_id]})


# ---- to find a phone

def _targets(extra=()) -> list[tuple[str, str]]:
    """(this computer's address, where to ask) on each local network, and the addresses already known."""
    from .netplay.lan_transport import local_networks
    found = [(item.address, target) for item in local_networks() for target in (*extra, item.broadcast())]
    return found or [('', target) for target in extra]


def search(phones=(), seconds: float = SEARCH_SECONDS, port: int = PORT, targets=None) -> list[Phone]:
    """The phones whose page is open, one for each address that answers. `phones`: those known; one that proves it is the same comes back with its
    word (`token`), any other without. Never raises: a network that cannot be asked is skipped."""
    selector, sockets, heard, asked = selectors.DefaultSelector(), [], {}, secrets.token_hex(16)
    words = {one.id: one.token for one in phones if one.token}
    try:
        for source, target in targets if targets is not None else _targets([one.address for one in phones if one.address]):
            with contextlib.suppress(OSError):
                sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                sockets.append(sock)
                sock.setblocking(False)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                sock.bind((source, 0))
                selector.register(sock, selectors.EVENT_READ)
                sock.sendto(ASK + asked.encode(), (target, port))
        end = time.monotonic() + seconds
        while selector.get_map() and (left := end - time.monotonic()) > 0:
            for key, _ in selector.select(left):
                with contextlib.suppress(OSError, ValueError, AttributeError):
                    data, (address, _port) = key.fileobj.recvfrom(8192)
                    told = json.loads(data)
                    if type(told.get('rr')) is int and told.get('id'):
                        one, word = str(told['id'])[:64], words.get(str(told['id']), '')
                        proof = hmac.new(word.encode(), f'{asked}|{address}'.encode(), hashlib.sha256).hexdigest()
                        proofs = told.get('proofs')
                        proven = bool(word) and isinstance(proofs, list) and any(isinstance(p, str) and hmac.compare_digest(p.encode(), proof.encode()) for p in proofs[:64])
                        if proven or (one, address) not in heard and len(heard) < 64:
                            heard[one, address] = Phone(one, str(told.get('name') or 'Android')[:60], word if proven else '', address, told['rr'])
    finally:
        selector.close()
        for sock in sockets:
            sock.close()
    return list(heard.values())


# ---- one phone

class Link:
    """What is said to one phone. Every call opens its own connection: the phone's page may close at any time."""

    def __init__(self, phone: Phone, port: int = PORT, timeout: float = TIMEOUT):
        self.phone, self.port, self.timeout = phone, port, timeout
        self.waits = False              # this computer has something for the phone: said while another one is served

    def _word(self) -> dict:
        """How this computer says who it is, in every call but the first: the only place that knows (Calls.java, `known`)."""
        return {'X-Token': self.phone.token, **({'X-Waits': '1'} if self.waits else {})}

    def _call(self, method: str, path: str, body=None, headers=None, sent=None):
        connection = http.client.HTTPConnection(self.phone.address, self.port, timeout=min(self.timeout, REACH_SECONDS))
        try:
            data = body if isinstance(body, bytes) or body is None or hasattr(body, 'read') else json.dumps(body, ensure_ascii=False).encode()
            connection.connect()
            connection.sock.settimeout(self.timeout)
            connection.putrequest(method, path, skip_accept_encoding=True)
            told = {**self._word(), 'Connection': 'close', **({} if data is None else {'Content-Length': str(len(data) if isinstance(data, bytes) else 0)}), **(headers or {})}
            for name, value in told.items():
                connection.putheader(name, value)
            connection.endheaders()
            broken = None
            try:
                if isinstance(data, bytes):
                    connection.send(data)
                elif data is not None:
                    done = 0
                    while block := data.read(BLOCK):
                        connection.send(block)
                        done += len(block)
                        if sent:
                            sent(done)
            except OSError as error:            # it may have answered before the end: no room left
                broken = error
            try:
                answer = connection.getresponse()
            except (OSError, http.client.HTTPException):
                if broken is not None:
                    raise broken from None
                raise
            text = answer.read(1 << 20)
        except (OSError, http.client.HTTPException) as error:
            raise Lost(str(error) or type(error).__name__) from error
        finally:
            connection.close()
        if answer.status == 401:
            raise Refused('unknown')
        try:
            return answer.status, json.loads(text) if text else {}
        except ValueError:
            return answer.status, {}

    def pair(self, code: str) -> Phone:
        status, told = self._call('POST', '/pair', {'code': ''.join(c for c in code if c.isdigit()), 'pc': this_computer(), 'rr': VERSION})
        told = told if status == 200 and isinstance(told, dict) else {}
        one, token = told.get('id'), told.get('token')
        if not (isinstance(one, str) and 0 < len(one) <= 64 and isinstance(token, str) and re.fullmatch('[0-9a-f]{32}', token)) or self.phone.id not in ('', one):
            raise Refused('code')
        self.phone = Phone(one, str(told.get('name') or self.phone.name)[:60], token, self.phone.address, told['rr'] if type(told.get('rr')) is int else 0)
        return self.phone

    def have(self) -> dict:
        return self._call('GET', '/have')[1]

    def offer(self, games: list[dict]) -> dict:
        return self._call('POST', '/games', {'pc': this_computer(), 'games': games})[1]

    def wanted(self) -> dict:
        return self._call('GET', '/wanted')[1]

    def tell(self, console: str, file: str, state: str, why: str = '', **more) -> None:
        self._call('POST', '/told', {'console': console, 'file': file, 'state': state, 'why': why[:300], **more})

    def send(self, console: str, file: str, part: str, path: Path, sent=None) -> bool:
        """One file; True once the phone holds it whole, under the digest given here."""
        with path.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
            stream.seek(0)
            status, told = self._call('PUT', f'/file/{quote(console, safe="")}/{quote(file, safe="")}/{part}', stream,
                                      {'X-SHA256': digest, 'Content-Length': str(path.stat().st_size)}, sent)
        if status == 507:
            raise RuntimeError('The phone has no room left.')
        if status == 404:
            raise Unwanted(file)
        return status == 201 and told.get('sha256') == digest


class Transfer:
    """The computer's part while the app is on a phone's screen: hears what it has, says what is here, sends what goes by itself and what was ticked.

    `rows(have, refused)` gives the list offered after the phone's own word (android_copies.Copies.rows); `copy(row)` a context that gives the folder with the
    game, card.json and cover.png, or None; `make(row)` makes it first when there is none; `told(state, row, **values)` follows: connected, making, sending,
    received, failed, ended. `version()` changes when the list does. `progress()`: what the phone is told while a game is made (android_build.Progress.told)."""

    def __init__(self, link: Link, rows, copy, make, told=lambda state, row=None, **values: None, stop: threading.Event | None = None,
                 find=None, pause: float = 1.0, lost_seconds: float = LOST_SECONDS, progress=lambda: {}, version=lambda: 0):
        self.link, self.rows, self.copy, self.make, self.told, self.progress, self.version = link, rows, copy, make, told, progress, version
        self.stop, self.pause, self.lost_seconds = stop or threading.Event(), pause, lost_seconds
        self.find = find or (lambda: next((one.address for one in search([link.phone]) if one.id == link.phone.id and one.token), None))
        self.refused: set[str] = set()  # the games whose sending failed during this visit: not sent again by themselves
        self.gone = False               # it went silent: nothing is said to its address before it has proved again that it is there

    def _ask(self, call):
        if self.gone:
            address = self.find()
            if not address:
                raise Lost('not found')
            self.link.phone.address, self.gone = address, False
        try:
            return call()
        except Lost:
            self.gone = True
            raise

    def _patiently(self, call):
        """`call`, tried again while the phone is looked for: a Wi-Fi that hiccups loses nothing."""
        end = None
        while True:
            try:
                return self._ask(call)
            except Lost:
                now = time.monotonic()
                end = end or now + self.lost_seconds
                if self.stop.is_set() or now >= end:
                    raise
                self.stop.wait(self.pause)

    @contextlib.contextmanager
    def _heard(self, row: dict, every: float = 3.0):
        """A word to the phone while a game is made, which takes a minute or more: where it stands as soon as that changes, and that the computer
        is still there."""
        over = threading.Event()

        def speak():
            step, last = None, 0.0
            while not over.wait(min(1.0, every)):
                now = self.progress()
                if now.get('lines') or now.get('step') != step or time.monotonic() - last >= every:
                    step, last = now.get('step'), time.monotonic()
                    with contextlib.suppress(Lost, Refused):
                        self._ask(lambda: self.link.tell(row['console'], row['file'], 'making', **now))
        thread = threading.Thread(target=speak, daemon=True, name='retro-recomp-phone')
        thread.start()
        try:
            yield
        finally:
            over.set()
            thread.join(self.link.timeout)

    def run(self) -> int:
        """Until the app is left, or `stop`. The number of games the phone received."""
        received, failed, rows, answer, seen = 0, set(), {}, {}, None
        self.link.waits = True
        try:
            while not self.stop.is_set():
                now = self.version()
                if not answer.get('listed') or now != seen:             # the first time, for an app opened again since, and when a game is ready or asked for here
                    self.link.waits = now != seen                       # one that had its turn, with nothing new, asks for no other
                    have = self._patiently(self.link.have)
                    if have.get('turn') is False:                       # another computer is served: this one waits for its turn
                        answer = {}
                        self.stop.wait(self.pause * 2)
                        continue
                    if not answer.get('listed'):
                        self.refused.clear()
                        self.told('connected')
                    rows, seen, failed = {(row['console'], row['file']): row for row in self.rows(have, set(self.refused))}, now, set()
                    answer = self._patiently(lambda: self.link.offer(list(rows.values())))
                    if answer.get('turn') is False:
                        answer = {}
                        continue
                    self.link.waits = False
                asked = [rows[key] for one in answer.get('wanted') or () if (key := (one.get('console'), one.get('file'))) in rows and key not in failed]
                row = next((row for row in asked if row.get('size')), asked[0] if asked else None)      # what is ready goes before what is still to be made
                if row is None:
                    self.stop.wait(self.pause if answer.get('page') else self.pause * 2)
                else:
                    try:
                        received += self._one(row, failed)
                    except Stopped as error:
                        self.refused.add(row['key'])
                        for one in self._patiently(self.link.wanted).get('wanted') or ():
                            failed.add((one.get('console'), one.get('file')))
                            self._patiently(lambda: self.link.tell(one.get('console'), one.get('file'), 'failed', str(error)))
                        self.told('failed', row, why=str(error))
                if not self.stop.is_set():
                    answer = self._patiently(self.link.wanted)
                    if answer.get('turn') is False:
                        answer = {}
        except Lost:
            self.told('ended')           # the app was left, or the phone went away
        return received

    def _one(self, row: dict, failed: set) -> bool:
        console, file = row['console'], row['file']
        try:
            if not row.get('size'):
                self.told('making', row)
                self._patiently(lambda: self.link.tell(console, file, 'making'))
                with self._heard(row):
                    self.make(row)
                if not any((one.get('console'), one.get('file')) == (console, file) for one in self._patiently(self.link.wanted).get('wanted') or ()):
                    return False                # taken back on the phone while it was made: the copy stays here
            if self.stop.is_set():
                return False                    # the phone was forgotten here, or the converter closes
            with self.copy(row) as folder:
                if folder is None:
                    raise RuntimeError('its Android version is not here any more')
                self._send(row, folder)
            return True
        except Unwanted:                        # taken back while it was sent, here or there
            return False
        except (Lost, Refused, Stopped):
            raise
        except Exception as error:              # this game's trouble is not the next one's
            failed.add((console, file))
            self.refused.add(row['key'])
            self.told('failed', row, why=str(error))
            self._patiently(lambda: self.link.tell(console, file, 'failed', str(error)))
            return False

    def _send(self, row: dict, folder: Path) -> None:
        console, file = row['console'], row['file']
        game = folder / json.loads((folder / 'card.json').read_text(encoding='utf-8'))['file']
        size = game.stat().st_size
        self.told('sending', row, done=0, size=size)
        for part, path in (('card', folder / 'card.json'), ('cover', folder / 'cover.png'), ('game', game)):
            if not path.is_file():
                continue
            follow = (lambda done: self.told('sending', row, done=done, size=size)) if part == 'game' else None
            for _ in range(3):                  # a file that did not arrive whole goes again
                if self._patiently(lambda: self.link.send(console, file, part, path, follow)):
                    break
            else:
                raise RuntimeError(f'{path.name}: the phone did not receive it whole.')
        self.told('received', row)


def offered(games, report_of, judged) -> list[dict]:
    """The collection's games for android_copies.Copies.rows: what the phone lists and asks for. One dump converted twice here is one game there. `judged`: the
    games whose mark is asked for, on the phone and with no version kept here: their reports are read, no other."""
    from . import android_build, android_copies
    rows, marks = {}, {}
    for game in games:
        try:
            console = android_build.console(game)
        except (KeyError, ValueError):
            continue
        key, ready = android_copies.key_of(game.system, game.identity), android_build.supported(game)
        if key not in rows:
            rows[key] = {'key': key, 'system': game.system, 'identity': game.identity, 'console': console, 'file': android_build.file_name(game.executable), 'title': game.title,
                         'ready': ready, 'made': android_build.made(game.system, report_of(game), marks) if key in judged else ''}
    return list(rows.values())
