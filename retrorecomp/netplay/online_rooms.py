"""The online games list (M2): the converter's side of the site's five calls and three static files. Contract:
.build/next-version/M2-contract.md, draft 5 (approved by the lead on 7 December 2026); the pure half is `online_list`.

Arthur's word of 7 December, through the lead: the list must not load the OVH hosting. So the site sets the pace and this
converter never goes faster (contract §7):

* `ListReader` reads the list file only while the « Online games » page is shown and the window is not minimised, at the
  `refresh` the file gives, with `If-Modified-Since` (OVH sends no ETag; an unchanged list is a 304 with no body);
* `HostListing` keeps one published room alive: it reads the room's static inbox every `look` seconds and calls the site only
  when something moved (an ask arrived, the seats changed) or for the sparse keep-alive beat; a room with nothing left to
  offer is withdrawn at once;
* `AskFlow` asks once, watches the ask's static file, and makes ONE call when it says « answered ».

Each `step(now)` makes at most one request, and only when its `Pace` says so: one request of a kind in flight, back-off with
jitter after any failure, never a retry loop. `now` is the caller's monotonic clock (a test drives a fake one). Everything the
site sends is read through `online_list`'s bounds; an error is kept as a fixed code (`failure`), never as the site's text.
"""
from __future__ import annotations

import email.utils
import http.client
import threading
import urllib.error
import urllib.parse
import urllib.request
import zlib

from . import online_list as rules

LIST_PATH = '/netplay/rooms-v1.json'
INBOX_PATH = '/netplay/inbox/{}.json'
WATCH_PATH = '/netplay/watch/{}.json'
TIMEOUT = 10
EXIT_TIMEOUT = 2


class SiteDown(Exception):
    """The site could not be reached (no network, a cut line, a timeout)."""


class SiteRefused(Exception):
    """The site answered with an error: `status`, `code` (its stable code) and `retry_after` (seconds, or None)."""

    def __init__(self, status: int, code: str, retry_after=None):
        super().__init__(code)
        self.status = status
        self.code = code
        self.retry_after = retry_after


def failure(error) -> str:
    """The fixed meaning of an error, which the window turns into one of its own sentences (contract §11)."""
    if isinstance(error, SiteDown):
        return 'network'
    if not isinstance(error, SiteRefused):
        return 'refused'
    status, code = error.status, error.code
    if status == 401:
        return 'sign_in'
    if status == 426:
        return 'outdated'
    if status == 429:
        return 'busy'
    if status == 503:
        return 'full' if code == 'list_full' else 'paused'
    if status == 404:
        return code if code in ('room_gone', 'ask_gone') else 'closed'
    if status == 403 and code == 'not_allowed':
        return 'blocked'
    if status == 409 and code in ('room_full', 'watch_closed', 'room_busy', 'already_asked', 'already_answered'):
        return code
    if status == 400 and code in ('unknown_system', 'ipv4_needed', 'unsupported_version'):
        return code
    return 'refused'


def _date(value) -> float | None:
    try:
        parsed = email.utils.parsedate_to_datetime(value) if value else None
    except (TypeError, ValueError, IndexError):
        return None
    return parsed.timestamp() if parsed is not None and parsed.tzinfo is not None else None


def _gunzip(raw: bytes, limit: int) -> bytes | None:
    stream = zlib.decompressobj(16 + zlib.MAX_WBITS)
    try:
        data = stream.decompress(raw, limit + 1)
    except zlib.error:
        return None
    return data if len(data) <= limit and stream.eof else None


def _loopback(base: str) -> bool:
    import ipaddress
    host = (urllib.parse.urlsplit(base).hostname or '').lower()
    if host == 'localhost':
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def service_base() -> str:
    """The service's base URL, or '' when there is none. In a test process (paths.running_tests) only a service on this
    computer's loopback is ever reached: a test that forgot its fake site gets « no network », never the live list (review S6)."""
    from .. import online_link, paths
    base = online_link.service_url()
    if base and paths.running_tests() and not _loopback(base):
        return ''
    return base


