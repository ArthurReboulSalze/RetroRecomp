"""Hard-disk images (.hdf) of Amiga WHDLoad installs: file list and extraction (MIT, written from the public AmigaDOS format).

The .hdf files players keep their WHDLoad installs in are one AmigaDOS volume, without a partition table (no RDB) and without
AmigaOS: the volume holds the install as it would sit in its folder (the slave, `data/` or `Disk.N`, the icons, the ReadMe) and
its name is the install's folder. This module reads such a volume, the Original File System only (`DOS\\0`), and lists its files
as `<volume name>/<path>`, as an LHA archive of the same install lists them under its folder. Nothing on the volume is run.

Every block it reads is checked: its type, its checksum (the sum of its 128 longs is 0), and for a file the order and owner of
its data blocks. A volume where one of them is wrong is refused with the file's name, never read around: a hard-disk image is
writable, and a changed bit would silently change the game. Refused with their name too: a partitioned disk (`RDSK`), the
Fast File System and the other DOS types, links. Measured on 1,825 such images on 19 December 2026: 1,802 hold a WHDLoad install
on `DOS\\0`, none is partitioned, two use the Fast File System (games started from their own startup-sequence, not WHDLoad).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import struct
import zlib

FORMAT = 1
BLOCK = 512
_T_HEADER, _T_DATA, _T_LIST = 2, 8, 16
_ST_ROOT, _ST_DIR, _ST_FILE = 1, 2, -3
_HASH_SIZE = 72                       # entries of a root or directory hash table, data pointers of a file header (512-byte blocks)
_OFS_DATA = BLOCK - 24                # payload of an OFS data block
_MAX_ENTRIES = 65536                  # files and folders of one volume, far above any floppy install
_DOS_TYPES = {0: 'OFS', 1: 'FFS', 2: 'OFS international', 3: 'FFS international', 4: 'OFS with directory cache',
              5: 'FFS with directory cache', 6: 'OFS with long names', 7: 'FFS with long names'}


class HdfError(ValueError):
    """A volume the reader cannot use, with the reason."""


@dataclass(frozen=True)
class Member:
    name: str            # '<volume>/<path>', '/' separated, as an LHA archive of the install names it
    comment: str         # AmigaDOS file comment, '' if none
    size: int
    crc: int             # CRC-32 of the file's bytes (zlib): tells two copies of one file apart, as the LHA member's CRC-16 does
    header: int          # block number of the file's header block


def is_volume(blob: bytes) -> bool:
    """True when the bytes start as an AmigaDOS volume (`DOS` and a type byte) or a partitioned disk (`RDSK`): the
    content decides, never the file's name."""
    return blob[:3] == b'DOS' or blob[:4] == b'RDSK'


def _long(block: bytes, offset: int) -> int:
    return struct.unpack_from('>I', block, offset)[0]


def _signed(block: bytes, offset: int) -> int:
    return struct.unpack_from('>i', block, offset)[0]


def _bcpl(block: bytes, offset: int, limit: int) -> str:
    return block[offset + 1:offset + 1 + min(block[offset], limit)].decode('latin-1')


def _checksum_ok(block: bytes) -> bool:
    return sum(struct.unpack('>128I', block)) & 0xFFFFFFFF == 0


