"""The public leaderboard and what it shows (online.py): the board by period and its copy kept for offline reading,
the player's card (profile, place, portrait) kept for the window, the shop's catalogue, looks and frames, the board's
portraits kept on disk, and the games already explored at the Thorough level. Interface module: no game reads it."""

from __future__ import annotations

import http.client
import json
import os
import re
import time

from . import __version__, data_places
from .online_account import AVATAR_NAME, _data, _avatar_path, _cached_avatar_url, _player_path, account, avatar, profile
from .online_link import (ANSWER_LIMIT, ServiceConnectionError, ServiceError, _ROM_KEY, _call, _picture, _write_bytes,
                          service_url)


def board(period: str = 'all') -> dict:
    """The public leaderboard; with an account, `you` holds the player's own
    rank, total and pending paths. `demo` is true while the board previews."""
    current = account()
    period = 'month' if period == 'month' else 'all'
    answer = _call('GET', f'board?period={period}', token=current['token'] if current else None)[1]
    entries = answer.get('entries')
    answer['entries'] = [e for e in entries if isinstance(e, dict)] if isinstance(entries, list) else []
    if answer['entries'] and not answer.get('demo'):
        # Kept for kept_board: the public part alone, never `you` (this player's own rank, and the account may change).
        try:
            _write_bytes(_board_path(period), json.dumps({'service': service_url(), 'fetched': int(time.time()),
                                                          'entries': answer['entries']}, ensure_ascii=False).encode('utf-8'))
        except (OSError, ValueError):
            pass
    return answer


BOARD_KEPT_LIMIT = 4 * ANSWER_LIMIT


def _board_path(period: str) -> Path:
    return data_places.file(f'shared-board-{period}.json', _data())


def kept_board(period: str = 'all') -> tuple[dict, int] | None:
    """The last board of this service read from `datas/`, without a request: ({'entries'}, when it was fetched, in seconds
    since 1970), or None. The leaderboard shows it at once while the fresh one loads (2 December 2026)."""
    path = _board_path('month' if period == 'month' else 'all')
    try:
        if path.stat().st_size > BOARD_KEPT_LIMIT:
            return None
        record = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if (not isinstance(record, dict) or record.get('service') != service_url() or not isinstance(record.get('entries'), list)
            or type(record.get('fetched')) is not int or record['fetched'] <= 0):
        return None
    entries = [entry for entry in record['entries'] if isinstance(entry, dict)]
    return ({'entries': entries}, record['fetched']) if entries else None
PLAYER_REFRESH = 10 * 60      # the site's board is recomputed hourly (Arthur, 7 December 2026: was 2 minutes)


