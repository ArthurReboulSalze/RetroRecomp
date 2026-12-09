"""How the converter talks to the Retro-Recomp service (online.py's plumbing).

The service's address (`service_url`, `RETRO_RECOMP_SERVICE`) and its site pages (`site_page`), the opener that never
follows a redirect with the token, one API request (`_call`: gzip both ways, bounded answers, service_link's retries),
a picture of the site, the service's status and announcement, the oldest converter it accepts, and the two file
writers the other parts share. Interface module: no game reads it."""

from __future__ import annotations

import gzip
import http.client
import io
import json
import os
import re
import tempfile
import urllib.error
import urllib.request

from . import __version__, path_profiles, service_link, tls_roots


tls_roots.ensure()      # Linux: find the distribution's CA bundle before the first HTTPS request
service_link.follow_the_systems_proxy()

# RETRO_RECOMP_SERVICE=<base URL> points a test converter at another server
# (an empty value turns the service off).
DEFAULT_SERVICE = 'https://retro-recomp.com'
API_PATH = '/api/v1/'
ANSWER_LIMIT = 1024 * 1024
UPLOAD_LIMIT = 8 * 1024 * 1024
GZIP_BODY = 1024 * 1024
# A game is named 'system:identity'. A cartridge console's identity is its ROM's
# hash; a Neo Geo game's is key(prepared cartridge, BIOS) (neogeo_knowledge.key).
_ROM_KEY = path_profiles.game_key()


class ServiceConnectionError(Exception):
    """The service could not be reached through the current network."""


class ServiceError(Exception):
    """The service answered with an error; `reason` is its stable code and
    `detail` the short text some errors carry (the minimum converter version
    of a 426 `converter_outdated`). `retry_after` is the answer's own
    `Retry-After` header as it came (at most 16 characters, or None): the
    caller reads it by its own rules (online_list.retry_after)."""

    def __init__(self, status: int, reason: str, detail: str = '', retry_after: str | None = None):
        super().__init__(reason)
        self.status = status
        self.reason = reason
        self.detail = detail
        self.retry_after = retry_after


def _local_host(host: str) -> bool:
    """A test service on this computer or the home network may skip TLS."""
    import ipaddress
    host = (host or '').strip('[]').lower()
    if host == 'localhost' or host.endswith(('.localhost', '.test', '.local', '.lan')):
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return address.is_loopback or address.is_private or address.is_link_local


SITE_LANGUAGES = ('fr', 'de', 'es', 'it', 'ja', 'ru', 'zh')     # the site's own folders; English is its root


def site_page(page: str, language: str) -> str:
    """A page of the site in `language`, by the site's rule: English at the root (/faq), each other language in its folder
    (/fr/faq); '' without a service."""
    base = service_url()
    if not base:
        return ''
    prefix = f'/{language}' if language in SITE_LANGUAGES else ''
    return base + prefix + '/' + page.lstrip('/')


