"""A CD image the player keeps zipped: one ZIP holding a CUE sheet and the BIN files it names (Retro-Recomp's own code, MIT).

One reader for every machine that takes discs (PlayStation, PC Engine CD, Mega-CD, CD-i): the profile hands it the ZIP, and gets back
the sheet unpacked into the data folder (``datas/unzipped-discs/<key>/``, never beside the player's file, which is only read). From
there the machine reads the disc exactly as a loose CUE sheet: the same reader, the same identity, so a zipped disc and the same disc
unzipped are one game (same paths, same report key).

* A ZIP without a ``.cue`` member is not a disc: ``disc_view`` hands it back unchanged, and the cartridge readers see it as before.
  Nor is a ZIP holding files other than a disc's and its notes (an adventure's folder with a CD image in it): nothing is unpacked.
* The sheet is read as the CUE reader reads it (``psx_disc.read_cue``: its tokens, a file named with another computer's path found
  beside the sheet, the only file of a sheet renamed), so a disc that is read unzipped is read zipped.
* A ZIP with several sheets, a sheet that names a file the ZIP does not hold, an encrypted member or a compression Python cannot read
  is refused with a sentence (``DiscZipError``, an ``UnsupportedConsoleError``: the row says why).
* Only the sheet, the files it names and a PlayStation disc's `.sbi` record (in the ZIP or beside it) are written (a readme beside them is left in the ZIP); each is streamed, its size checked
  against the one the ZIP announces and its CRC by ``zipfile``. The unpacked copy is reused while the ZIP is unchanged (its path,
  size and modification time are the key) and the least recently used copies are removed past ``CACHE_BYTES``, never one used in
  the last ``KEEP_SECONDS`` (a conversion may still be reading it). A complete copy is never replaced: another process may be reading it.

Game input of the machines that call it (``stamp_inputs``): it decides which bytes a disc conversion reads.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import threading
import time
import zlib
from pathlib import Path, PurePosixPath
from zipfile import BadZipFile, ZipFile

from .psx_disc import _cue_tokens, glob_escape
from .systems import UnsupportedConsoleError

SHEET_SUFFIX = '.cue'
MAX_SHEET_BYTES = 1 << 20              # the CUE reader's own bound (psx_disc.read_cue)
MAX_FILES = 99                         # one file per track at most
# A 99-minute disc of raw 2,352-byte sectors is 1,047,816,000 bytes; anything larger is not one CD.
MAX_DISC_BYTES = 99 * 60 * 75 * 2352 + (64 << 20)
CACHE_FOLDER = 'unzipped-discs'
CACHE_BYTES = 8 << 30
KEEP_SECONDS = 6 * 3600
MARKER = 'disc-zip.json'
SCHEMA = 1
CHUNK = 1 << 20
RECORD_BYTES = 1 << 20          # an .sbi record is a few hundred bytes; psx_pack.py reads none larger

# What a zipped disc holds: its sheet, its track files, and notes or pictures beside them. A ZIP holding anything else (an adventure's
# game folder with a CD image in it, a romset) is not one disc: it is handed back unchanged, unread and never unpacked.
DISC_SUFFIXES = frozenset(('.cue', '.bin', '.img', '.iso', '.wav', '.sub', '.sbi'))
NOTE_SUFFIXES = frozenset(('.txt', '.nfo', '.diz', '.pdf', '.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp', '.sfv', '.md5', '.sha1',
                           '.dat', '.xml', '.m3u', '.htm', '.html', '.url'))
# Names Windows gives to devices, whatever their extension: a file named so cannot be written.
_RESERVED = re.compile(r'^(con|prn|aux|nul|com[0-9]|lpt[0-9])(\..*)?$', re.IGNORECASE)
_SHEETS: dict[tuple, str | None] = {}
_LOCKS: dict[str, threading.Lock] = {}
_LOCKS_GUARD = threading.Lock()


class DiscZipError(UnsupportedConsoleError):
    """A ZIP that holds a CUE sheet but cannot be read as one disc, with the reason."""


def _key(path: Path) -> tuple:
    info = path.stat()
    return os.path.normcase(str(path.resolve())), info.st_size, info.st_mtime_ns


def _posix(name: str) -> str:
    return name.replace('\\', '/')


def sheet_in(path) -> str | None:
    """The name of the CUE sheet a ZIP holds, from its directory alone (nothing is unpacked); None for a file that is not a ZIP, a
    ZIP that cannot be opened (the cartridge readers say why) or one without a sheet. Several sheets are refused: one disc per ZIP."""
    path = Path(path)
    if path.suffix.casefold() != '.zip' or not path.is_file():
        return None
    try:
        key = _key(path)
    except OSError:
        return None
    if key not in _SHEETS:
        try:
            with ZipFile(path) as archive:
                names = [_posix(entry.filename) for entry in archive.infolist()
                         if not entry.is_dir() and not _posix(entry.filename).startswith('__MACOSX/')]
        except (BadZipFile, OSError, RuntimeError, ValueError):
            names = []
        suffixes = [os.path.splitext(name)[1].casefold() for name in names]
        sheets = [name for name, suffix in zip(names, suffixes) if suffix == SHEET_SUFFIX]
        if any(suffix not in DISC_SUFFIXES | NOTE_SUFFIXES for suffix in suffixes):
            sheets = []
        if len(sheets) > 1:
            raise DiscZipError(f'{path.name} holds {len(sheets)} CUE sheets: one disc per ZIP (unzip it and add each .cue).')
        if len(_SHEETS) > 256:
            _SHEETS.clear()
        _SHEETS[key] = sheets[0] if sheets else None
    return _SHEETS[key]


def _safe_relative(name: str) -> str | None:
    """A FILE name as a relative path below the sheet's folder, or None when it is not one (a drive, a root, '..')."""
    text = _posix(name).strip()
    parts = PurePosixPath(text).parts
    if not text or text.startswith('/') or ':' in text or any(part in ('', '.', '..') for part in parts):
        return None
    return '/'.join(parts)


