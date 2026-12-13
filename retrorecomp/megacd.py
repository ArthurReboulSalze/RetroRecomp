"""Mega-CD input: the player's disc, read in place and never changed (Retro-Recomp's own code, MIT).

The game's identity (`MegaCdInput.sha256`, the report's rom.sha256, the library key) is the digest of the disc as raw sectors (`psx_disc.Disc.digest`,
the common reader's): a CHD and the CUE/BIN set it was made from are the same game. It reads the whole disc, so it is computed once, when the
conversion asks for it. The BIOS is firmware, not part of the game: what the export depends on besides the disc is the hash of the BIOS of the
disc's own zone (`machine_identity`).
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
import hashlib
from pathlib import Path

from . import megacd_bios, megacd_disc
from .core import ConversionError


def recognise(path: Path):
    """None: not a Mega-CD disc (left to the other machines). True: a Mega-CD disc. A string: a Mega-CD disc that cannot be converted (why)."""
    path = Path(path)
    if path.suffix.lower() not in megacd_disc.EXTENSIONS:
        return None
    try:
        identity = megacd_disc.describe(path)
    except (megacd_disc.DiscError, OSError, ValueError):
        return None
    if identity.zone is None:
        return (f'{path.name}: a Mega-CD disc whose zone is not known (security mark {identity.mark:02X}): the converter cannot choose its BIOS '
                'and its video standard.')
    return True


@dataclass
class MegaCdInput:
    path: Path
    size: int
    title: str
    identity: megacd_disc.DiscIdentity

    @cached_property
    def sha256(self) -> str:
        """The disc's digest (the whole disc is read once)."""
        disc = megacd_disc.open_disc(self.path)
        try:
            return disc.digest()
        finally:
            disc.close()

    @property
    def game_key(self) -> str:
        return self.sha256

    @property
    def zone(self) -> str:
        return self.identity.zone or ''

    @property
    def region(self) -> str:
        return self.zone

    def metadata(self) -> dict:
        return {'name': self.path.name, 'path': str(self.path), 'sha256': self.sha256, 'size': self.size,
                'format': self.identity.container, 'system': 'megacd', **self.identity.metadata()}


def read_input(path) -> MegaCdInput:
    path = Path(path)
    verdict = recognise(path)
    if isinstance(verdict, str):
        raise ConversionError(verdict)
    try:
        identity = megacd_disc.describe(path)
        size = sum(file.stat().st_size for file in megacd_disc.files_of(path))
    except (megacd_disc.DiscError, OSError) as error:       # OSError: the disc's file is gone or cannot be read
        raise ConversionError(f'{path.name}: {error}') from None
    # The name of the file, as for every machine whose header title is the game's own spelling of it.
    return MegaCdInput(path, size, path.stem, identity)


def video_mode(path) -> str:
    return megacd_disc.describe(Path(path)).video


def bios_for(item: MegaCdInput, option) -> megacd_bios.Bios:
    """The player's BIOS of the disc's own zone. Refused with the reason when there is none: no BIOS is ever invented, and one of another zone
    is not used in its place (that BIOS refuses the console)."""
    zone = megacd_disc.NAMES[item.zone]
    if not option:
        raise ConversionError(f'{item.path.name} is a {zone} disc: it needs your own {zone} Mega-CD BIOS (Options, Mega-CD).')
    try:
        chosen = megacd_bios.choose(option, item.zone)
    except (megacd_bios.BiosError, OSError) as error:
        raise ConversionError(str(error)) from None
    if chosen is None:
        raise ConversionError(f'{item.path.name} is a {zone} disc and no {zone} Mega-CD BIOS was given: the converter needs the BIOS of the '
                              "disc's own zone.")
    if megacd_bios.first_model(chosen):
        # The sentence is i18n's megacd_jp_needs_mega_cd_2, translated where it is shown (LOG_SENTENCES).
        raise ConversionError(f'{item.path.name} ({chosen.path.name}, {chosen.known.version}): '
                              'Japanese discs need a Mega-CD 2 BIOS (2.00 or later).')
    return chosen


def machine_identity(item, option) -> str:
    """What the export depends on besides the disc: the BIOS chosen (its hash), or none."""
    try:
        disc = item if isinstance(item, MegaCdInput) else read_input(item.path)
        tag = f'bios:{bios_for(disc, option).sha256}'
    except ConversionError:
        tag = 'bios:none'
    return hashlib.sha256(b'rr-megacd-machine\0' + tag.encode()).hexdigest()
