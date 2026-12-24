"""Sony PlayStation input: the player's disc, read in place and never changed (Retro-Recomp's own code, MIT).

The game's identity (`PsxInput.sha256`, the report's rom.sha256, the library key) is the digest of the disc as raw sectors
(psx_disc.Disc.digest): two containers of the same dump (an EBOOT and a CUE/BIN) are the same game. A multi-disc game (an EBOOT
holding several discs, or a playlist) is one game whose identity covers every disc in order. The digest reads the whole disc, so it
is computed once, when the conversion asks for it.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
import hashlib
import os
from pathlib import Path

from . import psx_bios, psx_disc
from .core import ConversionError
from .paths import ASSETS

# A file of one of these extensions that is not a PlayStation disc is left to the other machines (None from `recognise`); an
# EBOOT is only ever a PlayStation (or a PSP) file, so its refusal is said.
OWN_EXTENSIONS = ('.pbp',)


def converter_available() -> bool:
    """True when this installation carries the PlayStation converter's own native files (the profile is offered only then).
    Native files only: a frozen converter keeps its Python modules inside the executable, never as .py files."""
    return all((ASSETS / name).is_file() for name in (
        'native/psx_machine/CMakeLists.txt', 'native/psx_machine/psx_session.c', 'native/hostkit/adapters/rrhk_psx.c'))


def described_by_sheet(path: Path) -> Path | None:
    """The CUE or CloneCD sheet beside a .bin/.img that names it (the sheet is the disc; the image is one of its files)."""
    path = Path(path)
    if path.suffix.lower() not in ('.bin', '.img'):
        return None
    for sheet in path.parent.iterdir():
        if sheet.suffix.lower() not in ('.cue', '.ccd') or not sheet.is_file():
            continue
        if sheet.suffix.lower() == '.ccd':
            if sheet.stem.lower() == path.stem.lower():
                return sheet
            continue
        try:
            disc = psx_disc.read_cue(sheet)
        except (psx_disc.DiscError, OSError, ValueError):
            continue
        try:
            if any(Path(s.path).resolve() == path.resolve() for s in disc.sources):
                return sheet
        finally:
            disc.close()
    return None


def recognise(path: Path):
    """None: not a PlayStation disc. True: a PlayStation disc. A string: a PlayStation file that cannot be converted (why)."""
    path = playable(path)
    suffix = path.suffix.lower()
    sheet = described_by_sheet(path)
    if sheet is not None:
        try:
            psx_disc.describe(sheet)
        except (psx_disc.DiscError, OSError, ValueError):
            return None
        return f'{path.name} is a file of {sheet.name}: convert the sheet.'
    try:
        identities = psx_disc.describe(path)
    except psx_disc.DiscError as error:
        return f'{path.name}: {error}' if suffix in OWN_EXTENSIONS else None
    except (OSError, ValueError):
        return None
    if not all(i.system_id.upper().startswith('PLAYSTATION') for i in identities):
        return f'{path.name} is not a PlayStation disc.' if suffix in OWN_EXTENSIONS else None
    if suffix == '.m3u' and len({i.region for i in identities}) > 1:
        return f'{path.name}: its discs are of different regions.'
    return True


def claims_set(paths) -> bool:
    """Whether the numbered discs of one name (in their order) are one PlayStation game: every one a PlayStation disc of one disc (an
    EBOOT of several is a game already), of one region. Otherwise each is queued on its own, as before. Each disc's volume is read, not
    the whole disc."""
    from .disc_zip import disc_path, sheet_in
    regions = set()
    for path in paths:
        try:
            if Path(path).suffix.lower() == '.zip' and not sheet_in(path):
                return False                     # another machine's ZIP: nothing is unpacked for it
            disc = Path(disc_path(path))
            if psx_disc.disc_count(disc) != 1 or recognise(disc) is not True:
                return False
            regions |= {identity.region for identity in psx_disc.describe(disc)}
        except Exception:                        # a claim is a yes or a no: a damaged disc costs its set, never the drop
            return False
    return len(regions) == 1


def playable(path) -> Path:
    """The file the disc reader opens for a playlist that names ZIPs (each discs of a game in its own ZIP): the same playlist with each
    ZIP's unpacked sheet (disc_zip), written under datas; any other file as it is. The identity is the discs', never the playlist's path."""
    path = Path(path)
    if path.suffix.lower() != '.m3u':
        return path
    try:
        lines = path.read_bytes()[:1 << 16].decode('utf-8', errors='replace').splitlines()
    except OSError:
        return path
    if not any(line.strip().lower().endswith('.zip') and not line.strip().startswith('#') for line in lines):
        return path
    from .disc_zip import disc_path
    from .paths import data_directory
    out = []
    for line in (line.strip() for line in lines):
        if line and not line.startswith('#'):
            member = Path(line) if Path(line).is_absolute() else path.parent / line     # the written list lives elsewhere
            line = str(Path(disc_path(member)).resolve()) if line.lower().endswith('.zip') and member.is_file() else str(member)
        out.append(line)
    key = hashlib.sha256(os.path.normcase(str(path.resolve())).encode('utf-8')).hexdigest()[:16]
    target = data_directory() / 'psx-sets' / 'unzipped' / key / path.name
    text = '\n'.join(out) + '\n'
    try:
        if target.read_text(encoding='utf-8') == text:
            return target
    except (OSError, ValueError):
        pass
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + '.tmp')
    temporary.write_text(text, encoding='utf-8', newline='\n')
    os.replace(temporary, target)
    return target


