"""The conversion counts: how many different games this account has converted, per machine that shares no path, sent only
once the player ticked the box in Options > Account. A number per machine leaves this PC, never which game: the list of
games ('system:identity') stays in datas, only its length per machine is sent. The sharing machines
(path_profiles.SHARED_SYSTEMS) count by their uploads and are left out, and so is a developer-only machine. The site keeps
the highest total it has seen, so a lost or repeated send changes nothing. Interface module: no game reads it.

Nothing is sent by a test, a campaign, a source checkout or a scratch data folder (`may_send`): only an installed
converter with its own datas folder speaks to the site. A service other than the site's own, named on purpose in
RETRO_RECOMP_SERVICE (a test server), is spoken to from anywhere."""

from __future__ import annotations

import json
import re
import sys
import threading
import time

from . import path_profiles
from .online_account import _account_path, _save_account, account
from .online_link import DEFAULT_SERVICE, ServiceConnectionError, ServiceError, _call, _write_bytes, service_url


NAME = 'account-conversion-counts.json'
VERSION = 1
ROUTE = 'account/conversion-counts'
# The site's limits: at most 64 machines, each a total from 0 to 1,000,000.
MACHINES_MAX = 64
TOTAL_MAX = 1_000_000
_MACHINE_ID = re.compile('[a-z0-9]{1,8}')
_SHA = re.compile('[0-9a-f]{64}')
SPACING = 3600              # seconds between two sends of the numbers: a few a day at most
CLOSED_WAIT = 86400         # a site without the routes yet (404), or a body it refuses: once a day
BUSY_WAIT = 3600            # its limit (429) or its own error: at least an hour
_LOCK = threading.RLock()         # the file: held for a read and write, never across a request
_DELIVERY = threading.Lock()     # one conversation with the site at a time


def counted_systems() -> tuple:
    """The machines whose games are counted: those whose paths are not shared, never a developer-only one."""
    from .systems import ALL_PROFILES
    return tuple(profile.id for profile in ALL_PROFILES
                 if profile.id not in path_profiles.SHARED_SYSTEMS and not profile.developer_only
                 and _MACHINE_ID.fullmatch(profile.id))


def game_keys(games) -> set:
    """The keys of the compiled games (compiled_games.Game) that count: a counted machine, a whole identity, and not a
    patched copy (rom_patch: the player's own, anyone could make endless new ones)."""
    from .rom_patch import patched_identities
    counted = set(counted_systems())
    keys = {f'{game.system}:{game.identity}' for game in games
            if game.system in counted and _SHA.fullmatch(game.identity)}
    return keys - patched_identities() if keys else keys


def may_send() -> bool:
    """Whether this process may speak to the service about the counts (the module's note)."""
    url = service_url()
    if not url:
        return False
    if url != DEFAULT_SERVICE:
        return True             # a test server named on purpose
    from . import paths
    if not getattr(sys, 'frozen', False) or paths.running_tests():
        return False
    try:
        return paths.data_directory().resolve() == paths.real_data_directory().resolve()
    except OSError:
        return False


# --- What this PC keeps ----------------------------------------------------------------------------------------------
def _path():
    return _account_path().with_name(NAME)


def _blank(current: dict) -> dict:
    # consent: the box. server: what the site may hold ('none', 'maybe' while the yes is on its way, 'yes').
    # withdraw: a DELETE still owed. sent: the totals the site last accepted.
    return {'service': current['service'], 'email': current.get('email'), 'consent': False, 'server': 'none',
            'withdraw': False, 'games': [], 'sent': {}, 'sent_at': 0, 'wait_until': 0}


def _number(value) -> float:
    return value if type(value) in (int, float) and value >= 0 else 0


def _clean(record: dict, current: dict) -> dict:
    clean = _blank(current)
    clean['consent'] = record.get('consent') is True
    clean['withdraw'] = record.get('withdraw') is True
    if record.get('server') in ('maybe', 'yes'):
        clean['server'] = record['server']
    games = record.get('games')
    clean['games'] = sorted({key for key in games if isinstance(key, str) and ':' in key
                             and _SHA.fullmatch(key.split(':', 1)[1])}) if isinstance(games, list) else []
    sent = record.get('sent')
    clean['sent'] = {system: total for system, total in sent.items()
                     if type(total) is int and total >= 0} if isinstance(sent, dict) else {}
    clean['sent_at'], clean['wait_until'] = _number(record.get('sent_at')), _number(record.get('wait_until'))
    return clean


def _same_account(record, current: dict) -> bool:
    return (isinstance(record, dict) and record.get('service') == current['service']
            and record.get('email') == current.get('email'))


def _stored() -> tuple:
    """(the records of every account of this PC, False when the file is there and this converter must not rewrite it)."""
    try:
        data = json.loads(_path().read_text(encoding='utf-8'))
    except FileNotFoundError:
        return [], True
    except OSError:
        return [], False
    except ValueError:
        return [], True         # damaged: started again from the library
    if not isinstance(data, dict):
        return [], True
    if type(data.get('version')) is int and data['version'] > VERSION:
        return [], False        # a later converter's file
    records = data.get('accounts')
    return [r for r in records if isinstance(r, dict)] if isinstance(records, list) else [], True


