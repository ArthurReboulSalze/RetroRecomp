"""Reaching the service over a line that loses packets (2 December 2026: the site's IPv4 address lost up to half of them, and
one lost handshake held the podium and the account for 20 seconds, then failed).

`exchange` opens a request and reads its answer, on a new socket at each try, at most TRIES times:

- the connection has CONNECT seconds at each try, for all the host's addresses together: they start STAGGER apart, one
  family after the other, the first that answers wins and the others are closed (one thread, `select`, no loop that
  spins). The next try starts with the next address, so with the other family;
- a GET is tried again whatever the line lost (the connection, the TLS handshake, which has CONNECT seconds too, or the
  answer). Every other method is tried again only when no connection was made: nothing has left this PC then, so nothing
  can be done twice on the service;
- no new try starts once the caller's `timeout` has passed, and nothing is tried again for what another try would not
  change: a name that cannot be resolved, no network, a refused connection, a certificate, an HTTP answer of any status.

The proxy of the system's settings (or of the *_PROXY variables) is read at each request (`LiveProxyHandler`, 3 December 2026):
urllib reads it once, when an opener is made, so a VPN or a proxy program started after the window was not followed until the
window was opened again. Windows' automatic proxy (a setup script, WPAD) is not followed.

`timeout` stays what it was for reading: the longest silence of the line. `retry=False` is one plain try, as before (the
uploads of paths and the base's files: online.py). Interface module: no game reads it.
"""
from __future__ import annotations

import errno
import http.client
import os
import selectors
import socket
import ssl
import time
import urllib.error
import urllib.request

IPV4 = socket.AF_INET   # `exchange(family=IPV4)`: IPv4 addresses only (the online list's Public rooms)
TRIES = 3
CONNECT = 4.0           # seconds for one try's connection, all addresses together (and, for a GET, for its TLS handshake)
STAGGER = 0.3           # between the starts of two addresses of one try
PAUSE = 0.2             # before a new try
_STARTED = {0, errno.EINPROGRESS, errno.EWOULDBLOCK, getattr(errno, 'WSAEWOULDBLOCK', errno.EWOULDBLOCK)}


def in_turn(addresses: list, first: int = 0) -> list:
    """The addresses of getaddrinfo, one family after the other from the system's first choice, started from the `first`
    one: a later try begins with another address."""
    families = {}
    for address in addresses:
        families.setdefault(address[0], []).append(address)
    queues, mixed = list(families.values()), []
    while any(queues):
        mixed += [queue.pop(0) for queue in queues if queue]
    start = first % len(mixed) if mixed else 0
    return mixed[start:] + mixed[:start]


def dial(host: str, port: int, limit: float, first: int = 0, family: int = 0) -> socket.socket:
    """A connected socket to `host`, within `limit` seconds for all its addresses (of `family` only, when one is given).
    TimeoutError when none answered, the last refusal when all of them refused."""
    waiting_addresses = in_turn(socket.getaddrinfo(host, port, family, socket.SOCK_STREAM), first)
    start = time.monotonic()
    deadline, next_start, refusal = start + limit, start, None
    poll = selectors.DefaultSelector()
    try:
        while True:
            now = time.monotonic()
            if now >= deadline or not (waiting_addresses or poll.get_map()):
                break
            if waiting_addresses and (now >= next_start or not poll.get_map()):
                family, kind, protocol, _, address = waiting_addresses.pop(0)
                next_start = now + STAGGER
                try:
                    link = socket.socket(family, kind, protocol)
                except OSError as error:            # a family this PC does not have
                    refusal = error
                    continue
                link.setblocking(False)
                code = link.connect_ex(address)
                if code in _STARTED:
                    poll.register(link, selectors.EVENT_WRITE)
                else:
                    link.close()
                    refusal = OSError(code, os.strerror(code))
                continue
            for key, _ in poll.select(min(deadline, next_start if waiting_addresses else deadline) - now):
                link = key.fileobj
                poll.unregister(link)
                code = link.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
                if code == 0:
                    return link
                link.close()
                refusal, next_start = OSError(code, os.strerror(code)), 0.0      # the next address need not wait
        if poll.get_map() or refusal is None:
            raise TimeoutError('no address answered')
        raise refusal
    finally:
        for key in list(poll.get_map().values()):
            key.fileobj.close()
        poll.close()


