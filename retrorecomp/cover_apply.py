"""A cover applied to an exported game's executable without converting it again (Arthur, 28 November 2026).

Arthur's rule: a game is never reconverted only for its cover. The cover of an export lives in two places: the Windows icon
resource (RT_GROUP_ICON, what Explorer and the taskbar show) and, on Linux (and in the Master System / Game Gear player on
both systems), a 256 x 256 BMP linked into the program for the window icon. Both are rewritten here, on a scratch copy:

1. the copy is unpacked (`upx -d`) when the published file was packed;
2. the icon files are made by the conversion's own code (artwork.prepare_icon, with the game's own tags);
3. Windows: the first icon group is replaced (scummvm_export.apply_icon, UpdateResource);
4. the window-icon BMP is overwritten in place, same size, only where it is found by its exact signature AND its bytes are
   the previous icon's (never a guess: two candidates, or one that is not the previous icon, and the game is skipped);
5. the copy is packed again with the converter's own packing (packing.compact_windows / compact_linux, the same method,
   level and call filter) and tested by UPX;
6. an adventure (ScummVM) keeps its appended game pack: every member is the same bytes before and after (checked), only
   the index's offsets follow the program's new length;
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
    """The window icon as the conversion links it (resources.write_embedding, core.prepare_runtime): the 256-pixel square
    in RGBA, saved as a BMP by the same library."""
    with Image.open(BytesIO(png)) as image:
        buffer = BytesIO()
        image.convert('RGBA').save(buffer, format='BMP')
    return buffer.getvalue()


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
    from .packing import upx_timeout
    tool = _upx_tool()
    flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
    copy = None
    if os.name != 'nt' and not os.access(tool, os.X_OK):
        copy = Path(tempfile.mkdtemp(prefix='.upx-', dir=path.parent)) / 'upx'
        copy.write_bytes(tool.read_bytes())
        copy.chmod(0o700)
        tool = copy
    try:
        result = subprocess.run((str(tool), '-d', '-q', str(path)), capture_output=True, text=True,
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
    built = prepare_icon(folder, folder / 'game.rom', 'Game', folder, explicit=source, online=False, tags=tags,
                         system_id=system, settings=defaults(), emit=lambda text: None)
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
        whole = published.read_bytes()
        # The identity trailer (export_identity) is set apart first and put back last, byte for byte: what the lobby and a
        # rebuilt report read does not change with a cover.
        from .export_identity import split as split_identity
        original = split_identity(whole)[0]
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
        # Data after the program (read on the unpacked file) other than an adventure's pack, which was set apart above: a PC
        # Engine CD's disc, say. Its reader's offsets are not ours to move and rewriting the program could lose it: left as
        # it is, and said why.
        end = image_end(bytes(data))
        if end is None or end < len(data):
            raise ApplyRefused('cover_apply_overlay')
        previous = previous_icon_png(game, report, published)
        window = replace_window_bitmap(data, window_bitmap(previous) if previous else None, window_bitmap(square))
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
        if members is not None:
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
            new_size = len(staged.read_bytes())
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


def plan(games, busy=lambda game: False) -> dict:
    """{'ready': [(game, image)], 'without': [...], 'busy': [...], 'same': [...]} for `games`: the image is the cover the
    front-end shows from the game's card (found online or chosen); a game without one, converting, or already showing that
    very image in its executable is left out. The window's « Apply the front-end covers » and `covers apply` both ask this."""
    from .game_details import Cards
    cards, result = Cards(), {'ready': [], 'without': [], 'busy': [], 'same': []}
    for game in games:
        chosen = cards.override(game)
        if chosen is None:
            result['without'].append(game)
            continue
        if busy(game):
            result['busy'].append(game)
            continue
        image = chosen.read_bytes()
        try:
            applied = read_report(game)[1].get('cover_applied') or {}
        except ApplyRefused:
            applied = {}
        if applied.get('image_sha256') == hashlib.sha256(image).hexdigest():
            result['same'].append(game)
            continue
        result['ready'].append((game, image))
    return result
