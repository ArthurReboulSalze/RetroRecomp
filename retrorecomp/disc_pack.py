"""The discs a game holds, one format for the machines that join it (Retro-Recomp's own code, MIT; read by native/disc_pack.c).

The PlayStation and the PC Engine CD keep formats of their own (`psx_pack`, `pcecd_disc.write_pack`), each with addresses that count from the start of
the executable. Here every offset counts from the start of the pack, so the pack follows any program unchanged (a chosen cover, another build):

    [prefix: the game program, or nothing][sectors...][table][trailer]

    table    u32 discs, u32 0; per disc: u32 tracks, i32 lead-out; per track (36 bytes): u32 number, u32 kind (0 CD audio, 1 Mode 1, 2 Mode 2),
             u32 bytes per sector, i32 index0, i32 stored, i32 start, i32 length, u64 offset
    trailer  64 bytes: SHA-256 of the table, u64 bytes of the pack (sectors and table), u64 offset of the table, u32 bytes of the table, u32 version (1),
             b'RRDISCP1'; nothing may follow it

All numbers are little-endian. Sectors are numbered as the disc counts them (0 is 00:02:00). `index0` is where a track's pregap begins, `stored` the first of
its sectors the dump holds, `start` its index 01, `length` the sectors from there. The sectors are the dump's own bytes: raw 2,352 with their headers
and sub-headers, 2,336 or 2,048 when the dump has no more; CD audio little-endian. A CHD is decoded, so it and the CUE/BIN set it was made from
give the same pack. Sub-channel data is not kept.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
import shutil
import struct
from typing import Iterable

from . import psx_disc

MAGIC = b'RRDISCP1'
VERSION = 1
TRAILER = struct.Struct('<32sQQII8s')
_HEAD, _DISC, _TRACK = struct.Struct('<II'), struct.Struct('<Ii'), struct.Struct('<IIIiiiiQ')
KINDS = {'AUDIO': (0, 2352), 'MODE1/2352': (1, 2352), 'MODE1/2048': (1, 2048), 'MODE2/2352': (2, 2352), 'MODE2/2336': (2, 2336)}
MAX_DISCS = 16
LEAD_IN = 150                  # the sectors before 00:02:00, which a dump of track 1 sometimes holds
CHUNK_SECTORS = 4096


class PackError(ValueError):
    pass


@dataclass(frozen=True)
class PackTrack:
    number: int
    kind: int
    sector_bytes: int
    index0: int
    stored: int
    start: int
    length: int
    offset: int


@dataclass(frozen=True)
class Pack:
    base: int                  # of the pack in its file
    size: int                  # sectors and table, without the trailer
    table_sha256: str
    discs: tuple               # ((tracks, lead-out), ...)


def shift_of(disc: psx_disc.Disc) -> int:
    """What turns the readers' numbering into the disc's (0 is 00:02:00). The readers differ where the dump holds a pregap of track 1: a CUE sheet's index 01 is
    then sector 0, a CHD's is the length of that pregap. On the disc, index 01 of track 1 is at 0, unless the dump holds sectors before it: exactly two
    seconds of them are the lead-in itself, any other number lies after 00:02:00 (CD-i Ready, hidden audio) and pushes index 01 along."""
    first = disc.tracks[0]
    return (0 if first.stored_pregap == LEAD_IN else first.stored_pregap) - first.start


def tracks_of(disc: psx_disc.Disc, offset: int = 0) -> tuple[PackTrack, ...]:
    """The tracks of a disc as the pack holds them, the first at `offset`."""
    shift, out = shift_of(disc), []
    for track in disc.tracks:
        if track.mode not in KINDS:
            raise PackError(f'{disc.path.name}: track {track.number} is {track.mode}')
        kind, unit = KINDS[track.mode]
        start = track.start + shift
        pregap = track.pregap if track.number > 1 else track.stored_pregap
        out.append(PackTrack(track.number, kind, unit, start - pregap, start - track.stored_pregap, start, track.length, offset))
        offset += (track.stored_pregap + track.length) * unit
    return tuple(out)


def _sectors(track: psx_disc.Track, unit: int):
    """The bytes of a track from its first stored sector, `unit` bytes of each (the source exchanges the bytes of a MOTOROLA image itself)."""
    source, stride = track.source, track.source.stride
    at, left = track.offset - track.stored_pregap * stride, track.stored_pregap + track.length
    while left:
        count = min(left, CHUNK_SECTORS)
        data = source.read(at, (count - 1) * stride + unit)
        yield data if stride == unit else b''.join(data[i * stride:i * stride + unit] for i in range(count))
        at += count * stride
        left -= count


def write(discs: Iterable[psx_disc.Disc], output: Path, program: Path | None = None) -> Pack:
    """The pack of these discs at `output`, after a copy of `program` when there is one. Written beside and moved into place: an interrupted write leaves no file
    that looks complete. The player's files are only read."""
    discs, output = list(discs), Path(output)
    if not 1 <= len(discs) <= MAX_DISCS:
        raise PackError(f'{len(discs)} discs in a game (1 to {MAX_DISCS})')
    output.parent.mkdir(parents=True, exist_ok=True)
    partial = output.with_name(output.name + '.partial')
    try:
        with open(partial, 'wb') as stream:
            if program is not None:
                with open(program, 'rb') as source:
                    shutil.copyfileobj(source, stream, 8 << 20)
            base, rows = stream.tell(), []
            for disc in discs:
                tracks = tracks_of(disc, stream.tell() - base)
                rows.append((tracks, disc.leadout + shift_of(disc)))
                for track, packed in zip(disc.tracks, tracks):
                    if stream.tell() - base != packed.offset:
                        raise PackError(f'{disc.path.name}: track {packed.number} is not where the table says')
                    for data in _sectors(track, packed.sector_bytes):
                        stream.write(data)
            at = stream.tell() - base
            table = _HEAD.pack(len(rows), 0) + b''.join(
                _DISC.pack(len(tracks), leadout) + b''.join(_TRACK.pack(t.number, t.kind, t.sector_bytes, t.index0, t.stored, t.start, t.length, t.offset) for t in tracks)
                for tracks, leadout in rows)
            stream.write(table + TRAILER.pack(hashlib.sha256(table).digest(), at + len(table), at, len(table), VERSION, MAGIC))
        if program is not None:
            shutil.copymode(program, partial)          # the game stays executable (Linux)
        partial.replace(output)
    finally:
        partial.unlink(missing_ok=True)
    pack = find(output)
    if pack is None or pack.discs != tuple(rows) or pack.base != base:
        raise PackError(f'{output.name}: the pack does not read back as it was written')
    return pack