class Site:
    """The service: API calls through `online_link._call` (one try: the back-off is ours) and the static files with a
    conditional read. `token()` gives the account's token, or None when this converter is not signed in. `floor` is the
    site's `Retry-After`, shared by every kind of request (online_list.Floor; the window's list reader shares it too)."""

    def __init__(self, token=None, floor=None):
        self.token = token or _account_token
        self.floor = floor if floor is not None else rules.Floor()

    def api(self, method: str, route: str, payload: dict | None = None, ipv4: bool = False, token: str | None = None,
            timeout: float = TIMEOUT) -> dict:
        """One call. `ipv4`: over an IPv4 connection only (a Public room's calls: the site lists the address the request
        came from, and only an IPv4 one, contract §9). `token`: this one instead of the account's (a withdraw at sign-out)."""
        from .. import online_link, service_link
        token = token or self.token()
        if not token:
            raise SiteRefused(401, 'unauthorized')
        if not service_base():
            raise SiteDown()
        try:
            return online_link._call(method, route, payload=payload, token=token, timeout=timeout,
                                     limit=rules.ANSWER_LIMIT, retry=False, family=service_link.IPV4 if ipv4 else None)[1]
        except online_link.ServiceConnectionError as error:
            raise SiteDown() from error
        except online_link.ServiceError as error:
            if error.status == 0:
                raise SiteDown() from error             # no service address at all
            seconds = None
            if error.status == 429:                     # the header first; a body's detail only as a second source (B2)
                seconds = rules.retry_after(getattr(error, 'retry_after', None)) or rules.retry_after(error.detail)
            raise SiteRefused(error.status, error.reason, seconds) from error

    def static(self, path: str, since: str | None, limit: int, timeout: float = TIMEOUT):
        """(status, body or None, Last-Modified, the answer's Date as a Unix time). Never follows a redirect."""
        from .. import __version__, online_link, service_link
        base = service_base()
        if not base:
            raise SiteDown()
        headers = {'User-Agent': f'RetroRecomp/{__version__}', 'Accept-Encoding': 'gzip'}
        if since:
            headers['If-Modified-Since'] = since

        def read(response):
            status = response.status if hasattr(response, 'status') else response.code
            raw = response.read(limit + 1) if status == 200 else response.read(rules.FILE_LIMIT + 1)[:0]
            got = response.headers or {}
            return status, raw, str(got.get('Content-Encoding') or '').lower(), got.get('Last-Modified'), got.get('Date')
        try:
            status, raw, encoding, modified, date = service_link.exchange(
                online_link._OPENER, lambda: urllib.request.Request(base + path, headers=headers), timeout, read, retry=False)
        except (OSError, http.client.HTTPException) as error:
            raise SiteDown() from error
        if status != 200:
            return status, None, None, _date(date)
        if encoding == 'gzip':
            raw = _gunzip(raw, limit)
        if raw is None or len(raw) > limit:
            return 0, None, None, _date(date)       # too large, or a broken gzip: a failure for the caller
        modified = modified if isinstance(modified, str) and len(modified) <= 64 else None
        return 200, raw, modified, _date(date)


def _escaped(owner, now: float) -> bool:
    """Something escaped a step (a bug, or a parser that raised on what the site sent): every request of `owner` in flight is
    ended as a failure, so its back-off runs and the next step can try again (review B3: a pace left busy froze the list)."""
    for pace in vars(owner).values():
        if isinstance(pace, rules.Pace) and pace.busy:
            pace.failed(now)
    owner.last = 'refused'
    return True


def _account_token():
    from .. import online_account
    current = online_account.account()
    return current['token'] if current else None


# ---- the list ----------------------------------------------------------------------------------------------------------