@dataclass
class PsxInput:
    path: Path
    size: int
    title: str
    discs: tuple            # psx_disc.DiscIdentity per disc

    @cached_property
    def disc_digests(self) -> tuple[str, ...]:
        """Each disc's psx_disc digest, in order (read once: each reads the whole disc)."""
        out = []
        for index in range(len(self.discs)):
            disc = psx_disc.open_disc(self.path, index)
            try:
                out.append(disc.digest())
            finally:
                disc.close()
        return tuple(out)

    @cached_property
    def sha256(self) -> str:
        """The digest of every disc in order (each disc's psx_disc digest): `game_key` of those digests."""
        return game_key(self.disc_digests)

    @property
    def game_key(self) -> str:
        return self.sha256

    @property
    def region(self) -> str | None:
        return self.discs[0].region

    @property
    def serial(self) -> str | None:
        return self.discs[0].serial

    @property
    def earlier_games(self) -> tuple[str, ...]:
        """Each disc alone as a game, in disc order (one exe per disc, as a conversion before 1.15.7 made of separate disc files): the
        identities that link such exports to this game (earlier_exports, psx_cards). Empty for a game of one disc."""
        return tuple(game_key((digest,)) for digest in self.disc_digests) if len(self.discs) > 1 else ()

    def metadata(self) -> dict:
        return {'name': self.path.name, 'path': str(self.path), 'sha256': self.sha256, 'size': self.size,
                'format': self.discs[0].container, 'serial': self.serial, 'region': self.region,
                'discs': [d.metadata() for d in self.discs],
                **({'disc_games': list(self.earlier_games)} if self.earlier_games else {})}


def game_key(digests) -> str:
    """The game's identity from its discs' digests in order (a shared record states them, so a reader checks the key from it)."""
    h = hashlib.sha256(b'rr-psx-game\0')
    for digest in digests:
        h.update(digest.encode() + b'\0')
    return h.hexdigest()


def read_input(path) -> PsxInput:
    path = playable(path)
    try:
        identities = tuple(psx_disc.describe(path))
    except psx_disc.DiscError as error:
        raise ConversionError(f'{path.name}: {error}') from None
    if not identities:
        raise ConversionError(f'{path.name}: no disc.')
    if len({d.region for d in identities}) > 1:
        raise ConversionError(f'{path.name}: its discs are of different regions.')
    size = sum(p.stat().st_size for p in {Path(path)} | set(_files(path)))
    title = path.stem
    return PsxInput(path, size, title, identities)


def _files(path: Path) -> list[Path]:
    """Every file a disc reads (the sheet's images, a playlist's discs), for the size of the input."""
    out = []
    for index in range(psx_disc.disc_count(path)):
        disc = psx_disc.open_disc(path, index)
        try:
            out += [Path(s.path) for s in disc.sources]
        finally:
            disc.close()
    return out


def video_mode(path) -> str:
    try:
        region = psx_disc.describe(playable(path))[0].region
    except (psx_disc.DiscError, OSError, ValueError):
        return 'ntsc'
    return 'pal' if region == 'pal' else 'ntsc'


def bios_for(item, bios_option) -> psx_bios.Bios | None:
    """The player's BIOS for this disc (a file or a folder in the option), or None: the game then runs on OpenBIOS.

    `item` is the conversion's input or the batch's item (which knows only the disc's path)."""
    if not bios_option:
        return None
    region = getattr(item, 'region', None)
    if region is None:
        try:
            region = psx_disc.describe(Path(item.path))[0].region
        except (psx_disc.DiscError, OSError, ValueError):
            region = None
    # A region the disc does not say (no licence text, no known serial): the machine runs it as NTSC-U (Beetle's default region), so the
    # BIOS is that region's too; any other region's BIOS stops such a game after its logo (Arthur's black screen, 21 December 2026, was
    # looked at for this).
    return psx_bios.choose([Path(bios_option)], region or UNREAD_REGION)


# The region the machine gives a disc whose region cannot be read (Beetle's psx.region_default: "auto" is NTSC-U).
UNREAD_REGION = 'ntsc-u'


def machine_identity(item: PsxInput, bios_option) -> str:
    """What the export depends on besides the disc: the BIOS chosen for it (its hash), or the free BIOS."""
    bios = bios_for(item, bios_option)
    tag = f'bios:{bios.sha256}' if bios else 'bios:openbios'
    return hashlib.sha256(b'rr-psx-machine\0' + tag.encode()).hexdigest()
