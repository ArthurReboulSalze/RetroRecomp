"""A cover applied to an exported game's executable without converting it again (Arthur, 28 November 2026).

Arthur's rule: a game is never reconverted only for its cover. The cover of an export lives in two places: the Windows icon
resource (RT_GROUP_ICON, what Explorer and the taskbar show) and, on Linux (and in the Master System / Game Gear player on
both systems), the 256 x 256 window icon linked into the program: packed
(resources.window_icon, from 1.20.0) or a BMP (before). Both are rewritten here, on a scratch copy:

1. the copy is unpacked (`upx -d`) when the published file was packed;
2. the icon files are made by the conversion's own code (artwork.prepare_icon, with the game's own tags);
3. Windows: the first icon group is replaced (scummvm_export.apply_icon, UpdateResource);
4. the window icon is overwritten in place, in its own format and room, only where it is found by its exact signature AND its bytes are
   the previous icon's (never a guess: two candidates, or one that is not the previous icon, and the game is skipped);
5. the copy is packed again with the converter's own packing (packing.compact_windows / compact_linux, the same method,
   level and call filter) and tested by UPX;
6. an adventure (ScummVM) keeps its appended game pack, a PlayStation or PC Engine CD game the disc it holds: every member is
   the same bytes before and after (checked), only the index's or trailer's offsets follow the program's new length;
7. the copy starts headless for a few hundred frames (cover_start.start_check: the hidden, silent runner of its machine),
   exit code 0 and the game's own output;
8. the published file is replaced; the previous one is kept beside it as `<name>.cover-backup` (one level: undo_cover);
9. the report records it in a `cover_applied` block (the previous and new SHA-256, the date, the start check), and its
   `export_receipt.sha256` names the new bytes so that the next conversion still finds the game its own and current.
   `packed_candidate_sha256` keeps naming the bytes the conversion replayed: the new bytes are never called replayed.
10. Linux: the launcher's icon (datas/launchers/<identity>.png) is the new cover too.

An interface module (stamp_inputs.INTERFACE_MODULES): no game, host or build stamp moves with it. Nothing here runs while
a conversion of the same game runs (the caller asks the line first, and again just before the file is replaced).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

from PIL import Image

BACKUP = '.cover-backup'
ICON_EDGE = 256
BMP_BYTES = 54 + ICON_EDGE * ICON_EDGE * 4
CHUNK = 1 << 20


class ApplyRefused(ValueError):
    """A game this run leaves as it is; `reason` is the key of the sentence that says why (i18n)."""

    def __init__(self, reason: str, detail: str = ''):
        super().__init__(detail or reason)
        self.reason, self.detail = reason, detail


@dataclass
class Outcome:
    game: object
    applied: bool
    reason: str = ''
    detail: str = ''
    record: dict = field(default_factory=dict)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, 'rb') as stream:
        while block := stream.read(CHUNK):
            digest.update(block)
    return digest.hexdigest()


def _refuse_newer(game, published: Path) -> None:
    """An export a later Retro-Recomp made (batch.newer_export) is never rewritten."""
    from .batch import newer_export
    if newer_export(published.parent, game.identity, [published]):
        raise ApplyRefused('newer_export')


def read_report(game) -> tuple[Path, dict]:
    """The game's conversion report, when it is this export's (its ROM identity and executable name)."""
    from .compiled_games import read_json
    if not game.report:
        raise ApplyRefused('cover_apply_no_report')
    path = Path(game.report)
    try:
        report = read_json(path, limit=64 * 1024 * 1024)
    except (OSError, ValueError):
        raise ApplyRefused('cover_apply_no_report') from None
    rom = report.get('rom') if isinstance(report.get('rom'), dict) else {}
    if rom.get('sha256') not in (None, game.identity) or report.get('executable') not in (None, Path(game.executable).name):
        raise ApplyRefused('cover_apply_not_ours')
    return path, report


def window_bitmap(png: bytes) -> bytes:
    """The window icon as the conversions before 1.20.0 linked it: the 256-pixel square in RGBA, as the BMP Pillow wrote then (a
    40-byte info header, 96 dots an inch). Written here: from Pillow 13.1 on, its own file has another header, of another size."""
    with Image.open(BytesIO(png)) as image:
        pixels = image.convert('RGBA').tobytes('raw', 'BGRA', 0, -1)
        width, height = image.size
    return struct.pack('<2sI4xI', b'BM', 54 + len(pixels), 54) + struct.pack('<IiiHHIIiiII', 40, width, height, 1, 32, 0, len(pixels), 3780, 3780, 0, 0) + pixels


def bitmap_offsets(data: bytes) -> list[int]:
    """Every place holding a BMP of the window icon's exact shape: 'BM', its size, a 54-byte header, a 40-byte info header,
    256 x 256 (either direction), one plane, 32 bits."""
    found, at = [], 0
    while True:
        at = data.find(b'BM', at)
        if at < 0 or at + 54 > len(data):
            return found
        size, offset = struct.unpack_from('<I4xI', data, at + 2)
        header, width, height, planes, bits = struct.unpack_from('<IiiHH', data, at + 14)
        if (size == BMP_BYTES and offset == 54 and header == 40 and width == ICON_EDGE and height in (ICON_EDGE, -ICON_EDGE)
                and planes == 1 and bits == 32 and at + size <= len(data)):
            found.append(at)
        at += 2


def replace_window_bitmap(data: bytearray, previous: bytes | None, new: bytes) -> str:
    """Overwrite the window-icon BMP of an unpacked program in place. 'none' when the program holds no BMP of that shape
    (the Windows host kit draws its window icon from the icon resource), 'replaced' when exactly one holds the previous icon's
    bytes. Anything else refuses: a guess would overwrite bytes of the game."""
    if len(new) != BMP_BYTES:
        raise ApplyRefused('cover_apply_icon_shape')
    places = bitmap_offsets(bytes(data))
    if not places:
        return 'none'
    if previous is None:
        raise ApplyRefused('cover_apply_previous_unknown')
    matching = [at for at in places if bytes(data[at:at + BMP_BYTES]) == previous]
    if len(places) != 1 or len(matching) != 1:
        raise ApplyRefused('cover_apply_icon_ambiguous', f'{len(places)} window-icon candidates, {len(matching)} with the '
                                                         'previous icon')
    data[matching[0]:matching[0] + BMP_BYTES] = new
    return 'replaced'


def packed_icon_offsets(data: bytes) -> list[int]:
    """Every place holding the header of a packed 256 x 256 window icon (resources.packed_icon)."""
    from .resources import icon_header
    header, found, at = icon_header(ICON_EDGE, ICON_EDGE), [], -1
    while (at := data.find(header, at + 1)) >= 0:
        found.append(at)
    return found


def _holds_packed_icon(data: bytes, at: int, planes: bytes) -> bool:
    """Whether the room at `at` holds the picture of `planes` (resources.icon_planes) and zeros after it. The pixels are compared,
    not the packed bytes: another version of liblzma may pack the same picture otherwise."""
    import lzma
    from .resources import ICON_FILTER, ICON_ROOM
    room = data[at + 8:at + ICON_ROOM]
    if len(room) != ICON_ROOM - 8:
        return False
    reader = lzma.LZMADecompressor(lzma.FORMAT_RAW, filters=[ICON_FILTER])
    try:
        return reader.decompress(room, len(planes) + 1) == planes and reader.eof and not reader.unused_data.strip(b'\0')
    except lzma.LZMAError:
        return False


def replace_window_icon(data: bytearray, previous: bytes | None, new: bytes) -> str:
    """Give an unpacked program the window icon `new` in place of `previous` (both the 256-pixel PNG), in the format it carries:
    packed, or the BMP of an earlier export. The answers and the refusals are those of `replace_window_bitmap`."""
    from .resources import ICON_ROOM, icon_planes, window_icon
    places = packed_icon_offsets(bytes(data))
    if not places:
        return replace_window_bitmap(data, window_bitmap(previous) if previous else None, window_bitmap(new))
    if previous is None:
        raise ApplyRefused('cover_apply_previous_unknown')
    with Image.open(BytesIO(new)) as image:
        packed = window_icon(image)
        if image.size != (ICON_EDGE, ICON_EDGE) or len(packed) != ICON_ROOM:
            raise ApplyRefused('cover_apply_icon_shape')
    with Image.open(BytesIO(previous)) as image:
        planes = icon_planes(image)
    matching = [at for at in places if _holds_packed_icon(bytes(data), at, planes)]
    if len(places) != 1 or len(matching) != 1 or bitmap_offsets(bytes(data)):
        raise ApplyRefused('cover_apply_icon_ambiguous', f'{len(places)} packed window-icon candidates, {len(matching)} with the '
                                                         'previous icon')
    data[matching[0]:matching[0] + ICON_ROOM] = packed
    return 'replaced'


def previous_icon_png(game, report: dict, published: Path) -> bytes | None:
    """The 256-pixel icon the export carries now, from somewhere other than the bytes about to be overwritten: the Windows
    icon resource; on Linux the launcher's icon, else the icon the conversion exported beside its report."""
    from .game_details import pe_icon
    try:
        icon = pe_icon(published)
    except (OSError, ValueError, struct.error):
        icon = None
    if icon and icon.startswith(b'\x89PNG'):
        return icon
    candidates = [published.parent / 'datas' / 'launchers' / f'{game.identity}.png']
    report_dir = Path(game.report).parent if game.report else None
    if report_dir is not None:
        candidates += sorted((report_dir / 'artwork').glob('*-icon.png'))
    for path in candidates:
        if path.is_file():
            return path.read_bytes()
    return None


