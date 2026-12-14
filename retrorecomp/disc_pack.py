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

That is version 1: the sectors as they are. **Version 2** holds the same stream of sectors cut in blocks, each compressed on its own (zstd) and kept as it is when that
does not make it smaller:

    [prefix][blocks...][table][index][trailer]

    table    as version 1's, byte for byte: a track's `offset` is its place in the stream of sectors, not in the file
    index    u32 sectors in a block (8), u32 blocks, u32 zstd version (10507 for 1.5.7), u32 level; per block, in the stream's order: u32 (codec << 24 | bytes held),
             u32 CRC-32 of the block's sectors. Codec 0: held as they are, 1: zstd, 2: one FLAC frame without the
             stream's beginning (CD audio only, disc_encoder.py), 3: the zstd of the 2,048 bytes of data of raw Mode 1 sectors, whose other 304
             are made again (native/disc_pack_sector.c); its CRC-32 is of the data. A block holds sectors of one track; a track's last one may be shorter
    trailer  as version 1's, version 2: its digest and its length cover the table and the index; the blocks follow one another from the start of the pack

A game reads both. The converter compresses only with the pinned release of zstd, so a disc gives one file whatever the PC: its own Python's
(`compression.zstd`, 3.14 and later), else the libzstd of Pillow's Linux wheel (the Linux converter, built with 3.13, holds it) or of the system
(`_library_zstd`). With neither, the pack is of version 1 and the conversion's messages say so. The games decode with the decoder of the pinned libchdr
(`stage_decoder`).
"""
from __future__ import annotations

from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
import ctypes
from dataclasses import dataclass
import hashlib
import importlib.util
from itertools import repeat
from pathlib import Path
import shutil
import struct
from typing import Callable, Iterable
import zlib

from . import psx_disc

try:
    from compression import zstd
except ImportError:            # Python before 3.14 (the Linux converter): see _library_zstd
    zstd = None

MAGIC = b'RRDISCP1'
VERSION, COMPRESSED = 1, 2     # the sectors as they are; in blocks
BLOCK_SECTORS = 8
ZSTD_VERSION, ZSTD_LEVEL = (1, 5, 7), 12      # in the stamp with this file: another release or level may give other bytes for the same disc
STORED, ZSTD, FLAC, DATA = 0, 1, 2, 3       # a block's codec
SPARE = 64 << 20               # left free on the disk beside what a pack needs
TRAILER = struct.Struct('<32sQQII8s')
_HEAD, _DISC, _TRACK = struct.Struct('<II'), struct.Struct('<Ii'), struct.Struct('<IIIiiiiQ')
_INDEX, _BLOCK = struct.Struct('<IIII'), struct.Struct('<II')
KINDS = {'AUDIO': (0, 2352), 'MODE1/2352': (1, 2352), 'MODE1/2048': (1, 2048), 'MODE2/2352': (2, 2352), 'MODE2/2336': (2, 2336)}
MAX_DISCS = 16
SYNC = b'\0' + b'\xff' * 10 + b'\0'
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

    @property
    def sectors(self) -> int:
        return self.start - self.stored + self.length


@dataclass(frozen=True)
class Pack:
    base: int                  # of the pack in its file
    size: int                  # everything of it but the trailer
    table_sha256: str          # of the table, and of the index
    discs: tuple               # ((tracks, lead-out), ...)
    version: int = VERSION
    block_sectors: int = 0     # version 2
    blocks: tuple = ()         # version 2: ((codec, bytes held, CRC-32), ...)

    @property
    def sector_bytes(self) -> int:
        """Of all the sectors, as they are on the disc."""
        return sum(track.sectors * track.sector_bytes for tracks, _ in self.discs for track in tracks)

    def describe(self) -> str:
        """One line of a conversion's messages."""
        return (f'the disc takes {(self.size + TRAILER.size) / 1e6:.0f} MB of the game ({self.sector_bytes / 1e6:.0f} MB of sectors'
                + (').' if self.version == COMPRESSED else f'; not compressed: this Python has no zstd {".".join(map(str, ZSTD_VERSION))}).'))

    def metadata(self) -> dict:
        """For a conversion report."""
        row = {'format': MAGIC.decode(), 'version': self.version, 'sector_bytes': self.sector_bytes, 'pack_bytes': self.size + TRAILER.size}
        if self.version == COMPRESSED:
            row |= {'codec': 'zstd ' + '.'.join(map(str, ZSTD_VERSION)), 'level': ZSTD_LEVEL, 'block_sectors': self.block_sectors, 'blocks': len(self.blocks),
                    'blocks_held_as_they_are': sum(codec == STORED for codec, _, _ in self.blocks), 'blocks_in_flac': sum(codec == FLAC for codec, _, _ in self.blocks),
                    'blocks_of_data_alone': sum(codec == DATA for codec, _, _ in self.blocks)}
        return row


