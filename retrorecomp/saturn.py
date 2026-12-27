"""Sega Saturn input: the player's disc, read in place and never changed.

The game's identity (`SaturnInput.sha256`, the report's rom.sha256, the library key) is the digest of the disc as raw sectors
(`psx_disc.Disc.digest`, the common reader's): a CHD and the CUE/BIN set it was made from are the same game. It reads the whole disc, so it
is computed once, when the conversion asks for it. The BIOS is firmware, not part of the game: what the export depends on besides the disc
is the BIOS's hash (`saturn_bios.bios_identity`).
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from . import saturn_disc, saturn_tracks
from .core import ConversionError


def recognise(path: Path):
    """None: not a Saturn disc (left to the other machines). True: a Saturn disc. A string: a Saturn file that cannot be converted (why)."""
    path = Path(path)
    if path.suffix.lower() not in saturn_disc.EXTENSIONS:
        return None
    try:
        disc = saturn_disc.open_disc(path)
    except (saturn_tracks.LostTracks, saturn_disc.BadSheet) as error:
        return str(error)
    except (saturn_disc.DiscError, OSError, ValueError):
        return None
    try:
        reason = saturn_disc.refusal(disc)
        if reason is not None:
            return f'{path.name}: {reason.rstrip(".")}.'
        saturn_disc.identity(disc)
    except (saturn_disc.DiscError, OSError, ValueError):
        return None
    finally:
        disc.close()
    return True


@dataclass
class SaturnInput:
    path: Path
    size: int
    title: str
    identity: saturn_disc.DiscIdentity

    @cached_property
    def sha256(self) -> str:
        """The disc's digest (the whole disc is read once)."""
        disc = saturn_disc.open_disc(self.path)
        try:
            return disc.digest()
        finally:
            disc.close()

    @property
    def game_key(self) -> str:
        return self.sha256

    @property
    def region(self) -> str | None:
        return self.identity.header.video_mode

    def metadata(self) -> dict:
        return {'name': self.path.name, 'path': str(self.path), 'sha256': self.sha256, 'size': self.size,
                'format': self.identity.container, 'system': 'saturn', **self.identity.metadata()}


def read_input(path) -> SaturnInput:
    path = Path(path)
    try:
        identity = saturn_disc.describe(path)
        size = sum(file.stat().st_size for file in saturn_disc.files_of(path))
    except (saturn_disc.DiscError, OSError) as error:
        reason = str(error)
        raise ConversionError(reason if reason.startswith(f'{path.name}: ') else f'{path.name}: {reason}') from None
    return SaturnInput(path, size, identity.title or path.stem, identity)