# --- packing ------------------------------------------------------------------------------------------------------------

def _upx_tool() -> Path:
    from . import packing
    from .paths import ASSETS
    tool = ASSETS / ('assets/tools/upx.exe' if os.name == 'nt' else packing.UPX_LINUX)
    expected = packing.UPX_SHA256 if os.name == 'nt' else packing.UPX_LINUX_SHA256
    if not tool.is_file() or hashlib.sha256(tool.read_bytes()).hexdigest() != expected:
        raise ApplyRefused('cover_apply_no_packer')
    return tool


def unpack(path: Path) -> None:
    """`upx -d` in place (the bundled, verified UPX); a refusal leaves the game as it is."""
    from .packing import UPX_TEXT, upx_timeout
    tool = _upx_tool()
    flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
    copy = None
    if os.name != 'nt' and not os.access(tool, os.X_OK):
        copy = Path(tempfile.mkdtemp(prefix='.upx-', dir=path.parent)) / 'upx'
        copy.write_bytes(tool.read_bytes())
        copy.chmod(0o700)
        tool = copy
    try:
        result = subprocess.run((str(tool), '-d', '-q', str(path)), capture_output=True, **UPX_TEXT,
                                timeout=upx_timeout(path), creationflags=flags)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ApplyRefused('cover_apply_unpack_failed', str(exc)) from None
    finally:
        if copy is not None:
            shutil.rmtree(copy.parent, ignore_errors=True)
    if result.returncode:
        raise ApplyRefused('cover_apply_unpack_failed', (result.stderr or result.stdout).strip()[-200:])


