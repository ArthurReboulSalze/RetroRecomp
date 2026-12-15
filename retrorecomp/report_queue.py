"""Problem reports the service could not take, kept on this PC and sent later (3 December 2026: a report that met an
unreachable server was lost with the player's message).

What is kept is the body `online.build_report` made: already scrubbed, already shown to the player, who asked for it to be
sent. One JSON file each in `datas/reports-to-send`, oldest first, at most KEEP_FILES of them for KEEP_DAYS days. Nothing is
kept without a first try, nothing leaves without a signed-in account, and signing out removes what waits (it
would leave under the next account).

A report can reach the service twice: when the service took it and only its answer was lost, this PC cannot know. The
maintainer sees two equal reports; nothing else happens.
"""
from __future__ import annotations

import json
import secrets
import threading
import time
from pathlib import Path

from . import online
from .paths import data_directory

FOLDER = 'reports-to-send'
KEEP_FILES = 200            # a grouped send past the service's daily limit (30) leaves over the next days
KEEP_DAYS = 30
_SENDING = threading.Lock()     # two workers of one converter never read the same files at once


def folder() -> Path:
    return data_directory() / FOLDER


def worth_keeping(error) -> bool:
    """Whether the same report may pass later: no connection, a server in trouble, too many at once. A refusal of the
    report itself (too large, invalid) or of the account is final here."""
    return isinstance(error, online.ServiceConnectionError) \
        or isinstance(error, online.ServiceError) and (error.status >= 500 or error.status == 429)


def waiting(now: float | None = None) -> list[Path]:
    """The kept reports, oldest first; those past KEEP_DAYS are removed."""
    now = time.time() if now is None else now
    kept = []
    try:
        names = sorted(folder().glob('*.json'))
    except OSError:
        return []
    for path in names:
        stamp = path.name.partition('-')[0]
        if not stamp.isdigit() or now - int(stamp) > KEEP_DAYS * 86400:
            _forget(path)
        else:
            kept.append(path)
    return kept


def keep(body: dict, now: float | None = None) -> bool:
    """Keep a report for later; False when there is no room for it or it cannot be written (the caller then says it was
    not sent, as before)."""
    now = time.time() if now is None else now
    if len(waiting(now)) >= KEEP_FILES:
        return False
    path = folder() / f'{int(now):012d}-{secrets.token_hex(4)}.json'
    try:
        online._write_bytes(path, json.dumps(body, ensure_ascii=False).encode('utf-8'))
    except OSError:
        return False
    return True


def send_waiting(now: float | None = None) -> dict:
    """Send the kept reports, oldest first: {'sent' (their ids at the service), 'refused' (how many the service will never
    take: removed), 'left' (still here)}. It stops at the first one that cannot pass now. Never raises."""
    result = {'sent': [], 'refused': 0, 'left': 0}
    if not _SENDING.acquire(blocking=False):
        return result
    try:
        return _send(result, now)
    finally:
        _SENDING.release()


def clear() -> None:
    for path in waiting():
        _forget(path)


def _send(result: dict, now: float | None) -> dict:
    paths = waiting(now)
    for number, path in enumerate(paths):
        if not online.account():
            break
        try:
            body = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            body = None
        if not isinstance(body, dict) or body.get('kind') not in online.REPORT_KINDS:
            _forget(path)
            continue
        try:
            result['sent'].append(online.post_report(body))
        except (online.ServiceConnectionError, online.ServiceError) as error:
            if worth_keeping(error) or error_is_of_the_account(error):
                break
            result['refused'] += 1
        _forget(path)
    result['left'] = len(waiting(now))
    return result


def error_is_of_the_account(error) -> bool:
    """401 or 403: the report is fine, the sign-in is not."""
    return isinstance(error, online.ServiceError) and error.status in (401, 403)


def _forget(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass
