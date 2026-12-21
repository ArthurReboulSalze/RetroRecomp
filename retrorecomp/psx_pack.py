"""The disc pack of a PlayStation game (Retro-Recomp's own code, MIT): the player's disc as the core reads it.

The machine (native/psx_machine/psx_session.c) reads its discs through a virtual file system that serves the files a pack names.
A pack is a manifest at the end of a file, after the data it describes:

    [prefix: the game program, or nothing][data...][manifest][trailer: b'RRPSXPK1', u64 manifest offset, u64 manifest size]

Two kinds of pack carry the same manifest:

* **in place** (the conversion's reference runs): the data of the player's files stays where it is; the manifest names those
  files by path (`source <n> <path>`) and only the sheets we write are stored in the pack;
* **embedded** (the exported game): every byte the core reads is appended to the game program, so the game holds the whole disc
  and reads it in place, as the adventure games are packed. An EBOOT keeps its compressed blocks: they are inflated as they are read.

The core loads one sheet per disc: the player's CloneCD control file, or a CUE sheet we write from the disc's own geometry (for a
CUE/BIN set, a bare image, an ISO and an EBOOT). Names inside the pack are ours (`disc1.cue`, `disc1-1.bin`...): a player's file
name never reaches the core.
"""
from __future__ import annotations

import shutil
import struct
from dataclasses import dataclass
from pathlib import Path

from . import psx_disc

MAGIC = b'RRPSXPK1'
FORMAT_LINE = 'RRPSX-PACK 1'
CHUNK = 8 * 1024 * 1024
PLAYLIST = 'discs.m3u'              # a game of several discs: their sheets, one a line (psx_session.c gives it to the core)
_GAP_LEAST, _GAP_MOST = 75, 150     # a stored gap of an audio track: one second (a seek may land 74 sectors early) to two


@dataclass
class _Entry:
    name: str
    kind: str                  # 'raw', 'pbp', 'chd' or 'text'
    path: Path | None = None   # raw/pbp/chd: the player's file
    offset: int = 0
    size: int = 0
    text: bytes = b''
    image: int = 0             # pbp
    data: int = 0
    blocks: int = 0


def _msf(frames: int) -> str:
    return f'{frames // 4500:02d}:{frames // 75 % 60:02d}:{frames % 75:02d}'


def _stored_gap(track: psx_disc.Track, previous: psx_disc.Track | None) -> int:
    """The sectors of a CD-audio track's gap that a CUE sheet left at the end of the track before it; 0 when it has none.

    A sheet may list only the INDEX 01 of its audio tracks while the image keeps their two-second gaps, as digital silence, before
    each one (Tobal No. 1). The console's table of contents gives a track's start in whole seconds, so a game that seeks to that
    start can land up to 74 sectors early: on the disc, in the gap, which already belongs to the track. Without the gap in the sheet
    it lands in the track before, and the auto-pause stops the sound at the track change: Tobal restarts it for ever and its fight
    has no music. The silence decides, from one second (those 74 sectors) up to the usual two, and it changes nothing else: the
    positions on the disc stay, and the only sectors that change track hold no sound."""
    if (not track.audio or track.pregap or previous is None or not previous.audio or previous.source is not track.source):
        return 0
    stride = track.source.stride
    silent = 0
    while silent < min(_GAP_MOST, previous.length - 1):
        if any(track.source.read(track.offset - (silent + 1) * stride, psx_disc.SECTOR)):
            break
        silent += 1
    return silent if silent >= _GAP_LEAST else 0