def pack(path: Path) -> None:
    """The converter's own packing of this OS (method, level, call filter, `upx -t`); a game it cannot pack is refused
    here rather than published larger than before."""
    from .packing import compact_linux, compact_windows
    outcome = compact_windows(path) if os.name == 'nt' else compact_linux(path)
    if outcome:
        raise ApplyRefused('cover_apply_pack_failed', outcome.get('notice', ''))


# --- an adventure's appended pack ---------------------------------------------------------------------------------------

def split_pack(data: bytes) -> tuple[bytes, list[tuple[str, int, int]] | None]:
    """(the program, the pack's members) of an adventure executable; (data, None) for any other."""
    from .scummvm_export import PACK_MAGIC
    if len(data) < 24 or data[-24:-16] != PACK_MAGIC:
        return data, None
    offset, size = struct.unpack('<QQ', data[-16:])
    raw = data[offset:offset + size]
    entries, position = [], 0
    while position < len(raw):
        (length,) = struct.unpack_from('<H', raw, position)
        name = raw[position + 2:position + 2 + length].decode('utf-8')
        start, length_bytes = struct.unpack_from('<QQ', raw, position + 2 + length)
        entries.append((name, start, length_bytes))
        position += 2 + length + 16
    program_end = min([start for _, start, _ in entries] + [offset])
    return data[:program_end], entries


def members_digest(data: bytes, entries: list[tuple[str, int, int]]) -> str:
    """One digest of every member's name and bytes, in the pack's order: equal before and after = the pack kept."""
    digest = hashlib.sha256()
    for name, start, length in entries:
        digest.update(name.encode('utf-8') + b'\0' + struct.pack('<Q', length) + data[start:start + length])
    return digest.hexdigest()


def pack_payload_sha256(data: bytes, entries: list[tuple[str, int, int]]) -> str:
    """The SHA-256 of the pack's data, from its first member to the end of its last: the game's files, byte for byte (the
    index after them only names offsets)."""
    if not entries:
        return hashlib.sha256(b'').hexdigest()
    first, last = min(start for _, start, _ in entries), max(start + size for _, start, size in entries)
    return hashlib.sha256(data[first:last]).hexdigest()


def join_pack(program: bytes, old: bytes, entries: list[tuple[str, int, int]]) -> bytes:
    """`program` followed by the same members, the index's offsets moved by the program's change of length."""
    from .scummvm_export import PACK_MAGIC
    out = bytearray(program)
    moved = []
    for name, start, length in entries:
        moved.append((name, len(out), length))
        out += old[start:start + length]
    index = len(out)
    for name, start, length in moved:
        raw = name.encode('utf-8')
        out += struct.pack('<H', len(raw)) + raw + struct.pack('<QQ', start, length)
    out += PACK_MAGIC + struct.pack('<QQ', index, len(out) - index)
    return bytes(out)


# --- a disc held after the program (PlayStation, PC Engine CD, the neutral disc pack) ----------------------------------------------------------

PSX_MAGIC, PCECD_MAGIC = b'RRPSXPK1', b'RRPCECD1'
PSX_TRAILER, PCECD_TRAILER = 24, 88
PBP_TABLE = 0x4000                     # an EBOOT disc's block table, from its image offset (psx_session.c, load_pbp_table)


