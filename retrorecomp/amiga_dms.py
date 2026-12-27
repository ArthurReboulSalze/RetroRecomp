"""DMS archives (Disk Masher System) of Amiga floppies: the disk image they hold (MIT).

A DMS archive is a 56-byte header and one record a track, both sides of a cylinder together (11264 bytes), each packed on its own by one of
seven modes: none, SIMPLE (run lengths), QUICK, MEDIUM and DEEP (a sliding window, then run lengths; DEEP with an adaptive Huffman tree) and
HEAVY 1 and 2 (a sliding window with Huffman tables, as LHA's). The window and the tables run on from one track to the next unless a track's flags reset
them. There is no official description of the format. This module was written from a description of it made by reading the source of the Rust
crate `xdms` 0.2.0 (MIT or Apache-2.0), a port of xDMS (André Rodrigues de la Rocha, public domain): the layouts, the constants and the rules
are theirs, no code was copied or translated (licenses/xdms.md).

Every record is checked before and after unpacking: the CRC-16 of its header and of its packed bytes, and the sum of the unpacked track. A
wrong one refuses the archive with the track's number, so a mistake of the archive or of this module never becomes a disk image. Refused
with their reason too: an encrypted archive (it needs its password), a part of a disk, a high-density or an MS-DOS disk. The texts an archive
carries beside the disk (its banner, its FILE_ID.DIZ, the small track some boards added) are not disk data and are left out.
"""
from __future__ import annotations

import struct

FORMAT = 1
CYLINDERS = 80
CYLINDER_BYTES = 2 * 11 * 512
_HEADER, _RECORD = 56, 20
_ENCRYPTED, _HD, _MSDOS = 0x02, 0x10, 0x20             # general information flags
_KEEP, _TABLES, _RUNS = 1, 2, 4                        # track flags: keep the window, new HEAVY tables, HEAVY followed by run lengths
_NOT_A_TRACK = 2048                                    # a « track 0 » this small is a text, not a cylinder
_LIMIT = 32000                                         # no packed or unpacked track is longer
_WINDOW = 0x4000
MODES = ('none', 'SIMPLE', 'QUICK', 'MEDIUM', 'DEEP', 'HEAVY1', 'HEAVY2')


class DmsError(ValueError):
    """An archive that gives no whole disk, with the reason."""


def _crc_table() -> list[int]:
    table = []
    for value in range(256):
        for _ in range(8):
            value = value >> 1 ^ (0xA001 if value & 1 else 0)
        table.append(value)
    return table


_CRC = _crc_table()


def crc16(data: bytes) -> int:
    value = 0
    for byte in data:
        value = value >> 8 ^ _CRC[(value ^ byte) & 0xFF]
    return value


def _distance_tables() -> tuple[bytes, bytes]:
    """The fixed code of a distance's upper six bits, by the next eight bits: the value, and how many of the eight are its own.
    (values, codes of 8 bits each value takes, length): the shorter codes for the nearer distances."""
    values, lengths, value = bytearray(), bytearray(), 0
    for count, width, length in ((1, 32, 3), (3, 16, 4), (8, 8, 5), (12, 4, 6), (24, 2, 7), (16, 1, 8)):
        for _ in range(count):
            values += bytes([value]) * width
            lengths += bytes([length]) * width
            value += 1
    return bytes(values), bytes(lengths)


_UPPER, _WIDTH = _distance_tables()


class _Bits:
    """The bits of a packed track, highest first; zeros past its end, as the packers left them."""
    __slots__ = ('data', 'at', 'held', 'count')

    def __init__(self, data: bytes):
        self.data, self.at, self.held, self.count = data, 0, 0, 0

    def peek(self, n: int) -> int:
        while self.count < n:
            self.held = (self.held << 32) | int.from_bytes(self.data[self.at:self.at + 4].ljust(4, b'\0'), 'big')
            self.at += 4
            self.count += 32
        return self.held >> (self.count - n)

    def skip(self, n: int) -> None:
        self.count -= n
        self.held &= (1 << self.count) - 1

    def read(self, n: int) -> int:
        if not n:
            return 0
        value = self.peek(n)
        self.skip(n)
        return value


