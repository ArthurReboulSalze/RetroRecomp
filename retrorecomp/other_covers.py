"""A cover for a program of « Other » by its name, when the player asks for one: the sources of the machines' box art (artwork.resolve_cover), asked of
their PC games. Without an account, libretro's boxes of MS-DOS games only; a box-art account the player set in Options asks its service for the
Windows games. The name on the card is all that is sent."""
from __future__ import annotations

import threading

from . import artwork, cover_sources
from .cover_requests import clean_typed
from .cover_settings import load_settings
from .game_details import typed_input
from .other_programs import SYSTEM
from .paths import data_directory

LIBRETRO = 'libretro-thumbnails/DOS'
# « PC (Windows) » on each service, from their own platform lists.
SCREENSCRAPER, THEGAMESDB, IGDB = 138, 1, 'win'


def _known():
    """Their PC platforms, beside the machines': no profile of the registry names one."""
    artwork.REPOSITORIES.setdefault(SYSTEM, LIBRETRO)
    artwork._catalog_locks.setdefault(SYSTEM, threading.Lock())
    cover_sources.SS_SYSTEMS.setdefault(SYSTEM, SCREENSCRAPER)
    cover_sources.TGDB_SYSTEMS.setdefault(SYSTEM, THEGAMESDB)
    cover_sources.IGDB_SLUGS.setdefault(SYSTEM, IGDB)


def find(name) -> bytes | None:
    """The front cover of the game of this name, or None."""
    title = clean_typed(name)
    if not title:
        return None
    _known()
    cache = data_directory() / 'BoxArt' / SYSTEM
    settings = {**load_settings(), 'box_3d': False}
    cover = artwork.resolve_cover(typed_input(title, cache), title, cache, online=True, system_id=SYSTEM, settings=settings, emit=lambda _: None, boxes_only=True)
    return None if cover.get('style') in ('title', 'snapshot', 'box3d') else cover['data']
