"""Atari ST input: a game's floppy images (one image, a ZIP holding only floppy images, or an M3U that lists them), read without changing them (MIT).

The game's identity is the SHA-256 of the file the player gave: the report's rom.sha256, the export's marker, the library key. A playlist's is
its disks' own (atarist_notes.disk_set_sha256), wherever they are: the queue writes one for the numbered disks of a folder (rom_sources.disk_sets).
The disks are the ZIP's members in disk order (atarist_disk.disk_order_key: the boot disk first, then Disk 1, Disk 2... or Disk A, Disk B..., Side, Reel, Volume), or the playlist's own order, every one an image
Hatari reads: IPF (the preservation format: a disk's protection data stays in the image; whether it runs is per game), STX (Pasti), MSA or a plain sector image (.st). Nothing in them is
run here.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import io
import re
import struct
import zipfile
from pathlib import Path

from . import recovered
from .atarist_disk import order_disks, starts_something
from .atarist_notes import disk_set_sha256
from .core import ConversionError
from .disk_playlist import listed_disks
from .paths import ASSETS

DISK_EXTENSIONS = ('.ipf', '.stx', '.msa', '.st')
MAX_DISKS = 8
# A game bigger than this is not a floppy game (the whole file is read in memory); one IPF is at most a few MiB.
MAX_INPUT_BYTES = 64 * 1024 * 1024
MAX_DISK_BYTES = 8 * 1024 * 1024


# The platform codes of an IPF's INFO record (the CAPS numbering). A disk for two machines names both.
IPF_PLATFORMS = {1: 'Amiga', 2: 'Atari ST', 3: 'PC', 4: 'Amstrad CPC', 5: 'ZX Spectrum', 6: 'SAM Coupé', 7: 'Archimedes',
                 8: 'Commodore 64', 9: 'Atari 8-bit'}
IPF_AMIGA, IPF_ATARI_ST = 1, 2
# The refusals of another machine's IPF, translated at display time (i18n: ipf_amiga_why, ipf_foreign_why).
AMIGA_IPF_SENTENCE = ('is an Amiga disk image, not an Atari ST one. Amiga games are converted from WHDLoad installs (.lha), '
                      'not from disk images.')
FOREIGN_IPF_SENTENCE = 'is a disk image for another machine, not the Atari ST: '


def ipf_platforms(head: bytes) -> tuple[int, ...]:
    """The machines an IPF image says it is for, from the INFO record that follows its CAPS header (the first 88 bytes of the
    file are enough): () when it names none or `head` is no IPF."""
    if len(head) < 88 or head[:4] != b'CAPS' or head[12:16] != b'INFO':
        return ()
    return tuple(code for code in struct.unpack('>4I', head[72:88]) if code)


def playlist(path: Path) -> list[Path]:
    """The disks an M3U lists, in its order; ConversionError with the reason otherwise."""
    try:
        return listed_disks(path, DISK_EXTENSIONS, MAX_DISKS, 'an Atari ST')
    except ValueError as error:
        raise ConversionError(str(error)) from None


def _disk_heads(path: Path) -> list[tuple[str, bytes]]:
    if path.suffix.casefold() == '.m3u':
        return [head for disk in playlist(path) for head in _disk_heads(disk)]
    if path.suffix.casefold() == '.zip':
        out = []
        with zipfile.ZipFile(path) as archive:
            for name in disk_members(path) or []:
                with archive.open(name) as member:
                    out.append((name, member.read(88)))
        return out
    with path.open('rb') as stream:
        return [(path.name, stream.read(88))]


def other_machine(path: Path) -> int | None:
    """The platform code a dump is for when it is not the ST's: every disk of it is an IPF that names machines, none of them
    the ST (an Amiga preferred when it is among them). None for every other dump, the unreadable ones included."""
    try:
        disks = _disk_heads(Path(path))
    except (OSError, zipfile.BadZipFile, RuntimeError, NotImplementedError):
        return None
    named: list[int] = []
    for name, head in disks:
        platforms = ipf_platforms(head) if Path(name).suffix.casefold() == '.ipf' else ()
        if not platforms or IPF_ATARI_ST in platforms:
            return None
        named += platforms
    if not named:
        return None
    return IPF_AMIGA if IPF_AMIGA in named else named[0]


def converter_available() -> bool:
    """True when this installation carries the Atari ST converter's own native files (the profile is offered only then).
    Native files only: a frozen converter keeps its Python modules inside the executable, never as .py files."""
    return all((ASSETS / name).is_file() for name in (
        'native/atarist_machine/CMakeLists.txt', 'native/atarist_machine/atarist_session.c',
        'native/hostkit/adapters/rrhk_atarist.inc'))


def disk_members(path: Path) -> list[str] | None:
    """The member names of a ZIP that holds only Atari ST floppy images (1 to MAX_DISKS of them), in disk order; None
    otherwise (another archive, a folder inside, any other member)."""
    try:
        with zipfile.ZipFile(path) as archive:
            names = [info.filename for info in archive.infolist() if not info.is_dir()]
    except (OSError, zipfile.BadZipFile):
        return None
    if not names or len(names) > MAX_DISKS:
        return None
    if any(Path(name).suffix.casefold() not in DISK_EXTENSIONS or '/' in name.strip('/') or '\\' in name for name in names):
        return None
    return order_disks(names)


def is_disk_image(path: Path) -> bool:
    return Path(path).suffix.casefold() in DISK_EXTENSIONS


def one_game(files) -> bool:
    """Whether these disks, the first one first, can be nothing but one game: the first one starts, and it is sure that no other does
    (atarist_disk.starts_something). A disk that cannot be read for it (an STX image, a custom format from the first track on) leaves the question open: False."""
    try:
        starts = [Path(file).stat().st_size <= MAX_DISK_BYTES and starts_something(Path(file).read_bytes(), Path(file).suffix) for file in files]
    except (OSError, ValueError, struct.error, IndexError):
        return False
    return starts[0] is True and all(start is False for start in starts[1:])


@dataclass(frozen=True)
class AtariStDisk:
    name: str
    sha256: str
    size: int
    format: str


@dataclass(frozen=True)
class AtariStInput:
    path: Path
    sha256: str
    size: int
    title: str
    disks: tuple[AtariStDisk, ...]
    content_sha256: str = ''      # the file's own digest when it was rebuilt from the game's export ('' = the identity)
    sources: tuple[Path, ...] = ()      # the disks a playlist lists

    @property
    def game_key(self) -> str:
        return self.sha256

    def disk_data(self) -> list[bytes]:
        """The disks' bytes, in order, checked again against the identity read at the start."""
        if self.sources:
            images = [source.read_bytes() for source in self.sources]
            for source, data, disk in zip(self.sources, images, self.disks):
                if hashlib.sha256(data).hexdigest() != disk.sha256:
                    raise ConversionError(f'{source.name} changed during the conversion.')
            return images
        blob = self.path.read_bytes()
        if hashlib.sha256(blob).hexdigest() != (self.content_sha256 or self.sha256):
            raise ConversionError(f'{self.path.name} changed during the conversion.')
        return [data for _, data in _disks(self.path, blob)]

    def metadata(self) -> dict:
        return {'name': self.path.name, 'path': str(self.path), 'sha256': self.sha256, 'size': self.size,
                'format': {'.zip': 'atarist-zip', '.m3u': 'atarist-set'}.get(self.path.suffix.casefold(), 'atarist-disk'),
                'disks': [{'name': d.name, 'sha256': d.sha256, 'size': d.size, 'format': d.format} for d in self.disks]}


