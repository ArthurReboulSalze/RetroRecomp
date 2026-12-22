"""Amiga CD32 input: the player's disc, read in place and never changed (Retro-Recomp's own code, MIT).

The game's identity (`Cd32Input.sha256`) is the digest of the disc's tracks (`psx_disc.Disc.digest`, the common reader's): a CHD and the
CUE and BIN set it was made from are the same game. A dump of 2,048-byte sectors has another digest than a raw dump of the same disc:
what it left out cannot be hashed. It reads the whole disc, so it is computed once, when it is asked for.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from . import amiga_cd32_disc
from .core import ConversionError


def recognise(path: Path):
    """None: not a CD32 disc (left to the other machines). True: a CD32 disc. A string: a Commodore disc that is not taken (why)."""
    path = Path(path)
    if path.suffix.lower() not in amiga_cd32_disc.EXTENSIONS:
        return None
    try:
        disc = amiga_cd32_disc.open_disc(path)
    except (OSError, ValueError):
        return None
    try:
        if amiga_cd32_disc.label(disc) is None:
            return None
        reason = amiga_cd32_disc.refusal(disc)
        return True if reason is None else f'{path.name}: {reason}.'
    except (OSError, ValueError):
        return None
    finally:
        disc.close()


@dataclass
class Cd32Input:
    path: Path
    size: int
    title: str
    identity: amiga_cd32_disc.DiscIdentity

    @cached_property
    def sha256(self) -> str:
        """The disc's digest (the whole disc is read once)."""
        disc = amiga_cd32_disc.open_disc(self.path)
        try:
            return disc.digest()
        finally:
            disc.close()

    @property
    def game_key(self) -> str:
        return self.sha256

    def metadata(self) -> dict:
        return {'name': self.path.name, 'path': str(self.path), 'sha256': self.sha256, 'size': self.size,
                'format': self.identity.container, 'system': 'cd32', **self.identity.metadata()}


def read_input(path) -> Cd32Input:
    path = Path(path)
    try:
        identity = amiga_cd32_disc.describe(path)
        size = sum(file.stat().st_size for file in amiga_cd32_disc.files_of(path))
    except (amiga_cd32_disc.DiscError, OSError) as error:
        raise ConversionError(f'{path.name}: {error}') from None
    return Cd32Input(path, size, identity.title or path.stem, identity)