def service_url() -> str:
    """The service's base URL: https, or plain http only for a local test host."""
    from urllib.parse import urlsplit
    value = os.environ.get('RETRO_RECOMP_SERVICE', DEFAULT_SERVICE).strip().rstrip('/')
    try:
        parts = urlsplit(value)
    except ValueError:
        return ''
    if parts.scheme == 'https' and parts.hostname:
        return value
    if parts.scheme == 'http' and parts.hostname and _local_host(parts.hostname):
        return value
    return ''


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """The token never follows a redirect, to the same host or another one."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect, service_link.LiveProxyHandler, service_link.LineHTTPHandler, service_link.LineHTTPSHandler)


def sending_available() -> bool:
    return bool(service_url())


def _owner_only(path: str) -> None:
    """On Windows the token file would inherit the folder's permissions:
    keep it to the current user (best effort; the token stays revocable)."""
    if os.name != 'nt':
        return
    import subprocess
    user = os.environ.get('USERNAME')
    if not user:
        return
    try:
        subprocess.run(['icacls', path, '/inheritance:r', '/grant:r', f'{user}:F'], check=False, timeout=10,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except (OSError, subprocess.SubprocessError):
        pass


DOWNLOAD_PIECE = 256 * 1024     # a followed download (`arrived`) is read this much at a time


def _call(method: str, route: str, *, payload: dict | None = None, body: bytes | None = None,
          token: str | None = None, timeout: int = 20, limit: int = ANSWER_LIMIT,
          compressed: bool = False, pack: bool | int = False, download: bool = False,
          arrived=None, retry: bool = True, family=None) -> tuple[int, dict]:
    """One API request. `compressed` asks for a gzipped answer; `limit`
    bounds the answer read and, once decompressed, the JSON parsed. With
    `pack`, a JSON body above GZIP_BODY (or above the size `pack` gives)
    leaves gzipped. With `download`, a successful answer is a file kept as it was
    served ({'bytes': ...}, at most `limit` of them); errors are still JSON.
    `arrived(bytes so far)` follows such a file as it comes. A line that loses
    packets is tried again by service_link's rules (a GET whatever was lost, the
    others only when no connection was made); `retry=False` is one plain try.
    `family` (socket.AF_INET) connects over that family only (the online list's
    Public rooms: the site lists the IPv4 address a call comes from)."""
    base = service_url()
    if not base:
        raise ServiceError(0, 'unavailable')
    headers = {'User-Agent': f'RetroRecomp/{__version__}', 'Accept': 'application/json'}
    if compressed:
        headers['Accept-Encoding'] = 'gzip'
    if payload is not None:
        body = json.dumps(payload, separators=(',', ':')).encode('utf-8')
        headers['Content-Type'] = 'application/json'
        if pack and len(body) > (GZIP_BODY if pack is True else pack):
            body = gzip.compress(body, mtime=0)
            headers['Content-Encoding'] = 'gzip'
    elif body is not None:
        headers['Content-Type'] = 'application/gzip'
    if token:
        headers['Authorization'] = f'Bearer {token}'

    def read(response):
        status = response.status if hasattr(response, 'status') else response.code
        if arrived is None or status >= 400:
            raw = response.read(limit + 1)
        else:
            pieces, size = [], 0
            while size <= limit and (piece := response.read(min(DOWNLOAD_PIECE, limit + 1 - size))):
                pieces.append(piece)
                size += len(piece)
                arrived(size)
            raw = b''.join(pieces)
            length = str(response.headers.get('Content-Length') or '').strip()
            if length.isdigit() and size < min(int(length), limit):
                raise http.client.IncompleteRead(b'', int(length) - size)      # reading by pieces, a cut line looks like an end
        got = response.headers or {}
        wait = got.get('Retry-After') if status >= 400 else None
        return (status, raw, str(got.get('Content-Encoding') or '').strip().lower(),
                wait[:16] if isinstance(wait, str) else None)
    try:
        status, raw, encoding, wait = service_link.exchange(
            _OPENER, lambda: urllib.request.Request(base + API_PATH + route, data=body, method=method, headers=headers),
            timeout, read, retry=retry, family=family)
    except (OSError, http.client.IncompleteRead) as error:
        tls_roots.note_failure(error)
        raise ServiceConnectionError() from error
    if download and status < 400:
        if len(raw) > limit:
            raise ServiceError(status, 'bad_answer')
        return status, {'bytes': raw}
    if encoding == 'gzip' and len(raw) <= limit:
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
                raw = stream.read(limit + 1)
        except (OSError, EOFError):
            raw = b''
    try:
        answer = json.loads(raw) if len(raw) <= limit else None
    except ValueError:
        answer = None
    if not isinstance(answer, dict):
        raise ServiceError(status, 'bad_answer', retry_after=wait)
    if status >= 400:
        reason, detail = answer.get('error'), answer.get('detail')
        raise ServiceError(status, reason if isinstance(reason, str) else 'error',
                           detail[:200] if isinstance(detail, str) else '', wait)
    return status, answer


def _picture(url: str, headers: dict, timeout: float, limit: int, types) -> bytes | None:
    """A picture of the site (a GET, service_link's rules): its bytes, at most `limit`; None for another type, a size out
    of bounds or an HTTP error. OSError, IncompleteRead or ValueError when it could not be fetched."""
    def read(response):
        if isinstance(response, urllib.error.HTTPError) or response.headers.get_content_type() not in types:
            return None
        return response.read(limit + 1)
    raw = service_link.exchange(_OPENER, lambda: urllib.request.Request(url, headers=headers), timeout, read)
    return raw if raw is not None and 0 < len(raw) <= limit else None


def status() -> dict:
    return _call('GET', 'status')[1]


# The site's message to every player (announcement.py reads it): one short text, read in at most this many bytes.
ANNOUNCEMENT_BYTES = 32 * 1024


def announcement(timeout: float = 5) -> dict | None:
    """The answer of `GET announcement` when the site answers 200, else None. A plain request like `status`:
    no query, no token, nothing about the player. Raises like `_call` (offline, no service, an invalid answer)."""
    code, answer = _call('GET', 'announcement', timeout=timeout, limit=ANNOUNCEMENT_BYTES)
    return answer if code == 200 else None


_VERSION = re.compile(r'\d{1,4}\.\d{1,4}\.\d{1,4}')


def minimum_converter(error: ServiceError | None = None, ask: bool = True) -> str:
    """The oldest Retro-Recomp version the service accepts uploads from, as
    `x.y.z`, or '' when unknown: the `detail` of a 426 `converter_outdated`,
    else (with `ask`) `min_converter` of `GET status`: one short request,
    never an error."""
    detail = (getattr(error, 'detail', '') or '').strip()
    if _VERSION.fullmatch(detail):
        return detail
    if not ask:
        return ''
    try:
        value = _call('GET', 'status', timeout=5)[1].get('min_converter')
    except (ServiceError, ServiceConnectionError):
        return ''
    return value if isinstance(value, str) and _VERSION.fullmatch(value) else ''


def _write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name + '.', suffix='.tmp', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as file:
            file.write(data)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
