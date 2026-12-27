"""Sega Saturn discs as the player gives them, read in place and never changed.

The containers are read by the converter's common reader (`psx_disc`: a CUE sheet with one BIN or one per track, a CHD, an ISO): this module
adds only what is the Saturn's, the boot header (« IP ») in the first sectors of the data track and the first file the BIOS loads.

A Saturn disc is recognised by what it holds, never by its extension: the user data of its first sector begins with `SEGA SEGASATURN `. A
file without it belongs to somebody else and is left to them. A dump of 2,048-byte sectors (a plain ISO) is the Saturn's but refused, with
the reason: the CD block gives the game raw sectors, and such a dump has also lost the disc's audio tracks. A raw image that came without its
sheet gets its music tracks back from `saturn_tracks`, or is refused with the reason.
"""
from __future__ import annotations

import codecs
from dataclasses import dataclass
from pathlib import Path

from . import psx_disc, saturn_tracks

DiscError = psx_disc.DiscError
# A disc as the player keeps it: a CHD, a CUE sheet or CloneCD control file, an ISO, a bare raw image (.bin or .img, claimed by the
# header sector's signature through the common raw reader) and an M3U of discs (the first one is converted).
EXTENSIONS = ('.chd', '.cue', '.iso', '.ccd', '.img', '.bin', '.m3u')
HARDWARE_ID = b'SEGA SEGASATURN '
USER = 2048
PVD_SECTOR = 16
MAX_ROOT_SECTORS = 32
# The area symbols of the header, and the zone of each (the BIOS of a zone starts its discs).
AREAS = {'J': 'Japan', 'T': 'Asia (NTSC)', 'U': 'North America', 'B': 'Brazil', 'K': 'Korea', 'A': 'Asia (PAL)', 'E': 'Europe',
         'L': 'Latin America'}
RAW_DUMP = ('a Sega Saturn disc dumped as 2,048-byte sectors (a plain ISO): dump it again in raw 2,352-byte sectors (CUE and BIN, '
            'or a CHD made from them), which also keeps its audio tracks')


def _text(field: bytes) -> str:
    return field.decode('latin-1').replace('\0', ' ').strip()


def _be32(data: bytes, offset: int) -> int:
    return int.from_bytes(data[offset:offset + 4], 'big')


# Word for word the English of `saturn_disc_region` in retrorecomp/interface_strings/strings_machines.py (it is translated from this text). The engine has the 60 Hz clocks
# only: a European disc needs the 50 Hz console.
OTHER_REGION = 'Only North American and Japanese Saturn discs convert for now: this one is for another region.'
# The zones the engine starts: their 60 Hz clocks (North America with its own BIOS, Japan with a Japanese one).
STARTED = ('U', 'J')


def _le32(data: bytes, offset: int) -> int:
    return int.from_bytes(data[offset:offset + 4], 'little')


@dataclass(frozen=True)
class SaturnHeader:
    """The fields of the boot header a conversion needs (Sega's « IP », at the start of the data track)."""
    maker: str
    product: str
    version: str
    date: str
    device: str
    area: str
    peripherals: str
    title: str
    ip_size: int
    first_read_address: int
    first_read_bytes: int          # 0: the first file's own size

    @classmethod
    def parse(cls, sector: bytes) -> 'SaturnHeader':
        if len(sector) != USER or sector[:16] != HARDWARE_ID:
            raise DiscError('no Sega Saturn boot header')
        return cls(_text(sector[0x10:0x20]), _text(sector[0x20:0x2A]), _text(sector[0x2A:0x30]), _text(sector[0x30:0x38]),
                   _text(sector[0x38:0x40]), _text(sector[0x40:0x50]), _text(sector[0x50:0x60]), _text(sector[0x60:0xD0]),
                   _be32(sector, 0xE0), _be32(sector, 0xF0), _be32(sector, 0xF4))

    @property
    def zones(self) -> tuple[str, ...]:
        return tuple(AREAS[symbol] for symbol in self.area if symbol in AREAS)

    @property
    def video_mode(self) -> str:
        """PAL only for a disc of the PAL zones alone (Europe, PAL Asia); every other disc is NTSC."""
        symbols = {symbol for symbol in self.area if symbol in AREAS}
        return 'pal' if symbols and symbols <= {'E', 'A'} else 'ntsc'


@dataclass(frozen=True)
class SaturnFile:
    name: str
    start: int                     # first sector (from the disc's start)
    size: int                      # bytes


