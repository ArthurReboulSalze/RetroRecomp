"""The box-art cache (Options › Disk space): one size, chosen by the player, for the two folders of pictures the window shows.

- `ui-thumbnails/`: the services' PNGs of at most 512 px a side (ui_bridge_games.thumbnail), THUMBNAILS_SHARE of the size;
- `wall-covers/`: the window's covers scaled to the front-end's slots (gui/src/cover_cache.rs), the rest.

The split follows the measured sizes: a thumbnail about 250 KB, a scaled cover (its slot's picture and the chosen one's) about
170 KB at the window's usual size, so both folders hold about as many covers. Full, each loses its least recently used
pictures first. Presentation only: no converter and no game reads either folder."""
from __future__ import annotations

import math
from pathlib import Path
import threading

from .paths import data_directory, load_preferences

PREFERENCE = 'box_art_cache_mb'
# The window's copy: gui/src/cover_cache.rs (DEFAULT_MB, LEAST_MB, MOST_MB, THUMBNAILS_SHARE, FOLDER, THUMBNAILS).
DEFAULT_MB = 1024
LEAST_MB, MOST_MB = 128, 4096
THUMBNAILS = 'ui-thumbnails'
COVERS = 'wall-covers'
THUMBNAILS_SHARE = 0.6
TRIM = 0.9                  # trimmed down to this share of the bound, so that a full folder is not sorted at each new picture
# A cover's bytes in each folder before anything is measured (Arthur's library, 15 December 2026).
THUMBNAIL_BYTES, COVER_BYTES = 256 << 10, 170 << 10

_lock = threading.Lock()
_counted: dict[Path, int] = {}      # each folder's bytes as last counted: a new thumbnail does not list the folder
_unmeasured: dict[Path, int] = {}   # added here since: past a tenth of the share, the folder is listed again (another instance)
_chosen_mb: int | None = None


def chosen(value) -> int:
    """The size a saved value stands for: a number of 1 or more, whole MB within the bounds; anything else (none, 0, less,
    text, a boolean) the default. The window has the same rule and bounds (gui/src/cover_cache.rs, tied by
    tests/test_bridge_games.py): it reads the size before the services answer."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 1:
        return DEFAULT_MB
    return min(MOST_MB, max(LEAST_MB, int(value)))


def chosen_mb(saved: dict | None = None) -> int:
    """The size chosen, in MB."""
    return chosen((saved if saved is not None else load_preferences()).get(PREFERENCE))


def thumbnails_limit() -> int:
    """The thumbnails' share of the size, in bytes (the preference read once, then as Options save it)."""
    global _chosen_mb
    if _chosen_mb is None:
        _chosen_mb = chosen_mb()
    return int((_chosen_mb << 20) * THUMBNAILS_SHARE)


def _pictures(folder: Path, pattern: str) -> list[tuple[float, int, Path]]:
    pictures = []
    for item in folder.glob(pattern):
        try:
            info = item.stat()
        except OSError:
            continue
        pictures.append((info.st_mtime, info.st_size, item))
    return pictures


def _trim(folder: Path, limit: int) -> int:
    """Remove the least recently used thumbnails while the folder is over `limit`; its bytes after."""
    pictures = sorted(_pictures(folder, '*.png'), key=lambda entry: entry[0])
    total = sum(size for _, size, _ in pictures)
    if total <= limit:
        return total
    for _, size, old in pictures:
        if total <= limit * TRIM:
            break
        try:
            old.unlink()
            total -= size
        except OSError:
            pass
    return total


def thumbnail_added(folder: Path, added: int) -> None:
    """Count a new thumbnail; over the thumbnails' share, the least recently used go (a thumbnail read is marked used)."""
    limit = thumbnails_limit()
    with _lock:
        total, unmeasured = _counted.get(folder), _unmeasured.get(folder, 0) + added
        if total is None or unmeasured > limit // 10:
            total, unmeasured = sum(size for _, size, _ in _pictures(folder, '*.png')), 0
        else:
            total += added
        if total > limit:
            total, unmeasured = _trim(folder, limit), 0       # _trim lists the folder again before removing anything
        _counted[folder], _unmeasured[folder] = total, unmeasured


def choose(mb: int) -> None:
    """The size saved in Options: lowered, the thumbnails over their new share go now (the caller runs this off the
    requests' thread; the window trims its own folder on its decoder's thread)."""
    global _chosen_mb
    _chosen_mb = chosen(mb)
    folder = data_directory() / THUMBNAILS
    with _lock:
        _counted[folder], _unmeasured[folder] = _trim(folder, thumbnails_limit()), 0


def measure() -> dict:
    """The space used now, and a cover's bytes in each folder (measured, else the usual ones) with the thumbnails' share: the
    window says from them how many covers the size it shows holds."""
    data = data_directory()
    thumbnails = _pictures(data / THUMBNAILS, '*.png')
    covers = _pictures(data / COVERS, '*.cover')
    each = lambda pictures, usual: sum(size for _, size, _ in pictures) // len(pictures) if pictures else usual
    return {'used': sum(size for _, size, _ in thumbnails + covers), 'thumbnail_each': each(thumbnails, THUMBNAIL_BYTES),
            'cover_each': each(covers, COVER_BYTES), 'share': THUMBNAILS_SHARE}


def clear() -> int:
    """Remove both folders' pictures (the player confirmed): the bytes freed. They are made again as covers are shown."""
    data = data_directory()
    freed = 0
    with _lock:
        for folder, pattern in ((data / THUMBNAILS, '*.png'), (data / COVERS, '*.cover')):
            for _, size, item in _pictures(folder, pattern):
                try:
                    item.unlink()
                    freed += size
                except OSError:
                    pass
            _counted.pop(folder, None)
    return freed