def attach(program: Path, pack: Path, output: Path) -> Pack:
    """`program` followed by the pack file `pack` at `output`: its offsets count from its own start, so its bytes are copied as they are."""
    partial = Path(output).with_name(Path(output).name + '.partial')
    try:
        with open(partial, 'wb') as stream:
            for part in (program, pack):
                with open(part, 'rb') as source:
                    shutil.copyfileobj(source, stream, 8 << 20)
        shutil.copymode(program, partial)
        partial.replace(output)
    finally:
        partial.unlink(missing_ok=True)
    found = find(output)
    if found is None or found.base != Path(program).stat().st_size:
        raise PackError(f'{Path(output).name}: the pack does not follow the program')
    return found


def find(path: Path, end: int | None = None) -> Pack | None:
    """The pack the file holds (its bytes up to `end`, its length by default), None when it holds none. PackError for a damaged one."""
    with open(path, 'rb') as stream:
        if end is None:
            end = stream.seek(0, 2)
        if end < TRAILER.size:
            return None
        stream.seek(end - TRAILER.size)
        digest, size, at, length, version, magic = TRAILER.unpack(stream.read(TRAILER.size))
        if magic != MAGIC:
            return None
        base = end - TRAILER.size - size
        if version != VERSION or base < 0 or at > size or at + length != size:
            raise PackError(f'{Path(path).name}: a damaged disc pack, or one of another version')
        stream.seek(base + at)
        table = stream.read(length)
    if len(table) != length or hashlib.sha256(table).digest() != digest:
        raise PackError(f'{Path(path).name}: a damaged disc table')
    try:
        (count, zero), position, discs = _HEAD.unpack_from(table), _HEAD.size, []
        for _ in range(count):
            tracks, leadout = _DISC.unpack_from(table, position)
            position += _DISC.size
            discs.append((tuple(PackTrack(*_TRACK.unpack_from(table, position + n * _TRACK.size)) for n in range(tracks)), leadout))
            position += tracks * _TRACK.size
    except struct.error:
        position = -1
    if position != length or zero:
        raise PackError(f'{Path(path).name}: a damaged disc table')
    return Pack(base, size, digest.hex(), tuple(discs))