@dataclass
class HeldDisc:
    """The disc a PlayStation game (psx_pack.write_embedded) or a PC Engine CD game (pcecd_build.append_disc) holds after its
    program: [program][disc data][psx: manifest + trailer | pcecd: trailer]. Every offset the runtime reads is absolute in the
    file, so a program of another length moves them all by the same amount; the data between them is never rewritten."""
    kind: str                     # 'psx', 'pcecd' or 'pack' (disc_pack.py: its offsets are its own, so nothing is rewritten)
    program: bytes                # the program's own bytes (image_end): the disc's data starts right after them
    body_end: int                 # where the disc's data ends (psx: the manifest's offset; pcecd and pack: the trailer's)
    files: list                   # psx: (name, kind, offsets, size, blocks) per `file` line; pcecd: one ('disc', ...)
    lines: list                   # psx: the manifest's lines after its format line, `file` lines as None
    sha256: bytes = b''           # pcecd: the 64 hex digits the trailer carries; pack: the whole trailer

    @property
    def program_end(self) -> int:
        return len(self.program)


def _read_at(stream, offset: int, size: int) -> bytes:
    stream.seek(offset)
    data = stream.read(size)
    if len(data) != size:
        raise ApplyRefused('cover_apply_overlay', 'the disc is shorter than its trailer says')
    return data


def _psx_manifest(lines: list, files: list, moved: int) -> bytes:
    """The manifest as psx_pack._manifest writes it, every `file` line's offsets moved by `moved`."""
    from .psx_pack import FORMAT_LINE
    rows, entries = [], iter(files)
    for line in lines:
        if line is not None:
            rows.append(line)
            continue
        name, kind, offsets, size, blocks = next(entries)
        at = ' '.join(str(offset + moved) for offset in offsets)
        rows.append(f'file {name} raw 0 {at} {size}' if kind == 'raw' else f'file {name} pbp 0 {at} {blocks} {size}')
    return ('\n'.join([FORMAT_LINE, *rows]) + '\n').encode('utf-8')


def held_disc(path: Path, end: int | None = None) -> HeldDisc | None:
    """The disc the file at `path` holds when its bytes up to `end` (its length by default) end with a PlayStation pack or a PC
    Engine CD trailer; None when they end with neither. A trailer whose pack is not exactly what an export writes (another
    layout, files outside the game, a program that does not end where the disc starts) refuses: nothing is guessed."""
    with open(path, 'rb') as stream:
        if end is None:
            end = stream.seek(0, os.SEEK_END)
        if end >= PSX_TRAILER and _read_at(stream, end - PSX_TRAILER, 8) == PSX_MAGIC:
            offset, size = struct.unpack('<QQ', _read_at(stream, end - 16, 16))
            if not 0 < size <= 1 << 20 or offset + size + PSX_TRAILER != end:
                raise ApplyRefused('cover_apply_overlay', 'a PlayStation pack whose manifest is not right before its trailer')
            text = _read_at(stream, offset, size)
            try:
                rows = text.decode('utf-8').split('\n')
            except UnicodeDecodeError:
                raise ApplyRefused('cover_apply_overlay', 'an unreadable PlayStation pack manifest') from None
            from .psx_pack import FORMAT_LINE
            if rows[0] != FORMAT_LINE or rows[-1] != '':
                raise ApplyRefused('cover_apply_overlay', 'not a PlayStation pack manifest')
            files, lines = [], []
            for row in rows[1:-1]:
                field = row.split(' ')
                if field[0] == 'disc' and len(field) == 2:
                    lines.append(row)
                elif field[0] == 'file' and len(field) in (6, 8) and field[3] == '0' and all(f.isdigit() for f in field[4:]):
                    numbers = [int(f) for f in field[4:]]
                    if field[2] == 'raw' and len(field) == 6:
                        files.append((field[1], 'raw', numbers[:1], numbers[1], 0))
                    elif field[2] == 'pbp' and len(field) == 8:
                        files.append((field[1], 'pbp', numbers[:2], numbers[3], numbers[2]))
                    else:
                        raise ApplyRefused('cover_apply_overlay', f'an unknown pack line: {row[:60]}')
                    lines.append(None)
                else:       # `source` (a reference run's pack, naming the player's files) or anything we do not write
                    raise ApplyRefused('cover_apply_overlay', f'an unknown pack line: {row[:60]}')
            if not files or _psx_manifest(lines, files, 0) != text:
                raise ApplyRefused('cover_apply_overlay', 'a PlayStation pack manifest not in the form an export writes')
            first, body_end, kind = min(offset for f in files for offset in f[2]), offset, 'psx'
            sha = b''
        elif end >= PCECD_TRAILER and _read_at(stream, end - 8, 8) == PCECD_MAGIC:
            tail = _read_at(stream, end - PCECD_TRAILER, PCECD_TRAILER)
            first, length = struct.unpack_from('<QQ', tail, 64)
            sha, body_end, kind = tail[:64], first + length, 'pcecd'
            if not length or body_end + PCECD_TRAILER != end:
                raise ApplyRefused('cover_apply_overlay', 'a PC Engine CD disc that does not end at its trailer')
            files, lines = [('disc', 'raw', [first], length, 0)], []
        else:
            from . import disc_pack
            try:
                pack = disc_pack.find(path, end)
            except disc_pack.PackError as error:
                raise ApplyRefused('cover_apply_overlay', str(error)) from None
            if pack is None:
                return None
            first, body_end, kind = pack.base, pack.base + pack.size, 'pack'
            files, lines, sha = [('discs', 'raw', [first], pack.size, 0)], [], _read_at(stream, body_end, end - body_end)
        head = _read_at(stream, 0, first)
    program_end = image_end(head)
    if program_end is None or program_end > first:
        raise ApplyRefused('cover_apply_overlay', 'the program does not end before its disc')
    # Bytes between the program's own end and the disc's first file (an EBOOT's header, say) travel with the disc.
    return HeldDisc(kind, head[:program_end], body_end, files, lines, sha)


