"""Sharing discoveries with the service (online.py): which games changed since they were sent, the games this account
converted (and what the base gave them), the upload of `.rrknowledge` parts and their claims (kept and retried when
they could not be delivered), and the send after a batch (`send_after_batch`). Interface module: no game reads it."""

from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import threading

from . import data_places
from .online_account import _data, _save_account, account
from .online_base import _SHA256, _base_use, _is_count
from .online_link import (ServiceConnectionError, ServiceError, UPLOAD_LIMIT, _ROM_KEY, _call, _write_bytes,
                          minimum_converter, sending_available)
from .transfers import transfer


# The service refuses files above 16 MiB once decompressed; larger sends
# are split by game, with room left for the file's own wrapping.
PART_BYTES = 12 * 1024 * 1024
# Claims: at most CLAIM_GAMES games and about CLAIM_BYTES of JSON per call
# (the service stops at 8 MiB), gzipped above GZIP_BODY; claims that could
# not be delivered wait in CLAIMS_NAME (at most CLAIMS_KEPT files).
CLAIM_GAMES = 4096
CLAIM_BYTES = 6 * 1024 * 1024
CLAIMS_NAME = 'account-claims.json'
CLAIMS_KEPT = 64


def pending(collected: dict) -> dict:
    """`collected` restricted to the games whose discoveries changed since
    they were last sent with an account, plus the games this account
    converted successfully that the service has not heard of yet
    (`note_conversion`), even without anything new: they travel as records
    without hints, at most CONVERTED_PER_SEND per send, and their claims say
    `converted` (the gift for a game the base already knew, the depth coins)."""
    from .knowledge_exchange import pending_since_shared
    from .rom_patch import patched_identities
    keys = set(pending_since_shared('account', collected)) - patched_identities()   # a patched copy stays the player's own
    return _with_conversions(_restrict(collected, keys), collected)


# --- Conversions: the games this account converted, for the conversion rewards
#
# Since 1.5.2 a game with qualified paths is rebuilt from its paths and
# brings nothing new: without a note, the service never hears of it. Each
# successful conversion made while signed in is noted here (`note_conversion`,
# called by the interface once a game is converted); the next send carries the
# noted games (a record without hints when nothing is new) and claims them as
# `converted` with their scan level. The service pays once the upload is
# checked, once per account and game (web/lib/rewards.php). A note leaves the
# queue once a file holding the game was accepted.
#
# When shared-base parts were imported for the game at the time, the note also
# remembers what became of them (`outcomes`: the base version, the entry, its
# imported sources, and "used" or "rejected"); the claims carry it as `shared`.
# A file without `outcomes` (written before 1.5.4) loads as before.
CONVERTED_NAME = 'account-converted.json'
CONVERTED_KEPT = 4096
CONVERTED_PER_SEND = 50
BASE_OUTCOMES = ('used', 'rejected')
_CONVERTED_LOCK = threading.Lock()


def _converted_path() -> Path:
    return data_places.file(CONVERTED_NAME, _data())


