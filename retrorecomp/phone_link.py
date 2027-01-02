"""The transfer of games to the Android app, from the computer's side (Arthur, 27 and 28 December 2026).

The phone fetches: its page « My PC » lists the computer's games, first those whose Android version is kept here (android_copies), and its player ticks what
he wants. One that is not here is made then (android_build), and kept. An update takes the place of the one on the phone.

The phone listens, only while its « My PC » page or a transfer is on its screen, and the computer calls it: a computer that listened would
need a rule in its firewall. The first time the phone shows a number, typed here once; it answers with a word both keep. Plain HTTP on the
player's own network, nothing encrypted (his choice): what is said can be overheard there. But the word is said that one time only: afterwards each side proves
that it has it, the phone when it is looked for, the computer in every call (`Link._proof`), so that what was overheard cannot be said again. A stranger that
speaks gets nothing: the phone takes a number once, and files only from a computer it knows; the number, whose three last digits are the end of the phone's
address, is said to that address only. The saves are in no request.

UDP PORT  computer: ASK with its own version, 32 hexadecimal digits      phone, to any version: {"rr": its version, "app", "id", "name", "proofs": [HMAC-SHA256(word, digits|address)...]}
TCP PORT  POST /pair {code, pc, rr}    {id, name, token, rr, app}, or 403
          every other call says who calls, X-Pc, and X-Proof: `<n> <HMAC-SHA256(word, nonce|n|method|path|SHA-256 of what is sent)>`; n grows with each call.
          401 {nonce, last, known}     the phone's nonce, another one each time it listens, and the last n it took: the call is made again with them. Not `known`: the word was forgotten there
          POST /games {pc, games}      {wanted, listed, contract, parts}: what the computer has (Copies.rows); what the player ticked, by console, file and identity; the games the app can start;
                                       the files it takes beyond the first three (an app that says none refuses them)
          GET  /wanted                 the same answer, asked every second; not `listed`: a page opened since, which asks for the games again
          POST /told {console, file, state, why, step, lines}      `making`, `failed`; while it is made: 0 converted, 1 checked, 2 built for Android, and the log's new lines
          PUT  /file/<console>/<file>/<card|cover|console|game>      `console`: an LCD handheld cut out, for the phone's home screen. X-SHA256; 201 once the file is whole. The game comes last and puts them in place.
                                       404: not ticked there (any more), 507: no room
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


# What the app draws with: the window's theme, by the names of gui/src/theme.rs. The app checks the same (Calls.java).
COLOURS = ('background', 'header', 'panel', 'button', 'border', 'subtle_border', 'text', 'muted', 'disabled', 'gold', 'gold_text', 'selected')


def theme(name, colours) -> dict | None:
    """The computer's colours as they are said to a phone; None when they are not twelve colours. The name is a preset's, or « custom »: never a player's own words."""
    if not isinstance(colours, dict) or any(type(colours.get(one)) not in (int, float) or colours[one] != int(colours[one]) or not 0 <= colours[one] <= 0xFFFFFF for one in COLOURS):
        return None
    return {'name': name if isinstance(name, str) and re.fullmatch('[a-z]{1,20}', name) else '', 'colours': {one: int(colours[one]) for one in COLOURS}}


def this_computer() -> str:
    return (platform.node() or 'PC').split('.')[0][:40]


# ---- the phones this computer knows (datas/settings/phones.json)

def _file() -> Path:
    from . import data_places
    from .paths import data_directory
    return data_places.file('phones.json', data_directory())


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

def pc_of(word: str) -> str:
    """Which computer calls, for the phone to know which word to check: says nothing of the word itself."""
    return hashlib.sha256(word.encode()).hexdigest()[:16]


