"""Philips CD-i discs as the player gives them, read in place and never changed (Retro-Recomp's own code, MIT).

The containers are read by the converter's common readers (`psx_disc` and, for a CHD, `cd_chd`): this module adds only what is the
CD-i's, the disc label and the directory of the Green Book.

A CD-i disc is recognised by what it holds, never by its extension: sector 16 of its first track has the standard identifier `CD-I `
and the system `CD-RTOS`, and names the application the player starts. A CHD, a CUE sheet and an ISO are also the containers of other
machines' discs: a file without that label belongs to somebody else and is left to them.

Two kinds of file are the CD-i's but are refused, with the reason:

* a dump of 2,048-byte sectors (a plain ISO): the CD-i keeps its sound, its pictures and its data interleaved, told apart by the
  sub-header of each sector, which such a dump has lost;
* a CD-i Bridge disc (Video CD, Photo CD): a standard ISO 9660 label with the system `CD-RTOS CD-BRIDGE`. Its CD-i program only plays
  the pictures or the film.

A CD-i Ready disc (the program in the pregap of the first audio track) is recognised by the label in that pregap and refused with its
own reason: the converter does not build it (docs/CDI.md; tried on an authored disc only, none was in hand).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from . import psx_disc

DiscError = psx_disc.DiscError
EXTENSIONS = ('.chd', '.cue', '.iso')
LABEL_SECTOR = 16
USER = 2048
MAX_ENTRIES = 4096


class Refusal(str):
    """Why a disc that is the CD-i's is not converted: the sentence, and `key`, the interface string the window's row shows."""

    def __new__(cls, key: str, text: str):
        made = super().__new__(cls, text)
        made.key = key
        return made


def _text(field: bytes) -> str:
    return field.decode('latin-1').replace('\0', ' ').strip()


def _be32(data: bytes, offset: int) -> int:
    return int.from_bytes(data[offset:offset + 4], 'big')


@dataclass(frozen=True)
class CdiLabel:
    """The disc label (Green Book, the fields a conversion needs; the numbers are big-endian, the little-endian halves are zero)."""
    system_id: str
    volume_id: str
    publisher: str
    application: str       # the program the player starts, from the root
    created: str           # YYYYMMDDHHMMSS, as written on the disc
    path_table: int        # sector of the path table

    @classmethod
    def parse(cls, sector: bytes) -> 'CdiLabel':
        if len(sector) != USER or sector[0] != 1 or sector[1:6] != b'CD-I ':
            raise DiscError('no CD-i disc label')
        system = _text(sector[8:40])
        if not system.startswith('CD-RTOS'):
            raise DiscError(f'a CD-i disc label of the system {system!r}')
        return cls(system, _text(sector[40:72]), _text(sector[318:446]), _text(sector[574:702]), _text(sector[813:827]),
                   _be32(sector, 148))


@dataclass(frozen=True)
class CdiFile:
    name: str
    start: int             # first sector
    size: int              # bytes, of 2,048 for a sector whatever its form
    folder: bool


@dataclass(frozen=True)
class DiscIdentity:
    label: CdiLabel
    geometry: dict
    container: str

    @property
    def title(self) -> str:
        return self.label.volume_id

    def metadata(self) -> dict:
        tracks = self.geometry['tracks']
        return {'volume_id': self.label.volume_id, 'system_id': self.label.system_id, 'publisher': self.label.publisher,
                'application': self.label.application, 'created': self.label.created, 'tracks': len(tracks),
                'audio_tracks': sum(1 for track in tracks if track[1] == 'AUDIO'), 'leadout': self.geometry['leadout']}


def label_sector(disc: psx_disc.Disc) -> bytes:
    """The 2,048 bytes of the disc's label sector, whatever the container kept of it."""
    if disc.tracks[0].audio:
        raise DiscError(f'{disc.path.name}: the first track is CD audio')
    return disc.user(LABEL_SECTOR)


def data_sector(disc: psx_disc.Disc, lba: int) -> bytes:
    """The user data of a Mode 2 form 1 sector, its header and sub-header checked."""
    raw = disc.raw(lba)
    if raw is None or raw[15] != 2 or raw[18] & 0x20:
        raise DiscError(f'{disc.path.name}: sector {lba} is not a data sector of a CD-i disc')
    return raw[24:24 + USER]


def identity(disc: psx_disc.Disc) -> DiscIdentity:
    label = CdiLabel.parse(label_sector(disc))
    if disc.tracks[0].mode != 'MODE2/2352':
        raise DiscError(f'{disc.path.name}: {LOST_SUBHEADERS}')
    return DiscIdentity(label, disc.geometry(), disc.container)


