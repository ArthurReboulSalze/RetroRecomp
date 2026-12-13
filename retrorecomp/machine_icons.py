"""The machine's own icon, for a game that has no cover (or for every game, when the player asks): docs/BOXART.md.

The icons are Arthur's public set (github.com/ArthurReboulSalze/retro-machines-icons, MIT). One PNG a machine is
fetched from the pinned commit, checked against its pinned SHA-256 (both in machine_icon_pins) and kept in the cover
cache; a file that does not match is never used. Nothing here fails or holds up a conversion: offline, in a test run,
or past the short wait, the answer is None and the caller falls back to Retro-Recomp's cartridge.
"""
from __future__ import annotations

import hashlib
import threading
import urllib.parse

from . import cover_sources
from .machine_icon_pins import COMMIT, ICONS
from .paths import data_directory, load_preferences, running_tests

BASE_URL = f'https://raw.githubusercontent.com/ArthurReboulSalze/retro-machines-icons/{COMMIT}/png/'
MAX_BYTES = 1024 * 1024         # the largest of the set is 350 KB
WAIT_SECONDS = 5.0              # the most a conversion waits, once a machine: later games read the cache
# The player's choice « the machine's icon for every game » (datas/preferences, the window's Options). It is read here
# and is no part of a game's request: changing it asks for no reconversion.
PREFERENCE = 'machine_icon_always'

_refused: set[str] = set()      # a file the server answered with another content: not asked again by this process


def forced() -> bool:
    """True when the player asked for the machine's icon on every game."""
    return load_preferences().get(PREFERENCE) is True


def cache_file(system_id: str):
    return data_directory() / 'BoxArt' / 'MachineIcons' / ICONS[system_id][0]


def _cached(system_id: str) -> bytes | None:
    try:
        with cache_file(system_id).open('rb') as stream:
            data = stream.read(MAX_BYTES + 1)
    except OSError:
        return None
    return data if hashlib.sha256(data).hexdigest() == ICONS[system_id][1] else None


def _network_allowed() -> bool:
    return not running_tests()      # a test reaches the network only by replacing this


def _download(url: str) -> bytes:
    return cover_sources.request(url, MAX_BYTES)


def _fetch(system_id: str) -> None:
    name, digest = ICONS[system_id]
    try:
        data = _download(BASE_URL + urllib.parse.quote(name))
        if hashlib.sha256(data).hexdigest() != digest:
            _refused.add(system_id)
            return
        from .artwork import _atomic
        _atomic(cache_file(system_id), data)
    except (OSError, ValueError):
        pass        # offline, host down, a full disk: the fallback icon is used, and a later conversion asks again


def icon(system_id: str, online: bool = True) -> bytes | None:
    """The PNG of this machine's icon, from the cache or else fetched (when `online`); None when it cannot be had."""
    if system_id not in ICONS:
        return None
    data = _cached(system_id)
    if data is not None or not online or system_id in _refused or not _network_allowed():
        return data
    worker = threading.Thread(target=_fetch, args=(system_id,), daemon=True)
    worker.start()
    worker.join(WAIT_SECONDS)
    return _cached(system_id)
