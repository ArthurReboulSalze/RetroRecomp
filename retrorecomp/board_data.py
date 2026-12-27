"""The leaderboard's data without an interface: where a board entry's portrait and shop frame are, and the loader that reads
a kept board, the fresh one and the podium's pictures (board_messages). Shared by the Tk window (gui_leaderboard.py) and the
bridge of the Rust interface (ui_bridge_online.py), which draw them each their own way."""
from __future__ import annotations

import re

import time

from . import online
from .game_logs import swallowed

# What the first three bought in the site's shop shows on their portraits too, as on the site's podium (Arthur, 21 Nov
# 2026): the frame they equip, in a box FRAMED_BOX times the portrait's width (the site's 124 / 88), the portrait inside
# it at the frame's hole (hole x box x 1.04, the site's rule), and the portrait animation they equip (the `hover` slot,
# HOVER_EFFECTS), played while the pointer is on the player. A frame's picture is the shop's own (online.frame_picture:
# the corner's cache in datas/, 1 MB at most), downloaded for the first three only, with the portraits' short timeout;
# the podium's map of pictures holds it under FRAME_KEY + the item's id.
FRAMED_BOX = 1.4
FRAME_KEY = 'frame:'


# Where a board entry names its portrait on the site: the uploaded one (`avatar`), else the one the site generates for a
# player who uploaded none (`avatar_generated`, asked of the site on 21 Nov 2026; absent until the site serves it). The
# converter never draws a generated portrait itself (Arthur, 21 Nov 2026): without either, the quiet silhouette.
PORTRAIT_FIELDS = ('avatar', 'avatar_generated')


def portrait_path(entry):
    """The public path of an entry's portrait on the site, or None."""
    for field in PORTRAIT_FIELDS:
        value = entry.get(field)
        if isinstance(value, str) and value:
            return value
    return None


def podium_paths(entries):
    """The public portraits of the first three (portrait_path), the only ones downloaded; none for the rows."""
    return [path for path in (portrait_path(entry) for entry in entries[:3]) if path]


def podium_frame(entry, catalog):
    """The frame item an entry equips, when the catalog can draw it (a picture and a usable hole); None otherwise."""
    item = online.looks(catalog, online.equipped(entry))['frame']
    data = item.get('data') if isinstance(item, dict) else None
    if not isinstance(data, dict) or not data.get('image') or not usable_hole(data.get('hole')):
        return None
    return item


def usable_hole(hole) -> bool:
    """A frame's hole the portrait can sit in (gui_drawing.frame_side's bounds: 0.2 to 1 of the frame)."""
    try:
        return 0.2 <= float(hole) <= 1.0
    except (TypeError, ValueError):
        return False


def _numbers(value, count) -> bool:
    return (isinstance(value, list) and len(value) == count
            and all(isinstance(one, (int, float)) and not isinstance(one, bool) for one in value))


def frame_fit(data) -> dict:
    """Where a frame item holds the portrait: its `hole`, and, when the site serves one, `fit` = [diameter, x, y] of the
    portrait's circle in fractions of the frame's side (the diameter already kept within the item's `disc`)."""
    view = {'hole': data.get('hole')}
    fit = data.get('fit')
    if _numbers(fit, 3) and 0.2 <= fit[0] <= 1 and max(abs(fit[1]), abs(fit[2])) <= 0.5:
        disc = data.get('disc')
        size = min(fit[0], disc) if isinstance(disc, (int, float)) and 0.2 <= disc <= 1 else fit[0]
        view['fit'] = [size, fit[1], fit[2]]
    return view


# A shop portrait worn reaches the site's clients under its item's name.
_SHOP_PORTRAIT = re.compile(r'/avatars/p-([^/?#]+)\.webp(?:[?#]|$)')


def portrait_shift(catalog, url):
    """[x, y] of a shop portrait's `shift` (which point of the picture sits in the circle's middle), or None."""
    match = _SHOP_PORTRAIT.search(url) if isinstance(url, str) else None
    item = catalog.get(match[1]) if match and isinstance(catalog, dict) else None
    data = item.get('data') if isinstance(item, dict) else None
    shift = data.get('shift') if isinstance(data, dict) else None
    return shift if _numbers(shift, 2) and max(abs(one) for one in shift) <= 0.1 else None


def podium_frames(entries, catalog):
    """{FRAME_KEY + id: item} of the frames the first three equip (podium_frame), the only frames downloaded."""
    return {FRAME_KEY + item['id']: item for item in (podium_frame(entry, catalog) for entry in entries[:3]) if item}


def podium_frame_bytes(item, download):
    """online.frame_picture with the portraits' timeout, never raising: a frame is decoration."""
    try:
        return online.frame_picture(item, download=download, timeout=online.BOARD_PORTRAIT_TIMEOUT)
    except Exception as error:
        swallowed('podium frame', error, online.ServiceConnectionError, online.ServiceError)
        return None


def framed_face(box, hole):
    """The portrait's diameter inside a frame `box` px wide with that `hole` (the site's rule: hole x box x 1.04)."""
    return round(float(hole) * box * 1.04)


def board_date(when) -> str:
    """When a kept board was fetched, in this PC's time: figures alone, read the same in every language."""
    return time.strftime('%Y-%m-%d %H:%M', time.localtime(when))


def podium_portrait_bytes(path, download):
    """online.board_portrait, never raising: a portrait is decoration."""
    try:
        return online.board_portrait(path, download=download)
    except Exception as error:
        swallowed('podium portrait', error, online.ServiceConnectionError, online.ServiceError)
        return None


def board_messages(period, online_message):
    """What the leaderboard's loader sends the window, in order (run in a thread, no Tk call):
    ('kept', (board, when, shop), {path: portrait}) at once when a board is kept in datas/ (online.kept_board), with no
    request at all; then, when the service cannot give the fresh one, ('stale', when) and nothing more. Otherwise
    ('board', (answer, error, shop), {path: portrait}), with the podium's portraits already in datas/, then, only
    when some are not, ('portraits', {path: portrait}) once they are downloaded: the board never waits for a picture,
    and a podium player without a portrait (or a failed download) keeps the quiet fallback. The frames the first three
    equip come the same way, under FRAME_KEY + their id (a frame not there yet: the medal's ring). The shop's catalog
    comes from its cache (refreshed every 30 minutes at most)."""
    def picture(key, download):
        return podium_frame_bytes(frames[key], download) if key in frames else podium_portrait_bytes(key, download)
    kept = online.kept_board(period)
    if kept:
        shop, entries = online.cached_shop(), kept[0]['entries']
        frames = podium_frames(entries, shop)
        held = {key: picture(key, False) for key in [*podium_paths(entries), *frames]}
        yield 'kept', (*kept, shop), {key: raw for key, raw in held.items() if raw}
    try:
        board = online.board(period)
    except (online.ServiceError, online.ServiceConnectionError) as exc:
        if kept:
            yield 'stale', kept[1]
        else:
            yield 'board', (None, online_message(exc), {}), {}
        return
    try:
        shop = online.shop()
    except Exception:
        shop = {}
    entries = board.get('entries', [])
    frames = podium_frames(entries, shop)
    known = {key: picture(key, False) for key in [*podium_paths(entries), *frames]}
    yield 'board', (board, None, shop), {key: raw for key, raw in known.items() if raw}
    missing = [key for key, raw in known.items() if raw is None]
    if missing:
        found = {key: picture(key, True) for key in missing}
        yield 'portraits', {key: raw for key, raw in found.items() if raw}
