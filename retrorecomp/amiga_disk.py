"""One Amiga floppy disk, whatever file it came from, and the ordered disks of one game (MIT).

What the rest of Retro-Recomp sees of a floppy is a `Disk`: the sectors of the whole disk in AmigaDOS order (cylinder, head, sector; 11
sectors of 512 bytes a track, 22 on a high-density disk), the layout vAmiga and every Amiga emulator read from an `.adf`. The formats
players keep their disks in are only ways to write that image, and `read_disk` is the one place that reads them: it chooses the format from
the file's bytes, never from its name, and either gives the whole image or raises `DiskError` with the reason. No sector is guessed: a
file that does not give every one of them is refused, but for an IPF, which says more than sectors.

    ADF   the image itself.
    ADZ   the image compressed by gzip (`.adz`, `.adf.gz`).
    DMS   a Disk Masher System archive (`amiga_dms`).
    IPF   a preservation image, the tracks as they were mastered (`amiga_ipf`): the machine is given the file itself (`Disk.media`); `Disk.image`
          holds the sectors of its AmigaDOS tracks, zeros for the others.

A game on several disks is a `DiskSet`: its `Disk`s in the order the game numbers them, disk 1 being the one the machine boots from. A
container (an archive, a playlist) only supplies names and bytes to `disk_set`.

Identities. A game is its sectors, whatever files they came in: `Disk.sha256` is the image's, and `DiskSet.sha256`, the game's identity, is
that of its one disk or is made of its disks' in their order. An `.adf`, its `.adz` and a `.dms` of the same disk are one game, with one set
of saves. An IPF is more than its sectors: it is a game of its own, by its bytes. `Disk.file_sha256` only says that the player's file is still the one that was read.

Nothing on a disk is run here, and this module imports no reader of another machine.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
import gzip
import hashlib
import io
import re
import struct
import threading
import zlib

from . import amiga_dms, amiga_ipf

FORMAT = 1
SECTOR = 512
HEADS = 2
CYLINDERS = range(80, 85)             # a drive steps a little past the 80 cylinders of AmigaDOS, and some disks use it
SECTORS = {11: 'DD', 22: 'HD'}        # sectors a track -> density
# Every size a whole sector image can have -> (cylinders, sectors a track).
SIZES = {cylinders * HEADS * sectors * SECTOR: (cylinders, sectors) for sectors in SECTORS for cylinders in CYLINDERS}
MAX_IMAGE = max(SIZES)
MAX_DISKS = 32                        # no Amiga game known here comes on more; a longer list is not one game


class DiskError(ValueError):
    """A file that gives no whole floppy disk, with the reason."""


@dataclass(frozen=True)
class Disk:
    name: str                                         # the image's own file name, without a folder
    format: str                                       # 'adf', 'adz', 'dms' or 'ipf': the file it was read from
    image: bytes                                      # every sector, in AmigaDOS order
    file_sha256: str                                  # the file's (the member's, in a container)
    tracks: bytes = b''                               # an IPF's own bytes: the disk is its tracks, not `image`

    @property
    def media(self) -> bytes:
        """What the machine reads: the sectors, or the IPF as it is."""
        return self.tracks or self.image

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.media).hexdigest()

    @property
    def cylinders(self) -> int:
        return SIZES[len(self.image)][0]

    @property
    def density(self) -> str:
        return SECTORS[SIZES[len(self.image)][1]]

    @property
    def bootable(self) -> bool:
        """Whether a Kickstart would start this disk: `DOS` and a right checksum on its two boot sectors."""
        return boots(self.image)

    def metadata(self) -> dict:
        """The disk's line in a report."""
        return {'name': self.name, 'format': self.format, 'sha256': self.sha256, 'file_sha256': self.file_sha256,
                'cylinders': self.cylinders, 'density': self.density, 'bootable': self.bootable}


@dataclass(frozen=True)
class DiskSet:
    disks: tuple[Disk, ...]           # disk 1 first

    @property
    def sha256(self) -> str:
        """The game's identity, from the sectors alone."""
        if len(self.disks) == 1:
            return self.disks[0].sha256
        return hashlib.sha256(('amiga-disks\0' + ''.join(disk.sha256 for disk in self.disks)).encode('ascii')).hexdigest()