class ListReader:
    """The « Online games » page's list. `step(now, shown)` reads it when the page is shown and the pace allows."""

    def __init__(self, site: Site, jitter=None):
        self.site = site
        self.pace = rules.Pace(rules.REFRESH, rules.LIST_BACKOFF, jitter, site.floor)
        self.view = None                    # the last ListView, or None before the first good read
        self.raw = None                     # its bytes: a 304 re-reads them at the new Date (freshness moves on)
        self.since = None
        self.closed = False                 # 404: M2 is not open on this site
        self.stopped = False                # LIST_FAILURES in a row: waits for « Try again »
        self.last = None                    # the last failure's meaning

    def retry(self) -> None:
        """« Try again »: one read at the next step."""
        self.stopped = False
        self.pace.failures = 0
        self.pace.busy = False
        self.pace.next_at = 0.0

    def step(self, now: float, shown: bool) -> bool:
        try:
            return self._step(now, shown)
        except Exception:
            _escaped(self, now)
            if self.pace.failures >= rules.LIST_FAILURES:
                self.stopped = True
            return True

    def _step(self, now: float, shown: bool) -> bool:
        if not shown or self.stopped or not self.pace.due(now):
            return False
        self.pace.start()
        try:
            status, data, modified, date = self.site.static(LIST_PATH, self.since, rules.LIST_LIMIT)
        except SiteDown as error:
            return self._failed(now, error)
        if status == 404:
            self.closed, self.view, self.raw, self.since = True, None, None, None
            self.pace.ok(now)
            return True
        if status == 304 and self.raw is not None:
            data = self.raw
        elif status != 200:
            return self._failed(now, SiteRefused(status, 'bad_answer'))
        view = rules.parse_list(data, date)
        if view is None:
            self.since = None                   # a file that does not parse is read whole next time
            return self._failed(now, SiteRefused(200, 'bad_answer'))
        self.closed, self.view, self.raw, self.last = False, view, data, None
        if status == 200:
            self.since = modified
        self.pace.ok(now, view.refresh)
        return True

    def _failed(self, now, error) -> bool:
        self.last = failure(error)
        self.pace.failed(now, getattr(error, 'retry_after', None))
        if self.pace.failures >= rules.LIST_FAILURES:
            self.stopped = True
        return True


# ---- a published room --------------------------------------------------------------------------------------------------