def _member_ranges(stream, disc: HeldDisc, moved: int = 0) -> list[tuple[str, int, int]]:
    """(name, start, end) of the bytes the runtime reads for each file: a raw file's own bytes; an EBOOT disc's header and block
    table, through to the end of its last block."""
    ranges = []
    for name, kind, offsets, size, blocks in disc.files:
        start = offsets[0] + moved
        if kind == 'raw':
            ranges.append((name, start, start + size))
            continue
        table = _read_at(stream, start + PBP_TABLE, blocks * 32)
        last = max(struct.unpack_from('<I', table, 32 * n)[0] + struct.unpack_from('<H', table, 32 * n + 4)[0]
                   for n in range(blocks))
        ranges.append((name, start, offsets[1] + moved + last))
    return ranges


def _hash_range(stream, start: int, end: int, digest=None):
    digest = digest or hashlib.sha256()
    stream.seek(start)
    left = end - start
    while left:
        block = stream.read(min(CHUNK * 8, left))
        if not block:
            raise ApplyRefused('cover_apply_pack_changed', 'a disc file runs past the end of the executable')
        digest.update(block)
        left -= len(block)
    return digest


def disc_members_digest(path: Path, disc: HeldDisc, moved: int = 0) -> str:
    """One digest of every disc file's name and the bytes the runtime reads for it, in the pack's order, with the offsets moved
    by `moved`: equal before and after = every file kept."""
    digest = hashlib.sha256()
    with open(path, 'rb') as stream:
        for name, start, end in _member_ranges(stream, disc, moved):
            digest.update(name.encode('utf-8') + b'\0' + struct.pack('<Q', end - start))
            _hash_range(stream, start, end, digest)
    return digest.hexdigest()


def append_disc(staged: Path, published: Path, disc: HeldDisc) -> dict:
    """The disc of `published` appended to the new program at `staged`, byte for byte, its offsets moved by the program's change
    of length; then read back as the runtime reads it: every file the same bytes, or refused. The pack record of the report."""
    moved = staged.stat().st_size - disc.program_end
    with open(published, 'rb') as source, open(staged, 'ab') as out:
        before = hashlib.sha256()
        source.seek(disc.program_end)
        left = disc.body_end - disc.program_end
        while left:
            block = source.read(min(CHUNK * 8, left))
            if not block:
                raise ApplyRefused('cover_apply_pack_changed', 'the disc is shorter than its trailer says')
            before.update(block)
            out.write(block)
            left -= len(block)
        if disc.kind == 'psx':
            manifest = _psx_manifest(disc.lines, disc.files, moved)
            out.write(manifest + PSX_MAGIC + struct.pack('<QQ', disc.body_end + moved, len(manifest)))
        elif disc.kind == 'pack':
            out.write(disc.sha256)
        else:
            (name, _, (offset,), length, _), = disc.files
            out.write(disc.sha256 + struct.pack('<QQ', offset + moved, length) + PCECD_MAGIC)
    again = held_disc(staged)
    shifted = [(name, kind, [offset + moved for offset in offsets], size, blocks)
               for name, kind, offsets, size, blocks in disc.files]
    if again is None or again.kind != disc.kind or again.files != shifted or again.program_end != disc.program_end + moved:
        raise ApplyRefused('cover_apply_pack_changed', 'the rewritten disc trailer does not name the same files')
    members_before, members_after = disc_members_digest(published, disc), disc_members_digest(staged, disc, moved)
    with open(staged, 'rb') as stream:
        after = _hash_range(stream, again.program_end, again.body_end).hexdigest()
    if members_before != members_after or before.hexdigest() != after:
        raise ApplyRefused('cover_apply_pack_changed')
    return {'kind': disc.kind, 'members': len(disc.files), 'payload_sha256_before': before.hexdigest(),
            'payload_sha256_after': after, 'members_sha256': members_before, 'members_sha256_after': members_after,
            'index_offsets_moved_by': moved}


def disc_behind_identity(path: Path) -> bool:
    """True for a PlayStation or PC Engine CD game whose disc trailer is followed by an identity trailer (1.11.0 appended one
    there, and its runtime, which reads the file's last bytes, then finds no disc): it does not start, the upgrade publishes it
    again, and a cover is applied to that one."""
    from .export_identity import TAIL, split
    with open(path, 'rb') as stream:
        length = stream.seek(0, os.SEEK_END)
        tail = _read_at(stream, max(0, length - TAIL), min(length, TAIL))
    identity = len(tail) - len(split(tail)[0])
    try:
        return bool(identity) and held_disc(path, length - identity) is not None
    except ApplyRefused:
        return True