def _converted_state(current: dict | None = None) -> tuple:
    """(the noted games, their outcomes {key: {'base', 'entry', 'sources',
    'outcome'}}) of the signed-in account; a malformed outcome is dropped."""
    current = current or account()
    if not current:
        return [], {}
    try:
        data = json.loads(_converted_path().read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return [], {}
    if (not isinstance(data, dict) or data.get('service') != current['service']
            or data.get('email') != current.get('email') or not isinstance(data.get('games'), list)):
        return [], {}
    games = [key for key in data['games'] if isinstance(key, str) and _ROM_KEY.fullmatch(key)]
    outcomes = {}
    stored = data.get('outcomes')
    for key, value in (stored.items() if isinstance(stored, dict) else ()):
        if not isinstance(value, dict):
            continue
        sources = value.get('sources')
        if (key in games and _is_count(value.get('base')) and isinstance(value.get('entry'), str)
                and _SHA256.fullmatch(value['entry']) and isinstance(sources, list)
                and all(_is_count(source) for source in sources) and value.get('outcome') in BASE_OUTCOMES):
            outcomes[key] = {'base': value['base'], 'entry': value['entry'], 'sources': sorted(set(sources)),
                             'outcome': value['outcome']}
    return games, outcomes


def _converted_queue(current: dict | None = None) -> list:
    """The noted games ('system:identity') of the signed-in account, oldest first."""
    return _converted_state(current)[0]


def _save_converted(current: dict, games: list, outcomes: dict | None = None) -> None:
    games = games[-CONVERTED_KEPT:]
    record = {'service': current['service'], 'email': current.get('email'), 'games': games}
    kept = {key: value for key, value in sorted((outcomes or {}).items()) if key in games}
    if kept:
        record['outcomes'] = kept
    _write_bytes(_converted_path(), json.dumps(record, indent=1).encode('utf-8'))


def converted_outcomes(current: dict | None = None) -> dict:
    """What the shared base became for each noted game: {key: {'base',
    'entry', 'sources', 'outcome'}}, only for those with imported parts."""
    return _converted_state(current)[1]


def _base_outcome(key: str, rejected: bool) -> dict | None:
    """The base parts imported for this game right now, as an outcome, or None
    when the base gave it nothing (read before a rejection is forgotten)."""
    record = _base_use().get(key)
    if not record or not record['entry'] or not record['sources'] or record['version'] is None:
        return None
    return {'base': record['version'], 'entry': record['entry'], 'sources': list(record['sources']),
            'outcome': 'rejected' if rejected else 'used'}


def note_conversion(system: str, identity: str, rejected: bool = False) -> bool:
    """Remember that this account converted this exact game successfully;
    nothing without an account or for a console the service does not take.
    When the shared base's parts were imported for the game, the outcome is
    kept with the note: 'rejected' if the conversion had to set them aside
    (`rejected`, the batch's imported_hints_rejected), else 'used'. A later
    conversion of the game replaces it; one without base parts leaves an
    outcome not sent yet as it is. Safe from several conversion threads at
    once. True when noted."""
    key = f'{system}:{identity}'
    current = account() if sending_available() else None
    if not current or not _ROM_KEY.fullmatch(key):
        return False
    from .rom_patch import patched_identities
    if key in patched_identities():       # a game the player patched earns no conversion claim (rom_patch.py)
        return False
    with _CONVERTED_LOCK:
        games, outcomes = _converted_state(current)
        games = [value for value in games if value != key]
        found = _base_outcome(key, bool(rejected))
        if found:
            outcomes[key] = found
        try:
            _save_converted(current, [*games, key], outcomes)
        except OSError:
            return False
    return True


def noted_conversions() -> list:
    """The games noted and not sent yet."""
    return _converted_queue()


def _forget_conversions(current: dict, keys) -> None:
    keys = set(keys)
    if not keys:
        return
    with _CONVERTED_LOCK:
        games, outcomes = _converted_state(current)
        try:
            _save_converted(current, [key for key in games if key not in keys], outcomes)
        except OSError:
            pass


def _with_conversions(restricted: dict, collected: dict) -> dict:
    """`restricted` plus the noted games: those already in it are flagged
    converted; the others, when `collected['converted']` knows them (a
    qualified conversion with nothing new), join as records without hints."""
    noted = _converted_queue()
    if not noted:
        return restricted
    present = {f'{system}:{identity}' for system, records in restricted['payload'].get('consoles', {}).items()
               for identity in records}
    known = {f'{system}:{identity}': value for system, games in (collected.get('converted') or {}).items()
             for identity, value in games.items()}
    flagged = [key for key in noted if key in present]
    added = [key for key in noted if key not in present and key in known][:CONVERTED_PER_SEND]
    if not flagged and not added:
        return restricted
    consoles = {system: dict(records) for system, records in restricted['payload'].get('consoles', {}).items()}
    titles = {system: dict(names) for system, names in restricted.get('titles', {}).items()}
    levels = {system: dict(values) for system, values in restricted.get('levels', {}).items()}
    for key in added:
        system, identity = key.split(':', 1)
        value = known[key]
        # Neo Geo's identity fields all belong to its record (value['record']).
        consoles.setdefault(system, {})[identity] = value.get('record') or {'engine': value['engine'],
                                                                           'rom_bytes': value['rom_bytes']}
        titles.setdefault(system, {})[identity] = str(value.get('title') or identity[:12])
        levels.setdefault(system, {})[identity] = value.get('level') or 'standard'
    sharing = {system: len(names) for system, names in sorted(titles.items())}
    return {**restricted, 'payload': {'schema': 1, 'consoles': consoles}, 'titles': titles, 'levels': levels,
            'games': sum(sharing.values()), 'consoles': sharing, 'converted_keys': sorted({*flagged, *added})}


def _restrict(collected: dict, keys: set) -> dict:
    """`collected` limited to the games `keys` ('system:identity') name. Each record carries only the paths the
    local base does not hold (`without_known`, 1.6.9); a game left with nothing new travels no record."""
    from .knowledge_exchange import _bundled, unknown_hints, without_known
    consoles, observations, titles, discoveries = {}, {}, {}, 0
    nothing_new = set()   # games whose record the local base holds whole since it was counted
    for system, records in collected['payload'].get('consoles', {}).items():
        for identity, record in records.items():
            if f'{system}:{identity}' in keys:
                known = _bundled(system, identity)
                discoveries += unknown_hints(system, record, known)
                record = without_known(system, record, known)
                if record is None:
                    nothing_new.add(f'{system}:{identity}')
                else:
                    consoles.setdefault(system, {})[identity] = record
    for system, games in collected.get('observations', {}).items():
        for identity, rows in games.items():
            if f'{system}:{identity}' in keys:
                observations.setdefault(system, {})[identity] = rows
                discoveries += len(rows)
                nothing_new.discard(f'{system}:{identity}')
    keys = set(keys) - nothing_new
    for system, names in collected.get('titles', {}).items():
        for identity, title in names.items():
            if f'{system}:{identity}' in keys:
                titles.setdefault(system, {})[identity] = title
    levels = {system: {identity: level for identity, level in values.items() if f'{system}:{identity}' in keys}
              for system, values in collected.get('levels', {}).items()}
    sharing = {system: len(names) for system, names in sorted(titles.items())}
    return {**collected, 'games': sum(sharing.values()), 'consoles': sharing, 'discoveries': discoveries,
            'observations': observations, 'titles': titles, 'levels': {s: v for s, v in levels.items() if v},
            'observation_count': sum(len(rows) for games in observations.values() for rows in games.values()),
            'payload': {'schema': 1, 'consoles': consoles}}


def _parts(collected: dict, limit: int | None = None) -> list:
    """Groups of games whose file stays under the server's decompressed
    bound; a first upload of a large collection leaves as several files."""
    limit = limit or PART_BYTES
    sizes = {}
    def add(system, identity, value):
        key = f'{system}:{identity}'
        sizes[key] = sizes.get(key, 0) + len(json.dumps(value, separators=(',', ':')))
    for system, records in collected['payload'].get('consoles', {}).items():
        for identity, record in records.items():
            add(system, identity, record)
    for system, games in collected.get('observations', {}).items():
        for identity, rows in games.items():
            add(system, identity, rows)
    for system, names in collected.get('titles', {}).items():
        for identity, title in names.items():
            add(system, identity, title)
    parts, current, size = [], set(), 0
    for key in sorted(sizes):
        if current and size + sizes[key] > limit:
            parts.append(current)
            current, size = set(), 0
        current.add(key)
        size += sizes[key]
    if current:
        parts.append(current)
    return parts


def send(collected: dict) -> dict:
    """Upload what `pending` kept, as `.rrknowledge` files under the server's
    bound; each accepted file marks its games as shared on the 'account'
    channel, so an interrupted send resumes with the games still pending.
    Claims that an earlier send could not deliver go first; `claims` in the
    result sums the server's answers (None when it answered none) and
    `claims_refused` names why the service refused some for good."""
    current = account()
    if not current:
        raise ServiceError(401, 'unauthorized')
    answer, refused = _retry_claims()
    answers = [answer]
    def finish(result):
        return {**result, 'claims': _claims_total(answers), 'claims_refused': sorted(set(refused))}
    if not collected['games']:
        return finish({'games': 0, 'discoveries': 0})
    parts = _parts(collected)
    if len(parts) == 1:
        with transfer('sending'):
            result = _send_one(collected, current)
        answers.append(result.pop('claims'))
        refused.extend(filter(None, [result.pop('claims_refused')]))
        return finish(result)
    total = {'games': 0, 'discoveries': 0, 'bytes': 0, 'files': 0, 'duplicate': True}
    for keys in parts:
        with transfer('sending'):
            result = _send_one(_restrict(collected, keys), current)
        answers.append(result.get('claims'))
        refused.extend(filter(None, [result.get('claims_refused')]))
        total['games'] += result['games']
        total['discoveries'] += result['discoveries']
        total['bytes'] += result['bytes']
        total['files'] += 1
        total['duplicate'] = total['duplicate'] and result['duplicate']
        total['id'] = result.get('id')
    return finish(total)


def _send_one(collected: dict, current: dict) -> dict:
    from .knowledge_exchange import (discovery_paths, mark_shared, read_exchange, without_schema3_only,
                                     write_knowledge)
    from .paths import data_directory
    folder = data_directory() / 'knowledge'
    folder.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='upload-', suffix='.rrknowledge', dir=folder)
    os.close(fd)
    try:
        # Uploads are version 3 files (the paths in schema 3), which every service of 1.6.0 and later reads. A record
        # schema 3 refuses (it is stricter than schema 1) makes the file version 2, which carries no CPS-1 game.
        written = write_knowledge(collected, Path(name), channel=None, version=3)
        if written['version'] != 3:
            collected = without_schema3_only(collected)
        if not collected['games']:
            return {'games': 0, 'discoveries': 0, 'bytes': 0, 'id': None, 'duplicate': False, 'claims': None,
                    'claims_refused': None}
        body = Path(name).read_bytes()
        # The claims name the paths of this exact file, read back as the
        # maintainer's validation reads it.
        paths = discovery_paths(read_exchange(Path(name)))
    finally:
        os.unlink(name)
    if len(body) > UPLOAD_LIMIT:
        raise ServiceError(413, 'too_large')
    try:
        code, answer = _call('POST', 'contributions', body=body, token=current['token'], timeout=60, retry=False)
    except ServiceError as error:
        if error.status == 401:
            _save_account(None)   # revoked or deleted elsewhere: sign in again
        elif error.reason == 'converter_outdated':
            error.detail = minimum_converter(error)
        raise
    mark_shared('account', collected)
    converted = set(collected.get('converted_keys') or ()) & {
        f'{system}:{identity}' for system, records in collected['payload'].get('consoles', {}).items() for identity in records}
    outcomes = {key: value for key, value in converted_outcomes(current).items() if key in converted}
    _forget_conversions(current, converted)
    # The scan level of each qualified game rides beside the file (which
    # keeps its format), in the claims; losing it only costs the scan bonus.
    levels = {f'{system}:{identity}': level for system, values in collected.get('levels', {}).items()
              for identity, level in values.items()}
    contribution, claimed, refused = answer.get('id'), None, None
    games = claim_games(paths, levels, converted, outcomes)
    # 201: a new file; 200: this account's earlier copy, whose claims are idempotent.
    if isinstance(contribution, int) and code in (200, 201) and games:
        claimed, refused = _deliver_claims(contribution, games, levels if code == 201 else {}, current)
    return {'games': collected['games'], 'discoveries': collected['discoveries'], 'bytes': len(body),
            'id': contribution, 'duplicate': bool(answer.get('duplicate')) or code == 200, 'claims': claimed,
            'claims_refused': refused}