def _writable(target: str) -> bool:
    """A relative name every system can hold: no device name of Windows, no part ending with a dot or a space."""
    return all(part and not _RESERVED.match(part) and part[-1] not in '. ' for part in target.split('/'))


def _plan(archive: ZipFile, path: Path, sheet: str) -> list[tuple[str, object]]:
    """[(where to write it below the unpacked folder, the ZIP entry)]: the sheet first, then each file it names once."""
    entries = {_posix(entry.filename).casefold(): entry for entry in archive.infolist() if not entry.is_dir()}
    sheet_entry = archive.getinfo(sheet)
    if sheet_entry.file_size > MAX_SHEET_BYTES:
        raise DiscZipError(f'{path.name}: its CUE sheet is too large to be one.')
    with archive.open(sheet_entry) as source:
        text = source.read(MAX_SHEET_BYTES + 1).decode('utf-8', errors='replace')
    folder = _posix(sheet).rpartition('/')[0]
    prefix = folder + '/' if folder else ''
    sheet_name = _posix(sheet).rpartition('/')[2]
    if not _writable(sheet_name):
        raise DiscZipError(f'{path.name}: its CUE sheet has a name Windows cannot hold ({sheet_name!r}).')
    plan, seen, missing = [(sheet_name, sheet_entry)], {sheet_name.casefold()}, []
    # The lines and tokens as the CUE reader reads them (psx_disc.read_cue), so a sheet it accepts unzipped is accepted zipped.
    named_files = [tokens[1] for tokens in map(_cue_tokens, text.splitlines())
                   if len(tokens) >= 2 and tokens[0].upper() == 'FILE']
    for named in named_files:
        relative = _safe_relative(named)
        base = _posix(named).rpartition('/')[2]
        # The file as the sheet names it below the sheet's folder, else its name alone beside the sheet: the CUE reader accepts both
        # (psx_disc.read_cue: « a path from another computer »), and the copy is written where that reader will look.
        entry = entries.get((prefix + relative).casefold()) if relative else None
        target = relative
        if entry is None:
            entry, target = entries.get((prefix + base).casefold()), base
        if entry is None or not base:
            missing.append(named)
            continue
        if not _writable(target):
            raise DiscZipError(f'{path.name}: its CUE sheet names a file Windows cannot hold ({named!r}).')
        if target.casefold() not in seen:
            seen.add(target.casefold())
            plan.append((target, entry))
    if len(named_files) == 1 and missing:
        # A sheet whose only file was renamed: the image beside it that carries the sheet's own name stands for it, as the CUE
        # reader allows (psx_disc.read_cue). It is written under its own name, where that reader looks for it.
        stem = os.path.splitext(sheet_name)[0].casefold()
        twins = [name for name in entries if name.startswith(prefix.casefold()) and '/' not in name[len(prefix):]
                 and os.path.splitext(name[len(prefix):])[0] == stem and os.path.splitext(name)[1] in ('.bin', '.img')]
        twin = entries[twins[0]] if len(twins) == 1 else None
        if twin is not None and _writable(_posix(twin.filename).rpartition('/')[2]):
            plan.append((_posix(twin.filename).rpartition('/')[2], twin))
            missing = []
    if missing:
        raise DiscZipError(f'{path.name}: its CUE sheet names {missing[0]!r}, which the ZIP does not hold.')
    if len(plan) == 1:
        raise DiscZipError(f'{path.name}: its CUE sheet names no track file.')
    # A PlayStation disc's LibCrypt record: the one of the sheet's name, else the only one, written under the sheet's name.
    records = {name[len(prefix):]: entry for name, entry in entries.items()
               if name.startswith(prefix.casefold()) and name.endswith('.sbi') and entry.file_size <= RECORD_BYTES and '/' not in name[len(prefix):]}
    stem = os.path.splitext(sheet_name)[0]
    record = records.get(stem.casefold() + '.sbi') or (next(iter(records.values())) if len(records) == 1 else None)
    if len(plan) > MAX_FILES + 1:
        raise DiscZipError(f'{path.name}: its CUE sheet names more files than a disc has tracks.')
    for _, entry in plan + ([('', record)] if record else []):
        if entry.flag_bits & 1:
            raise DiscZipError(f'{path.name} is encrypted: unzip it and add the .cue.')
    if sum(entry.file_size for _, entry in plan) > MAX_DISC_BYTES:
        raise DiscZipError(f'{path.name}: the files its CUE sheet names are larger than one CD.')
    return plan + ([(stem + '.sbi', record)] if record else [])


