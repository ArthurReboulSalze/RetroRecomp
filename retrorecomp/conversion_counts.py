"""The conversion counts: how many different games the player has recompiled, per machine, declared to the site with the
discoveries: one option sends both since 1.15.1 (Options > Account; 1.15.0 had a box of its own). A number per machine leaves this PC, never which game: the list of games
('system:identity') stays in datas, only its length per machine is sent. Every machine a player can use is counted, the
sharing ones too: the site keeps the greater of its own count (the uploads) and the declared one, and pays the sharing
machines by their uploads only. It keeps the highest total it has seen, so a lost or repeated send changes nothing.

The list is this PC's: every successful conversion joins it (`converted`, from batch.convert_batch: the window and the
command line), signed in or not, whatever « extended », a set's tier or the sending option say; a patched copy
is a game like another. The yes, and what the site holds, are the account's. Interface module: no game reads it.

Nothing is sent by a test, a campaign, a source checkout or a scratch data folder (`may_send`): only an installed
converter with its own datas folder speaks to the site. A service other than the site's own, named on purpose in
RETRO_RECOMP_SERVICE (a test server), is spoken to from anywhere."""

from __future__ import annotations

import contextlib
import json
from pathlib import Path
import re
import sys
import threading
import time

from .game_logs import record_exception
from .library import entry_lock
from .online_account import _account_path, _save_account, account
from .online_link import DEFAULT_SERVICE, ServiceConnectionError, ServiceError, _call, _write_bytes, service_url
from .transfers import transfer


FOLDER = 'conversion-counts'        # in datas: the file and its lock
NAME = 'counts.json'
VERSION = 1
ROUTE = 'account/conversion-counts'
# The site's limits: at most 64 machines, each a total from 0 to 1,000,000.
MACHINES_MAX = 64
TOTAL_MAX = 1_000_000
_MACHINE_ID = re.compile('[a-z0-9]{1,8}')
_SHA = re.compile('[0-9a-f]{64}')
# The statuses of a batch's row that leave the player with the game converted.
CONVERTED = ('success', 'current', 'existing', 'duplicate')
SPACING = 6 * 3600          # seconds between two sends of the numbers: four a day at most (Arthur, 15 December 2026: as few calls to the site as can be)
CLOSED_WAIT = 86400         # a site without the routes yet (404), or a body it refuses: once a day
BUSY_WAIT = 3600            # its limit (429) or its own error: at least an hour
LOCK_WAIT = 10.0            # seconds for the file, in a send's worker
BRIEF_WAIT = 0.5            # the same where somebody waits: a batch's loop, the tick of the box
COMMAND_BUDGET = 5.0        # seconds a command-line conversion's end may give the site, all calls together
_LOCK = threading.RLock()        # the file: held for a read and write, never across a request
_DELIVERY = threading.Lock()     # one conversation with the site at a time
_MISSED: set = set()        # games a conversion could not write down: they join at the next write


def counted_systems() -> tuple:
    """The machines whose games are counted: every one a player can use, never a developer-only one."""
    from .systems import ALL_PROFILES
    return tuple(profile.id for profile in ALL_PROFILES
                 if not profile.developer_only and _MACHINE_ID.fullmatch(profile.id))


def _keys(pairs) -> set:
    """'system:identity' of the (machine, identity) pairs that count: a counted machine and a whole identity."""
    counted = set(counted_systems())
    return {f'{system}:{identity}' for system, identity in pairs
            if system in counted and isinstance(identity, str) and _SHA.fullmatch(identity)}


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
    return _account_path().with_name(FOLDER) / NAME


@contextlib.contextmanager
def _held(wait: float = LOCK_WAIT):
    """The file for one read and write: among this process's threads, and another converter (a command line beside the
    window). Never taken twice by the same thread. TimeoutError after `wait` seconds."""
    until = time.monotonic() + wait
    if not _LOCK.acquire(timeout=wait):
        raise TimeoutError('The conversion counts file is busy.')
    try:
        with entry_lock(_path().parent, timeout=max(0.0, until - time.monotonic())):
            yield
    finally:
        _LOCK.release()


def _load() -> tuple:
    """(what the file holds: 'games', 'gathered', 'accounts', 'lost'; False when this converter must not rewrite it).
    Read without the lock: a write replaces the file whole. 'lost': the file was damaged, so what the site holds for the
    signed-in account is no longer known here and a withdrawal is owed (`_of`)."""
    blank = {'games': set(), 'gathered': False, 'accounts': [], 'lost': False}
    for attempt in range(3):
        try:
            data = json.loads(_path().read_text(encoding='utf-8'))
            break
        except FileNotFoundError:
            return blank, True
        except PermissionError:         # Windows, for the instant of another's replacement
            if attempt == 2:
                return blank, False
            time.sleep(.02)
        except OSError:
            return blank, False
        except ValueError:
            return {**blank, 'lost': True}, True          # damaged: the games are gathered again from the library
    if not isinstance(data, dict):
        return {**blank, 'lost': True}, True
    if type(data.get('version')) is int and data['version'] > VERSION:
        return blank, False         # a later converter's file
    games, records = data.get('games'), data.get('accounts')
    if isinstance(games, list):
        blank['games'] = {key for key in games if isinstance(key, str) and ':' in key
                          and _SHA.fullmatch(key.split(':', 1)[1])}
    blank['gathered'] = data.get('gathered') is True
    blank['accounts'] = [r for r in records if isinstance(r, dict)] if isinstance(records, list) else []
    blank['lost'] = data.get('lost') is True or not isinstance(records, list)
    return blank, True