# --- Claims: the paths each accepted file brings, for immediate points -----

def claim_games(paths: dict, levels: dict, converted=(), outcomes: dict | None = None) -> list:
    """The claims body's games, from `discovery_paths` of the uploaded file.
    A game without a qualified conversion (raw observations only) counts at
    the standard level, as before scan levels were sent. The games of
    `converted` ('system:identity') say so, with or without paths; those with
    an entry in `outcomes` (`converted_outcomes`) also carry `shared`, what
    the base became for them (a server that ignores it keeps working)."""
    converted = set(converted)
    outcomes = outcomes or {}
    games = []
    for (system, identity), value in sorted(paths.items()):
        done = f'{system}:{identity}' in converted
        if not (value['hints'] or value['observations'] or done):
            continue
        game = {'system': system, 'identity': identity, 'known': bool(value['known']),
                'level': levels.get(f'{system}:{identity}', 'standard'),
                'hints': list(value['hints']), 'observations': list(value['observations'])}
        if done:
            game['converted'] = True
            found = outcomes.get(f'{system}:{identity}')
            if found:
                game['shared'] = {'base': found['base'], 'entry': found['entry'],
                                  'sources': list(found['sources']), 'outcome': found['outcome']}
        games.append(game)
    return games


def _claim_parts(games: list):
    """Games in groups of at most CLAIM_GAMES and about CLAIM_BYTES of JSON;
    each game appears once, in one group."""
    part, size = [], 0
    for game in games:
        cost = len(json.dumps(game, separators=(',', ':'))) + 1
        if part and (len(part) >= CLAIM_GAMES or size + cost > CLAIM_BYTES):
            yield part
            part, size = [], 0
        part.append(game)
        size += cost
    if part:
        yield part