@dataclass(frozen=True)
class DiscIdentity:
    header: SaturnHeader
    first_file: SaturnFile
    geometry: dict
    container: str
    rebuilt: bool = False          # the music tracks were worked out from an image without its sheet (saturn_tracks)

    @property
    def title(self) -> str:
        return self.header.title

    def metadata(self) -> dict:
        tracks = self.geometry['tracks']
        return {'product': self.header.product, 'version': self.header.version, 'area': self.header.area, 'title': self.header.title,
                'maker': self.header.maker, 'first_read_name': self.first_file.name, 'tracks': len(tracks),
                'audio_tracks': sum(1 for track in tracks if track[1] == 'AUDIO'), 'leadout': self.geometry['leadout']}


def header_sector(disc: psx_disc.Disc) -> bytes:
    """The 2,048 bytes of user data in the disc's first sector, whatever the container kept of it."""
    if disc.tracks[0].audio:
        raise DiscError(f'{disc.path.name}: the first track is CD audio')
    return disc.user(disc.tracks[0].start)


def first_file(disc: psx_disc.Disc) -> SaturnFile:
    """The first file the root directory names: the one the BIOS loads at the first-read address, wherever it lies on the disc (Sonic Jam has
    its copyright text before it)."""
    base = disc.tracks[0].start
    pvd = disc.user(base + PVD_SECTOR)
    if pvd[0] != 1 or pvd[1:6] != b'CD001':
        raise DiscError(f'{disc.path.name}: no ISO 9660 volume descriptor')
    root = pvd[156:156 + 34]
    start, size = _le32(root, 2), _le32(root, 10)
    if not 0 < size <= MAX_ROOT_SECTORS * USER:
        raise DiscError(f'{disc.path.name}: a root directory of {size} bytes')
    data = b''.join(disc.user(base + start + n) for n in range(-(-size // USER)))
    offset = 0
    while offset < size:
        length = data[offset]
        if length == 0:                       # a record never crosses a sector: the rest of this one is empty
            offset = (offset // USER + 1) * USER
            continue
        record = data[offset:offset + length]
        offset += length
        if length < 34 or len(record) < length or 33 + record[32] > length:
            raise DiscError(f'{disc.path.name}: a damaged directory record in the root')
        name = record[33:33 + record[32]]
        if name in (b'\0', b'\1') or record[25] & 2:
            continue
        return SaturnFile(name.decode('latin-1'), _le32(record, 2), _le32(record, 10))
    raise DiscError(f'{disc.path.name}: no file in the root directory')


def refusal(disc: psx_disc.Disc) -> str | None:
    """Why a disc that is the Saturn's cannot be converted; None when it can, or when it is not the Saturn's."""
    try:
        header = SaturnHeader.parse(header_sector(disc))
    except DiscError:
        return None
    return RAW_DUMP if disc.tracks[0].mode == 'MODE1/2048' else None if any(zone in header.area for zone in STARTED) else OTHER_REGION


def identity(disc: psx_disc.Disc) -> DiscIdentity:
    header = SaturnHeader.parse(header_sector(disc))
    if disc.tracks[0].mode == 'MODE1/2048':
        raise DiscError(f'{disc.path.name}: {RAW_DUMP}')
    if not any(zone in header.area for zone in STARTED):
        raise DiscError(f'{disc.path.name}: {OTHER_REGION}')
    return DiscIdentity(header, first_file(disc), disc.geometry(), disc.container, getattr(disc, 'rebuilt', False))


def is_saturn(disc: psx_disc.Disc) -> bool:
    try:
        return header_sector(disc)[:16] == HARDWARE_ID
    except DiscError:
        return False


class BadSheet(DiscError):
    """A CUE sheet or a CloneCD control file that is the image's own, or may well be, and cannot be read: its reason is given rather than a guess of
    the tracks."""


def _sheet_text(sheet: Path) -> str:
    """The words of a sheet the common reader refused, also one saved with a byte-order mark (UTF-8 or UTF-16), which that reader does not know."""
    data = sheet.read_bytes()[:1 << 20]
    return data.decode('utf-16' if data[:2] in (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE) else 'utf-8-sig', errors='replace')


def _speaks_of(sheet: Path, image: Path) -> bool:
    """Whether a sheet that cannot be read is this image's: it names it or, the image being the only one of the folder, it names a file that is
    missing (the image was renamed since) or no file that can be read (an empty sheet, an unknown encoding)."""
    names = [Path(tokens[1].replace('\\', '/')).name for tokens in map(psx_disc._cue_tokens, _sheet_text(sheet).splitlines())
             if len(tokens) > 1 and tokens[0].upper() == 'FILE']
    if image.name.casefold() in (name.casefold() for name in names):
        return True
    alone = sum(file.suffix.lower() in ('.bin', '.img', '.iso') for file in image.parent.iterdir()) == 1
    return alone and (not names or any(not (image.parent / name).is_file() for name in names))


def sheet_naming(image: Path) -> Path | None:
    """The CUE sheet beside an image that names it as one of its files, or its CloneCD control file (one of the image's own name was found by the
    common reader; where letter case counts, as on Linux, `GAME.CCD` beside `Game.img` is found here)."""
    damaged = None
    for control in sorted(image.parent.iterdir()):
        if control.suffix.lower() == '.ccd' and control.stem.casefold() == image.stem.casefold():
            return control
    for sheet in sorted(image.parent.iterdir()):
        if sheet.suffix.lower() != '.cue' or not sheet.is_file():
            continue
        try:
            disc = psx_disc.read_cue(sheet)
        except (OSError, ValueError, IndexError) as error:
            if damaged is None and _speaks_of(sheet, image):
                damaged = _told(sheet, error)
            continue
        disc.close()
        if any(Path(source.path).resolve() == image.resolve() for source in disc.sources):
            return sheet
    if damaged is not None:
        raise BadSheet(damaged)
    return None


def _told(sheet: Path, error: Exception) -> str:
    return str(error) if str(error).startswith(sheet.name) else f'{sheet.name}: {error}'


def _damaged_control(path: Path, error: Exception) -> str | None:
    """Why the sheet of a Saturn image that has a CloneCD control file cannot be read (the file given itself, the first disc of the playlist given,
    or the image given): the reason is the CUE sheet's when the common reader took that one, which it does first. None when it is not that."""
    if path.suffix.lower() == '.m3u':
        try:
            path = psx_disc.read_m3u(path)[0]
        except (OSError, ValueError):
            return None
    if path.suffix.lower() not in ('.ccd', '.img', '.bin'):
        return None
    same = sorted((file for file in path.parent.iterdir() if file.stem.casefold() == path.stem.casefold() and file.is_file()),
                  key=lambda file: (file.stem != path.stem, file.name))         # `GAME.CCD` is `Game.img`'s, also where letter case counts (Linux)
    control = path if path.suffix.lower() == '.ccd' else next((file for file in same if file.suffix.lower() == '.ccd'), None)
    cue = path.with_suffix('.cue')
    read = cue if path.suffix.lower() != '.ccd' and cue.is_file() else control
    for image in (file for file in same if file.suffix.lower() in ('.img', '.bin')) if control else ():
        try:
            raw = psx_disc.read_raw_image(image)
        except (OSError, ValueError):
            continue
        saturn = is_saturn(raw)
        raw.close()
        if saturn:
            return _told(read, error)
    return None


def open_disc(path: Path) -> psx_disc.Disc:
    path = Path(path)
    if path.suffix.lower() not in EXTENSIONS:
        raise DiscError(f'{path.name}: not a disc image the Saturn reader knows')
    try:
        disc = psx_disc.open_disc(path)
    except ValueError as error:
        if (reason := _damaged_control(path, error)) is None:
            raise
        raise BadSheet(reason) from None
    if disc.container != 'bin' or not is_saturn(disc) or refusal(disc) is not None:      # refused for another reason: no use searching
        return disc
    # A bare image: a sheet of the folder that names it is the disc, whatever the sheet's own name; without one its tracks are worked out.
    try:
        sheet = sheet_naming(disc.path)
        if sheet is None:
            return saturn_tracks.rebuild(disc)
    except (DiscError, OSError):
        disc.close()
        raise
    disc.close()
    try:
        named = psx_disc.open_disc(sheet)
    except ValueError as error:
        raise BadSheet(_told(sheet, error)) from None
    named.index, named.count = disc.index, disc.count            # its place in a playlist
    return named


def describe(path: Path) -> DiscIdentity:
    disc = open_disc(path)
    try:
        return identity(disc)
    finally:
        disc.close()


def files_of(path: Path) -> list[Path]:
    """The files the disc is made of: the one given and, for a CUE sheet, its images."""
    disc = open_disc(path)
    try:
        return sorted({Path(path)} | {Path(source.path) for source in disc.sources})
    finally:
        disc.close()