class _LibraryZstd:
    """What this file uses of `compression.zstd`, from a libzstd loaded by ctypes: the same release at the same level gives the same bytes. ctypes releases
    the interpreter's lock during a call, so the blocks are still compressed side by side."""

    ZstdError = PackError       # what its functions raise: the name the module gives its own error

    def __init__(self, library: ctypes.CDLL):
        size, pointer, text = ctypes.c_size_t, ctypes.c_void_p, ctypes.c_char_p
        for name, result, arguments in (('ZSTD_versionNumber', ctypes.c_uint, []), ('ZSTD_createCCtx', pointer, []), ('ZSTD_freeCCtx', size, [pointer]),
                                        ('ZSTD_CCtx_setParameter', size, [pointer, ctypes.c_int, ctypes.c_int]), ('ZSTD_compressBound', size, [size]),
                                        ('ZSTD_compress2', size, [pointer, pointer, size, text, size]), ('ZSTD_decompress', size, [pointer, size, text, size]),
                                        ('ZSTD_getFrameContentSize', ctypes.c_ulonglong, [text, size]), ('ZSTD_isError', ctypes.c_uint, [size])):
            function = getattr(library, name)
            function.restype, function.argtypes = result, arguments
        self._library = library
        number = library.ZSTD_versionNumber()
        self.zstd_version_info = (number // 10000, number // 100 % 100, number % 100)

    def compress(self, data: bytes, level: int) -> bytes:
        library, data = self._library, bytes(data)
        context, room = library.ZSTD_createCCtx(), library.ZSTD_compressBound(len(data))
        out = ctypes.create_string_buffer(room)
        try:
            if not context or library.ZSTD_isError(library.ZSTD_CCtx_setParameter(context, 100, level)):      # 100: ZSTD_c_compressionLevel
                raise PackError('zstd does not start')
            made = library.ZSTD_compress2(context, out, room, data, len(data))
            if library.ZSTD_isError(made):
                raise PackError('zstd cannot compress a block of the disc')
            return ctypes.string_at(out, made)
        finally:
            library.ZSTD_freeCCtx(context)

    def decompress(self, data: bytes) -> bytes:
        library = self._library
        room = library.ZSTD_getFrameContentSize(data, len(data))
        if room > BLOCK_SECTORS * 2352:          # more than a block, or an unknown or wrong frame (all ones)
            raise PackError('a block of the disc is not a zstd frame of a block')
        out = ctypes.create_string_buffer(max(1, room))
        made = library.ZSTD_decompress(out, room, data, len(data))
        if library.ZSTD_isError(made):
            raise PackError('a block of the disc does not decode')
        return ctypes.string_at(out, made)


def _libraries() -> list[str]:
    """Where a libzstd may be: Pillow's Linux wheel carries its own (in the frozen converter too), then the system's."""
    found = importlib.util.find_spec('PIL')
    beside = sorted((Path(found.origin).parent.parent / 'pillow.libs').glob('libzstd*.so*')) if found and found.origin else []
    return [*map(str, beside), 'libzstd.so.1']


def _library_zstd(names: Iterable[str] | None = None) -> _LibraryZstd | None:
    """The pinned release among these libraries, or None."""
    for name in _libraries() if names is None else names:
        try:
            module = _LibraryZstd(ctypes.CDLL(name))
        except (OSError, AttributeError):
            continue
        if module.zstd_version_info == ZSTD_VERSION:
            return module
    return None


if zstd is None or tuple(zstd.zstd_version_info) != ZSTD_VERSION:
    zstd = _library_zstd() or zstd


def can_compress() -> bool:
    return zstd is not None and tuple(zstd.zstd_version_info) == ZSTD_VERSION


# native/disc_pack.c is compiled with the decoder beside it: one C file, zstd's own single-file decoder (BSD), from the pinned libchdr.
# The CD audio's decoder is dr_flac, a header of the same checkout, around native/disc_pack_sound.c.
SOURCES = ('disc_pack.c', 'disc_pack_sector.c', 'disc_pack_sound.c', 'zstddeclib.c')
FILES = ('disc_pack.c', 'disc_pack.h', 'disc_pack_sector.c', 'disc_pack_sound.c')       # of native/
DECODER_CMAKE = 'set_source_files_properties(zstddeclib.c disc_pack_sound.c PROPERTIES COMPILE_OPTIONS "-O2;-w")'


def stage_decoder(project: Path, emit: Callable[[str], None] = print) -> None:
    """The decoders and their headers in a project that compiles `disc_pack.c`, written only when they change."""
    from . import pcecd_build
    from .conversion_common import write_if_changed
    checkout = pcecd_build.ensure_libchdr(emit)
    zstd_folder = checkout / 'deps' / ('zstd-' + '.'.join(map(str, ZSTD_VERSION)))
    for path in (zstd_folder / 'zstddeclib.c', zstd_folder / 'zstd.h', zstd_folder / 'zstd_errors.h', checkout / 'include/dr_libs/dr_flac.h'):
        write_if_changed(Path(project) / path.name, path.read_bytes())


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


def _block(data: bytes, kind: int, sector: int, encoder=None) -> tuple[int, bytes, int]:
    """(codec, the bytes held, the CRC-32 of the sectors) of a block, decoded again before it is believed (by the encoder itself for a FLAC frame)."""
    if encoder is not None and kind == 0:
        held = encoder.sound(data)
        return (FLAC, held, zlib.crc32(data)) if 0 < len(held) < len(data) else (STORED, data, zlib.crc32(data))
    codec, kept = ZSTD, data
    if encoder is not None and kind == 1 and len(data) % 2352 == 0 and data[:12] == SYNC:
        alone = encoder.data(data, sector)
        if alone:
            codec, kept = DATA, alone
    held = zstd.compress(kept, level=ZSTD_LEVEL)
    if zstd.decompress(held) != kept:
        raise PackError('a block of the disc does not decode to what it was made from')
    return (codec, held, zlib.crc32(kept)) if len(held) < len(data) and len(held) <= BLOCK_SECTORS * 2352 else (STORED, data, zlib.crc32(data))


def _require_room(folder: Path, size: int, name: str) -> None:
    free = shutil.disk_usage(folder).free
    if free < size + SPARE:
        raise PackError(f'{name}: not enough free space: {(size + SPARE) / 1e6:.0f} MB needed, {free / 1e6:.0f} MB free')


def write(discs: Iterable[psx_disc.Disc], output: Path, program: Path | None = None, *, compress: bool = False, workers: int = 1, encoder=None) -> Pack:
    """The pack of these discs at `output`, after a copy of `program` when there is one: version 1, or version 2 with `compress` when this Python can
    (`can_compress`), its blocks made by `workers` threads (the same bytes for any number) and its CD audio and its Mode 1 sectors reduced by `encoder` (disc_encoder.Encoder; zstd on whole sectors without it). The free space is checked for the whole discs first. Written beside and
    moved into place: an interrupted write leaves no file that looks complete. The player's files are only read."""
    discs, output = list(discs), Path(output)
    if not 1 <= len(discs) <= MAX_DISCS:
        raise PackError(f'{len(discs)} discs in a game (1 to {MAX_DISCS})')
    compress = compress and can_compress()
    output.parent.mkdir(parents=True, exist_ok=True)
    partial, rows, raw = output.with_name(output.name + '.partial'), [], 0
    for disc in discs:
        tracks = tracks_of(disc, raw)
        rows.append((tracks, disc.leadout + shift_of(disc)))
        raw += sum(track.sectors * track.sector_bytes for track in tracks)
    _require_room(output.parent, raw + (Path(program).stat().st_size if program is not None else 0), output.name)
    try:
        with open(partial, 'wb') as stream, ThreadPoolExecutor(max(1, workers)) as pool:
            if program is not None:
                with open(program, 'rb') as source:
                    shutil.copyfileobj(source, stream, 8 << 20)
            base, done, blocks = stream.tell(), 0, []
            for disc, (tracks, _) in zip(discs, rows):
                for track, packed in zip(disc.tracks, tracks):
                    if done != packed.offset:
                        raise PackError(f'{disc.path.name}: track {packed.number} is not where the table says')
                    size, sector = BLOCK_SECTORS * packed.sector_bytes, packed.stored
                    for data in _sectors(track, packed.sector_bytes):
                        done += len(data)
                        if not compress:
                            stream.write(data)
                            continue
                        for codec, held, check in pool.map(_block, [data[i:i + size] for i in range(0, len(data), size)], repeat(packed.kind),
                                                              range(sector, 1 << 31, BLOCK_SECTORS), repeat(encoder)):
                            stream.write(held)
                            blocks.append((codec, len(held), check))
                        sector += len(data) // packed.sector_bytes
            at = stream.tell() - base
            table = _HEAD.pack(len(rows), 0) + b''.join(
                _DISC.pack(len(tracks), leadout) + b''.join(_TRACK.pack(t.number, t.kind, t.sector_bytes, t.index0, t.stored, t.start, t.length, t.offset) for t in tracks)
                for tracks, leadout in rows)
            if compress:
                table += _INDEX.pack(BLOCK_SECTORS, len(blocks), zstd.zstd_version_info[0] * 10000 + zstd.zstd_version_info[1] * 100 + zstd.zstd_version_info[2], ZSTD_LEVEL)
                table += b''.join(_BLOCK.pack(codec << 24 | held, check) for codec, held, check in blocks)
            stream.write(table + TRAILER.pack(hashlib.sha256(table).digest(), at + len(table), at, len(table), COMPRESSED if compress else VERSION, MAGIC))
        if program is not None:
            shutil.copymode(program, partial)          # the game stays executable (Linux)
        partial.replace(output)
    finally:
        partial.unlink(missing_ok=True)
    pack = find(output)
    if pack is None or pack.discs != tuple(rows) or pack.base != base or pack.blocks != tuple(blocks):
        raise PackError(f'{output.name}: the pack does not read back as it was written')
    return pack


def write_for_game(discs: Iterable[psx_disc.Disc], output: Path, emit: Callable[[str], None] = print) -> Pack:
    """The pack a conversion gives its runs and its game: compressed when this Python can, with the encoder for the tracks that gain by it, as many threads as the PC's common budget gives."""
    from . import core_budget
    discs, workers = list(discs), core_budget.workers(64)
    if not can_compress():
        held = write(discs, output)
        emit(f'Disc: zstd {".".join(map(str, ZSTD_VERSION))} was not found on this PC (Python 3.14, or a libzstd of that release): the game holds the disc '
             f'uncompressed, {held.size / 1e6:.0f} MB.')
        return held
    if not any(track.mode in ('AUDIO', 'MODE1/2352') for disc in discs for track in disc.tracks):
        return write(discs, output, compress=True, workers=workers)
    from .disc_encoder import Encoder
    with Encoder(workers, emit) as encoder:
        return write(discs, output, compress=True, workers=workers, encoder=encoder)


def attach(program: Path, pack: Path, output: Path) -> Pack:
    """`program` followed by the pack file `pack` at `output`: its offsets count from its own start, so its bytes are copied as they are."""
    partial = Path(output).with_name(Path(output).name + '.partial')
    _require_room(partial.parent, Path(program).stat().st_size + Path(pack).stat().st_size, Path(output).name)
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
        if version not in (VERSION, COMPRESSED) or base < 0 or at > size or at + length != size:
            raise PackError(f'{Path(path).name}: a damaged disc pack, or one of another version')
        stream.seek(base + at)
        table = stream.read(length)
    if len(table) != length or hashlib.sha256(table).digest() != digest:
        raise PackError(f'{Path(path).name}: a damaged disc table')
    block_sectors, blocks = 0, ()
    try:
        (count, zero), position, discs = _HEAD.unpack_from(table), _HEAD.size, []
        for _ in range(count):
            tracks, leadout = _DISC.unpack_from(table, position)
            position += _DISC.size
            discs.append((tuple(PackTrack(*_TRACK.unpack_from(table, position + n * _TRACK.size)) for n in range(tracks)), leadout))
            position += tracks * _TRACK.size
        if version == COMPRESSED:
            block_sectors, number, _, _ = _INDEX.unpack_from(table, position)
            position += _INDEX.size
            blocks = tuple((word >> 24, word & 0xffffff, check) for word, check in _BLOCK.iter_unpack(table[position:position + number * _BLOCK.size]))
            position += number * _BLOCK.size
    except struct.error:
        position = -1
    if position != length or zero:
        raise PackError(f'{Path(path).name}: a damaged disc table')
    pack = Pack(base, size, digest.hex(), tuple(discs), version, block_sectors, blocks)
    if version == COMPRESSED and (block_sectors != BLOCK_SECTORS or any(codec not in (STORED, ZSTD, FLAC, DATA) for codec, _, _ in blocks) or sum(held for _, held, _ in blocks) != at
                                  or len(blocks) != sum(-(-track.sectors // block_sectors) for tracks, _ in pack.discs for track in tracks)):
        raise PackError(f'{Path(path).name}: a damaged disc index')
    return pack


class Reader:
    """The sectors of a pack of either version, for the converter: `sectors(track, first, count)` counts from the track's first stored sector."""
    KEPT = 64                  # decoded blocks

    def __init__(self, path: Path, end: int | None = None):
        pack = find(path, end)
        if pack is None:
            raise PackError(f'{Path(path).name} holds no disc')
        self.pack, self.name, self._kept = pack, Path(path).name, OrderedDict()
        self._first, self._at, count = {}, [pack.base], 0          # each track's first block by its place in the stream, each block's place in the file
        for tracks, _ in pack.discs if pack.version == COMPRESSED else ():
            for track in tracks:
                self._first[track.offset] = count
                count += -(-track.sectors // pack.block_sectors)
        for _, held, _ in pack.blocks:
            self._at.append(self._at[-1] + held)
        self._stream = open(path, 'rb')

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self) -> None:
        self._stream.close()

    def _block(self, number: int) -> bytes:
        data = self._kept.pop(number, None)
        if data is None:
            codec, held, check = self.pack.blocks[number]
            if codec not in (STORED, ZSTD):
                raise PackError(f'{self.name}: CD audio and Mode 1 sectors are decoded by the games only')
            self._stream.seek(self._at[number])
            data = self._stream.read(held)
            try:
                data = data if codec == STORED else zstd.decompress(data)
            except (zstd.ZstdError if zstd else AttributeError) as error:
                raise PackError(f'{self.name}: block {number} of the disc is damaged ({error})') from None
            if zlib.crc32(data) != check:
                raise PackError(f'{self.name}: block {number} of the disc is damaged')
            while len(self._kept) >= self.KEPT:
                self._kept.popitem(last=False)
        self._kept[number] = data
        return data

    def sectors(self, track: PackTrack, first: int, count: int) -> bytes:
        count, unit = min(count, track.sectors - first), track.sector_bytes
        if count <= 0:
            return b''
        if self.pack.version == VERSION:
            self._stream.seek(self.pack.base + track.offset + first * unit)
            data = self._stream.read(count * unit)
        else:
            size = self.pack.block_sectors
            blocks = [self._block(self._first[track.offset] + n) for n in range(first // size, (first + count - 1) // size + 1)]
            data = b''.join(blocks)[first % size * unit:][:count * unit]
        if len(data) != count * unit:
            raise PackError(f'{self.name}: the disc is shorter than its table says')
        return data