class Line:
    """One try's connection: how long it may take, which address starts, and whether it was made."""

    def __init__(self, first: int, limit: float, quick_handshake: bool, family: int = 0):
        self.first, self.limit, self.quick_handshake, self.family = first, limit, quick_handshake, family
        self.connected = False

    def create_connection(self, address, timeout, source_address=None):
        link = dial(*address[:2], self.limit, self.first, *((self.family,) if self.family else ()))
        self.connected = True
        link.settimeout(CONNECT if self.quick_handshake else timeout)     # what follows here is the TLS handshake
        return link


def _connection(kind, line):
    """`kind` (http.client's connection class) connecting through `line`."""
    class Connection(kind):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._create_connection = line.create_connection

        def connect(self):
            super().connect()
            self.sock.settimeout(self.timeout)
    return Connection


class LineHTTPHandler(urllib.request.HTTPHandler):
    def http_open(self, req):
        line = getattr(req, 'line', None)
        return super().http_open(req) if line is None else self.do_open(_connection(http.client.HTTPConnection, line), req)


class LineHTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        line = getattr(req, 'line', None)
        return (super().https_open(req) if line is None else
                self.do_open(_connection(http.client.HTTPSConnection, line), req, context=self._context))


class LiveProxyHandler(urllib.request.ProxyHandler):
    """urllib's own handler, asking what the proxy is now. In an opener's list it takes the place of the default one."""

    def __init__(self):
        super().__init__({})

    def _through(self, req, kind):
        proxy = urllib.request.getproxies().get(kind)
        return self.proxy_open(req, proxy, kind) if proxy else None

    def http_open(self, req):
        return self._through(req, 'http')

    def https_open(self, req):
        return self._through(req, 'https')


def follow_the_systems_proxy() -> None:
    """The same for `urllib.request.urlopen` (the updater, box art), whose opener is made once per process too. Call it after
    tls_roots.ensure, which says where the certificates are."""
    if not getattr(follow_the_systems_proxy, 'done', False):
        follow_the_systems_proxy.done = True
        urllib.request.install_opener(urllib.request.build_opener(LiveProxyHandler))


def lost(error: BaseException) -> bool:
    """Is this the line losing something (a silence, a cut), which another try can get through?"""
    while isinstance(error, urllib.error.URLError) and isinstance(error.reason, BaseException):
        error = error.reason
    if isinstance(error, ssl.SSLError):
        return not isinstance(error, ssl.SSLCertVerificationError)
    return isinstance(error, (TimeoutError, ConnectionResetError, ConnectionAbortedError, BrokenPipeError,
                              http.client.IncompleteRead))


def exchange(opener, make, timeout: float, read, *, retry: bool = True, family=None):
    """`read(response)` of the answer to the request `make()` builds (a new one at each try); an HTTP error's response is
    read too (it carries `code`). What the last try raised when none went through (OSError or IncompleteRead). `family`
    (socket.AF_INET): that family's addresses only, with or without retries."""
    started = time.monotonic()
    for number in range(1, TRIES + 1):
        request = make()
        repeatable, line = request.get_method() == 'GET', None
        if retry:
            left = timeout - (time.monotonic() - started)
            # The last try gives a slow line the caller's own time for the TLS handshake.
            line = request.line = Line(number - 1, min(CONNECT, max(1.0, left)), repeatable and number < TRIES, family or 0)
        elif family:
            request.line = Line(0, timeout, False, family)      # one plain try, on that family
        try:
            try:
                response = opener.open(request, timeout=timeout)
            except urllib.error.HTTPError as error:
                response = error
            with response:
                return read(response)
        except (OSError, http.client.IncompleteRead) as error:
            if (line is None or number == TRIES or not lost(error) or (line.connected and not repeatable)
                    or time.monotonic() - started + PAUSE >= timeout):
                raise
        time.sleep(PAUSE)