def claims(contribution: int, games: list) -> dict:
    """POST contributions/{id}/claims, in groups under the service's bounds
    (gzipped when large); the sum of the answers ({'games', 'paths', 'new'}).
    Raises like `_call`."""
    current = account()
    if not current:
        raise ServiceError(401, 'unauthorized')
    total = {'games': 0, 'paths': 0, 'new': 0, 'converted': 0}
    for part in _claim_parts(games):
        try:
            answer = _call('POST', f'contributions/{int(contribution)}/claims', token=current['token'],
                           timeout=60, payload={'games': part}, pack=True, retry=False)[1]
        except ServiceError as error:
            if error.status == 401:
                _save_account(None)
            raise
        for name in total:
            value = answer.get(name)
            total[name] += value if type(value) is int and value >= 0 else 0
    if not total['converted']:
        del total['converted']   # a server before 26 October 2026, or no game noted
    return total


def _retryable(error: ServiceError) -> bool:
    """Claims refused for a reason that may pass (busy, rate-limited, signed
    out); a malformed or forbidden claim is dropped."""
    return error.status in (401, 408, 425, 429) or error.status >= 500 or error.reason == 'bad_answer'


def _deliver_claims(contribution: int, games: list, levels: dict, current: dict) -> tuple:
    """(answer or None, reason the service refused them or None)."""
    try:
        return claims(contribution, games), None
    except ServiceError as error:
        if error.status == 404:
            # A server without claims: only the scan levels, as 1.5.0 sent them.
            if levels:
                try:
                    _call('POST', f'contributions/{contribution}/levels', payload={'levels': levels},
                          token=current['token'], retry=False)
                except (ServiceError, ServiceConnectionError):
                    pass
        elif _retryable(error):
            _queue_claims(contribution, games, current)
        else:
            # Refused for good (the file was found invalid, or a malformed claim).
            return None, error.reason
    except ServiceConnectionError:
        _queue_claims(contribution, games, current)
    return None, None