LOST_SUBHEADERS = ('a CD-i disc whose sectors have lost their sub-headers (a dump of 2,048-byte sectors): dump it again in raw '
                   '2,352-byte sectors (CUE and BIN, or a CHD made from them)')


def ready_label(disc: psx_disc.Disc) -> bool:
    """A CD-i Ready disc: the first track is audio and its pregap holds the label (sector 16 of the pregap), as stored or, in a CHD,
    with the two bytes of each sample swapped as for audio."""
    track = disc.tracks[0]
    if not track.audio or track.stored_pregap <= LABEL_SECTOR:
        return False
    raw = disc.raw(track.start - track.stored_pregap + LABEL_SECTOR)
    swapped = bytearray(raw)
    swapped[0::2], swapped[1::2] = raw[1::2], raw[0::2]
    return any(sector[15] == 2 and sector[24:30] == b'\x01CD-I ' for sector in (raw, swapped))


def refusal(disc: psx_disc.Disc) -> Refusal | None:
    """Why a disc that is the CD-i's cannot be converted; None when it can, or when it is not the CD-i's (`identity` then refuses it)."""
    try:
        if ready_label(disc):
            return Refusal('cdi_ready', 'a CD-i Ready disc (its program lies before the first audio track): not converted yet')
        sector = label_sector(disc)
    except DiscError:
        return None
    if sector[0] == 1 and sector[1:6] == b'CD001' and 'CD-BRIDGE' in _text(sector[8:40]):
        return Refusal('cdi_bridge', 'a CD-i Bridge disc (Video CD or Photo CD), not a CD-i game: not converted')
    if sector[0] != 1 or sector[1:6] != b'CD-I ':
        return None
    try:
        CdiLabel.parse(sector)
    except DiscError as error:
        return Refusal('cdi_label', f'{error}, which the converter does not know: not converted')
    return None if disc.tracks[0].mode == 'MODE2/2352' else Refusal('cdi_iso', LOST_SUBHEADERS)


def listdir(disc: psx_disc.Disc, start: int) -> list[CdiFile]:
    """The entries of the directory at this sector (the root's is in the path table)."""
    data = data_sector(disc, start)
    size = _be32(data, 14)                  # the first record is the directory itself
    if not 0 < size <= MAX_ENTRIES * 64:
        raise DiscError(f'{disc.path.name}: a directory of {size} bytes at sector {start}')
    for extra in range(1, -(-size // USER)):
        data += data_sector(disc, start + extra)
    out, offset = [], 0
    while offset < size:
        length = data[offset]
        if length == 0:                     # a record never crosses a sector: the rest of this one is empty
            offset = (offset // USER + 1) * USER
            continue
        record = data[offset:offset + length]
        offset += length
        if length < 34 or len(record) < length or 33 + record[32] > length:
            raise DiscError(f'{disc.path.name}: a damaged directory record in sector {start}')
        name = record[33:33 + record[32]]
        if name in (b'\0', b'\1'):
            continue
        # The CD-i's own fields follow the name (and its padding): owner (4 bytes), attributes (2), whose bit 15 marks a directory.
        own = record[33 + record[32] + (record[32] + 1) % 2:]
        folder = len(own) >= 6 and bool(own[4] & 0x80)
        out.append(CdiFile(name.decode('latin-1'), _be32(record, 6), _be32(record, 14), folder))
    return out


def root(disc: psx_disc.Disc) -> int:
    """The sector of the root directory: the first entry of the path table."""
    label = CdiLabel.parse(label_sector(disc))
    return _be32(data_sector(disc, label.path_table), 2)


def find(disc: psx_disc.Disc, path: str) -> CdiFile | None:
    """A file or directory by its path from the root (`CMDS/cdi_rise`), names compared without case as CD-RTOS does."""
    start, entry = root(disc), None
    for part in filter(None, path.split('/')):
        if entry is not None and not entry.folder:
            return None
        entry = next((item for item in listdir(disc, start) if item.name.lower() == part.lower()), None)
        if entry is None:
            return None
        start = entry.start
    return entry


def open_disc(path: Path) -> psx_disc.Disc:
    path = Path(path)
    if path.suffix.lower() not in EXTENSIONS:
        raise DiscError(f'{path.name}: not a disc image the CD-i reader knows')
    return psx_disc.open_disc(path)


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
