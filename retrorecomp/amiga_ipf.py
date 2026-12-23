"""IPF images (SPS/CAPS) of Amiga floppies: what a disk holds, and whether the machine plays it (MIT).

An IPF does not hold sectors: it describes each track as the mastering machine wrote it, block by block, copy protections included. The
machine is given the file itself and reads those tracks (native/amiga_machine/amiga_ipf.h); this module checks the file first, so that what
the machine does not play is refused before a conversion starts, with the track that stops it:

    a track of variable density             Speedlock, Adam Brierley, the rarer Copylocks: the protection is in a timing not written yet
                                            (the usual Copylock, density 3, is played);
    weak bits                               the protection reads other bytes each time.

It also gives the sectors of the tracks written in the AmigaDOS format (11 sectors of 512 bytes, each with its own checksums), which is how a
disk that starts is told from one that does not. A track in the game's own format has none: its place in that image is zeros, and so is a
track the file calls unformatted, which is reported (`unpack`).

Written from J. Louis-Guerin's « Interchangeable Preservation Format » (version 1.6) and checked against MAME's reader (BSD-3-Clause); the
CAPS library and its code, whose licence is restrictive, are not used. The Atari ST has a reader of its own (`atarist_disk`), for the
sectors of a PC-format track: the two machines share no module, so that a change for one does not touch the other's games.
"""
from __future__ import annotations

import struct
import zlib

FORMAT = 2
SECTORS, SECTOR = 11, 512
CYLINDERS, MOST_CYLINDERS = 80, 84
_AMIGA, _ATARI_ST = 1, 2                                   # INFO's platform codes
_NOISE, _AUTO, _COPYLOCK = 1, 2, 3                         # IMGE's density: unformatted, constant, the usual Copylock
DENSITIES = {3: 'Copylock', 4: 'Copylock', 5: 'Copylock', 6: 'Speedlock', 7: 'Speedlock', 8: 'Adam Brierley', 9: 'Adam Brierley'}
_SYNC, _DATA, _GAP, _RAW, _WEAK = 1, 2, 3, 4, 5            # a block's data elements
_MARK = 0x4489                                             # the MFM cells of the byte $A1 without one clock: the sync of a sector
_BODY = 28 + SECTOR                                        # a sector after its sync: 4 bytes of header, 16 of label, two checksums, the data
_MAX_TRACK = 64 * 1024
_MOST_CELLS = 30000 * 8                                    # MOST_CELLS of amiga_ipf.h
HEAD = 96                                                  # the first bytes of a file, enough for `is_amiga`


class IpfError(ValueError):
    """An image the machine does not play, with the reason."""


def is_amiga(head: bytes) -> bool:
    """Whether an IPF says it is an Amiga disk, from its first `HEAD` bytes. One made for the Atari ST too, or that names no machine, is
    left to the ST, which has always read it."""
    if head[:4] != b'CAPS' or len(head) < 24:
        return False
    at = int.from_bytes(head[4:8], 'big')
    if head[at:at + 4] != b'INFO' or len(head) < at + 76:
        return False
    platforms = struct.unpack_from('>4I', head, at + 60)
    return _AMIGA in platforms and _ATARI_ST not in platforms


def _records(blob: bytes):
    """(kind, record, data after it) of every record, their CRC-32 checked."""
    at = 0
    while at < len(blob):
        if at + 12 > len(blob):
            raise IpfError('the IPF image is cut short')
        kind, size, crc = struct.unpack_from('>4sII', blob, at)
        record = blob[at:at + size]
        if size < 12 or len(record) != size:
            raise IpfError('the IPF image is cut short')
        if zlib.crc32(record[:8] + bytes(4) + record[12:]) != crc:
            raise IpfError('a wrong checksum in the IPF image')
        at += size
        extra = b''
        if kind == b'DATA':
            if size < 28:
                raise IpfError('a damaged record in the IPF image')
            length, _, crc = struct.unpack_from('>3I', record, 12)
            extra = blob[at:at + length]
            if len(extra) != length:
                raise IpfError('the IPF image is cut short')
            if zlib.crc32(extra) != crc:
                raise IpfError('a wrong checksum in the IPF image')
            at += length
        yield kind, record, extra