# --- data after the program ---------------------------------------------------------------------------------------------

def image_end(data: bytes) -> int | None:
    """Where a PE or ELF program's own bytes end (its last section, its headers and segments); None for another format.
    Bytes after that are data the program reads from itself (a PC Engine CD's disc, an adventure's game files)."""
    try:
        if data[:2] == b'MZ':
            pe = struct.unpack_from('<I', data, 0x3c)[0]
            if data[pe:pe + 4] != b'PE\0\0':
                return None
            count, = struct.unpack_from('<H', data, pe + 6)            # NumberOfSections
            optional, = struct.unpack_from('<H', data, pe + 20)        # SizeOfOptionalHeader
            table = pe + 24 + optional
            end = table + 40 * count
            for index in range(count):
                size, pointer = struct.unpack_from('<II', data, table + 40 * index + 16)
                if size:
                    end = max(end, pointer + size)
            return end
        if data[:4] == b'\x7fELF' and data[4] == 2 and data[5] == 1:
            phoff, shoff = struct.unpack_from('<QQ', data, 32)
            phentsize, phnum, shentsize, shnum = struct.unpack_from('<HHHH', data, 54)
            end = max(64, phoff + phentsize * phnum, shoff + shentsize * shnum)
            for index in range(phnum):
                offset, _, _, filesz = struct.unpack_from('<QQQQ', data, phoff + phentsize * index + 8)
                end = max(end, offset + filesz)
            for index in range(shnum):
                kind = struct.unpack_from('<I', data, shoff + shentsize * index + 4)[0]
                offset, size = struct.unpack_from('<QQ', data, shoff + shentsize * index + 24)
                if kind != 8:                       # SHT_NOBITS takes no room in the file
                    end = max(end, offset + size)
            return end
    except struct.error:
        return None
    return None


# --- one game -----------------------------------------------------------------------------------------------------------

def icon_files(image: bytes, report: dict, system: str, folder: Path) -> tuple[bytes, bytes]:
    """(game.ico, the 256-pixel square PNG) made by the conversion's own code from `image`, with the export's tags."""
    from .artwork import prepare_icon
    from .cover_settings import defaults
    folder.mkdir(parents=True, exist_ok=True)
    source = folder / 'cover.png'
    with Image.open(BytesIO(image)) as picture:
        picture.convert('RGBA').save(source, format='PNG')
    art = report.get('artwork') if isinstance(report.get('artwork'), dict) else {}
    tags = tuple(tag for tag in art.get('tags', ()) if isinstance(tag, str))
    # machine_icon False: the image given here is the icon, also when the player asked for machine icons (plan() hands
    # over the machine's picture itself then).
    built = prepare_icon(folder, folder / 'game.rom', 'Game', folder, explicit=source, online=False, tags=tags,
                         system_id=system, settings=defaults(), machine_icon=False, emit=lambda text: None)
    if not built.get('embedded'):
        raise ApplyRefused('cover_apply_image_unusable', str(built.get('warning', '')))
    return (folder / 'game.ico').read_bytes(), (folder / 'game-icon.png').read_bytes()


def apply_cover(game, image: bytes, *, work: Path, busy=lambda game: False, start=None, emit=lambda text: None) -> Outcome:
    """Give the exported `game` the cover `image` (see the module's text). Never raises for a game it leaves as it is:
    the Outcome says why (`reason`, an i18n key)."""
    try:
        return Outcome(game, True, record=_apply(game, image, work=work, busy=busy, start=start, emit=emit))
    except ApplyRefused as refused:
        return Outcome(game, False, refused.reason, refused.detail)
    except (OSError, ValueError, RuntimeError, struct.error) as error:
        return Outcome(game, False, 'cover_apply_failed', str(error))