def _cache_root() -> Path:
    from .paths import data_directory
    return data_directory() / CACHE_FOLDER


def _complete(folder: Path, plan_sizes: dict) -> bool:
    try:
        record = json.loads((folder / MARKER).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return False
    if not isinstance(record, dict) or record.get('schema') != SCHEMA or record.get('files') != plan_sizes:
        return False
    try:
        return all((folder / name).stat().st_size == size for name, size in plan_sizes.items())
    except OSError:
        return False


def _write(archive: ZipFile, path: Path, plan: list, staging: Path) -> None:
    for target, entry in plan:
        out = staging / target
        out.parent.mkdir(parents=True, exist_ok=True)
        left = entry.file_size
        with archive.open(entry) as source, open(out, 'wb') as written:
            while block := source.read(CHUNK):
                left -= len(block)
                if left < 0:
                    raise DiscZipError(f'{path.name} is damaged: {target} is longer than the ZIP says.')
                written.write(block)
        if left:
            raise DiscZipError(f'{path.name} is damaged: {target} is shorter than the ZIP says.')


def _remove(folder: Path) -> None:
    """The marker first: a copy half removed (a file still open elsewhere) is never taken as complete."""
    try:
        (folder / MARKER).unlink(missing_ok=True)
    except OSError:
        return
    shutil.rmtree(folder, ignore_errors=True)


def _prune(root: Path, keep: Path) -> None:
    """The least recently used copies, past CACHE_BYTES; never `keep`, nor one used in the last KEEP_SECONDS."""
    now = time.time()
    copies = []
    for folder in root.iterdir() if root.is_dir() else ():
        if folder.name.startswith('.'):
            # A staging folder a stopped process left behind.
            try:
                if now - folder.stat().st_mtime > 4 * KEEP_SECONDS:
                    shutil.rmtree(folder, ignore_errors=True)
            except OSError:
                pass
            continue
        marker = folder / MARKER
        try:
            used = marker.stat().st_mtime
            size = sum(file.stat().st_size for file in folder.rglob('*') if file.is_file())
        except OSError:
            continue
        copies.append((used, size, folder))
    total = sum(size for _, size, _ in copies)
    for used, size, folder in sorted(copies, key=lambda copy: copy[0]):
        if total <= CACHE_BYTES:
            break
        if folder == keep or now - used < KEEP_SECONDS:
            continue
        _remove(folder)
        total -= size


def _keep_record(path: Path, record: Path) -> None:
    """`record` made the same as the .sbi beside the ZIP `path` (removed when there is none). It is left alone when it already is, and
    put in place whole otherwise: another conversion, in this process or not, may be reading it."""
    beside = next((file for file in path.parent.glob(glob_escape(path.stem) + '.*')
                   if file.suffix.casefold() == '.sbi' and file.stat().st_size <= RECORD_BYTES), None)
    if beside is None:
        record.unlink(missing_ok=True)
        return
    data = beside.read_bytes()
    try:
        if record.read_bytes() == data:
            return
    except FileNotFoundError:
        pass
    partial = record.with_name(f'.{record.name}-{os.getpid()}-{threading.get_ident()}')
    try:
        partial.write_bytes(data)
        os.replace(partial, record)
    finally:
        partial.unlink(missing_ok=True)


def _lock(name: str) -> threading.Lock:
    with _LOCKS_GUARD:
        return _LOCKS.setdefault(name, threading.Lock())


def unpacked(path) -> Path:
    """The CUE sheet of a zipped disc, unpacked into the data folder (reused while the ZIP is unchanged)."""
    path = Path(path)
    sheet = sheet_in(path)
    if sheet is None:
        raise DiscZipError(f'{path.name} holds no CUE sheet: a zipped disc is a .cue with its .bin files.')
    try:
        source_key = _key(path)
        with ZipFile(path) as archive:
            plan = _plan(archive, path, sheet)
            sizes = {target: entry.file_size for target, entry in plan}
            name = hashlib.sha256(json.dumps(list(source_key)).encode()).hexdigest()[:20]
            root = _cache_root()
            folder = root / name
            with _lock(name):
                if not _complete(folder, sizes):
                    root.mkdir(parents=True, exist_ok=True)
                    if sum(sizes.values()) > shutil.disk_usage(root).free:
                        raise DiscZipError(f'Not enough free disk space to unpack {path.name}.')
                    staging = root / f'.{name}-{os.getpid()}-{threading.get_ident()}'
                    shutil.rmtree(staging, ignore_errors=True)
                    staging.mkdir(parents=True)
                    try:
                        _write(archive, path, plan, staging)
                        (staging / MARKER).write_text(json.dumps({'schema': SCHEMA, 'source': path.name, 'files': sizes},
                                                                 indent=1) + '\n', encoding='utf-8')
                        # Another process may have unpacked the same ZIP meanwhile (the lock above is this process's only): its
                        # copy is the same bytes and may be in use, so a complete copy is kept and only an incomplete one removed.
                        if not _complete(folder, sizes):
                            if folder.exists():
                                _remove(folder)
                            try:
                                os.replace(staging, folder)
                            except OSError:
                                if not _complete(folder, sizes):
                                    raise
                    finally:
                        shutil.rmtree(staging, ignore_errors=True)
                    _prune(root, folder)
                record = Path(plan[0][0]).stem + '.sbi'
                if record not in sizes:         # a record kept beside the ZIP: read again each time, it is no part of the ZIP's key
                    _keep_record(path, folder / record)
                os.utime(folder / MARKER)
    except NotImplementedError as exc:
        raise DiscZipError(f'{path.name} uses a compression the converter cannot read: unzip it and add the .cue.') from exc
    except (BadZipFile, zlib.error, RuntimeError, EOFError) as exc:
        raise DiscZipError(f'{path.name} could not be unzipped: {exc}') from exc
    except OSError as exc:
        raise DiscZipError(f'{path.name} could not be unpacked: {exc}') from exc
    return folder / plan[0][0]


def disc_view(path, suffix: str | None = None) -> tuple[Path, str]:
    """(the file a disc reader opens, its suffix): a zipped disc's unpacked CUE sheet, anything else unchanged."""
    path = Path(path)
    suffix = path.suffix.casefold() if suffix is None else suffix
    if suffix != '.zip' or sheet_in(path) is None:
        return path, suffix
    return unpacked(path), SHEET_SUFFIX


def disc_path(path) -> Path:
    """The file a disc reader opens for `path` (see disc_view)."""
    return disc_view(path)[0]
