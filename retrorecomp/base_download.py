"""The download of a complete path base (about 260 MB, from GitHub's release files) over a line that cuts (3 December 2026: a
player's update failed at one lost connection, and the window said our own server could not be reached).

`fetch` goes on where the line stopped: each new try asks for the rest (HTTP Range), with the file's ETag so that a file that
changed meanwhile comes whole again. A host that answers without Range starts the file again. The bytes are never trusted: the
size and the SHA-256 of the manifest decide, and a file put together from several tries that is not the one announced is
downloaded once more from its beginning before it is refused.

- A try that brought PROGRESS bytes or more does not count as a failure; FAILURES failures in a row end the download, with a pause
  before each new try. `arrived` is called at least every TICK seconds of a pause and at each piece received: what it raises
  (the window closing) stops the download at once, but for a line that is silent, which waits SILENCE seconds at most.
- What the line or the host loses is `HostError`: which host, how many bytes are here. The bytes stay in the file given, so a
  later `fetch` of the same file goes on from them.
- A refusal (a wrong address, a missing file) is the caller's `refused(status)`; a problem of the disk is an OSError as it comes.

Interface module: no game reads it."""
from __future__ import annotations

import hashlib
import http.client
import os
from pathlib import Path
import re
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from . import service_link, tls_roots

FAILURES = 5                    # in a row, without PROGRESS
PROGRESS = 256 * 1024
PAUSES = (0.5, 1.0, 2.0, 4.0, 8.0)
TICK = 0.2
CONNECT = 10.0                  # seconds for a connection, all the host's addresses together
SILENCE = 10.0                  # the longest silence of the line
PIECE = 64 * 1024
_RANGE = re.compile(r'bytes (\d+)-(\d+)/(\d+)')
_PASSING = frozenset((408, 425, 429, 500, 502, 503, 504))      # the host's own trouble: another try may get through


class HostError(OSError):
    """The host of the file cannot be reached, or cut the download: `host` (the one that failed), `received` and `total` bytes."""
    reason = 'host'

    def __init__(self, host: str, received: int, total: int):
        super().__init__(f'{host}: {received} of {total} bytes received')
        self.host, self.received, self.total = host, received, total


class _Lost(Exception):
    """The line lost something; `final`: what another try would not change (a name, a certificate, a refused connection)."""

    def __init__(self, final: bool = False):
        super().__init__()
        self.final = final


class _Redirect(urllib.request.HTTPRedirectHandler):
    """Follows a redirect `allowed` accepts, through the same kind of connection, and remembers the host asked last."""

    def __init__(self, allowed):
        self.allowed, self.host = allowed, ''

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not self.allowed(newurl):
            fp.close()
            raise urllib.error.HTTPError(req.full_url, code, 'redirect refused', headers, fp)
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None:
            self.host = urlsplit(newurl).hostname or ''
            new.line = service_link.Line(req.line.first, CONNECT, False)
        return new


class _Part:
    """The bytes received so far: in the file, and in the running hash."""

    def __init__(self, out, total: int):
        self.out, self.total, self.tag = out, total, ''
        size = os.fstat(out.fileno()).st_size
        if size > total:
            self.restart()
            return
        self.hash, self.done = hashlib.sha256(), 0
        while piece := out.read(1 << 20):
            self.hash.update(piece)
            self.done += len(piece)

    def restart(self) -> None:
        self.out.seek(0)
        self.out.truncate()
        self.hash, self.done, self.tag = hashlib.sha256(), 0, ''

    def add(self, piece: bytes) -> None:
        self.out.write(piece)
        self.hash.update(piece)
        self.done += len(piece)


def _one_try(opener, url: str, part: _Part, agent: str, first: int, arrived, refused) -> bool:
    """Receive what is missing, or raise _Lost. False when the host's file has not the size announced."""
    headers = {'User-Agent': agent, 'Accept-Encoding': 'identity'}
    if part.done:
        headers['Range'] = f'bytes={part.done}-'
        if part.tag:
            headers['If-Range'] = part.tag
    request = urllib.request.Request(url, headers=headers)
    request.line = service_link.Line(first, CONNECT, False)
    try:
        response = opener.open(request, timeout=SILENCE)
    except urllib.error.HTTPError as error:
        error.close()
        if error.code == 416:                       # the rest asked for does not exist there: the file is another
            part.restart()
            raise _Lost from error
        if error.code in _PASSING:
            raise _Lost from error
        raise refused(error.code) from error
    except (OSError, http.client.HTTPException) as error:
        tls_roots.note_failure(error)
        raise _Lost(final=not (service_link.lost(error) or isinstance(error, http.client.HTTPException))) from error
    with response:
        if response.status == 206:
            found = _RANGE.fullmatch((response.headers.get('Content-Range') or '').strip())
            if not found or int(found.group(1)) != part.done or int(found.group(3)) != part.total:
                part.restart()
                raise _Lost
        else:                                       # the whole file: the first try, no Range there, or it changed
            if part.done:
                part.restart()
            length = response.headers.get('Content-Length')
            if length is not None and length.strip() != str(part.total):
                return False
        tag = (response.headers.get('ETag') or '').strip()
        part.tag = tag if tag.startswith('"') else ''
        while part.done < part.total:
            try:
                piece = response.read1(min(PIECE, part.total - part.done))
            except (OSError, http.client.HTTPException) as error:
                raise _Lost from error
            if not piece:
                raise _Lost
            part.add(piece)
            arrived(part.done)
        # One byte more than announced (a host that gives no length) is another file too.
        try:
            return response.headers.get('Content-Length') is not None or not response.read1(1)
        except (OSError, http.client.HTTPException):
            return True


def _pause(seconds: float, arrived, done: int) -> None:
    end = time.monotonic() + seconds
    while (left := end - time.monotonic()) > 0:
        arrived(done)
        time.sleep(min(TICK, left))


def fetch(url: str, path: Path, total: int, sha256: str, *, agent: str, allowed, refused, arrived=None) -> int:
    """Bring `path` (which may hold the beginning already) to the `total` bytes of `url` whose SHA-256 is `sha256`; the bytes
    received by this call. `allowed(url)` says whether a redirect may be followed, `refused(status)` gives the exception of a
    refusal (status 0: the file there is not the one announced). HostError when the line or the host fails."""
    arrived = arrived if arrived is not None else lambda done: None
    redirect = _Redirect(allowed)
    opener = urllib.request.build_opener(redirect, service_link.LiveProxyHandler, service_link.LineHTTPHandler, service_link.LineHTTPSHandler)
    with open(path, 'r+b' if path.exists() else 'w+b') as out:
        part = _Part(out, total)
        received, failures, tries, resumed, again = 0, 0, 0, part.done > 0, False
        arrived(part.done)
        while True:
            before, redirect.host = part.done, urlsplit(url).hostname or ''
            try:
                whole = part.done == total or _one_try(opener, url, part, agent, tries, arrived, refused)
            except _Lost as error:
                gained = part.done - before
                received += max(0, gained)
                failures = 1 if gained >= PROGRESS else failures + 1
                tries += 1
                resumed = True
                if error.final or failures > FAILURES:
                    raise HostError(redirect.host, part.done, total) from error
                _pause(PAUSES[min(failures, len(PAUSES)) - 1], arrived, part.done)
                continue
            received += max(0, part.done - before)
            if whole and part.done == total and part.hash.hexdigest() == sha256:
                return received
            part.restart()
            if again or not resumed:
                raise refused(0)
            again, resumed = True, False            # pieces of several tries: once more, from the beginning