def _apply(game, image, *, work, busy, start, emit) -> dict:
    from .cover_start import start_check
    from .library import atomic_json
    published = Path(game.executable)
    if not published.is_file():
        raise ApplyRefused('cover_apply_missing')
    _refuse_newer(game, published)
    if busy(game):
        raise ApplyRefused('cover_apply_busy')
    report_path, report = read_report(game)
    receipt = report.get('export_receipt') if isinstance(report.get('export_receipt'), dict) else {}
    previous_sha = sha256_file(published)
    if receipt.get('sha256') and receipt['sha256'] != previous_sha:
        raise ApplyRefused('cover_apply_not_ours')       # changed since its conversion: not a file this converter made
    stage = Path(tempfile.mkdtemp(prefix='apply-', dir=work))
    try:
        ico, square = icon_files(image, report, game.system, stage / 'icon')
        # A PlayStation or PC Engine CD game holds its disc after the program (and no identity trailer: its runtime reads the
        # file's last bytes). The disc is set apart, read from the file rather than held in memory (several GB for a set of
        # discs), and appended to the new program byte for byte, its offsets moved (append_disc).
        if disc_behind_identity(published):
            raise ApplyRefused('cover_apply_disc_trailer')
        disc = held_disc(published)
        if disc is not None:
            program, members, kept_trailer = disc.program, None, b''
        else:
            whole = published.read_bytes()
            # The identity trailer (export_identity) is set apart first and put back last, byte for byte: what the lobby and a
            # rebuilt report read does not change with a cover.
            from .export_identity import split as split_identity
            from .kept_original import split as split_kept
            # So is what a game keeps of its original (kept_original), between the two.
            original = split_kept(split_identity(whole)[0])[0]
            kept_trailer = whole[len(original):]
            program, members = split_pack(original)
        before_members = members_digest(original, members) if members is not None else None
        packing = report.get('packing') if isinstance(report.get('packing'), dict) else {}
        staged = stage / published.name
        staged.write_bytes(program)
        if os.name != 'nt':
            staged.chmod(published.stat().st_mode & 0o777)      # UPX packs only an executable file
        packed = b'UPX!' in program
        if packed and packing.get('packed') is False:
            raise ApplyRefused('cover_apply_not_ours')      # the report says unpacked: the file is not that one
        if packed:
            unpack(staged)
        data = bytearray(staged.read_bytes())
        # Data after the program (read on the unpacked file) other than an adventure's pack or a disc, which were set apart
        # above: its reader's offsets are not ours to move and rewriting the program could lose it: left as it is, and said why.
        end = image_end(bytes(data))
        if end is None or end < len(data):
            raise ApplyRefused('cover_apply_overlay')
        previous = previous_icon_png(game, report, published)
        window = replace_window_icon(data, previous, square)
        staged.write_bytes(bytes(data))
        resource = 'none'
        if os.name == 'nt' and data[:2] == b'MZ':
            from .scummvm_export import apply_icon
            (stage / 'game.ico').write_bytes(ico)
            if not apply_icon(staged, stage / 'game.ico'):
                raise ApplyRefused('cover_apply_no_icon_group')
            resource = 'replaced'
        if packed:
            pack(staged)
        pack_record = None
        if disc is not None:
            pack_record = append_disc(staged, published, disc)
        elif members is not None:
            rebuilt = join_pack(staged.read_bytes(), original, members)
            moved = split_pack(rebuilt)[1]
            payload_before, payload_after = pack_payload_sha256(original, members), pack_payload_sha256(rebuilt, moved)
            if members_digest(rebuilt, moved) != before_members or payload_before != payload_after:
                raise ApplyRefused('cover_apply_pack_changed')
            pack_record = {'members': len(members), 'payload_sha256_before': payload_before,
                           'payload_sha256_after': payload_after, 'members_sha256': before_members,
                           'index_offsets_moved_by': len(rebuilt) - len(original)}
            staged.write_bytes(rebuilt)
        if kept_trailer:
            staged.write_bytes(staged.read_bytes() + kept_trailer)
        new_sha = sha256_file(staged)
        check = (start or start_check)(game.system, staged, stage / 'start')
        if not check.get('passed'):
            raise ApplyRefused(check.get('reason', 'cover_apply_start_failed'), check.get('detail', ''))
        if busy(game):
            raise ApplyRefused('cover_apply_busy')
        from .publishing import publish_executable
        backup = published.with_name(published.name + BACKUP)
        shutil.copy2(published, backup)            # one level, for the undo
        try:
            pending = publish_executable(staged, published, compact=False)
        except OSError:
            backup.unlink(missing_ok=True)
            raise
        # A cover over an earlier one: the chain keeps the bytes the first apply replaced (what the conversion replayed,
        # freshness.published_was_replayed) and the earlier record, which the undo of this apply gives back.
        earlier = report.get('cover_applied')
        if not isinstance(earlier, dict) or earlier.get('new_sha256') != previous_sha:
            earlier = None
        record = {'schema': 1, 'applied_utc': datetime.now(timezone.utc).isoformat(),
                  'previous_sha256': previous_sha, 'new_sha256': new_sha,
                  'first_previous_sha256': (earlier.get('first_previous_sha256') or earlier.get('previous_sha256')
                                            if earlier else previous_sha),
                  **({'previous_record': {key: value for key, value in earlier.items() if key != 'previous_record'}}
                     if earlier else {}),
                  'previous_receipt_sha256': receipt.get('sha256'),
                  'backup': backup.name, 'image_sha256': hashlib.sha256(image).hexdigest(),
                  'icon_resource': resource, 'window_icon': window, 'repacked': packed,
                  'appended_pack': pack_record,
                  'start_check': {key: check.get(key) for key in ('passed', 'frames', 'exit_code', 'evidence', 'command')},
                  'installation_pending': pending,
                  'replayed': False,
                  'note': 'Only the icon changed; the conversion replayed the bytes of packed_candidate_sha256, not these.'}
        report['cover_applied'] = record
        if receipt:
            receipt['sha256'] = new_sha            # « the exact executable we published »: freshness and the library read it
        if packing.get('published'):
            new_size = staged.stat().st_size
            packing['published'] = {'bytes': new_size, 'sha256': new_sha}
            unpacked = packing.get('unpacked') if isinstance(packing.get('unpacked'), dict) else {}
            if unpacked.get('bytes'):
                packing['size_ratio'] = round(new_size / max(1, unpacked['bytes']), 4)
        atomic_json(report_path, report)
        if os.name != 'nt':
            launcher = published.parent / 'datas' / 'launchers' / f'{game.identity}.png'
            if launcher.parent.is_dir():
                if launcher.is_file():          # kept for the undo, as the executable is
                    shutil.copy2(launcher, launcher.with_name(launcher.name + BACKUP))
                launcher.write_bytes(square)
        emit(f'{game.title}: cover applied ({previous_sha[:12]} -> {new_sha[:12]}).')
        return record
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def undo_cover(game, *, busy=lambda game: False) -> Outcome:
    """Put the executable kept by the last apply back, with its receipt; the backup is consumed (one level)."""
    from .library import atomic_json
    try:
        published = Path(game.executable)
        backup = published.with_name(published.name + BACKUP)
        if not backup.is_file():
            raise ApplyRefused('cover_undo_nothing')
        _refuse_newer(game, published)               # a backup of an earlier export must not come back over it
        if busy(game):
            raise ApplyRefused('cover_apply_busy')
        report_path, report = read_report(game)
        record = report.get('cover_applied') if isinstance(report.get('cover_applied'), dict) else None
        if record is None or sha256_file(backup) != record.get('previous_sha256'):
            raise ApplyRefused('cover_undo_not_ours')
        from .publishing import publish_executable
        publish_executable(backup, published, compact=False)
        backup.unlink(missing_ok=True)
        receipt = report.get('export_receipt')
        if isinstance(receipt, dict) and record.get('previous_receipt_sha256'):
            receipt['sha256'] = record['previous_receipt_sha256']
        packing = report.get('packing') if isinstance(report.get('packing'), dict) else {}
        if packing.get('published'):
            size = published.stat().st_size
            packing['published'] = {'bytes': size, 'sha256': record['previous_sha256']}
            unpacked = packing.get('unpacked') if isinstance(packing.get('unpacked'), dict) else {}
            if unpacked.get('bytes'):
                packing['size_ratio'] = round(size / max(1, unpacked['bytes']), 4)
        if isinstance(record.get('previous_record'), dict):
            report['cover_applied'] = record['previous_record']
        else:
            report.pop('cover_applied', None)
        atomic_json(report_path, report)
        launcher = published.parent / 'datas' / 'launchers' / f'{game.identity}.png'
        kept = launcher.with_name(launcher.name + BACKUP)
        if kept.is_file():
            os.replace(kept, launcher)
        return Outcome(game, True)
    except ApplyRefused as refused:
        return Outcome(game, False, refused.reason, refused.detail)
    except (OSError, ValueError) as error:
        return Outcome(game, False, 'cover_apply_failed', str(error))