def _cue_for(disc: psx_disc.Disc, names: dict) -> bytes:
    """A CUE sheet of the disc's tracks over the pack's files (`names`: source object -> pack name)."""
    lines = []
    current = None
    previous = None
    for track in disc.tracks:
        source = track.source
        if source is not current:
            kind = 'MOTOROLA' if getattr(source, 'swap', False) else 'BINARY'
            lines.append(f'FILE "{names[id(source)]}" {kind}')
            current = source
        # An ISO holds the files' bytes only; a PlayStation disc is Mode 2, and the console's BIOS refuses any other.
        lines.append(f"  TRACK {track.number:02d} {'MODE2/2048' if disc.container == 'iso' else track.mode}")
        stride = source.stride
        position = track.offset // stride
        unstored = track.pregap - track.stored_pregap
        if unstored and track.number > 1:
            lines.append(f'    PREGAP {_msf(unstored)}')
        gap = track.stored_pregap or (_stored_gap(track, previous) if disc.container in ('cue', 'chd') else 0)
        if gap:
            lines.append(f'    INDEX 00 {_msf(position - gap)}')
        lines.append(f'    INDEX 01 {_msf(position)}')
        previous = track
    return ('\r\n'.join(lines) + '\r\n').encode('ascii')


def entries(path: Path) -> tuple[list[_Entry], list[str]]:
    """The files of every disc of `path` and the sheet the core loads for each disc."""
    path = Path(path)
    out: list[_Entry] = []
    sheets: list[str] = []
    for index in range(psx_disc.disc_count(path)):
        disc = psx_disc.open_disc(path, index)
        try:
            stem = f'disc{index + 1}'
            if disc.container == 'ccd':
                image, sub = disc.sources[0], disc.sources[1] if len(disc.sources) > 1 else None
                ccd = disc.path
                out.append(_Entry(f'{stem}.ccd', 'raw', ccd, 0, ccd.stat().st_size))
                out.append(_Entry(f'{stem}.img', 'raw', image.path, 0, image.size))
                if sub is not None:
                    out.append(_Entry(f'{stem}.sub', 'raw', sub.path, 0, sub.size))
                sheets.append(f'{stem}.ccd')
                continue
            names = {}
            for number, source in enumerate(disc.sources, start=1):
                name = f'{stem}-{number}.bin'
                names[id(source)] = name
                if isinstance(source, psx_disc._ChdSource):
                    # The CHD's sectors, decoded (never the compressed file: the core reads raw sectors).
                    out.append(_Entry(name, 'chd', source.path, 0, source.size))
                elif isinstance(source, psx_disc._PbpSource):
                    # The image ends at the disc's lead-out (its last block is padded to 16 sectors). Some PSP tools write a table of
                    # contents of their own, the same for every disc (one data track, lead-out 27:19:22): the image then holds far more
                    # than that lead-out, and the disc cut there stopped the game after the PlayStation logo (Arthur's French Command &
                    # Conquer and Red Alert, 21 December 2026). The data the EBOOT holds wins when it goes past the lead-out by more than
                    # the padding of one block.
                    image_offset = psx_disc.pbp_info(path).images[index]
                    size = _pbp_frames(disc, source) * psx_disc.SECTOR
                    out.append(_Entry(name, 'pbp', source.path, image=image_offset, data=_pbp_data_base(path, image_offset),
                                      blocks=len(source.blocks), size=size))
                else:
                    out.append(_Entry(name, 'raw', source.path, 0, source.size))
            out.append(_Entry(f'{stem}.cue', 'text', text=_cue_for(disc, names)))
            sheets.append(f'{stem}.cue')
            sbi = None if disc.container == 'pbp' and disc.count > 1 else _sbi_beside(disc.path)
            if sbi is not None:
                # LibCrypt (1.15.7): a PAL disc's sub-channel record, which the core reads beside the sheet it loads (CDAccess_Image).
                out.append(_Entry(f'{stem}.sbi', 'raw', sbi, 0, sbi.stat().st_size))
        finally:
            disc.close()
    if len(sheets) > 1:
        # The core can change only to a disc it was given when the game loads: it loads this playlist, not the first sheet alone.
        out.append(_Entry(PLAYLIST, 'text', text=('\r\n'.join(sheets) + '\r\n').encode('ascii')))
    return out, sheets


