"""Sega Saturn BIOS: the player's own file, read in place and checked by its SHA-256 (private branch).

Only MPR-17933 (North America, BIOS 1.01) starts games for now: the engine's direct boot knows that image's layout. Any other file is
refused with a sentence that names the BIOS that works (`i18n` key `saturn_bios_needed`, translated at display time).
"""
from __future__ import annotations

import hashlib
from pathlib import Path

BIOS_BYTES = 512 * 1024
MPR_17933 = '96e106f740ab448cf89f0dd49dfbac7fe5391cb6bd6e14ad5e3061c13330266f'
SUPPORTED = {MPR_17933: 'MPR-17933 (North America, BIOS 1.01)'}
# The refusal, word for word the English of `saturn_bios_needed` in retrorecomp/i18n.py (it is translated from this text).
NEEDED = 'This BIOS cannot start Saturn games yet. Use MPR-17933, the North American BIOS 1.01 (a 512 KiB file).'


class SaturnBiosError(ValueError):
    """A file that is not a BIOS the Saturn conversion can use."""


def identify(path) -> tuple[str, str] | None:
    """(name, SHA-256) of a supported BIOS, else None. Reads only a file of the BIOS's size."""
    path = Path(path)
    try:
        if not path.is_file() or path.stat().st_size != BIOS_BYTES:
            return None
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None
    name = SUPPORTED.get(digest)
    return (name, digest) if name else None


def find(value) -> tuple[Path, str, str]:
    """The supported BIOS of a file or a folder: (path, name, SHA-256). A refusal names the BIOS that works."""
    path = Path(value)
    candidates = sorted(p for p in path.iterdir() if p.is_file()) if path.is_dir() else [path]
    for candidate in candidates:
        found = identify(candidate)
        if found:
            return candidate, found[0], found[1]
    raise SaturnBiosError(f'{path.name}: {NEEDED}')


def bios_identity(value) -> str:
    """What a game's identity holds of the BIOS: its SHA-256 when it is supported, never the path it was read from."""
    if not value:
        return ''
    try:
        return find(value)[2]
    except (SaturnBiosError, OSError):
        return 'unsupported'
