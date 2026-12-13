"""The identity of a source rebuilt from a game's own export (rom_from_export), for this process only.

An archive cannot be rebuilt byte for byte (a ZIP of floppy images, a WHDLoad LHA): once every piece read back from the export
matched what the game records, the rebuilt file stands for the original. It is claimed here under its path and its own digest, so
the machine's reader gives it the game's original identity: paths, covers, saves and the library still recognise the game. A claim
lives in memory, is dropped with the scratch folder, and holds for no other file or content.
"""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path


@dataclass(frozen=True)
class Claim:
    content_sha256: str         # the rebuilt file's own digest
    identity: str               # the game's recorded identity
    archive_sha256: str = ''    # the original archive's digest, for one game of an archive of several (Amiga)
    variant: str = ''           # that game's name in it
    slave: str = ''             # the WHDLoad slave to take


_CLAIMS: dict[str, Claim] = {}


def _key(path) -> str:
    return os.path.normcase(os.path.abspath(path))


def claim(path, value: Claim) -> None:
    _CLAIMS[_key(path)] = value


def claimed(path, content_sha256: str) -> Claim | None:
    found = _CLAIMS.get(_key(path))
    return found if found is not None and found.content_sha256 == content_sha256 else None


def forget(folder) -> None:
    """Drop the claims of the files under a scratch folder that is being removed."""
    prefix = _key(folder) + os.sep
    for key in [k for k in _CLAIMS if k.startswith(prefix)]:
        _CLAIMS.pop(key, None)
