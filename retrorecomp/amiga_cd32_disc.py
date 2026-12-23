"""Amiga CD32 discs as the player gives them, read in place and never changed (Retro-Recomp's own code, MIT).

The containers are read by the converter's common readers (`psx_disc`, and `cd_chd` for a CHD): this module adds what is the CD32's,
the label of its discs, and the one kind of CHD track the common reader leaves out: `MODE1`, sectors of 2,048 bytes with no sync nor
parity, which a CHD made from an ISO holds. It is added here because `psx_disc` is a game input of every disc machine: widening it
there would convert all of their games again for discs they do not have.

A CD32 disc is recognised by what it holds, never by its extension or its name. Its ISO 9660 volume names the system `CDTV`, as the
older CDTV's discs do. The mastering tool (ISOCD) also puts a list of options in the volume descriptor's application field; its `TM`
entry gives the size and the place of a trademark file of Commodore's. Both are asked for. Six CD32 discs were read (22 December 2026):
four hold the notice of 1993, the CD32's year; two (Alien Breed 3D, Cannon Fodder) hold the CDTV's own file of 1990. So the older file
does not make a disc a CDTV title, and nothing found yet tells one from a CD32 game: the dates of the discs are those of clocks
nobody had set. Such a disc is taken, and `MARK_CDTV` in its identity keeps the doubt.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from . import cd_chd, psx_disc

DiscError = psx_disc.DiscError
EXTENSIONS = ('.chd', '.cue', '.iso', '.bin')
SYSTEM_IDS = ('CDTV', 'CD32')
USER = 2048
PVD_SECTOR = 16
APPLICATION_USE = 883              # the volume descriptor's 512 bytes left to the mastering tool
APPLICATION_USE_BYTES = 512
TRADEMARK = b'TM'                  # an option of ISOCD: 'TM', the length of what follows (16-bit), the file's size, its sector
TRADEMARK_MOST = 64 * 1024
OWNER, YEAR = b'Commodore', b'1993'
# What the trademark file says of the disc: the CD32's notice, or the CDTV's file, which CD32 games hold too.
MARK_CD32, MARK_CDTV = 'cd32', 'cdtv'
NO_TRADEMARK = ("its label is the one of Commodore's CD machines (CDTV, Amiga CD32), but it holds no trademark file of theirs: "
                'an incomplete dump, or a disc these machines do not start')
CHD_MODES = {'MODE1': 'MODE1/2048', 'MODE1_RAW': 'MODE1/2352', 'MODE2_RAW': 'MODE2/2352', 'AUDIO': 'AUDIO'}


@dataclass(frozen=True)
class Cd32Label:
    """The fields of the ISO 9660 volume descriptor that tell a CD32 disc and name it."""
    system_id: str
    volume_id: str
    publisher: str
    preparer: str
    application: str
    trademark_size: int            # 0: not written (some tools of today leave it out) and the first sector is read
    trademark_sector: int          # 0: the disc names no trademark file

    @classmethod
    def parse(cls, sector: bytes) -> 'Cd32Label':
        if len(sector) != USER or sector[0] != 1 or sector[1:6] != b'CD001':
            raise DiscError('no ISO 9660 volume descriptor')
        size, place = _trademark(sector[APPLICATION_USE:APPLICATION_USE + APPLICATION_USE_BYTES])
        return cls(_text(sector[8:40]), _text(sector[40:72]), _text(sector[318:446]), _text(sector[446:574]), _text(sector[574:702]),
                   size, place)


@dataclass(frozen=True)
class DiscIdentity:
    label: Cd32Label
    geometry: dict
    container: str
    mark: str                      # MARK_CD32, or MARK_CDTV: a CD32 game or a CDTV title

    @property
    def title(self) -> str:
        return self.label.volume_id

    def metadata(self) -> dict:
        tracks = self.geometry['tracks']
        return {'volume_id': self.label.volume_id, 'system_id': self.label.system_id, 'publisher': self.label.publisher,
                'application': self.label.application, 'trademark': self.mark, 'tracks': len(tracks),
                'audio_tracks': sum(1 for track in tracks if track[1] == 'AUDIO'), 'leadout': self.geometry['leadout']}


def _text(field: bytes) -> str:
    return field.replace(b'\0', b' ').decode('latin-1').strip()


def _trademark(options: bytes) -> tuple[int, int]:
    """(size, sector) of the trademark file the mastering tool declared, or (0, 0).

    The options are read as ISOCD writes them on the discs seen: each a two-letter name, the 16-bit length of its value, the value.
    The list starts at the field's second byte."""
    at = 1
    while at + 4 <= len(options):
        name, length = options[at:at + 2], int.from_bytes(options[at + 2:at + 4], 'big')
        if name == b'\0\0':
            break
        value = options[at + 4:at + 4 + length]
        if name == TRADEMARK and len(value) >= 8:
            return int.from_bytes(value[:4], 'big'), int.from_bytes(value[4:8], 'big')
        at += 4 + length
    return 0, 0


