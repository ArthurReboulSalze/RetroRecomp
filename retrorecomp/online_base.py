"""The paths the converter receives (online.py): other players' paths fetched for a batch's ROMs with an account
(`sync_shared`, each ROM's cursor kept), and the local base of paths: its manifest on the service, the full archive or
the small differences since the version kept, their download (resumed, checked by hash) and application, and what it
gives a batch (`sync_base`, `shared_paths`, `prepare_batch`). Interface module: no game reads it."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import time

from . import base_download, __version__, path_profiles
from .online_account import _save_account, account
from .online_link import (ServiceConnectionError, ServiceError, _ROM_KEY, _call, _local_host, _write_bytes,
                          sending_available, service_url)


# Shared-base fetches: at most FETCH_BATCH ROMs per call, answers gzipped by
# the server and bounded once decompressed (records stay small numbers). One
# answer carries at most FETCH_ROM_RECORDS stored records per ROM: a ROM that
# comes back full is asked again from its new cursor, FETCH_ROUNDS times at most.
FETCH_BATCH = 128
FETCH_LIMIT = 96 * 1024 * 1024
FETCH_ROM_RECORDS = 64
FETCH_ROUNDS = 10
CURSORS_NAME = 'shared-cursors.json'


# --- Shared-base sync: the paths other players found, before a batch -------

def _cursor_value(value) -> int:
    return value if type(value) is int and value >= 0 else 0


def _rom_keys(values, live: bool = False) -> list:
    """The valid game keys of `values`. `live` is for the per-account route (`POST knowledge/fetch`), which serves
    schema 1 records only: the machines that have none (CPS-1) are read from the base alone."""
    return sorted({key for key in values if isinstance(key, str) and _ROM_KEY.fullmatch(key)
                   and not (live and key.split(':', 1)[0] in path_profiles.SCHEMA3_ONLY)})


def fetch_knowledge(rom_keys, cursors: dict | None = None, progress=None, on_served=None) -> dict:
    """POST knowledge/fetch for `rom_keys` ('system:sha256'), FETCH_BATCH ROMs
    per call, each with the last cursor received for it (0 at first). Returns
    {'roms': {key: {'cursor', 'level', 'records', 'observations'}}} for the
    ROMs with something newer than their cursor. `progress(stage, done, total)`
    hears ('fetch', ROMs asked so far, ROMs) around each call of the first round
    (the later rounds, for ROMs whose answer was full, say 'fetch_more').
    The ROMs are asked in the order given (the batch's). With
    `on_served(part)` each call's answer ({key: value}, in the order asked)
    is handed over at once and not kept: the caller takes it in and frees it
    (sync_shared, on the per-game store; 1 December 2026: 1,300 SNES ROMs
    were held whole, about 1.5 GB). A true return means the imported banks are
    full: nothing more is asked, and 'unasked' lists the ROMs not asked yet,
    which keep their cursors for a later batch."""
    current = account()
    if not current:
        raise ServiceError(401, 'unauthorized')
    valid = set(_rom_keys(rom_keys, live=True))
    keys = [key for key in dict.fromkeys(rom_keys) if key in valid]
    cursors = {key: _cursor_value((cursors or {}).get(key)) for key in keys}
    served, asked, unasked = {}, keys, []
    for round_number in range(FETCH_ROUNDS):
        stage = 'fetch' if round_number == 0 else 'fetch_more'
        full = []
        for start in range(0, len(asked), FETCH_BATCH):
            chunk = asked[start:start + FETCH_BATCH]
            _told(progress, stage, start, len(asked))
            try:
                answer = _call('POST', 'knowledge/fetch', token=current['token'], timeout=120, limit=FETCH_LIMIT,
                               compressed=True, payload={'roms': {key: cursors[key] for key in chunk}})[1]
            except ServiceError as error:
                if error.status == 401:
                    _save_account(None)
                raise
            roms = answer.get('roms')
            if roms == []:
                roms = {}   # an empty JSON object may come back as an empty list
            if not isinstance(roms, dict):
                raise ServiceError(200, 'bad_answer')
            for key in set(chunk) & set(roms):
                value = roms[key]
                if not isinstance(value, dict):
                    continue
                if on_served is None:
                    served[key] = _served_together(served.get(key), value)
                cursor, records = value.get('cursor'), value.get('records')
                # A full answer for this ROM: newer records may wait behind it.
                if (type(cursor) is int and cursor > cursors[key] and isinstance(records, list)
                        and len(records) >= FETCH_ROM_RECORDS):
                    cursors[key] = cursor
                    full.append(key)
            stop = False
            if on_served is not None:
                part = {key: roms[key] for key in chunk if isinstance(roms.get(key), dict)}
                del answer, roms
                stop = bool(on_served(part))
            if stop:
                unasked = asked[start + len(chunk):] if round_number == 0 else []
                full = []             # the banks are full: no later call, no later round
                break
        _told(progress, stage, len(asked), len(asked))
        if not full:
            break
        asked = sorted(full)
    return {'roms': served, 'unasked': unasked}


class UpdateStopped(Exception):
    """Raised by a `progress` of the base's update to stop it there (the window closes, « Stop now »): nothing is
    applied; what came of a complete base is kept for the next update, any other file is removed. It passes through every function of the update."""


class UpdateCancelled(UpdateStopped):
    """The player's Cancel on the base's progress panel (16 December 2026): nothing is applied and nothing of it is kept, not
    even the beginning of a complete base; a batch whose preparation it stops goes on with the base already here."""


def _told(progress, stage: str, done: int, total: int) -> None:
    """Where a long step of a batch's preparation stands, for the window (gui_sharing.preparation_progress):
    `progress(stage, done, total)`, called on the worker's thread; None hears nothing."""
    if progress is not None:
        progress(stage, done, total)


def _served_together(earlier: dict | None, later: dict) -> dict:
    """One ROM's answers over several rounds: records and rows in order, the
    highest cursor, and the best level (each answer names its own best)."""
    from .scan_levels import LEVELS
    if earlier is None:
        return dict(later)
    rows = lambda value, name: value.get(name) if isinstance(value.get(name), list) else []
    cursors = [value.get('cursor') for value in (earlier, later) if type(value.get('cursor')) is int]
    levels = [value.get('level') for value in (earlier, later) if value.get('level') in LEVELS]
    return {'cursor': max(cursors) if cursors else None,
            'level': max(levels, key=LEVELS.index) if levels else None,
            'records': rows(earlier, 'records') + rows(later, 'records'),
            'observations': rows(earlier, 'observations') + rows(later, 'observations')}


def _cursors_path() -> Path:
    # In the imported banks' store (imported_store): removing it also restarts the sync. The former banks, and the
    # cursors beside them, move into it first (imported_store.ensure).
    from . import imported_store
    imported_store.ensure()
    return imported_store.cursors_path()


def _shared_state(current: dict) -> dict:
    """{key: {'cursor', 'level', 'records'}} kept for this account."""
    try:
        data = json.loads(_cursors_path().read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    if (not isinstance(data, dict) or data.get('service') != current['service']
            or data.get('email') != current.get('email') or not isinstance(data.get('roms'), dict)):
        return {}
    return {key: dict(value) for key, value in data['roms'].items()
            if isinstance(key, str) and _ROM_KEY.fullmatch(key) and isinstance(value, dict)}


def _save_shared_state(current: dict, state: dict) -> None:
    data = {'service': current['service'], 'email': current.get('email'), 'roms': dict(sorted(state.items()))}
    _write_bytes(_cursors_path(), (json.dumps(data, indent=1, sort_keys=True) + '\n').encode('utf-8'))


def sync_shared(rom_keys, progress=None) -> dict:
    """One fetch for these ROMs: what arrives joins the imported banks (as an
    imported file would), then each ROM's cursor moves on and the best scan
    level received with valid paths is kept. Counts for the log.
    Each call's answer is taken in as soon as it comes (fetch_knowledge
    `on_served`) and the cursors are saved after it: on the per-game store an
    import costs only its own games, so a batch holds one call's answer at a
    time, not the whole fetch (1 December 2026: 1,300 SNES ROMs, 1.5 GB). The
    ROMs are asked and taken in the batch's order: when the store is full the
    first games are the ones kept, and the others keep their cursors."""
    from .knowledge_exchange import add_dropped, import_fetched, new_dropped
    from .scan_levels import LEVELS
    current = account()
    if not current:
        raise ServiceError(401, 'unauthorized')
    rom_keys = list(rom_keys)
    keys = _rom_keys(rom_keys, live=True)
    summary = {'asked': len(keys), 'roms': 0, 'records': 0, 'observations': 0, 'new': 0, 'enriched': 0,
               'served': 0, 'deferred': 0}
    if not keys:
        return summary
    state = _shared_state(current)
    place = {key: number for number, key in reversed(list(enumerate(rom_keys)))}
    keys = sorted(keys, key=lambda key: place.get(key, len(place)))
    served, taken, deferred, dropped = set(), set(), set(), new_dropped()

    def take(part):
        outcome = import_fetched(dict(sorted(part.items(), key=lambda item: place.get(item[0], len(place)))))
        left = set(outcome.get('deferred', ()))
        served.update(part)
        deferred.update(left)
        for key, value in part.items():
            if key in left:
                continue          # the store is full: its cursor stays, the next batch asks for it again
            entry = state.setdefault(key, {})
            cursor = value.get('cursor')
            if type(cursor) is int and cursor > _cursor_value(entry.get('cursor')):
                entry['cursor'] = cursor
            accepted = outcome['accepted'].get(key) or {}
            if not (accepted.get('records') or accepted.get('observations')):
                continue
            entry['records'] = _cursor_value(entry.get('records')) + accepted.get('records', 0)
            level = value.get('level')
            if level in LEVELS and (entry.get('level') not in LEVELS
                                    or LEVELS.index(level) > LEVELS.index(entry['level'])):
                entry['level'] = level
            taken.add(key)
            summary['records'] += accepted.get('records', 0)
            summary['observations'] += accepted.get('observations', 0)
        summary['new'] += outcome.get('new', 0)
        summary['enriched'] += outcome.get('enriched', 0)
        add_dropped(dropped, outcome.get('dropped'))
        _save_shared_state(current, state)       # after each call: what was taken in keeps its cursor
        return bool(left)

    answer = fetch_knowledge(keys, {key: state.get(key, {}).get('cursor') for key in keys}, progress,
                             on_served=take)
    unasked = answer.get('unasked', [])
    # A game left out (the store is full: not asked, or not taken) keeps its cursor: the next batch asks for it again.
    summary.update(roms=len(taken), served=len(served) + len(unasked), deferred=len(deferred) + len(unasked),
                   dropped=dropped)   # `dropped`: what the imports left out (knowledge_exchange.DROPPED_KEYS)
    return summary


# --- The shared base: one base of paths, outside the executable -------------
#
# Since 1.5.4 the paths the converter knows live in one base kept beside the
# program (`knowledge_exchange`: the installer's copy, plus what updates add in
# datas/knowledge/base/). It is updated by small differences, only before a
# batch (at most once a day) or on a button (`update_base`); opening the program
# only looks at the service's manifest (`check_base`, a few hundred bytes).
#
# `GET base3` (public, no account) is the manifest: the version, the sources
# revoked since the build, the (source, game) pairs the service quarantined
# (treated like revoked sources, for that game only), the highest record id the
# base holds, the difference files that lead from an older version to the
# current one (`deltas`, served as `GET base3/files/<file>`) and the latest
# complete base (`full`, a direct download address on GitHub, never the API).
#
# Before a batch, each of the batch's ROMs found in the base brings its entry
# (read locally): the qualified element built with this converter's engine
# goes to the qualified bank, which takes the place of the snapshot the program
# no longer embeds; everything else (the paths still waiting, and the qualified
# elements of another engine, with their level) joins the imported banks, like
# fetched paths, and is checked again by every conversion. What was applied is
# remembered per game in base-use.json, so a revoked source, a game left out of
# a later base or a rejection here withdraws exactly what came from the base.

# One line (1.6.1): the CPU-keyed one, format 3 (`GET base3`, its differences at `GET base3/files/<file>`). The
# converters of 1.6.0 and before also read a format 2 line at `GET base`; the service keeps that route as a stub
# for 1.6.0 alone, which this converter never calls. A converter owes compatibility to the release before it:
# a base of another format is not read (an old one downloaded earlier is set aside, the installer's copy
# takes its place), and what an older converter cannot do is for its player to update the program.
BASE_FORMAT = 3
BASE_ROUTE = 'base3'
BASE_CHECK_EVERY = 6 * 60 * 60
BASE_UPDATE_EVERY = 24 * 60 * 60
BASE_DELTA_LIMIT = 64 * 1024 * 1024
BASE_FULL_LIMIT = 1024 * 1024 * 1024
BASE_REJECTED_KEPT = 16
BASE_IMPORT_BATCH = 256
BASE_SITE_NAME = 'site.json'
BASE_USE_NAME = 'base-use.json'
BASE_DIRECT_HOSTS = ('github.com',)
BASE_DIRECT_SUFFIXES = ('.githubusercontent.com',)
BASE_DIRECT_PATH = re.compile(r'/ArthurReboulSalze/[A-Za-z0-9._-]+/releases/download/[A-Za-z0-9._+-]+/[A-Za-z0-9._+-]+\.zip')
_SHA256 = re.compile(r'[0-9a-f]{64}')
_DELTA_FILE = re.compile(r'retro-recomp-base3-\d{1,9}-\d{1,9}\.zip')
_NETWORK_ERRORS = (ServiceError, ServiceConnectionError, OSError, ValueError)
# The reasons update_base and check_base give for a failure.
BASE_ERRORS = ('offline', 'host', 'unavailable', 'no_base', 'no_path', 'format', 'verify', 'service', 'disk', 'room', 'too_large')


def _is_count(value) -> bool:
    return type(value) is int and value >= 0


def _base_file(name: str) -> Path:
    # Beside the imported banks, like the cursors: removing them restarts it all.
    from .knowledge import imported_path
    return imported_path().with_name(name)


def _text(value) -> str | None:
    return value[:64] if isinstance(value, str) else None


def _quarantined(value) -> list:
    """[[source, 'system:identity'], ...] from a manifest's (or the state's)
    `quarantined`: the pairs the service set aside after players' conversions
    rejected them. Anything of another shape is ignored, never an error."""
    if not isinstance(value, list):
        return []
    pairs = set()
    for item in value:
        if (isinstance(item, (list, tuple)) and len(item) == 2 and _is_count(item[0])
                and isinstance(item[1], str) and _ROM_KEY.fullmatch(item[1])):
            pairs.add((item[0], item[1]))
    return [list(pair) for pair in sorted(pairs)]


def _site_path() -> Path:
    from .knowledge_exchange import base_directory
    return base_directory() / BASE_SITE_NAME


def _site() -> dict:
    """What the service last said about its base (the manifest facts that do
    not depend on which version is local): {'latest' (its version or None),
    'revoked', 'quarantined', 'cursor', 'built_utc', 'published_utc',
    'checked' (when the manifest was last read), 'updated' (when the base last
    was brought up to date)}. Blank when nothing was read from this service."""
    blank = {'latest': None, 'revoked': [], 'quarantined': [], 'cursor': 0, 'built_utc': None,
             'published_utc': None, 'checked': 0.0, 'updated': 0.0}
    try:
        data = json.loads(_site_path().read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return blank
    if not isinstance(data, dict) or not service_url() or data.get('service') != service_url():
        return blank
    number = lambda value: float(value) if type(value) in (int, float) else 0.0
    revoked = data.get('revoked')
    return {'latest': data['latest'] if _is_count(data.get('latest')) else None,
            'revoked': sorted({value for value in revoked if _is_count(value)}) if isinstance(revoked, list) else [],
            'quarantined': _quarantined(data.get('quarantined')),
            'cursor': data['cursor'] if _is_count(data.get('cursor')) else 0,
            'built_utc': _text(data.get('built_utc')), 'published_utc': _text(data.get('published_utc')),
            'checked': number(data.get('checked')), 'updated': number(data.get('updated'))}


def _save_site(site: dict) -> None:
    _write_bytes(_site_path(), (json.dumps({'service': service_url(), **site}, indent=1, sort_keys=True)
                                + '\n').encode('utf-8'))


def _manifest_full(value) -> dict | None:
    if (isinstance(value, dict) and _is_count(value.get('version')) and isinstance(value.get('url'), str)
            and len(value['url']) <= 512 and isinstance(value.get('sha256'), str)
            and _SHA256.fullmatch(value['sha256']) and _is_count(value.get('bytes'))
            and 0 < value['bytes'] <= BASE_FULL_LIMIT):
        return {'version': value['version'], 'url': value['url'], 'sha256': value['sha256'], 'bytes': value['bytes']}
    return None


def _manifest_deltas(value) -> dict:
    deltas = {}
    for start, item in (value.items() if isinstance(value, dict) else ()):
        if (isinstance(start, str) and start.isascii() and start.isdigit() and len(start) <= 9
                and isinstance(item, dict) and isinstance(item.get('file'), str)
                and _DELTA_FILE.fullmatch(item['file']) and isinstance(item.get('sha256'), str)
                and _SHA256.fullmatch(item['sha256']) and _is_count(item.get('bytes'))
                and 0 < item['bytes'] <= BASE_DELTA_LIMIT):
            deltas[str(int(start))] = {'file': item['file'], 'sha256': item['sha256'], 'bytes': item['bytes']}
    return deltas


def _read_manifest(answer: dict) -> dict:
    """The manifest's fields, checked: ServiceError 'bad_answer' for a
    malformed one, 'format' for a format this converter cannot read (its
    number in `detail`)."""
    if type(answer.get('format')) is not int or not _is_count(answer.get('version')):
        raise ServiceError(200, 'bad_answer')
    if answer['format'] != BASE_FORMAT:
        error = ServiceError(200, 'format')
        error.detail = str(answer['format'])
        raise error
    revoked = answer.get('revoked')
    return {'version': answer['version'],
            'revoked': sorted({value for value in revoked if _is_count(value)}) if isinstance(revoked, list) else [],
            'quarantined': _quarantined(answer.get('quarantined')),
            'cursor': answer['cursor'] if _is_count(answer.get('cursor')) else 0,
            'games': answer['games'] if _is_count(answer.get('games')) else 0,
            'built_utc': _text(answer.get('built_utc')), 'published_utc': _text(answer.get('published_utc')),
            'full': _manifest_full(answer.get('full')), 'deltas': _manifest_deltas(answer.get('deltas'))}


def _get_manifest(now: float) -> dict:
    """GET base3, remembered in site.json. ServiceError 'no_base' when the
    service has none yet."""
    site = _site()
    try:
        answer = _call('GET', BASE_ROUTE, timeout=15)[1]
    except ServiceError as error:
        if error.status == 404:
            _save_site({**site, 'latest': None, 'checked': now})
            raise ServiceError(404, 'no_base') from error
        raise
    manifest = _read_manifest(answer)
    _save_site({**site, 'latest': manifest['version'], 'revoked': manifest['revoked'],
                'quarantined': manifest['quarantined'], 'cursor': manifest['cursor'],
                'built_utc': manifest['built_utc'], 'published_utc': manifest['published_utc'], 'checked': now})
    return manifest


def _stamp_updated(now: float) -> None:
    """The base is up to date as of `now`: the next batch will not ask again
    before BASE_UPDATE_EVERY has passed."""
    _save_site({**_site(), 'updated': now})


def _error_code(error) -> str | None:
    """The short reason (BASE_ERRORS) for an exception of the base's network or
    file work, or None."""
    if error is None:
        return None
    if isinstance(error, UpdateStopped):
        return 'stopped'
    if isinstance(error, ServiceConnectionError):
        return 'offline'
    if isinstance(error, ServiceError):
        return error.reason if error.reason in ('unavailable', 'no_base', 'no_path', 'format', 'verify') else 'service'
    if isinstance(error, ValueError):
        from .knowledge_exchange import BaseArchiveError
        return 'too_large' if isinstance(error, BaseArchiveError) and error.reason == 'too_large' else 'verify'
    return error.reason if getattr(error, 'reason', None) in ('room', 'host') else 'disk'


def _error_facts(error) -> dict:
    """What the sentence of an update's failure names, beside its code: 'room' gives 'needed_bytes' and 'free_bytes'; 'host' (the
    file's host) and 'offline' (the service) give 'host', and 'received_bytes' and 'file_bytes' when a file was on its way."""
    code = _error_code(error)
    if code == 'room':
        return {'needed_bytes': error.needed, 'free_bytes': error.free}
    if code == 'host':
        return {'host': error.host, 'received_bytes': error.received, 'file_bytes': error.total}
    if code == 'offline':
        from urllib.parse import urlsplit
        found = {'host': urlsplit(service_url()).hostname or ''}
        if hasattr(error, 'total'):
            found.update(received_bytes=error.received, file_bytes=error.total)
        return found
    return {}


def local_base_version() -> int | None:
    """The version of the base in use (the downloaded one, or the installer's
    copy), or None when there is none. Reads files only."""
    from .knowledge_exchange import local_base
    base = local_base()
    return base['version'] if base else None


def check_base(force: bool = False, now: float | None = None) -> dict:
    """Is there a newer base? {'local' (the version in use or None), 'latest'
    (the service's, as last read, or None), 'newer' (the service's is later
    than the local one, or there is no local base but the service has one),
    'error' (None, or 'offline', 'format' or 'service' when the manifest could
    not be read)}. Only the manifest is read (`GET base3`, a few hundred bytes),
    at most every BASE_CHECK_EVERY seconds unless `force`; nothing else is
    downloaded and nothing is raised. Without a service it answers from files."""
    now = time.time() if now is None else now
    result = {'local': local_base_version(), 'latest': None, 'newer': False, 'error': None}
    site = _site()
    result['latest'] = site['latest']
    if service_url() and (force or not 0 <= now - site['checked'] < BASE_CHECK_EVERY):
        try:
            result['latest'] = _get_manifest(now)['version']
        except ServiceConnectionError:
            result['error'] = 'offline'
        except ServiceError as error:
            code = _error_code(error)
            result['latest'] = None if code == 'no_base' else result['latest']
            result['error'] = None if code == 'no_base' else code
        except (OSError, ValueError):
            result['error'] = 'service'
    latest = result['latest']
    result['newer'] = latest is not None and (result['local'] is None or latest > result['local'])
    return result


def first_base_bytes(now: float | None = None) -> int | None:
    """What a first batch downloads of the shared base: 0 when one is here already (or there is no service), None when the service does
    not say. Reads the manifest alone (`GET base3`, a few hundred bytes), as that batch does; what an earlier, cut download left is taken off."""
    if not service_url() or local_base_version() is not None:
        return 0
    try:
        manifest = _get_manifest(time.time() if now is None else now)
        plan = _plan(manifest, None)
        if plan is None:
            return None
        item, follow = plan[1], _follow(manifest, plan[1])
        try:
            here = _resume_path(item).stat().st_size
        except OSError:
            here = 0
        return max(0, item['bytes'] - here) + (follow['bytes'] if follow else 0)
    except _NETWORK_ERRORS:
        return None


def _direct_ok(url: str, redirected: bool = False) -> bool:
    """May this address be downloaded from? A release file on GitHub (and the
    hosts GitHub redirects its downloads to), over https; a plain http address
    only on this computer or the home network, when the service itself is
    there too (tests)."""
    from urllib.parse import urlsplit
    try:
        parts = urlsplit(url)
        host = (parts.hostname or '').lower()
    except ValueError:
        return False
    if parts.username or parts.password:
        return False
    if parts.scheme == 'https':
        if host in BASE_DIRECT_HOSTS:
            return redirected or bool(BASE_DIRECT_PATH.fullmatch(parts.path))
        return redirected and host.endswith(BASE_DIRECT_SUFFIXES)
    if parts.scheme == 'http' and host and _local_host(host):
        service = urlsplit(service_url())
        return service.scheme == 'http' and _local_host(service.hostname or '')
    return False


def _scratch_file() -> Path:
    from .knowledge_exchange import base_directory
    folder = base_directory()
    folder.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='download-', suffix='.part', dir=folder)
    os.close(fd)
    return Path(name)


RESUME_DAYS = 7


def _resume_path(item: dict) -> Path:
    """Where the beginning of a complete base waits for the next update, under the hash the manifest announces."""
    from .knowledge_exchange import base_directory
    return base_directory() / f"resume-{item['sha256'][:12]}.part"


def _fetch_full(item: dict, target: Path, arrived) -> int:
    """The complete base into `target`, going on from what an earlier update left; the bytes received now. When the line or the
    host fails, or the window closes, what came waits for the next update (`_resume_path`)."""
    from .knowledge_exchange import base_directory
    if not _direct_ok(item['url']):
        raise ServiceError(0, 'unavailable')
    kept = _resume_path(item)
    for path in base_directory().glob('resume-*.part'):
        if path != kept:
            path.unlink(missing_ok=True)            # the beginning of another base
    try:
        os.replace(kept, target)
    except OSError:
        pass                                        # none, or another converter is at it
    try:
        return base_download.fetch(item['url'], target, item['bytes'], item['sha256'], agent=f'RetroRecomp/{__version__}',
                                   allowed=lambda url: _direct_ok(url, redirected=True), arrived=arrived,
                                   refused=lambda status: ServiceError(status or 200, 'download' if status else 'verify'))
    except UpdateCancelled:
        raise                                       # no half file: `_fetch_archive` removes it
    except (base_download.HostError, UpdateStopped):
        if target.stat().st_size:
            try:
                os.replace(target, kept)
            except OSError:
                pass
        raise


def _fetch_archive(kind: str, item: dict, progress, result: dict, stage: str) -> Path:
    """Download one base archive named by the manifest into a scratch file and
    check its size and SHA-256; the caller removes the file. `progress` hears
    (`stage`, bytes received, bytes). A difference comes from the service, whole and in memory (service_link tries a GET
    again); a complete base comes from its direct address (base_download goes on where it stopped)."""
    target, came = _scratch_file(), [0]

    def arrived(done):
        came[0] = done
        _told(progress, stage, done, item['bytes'])
    try:
        if kind == 'delta':
            arrived(0)
            try:
                raw = _call('GET', f"{BASE_ROUTE}/files/{item['file']}", timeout=120, limit=item['bytes'],
                            download=True, arrived=arrived)[1]['bytes']
            except ServiceConnectionError as error:
                error.received, error.total = came[0], item['bytes']
                raise
            size = len(raw)
            if size != item['bytes'] or hashlib.sha256(raw).hexdigest() != item['sha256']:
                raise ServiceError(200, 'verify')
            target.write_bytes(raw)
        else:
            size = _fetch_full(item, target, arrived)
        result['downloaded_bytes'] += size
        return target
    except BaseException:
        target.unlink(missing_ok=True)
        raise


def _apply_archive(path: Path, version: int, cursor: int, progress=None, complete: bool = False) -> dict:
    from .knowledge_exchange import apply_base_archive
    try:
        return apply_base_archive(path, version=version, service=service_url(), cursor=cursor, progress=progress,
                                  complete=complete)
    finally:
        path.unlink(missing_ok=True)


def _plan(manifest: dict, previous: int | None):
    """How the manifest leads from the local base to its version: ('delta',
    item), ('full', item) or None. A complete base replaces whatever is local:
    it is taken when it is newer than the local base, and also when it is older
    but the manifest names a difference that leads on from it (or it is the
    latest version itself), which is the way for a base newer than the full
    base and too far behind for any difference of its own."""
    delta = manifest['deltas'].get(str(previous)) if previous is not None else None
    full = manifest['full']
    if delta is not None:
        return 'delta', delta
    if full is not None and (previous is None or full['version'] > previous or str(full['version']) in manifest['deltas']):
        return 'full', full
    return None


def _follow(manifest: dict, full: dict) -> dict | None:
    """The difference that leads on from the complete base `full` to the manifest's version, or None."""
    return manifest['deltas'].get(str(full['version'])) if full['version'] < manifest['version'] else None


def _plan_repair(manifest: dict) -> dict | None:
    """The complete base that reaches the manifest's version without anything local (alone, or with the difference that follows
    it), or None."""
    full = manifest['full']
    return full if full and (full['version'] == manifest['version'] or _follow(manifest, full)) else None


def _take_full(item: dict, manifest: dict, previous: int | None, progress, result: dict, repair: bool = False) -> None:
    """Download and install the complete base `item`, then the difference that follows it. `repair`: it takes the place of a
    difference the local base was too incomplete for, and 'base_plan' says so."""
    from .knowledge_exchange import base_directory, require_room_for
    latest, follow = manifest['version'], _follow(manifest, item)
    plan = {'version': latest if follow else item['version'], 'bytes': item['bytes'] + (follow['bytes'] if follow else 0)}
    _told(progress, 'base_plan', previous, {**plan, 'repair': True} if repair else plan)
    # A complete base is kept as it is: the room is asked before the first byte, the difference that follows included.
    try:
        here = _resume_path(item).stat().st_size
    except OSError:
        here = 0
    require_room_for(base_directory(), max(0, item['bytes'] - here) + (follow['bytes'] if follow else 0))
    path = _fetch_archive('full', item, progress, result, 'base_full')
    base = _apply_archive(path, item['version'], manifest['cursor'] if item['version'] == latest else 0, progress, complete=True)
    result.update(version=base['version'], source='full')
    if follow is not None:
        path = _fetch_archive('delta', follow, progress, result, 'base_follow')
        base = _apply_archive(path, latest, manifest['cursor'], progress)
        result['version'] = base['version']


def _update(result: dict, progress, now: float) -> None:
    """The work of `update_base`; raises what went wrong."""
    from .knowledge_exchange import BaseArchiveError, missing_entries, settle_local_base
    if not service_url():
        raise ServiceError(0, 'unavailable')
    _told(progress, 'base_ask', 0, 0)
    base = settle_local_base(service_url())
    previous = base['version'] if base else None
    result.update(version=previous, previous=previous)
    try:
        manifest = _get_manifest(now)
    except ServiceError as error:
        if error.reason == 'format':
            result['format'] = int(error.detail) if error.detail.isdigit() else None
        raise
    latest = manifest['version']
    if previous is not None and previous >= latest:
        _stamp_updated(now)
        return
    plan = _plan(manifest, previous)
    if plan is None:
        # No difference from this version and no complete base that leads on: the base in use stays.
        raise ServiceError(200, 'no_path')
    kind, item = plan
    if kind == 'full':
        _take_full(item, manifest, previous, progress, result)
    else:
        # What is about to happen, once: the version in use, then where the update leads and all it downloads.
        _told(progress, 'base_plan', previous, {'version': latest, 'bytes': item['bytes']})
        path = _fetch_archive('delta', item, progress, result, 'base_delta')
        try:
            applied = _apply_archive(path, latest, manifest['cursor'], progress)
        except BaseArchiveError as error:
            # Entries the local base should hold are gone: no difference can work, now or later. The complete base does not need
            # them. Once only: whatever fails in `_take_full` ends the update.
            full = _plan_repair(manifest) if error.reason == 'incomplete' and missing_entries(base) else None
            if full is None:
                raise
            _take_full(full, manifest, previous, progress, result, repair=True)
        else:
            result.update(version=applied['version'], source='delta')
    _stamp_updated(now)
    _told(progress, 'base_done', result['version'], result['downloaded_bytes'])


def _run_update(result: dict, progress, now: float):
    """`_update` that returns its failure instead of raising it."""
    try:
        _update(result, progress, now)
    except (ServiceError, ServiceConnectionError, OSError, ValueError) as caught:
        return caught
    return None


def update_base(progress=None, now: float | None = None) -> dict:
    """Bring the local base up to the service's latest version, now. Reads the
    manifest; then, when it names a difference from the local version, only that
    difference (`GET base3/files/<file>`); otherwise, when its latest complete
    base is newer than the local one, that base from its direct address, then
    the difference that leads on from it. When a difference cannot be applied because entries of the local base are
    missing, the complete base is taken instead, once, in the same call. Sizes and SHA-256 are checked and the
    result applied atomically (knowledge_exchange.apply_base_archive); the
    earlier base stays whenever something fails. Never raises of itself (an `UpdateStopped` that
    `progress` raises passes through), never uses the GitHub API. `progress(stage, done, total)` hears each step on this thread:
    'base_ask' (0, 0); 'base_plan' (the version in use or None, {'version',
    'bytes'}: where it leads and all it downloads; a second one, with 'repair', when the complete base
    replaces a difference); 'base_delta' or 'base_full',
    then 'base_follow' for the difference after a complete base (bytes);
    'base_check' and 'base_install' (entries of the archive); 'base_done' (the
    version, bytes downloaded). Returns {'version' (the version in use now, or
    None), 'previous' (before, or None), 'downloaded_bytes', 'source'
    ('delta', 'full' or None when nothing was downloaded), 'error' (None, or
    one of BASE_ERRORS, some with more: `_error_facts`)}."""
    now = time.time() if now is None else now
    result = {'version': None, 'previous': None, 'downloaded_bytes': 0, 'source': None, 'error': None}
    caught = _run_update(result, progress, now)
    result['error'] = _error_code(caught)
    result.update(_error_facts(caught))
    result.pop('format', None)
    return result


def _update_due(now: float) -> bool:
    updated = _site()['updated']
    return not 0 <= now - updated < BASE_UPDATE_EVERY


def _blank_use() -> dict:
    return {'entry': None, 'sources': [], 'level': None, 'records': 0, 'version': None, 'imported_utc': None,
            'rejected': [], 'rejected_sources': [], 'engine_id': None, 'qualified': None}


def _base_use() -> dict:
    """What the base gave each game so far: {key: {'entry' (hash of the last
    entry applied), 'sources' (its imported parts), 'level' and 'records' (of
    what was imported), 'version', 'imported_utc', 'rejected' (entry hashes
    set aside here), 'rejected_sources', 'engine_id' (the engine revision the
    entry was split for) and 'qualified' ({'engine', 'level', 'by'} when its
    qualified element went to the qualified bank, else None)}}. Without the
    imported banks nothing is imported any more, and without the qualified
    bank nothing is qualified: the rejections alone stay."""
    from . import imported_store
    from .knowledge_exchange import QUALIFIED_BY, qualified_bank_path
    try:
        data = json.loads(_base_file(BASE_USE_NAME).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    from .scan_levels import LEVELS
    imported_store.ensure()
    banks = imported_store.present()
    qualified_bank = qualified_bank_path().is_file()
    use = {}
    for key, value in data.items():
        if not (isinstance(key, str) and _ROM_KEY.fullmatch(key) and isinstance(value, dict)):
            continue
        rejected, sources = value.get('rejected'), value.get('sources')
        rejected_sources = value.get('rejected_sources')
        qualified = value.get('qualified')
        if not (isinstance(qualified, dict) and isinstance(qualified.get('engine'), str)
                and qualified.get('level') in LEVELS and qualified.get('by') in QUALIFIED_BY):
            qualified = None
        record = {'entry': value['entry'] if isinstance(value.get('entry'), str) and _SHA256.fullmatch(value['entry']) else None,
                  'sources': sorted({s for s in sources if _is_count(s)}) if isinstance(sources, list) else [],
                  'level': value['level'] if value.get('level') in LEVELS else None,
                  'records': value['records'] if _is_count(value.get('records')) else 0,
                  'version': value['version'] if _is_count(value.get('version')) else None,
                  'imported_utc': _text(value.get('imported_utc')),
                  'rejected': [s for s in rejected if isinstance(s, str) and _SHA256.fullmatch(s)][-BASE_REJECTED_KEPT:]
                  if isinstance(rejected, list) else [],
                  'rejected_sources': sorted({s for s in rejected_sources if _is_count(s)})
                  if isinstance(rejected_sources, list) else [],
                  'engine_id': value['engine_id'] if isinstance(value.get('engine_id'), str) else None,
                  'qualified': {name: qualified[name] for name in ('engine', 'level', 'by')} if qualified else None}
        if not banks:
            record.update(entry=None, sources=[], level=None, records=0)
        if not qualified_bank and record['qualified']:
            record.update(entry=None, qualified=None)   # the bank was removed: fill it again
        use[key] = record
    return use


def _save_base_use(use: dict) -> None:
    kept = {key: value for key, value in sorted(use.items())
            if value['entry'] or value['sources'] or value['rejected'] or value['qualified']}
    _write_bytes(_base_file(BASE_USE_NAME), (json.dumps(kept, indent=1, sort_keys=True) + '\n').encode('utf-8'))


def sync_base(rom_keys, now: float | None = None, enabled: bool = True, progress=None) -> dict:
    """The base for these ROMs ('system:sha256'), needing no account. With
    `enabled` (the shared-base option) and a service, the base is first brought
    up to date when that was not done in the last BASE_UPDATE_EVERY seconds
    (`update_base`); then each ROM found in the local base is applied: the
    qualified paths of this converter's engine to the qualified bank, the rest
    to the imported banks. Counts for the log: {'version' (in use, or None),
    'built_utc', 'origin' ('installer' or 'download'), 'asked', 'games'
    (applied now), 'qualified' (of them, put in the qualified bank), 'discarded'
    (withdrawn), 'note' (None, 'no_base' or 'format', then 'format' names it),
    'update' (the `update_base` result of this call, or None), 'offline' (no
    connection was available for an update that was due, or there is no
    service and no local base), 'error' (a service or file error that stopped
    part of it, else None)}. The earlier base stays whenever something fails;
    nothing here raises for the network or the files."""
    from .knowledge_exchange import settle_local_base
    now = time.time() if now is None else now
    rom_keys = list(rom_keys)
    keys = _rom_keys(rom_keys)
    place = {key: number for number, key in reversed(list(enumerate(rom_keys)))}
    summary = {'version': None, 'built_utc': None, 'origin': None, 'asked': len(keys), 'games': 0, 'qualified': 0,
               'discarded': 0, 'note': None, 'format': None, 'update': None, 'offline': False, 'error': None,
               'deferred': 0}
    try:
        if enabled and service_url() and _update_due(now):
            update = {'version': None, 'previous': None, 'downloaded_bytes': 0, 'source': None, 'error': None}
            try:
                caught = _run_update(update, progress, now)
            except UpdateCancelled as cancelled:
                caught = cancelled                  # the player's Cancel: the base already here is used
            update['error'] = _error_code(caught)
            summary['update'] = {name: update[name] for name in ('version', 'previous', 'downloaded_bytes', 'source', 'error')}
            if isinstance(caught, ServiceConnectionError):
                summary['offline'] = True
                summary['error'] = caught
            elif update['error'] == 'no_base':
                summary['note'] = 'no_base'
            elif update['error'] == 'format':
                summary.update(note='format', format=update.get('format'))
            elif isinstance(caught, UpdateCancelled):
                pass
            elif caught is not None:
                summary['error'] = caught
        base = settle_local_base(service_url())
    except OSError as caught:
        summary['error'] = summary['error'] or caught
        return summary
    if enabled and not service_url() and base is None:
        summary['offline'] = True
    if base is None:
        return summary
    summary.update(version=base['version'], built_utc=base['built_utc'], origin=base['origin'])
    try:
        _apply_base(keys, base, summary, enabled, progress, place)
    except (OSError, ValueError) as caught:
        summary['error'] = summary['error'] or caught
    return summary


def _apply_base(keys, base: dict, summary: dict, enabled: bool, progress=None, place=None) -> None:
    """Bring the qualified bank and the imported banks in line with the local
    base for these ROMs. Needs no network: every entry is read from the store.
    Without `enabled` only the qualified paths and the withdrawals apply."""
    from datetime import datetime, timezone
    from . import knowledge
    from . import knowledge_exchange as exchange
    from .scan_levels import LEVELS
    site = _site()
    revoked = set(site['revoked'])
    # A quarantined (source, game) pair is withdrawn like a revoked source,
    # for that game only: the source's other games stay.
    quarantined = {}
    for source, pair_key in site['quarantined']:
        quarantined.setdefault(pair_key, set()).add(source)
    def barred(key):
        return revoked | quarantined.get(key, set())
    index = base['index']
    engines = exchange.current_engines()
    use = _base_use()
    before = json.dumps(use, sort_keys=True)
    bank = exchange.read_qualified_bank()
    bank_changed = False
    # Records built with another engine than this converter's no longer qualify:
    # they come back as paths to check, with their level, when their game is next
    # in a batch (the entry still names them).
    for system, games in bank.items():
        for identity in [name for name, record in games.items()
                         if engines.get(system) and exchange.record_engine(system, record) != engines[system]]:
            del games[identity]
            bank_changed = True
    reset, wanted, failed, touched = set(), {}, set(), set()
    with exchange.BaseEntries() as entries:
        for done, key in enumerate(keys):
            _told(progress, 'base', done, len(keys))
            system, _, identity = key.partition(':')
            listed = index['games'].get(key)
            record = use.get(key)
            entry = listed['entry'] if listed else None
            engine = engines.get(system)
            imported = set(record['sources']) if record else set()
            rejected = bool(record and entry in record['rejected'])
            out = barred(key)
            sources = [source for source in listed['sources'] if source not in out] if listed and not rejected else []
            if imported - set(sources):
                # A part imported earlier is no longer wanted: the game's imported
                # hints go, and what remains of it is brought back part by part.
                why = ('the game left the base' if not listed else 'its entry was rejected here' if rejected
                       else 'a source was revoked' if imported & revoked
                       else 'a source was quarantined' if imported & out else 'its entry was replaced')
                knowledge.discard_imported(system, identity, 'shared base: ' + why)
                record.update(entry=None, sources=[], level=None, records=0)
                imported = set()
                reset.add(key)
                summary['discarded'] += 1
            games = bank.get(system, {})
            if not listed:
                if record:
                    record.update(entry=None, qualified=None, engine_id=None)
                if identity in games:
                    del games[identity]
                    bank_changed = True
                continue
            if (record and record['entry'] == entry and record['engine_id'] == engine
                    and bool(record['qualified']) == (identity in games)
                    and (not enabled or imported == set(sources))):
                continue
            text = entries.text(entry)
            found = None
            if text is not None:
                try:
                    found = exchange.base_entry(entry, json.loads(text), system, identity)
                except (ValueError, RecursionError):
                    found = None
            if found is None:
                failed.add(key)   # missing or not what it claims to be: tried again next time
                continue
            current, others = exchange.split_qualified(system, found['qualified'], engine)
            kept = exchange.salvaged_record(system, identity, current['record']) if current else None
            if kept is not None and (identity in games or len(games) < exchange.CONSOLE_LIMIT):
                if games.get(identity) != kept:
                    bank.setdefault(system, {})[identity] = kept
                    bank_changed = True
                    summary['qualified'] += 1
                    touched.add(key)
                qualified = {name: current[name] for name in ('engine', 'level', 'by')}
            else:
                if identity in games:
                    del games[identity]
                    bank_changed = True
                qualified = None
                if current is not None:
                    others = [current, *others]   # the bank cannot hold it: a path to check, like the others
            record = use.setdefault(key, _blank_use())
            record.update(qualified=qualified, engine_id=engine)
            if enabled and not rejected:
                parts = [part for part in found['parts'] if part['source'] not in out]
                if parts or others:
                    wanted[key] = (entry, parts, [source for source in found['sources'] if source not in out], others)
                    continue
            record.update(entry=entry, version=base['version'])
    try:
        if bank_changed:
            # Before the imports: a path the qualified bank holds is not imported twice.
            exchange.write_qualified_bank(bank)
        stamp = datetime.now(timezone.utc).isoformat(timespec='seconds')
        # In the batch's order: when the banks are full (import_fetched's `deferred`), the games after are left as they
        # were, to come in at a later batch.
        place = place or {}
        pending = sorted(wanted, key=lambda key: (place.get(key, len(place)), key))
        for start in range(0, len(pending), BASE_IMPORT_BATCH):
            chunk = pending[start:start + BASE_IMPORT_BATCH]
            _told(progress, 'base_import', start, len(pending))
            if summary['deferred']:
                summary['deferred'] += len(chunk)
                continue
            taken = exchange.import_fetched({
                key: {'records': [part['record'] for part in wanted[key][1] if part['record'] is not None]
                                 + [item['record'] for item in wanted[key][3]],
                      'observations': [row for part in wanted[key][1] for row in part['observations']]}
                for key in chunk})
            left_out = set(taken.get('deferred', ()))
            summary['deferred'] += len(left_out)
            for key in chunk:
                if key in left_out:
                    continue
                entry, parts, sources, others = wanted[key]
                system, _, identity = key.partition(':')
                good = [(part, *exchange.usable_part(system, identity, part)) for part in
                        [*parts, *({'record': item['record'], 'observations': [], 'level': item['level']}
                                   for item in others)]]
                levels = [part['level'] for part, has_record, rows in good
                          if (has_record or rows) and part['level'] in LEVELS]
                record = use[key]
                record.update(entry=entry, sources=sources,
                              level=max(levels, key=LEVELS.index) if levels else None,
                              records=sum(has_record for _, has_record, _ in good), version=base['version'],
                              imported_utc=stamp)
                if any(has_record or rows for _, has_record, rows in good):
                    touched.add(key)
    finally:
        summary['games'] = len(touched)
        if json.dumps(use, sort_keys=True) != before:
            _save_base_use(use)
    current = account()
    shared = _shared_state(current) if current else {}
    if reset:
        # Signed in, the per-account sync serves the game again from the start.
        for key in reset & set(shared):
            shared[key].update(cursor=0)
            shared[key].pop('level', None)
            shared[key].pop('records', None)
        if current:
            _save_shared_state(current, shared)
    if current and base['cursor']:
        # The base holds everything up to its cursor for these games: the
        # per-account sync need not serve it again. Not for a game the base
        # could not give yet, nor one just reset.
        moved = False
        for key in keys:
            if key not in reset and key not in failed and base['cursor'] > _cursor_value(shared.get(key, {}).get('cursor')):
                shared.setdefault(key, {})['cursor'] = base['cursor']
                moved = True
        if moved:
            _save_shared_state(current, shared)


def shared_paths(rom_keys) -> dict:
    """What the shared base (the local base, and with an account the
    per-account sync) gave each of these ROMs so far, for the batch:
    {key: {'level': best scan level among the paths it gave (imported or
    qualified), or None, 'records': count}}."""
    from .scan_levels import LEVELS
    current = account()
    state = _shared_state(current) if current else {}
    use = _base_use()
    found = {}
    for key in rom_keys:
        fetched, published = state.get(key) or {}, use.get(key) or {}
        qualified = published.get('qualified')
        levels = [level for level in (fetched.get('level'), published.get('level'),
                                      qualified and qualified['level']) if level in LEVELS]
        records = _cursor_value(fetched.get('records')) + _cursor_value(published.get('records')) + bool(qualified)
        if records or levels:
            found[key] = {'level': max(levels, key=LEVELS.index) if levels else None, 'records': records}
    return found


def forget_shared(rom_keys) -> None:
    """Shared paths set aside after they broke a conversion: their level no
    longer allows a quick check (the cursor stays, so they do not return).
    The base entry they came from is rejected too: it is not imported again
    until the index names another entry for that game. The qualified paths
    stay: they are not imported hints."""
    keys = list(rom_keys)
    use, kept = _base_use(), False
    for key in keys:
        record = use.get(key)
        if not record or not (record['sources'] or record['records']):
            continue
        if record['entry'] and record['entry'] not in record['rejected']:
            record['rejected'] = (record['rejected'] + [record['entry']])[-BASE_REJECTED_KEPT:]
        record['rejected_sources'] = sorted(set(record['rejected_sources']) | set(record['sources']))
        record.update(sources=[], level=None, records=0)
        kept = True
    if kept:
        _save_base_use(use)
    current = account()
    if not current:
        return
    state = _shared_state(current)
    changed = False
    for key in keys:
        entry = state.get(key)
        if entry and ('level' in entry or 'records' in entry):
            entry.pop('level', None)
            entry.pop('records', None)
            changed = True
    if changed:
        _save_shared_state(current, state)


def prepare_batch(rom_keys, enabled: bool = True, now: float | None = None, progress=None) -> dict:
    """Before a batch. The local base is applied for these ROMs (`sync_base`;
    it needs no account and, without the option, no network and no paths other
    than the qualified ones), after an update at most once a day when the option
    is on; then, signed in with the option on, one fetch (in batches) of the
    paths found since. All of it joins the qualified and imported banks, and
    'paths' tells each conversion what the shared base holds for its ROM. A
    failure keeps the earlier paths and never stops the batch: the base's is
    in base['error'], the fetch's in 'error'. 'base' is None when there is no
    base and nothing was asked of it. `progress(stage, done, total)` hears the
    long steps on this thread (_told): `update_base`'s, then 'base', 'base_import',
    'fetch', 'fetch_more', 'import', 'merge' and 'save'."""
    ordered = list(rom_keys)       # the batch's order: when the banks are full, the first games are kept
    keys = _rom_keys(ordered)
    if not keys:
        return {'paths': {}, 'summary': None, 'error': None, 'base': None}
    summary = error = None
    try:
        base = sync_base(ordered, now, enabled, progress)
    except _NETWORK_ERRORS as caught:
        base = {'version': None, 'built_utc': None, 'origin': None, 'asked': len(keys), 'games': 0, 'qualified': 0,
                'discarded': 0, 'note': None, 'format': None, 'update': None, 'offline': False, 'error': caught}
    if not enabled and base['version'] is None:
        base = None
    if enabled and sending_available() and account():
        try:
            summary = sync_shared(ordered, progress)
        except _NETWORK_ERRORS as caught:
            error = caught
    return {'paths': shared_paths(keys), 'summary': summary, 'error': error, 'base': base}