def clean_title(name: str) -> str:
    """A file name as a game title: the extension and the bracketed tags of preservation sets dropped
    ("Turrican II - The Final Fight (Europe) (Budget - Kixx).ipf" -> "Turrican II - The Final Fight")."""
    text = re.sub(r'\s*[\(\[][^\)\]]*[\)\]]', '', Path(name).stem).strip()
    return text[:160] or Path(name).stem[:160]


def _disks(path: Path, blob: bytes) -> list[tuple[str, bytes]]:
    if path.suffix.casefold() != '.zip':
        if path.suffix.casefold() not in DISK_EXTENSIONS:
            raise ConversionError(f'{path.name} is not an Atari ST floppy image.')
        return [(path.name, blob)]
    names = disk_members(path)
    if names is None:
        raise ConversionError(f'{path.name} does not hold Atari ST floppy images only (IPF, STX, MSA or ST).')
    out = []
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        for name in names:
            info = archive.getinfo(name)
            if info.file_size > MAX_DISK_BYTES:
                raise ConversionError(f'{name} is larger than an Atari ST floppy image ({info.file_size} bytes).')
            out.append((Path(name).name, archive.read(info)))
    return out


def _record(path: Path, images) -> tuple[AtariStDisk, ...]:
    disks = tuple(AtariStDisk(name, hashlib.sha256(data).hexdigest(), len(data), Path(name).suffix.casefold().lstrip('.')) for name, data in images)
    if any(not d.size for d in disks):
        raise ConversionError(f'{path.name}: an empty floppy image.')
    return disks


def _read_playlist(path: Path) -> AtariStInput:
    sources, images = tuple(playlist(path)), []
    for disk in sources:
        try:
            if disk.stat().st_size > MAX_DISK_BYTES:
                raise ConversionError(f'{disk.name} is larger than an Atari ST floppy image ({disk.stat().st_size} bytes).')
            images.append((disk.name, disk.read_bytes()))
        except OSError as error:
            raise ConversionError(f'{path.name}: {disk.name} cannot be read ({error.strerror or error}).') from None
    disks = _record(path, images)
    return AtariStInput(path, disk_set_sha256(data for _, data in images), sum(disk.size for disk in disks), clean_title(path.name), disks, sources=sources)


def read_input(path) -> AtariStInput:
    path = Path(path)
    if path.suffix.casefold() == '.m3u':
        return _read_playlist(path)
    size = path.stat().st_size
    if size > MAX_INPUT_BYTES:
        raise ConversionError(f'{path.name} is larger than an Atari ST floppy game ({size} bytes).')
    blob = path.read_bytes()
    disks = _record(path, _disks(path, blob))
    digest = hashlib.sha256(blob).hexdigest()
    claim = recovered.claimed(path, digest)      # a ZIP rebuilt from the game's export keeps the game's identity
    if claim is None:
        return AtariStInput(path, digest, size, clean_title(path.name), disks)
    return AtariStInput(path, claim.identity, size, clean_title(path.name), disks, content_sha256=digest)
