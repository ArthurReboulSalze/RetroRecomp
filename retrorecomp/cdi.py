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
    """None: not a CD-i disc (left to the other machines). True: a CD-i disc. A cdi_disc.Refusal: a CD-i file that cannot be converted
    (why)."""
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
            return cdi_disc.Refusal(reason.key, f'{path.name}: {reason}.')
        cdi_disc.identity(disc)
    except (cdi_disc.DiscError, OSError, ValueError):
        return None
    finally:
        disc.close()
    return True


def set_members(path: Path) -> list[Path]:
    """The discs of a playlist, in order (a player's own M3U, or the one the queue writes for the discs of one game:
    rom_sources.disk_sets). A zipped disc is read as its sheet unpacked."""
    from .disc_zip import disc_path
    return [disc_path(member) for member in cdi_disc.psx_disc.read_m3u(path)]


def _why_not(path: Path) -> str:
    """The reason the reader has against a disc `recognise` did not claim."""
    try:
        disc = cdi_disc.open_disc(path)
        try:
            cdi_disc.identity(disc)
        finally:
            disc.close()
    except (cdi_disc.DiscError, OSError, ValueError) as error:
        return str(error).removeprefix(f'{path.name}: ')
    return 'not a CD-i disc'


def recognise_set(path: Path, *, marked: bool = False):
    """`recognise` for the discs of one game: None when none of them is a CD-i disc (a playlist the queue did not write for the CD-i),
    True when all are, else the refusal of the set, which names the first disc at fault: a disc of a CD-i game never ends as unknown."""
    try:
        members = set_members(path)
    except (cdi_disc.DiscError, OSError, ValueError) as error:
        return cdi_disc.Refusal('cdi_set', f'{error}.') if marked else None
    verdicts = [recognise(member) for member in members]
    if not marked and all(verdict is None for verdict in verdicts):
        return None
    for number, (member, verdict) in enumerate(zip(members, verdicts), 1):
        if verdict is None:
            return cdi_disc.Refusal('cdi_set', f'Disc {number} of {len(members)}, {member.name}: {_why_not(member)}.')
        if verdict is not True:
            return cdi_disc.Refusal(verdict.key, f'Disc {number} of {len(members)}, {verdict}')
    return True


@dataclass
class CdiInput:
    path: Path
    size: int
    title: str
    identity: cdi_disc.DiscIdentity
    discs: int = 1           # the discs of the game; `path` is the first, the only one a converted game holds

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
    """The disc of a file; of a set of discs (an M3U), the first one, which alone goes into the game: changing disc is not built."""
    path = Path(path)
    discs = 1
    if path.suffix.lower() == '.m3u':
        verdict = recognise_set(path, marked=True)
        if verdict is not True:
            raise ConversionError(str(verdict))
        members = set_members(path)
        path, discs = members[0], len(members)
    try:
        identity = cdi_disc.describe(path)
        size = sum(file.stat().st_size for file in cdi_disc.files_of(path))
    except (cdi_disc.DiscError, OSError) as error:
        raise ConversionError(f'{path.name}: {error}') from None
    return CdiInput(path, size, identity.title or path.stem, identity, discs)


def player_rom(option) -> cdi_rom.PlayerRom | None:
    """The player's own ROM (a file, a ZIP or a folder in the option), or None when there is none: the conversion then refuses, no ROM
    is ever invented."""
    return cdi_rom.choose([Path(option)]) if option else None


def machine_identity(option) -> str:
    """What the export depends on besides the disc: the player ROM chosen (its hash), or none."""
    rom = player_rom(option)
    tag = f'rom:{rom.sha256}' if rom else 'rom:none'
    return hashlib.sha256(b'rr-cdi-machine\0' + tag.encode()).hexdigest()
