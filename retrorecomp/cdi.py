"""Philips CD-i input: the player's disc, read in place and never changed (Retro-Recomp's own code, MIT).

The game's identity (`CdiInput.sha256`, the report's rom.sha256, the library key) is the digest of the disc as raw sectors
(`psx_disc.Disc.digest`, the common reader's): a CHD and the CUE/BIN set it was made from are the same game. It reads the whole disc,
so it is computed once, when the conversion asks for it. The player ROM is firmware, not part of the game: what the export depends on
besides the disc is the ROM's hash (`machine_identity`).
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
import hashlib
from pathlib import Path

from . import cdi_disc, cdi_rom
from .core import ConversionError


def recognise(path: Path):
    """None: not a CD-i disc (left to the other machines). True: a CD-i disc. A string: a CD-i file that cannot be converted (why)."""
    path = Path(path)
    if path.suffix.lower() not in cdi_disc.EXTENSIONS:
        return None
    try:
        disc = cdi_disc.open_disc(path)
    except (cdi_disc.DiscError, OSError, ValueError):
        return None
    try:
        reason = cdi_disc.refusal(disc)
        if reason is not None:
            return f'{path.name}: {reason}.'
        cdi_disc.identity(disc)
    except (cdi_disc.DiscError, OSError, ValueError):
        return None
    finally:
        disc.close()
    return True


@dataclass
class CdiInput:
    path: Path
    size: int
    title: str
    identity: cdi_disc.DiscIdentity

    @cached_property
    def sha256(self) -> str:
        """The disc's digest (the whole disc is read once)."""
        disc = cdi_disc.open_disc(self.path)
        try:
            return disc.digest()
        finally:
            disc.close()

    @property
    def game_key(self) -> str:
        return self.sha256

    @property
    def region(self) -> str | None:
        return None          # the label does not say: PAL or NTSC is an option of the machine (docs/CDI.md)

    def metadata(self) -> dict:
        return {'name': self.path.name, 'path': str(self.path), 'sha256': self.sha256, 'size': self.size,
                'format': self.identity.container, 'system': 'cdi', **self.identity.metadata()}


def read_input(path) -> CdiInput:
    path = Path(path)
    try:
        identity = cdi_disc.describe(path)
        size = sum(file.stat().st_size for file in cdi_disc.files_of(path))
    except cdi_disc.DiscError as error:
        raise ConversionError(f'{path.name}: {error}') from None
    return CdiInput(path, size, identity.title or path.stem, identity)


def player_rom(option, board: str | None = None) -> cdi_rom.PlayerRom | None:
    """The player's own ROM (a file, a ZIP or a folder in the option), or None when there is none: the conversion then refuses, no ROM
    is ever invented."""
    return cdi_rom.choose([Path(option)], board) if option else None


def machine_identity(option) -> str:
    """What the export depends on besides the disc: the player ROM chosen (its hash), or none."""
    rom = player_rom(option)
    tag = f'rom:{rom.sha256}' if rom else 'rom:none'
    return hashlib.sha256(b'rr-cdi-machine\0' + tag.encode()).hexdigest()
