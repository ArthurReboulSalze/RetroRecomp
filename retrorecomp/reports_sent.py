"""Which games of the queue were already reported to the maintainer (Arthur, 15 December 2026): the thin « R » column, and what a
grouped send leaves out.

Two sources, both about the signed-in account: what this PC sent (`note`, by the game's identity and with the converter's version),
and the account's own reports as the site lists them (`merge`, by machine and title: the site gives no identity there). Kept in
datas/online/reports-sent.json, removed at a sign-out with what waits to leave (report_queue.clear). Interface module: no game reads it."""
from __future__ import annotations

import json
import re
import threading

from . import __version__, data_places
from .online_link import _write_bytes
from .paths import data_directory

NAME = 'reports-sent.json'
SENT, OLD = 'sent', 'old'       # reported with this version or still unanswered; reported before, worth another one if it fails again
_LOCK = threading.Lock()
# What the converter already says plainly it does not support: a report of it tells the maintainer nothing new.
_UNSUPPORTED = re.compile(r'\bnot supported\b|\bdoes not support\b|\bnever been dumped\b|\boutside the Sega\b', re.IGNORECASE)


def unsupported(message) -> bool:
    return bool(_UNSUPPORTED.search(str(message or '')))


def _path():
    return data_places.file(NAME, data_directory())


def _load() -> dict:
    try:
        data = json.loads(_path().read_text(encoding='utf-8'))
    except (OSError, ValueError):
        data = {}
    data = data if isinstance(data, dict) else {}
    return {part: data[part] if isinstance(data.get(part), dict) else {} for part in ('games', 'site')}


def _save(data: dict) -> None:
    try:
        _write_bytes(_path(), json.dumps(data, ensure_ascii=False, indent=1).encode('utf-8'))
    except OSError:
        pass            # the mark alone is lost; the report left


def _named(system, title) -> str:
    return f'{system}|{str(title or "").strip().casefold()}'


def note(system, identity, title) -> None:
    """A report of this game left, or waits on this PC to leave."""
    with _LOCK:
        data = _load()
        data['games'][f'{system}:{identity}' if identity else _named(system, title)] = __version__
        _save(data)


def merge(reports) -> None:
    """The account's reports, from the site (`GET reports`): a later answer replaces what was kept of them."""
    found = {}
    for report in reversed(list(reports)):          # the newest first there: it has the last word
        game = report.get('game') if isinstance(report, dict) else None
        if isinstance(game, dict) and game.get('system') and game.get('title'):
            found[_named(game['system'], game['title'])] = str(report.get('status') or 'open')
    with _LOCK:
        data = _load()
        if found != data['site']:
            data['site'] = found
            _save(data)


def clear() -> None:
    with _LOCK:
        try:
            data_places.remove(NAME, data_directory())
        except OSError:
            pass


class Marks:
    """The file read once, for every row of a queue."""
    def __init__(self):
        self.data = _load()

    def of(self, system, identity, title) -> str:
        """'' never reported, SENT, or OLD."""
        version = self.data['games'].get(f'{system}:{identity}') if identity else self.data['games'].get(_named(system, title))
        if version == __version__:
            return SENT
        status = self.data['site'].get(_named(system, title))
        return SENT if status == 'open' else OLD if status or version else ''
