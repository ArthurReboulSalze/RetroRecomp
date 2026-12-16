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


def _readable(path: Path) -> bool:
    """Whether the disc opens at all, whatever it is."""
    try:
        cdi_disc.open_disc(path).close()
    except (cdi_disc.DiscError, OSError, ValueError):
        return False
    return True


def claims_set(paths) -> bool:
    """Whether the numbered discs of one name (in their order) are one CD-i game. Not when one of them is a readable disc of another
    machine, nor when the first is a CD-i disc that cannot be converted while a later one can: then each is queued on its own, as
    before. An unreadable disc does not undo the set: alone, it would name no machine. Another machine's set costs one disc opened."""
    verdicts = []
    for path in paths:
        verdict = recognise(path)
        if verdict is None and _readable(path):
            return False
        verdicts.append(verdict)
    if not verdicts or all(verdict is None for verdict in verdicts):
        return False
    return verdicts[0] is None or verdicts[0] is True or True not in verdicts


def recognise_set(path: Path, *, marked: bool = False):
    """`recognise` for the discs of one game, decided by the first, the only one a converted game holds: True when it can be converted
    (whatever the others are), else its refusal, which names it. None when no disc is a CD-i disc (a playlist the queue did not write
    for the CD-i)."""
    try:
        members = set_members(path)
    except (cdi_disc.DiscError, OSError, ValueError) as error:
        return cdi_disc.Refusal('cdi_set', f'{error}.') if marked else None
    verdict = recognise(members[0])
    if verdict is True:
        return True
    if verdict is not None:
        return cdi_disc.Refusal(verdict.key, f'Disc 1 of {len(members)}, {verdict}')
    if not marked and all(recognise(member) is None for member in members[1:]):
        return None
    return cdi_disc.Refusal('cdi_set', f'Disc 1 of {len(members)}, {members[0].name}: {_why_not(members[0])}.')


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
