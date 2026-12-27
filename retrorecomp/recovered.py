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
    # The conversion reads the resolved path (batch.identify): a short (8.3) or linked %TEMP% must name the same file.
    return os.path.normcase(os.path.realpath(path))


def under(path, folder) -> bool:
    """Whether `path` names a file under `folder`, however either is spelled."""
    return bool(path) and _key(path).startswith(_key(folder) + os.sep)


def claim(path, value: Claim) -> None:
    _CLAIMS[_key(path)] = value


def has(path) -> bool:
    """Whether a claim stands under this path, asked before the file is read whole for `claimed`."""
    return bool(_CLAIMS) and _key(path) in _CLAIMS


def claimed(path, content_sha256: str) -> Claim | None:
    if not _CLAIMS:                 # nearly always: no question to the drive for the path's real name
        return None
    found = _CLAIMS.get(_key(path))
    return found if found is not None and found.content_sha256 == content_sha256 else None


def forget(folder) -> None:
    """Drop the claims of the files under a scratch folder that is being removed."""
    prefix = _key(folder) + os.sep
    for key in [k for k in list(_CLAIMS) if k.startswith(prefix)]:     # another game may claim meanwhile
        _CLAIMS.pop(key, None)
    from . import taken_keys
    taken_keys.forget(folder)