def boots(image: bytes) -> bool:
    """`DOS` and a boot checksum that adds up: the sum of the 256 longs of the first two sectors, carries added back, is all ones."""
    if image[:3] != b'DOS' or len(image) < 2 * SECTOR:
        return False
    total = sum(struct.unpack_from('>256I', image))
    while total >> 32:
        total = (total & 0xFFFFFFFF) + (total >> 32)
    return total == 0xFFFFFFFF


BLANK_SECTORS = 8                     # what a formatted disk may hold beside its filling: the boot block, the root block, the bitmap


def blank(image: bytes) -> bool:
    """A disk that holds nothing yet: no Kickstart starts it, and all its sectors but BLANK_SECTORS at most are the same."""
    sectors = Counter(image[at:at + SECTOR] for at in range(0, len(image), SECTOR))
    return not boots(image) and sectors.total() - max(sectors.values()) <= BLANK_SECTORS


def disk_format(blob: bytes) -> str:
    """'adz', 'dms', 'ipf', 'extended' or 'adf' (anything else, which is an ADF when its size is one), from the first bytes."""
    if blob[:2] == b'\x1f\x8b':
        return 'adz'
    if blob[:4] == b'DMS!':
        return 'dms'
    if blob[:4] == b'CAPS':
        return 'ipf'
    if blob[:8] in (b'UAE-1ADF', b'UAE--ADF'):
        return 'extended'
    return 'adf'


def read_disk(blob: bytes, name: str) -> Disk:
    """The floppy a file holds. `name` is only carried, and named in the reason of a refusal."""
    kind = disk_format(blob)
    try:
        image = _READERS[kind](blob)
        _check_size(image)
    except DiskError as error:
        raise DiskError(f'{name}: {error}') from None
    return Disk(re.split(r'[\\/]', name)[-1], kind, image, hashlib.sha256(blob).hexdigest(), blob if kind == 'ipf' else b'')


def _check_size(image: bytes) -> None:
    size = len(image)
    if size in SIZES:
        return
    whole = 80 * HEADS * 11 * SECTOR
    if size < whole:
        raise DiskError(f'the disk image is cut short ({size} bytes; a whole disk has at least {whole})')
    raise DiskError(f'{size} bytes is not the size of an Amiga disk image ({whole} for 80 cylinders)')


def _adf(blob: bytes):
    return blob


def _adz(blob: bytes):
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(blob)) as packed:
            image = packed.read(MAX_IMAGE + 1)         # never more than one byte past the largest disk
            if len(image) <= MAX_IMAGE:
                packed.read(1)                         # the end of the stream, where gzip checks its CRC
    except (OSError, EOFError, zlib.error) as error:
        raise DiskError(f'the compressed file is damaged ({error})') from None
    if len(image) > MAX_IMAGE:
        raise DiskError('the compressed file holds more than one disk image')
    if disk_format(image) != 'adf':
        raise DiskError('the compressed file holds another disk format, not a plain disk image')
    return image


# The images of the last archives unpacked, by the archive's digest: a DMS takes about a second, and the queue, the refusal and the
# conversion each read the game's files. As many as one game may have disks (amiga_floppy.MAX_DISKS), 14 MiB at most.
_UNPACKED: dict[bytes, bytes] = {}
_UNPACKED_MOST = 16
_UNPACKED_LOCK = threading.Lock()


def _dms(blob: bytes):
    key = hashlib.sha256(blob).digest()
    with _UNPACKED_LOCK:
        image = _UNPACKED.pop(key, None)
    if image is None:
        try:
            image = amiga_dms.unpack(blob)
        except amiga_dms.DmsError as error:
            raise DiskError(str(error)) from None
    with _UNPACKED_LOCK:
        _UNPACKED[key] = image                         # the last used goes last, the first one leaves
        while len(_UNPACKED) > _UNPACKED_MOST:
            del _UNPACKED[next(iter(_UNPACKED))]
    return image


def _ipf(blob: bytes):
    try:
        return amiga_ipf.unpack(blob)[0]
    except amiga_ipf.IpfError as error:
        raise DiskError(str(error)) from None


def _unread(reason: str):
    def refuse(blob: bytes):
        raise DiskError(reason)
    return refuse


_READERS = {
    'adf': _adf,
    'adz': _adz,
    'dms': _dms,
    'ipf': _ipf,
    'extended': _unread('an extended ADF holds raw tracks, not only sectors, and is not read'),
}