def _claims_path() -> Path:
    return data_places.file(CLAIMS_NAME, _data())


def _waiting_claims() -> list:
    try:
        data = json.loads(_claims_path().read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []
    return [entry for entry in data if isinstance(entry, dict) and type(entry.get('id')) is int
            and isinstance(entry.get('games'), list)] if isinstance(data, list) else []


def _keep_claims(entries: list) -> None:
    if entries:
        _write_bytes(_claims_path(), json.dumps(entries[-CLAIMS_KEPT:], separators=(',', ':')).encode('utf-8'))
    else:
        data_places.remove(CLAIMS_NAME, _data())


def _queue_claims(contribution: int, games: list, current: dict) -> None:
    owner = (current['service'], current.get('email'))
    entries = [entry for entry in _waiting_claims()
               if not ((entry.get('service'), entry.get('email')) == owner and entry['id'] == contribution)]
    entries.append({'service': owner[0], 'email': owner[1], 'id': contribution, 'games': games})
    try:
        _keep_claims(entries)
    except OSError:
        pass


def waiting_claims() -> int:
    """Accepted files of this account whose claims still wait for delivery."""
    current = account()
    if not current:
        return 0
    owner = (current['service'], current.get('email'))
    return sum((entry.get('service'), entry.get('email')) == owner for entry in _waiting_claims())


def retry_claims() -> dict | None:
    """Deliver the claims an earlier send could not; those still refused for
    a passing reason wait again. The answers' sum, or None if none answered."""
    return _retry_claims()[0]


def _retry_claims() -> tuple:
    """(answers' sum or None, reasons of the claims refused for good)."""
    current = account()
    entries = _waiting_claims()
    if not current or not entries:
        return None, []
    owner = (current['service'], current.get('email'))
    kept, answers, refused, offline = [], [], [], False
    for entry in entries:
        if offline or (entry.get('service'), entry.get('email')) != owner:
            kept.append(entry)
            continue
        try:
            answers.append(claims(entry['id'], entry['games']))
        except ServiceError as error:
            if _retryable(error):
                kept.append(entry)
            elif error.status != 404:
                refused.append(error.reason)
        except ServiceConnectionError:
            kept.append(entry)
            offline = True
    try:
        _keep_claims(kept)
    except OSError:
        pass
    return _claims_total(answers), refused


def _claims_total(answers) -> dict | None:
    answered = [answer for answer in answers if answer]
    if not answered:
        return None
    names = ('games', 'paths', 'new', *(('converted',) if any(answer.get('converted') for answer in answered) else ()))
    return {name: sum(answer.get(name, 0) for answer in answered) for name in names}


def send_after_batch(collect, enabled: bool = True) -> dict | None:
    """After a batch. Without the option, the service or an account: nothing,
    not even collecting. Otherwise the games whose discoveries changed are
    sent with their claims; errors reach the caller, the games stay pending."""
    if not enabled or not sending_available() or not account():
        return None
    return send(pending(collect()))