def _save(data: dict) -> bool:
    raw = json.dumps({'version': VERSION, 'gathered': data['gathered'], 'lost': data['lost'],
                      'accounts': data['accounts'], 'games': sorted(data['games'])}, indent=1).encode('utf-8')
    for attempt in range(3):
        try:
            _write_bytes(_path(), raw)
            return True
        except PermissionError:         # Windows, while a reader has the file open
            if attempt < 2:
                time.sleep(.02)
        except OSError:
            break
    return False


def note(keys: set, gathered: bool = False, wait: float = LOCK_WAIT) -> None:
    """Join `keys` to the PC's list; a game in it stays, whatever becomes of its files. What cannot be written (another
    process holds the file) is kept in memory for the next write."""
    keys = set(keys) | _MISSED.copy()
    try:
        with _held(wait):
            data, writable = _load()
            kept = writable and keys <= data['games'] and (data['gathered'] or not gathered)
            if writable and not kept:
                data['games'] |= keys
                data['gathered'] = data['gathered'] or gathered
                kept = _save(data)
    except OSError:
        _MISSED.update(keys)
        raise
    if kept:
        _MISSED.difference_update(keys)
    else:
        _MISSED.update(keys)


def converted(rows) -> None:
    """A batch's result rows (batch.convert_batch): the games converted join the PC's list, signed in or not. Never
    fails nor holds a conversion."""
    try:
        # a row found to be the same game as one converted from another file (same_game.py) made nothing: it is not counted
        keys = _keys((row.get('system'), row.get('sha256')) for row in rows
                     if row.get('status') in CONVERTED and not row.get('same_game_as'))
        if keys:
            note(keys, wait=BRIEF_WAIT)
    except Exception:       # whatever it is, the batch goes on
        record_exception('conversion counts')


def _reported() -> set:
    """The games of the conversion reports under the games folders whose executable is still there: those converted
    before this list existed, from a command line included."""
    from .compiled_games import game_from_report
    from .paths import games_root, load_preferences, preferred_games_root
    from .report_folders import is_there, report_files
    found = []
    for root in {games_root(), preferred_games_root(load_preferences())[0]}:
        for path in (report for folder in root.glob('*') for report in report_files(folder)):
            try:
                game = game_from_report(path)
                if is_there(game.executable):
                    found.append((game.system, game.identity))
            except (OSError, ValueError, TypeError, KeyError):
                continue
    return _keys(found)


def gather(games=()) -> None:
    """The games already converted: the library's (compiled_games), and once the conversion reports."""
    data, _writable = _load()
    keys = _keys((game.system, game.identity) for game in games)
    if not data['gathered']:
        keys |= _reported()
    note(keys, gathered=True)


def _number(value) -> float:
    return value if type(value) in (int, float) and value >= 0 else 0


def _blank(current: dict) -> dict:
    # consent: the box. server: what the site may hold ('none', 'maybe' while the yes is on its way, 'yes').
    # withdraw: a DELETE still owed. sent: the totals the site last accepted.
    return {'service': current['service'], 'email': current.get('email'), 'consent': False, 'server': 'none',
            'withdraw': False, 'sent': {}, 'sent_at': 0, 'wait_until': 0}


def _same_account(record: dict, current: dict) -> bool:
    return record.get('service') == current['service'] and record.get('email') == current.get('email')


def _of(data: dict, current: dict) -> dict:
    """The account's record in `data`, each field checked."""
    clean = _blank(current)
    record = next((r for r in data['accounts'] if _same_account(r, current)), None)
    if record is None and data['lost']:     # a damaged file: the site may hold numbers nothing here remembers
        clean['withdraw'], clean['server'] = True, 'maybe'
        return clean
    record = record or {}
    clean['consent'] = record.get('consent') is True
    clean['withdraw'] = record.get('withdraw') is True
    if record.get('server') in ('maybe', 'yes'):
        clean['server'] = record['server']
    sent = record.get('sent')
    clean['sent'] = {system: total for system, total in sent.items()
                     if type(total) is int and total >= 0} if isinstance(sent, dict) else {}
    clean['sent_at'], clean['wait_until'] = _number(record.get('sent_at')), _number(record.get('wait_until'))
    return clean


def read(current: dict | None = None) -> dict | None:
    """The signed-in account's record (blank before the box was ever ticked) and, under 'games', the PC's list; None
    signed out. Waits on no lock."""
    current = current or account()
    if not current:
        return None
    data, _writable = _load()
    return {**_of(data, current), 'games': sorted(data['games'])}