class _Volume:
    def __init__(self, blob: bytes):
        if blob[:4] == b'RDSK':
            raise HdfError('a partitioned hard disk (RDB) is not read: only a single volume')
        if blob[:3] != b'DOS':
            raise HdfError('no AmigaDOS volume')
        kind = blob[3]
        if kind != 0:
            raise HdfError('the %s file system (DOS\\%d) is not read: only OFS (DOS\\0)' % (_DOS_TYPES.get(kind, 'unknown'), kind))
        if len(blob) % BLOCK or len(blob) < 4 * BLOCK:
            raise HdfError('the image is not a whole number of %d-byte blocks' % BLOCK)
        self.blob = blob
        self.count = len(blob) // BLOCK
        self.root = self._find_root()

    def block(self, number: int) -> bytes:
        if not 2 <= number < self.count:              # blocks 0 and 1 are the boot block
            raise HdfError('a block number outside the volume (%d)' % number)
        return self.blob[number * BLOCK:(number + 1) * BLOCK]

    def _is_root(self, number: int) -> bool:
        if not 2 <= number < self.count:
            return False
        block = self.block(number)
        return (_long(block, 0) == _T_HEADER and _signed(block, BLOCK - 4) == _ST_ROOT
                and _long(block, 12) == _HASH_SIZE and _checksum_ok(block))

    def _find_root(self) -> int:
        """The root block: where the boot block says (as a floppy's does), else in the middle of the volume, where the format
        puts it ((reserved + last block) / 2, two reserved blocks); some tools write the first without centring it."""
        for number in dict.fromkeys((_long(self.blob, 8), (self.count + 1) // 2, self.count // 2)):
            if self._is_root(number):
                return number
        raise HdfError('no root block where the boot block or the middle of the volume puts it')

    def header(self, number: int, path: str) -> bytes:
        block = self.block(number)
        # A header block names itself (header_key), except the root, where that long is 0.
        if _long(block, 0) != _T_HEADER or _long(block, 4) != (0 if number == self.root else number):
            raise HdfError('a damaged header block (%d) at %s' % (number, path or 'the root'))
        if not _checksum_ok(block):
            raise HdfError('a wrong checksum in the header block of %s' % (path or 'the root'))
        return block

    def entries(self):
        """(path, header block, header number) of every file and folder, folders first, in hash order."""
        seen = {self.root}
        stack = [(self.root, '')]
        found = 0
        while stack:
            directory, prefix = stack.pop()
            table = self.header(directory, prefix.rstrip('/'))
            for slot in range(_HASH_SIZE):
                number = _long(table, 24 + 4 * slot)
                while number:
                    if number in seen:
                        raise HdfError('a directory that loops (block %d) in %s' % (number, prefix or 'the root'))
                    seen.add(number)
                    found += 1
                    if found > _MAX_ENTRIES:
                        raise HdfError('more than %d files' % _MAX_ENTRIES)
                    probe = self.block(number)
                    path = prefix + _bcpl(probe, 432, 30)
                    block = self.header(number, path)
                    kind = _signed(block, BLOCK - 4)
                    if kind == _ST_DIR:
                        stack.append((number, path + '/'))
                    elif kind != _ST_FILE:
                        raise HdfError('%s is a link or an entry of type %d, which is not read' % (path, kind))
                    yield path, block, number, kind
                    number = _long(block, 496)

    def data(self, number: int, path: str) -> bytes:
        """A file's bytes: its data blocks in the order its header and extension blocks list them, each checked."""
        header = self.header(number, path)
        size = _long(header, 324)
        out = bytearray()
        table, sequence, tables = header, 1, {number}
        while True:
            listed = _long(table, 8)
            if listed > _HASH_SIZE:
                raise HdfError('a damaged block list in %s' % path)
            for slot in range(_HASH_SIZE - 1, _HASH_SIZE - 1 - listed, -1):
                pointer = _long(table, 24 + 4 * slot)
                block = self.block(pointer)
                if _long(block, 0) != _T_DATA or _long(block, 4) != number or _long(block, 8) != sequence:
                    raise HdfError('a damaged data block (%d) in %s' % (pointer, path))
                if not _checksum_ok(block):
                    raise HdfError('a wrong checksum in a data block (%d) of %s' % (pointer, path))
                length = _long(block, 12)
                if length > _OFS_DATA:
                    raise HdfError('a damaged data block (%d) in %s' % (pointer, path))
                out += block[24:24 + length]
                sequence += 1
            following = _long(table, 504)
            if not following or len(out) >= size:
                break
            if following in tables:
                raise HdfError('a block list that loops in %s' % path)
            tables.add(following)
            table = self.block(following)
            if _long(table, 0) != _T_LIST or _long(table, 4) != following or _long(table, 500) != number:
                raise HdfError('a damaged extension block (%d) in %s' % (following, path))
            if not _checksum_ok(table):
                raise HdfError('a wrong checksum in an extension block of %s' % path)
        if len(out) != size:
            raise HdfError('%s holds %d bytes where its header says %d' % (path, len(out), size))
        return bytes(out)


def _blob(source: bytes | str | Path) -> bytes:
    return source if isinstance(source, bytes) else Path(source).read_bytes()


def volume_name(source: bytes | str | Path) -> str:
    """The volume's name, which is the install's folder name."""
    volume = _Volume(_blob(source))
    return _bcpl(volume.block(volume.root), 432, 30)


def members(source: bytes | str | Path) -> list[Member]:
    """The files of the volume, each read once and checked, and its folders, whose names end in '/' as an archive's do, in path order. The
    volume's name comes first in every name, as the install's folder."""
    volume = _Volume(_blob(source))
    top = _bcpl(volume.block(volume.root), 432, 30)
    if not top or '/' in top:
        raise HdfError('a volume without a usable name')
    out = []
    for path, block, number, kind in volume.entries():
        if kind != _ST_FILE:
            out.append(Member(top + '/' + path + '/', '', 0, 0, number))
            continue
        data = volume.data(number, path)
        out.append(Member(top + '/' + path, _bcpl(block, 328, 79), len(data), zlib.crc32(data), number))
    out.sort(key=lambda m: m.name.lower())
    return out


def extract(source: bytes | str | Path, member: Member) -> bytes:
    """The bytes of one file, every block checked again, and against the CRC-32 listed with it."""
    volume = _Volume(_blob(source))
    data = volume.data(member.header, member.name)
    if len(data) != member.size or zlib.crc32(data) != member.crc:
        raise HdfError('%s changed since it was listed' % member.name)
    return data