def _pbp_frames(disc, source) -> int:
    """The sectors an EBOOT disc gives the core: its lead-out, or the data the EBOOT holds when that goes past the lead-out by more than
    one block's padding (a PSP tool's own table of contents: `short_tables`)."""
    held = len(source.blocks) * psx_disc.PBP_BLOCK_SECTORS
    return held if held - disc.leadout > psx_disc.PBP_BLOCK_SECTORS else min(disc.leadout, held)


def short_tables(path) -> list[int]:
    """The discs (1 the first) of an EBOOT whose table of contents ends before the data it holds: the data was used (said in the log and the
    report, so such a dump is seen at once)."""
    path = Path(path)
    if path.suffix.lower() != '.pbp':
        return []
    out = []
    for index in range(psx_disc.disc_count(path)):
        disc = psx_disc.open_disc(path, index)
        try:
            source = disc.sources[0]
            if isinstance(source, psx_disc._PbpSource) and _pbp_frames(disc, source) > disc.leadout:
                out.append(index + 1)
        finally:
            disc.close()
    return out


AUDIO_SAMPLES = 64          # sectors read across the data an EBOOT holds, to tell CD audio from data and padding
AUDIO_SHARE = 8             # CD audio when at least one in eight of them is neither a data sector (sync) nor zeros
AUDIO_FOUND = 4             # and at least this many: a few odd sectors are not music