# ------------------------------------------------------------------------------------------------------- the disks of one game
_OF = re.compile(r'(?<!\d)(\d{1,2})\s*of\s*\d{1,2}(?!\d)', re.I)                               # « Disk 2 of 5 », « _2of5 »
_NUMBER = re.compile(r'(?<![a-z])(?:dis[kc]|side|part|volume|vol)[\s_.-]*(\d{1,2}|[a-z])(?![a-z0-9])', re.I)
_GLUED = re.compile(r'(?<=[a-z0-9])Dis[kc][\s_.-]?(\d{1,2}|[A-Z])(?![A-Za-z0-9])')        # « SkidmarksDisk2 »
_BOOT = re.compile(r'(?<![a-z])(?:boot|program|game|start[\s_-]?up|loader|main)[\s_-]*dis[kc](?![a-z])', re.I)
_BOOT_GLUED = re.compile(r'(?:Boot|Program|Game|StartUp|Loader|Main)Dis[kc](?![a-z])')     # « Skidmarks_ProgramDisk »


def disk_number(name: str) -> int | None:
    """The number a disk's file name gives it in its game: « (Disk 2 of 5) » first, then « Disk 2 », « Disk B », « Side B »; a boot,
    program or game disk without a number is 0, before disk 1. None when the name says nothing."""
    stem = re.split(r'[\\/]', name)[-1]
    stem = re.sub(r'\.(?:adf|adz|dms|ipf|gz)$', '', re.sub(r'\.gz$', '', stem, flags=re.I), flags=re.I).replace('_', ' ')
    found = _OF.search(stem)
    if found:
        return int(found.group(1))
    found = _NUMBER.search(stem) or _GLUED.search(stem)
    if found:
        token = found.group(1)
        return int(token) if token.isdigit() else ord(token.upper()) - 64
    return 0 if _BOOT.search(stem) or _BOOT_GLUED.search(stem) else None


def _natural(name: str) -> list:
    """Sort key where « disk 10 » follows « disk 9 »."""
    return [(1, int(part), '') if part.isdigit() else (0, 0, part) for part in re.split(r'(\d+)', name.casefold()) if part]


def order_names(names: Iterable[str]) -> list[str]:
    """The names of one game's disks in disk order: by number, then the disks whose name gives none, by name. Two disks with one
    number are refused: which one the game wants is not known."""
    names = list(names)
    numbers = {name: disk_number(name) for name in names}
    taken: dict[int, str] = {}
    for name in names:
        number = numbers[name]
        if number is not None and len(names) > 1 and taken.setdefault(number, name) != name:
            raise DiskError(f'two files say they are disk {number} ({taken[number]}, {name})')
    return sorted(names, key=lambda name: (numbers[name] is None, numbers[name] or 0, _natural(name)))


def missing_number(names: Iterable[str]) -> int | None:
    """The first disk number that is not there when every name gives one (« Disk 1 », « Disk 3 »: 2), else None. A program or boot disk without
    a number (0) stands for disk 1 when no other does."""
    numbers = {disk_number(name) for name in names}
    if None in numbers:
        return None
    if 0 in numbers:
        numbers.add(1)
    return next((number for number in range(1, max(numbers, default=0)) if number not in numbers), None)


def disk_set(files: Iterable[tuple[str, bytes]], ordered: bool = False) -> DiskSet:
    """The disks of one game, from (name, bytes) pairs. `ordered` keeps the order given (a playlist's), else the names give it
    (`order_names`). One disk that cannot be read refuses the game, and so does the same disk given twice, blank disks apart: a game may
    come with two of them to save on."""
    files = list(files)
    if not files:
        raise DiskError('no disk image')
    if len(files) > MAX_DISKS:
        raise DiskError(f'{len(files)} disk images: more than one game')
    if not ordered:
        by_name = dict(files)
        if len(by_name) != len(files):
            raise DiskError('two disk images have the same name')
        files = [(name, by_name[name]) for name in order_names(by_name)]
    disks = tuple(read_disk(blob, name) for name, blob in files)
    seen: dict[str, str] = {}
    for disk in disks:
        if disk.sha256 in seen and (disk.tracks or not blank(disk.image)):      # an IPF's image is empty where its tracks are a game's own
            raise DiskError(f'the same disk is there twice ({seen[disk.sha256]}, {disk.name})')
        seen[disk.sha256] = disk.name
    return DiskSet(disks)