def _mfm_byte(cells: int) -> int:
    value = 0
    for bit in range(8):
        value = value << 1 | cells >> (14 - 2 * bit) & 1
    return value


class _Track:
    def __init__(self, fields: tuple[int, ...]):
        (self.cylinder, self.head, self.density) = fields[:3]
        self.cells, self.blocks, self.weak = fields[9], fields[10], bool(fields[12] & 1)
        self.key = fields[13]
        self.data = b''

    @property
    def name(self) -> str:
        return f'cylinder {self.cylinder} side {self.head}'

    @property
    def unformatted(self) -> bool:
        return self.density == _NOISE or not self.blocks


def _cells(track: _Track, bits: bool) -> None:
    """Refuse a track the machine cannot lay out: weak bits, or elements that do not add up to the sizes the file gives (the checks of
    amiga_ipf.h)."""
    damaged = IpfError('a damaged track in the IPF image')
    data, total = track.data, 0
    if len(data) < 32 * track.blocks:
        raise damaged
    for index in range(track.blocks):
        size, gap, _, _, _, flags, _, at = struct.unpack_from('>8I', data, 32 * index)
        cells = 0
        while at:
            if at >= len(data):
                raise damaged
            head = data[at]
            at += 1
            if not head:
                break
            width, kind = head >> 5, head & 0x1F
            count = int.from_bytes(data[at:at + width], 'big')
            at += width
            if kind == _WEAK:
                track.weak = True
                return
            length = count if bits and flags & 4 else count * 8
            at += (length + 7) // 8
            if kind not in (_SYNC, _DATA, _GAP, _RAW) or width > 4 or at > len(data):
                raise damaged
            cells += length if kind in (_SYNC, _RAW) else 2 * length
        total += size + gap
        if cells != size or total > _MOST_CELLS:
            raise damaged
    if total != track.cells:
        raise damaged


def _block(data: bytes, index: int, bits: bool) -> tuple[bytearray, list[int]] | None:
    """The bytes of one block without their clock bits, and where its sync marks stand; None when it has weak bits or is not made of
    whole bytes (no AmigaDOS sector is)."""
    encoder, flags, _, at = struct.unpack_from('>4I', data, 32 * index + 16)
    out, marks = bytearray(), []
    if encoder != 1 or not at:
        return None if at else (out, marks)
    while True:
        if at >= len(data):
            raise IpfError('a damaged track in the IPF image')
        head = data[at]
        at += 1
        if not head:
            return out, marks
        width, kind = head >> 5, head & 0x1F
        size = int.from_bytes(data[at:at + width], 'big')
        at += width
        if kind == _WEAK:
            return None
        if bits and flags & 4:
            if size % 8:
                return None
            size //= 8
        chunk = data[at:at + size]
        if len(chunk) != size or not size or len(out) + size > _MAX_TRACK:
            raise IpfError('a damaged track in the IPF image')
        at += size
        if kind in (_DATA, _GAP):
            out += chunk
        elif kind in (_SYNC, _RAW):
            if size % 2:
                return None
            for (cells,) in struct.iter_unpack('>H', chunk):
                if cells == _MARK:
                    marks.append(len(out))
                out.append(_mfm_byte(cells))
        else:
            raise IpfError('a damaged track in the IPF image')


# The four bits of a byte that a long's first half (its odd bits) or second half (its even bits) gives to each of two bytes.
_SPREAD = [sum((value >> bit & 1) << (2 * bit) for bit in range(8)) for value in range(256)]


def _join(odd: bytes, even: bytes) -> bytes:
    """AmigaDOS writes the odd bits of a field, then its even bits."""
    return b''.join((_SPREAD[a] << 1 | _SPREAD[b]).to_bytes(2, 'big') for a, b in zip(odd, even))


def _xor(data: bytes) -> int:
    value = 0
    for (word,) in struct.iter_unpack('>H', data):
        value ^= word
    return value


