"""A file that comes with Retro-Recomp and is used only when it is whole: the free BIOSes (neogeo_neofree, gba_emibios). Original work: MIT."""
from __future__ import annotations

from functools import lru_cache
import hashlib
from pathlib import Path


def whole(name: str, sha256: str) -> Path | None:
    """The file `name` of the bundle, None when it is not there or is not the one of this SHA-256."""
    from .paths import ASSETS
    path = ASSETS / name
    try:
        found = path.stat()
    except OSError:
        return None
    return path if _is(str(path), found.st_size, found.st_mtime_ns, sha256) else None


@lru_cache(maxsize=8)
def _is(path: str, size: int, written: int, sha256: str) -> bool:
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest() == sha256
    except OSError:
        return False