class HostListing:
    """One published room. `describe()` gives the publish body's fields for the room as it is now (online_list.publish_body's
    keywords), or None when it has nothing to offer (no free seat, and in Public no free watch slot) or must not be listed:
    the room is then withdrawn at once. New asks go to `on_ask(Ask)`; `answer` queues the host's answer.

    States: 'idle' (nothing published), 'listed', 'paused' (the site's switch; only the static list is read, every
    `PAUSED_LOOK` seconds, until it says the list is back), and the stops that need the player: 'sign_in', 'outdated',
    'lost' (the room could not be published again), 'refused' (a field the site refused: `last` says which code)."""

    PAUSED_LOOK = 300
    BEAT_GAP = 8                        # the site's cap: one beat per 8 s per room, whatever moves
    PUBLISH_GAP = 20                    # a room published again (a seat freed up) waits this long after the last publish
    ANSWER_GAP = 2
    STOPS = ('sign_in', 'outdated', 'lost', 'refused')

    def __init__(self, site: Site, describe, on_ask=None, jitter=None):
        self.site = site
        self.describe = describe
        self.on_ask = on_ask or (lambda ask: None)
        self.state = 'idle'
        self.last = None
        self.room = None
        self.inbox = None
        self.inbox_since = None
        self.inbox_n = None
        self.sent = None                    # the beat fields last told to the site
        self.seen = set()                   # asks already handed to on_ask
        self.answers = []                   # (ask id, body) waiting to be sent
        self.republished = False            # one republish after a lost room, then 'lost'
        floor = site.floor
        self.publish = rules.Pace((self.PUBLISH_GAP,) * 3, rules.LIST_BACKOFF, jitter, floor)
        self.beat = rules.Pace(rules.BEAT, rules.ROOM_BACKOFF, jitter, floor)
        self.look = rules.Pace(rules.LOOK_INBOX, rules.ROOM_BACKOFF, jitter, floor)
        self.answering = rules.Pace((self.ANSWER_GAP,) * 3, rules.ROOM_BACKOFF, jitter, floor)
        self.beat_at = None                 # when the last beat was sent (BEAT_GAP)
        self.paused_look = rules.Pace((self.PAUSED_LOOK, self.PAUSED_LOOK, self.PAUSED_LOOK), rules.LIST_BACKOFF, jitter, floor)
        self.paused_since = None
        self.beat_ok_at = None
        self.want_withdraw = False
        self.public = False                 # the room was published Public: its calls go over IPv4 (contract §9)
        self.inbox_missing = False          # the inbox read failed (404, or a file that does not parse) and one beat was sent
                                            # for it: the next failures send none, until a good read
        self.closed = False                 # withdraw_now ran: a publish that lands after it is withdrawn at once
        self.closed_token = None            # the token withdraw_now read (a sign-out drops it before the publish lands)
        self.handover = threading.Lock()    # `closed` and `room` change together: withdraw_now runs on another thread
        self.listed_as = None               # what the publish told the site beyond the beat's fields (kind, port, ...)

    # ---- the caller's side ----

    def answer(self, ask: str, body: dict) -> None:
        if rules.ID.fullmatch(ask or '') and isinstance(body, dict):
            self.answers.append((ask, body))

    def stop(self) -> None:
        """Unpublish (the box unticked, the room closed, sign-out): one withdraw at the next step, then nothing."""
        self.want_withdraw = self.room is not None
        if self.state not in self.STOPS:
            self.state = 'idle'

    def withdraw_now(self, token: str | None = None) -> None:
        """The converter exits, or the account signs out (its token, read before it is dropped): one withdraw, the short
        exit timeout, no retry (expiry is the backstop). A publish still in flight is withdrawn when it lands."""
        token = token or self.site.token()
        with self.handover:
            self.closed, self.closed_token = True, token
            room, self.room = self.room, None
        self.state, self.want_withdraw = 'idle', False
        if room is not None:
            _api_quick(self.site, 'DELETE', f'netplay/rooms/{room}', token, self.public)

    # ---- one request at most ----

    def step(self, now: float) -> bool:
        try:
            return self._step(now)
        except Exception:
            return _escaped(self, now)

    def _step(self, now: float) -> bool:
        if self.closed:
            return False
        if self.want_withdraw:
            return self._withdraw(now)
        if self.state in self.STOPS:
            return False
        if self.state == 'paused':
            return self._paused(now)
        if self.state == 'idle' and self.room is None:
            return False
        fields = self.describe()
        if fields is None:                  # nothing left to offer: withdrawn at once, nothing more read
            if self.room is not None:
                self.want_withdraw = True
                return self._withdraw(now)
            return False
        if self.room is None:
            return self._publish(now, fields) if self.publish.due(now) else False
        if self._listed_fields(fields) != self.listed_as:
            return self._republish(now)
        if self.answers and self.answering.due(now):
            return self._answer(now)
        if self.beat_ok_at is not None and now - self.beat_ok_at > 2.5 * self.beat.interval:
            return self._lost(now)
        changed = self._beat_fields(fields) != self.sent
        if changed:
            self.beat.soon(now)
        if self.beat.due(now) and (self.beat_at is None or now - self.beat_at >= self.BEAT_GAP):
            return self._beat(now, fields)
        if self.look.due(now):
            return self._look(now)
        return False

    def start(self) -> None:
        """Publish (the box ticked): at the next step."""
        if self.state not in self.STOPS:
            self.state = 'listed' if self.room else 'publishing'
        self.want_withdraw = False

    # ---- the requests ----

    @staticmethod
    def _beat_fields(fields):
        return (fields.get('seats_free'), fields.get('state'), fields.get('watching'))

    @staticmethod
    def _listed_fields(fields):
        """What only a publish tells the site (the kind, the port, the watch slots, the max ping, the block list...): when it
        changes, the room is withdrawn at once and published again (second review F1: a room switched from Public to « On
        request » kept its address in the list)."""
        try:
            body = rules.publish_body(**fields)
        except ValueError:
            return None
        return tuple(sorted((name, repr(value)) for name, value in body.items() if name not in ('seats_free', 'state', 'watching')))

    def _republish(self, now) -> bool:
        """The room as listed is no longer the room: one withdraw now; the publish follows at the publish's own pace."""
        room, self.room = self.room, None
        self.inbox = self.sent = self.beat_ok_at = self.listed_as = None
        self.state = 'publishing'
        try:
            self.site.api('DELETE', f'netplay/rooms/{room}', ipv4=self.public)
        except (SiteDown, SiteRefused):
            pass                                # expiry is the backstop
        return True

    def _publish(self, now, fields) -> bool:
        if self.state == 'idle':
            return False
        try:
            body = rules.publish_body(**fields)
        except ValueError:
            self.state, self.last = 'refused', 'bad_field'
            return False
        public = body['kind'] == 'public'
        self.publish.start()
        try:
            answer = rules.parse_publish_answer(self.site.api('POST', 'netplay/rooms', body, ipv4=public))
            if answer is None:
                raise SiteRefused(200, 'bad_answer')
        except (SiteDown, SiteRefused) as error:
            return self._refused(now, self.publish, error)
        with self.handover:                 # the room is set only if withdraw_now has not run: one of the two withdraws it
            closed = self.closed
            if not closed:
                self.room = answer['room']
        if closed:                          # the converter closed while this publish was in flight (review S2, third pass a)
            self.publish.ok(now)
            _api_quick(self.site, 'DELETE', f'netplay/rooms/{answer["room"]}', self.closed_token, public)
            return True
        self.inbox, self.public = answer['inbox'], public
        self.listed_as = self._listed_fields(fields)
        self.inbox_since, self.inbox_n, self.seen, self.inbox_missing = None, None, set(), False
        self.sent = self._beat_fields(fields)
        self.state, self.last = 'listed', None
        self.publish.ok(now)
        self.beat.ok(now, answer['beat'])
        self.beat_ok_at = now
        self.look.ok(now, answer['look'])
        self.look.next_at = now             # the inbox is read at once, then at its pace
        return True

    def _beat(self, now, fields) -> bool:
        try:
            body = rules.beat_body(seats_free=fields['seats_free'], state=fields['state'], watching=fields.get('watching'))
        except (KeyError, ValueError):
            self.state, self.last = 'refused', 'bad_field'
            return False
        self.beat.start()
        self.beat_at = now
        try:
            answer = rules.parse_beat_answer(self.site.api('POST', f'netplay/rooms/{self.room}/beat', body, ipv4=self.public))
            if answer is None:
                raise SiteRefused(200, 'bad_answer')
        except (SiteDown, SiteRefused) as error:
            return self._refused(now, self.beat, error)
        self.sent = self._beat_fields(fields)
        self.beat.ok(now, answer['beat'])
        self.beat_ok_at = now
        self.look.set(answer['look'])
        self.republished = False
        for ask in answer['asks']:
            if ask.ask not in self.seen:
                self.seen.add(ask.ask)
                self.on_ask(ask)
        return True

    def _look(self, now) -> bool:
        self.look.start()
        try:
            status, data, modified, _date = self.site.static(INBOX_PATH.format(self.inbox), self.inbox_since, rules.FILE_LIMIT)
        except SiteDown as error:
            self.last = failure(error)
            self.look.failed(now)
            return True
        if status == 404:
            # The room is gone, or M2 paused: ONE beat tells which, when its own pace allows (a back-off or a Retry-After
            # holds it: review B1). The inbox read backs off too while the file stays missing, and sends no other beat:
            # a room the beat keeps alive with no inbox is a slip of the site's, not a reason to call it more often.
            if not self.inbox_missing:
                self.inbox_missing = True
                self.beat.soon(now)
            self.look.failed(now)
            return True
        if status == 304:
            self.inbox_missing = False
            self.look.ok(now)
            return True
        found = rules.parse_inbox(data) if status == 200 else None
        if found is None:
            self.inbox_since = None
            self.look.failed(now)
            if not self.inbox_missing:          # resync with ONE beat while the file stays bad (second review F4)
                self.inbox_missing = True
                self.beat.soon(now)
            return True
        count, paused = found
        self.inbox_missing = False
        self.inbox_since = modified
        # `n` is a change marker, not a count (contract draft 7): any value other than the last one seen is a move, a
        # smaller one too (the site's file writes may land out of order). The first read beats once, so that an ask that
        # came between the publish and that read is not left for the keep-alive.
        moved = self.inbox_n is not None and count != self.inbox_n
        first = self.inbox_n is None and count > 0
        self.inbox_n = count
        self.look.ok(now)
        if paused:
            return self._pause(now)
        if moved or first:
            self.beat.soon(now)
        return True

    def _answer(self, now) -> bool:
        ask, body = self.answers.pop(0)
        self.answering.start()
        try:
            self.site.api('POST', f'netplay/asks/{ask}/answer', body, ipv4=self.public)
        except SiteDown as error:
            self.answers.insert(0, (ask, body))
            self.last = failure(error)
            self.answering.failed(now)
            return True
        except SiteRefused as error:
            meaning = failure(error)
            if meaning in ('busy',):
                self.answers.insert(0, (ask, body))
                self.answering.failed(now, error.retry_after)
                return True
            self.answering.ok(now)              # gone, already answered...: that answer is dropped
            if meaning in ('sign_in', 'outdated', 'paused'):
                return self._refused(now, self.answering, error)
            return True
        self.answering.ok(now)
        return True

    def _withdraw(self, now) -> bool:
        room, self.room = self.room, None
        self.want_withdraw = False
        self.inbox = self.sent = self.beat_ok_at = None
        if room is None:
            return False
        try:
            self.site.api('DELETE', f'netplay/rooms/{room}', ipv4=self.public)
        except (SiteDown, SiteRefused):
            pass                                # expiry is the backstop; never a second try
        return True

    def _lost(self, now) -> bool:
        """No beat went through for 2.5 beats: the room is gone on the site. One republish, after the back-off."""
        self.room = self.inbox = self.sent = self.beat_ok_at = None
        if self.republished:
            self.state, self.last = 'lost', 'room_gone'
            return False
        self.republished = True
        self.publish.failed(now)
        return False

    def _pause(self, now) -> bool:
        self.state, self.last = 'paused', 'paused'
        self.room = self.inbox = self.sent = self.beat_ok_at = None
        self.paused_look.ok(now)
        return True

    def _paused(self, now) -> bool:
        """Paused: no API call at all. The static list says when the list is back (a conditional read: unchanged is a 304);
        then the room is published again."""
        if not self.paused_look.due(now):
            return False
        self.paused_look.start()
        try:
            status, data, modified, date = self.site.static(LIST_PATH, self.paused_since, rules.LIST_LIMIT)
        except SiteDown:
            self.paused_look.failed(now)
            return True
        view = rules.parse_list(data, date) if status == 200 else None
        if status == 200:
            self.paused_since = modified if view is not None else None
        self.paused_look.ok(now)
        if view is not None and not view.paused and not view.newer:
            self.state, self.last = 'publishing', None
            self.publish.next_at = now
        return True

    def _refused(self, now, pace, error) -> bool:
        meaning = failure(error)
        self.last = meaning
        if meaning in ('sign_in', 'outdated'):
            pace.ok(now)
            self.state, self.room = meaning, None
            return True
        if meaning == 'paused':
            pace.ok(now)
            return self._pause(now)
        if meaning == 'room_gone':
            pace.ok(now)
            return self._lost(now) or True
        if meaning in ('network', 'busy', 'full'):
            pace.failed(now, getattr(error, 'retry_after', None))
            if pace is self.publish and self.republished:   # the one republish after a lost room did not go through (N1)
                self.state, self.last = 'lost', 'room_gone'
            return True
        pace.ok(now)
        self.state, self.room = 'refused', None
        return True


