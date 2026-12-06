"""What the front-end view's parts share (front_end_view.py): the badge's timings, how many covers and pictures
are kept, the two shelves that are not consoles (favourites and search), the menu's notes, the GitHub limit of the
box-art searches and the rounded rectangle. Interface module: no game reads it."""

from __future__ import annotations


# The recompilations' ring of the strip (badge_tick): how often it turns and looks, the turn of each step, the tick's time.
BADGE_SPIN_MS, BADGE_IDLE_MS, BADGE_STEP, BADGE_DONE_S = 50, 400, 12, 3.0


def search_limit_returns() -> float | None:
    """When GitHub's hourly API limit, spent by the box-art searches, returns (epoch seconds), or None (cover_sources)."""
    from .artwork import GITHUB_API
    from .cover_sources import quota_returns
    return quota_returns(GITHUB_API)


KEEP_THUMBNAILS = 360        # covers kept scaled in memory (about 40 MB at the default size)
KEEP_PHOTOS = 160            # Tk pictures kept for the tiles drawn or just scrolled out


FAVORITES, SEARCH = 'favorites', 'search'
# Menu entries with a short note shown under the menu while they are chosen (the labels stay short).
MENU_NOTES = {'front_end_find_cover': 'front_end_only_note', 'front_end_find_covers': 'front_end_only_note',
              'front_end_find_by_title': 'front_end_only_note',
              'front_end_find_missing': 'front_end_only_note', 'front_end_refresh_cover': 'front_end_refresh_note'}


class Shelf:
    """An entry of the strip that is not a console: the favourites and the search, both over every console. It gives
    the strip what a console profile gives it (an id and a name)."""
    def __init__(self, id, name):
        self.id, self.name = id, name


def rounded(canvas, x0, y0, x1, y1, radius, **options):
    """A rectangle with round corners (one smoothed polygon)."""
    r = min(radius, (x1 - x0) / 2, (y1 - y0) / 2)
    points = (x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1, x0 + r, y1, x0, y1,
              x0, y1 - r, x0, y0 + r, x0, y0)
    return canvas.create_polygon(points, smooth=True, **options)
