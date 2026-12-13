"""Mega-CD discs as the player gives them, read in place and never changed (Retro-Recomp's own code, MIT).

The containers are read by the converter's common readers (`psx_disc` and, for a CHD, `cd_chd`): this module adds only what is the Mega-CD's, the
boot sector of the data track.

A Mega-CD disc is recognised by what it holds, never by its extension: its first sector starts with `SEGADISCSYSTEM`, followed by a Mega Drive
header. A CHD, a CUE sheet and an ISO are also the containers of other machines' discs: a file without that name belongs to somebody else and
is left to them.

The zone is read from the boot code, not from the header: the header's region field says "J" on US discs (Snatcher, Super Strike Trilogy).
The BIOS compares the first sector's security code with its own copy, which differs per zone; byte 0x20B is the mark.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from . import psx_disc

DiscError = psx_disc.DiscError
# A bare raw image (.bin or .img) is claimed by its boot sector's signature, through the common raw reader.
EXTENSIONS = ('.chd', '.cue', '.iso', '.bin', '.img')
SYSTEM = b'SEGADISCSYSTEM'
BOOT_BYTES = 2048
ZONE_MARK = 0x20b
# 7A: the 64 US discs of the maintainer's library; 64: three European discs, and the security block inside the European BIOS; A1: one Japanese
# disc (2 December 2026, docs/MEGACD.md).
ZONES = {0x7a: 'us', 0x64: 'eu', 0xa1: 'jp'}
VIDEO = {'us': 'ntsc', 'eu': 'pal', 'jp': 'ntsc'}
NAMES = {'us': 'US', 'eu': 'European', 'jp': 'Japanese'}


def _text(field: bytes) -> str:
    return ' '.join(field.decode('ascii', 'replace').replace('\0', ' ').split())


@dataclass(frozen=True)
class DiscIdentity:
    volume: str            # the disc's own header: "SEGA GENESIS", "SEGA MEGA DRIVE"...
    serial: str
    header_region: str     # the header's own field: shown, never trusted
    zone: str | None       # 'us', 'eu', 'jp', or None when the mark is unknown
    mark: int
    geometry: dict
    container: str
    devices: str = ''      # the header's list of what the game reads: J a pad, 6 the six-button pad, M the mouse, G a light gun

    @property
    def six_buttons(self) -> bool:
        return '6' in self.devices

    @property
    def video(self) -> str:
        return VIDEO.get(self.zone or '', 'ntsc')

    def metadata(self) -> dict:
        tracks = self.geometry['tracks']
        return {'serial': self.serial, 'header': self.volume, 'header_region': self.header_region, 'zone': self.zone,
                'security_mark': f'{self.mark:02X}', 'devices': self.devices, 'tracks': len(tracks), 'audio_tracks': sum(1 for track in tracks if track[1] == 'AUDIO'),
                'leadout': self.geometry['leadout']}


def boot_sector(disc: psx_disc.Disc) -> bytes:
    """The 2,048 bytes of the first sector of the data track."""
    if disc.tracks[0].audio:
        raise DiscError(f'{disc.path.name}: the first track is CD audio')
    return disc.user(0)


def identity(disc: psx_disc.Disc) -> DiscIdentity:
    sector = boot_sector(disc)
    if not sector.startswith(SYSTEM):
        raise DiscError(f'{disc.path.name}: not a Mega-CD disc')
    if disc.tracks[0].mode not in ('MODE1/2048', 'MODE1/2352'):
        raise DiscError(f'{disc.path.name}: track 1 is {disc.tracks[0].mode}; a Mega-CD disc has a MODE1 data track')
    mark = sector[ZONE_MARK]
    return DiscIdentity(_text(sector[0x100:0x110]), _text(sector[0x180:0x190]), _text(sector[0x1f0:0x200]), ZONES.get(mark), mark,
                        disc.geometry(), disc.container, _text(sector[0x190:0x1a0]))


def open_disc(path: Path) -> psx_disc.Disc:
    path = Path(path)
    if path.suffix.lower() not in EXTENSIONS:
        raise DiscError(f'{path.name}: not a disc image the Mega-CD reader knows')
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