def _sector(body: bytes, track: int) -> tuple[int, bytes] | None:
    """(number, 512 bytes) of the sector after its sync, or None: another format, another track's, or a checksum that is wrong. A checksum
    is the exclusive or of the field's longs as they stand on the disk, its clock bits out: its odd half is always 0."""
    form, own, number, _ = _join(body[0:2], body[2:4])
    if form != 0xFF or own != track or number >= SECTORS:
        return None
    if struct.unpack_from('>HHHH', body, 20) != (0, _xor(body[:20]), 0, _xor(body[28:])):
        return None
    return number, _join(body[28:28 + SECTOR // 2], body[28 + SECTOR // 2:])


def _sectors(track: _Track, bits: bool) -> dict[int, bytes]:
    """The AmigaDOS sectors of a track, by number: none in a track of the game's own format."""
    found: dict[int, bytes] = {}
    for index in range(track.blocks):
        block = _block(track.data, index, bits)
        if block is None:
            continue
        data, marks = block
        for at in marks:
            body = bytes(data[at + 1:at + 1 + _BODY])
            sector = _sector(body, 2 * track.cylinder + track.head) if at - 1 in marks and len(body) == _BODY else None
            if sector is not None:
                found.setdefault(*sector)
    return found


def unpack(blob: bytes) -> tuple[bytes, tuple[tuple[int, int], ...]]:
    """The sectors of the disk in AmigaDOS order, zeros where it has none, and the (cylinder, head) of its unformatted tracks. IpfError when
    the machine does not play the disk."""
    if blob[:4] != b'CAPS':
        raise IpfError('no IPF image')
    info = None
    tracks: dict[int, _Track] = {}
    for kind, record, extra in _records(blob):
        if kind == b'INFO' and len(record) >= 96:
            info = struct.unpack_from('>21I', record, 12)
        elif kind == b'IMGE' and len(record) >= 80:
            track = _Track(struct.unpack_from('>17I', record, 12))
            if track.key in tracks:
                raise IpfError('a damaged record in the IPF image')
            tracks[track.key] = track
        elif kind == b'DATA':
            key = struct.unpack_from('>I', record, 24)[0]
            if key not in tracks:
                raise IpfError('a damaged record in the IPF image')
            tracks[key].data = extra
    if info is None or info[0] != 1 or info[1] not in (1, 2):
        raise IpfError('the IPF image does not say how it is written')
    platforms = [code for code in info[12:16] if code]
    if platforms and _AMIGA not in platforms:
        raise IpfError('the IPF image is a disk of another machine')
    placed = {(track.cylinder, track.head): track for track in tracks.values()}
    if len(placed) != len(tracks) or any(head > 1 for _, head in placed):
        raise IpfError('a damaged record in the IPF image')
    return _image(placed, info[1] == 2)


def _image(placed: dict[tuple[int, int], _Track], bits: bool):
    written = [cylinder for (cylinder, _), track in placed.items() if not track.unformatted]
    if not written:
        raise IpfError('the IPF image holds no formatted track')
    cylinders = max(CYLINDERS, max(written) + 1)
    if cylinders > MOST_CYLINDERS:
        raise IpfError(f'the disk has {cylinders} cylinders: no drive reads more than {MOST_CYLINDERS}')
    image, unformatted, protected = [], [], []
    for cylinder in range(cylinders):
        for head in (0, 1):
            track = placed.get((cylinder, head))
            sectors: dict[int, bytes] = {}
            if track is None or track.unformatted:
                unformatted.append((cylinder, head))
            else:
                if track.density in (_AUTO, _COPYLOCK) and not track.weak:
                    _cells(track, bits)
                if track.density == _COPYLOCK and track.blocks != SECTORS or track.density not in (_AUTO, _COPYLOCK) or track.weak:
                    protected.append(track)
                elif not protected:
                    sectors = _sectors(track, bits)
            image.append(b''.join(sectors.get(number, bytes(SECTOR)) for number in range(SECTORS)))
    if protected:
        raise IpfError(_why(protected))
    return b''.join(image), tuple(unformatted)


def _why(protected: list[_Track]) -> str:
    names = sorted({'weak bits' if track.weak else DENSITIES.get(track.density, 'unknown density') for track in protected})
    where = protected[0].name if len(protected) == 1 else f'{len(protected)} tracks, the first at {protected[0].name}'
    return f'its copy protection is not played yet: {", ".join(names)} on {where}'