class Link:
    """What is said to one phone. Every call opens its own connection: the phone's page may close at any time."""

    def __init__(self, phone: Phone, port: int = PORT, timeout: float = TIMEOUT):
        self.phone, self.port, self.timeout = phone, port, timeout
        self.nonce, self.number = '', 0
        self.speaks = threading.Lock()  # one call at a time: the phone takes each number once, and in order

    def _proof(self, method: str, path: str, digest: str) -> dict:
        """That this computer holds the word, for this very call and no other (Calls.java, `known`). The word itself is not said."""
        self.number += 1
        proof = hmac.new(self.phone.token.encode(), f'{self.nonce}|{self.number}|{method}|{path}|{digest}'.encode(), hashlib.sha256).hexdigest()
        return {'X-Pc': pc_of(self.phone.token), 'X-Proof': f'{self.number} {proof}'}

    def _call(self, method: str, path: str, body=None, headers=None, sent=None):
        data = body if isinstance(body, bytes) or body is None or hasattr(body, 'read') else json.dumps(body, ensure_ascii=False).encode()
        with self.speaks:
            for _ in range(3):
                status, told = self._once(method, path, data, headers or {}, sent)
                if status != 401:
                    return status, told
                if told.get('known') is not True or not isinstance(told.get('nonce'), str) or type(told.get('last')) is not int:
                    raise Refused('unknown')
                self.nonce, self.number = told['nonce'], told['last']       # the page was opened again since, or this converter was
                if hasattr(data, 'seek'):
                    data.seek(0)
        raise Lost('the phone does not take the proof')

    def _once(self, method: str, path: str, data, headers: dict, sent):
        digest = headers.get('X-SHA256') or hashlib.sha256(data if isinstance(data, bytes) else b'').hexdigest()
        connection = http.client.HTTPConnection(self.phone.address, self.port, timeout=min(self.timeout, REACH_SECONDS))
        try:
            connection.connect()
            connection.sock.settimeout(self.timeout)
            connection.putrequest(method, path, skip_accept_encoding=True)
            told = {**(self._proof(method, path, digest) if self.phone.token else {}), 'Connection': 'close', **({} if data is None else {'Content-Length': str(len(data) if isinstance(data, bytes) else 0)}), **headers}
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
        try:
            told = json.loads(text) if text else {}
        except ValueError:
            told = {}
        return answer.status, told if isinstance(told, dict) else {}

    def pair(self, code: str) -> Phone:
        status, told = self._call('POST', '/pair', {'code': ''.join(c for c in code if c.isdigit()), 'pc': this_computer(), 'rr': VERSION})
        told = told if status == 200 and isinstance(told, dict) else {}
        one, token = told.get('id'), told.get('token')
        if not (isinstance(one, str) and 0 < len(one) <= 64 and isinstance(token, str) and re.fullmatch('[0-9a-f]{32}', token)) or self.phone.id not in ('', one):
            raise Refused('code')
        self.phone = Phone(one, str(told.get('name') or self.phone.name)[:60], token, self.phone.address, told['rr'] if type(told.get('rr')) is int else 0)
        return self.phone

    def offer(self, games: list[dict], theme: dict | None = None) -> dict:
        """The list; `theme`: this computer's colours, for an app that wears the same. One that knows nothing of it leaves it there."""
        return self._call('POST', '/games', {'pc': this_computer(), 'games': games, **({'theme': theme} if theme else {})})[1]

    def wanted(self) -> dict:
        return self._call('GET', '/wanted')[1]

    def tell(self, console: str, file: str, state: str, why: str = '', **more) -> dict:
        return self._call('POST', '/told', {'console': console, 'file': file, 'state': state, 'why': why[:300], **more})[1]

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
    """The computer's part while a phone's page is open: says what it has, makes what is ticked and not here, sends it.

    `rows()` gives the list offered (android_copies.Copies.rows); `copy(row)` a context that gives the folder with the game, card.json and cover.png, or None;
    `make(row)` makes it first when there is none; `told(state, row, **values)` follows: connected, asked (`rows`, what the phone still waits for), making, sending, received, failed, ended. `version()` changes
    when the list does. `progress()`: what the phone is told while a game is made (android_build.Progress.told)."""

    def __init__(self, link: Link, rows, copy, make, told=lambda state, row=None, **values: None, stop: threading.Event | None = None,
                 find=None, pause: float = 1.0, lost_seconds: float = LOST_SECONDS, progress=lambda: {}, version=lambda: 0,
                 theme=lambda: None):
        self.link, self.rows, self.copy, self.make, self.told, self.progress, self.version = link, rows, copy, make, told, progress, version
        self.theme, self.worn = theme, None         # this computer's colours now; those the phone was given last
        self.stop, self.pause, self.lost_seconds = stop or threading.Event(), pause, lost_seconds
        self.find = find or (lambda: next((one.address for one in search([link.phone]) if one.id == link.phone.id and one.token), None))
        self.listing: list[dict] = []   # the rows last given
        self.takes = ()                 # what the app takes beyond a card, a cover and a game: its own word (_offer)
        self.gone = False               # it went silent: nothing is said to its address before it has proved again that it is there

    def _offer(self):
        """The list as it stands, with the computer's colours when it has some."""
        worn = self.theme()
        answer = self.link.offer(self.listing, worn) if worn else self.link.offer(self.listing)
        self.worn, self.takes = worn, answer.get('parts') or ()
        return answer

    def _ask(self, call):
        again = self.gone
        if self.gone:
            address = self.find()
            if not address:
                raise Lost('not found')
            self.link.phone.address, self.gone = address, False
        try:
            if again:
                self.link.wanted()      # a small call first: a page opened again wants new proofs, and a large file refused half-way could not learn it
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
                now, dressed = self.progress(), self.theme() != self.worn
                if now.get('lines') or now.get('step') != step or time.monotonic() - last >= every:
                    step, last = now.get('step'), time.monotonic()
                    with contextlib.suppress(Lost, Refused):
                        if self._ask(lambda: self.link.tell(row['console'], row['file'], 'making', **now)).get('listed') is False:
                            dressed = True          # its page was opened again: it shows the games without waiting for this one
                if dressed:
                    with contextlib.suppress(Lost, Refused):
                        self._ask(self._offer)
        thread = threading.Thread(target=speak, daemon=True, name='retro-recomp-phone')
        thread.start()
        try:
            yield
        finally:
            over.set()
            thread.join(self.link.timeout)

    def run(self) -> int:
        """Until the phone's page closes, or `stop`. The number of games it received."""
        received, failed, rows, answer, seen = 0, set(), {}, {}, None
        try:
            while not self.stop.is_set():
                now = self.version(), self.theme()
                if not answer.get('listed') or now != seen:             # the first time, for a page opened again since, and when an Android version is ready or gone here
                    opened = not answer.get('listed')
                    self.listing, seen = self.rows(), now
                    rows = {(row['console'], row['identity']): row for row in self.listing}
                    answer = {**self._patiently(self._offer), 'listed': True}
                    if opened:
                        failed = set()
                        self.told('connected', contract=answer.get('contract'), asked=max((row.get('contract', 1) for row in self.listing), default=1))
                asked = []
                for one in answer.get('wanted') or ():
                    console, file, row = one.get('console'), one.get('file'), rows.get((one.get('console'), one.get('identity')))
                    if (console, file) in failed:
                        continue
                    if row is None:                 # its PC game and its Android version left since it was ticked
                        failed.add((console, file))
                        self._patiently(lambda: self.link.tell(console, file, 'failed', 'it is not on the computer any more'))
                    else:
                        asked.append({**row, 'file': file})         # under the name it was ticked by, whatever the list calls it now
                asked.sort(key=lambda row: not row.get('size'))
                self.told('asked', rows=asked)
                row = asked[0] if asked else None           # what is here goes before what is still to be made
                if row is None:
                    self.stop.wait(self.pause)
                    if not self.stop.is_set():
                        answer = self._patiently(self.link.wanted)
                    continue
                try:
                    received += self._one(row, failed)
                except Stopped as error:
                    for one in self._patiently(self.link.wanted).get('wanted') or ():
                        failed.add((one.get('console'), one.get('file')))
                        self._patiently(lambda: self.link.tell(one.get('console'), one.get('file'), 'failed', str(error)))
                    self.told('failed', row, why=str(error), stopped=True)
                answer = self._patiently(self.link.wanted)
        except Lost:
            self.told('ended')           # the page was closed, or the phone went away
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
                    return False                # taken back on the phone while it was made: its Android version stays here
            if self.stop.is_set():
                return False                    # the phone was forgotten here, the switch turned off, or the converter closes
            with self.copy(row) as folder:
                if folder is None:
                    raise RuntimeError('its Android version is not here any more')
                self._send(row, folder)
            return True
        except Unwanted:                        # taken back while it was sent
            return False
        except (Lost, Refused, Stopped):
            raise
        except Exception as error:              # this game's trouble is not the next one's
            failed.add((console, file))
            self.told('failed', row, why=str(error))
            self._patiently(lambda: self.link.tell(console, file, 'failed', str(error)))
            return False

    def _send(self, row: dict, folder: Path) -> None:
        console, file = row['console'], row['file']
        game = folder / json.loads((folder / 'card.json').read_text(encoding='utf-8'))['file']
        size = game.stat().st_size
        self.told('sending', row, done=0, size=size)
        for part, path in (('card', folder / 'card.json'), ('cover', folder / 'cover.png'), ('console', folder / 'console.png'), ('game', game)):
            if not path.is_file() or part == 'console' and part not in self.takes:
                continue
            follow = (lambda done: self.told('sending', row, done=done, size=size)) if part == 'game' else None
            for _ in range(3):                  # a file that did not arrive whole goes again
                if self._patiently(lambda: self.link.send(console, file, part, path, follow)):
                    break
            else:
                raise RuntimeError(f'{path.name}: the phone did not receive it whole.')
        self.told('received', row)


def offered(games, report_of) -> list[dict]:
    """The collection's games for android_copies.Copies.rows: what the phone lists, compares and asks for. One dump converted twice here is one game there."""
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
                         'ready': ready, 'made': android_build.made(game.system, report_of(game), marks) if ready else ''}
    return list(rows.values())