def stand_in(system: str, online: bool) -> bytes | None:
    """The picture of a game without box art: its machine's icon, else Retro-Recomp's cartridge (artwork.prepare_icon's order)."""
    from . import machine_icons
    from .artwork import ASSETS
    picture = machine_icons.icon(system, online)
    if picture is not None:
        return picture
    try:
        return (ASSETS / 'assets/Retro-Recomp-cartridge-256.png').read_bytes()
    except OSError:
        return None


def plan(games, busy=lambda game: False) -> dict:
    """{'ready': [(game, image)], 'without': [...], 'busy': [...], 'same': [...]} for `games`: the image is the cover the
    front-end shows from the game's card (found online or chosen); a game without one, converting, or already showing that
    very image in its executable is left out. The window's « Apply the front-end covers » and `covers apply` both ask this.
    A game whose box art the player removed (Cards.removed) takes its machine's icon.
    With the preference « machine icons » (machine_icons.PREFERENCE) the image is the machine's icon for every game, cover
    or not: this is how games already converted take it without a reconversion."""
    from . import machine_icons
    from .game_details import Cards
    from .paths import load_preferences
    cards, result = Cards(), {'ready': [], 'without': [], 'busy': [], 'same': []}
    forced = machine_icons.forced()
    online = load_preferences().get('online_cover', True) is not False
    for game in games:
        picture = machine_icons.icon(game.system, online) if forced else None
        if picture is None and cards.removed(game):
            picture = stand_in(game.system, online)
        chosen = None if picture else cards.override(game)
        if picture is None and chosen is None:
            result['without'].append(game)
            continue
        if busy(game):
            result['busy'].append(game)
            continue
        image = picture or chosen.read_bytes()
        try:
            report = read_report(game)[1]
        except ApplyRefused:
            report = {}
        applied, art = report.get('cover_applied') or {}, report.get('artwork') or {}
        converted_with_it = picture is not None and not applied and art.get('stand_in') in ('machine', 'cartridge')
        if converted_with_it or applied.get('image_sha256') == hashlib.sha256(image).hexdigest():
            result['same'].append(game)
            continue
        result['ready'].append((game, image))
    return result