def _api_quick(site, method, route, token=None, ipv4=False):
    """One call with the short exit timeout (the converter is closing, or the account signing out); never raises."""
    try:
        site.api(method, route, token=token, ipv4=ipv4, timeout=EXIT_TIMEOUT)
    except (SiteDown, SiteRefused):
        pass


# ---- asking to enter a room --------------------------------------------------------------------------------------------

class AskFlow:
    """One ask: `step(now)` sends it, watches its static file until its expiry, and makes one GET when it says « answered ».

    States: 'asking', 'waiting', then one end: 'accepted' (`invitation` holds the room's key and `passcode` this ask's pass, which
    the HELLO shows: internet_key.online_payload), 'refused' (`reason`), 'expired',
    'failed' (`last` says why), 'cancelled'. `private` is 32 random bytes for this ask's key pair (never reused); `wall()`
    is the wall clock, to turn the ask's `expires_utc` into a deadline on `now`'s clock."""

    MAX_WATCH = 240
    FALLBACK_EVERY = 10
    ASK_AGAIN = 5                       # an ask that could not be sent waits 5 s × 2^failures (review S3; it was 0)
    ENDS = ('accepted', 'refused', 'expired', 'failed', 'cancelled')

    def __init__(self, site: Site, room: rules.Room, role: str, private: bytes, wall, jitter=None, tests: bool = False):
        self.site = site
        self.target = room
        self.role = role
        self.key, self.public = rules.ask_keys(private)
        self.wall = wall
        self.tests = tests
        self.state = 'asking'
        self.last = self.reason = self.invitation = self.passcode = None
        self.ask = self.watch = None
        self.watch_since = None
        self.deadline = None
        floor = site.floor
        self.pace = rules.Pace((self.ASK_AGAIN,) * 3, rules.ROOM_BACKOFF, jitter, floor)
        self.look = rules.Pace(rules.LOOK_WATCH, rules.ROOM_BACKOFF, jitter, floor)
        self.fetch = rules.Pace((self.FALLBACK_EVERY, self.FALLBACK_EVERY, self.FALLBACK_EVERY), rules.ROOM_BACKOFF, jitter, floor)
        self.fetch_wanted = False

    def cancel(self) -> None:
        if self.state not in self.ENDS:
            self.state = 'cancelled'
        self.key = None

    def step(self, now: float) -> bool:
        try:
            return self._step(now)
        except Exception:
            _escaped(self, now)
            if self.state == 'asking' and self.pace.failures >= 2:     # an ask has no deadline yet: bounded here (F2)
                self._end('failed', last='refused')
            return True

    def _step(self, now: float) -> bool:
        if self.state in self.ENDS:
            return False
        if self.state == 'asking':
            return self._ask(now) if self.pace.due(now) else False
        if now >= self.deadline:
            return self._end('expired')
        if self.fetch_wanted and self.fetch.due(now):
            return self._fetch(now)
        if self.look.due(now):
            return self._look(now)
        return False

    def _end(self, state, **values) -> bool:
        self.state = state
        for name, value in values.items():
            setattr(self, name, value)
        self.key = None                         # the private half is forgotten when the ask ends
        return False

    def _ask(self, now) -> bool:
        self.pace.start()
        try:
            answer = rules.parse_ask_answer(self.site.api('POST', f'netplay/rooms/{self.target.room}/asks',
                                                          rules.ask_body(role=self.role, pubkey=self.public)))
            if answer is None:
                raise SiteRefused(200, 'bad_answer')
        except (SiteDown, SiteRefused) as error:
            meaning = failure(error)
            if meaning == 'already_asked':          # a retry after an answer that was lost: the ask lives on the site, but
                self._end('failed', last='busy')    # this converter never learnt its id; the player asks again later (S3)
                return True
            if meaning in ('network', 'busy') and self.pace.failures < 2:
                self.pace.failed(now, getattr(error, 'retry_after', None))
                return True
            self._end('failed', last=meaning)
            return True
        self.pace.ok(now)
        self.ask, self.watch = answer['ask'], answer['watch']
        left = min(self.MAX_WATCH, max(10, answer['expires'] - self.wall()))
        self.deadline = now + left
        self.look.ok(now, answer['look'])
        self.state = 'waiting'
        return True

    def _look(self, now) -> bool:
        self.look.start()
        try:
            status, data, modified, _date = self.site.static(WATCH_PATH.format(self.watch), self.watch_since, rules.FILE_LIMIT)
        except SiteDown:
            self.look.failed(now)
            self.fetch_wanted = True            # the file can't be read: the GET, at most once per FALLBACK_EVERY
            return True
        if status == 404:
            self.look.ok(now)
            return self._end('expired') or True
        if status == 304:
            self.look.ok(now)
            return True
        state = rules.parse_watch(data) if status == 200 else None
        if state is None:
            self.look.failed(now)
            self.fetch_wanted = True
            return True
        self.watch_since = modified
        self.look.ok(now)
        if state == 'answered':
            # one GET, when the fetch's own pace allows it: the first one at once, the next one FALLBACK_EVERY later, and
            # never through a back-off or a Retry-After (review B1: a watch file that said « answered » at every read
            # made a GET at every read)
            self.fetch_wanted = True
        return True

    def _fetch(self, now) -> bool:
        self.fetch.start()
        try:
            answer = rules.parse_ask_state(self.site.api('GET', f'netplay/asks/{self.ask}'))
            if answer is None:
                raise SiteRefused(200, 'bad_answer')
        except (SiteDown, SiteRefused) as error:
            meaning = failure(error)
            self.fetch.failed(now, getattr(error, 'retry_after', None))
            if meaning == 'ask_gone':
                return self._end('expired') or True
            if meaning in ('sign_in', 'outdated', 'closed', 'paused'):
                return self._end('failed', last=meaning) or True
            return True
        self.fetch.ok(now)
        state = answer['state']
        if state == 'waiting':
            self.fetch_wanted = False
            return True
        if state == 'refused':
            return self._end('refused', reason=answer['reason']) or True
        if state == 'expired':
            return self._end('expired') or True
        payload = rules.open_key(self.target.room, self.ask, self.key, self.public, answer['sealed'])
        if payload is None:
            return self._end('failed', last='unreadable') or True
        from .internet_key import online_from_payload
        from .invitation import InvitationError
        try:
            invitation, passcode = online_from_payload(payload, self.tests)
        except InvitationError:
            return self._end('failed', last='unreadable') or True
        return self._end('accepted', invitation=invitation, passcode=passcode) or True