class _DeepTree:
    """The adaptive Huffman tree of DEEP: 256 bytes and 58 lengths, each code shortened as it is used."""
    SYMBOLS = 314
    NODES = 2 * SYMBOLS - 1
    ROOT = NODES - 1
    FULL = 0x8000

    def __init__(self):
        n, nodes = self.SYMBOLS, self.NODES
        self.freq = [1] * n + [0] * (n - 1) + [0xFFFF]                    # the last one stops the search for a node's new place
        self.son = [i + nodes for i in range(n)] + [0] * (n - 1)
        self.parent = [0] * nodes + list(range(n))
        for node in range(n, nodes):
            child = 2 * (node - n)
            self.freq[node] = self.freq[child] + self.freq[child + 1]
            self.son[node] = child
            self.parent[child] = self.parent[child + 1] = node

    def _halve(self) -> None:
        n, nodes = self.SYMBOLS, self.NODES
        leaves = [((self.freq[i] + 1) // 2, self.son[i]) for i in range(nodes) if self.son[i] >= nodes]
        freq, son = [f for f, _ in leaves], [s for _, s in leaves]
        for node in range(n, nodes):
            child = 2 * (node - n)
            total = freq[child] + freq[child + 1]
            at = node
            while total < freq[at - 1]:
                at -= 1
            freq.insert(at, total)
            son.insert(at, child)
        self.freq, self.son = freq + [0xFFFF], son
        for node, child in enumerate(son):
            self.parent[child] = node
            if child < nodes:
                self.parent[child + 1] = node

    def used(self, symbol: int) -> None:
        if self.freq[self.ROOT] == self.FULL:
            self._halve()
        freq, son, parent, nodes = self.freq, self.son, self.parent, self.NODES
        node = parent[symbol + nodes]
        while True:
            count = freq[node] = freq[node] + 1
            if count > freq[node + 1]:                                    # out of order: it takes the place of the last smaller one
                other = node + 1
                while count > freq[other + 1]:
                    other += 1
                freq[node], freq[other] = freq[other], count
                mine, theirs = son[node], son[other]
                son[node], son[other] = theirs, mine
                parent[mine] = other
                if mine < nodes:
                    parent[mine + 1] = other
                parent[theirs] = node
                if theirs < nodes:
                    parent[theirs + 1] = node
                node = other
            node = parent[node]
            if not node:
                return

    def read(self, bits: _Bits) -> int:
        node, son, nodes = self.son[self.ROOT], self.son, self.NODES
        while node < nodes:
            node = son[node + bits.read(1)]
        self.used(node - nodes)
        return node - nodes


class _Code:
    """A Huffman code from its symbols' lengths, looked up by the next bits."""

    def __init__(self, lengths: list[int]):
        self.width = max(lengths)
        if not self.width or self.width > 16 or sum(1 << (16 - n) for n in lengths if n) != 1 << 16:
            raise DmsError('a damaged code table')
        self.table: list[tuple[int, int]] = []
        for length in range(1, self.width + 1):
            for symbol, own in enumerate(lengths):
                if own == length:
                    self.table += [(symbol, length)] * (1 << (self.width - length))

    def read(self, bits: _Bits) -> int:
        symbol, length = self.table[bits.peek(self.width)]
        bits.skip(length)
        return symbol


class _Always:
    """The code of a track that uses one symbol: no bit is read for it."""

    def __init__(self, symbol: int):
        self.symbol = symbol

    def read(self, bits: _Bits) -> int:
        return self.symbol


class _Unpacker:
    """What runs on from one track to the next: the window, each mode's place in it, the trees."""

    def __init__(self):
        self.window = bytearray(_WINDOW)
        self.symbols = self.distances = None
        self.reset()

    def reset(self) -> None:
        self.window[:0x3FC8] = bytes(0x3FC8)
        self.quick, self.medium, self.deep, self.heavy = 251, 0x3FBE, 0x3FC4, 0
        self.last = 0
        self.tree = None

    def _copy(self, out: bytearray, at: int, distance: int, length: int, mask: int) -> int:
        window = self.window
        source = at - distance - 1
        for _ in range(length):
            value = window[at & mask] = window[source & mask]
            out.append(value)
            at += 1
            source += 1
        return at & mask

    def _literal(self, out: bytearray, at: int, value: int, mask: int) -> int:
        self.window[at] = value
        out.append(value)
        return (at + 1) & mask

    def unpack_quick(self, bits: _Bits, size: int) -> bytearray:
        out, at = bytearray(), self.quick
        while len(out) < size:
            if bits.read(1):
                at = self._literal(out, at, bits.read(8), 0xFF)
            else:
                length = bits.read(2) + 2
                at = self._copy(out, at, bits.read(8), length, 0xFF)
        self.quick = (at + 5) & 0xFF
        return out

    def unpack_medium(self, bits: _Bits, size: int) -> bytearray:
        out, at = bytearray(), self.medium
        while len(out) < size:
            if bits.read(1):
                at = self._literal(out, at, bits.read(8), 0x3FFF)
                continue
            code = bits.read(8)
            length = _UPPER[code] + 3
            code = (code << _WIDTH[code] | bits.read(_WIDTH[code])) & 0xFF
            low = (code << _WIDTH[code] | bits.read(_WIDTH[code])) & 0xFF
            at = self._copy(out, at, _UPPER[code] << 8 | low, length, 0x3FFF)
        self.medium = (at + 66) & 0x3FFF
        return out

    def unpack_deep(self, bits: _Bits, size: int) -> bytearray:
        if self.tree is None:
            self.tree = _DeepTree()
        out, at, tree = bytearray(), self.deep, self.tree
        while len(out) < size:
            symbol = tree.read(bits)
            if symbol < 256:
                at = self._literal(out, at, symbol, 0x3FFF)
                continue
            code = bits.read(8)
            low = (code << _WIDTH[code] | bits.read(_WIDTH[code])) & 0xFF
            at = self._copy(out, at, _UPPER[code] << 8 | low, symbol - 253, 0x3FFF)
        self.deep = (at + 60) & 0x3FFF
        return out

    @staticmethod
    def _heavy_code(bits: _Bits, count_bits: int, length_bits: int, most: int):
        count = bits.read(count_bits)
        if not count:
            return _Always(bits.read(count_bits))
        if count > most:
            raise DmsError('a damaged code table')
        return _Code([bits.read(length_bits) for _ in range(count)])

    def unpack_heavy(self, bits: _Bits, size: int, flags: int, second: bool) -> bytearray:
        mask, slots = (0x1FFF, 15) if second else (0x0FFF, 14)
        if flags & _TABLES:
            self.symbols = self._heavy_code(bits, 9, 5, 510)
            self.distances = self._heavy_code(bits, 5, 4, 20)
        if self.symbols is None:
            raise DmsError('a track before its code tables')
        out, at = bytearray(), self.heavy & mask
        while len(out) < size:
            symbol = self.symbols.read(bits)
            if symbol < 256:
                at = self._literal(out, at, symbol, mask)
                continue
            slot = self.distances.read(bits)
            if slot != slots - 1:                                         # the last slot repeats the last distance
                self.last = 1 << (slot - 1) | bits.read(slot - 1) if slot else 0
            at = self._copy(out, at, self.last, symbol - 253, mask)
        self.heavy = at
        return out

    def track(self, mode: int, flags: int, packed: bytes, middle: int, size: int) -> bytes:
        if mode == 0:
            return packed[:size]
        if mode == 1:
            return runs(packed, size)
        bits = _Bits(packed)
        if mode in (5, 6):
            out = self.unpack_heavy(bits, middle, flags, mode == 6)
            return runs(out, size) if flags & _RUNS else bytes(out[:size])
        unpack = {2: self.unpack_quick, 3: self.unpack_medium, 4: self.unpack_deep}[mode]
        return runs(unpack(bits, middle), size)


def runs(data: bytes, size: int) -> bytes:
    """The run lengths under the other modes: $90 n v is n times v, $90 $FF v and two bytes a longer run, $90 0 the byte $90."""
    out, at = bytearray(), 0
    try:
        while len(out) < size:
            value = data[at]
            at += 1
            if value != 0x90:
                out.append(value)
                continue
            count = data[at]
            at += 1
            if not count:
                out.append(0x90)
                continue
            value = data[at]
            at += 1
            if count == 0xFF:
                count = data[at] << 8 | data[at + 1]
                at += 2
            out += bytes([value]) * count
    except IndexError:
        raise DmsError('a track that ends too soon') from None
    if len(out) != size:
        raise DmsError('a track longer than it says')
    return bytes(out)


def unpack(blob: bytes) -> bytes:
    """The sectors of the disk an archive holds, 80 cylinders in AmigaDOS order."""
    if blob[:4] != b'DMS!' or len(blob) < _HEADER:
        raise DmsError('no DMS archive')
    if crc16(blob[4:54]) != struct.unpack_from('>H', blob, 54)[0]:
        raise DmsError('a wrong checksum in the header of the DMS archive')
    info, kind = struct.unpack_from('>H', blob, 10)[0], struct.unpack_from('>H', blob, 50)[0]
    if info & _ENCRYPTED:
        raise DmsError('the DMS archive is encrypted: it needs its password')
    if info & _MSDOS or kind == 7:
        raise DmsError('the DMS archive holds no Amiga floppy disk')
    if info & _HD:
        raise DmsError('a DMS archive of a high-density disk is not read')
    disk: dict[int, bytes] = {}
    state = _Unpacker()
    at = _HEADER
    while blob[at:at + 2] == b'TR':
        record = blob[at:at + _RECORD]
        if len(record) < _RECORD or crc16(record[:18]) != struct.unpack_from('>H', record, 18)[0]:
            raise DmsError('a wrong checksum in a track header of the DMS archive')
        number, _, length, middle, size, flags, mode, total, crc = struct.unpack('>HHHHHBBHH', record[2:18])
        packed = blob[at + _RECORD:at + _RECORD + length]
        at += _RECORD + length
        if number >= CYLINDERS or size <= _NOT_A_TRACK:
            continue
        try:
            if len(packed) != length:
                raise DmsError('the archive is cut short')
            if crc16(packed) != crc:
                raise DmsError('a wrong checksum')
            if mode >= len(MODES) or max(length, middle, size) > _LIMIT:
                raise DmsError('an unknown packing (mode %d)' % mode)
            if size != CYLINDER_BYTES:
                raise DmsError('%d bytes where a cylinder has %d' % (size, CYLINDER_BYTES))
            if number in disk:
                raise DmsError('it is there twice')
            data = state.track(mode, flags, packed, middle, size)
            if len(data) != size or sum(data) & 0xFFFF != total:
                raise DmsError('a wrong checksum once unpacked')
        except DmsError as error:
            raise DmsError(f'track {number} of the DMS archive: {error}') from None
        disk[number] = data
        if not flags & _KEEP:
            state.reset()
    missing = [number for number in range(CYLINDERS) if number not in disk]
    if missing:
        listed = ', '.join(map(str, missing[:4])) + (', ...' if len(missing) > 4 else '')
        raise DmsError(f'the DMS archive holds only a part of the disk (missing: track {listed})')
    return b''.join(disk[number] for number in range(CYLINDERS))