def read(current: dict | None = None) -> dict | None:
    """What this PC keeps for the signed-in account (a blank record before the box was ever ticked); None signed out."""
    current = current or account()
    if not current:
        return None
    with _LOCK:
        for record in _stored()[0]:
            if _same_account(record, current):
                return _clean(record, current)
    return _blank(current)


def _write(record: dict, current: dict) -> bool:
    with _LOCK:
        records, writable = _stored()
        if not writable:
            return False
        records = [r for r in records if not _same_account(r, current)] + [record]
        try:
            _write_bytes(_path(), json.dumps({'version': VERSION, 'accounts': records}, indent=1).encode('utf-8'))
        except OSError:
            return False
    return True


def _change(current: dict, change) -> dict:
    """Read, change and write the account's record at once; the record as written (or meant to be)."""
    with _LOCK:
        record = read(current)
        change(record)
        _write(record, current)
    return record


def ticked() -> bool:
    record = read()
    return bool(record and record['consent'])


def owes_withdrawal() -> bool:
    record = read()
    return bool(record and record['withdraw'])


def totals(record: dict) -> dict:
    """{machine: different games}, the counted machines only (one that starts sharing drops out here)."""
    counted = set(counted_systems())
    found: dict = {}
    for key in record['games']:
        system = key.split(':', 1)[0]
        if system in counted:
            found[system] = min(found.get(system, 0) + 1, TOTAL_MAX)
    return dict(sorted(found.items())[:MACHINES_MAX])


def set_consent(on: bool) -> bool:
    """The box, on this PC only (`deliver` then tells the site). False signed out, or when it could not be written."""
    current = account()
    if not current:
        return False

    def change(record):
        record['wait_until'] = 0        # the player's own act is tried at once
        if record['consent'] == on:
            return
        record['consent'] = on
        if not on:
            record['withdraw'] = record['server'] != 'none'     # the list stays, private: a deleted game stays counted
            record['sent'], record['sent_at'] = {}, 0
    _change(current, change)
    return read(current)['consent'] == on       # as written: a box that could not be kept stays as it was


def add(games) -> None:
    """Join the converted games of the library to the signed-in account's list, once it agreed."""
    current = account()
    if not current:
        return
    record = read(current)
    if not record['consent']:
        return
    keys = game_keys(games)
    if keys - set(record['games']):
        _change(current, lambda r: r.update(games=sorted(set(r['games']) | keys)))


# --- Telling the site -------------------------------------------------------------------------------------------------
def _refused(current: dict, error: ServiceError, now: float) -> str:
    if error.status == 401:
        _save_account(None)
        return 'signed_out'
    if error.status == 409:     # the player withdrew elsewhere: unticked here, and never asked again by itself
        _change(current, lambda r: r.update(consent=False, server='none', withdraw=False, sent={}, sent_at=0))
        return 'withdrawn'
    wait = CLOSED_WAIT if error.status in (400, 404) else BUSY_WAIT
    try:
        wait = max(wait, min(int(error.retry_after), CLOSED_WAIT))
    except (TypeError, ValueError):
        pass
    _change(current, lambda r: r.update(wait_until=now + wait))
    return 'later'


def deliver(games=(), now: float | None = None) -> tuple:
    """Tell the site what it is owed, in order: a withdrawal, the yes, then the numbers when they changed. Silent: the
    answer is (outcome, seconds before a send left waiting may go, else None). Outcomes: 'sent', 'nothing', 'held'
    (`may_send`), 'signed_out', 'offline', 'later' (closed, limit, error), 'withdrawn' (409: the box is now unticked),
    'spaced'. It can take as long as the network: for a worker, never the window's thread."""
    with _DELIVERY:
        add(games)
        current = account()
        if not current:
            return 'signed_out', None
        record = read(current)
        if not (record['consent'] or record['withdraw']):
            return 'nothing', None
        if not may_send():
            return 'held', None
        now = time.time() if now is None else now
        if now < record['wait_until'] <= now + CLOSED_WAIT:       # a wait beyond a day is a clock set back
            return 'later', None
        return _tell(current, record, now)


def _tell(current: dict, record: dict, now: float) -> tuple:
    token, outcome, asking = current['token'], 'nothing', False
    try:
        if record['withdraw']:
            _call('DELETE', ROUTE, token=token)
            record = _change(current, lambda r: r.update(withdraw=False, server='none', sent={}, sent_at=0))
            outcome = 'sent'
        if not record['consent']:
            return outcome, None
        if record['server'] != 'yes':
            _change(current, lambda r: r.update(server='maybe'))   # an answer lost on the way still owes a DELETE
            asking = True
            _call('POST', f'{ROUTE}/consent', token=token)
            asking = False
            record = _change(current, lambda r: r.update(server='yes'))
            outcome = 'sent'
        record = read(current)
        if not record['consent']:        # unticked while the yes was on its way: no number after that
            return outcome, None
        counts = totals(record)
        if not counts or counts == record['sent']:
            return outcome, None
        if record['sent_at'] <= now < record['sent_at'] + SPACING:
            return 'spaced', record['sent_at'] + SPACING - now
        _call('POST', ROUTE, payload={'counts': counts}, token=token)
        _change(current, lambda r: r.update(sent=counts, sent_at=now, wait_until=0))
        return 'sent', None
    except ServiceConnectionError:
        return 'offline', None
    except ServiceError as error:
        if asking and error.status in (401, 404):     # refused before anything was written
            _change(current, lambda r: r.update(server='none'))
        return _refused(current, error, now), None