def _open_chd(path: Path) -> psx_disc.Disc:
    """A CHD as `psx_disc.read_chd` gives it, `MODE1` tracks included (their 2,048 bytes sit at the start of each CD frame)."""
    try:
        chd = cd_chd.Chd(path)
    except cd_chd.ChdError as error:
        raise DiscError(str(error)) from None
    places, spans, first = cd_chd.layout(chd.tracks), [], 0
    for place in places:
        spans.append((first, place.track.frames, place.frame, place.track.type == 'AUDIO'))
        first += place.track.frames
    source = psx_disc._ChdSource(path, chd, spans)
    tracks = [psx_disc.Track(place.track.number, CHD_MODES[place.track.type], place.start, place.length, place.pregap, source,
                             offset=(span[0] + place.stored) * psx_disc.SECTOR, stored_pregap=place.stored)
              for place, span in zip(places, spans)]
    try:
        return psx_disc.Disc(path, 'chd', tracks, [source])
    except DiscError:
        source.close()
        raise


def open_disc(path: Path) -> psx_disc.Disc:
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix not in EXTENSIONS:
        raise DiscError(f'{path.name}: not a disc image the Amiga CD32 reader knows')
    return _open_chd(path) if suffix == '.chd' else psx_disc.open_disc(path)


def label(disc: psx_disc.Disc) -> Cd32Label | None:
    """The disc's label when it is one of Commodore's CD machines, else None: the disc is somebody else's."""
    if disc.tracks[0].audio:
        return None
    try:
        found = Cd32Label.parse(disc.user(disc.tracks[0].start + PVD_SECTOR))
    except DiscError:
        return None
    return found if found.system_id in SYSTEM_IDS else None


def trademark(disc: psx_disc.Disc, found: Cd32Label) -> str | None:
    """MARK_CD32 or MARK_CDTV, by the trademark file the label names; None without one of Commodore's."""
    if not found.trademark_sector or found.trademark_size > TRADEMARK_MOST:
        return None
    size = found.trademark_size or USER
    start = disc.tracks[0].start + found.trademark_sector
    try:
        text = b''.join(disc.user(start + n) for n in range(-(-size // USER)))[:size]
    except DiscError:
        return None
    if OWNER not in text:
        return None
    return MARK_CD32 if YEAR in text else MARK_CDTV


def refusal(disc: psx_disc.Disc) -> str | None:
    """Why a disc with the label of Commodore's CD machines is not taken; None when it is, or when it is another machine's."""
    found = label(disc)
    return NO_TRADEMARK if found is not None and trademark(disc, found) is None else None


def identity(disc: psx_disc.Disc) -> DiscIdentity:
    found = label(disc)
    if found is None:
        raise DiscError(f'{disc.path.name}: not an Amiga CD32 disc')
    mark = trademark(disc, found)
    if mark is None:
        raise DiscError(f'{disc.path.name}: {NO_TRADEMARK}')
    return DiscIdentity(found, disc.geometry(), disc.container, mark)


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