def cached_player() -> dict | None:
    """The last profile, board place and portrait of the signed-in account,
    read from disk only; None when there is none for this account."""
    current = account()
    if not current:
        return None
    try:
        data = json.loads(_player_path().read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if (not isinstance(data, dict) or data.get('service') != current['service']
            or data.get('email') != current.get('email')):
        return None
    avatar_bytes = None
    if data.get('avatar_url'):
        try:
            avatar_bytes = _avatar_path().read_bytes()
        except OSError:
            avatar_bytes = None
    profile = data.get('profile') or {}
    catalog = cached_shop()
    return {'account': current, 'profile': profile, 'board': data.get('board') or {},
            'avatar': avatar_bytes, 'fetched': data.get('fetched', 0), 'shop': catalog,
            'frame': frame_picture(looks(catalog, equipped(profile))['frame'], download=False)}


def player(force: bool = False, now: float | None = None) -> dict | None:
    """Profile, portrait and board place for the header. Within PLAYER_REFRESH
    of the last fetch, and unless `force`, nothing goes to the network."""
    import time
    now = time.time() if now is None else now
    cached = cached_player()
    if cached and not force and 0 <= now - cached['fetched'] < PLAYER_REFRESH:
        return cached
    current = account()
    if not current:
        return None
    details = profile() or {}
    you = board('all').get('you') or {}
    url = (details.get('avatar') or {}).get('url')
    picture = cached['avatar'] if cached and cached['avatar'] and url and _cached_avatar_url() == url else None
    if url and picture is None:
        picture = avatar()
        if picture:
            _write_bytes(_avatar_path(), picture)
    if not url:
        data_places.remove(AVATAR_NAME, _data())
    record = {'service': current['service'], 'email': current.get('email'), 'fetched': now,
              'profile': details, 'board': {'you': you}, 'avatar_url': url if picture else None}
    _write_bytes(_player_path(), json.dumps(record, indent=1, sort_keys=True).encode('utf-8'))
    # The shop's catalog follows the player (at most every SHOP_REFRESH); the
    # equipped frame's image is downloaded once.
    catalog = shop(now=now)
    frame = frame_picture(looks(catalog, equipped(details))['frame'])
    return {'account': current, 'profile': details, 'board': {'you': you}, 'avatar': picture, 'fetched': now,
            'shop': catalog, 'frame': frame}


# The RR coin shop (1.5.2) is cosmetic and its purchases happen on the site:
# the converter only draws what the account equips (`items` and `equipped` of
# the account view, kept with the player corner). The public catalog (`GET
# shop`) is cached beside it and refreshed with the player, at most every
# PLAYER_REFRESH; a frame's image is downloaded once, then read from `datas/`.
# Without a catalog (offline, older server) nothing extra is drawn.
SHOP_NAME = 'shop-catalog.json'
FRAME_PREFIX = 'shop-frame-'
FRAME_LIMIT = 1024 * 1024
FRAME_TYPES = {'image/webp': '.webp', 'image/png': '.png'}
SHOP_SLOTS = ('title', 'name_style', 'background', 'hover', 'header_theme', 'pin', 'frame')
# One console badge shown beside the name (the site's RR_SHOP_BADGES).
SHOP_BADGES = 1
# The catalog changes only with the site's releases: kept half an hour.
SHOP_REFRESH = 30 * 60
_MEDIA_PATH = re.compile(r'/[A-Za-z0-9._~-]+(?:/[A-Za-z0-9._~-]+)*')


def _shop_path() -> Path:
    return data_places.file(SHOP_NAME, _data())


def _catalog(items) -> dict:
    """{id: item} from the `items` of `GET shop`, malformed entries left out."""
    catalog = {}
    for item in items if isinstance(items, list) else ():
        if (isinstance(item, dict) and isinstance(item.get('id'), str) and isinstance(item.get('slot'), str)
                and item['id'] not in catalog):
            data = item.get('data')
            catalog[item['id']] = {**item, 'data': data if isinstance(data, dict) else {}}
    return catalog


def _shop_record() -> dict | None:
    try:
        data = json.loads(_shop_path().read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or not service_url() or data.get('service') != service_url():
        return None
    return data


def cached_shop() -> dict:
    """The last catalog of this service, {id: item}, read from disk only."""
    record = _shop_record()
    return _catalog(record.get('items')) if record else {}


def shop(force: bool = False, now: float | None = None) -> dict:
    """The shop's catalog {id: item}: the cached one within SHOP_REFRESH,
    else `GET shop` (public, no token). A server without the shop leaves an
    empty catalog until the next refresh; offline, the last one stays."""
    import time
    now = time.time() if now is None else now
    record = _shop_record()
    try:
        fetched = float(record.get('fetched') or 0) if record else 0.0
    except (TypeError, ValueError):
        fetched = 0.0
    if record and not force and 0 <= now - fetched < SHOP_REFRESH:
        return _catalog(record.get('items'))
    try:
        items = _call('GET', 'shop', timeout=10)[1].get('items')
    except ServiceConnectionError:
        return _catalog(record.get('items')) if record else {}
    except ServiceError as error:
        if error.reason == 'unavailable':
            return {}
        items = []
    catalog = _catalog(items)
    try:
        _write_bytes(_shop_path(), json.dumps({'service': service_url(), 'fetched': now, 'items': list(catalog.values())},
                                              indent=1, sort_keys=True, ensure_ascii=False).encode('utf-8'))
    except OSError:
        pass
    _prune_frames(catalog)
    return catalog


# The games someone already completed at the Thorough level (GET explored, a
# small public answer the server reads from its all-time board cache), for
# Compiled Games' "Games to explore" filter: kept SHOP_REFRESH, then asked
# again when the filter is used. The first player to complete a game at the
# Thorough level earns the explorer coins (`explorer`).
EXPLORED_NAME = 'shared-explored.json'
EXPLORED_LIMIT = 4 * 1024 * 1024


def _explored_view(record) -> dict:
    record = record if isinstance(record, dict) else {}
    games = record.get('games') if isinstance(record.get('games'), dict) else {}
    depth = record.get('depth') if isinstance(record.get('depth'), dict) else {}
    explorer = record.get('explorer')
    return {'games': {key: (value.get('by') if isinstance(value, dict) and isinstance(value.get('by'), str) else None)
                      for key, value in games.items() if isinstance(key, str) and _ROM_KEY.fullmatch(key)},
            'explorer': explorer if type(explorer) is int else None,
            'depth': {level: value for level, value in depth.items() if level in ('extended', 'thorough') and type(value) is int},
            'fetched': record.get('fetched', 0)}


def explored(force: bool = False, now: float | None = None) -> dict:
    """{'games': {'sms:<identity>': first explorer's name or None}, 'explorer':
    coins or None, 'depth': {'extended', 'thorough'}}: cached SHOP_REFRESH;
    offline, the last answer; a server without it, nothing explored."""
    import time
    now = time.time() if now is None else now
    path = data_places.file(EXPLORED_NAME, _data())
    try:
        record = json.loads(path.read_text(encoding='utf-8'))
        record = record if isinstance(record, dict) and record.get('service') == service_url() else None
    except (OSError, ValueError):
        record = None
    try:
        fetched = float(record.get('fetched') or 0) if record else 0.0
    except (TypeError, ValueError):
        fetched = 0.0
    if record and not force and 0 <= now - fetched < SHOP_REFRESH:
        return _explored_view(record)
    try:
        answer = _call('GET', 'explored', timeout=10, limit=EXPLORED_LIMIT, compressed=True)[1]
    except ServiceConnectionError:
        return _explored_view(record)
    except ServiceError as error:
        if error.reason == 'unavailable':
            return _explored_view(None)
        answer = {}
    view = _explored_view(answer)
    # Stored in the server's shape, read back by _explored_view.
    record = {'games': {key: {'by': name} for key, name in view['games'].items()}, 'explorer': view['explorer'],
              'depth': view['depth'], 'service': service_url(), 'fetched': now}
    try:
        _write_bytes(path, json.dumps(record, sort_keys=True).encode('utf-8'))
    except OSError:
        pass
    return _explored_view(record)


def equipped(profile) -> dict:
    """The equipped ids of an account view or a board entry: one id (or None)
    per slot and up to SHOP_BADGES `badges`."""
    source = profile.get('equipped') if isinstance(profile, dict) else None
    source = source if isinstance(source, dict) else {}
    view = {slot: source.get(slot) if isinstance(source.get(slot), str) else None for slot in SHOP_SLOTS}
    badges = source.get('badges')
    view['badges'] = [value for value in badges if isinstance(value, str)][:SHOP_BADGES] if isinstance(badges, list) else []
    return view


def top_badges(profile) -> list:
    """The badges of the consoles where the player is first on the all-time
    board (`top_badges` since 26 October 2026; absent before): a first-place badge is
    drawn with its mark."""
    values = profile.get('top_badges') if isinstance(profile, dict) else None
    return [value for value in values if isinstance(value, str)] if isinstance(values, list) else []


def queued_conversions(profile) -> tuple:
    """(games, days): the converted games beyond the service's daily bound that
    wait for their reward, and in how many days the last one is credited
    (`conversions.queued` / `queued_days` of the account view since 26 October
    2026; (0, 0) from an older service)."""
    conversions = profile.get('conversions') if isinstance(profile, dict) else None
    conversions = conversions if isinstance(conversions, dict) else {}
    count, days = conversions.get('queued'), conversions.get('queued_days')
    return (count if type(count) is int and count > 0 else 0,
            days if type(days) is int and days > 0 else 0)


def owned(profile) -> list:
    """The shop items the account owns (`items` of the account view)."""
    items = profile.get('items') if isinstance(profile, dict) else None
    return [value for value in items if isinstance(value, str)] if isinstance(items, list) else []


def looks(catalog: dict, view: dict) -> dict:
    """The catalog items behind equipped ids, each kept only in its own slot:
    {slot: item | None, 'badges': [items]}. Unknown ids draw nothing."""
    catalog = catalog if isinstance(catalog, dict) else {}
    view = view if isinstance(view, dict) else {}
    def item(identifier, slot):
        found = catalog.get(identifier) if isinstance(identifier, str) else None
        return found if isinstance(found, dict) and found.get('slot') == slot else None
    result = {slot: item(view.get(slot), slot) for slot in SHOP_SLOTS}
    badges = view.get('badges') if isinstance(view.get('badges'), list) else []
    result['badges'] = [found for found in (item(identifier, 'badge') for identifier in badges) if found][:SHOP_BADGES]
    return result


def _media_url(value) -> str | None:
    """A picture of the catalog on the service itself (a path of the site, or
    an absolute URL under the service's own address); None otherwise."""
    base = service_url()
    if not base or not isinstance(value, str):
        return None
    if value.startswith(base + '/'):
        value = value[len(base):]
    return base + value if _MEDIA_PATH.fullmatch(value) and '..' not in value else None


def _frame_path(url: str) -> Path:
    import hashlib
    suffix = '.png' if url.lower().endswith('.png') else '.webp'
    return data_places.file(FRAME_PREFIX + hashlib.sha256(url.encode('utf-8')).hexdigest()[:20] + suffix, _data())


def _prune_frames(catalog: dict) -> None:
    """Frame pictures the catalog no longer names are deleted."""
    kept = {_frame_path(url).name for url in (_media_url((item.get('data') or {}).get('image'))
                                              for item in catalog.values() if item.get('slot') == 'frame') if url}
    try:
        stale = [path for path in data_places.family(FRAME_PREFIX, _data()) if path.name not in kept]
    except OSError:
        return
    for path in stale:
        try:
            path.unlink()
        except OSError:
            pass


def frame_picture(item, download: bool = True, timeout: float = 20) -> bytes | None:
    """The image of a frame item (WebP or PNG from the site), cached in
    `datas/` once downloaded; None without one, or on any failure (a frame is
    decoration, never an error). The leaderboard's podium asks with the
    portraits' shorter `timeout` (BOARD_PORTRAIT_TIMEOUT)."""
    data = item.get('data') if isinstance(item, dict) and item.get('slot') == 'frame' else None
    url = _media_url(data.get('image')) if isinstance(data, dict) else None
    if not url:
        return None
    path = _frame_path(url)
    try:
        cached = path.read_bytes()
        if 0 < len(cached) <= FRAME_LIMIT:
            return cached
    except OSError:
        pass
    if not download:
        return None
    try:
        raw = _picture(url, {'User-Agent': f'RetroRecomp/{__version__}'}, timeout, FRAME_LIMIT, FRAME_TYPES)
    except (OSError, http.client.IncompleteRead, ValueError):
        return None
    if raw is None:
        return None
    try:
        _write_bytes(path, raw)
    except OSError:
        pass
    return raw


# The leaderboard's podium shows its three players' public portraits (Arthur, 21 Nov 2026); the ranking rows show
# none, to spare the bandwidth. The board's entries name each portrait by its public path (`avatar`, '/avatars/<file>'
# or null); a new portrait gets a new file name, so a portrait is downloaded once and read from `datas/` after that,
# under that name. Small timeout and size limit; the most recently used BOARD_PORTRAIT_KEEP are kept.
BOARD_PORTRAIT_PREFIX = 'board-portrait-'
BOARD_PORTRAIT_LIMIT = 2 * 1024 * 1024
BOARD_PORTRAIT_TIMEOUT = 6
BOARD_PORTRAIT_KEEP = 12


def _board_portrait_path(value) -> tuple[str, Path] | None:
    """(url, cache file) of a board entry's public portrait; None for anything else than a file of the site's avatars."""
    url = _media_url(value)
    if not url or not url.startswith(service_url() + '/avatars/') or url.count('/') != service_url().count('/') + 2:
        return None
    return url, data_places.file(BOARD_PORTRAIT_PREFIX + url.rsplit('/', 1)[1], _data())


def board_portrait(value, download: bool = True) -> bytes | None:
    """The public portrait a board entry names (its `avatar`), from `datas/` once downloaded; None without one, on any
    failure, or (`download` false) when it is not cached yet. A portrait is decoration: never an error."""
    found = _board_portrait_path(value)
    if found is None:
        return None
    url, path = found
    try:
        cached = path.read_bytes()
        if 0 < len(cached) <= BOARD_PORTRAIT_LIMIT:
            try:
                os.utime(path)                      # most recently used: kept by the pruning
            except OSError:
                pass
            return cached
    except OSError:
        pass
    if not download:
        return None
    try:
        raw = _picture(url, {'User-Agent': f'RetroRecomp/{__version__}'}, BOARD_PORTRAIT_TIMEOUT, BOARD_PORTRAIT_LIMIT,
                       FRAME_TYPES)
    except (OSError, http.client.IncompleteRead, ValueError):
        return None
    if raw is None:
        return None
    try:
        _write_bytes(path, raw)
        _prune_board_portraits()
    except OSError:
        pass
    return raw


def _prune_board_portraits(keep: int = BOARD_PORTRAIT_KEEP) -> None:
    """Only the `keep` most recently used podium portraits stay in `datas/`."""
    try:
        files = sorted(data_places.family(BOARD_PORTRAIT_PREFIX, _data()), key=lambda p: p.stat().st_mtime,
                       reverse=True)
    except OSError:
        return
    for path in files[keep:]:
        try:
            path.unlink()
        except OSError:
            pass