def _change(current: dict, change, wait: float = LOCK_WAIT) -> dict:
    """Read, change and write the account's record at once; as `read` answers it."""
    with _held(wait):
        data, writable = _load()
        record = _of(data, current)
        change(record)
        if writable:
            data['accounts'] = [r for r in data['accounts'] if not _same_account(r, current)] + [record]
            data['lost'] = False            # this account now carries what a damaged file left owed
            missed = _MISSED.copy()
            data['games'] |= missed
            if _save(data):
                _MISSED.difference_update(missed)
    return {**record, 'games': sorted(data['games'])}


def ticked() -> bool:
    record = read()
    return bool(record and record['consent'])


def known() -> bool:
    """Whether the signed-in account already answered here, yes or no (a record of its own)."""
    current = account()
    return bool(current) and any(_same_account(record, current) for record in _load()[0]['accounts'])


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
    try:
        _change(current, change, wait=BRIEF_WAIT)
    except OSError:                     # busy: the box stays as it was, without holding the window
        return False
    return read(current)['consent'] == on       # as written: a box that could not be kept stays as it was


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


def deliver(games=(), now: float | None = None, line: dict | None = None) -> tuple:
    """Tell the site what it is owed, in order: a withdrawal, the yes, then the numbers when they changed. Silent: the
    answer is (outcome, seconds before a send left waiting may go, else None). Outcomes: 'sent', 'nothing', 'held'
    (`may_send`), 'signed_out', 'offline', 'later' (closed, limit, error), 'withdrawn' (409: the box is now unticked),
    'spaced'. It can take as long as the network: for a worker, never the window's thread. `line`: how each request is
    made (`_call`'s timeout and retry)."""
    with _DELIVERY:
        current = account()
        if not current:
            return 'signed_out', None
        record = read(current)
        if not (record['consent'] or record['withdraw']):
            return 'nothing', None
        if record['withdraw']:
            record = _change(current, lambda r: None)      # written down as owed before it is tried
        if record['consent']:
            gather(games)
            record = read(current)
        if not may_send():
            return 'held', None
        now = time.time() if now is None else now
        if now < record['wait_until'] <= now + CLOSED_WAIT:       # a wait beyond a day is a clock set back
            return 'later', None
        return _tell(current, record, now, line or {})


def _sent(*request, **line) -> None:
    """One of the requests that say something to the site: the window's bar shows it (transfers.py)."""
    with transfer('sending'):
        _call(*request, **line)


def _tell(current: dict, record: dict, now: float, line: dict) -> tuple:
    token, outcome, asking = current['token'], 'nothing', False

    def withdraw() -> dict:
        _sent('DELETE', ROUTE, token=token, **line)
        return _change(current, lambda r: r.update(withdraw=False, server='none', sent={}, sent_at=0))
    try:
        if record['withdraw']:
            record = withdraw()
            outcome = 'sent'
        if not record['consent']:
            return outcome, None
        if record['server'] != 'yes':
            _change(current, lambda r: r.update(server='maybe'))   # an answer lost on the way still owes a DELETE
            asking = True
            _sent('POST', f'{ROUTE}/consent', token=token, **line)
            asking = False
            _change(current, lambda r: r.update(server='yes'))
            outcome = 'sent'
        record = read(current)
        if record['withdraw']:          # unticked while the yes was on its way: erased in the same pass
            withdraw()
            return 'sent', None
        if not record['consent']:
            return outcome, None
        counts = totals(record)
        if not counts or counts == record['sent']:
            return outcome, None
        if record['sent_at'] <= now < record['sent_at'] + SPACING:
            return 'spaced', record['sent_at'] + SPACING - now
        _sent('POST', ROUTE, payload={'counts': counts}, token=token, **line)

        def keep(r):
            if r['consent'] and not r['withdraw']:
                r.update(sent=counts, sent_at=now, wait_until=0)
        if _change(current, keep)['withdraw']:      # unticked while the numbers were on their way
            withdraw()
        return 'sent', None
    except ServiceConnectionError:
        return 'offline', None
    except ServiceError as error:
        if asking and error.status in (401, 404):     # refused before anything was written
            _change(current, lambda r: r.update(server='none'))
        return _refused(current, error, now), None


def after_run() -> None:
    """The end of a command-line conversion: what changed goes at once, without a word, within COMMAND_BUDGET seconds
    and without retries; the rest goes at the window's next start. Never fails nor holds a command."""
    def send():
        from . import online_link
        from .game_logs import swallowed
        try:
            from .paths import load_preferences
            if load_preferences().get('send_after_batch', True) is False and not owes_withdrawal():
                return
            deliver(line={'timeout': COMMAND_BUDGET, 'retry': False})
        except Exception as error:       # a network or a disk fault here must not change the command's result
            swallowed('counts', error, online_link.ServiceConnectionError, online_link.ServiceError)
    worker = threading.Thread(target=send, daemon=True, name='retro-recomp-counts')
    worker.start()
    worker.join(COMMAND_BUDGET)