def unlisted_audio(path) -> list[int]:
    """The discs (1 the first) of an EBOOT whose table of contents lists no audio track while the EBOOT holds CD audio: a PSP tool's own
    table (one data track, `short_tables`). The game sees no music track there, so that music is not heard. CD audio is told from data
    by its first 12 bytes (every data sector starts with the sector sync) and from padding by not being all zeros, on AUDIO_SAMPLES
    sectors spread over the data the EBOOT holds (the file system's own size cannot say where the data ends: a PlayStation disc's volume
    descriptor often counts its audio tracks too, WipEout 2097's does)."""
    path = Path(path)
    out = []
    for number in short_tables(path):
        disc = psx_disc.open_disc(path, number - 1)
        try:
            source = disc.sources[0]
            if any(track.audio for track in disc.tracks) or not isinstance(source, psx_disc._PbpSource):
                continue
            first, span = psx_disc.PBP_BLOCK_SECTORS, source.frames() - 2 * psx_disc.PBP_BLOCK_SECTORS
            if span <= AUDIO_SAMPLES:
                continue
            heard = 0
            for n in range(AUDIO_SAMPLES):
                sector = source.read((first + span * n // AUDIO_SAMPLES) * psx_disc.SECTOR, psx_disc.SECTOR)
                heard += sector[:12] != psx_disc.SYNC and any(sector)
            if heard >= AUDIO_FOUND and heard * AUDIO_SHARE >= AUDIO_SAMPLES:
                out.append(number)
        finally:
            disc.close()
    return out


def _sbi_beside(path) -> Path | None:
    """The LibCrypt sub-channel record (`<name>.sbi`) the player keeps beside a disc's sheet or image, as other emulators read it."""
    path = Path(path)
    for candidate in path.parent.glob(psx_disc.glob_escape(path.stem) + '.*'):
        if candidate.suffix.lower() == '.sbi' and candidate.is_file() and 4 < candidate.stat().st_size <= 1 << 20:
            return candidate
    return None


def _pbp_data_base(path: Path, image: int) -> int:
    """The file offset an EBOOT disc's block offsets count from (psx_disc.read_pbp's rule)."""
    with open(path, 'rb') as f:
        f.seek(image + 0xBFC)
        data_offset = struct.unpack('<I', f.read(4))[0]
    return image + (data_offset if data_offset else 0x100000)


def _copy_decoded(e: _Entry, out) -> None:
    """Write a CHD's sectors as the pack entry names them (psx_disc._ChdSource: the single-BIN layout, audio little-endian)."""
    disc = psx_disc.read_chd(e.path)
    try:
        source = disc.sources[0]
        if source.size != e.size:
            raise psx_disc.DiscError(f'{Path(e.path).name} changed since its pack entry was made')
        step = (CHUNK // psx_disc.SECTOR) * psx_disc.SECTOR
        for offset in range(0, e.size, step):
            out.write(source.read(offset, min(step, e.size - offset)))
    finally:
        disc.close()


def _manifest(lines: list[str]) -> bytes:
    return ('\n'.join([FORMAT_LINE, *lines]) + '\n').encode('utf-8')


def _trailer(offset: int, size: int) -> bytes:
    return MAGIC + struct.pack('<QQ', offset, size)


def write_in_place(path: Path, pack: Path) -> Path:
    """A pack file for the conversion's reference runs: the player's files are named where they are (never copied). A CHD's sectors
    are the exception: the core reads raw sectors, so they are decoded into the pack itself (a work file of the conversion)."""
    files, sheets = entries(path)
    sources: dict[Path, int] = {}
    lines = []
    pack = Path(pack)
    pack.parent.mkdir(parents=True, exist_ok=True)
    with open(pack, 'wb') as f:
        for e in files:
            if e.kind == 'text':
                lines.append(f'file {e.name} raw 0 {f.tell()} {len(e.text)}')
                f.write(e.text)
                continue
            if e.kind == 'chd':
                lines.append(f'file {e.name} raw 0 {f.tell()} {e.size}')
                _copy_decoded(e, f)
                continue
            if e.path not in sources:
                sources[e.path] = len(sources) + 1
                lines.insert(0, f'source {sources[e.path]} {Path(e.path).resolve()}')
            n = sources[e.path]
            if e.kind == 'raw':
                lines.append(f'file {e.name} raw {n} {e.offset} {e.size}')
            else:
                lines.append(f'file {e.name} pbp {n} {e.image} {e.data} {e.blocks} {e.size}')
        lines += [f'disc {s}' for s in sheets]
        manifest = _manifest(lines)
        body = f.tell()
        f.write(manifest)
        f.write(_trailer(body, len(manifest)))
    return pack


def write_embedded(path: Path, program: Path, output: Path) -> Path:
    """The exported game: the program followed by every byte of the disc the core reads, then the manifest."""
    files, sheets = entries(path)
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    copied: dict[Path, int] = {}       # an EBOOT whose discs share one file is appended once
    with open(output, 'wb') as out:
        with open(program, 'rb') as f:
            shutil.copyfileobj(f, out, CHUNK)
        for e in files:
            if e.kind == 'text':
                lines.append(f'file {e.name} raw 0 {out.tell()} {len(e.text)}')
                out.write(e.text)
            elif e.kind == 'raw':
                start = out.tell()
                with open(e.path, 'rb') as f:
                    f.seek(e.offset)
                    left = e.size
                    while left:
                        chunk = f.read(min(CHUNK, left))
                        if not chunk:
                            raise psx_disc.DiscError(f'{Path(e.path).name} is shorter than its pack entry')
                        out.write(chunk)
                        left -= len(chunk)
                lines.append(f'file {e.name} raw 0 {start} {e.size}')
            elif e.kind == 'chd':
                lines.append(f'file {e.name} raw 0 {out.tell()} {e.size}')
                _copy_decoded(e, out)
            else:
                if e.path not in copied:
                    copied[e.path] = out.tell()
                    with open(e.path, 'rb') as f:
                        shutil.copyfileobj(f, out, CHUNK)
                base = copied[e.path]
                lines.append(f'file {e.name} pbp 0 {base + e.image} {base + e.data} {e.blocks} {e.size}')
        lines += [f'disc {s}' for s in sheets]
        manifest = _manifest(lines)
        offset = out.tell()
        out.write(manifest)
        out.write(_trailer(offset, len(manifest)))
    shutil.copymode(program, output)     # the game stays executable (Linux)
    return output
