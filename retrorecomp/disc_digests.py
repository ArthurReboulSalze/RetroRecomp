"""A disc's digest, fast and remembered (Retro-Recomp's own code, MIT; a player's remark of 15 December 2026: 213 Mega-CD discs took more
than an hour to join the list).

The identity of a Mega-CD, PlayStation, CD-i or Saturn game is the digest of its discs as raw sectors (psx_disc.Disc.digest), the same
for a CHD and for the CUE sheet it was made from. Out of a CHD that means decoding the whole disc: one hunk asked at a time from one
reader took ten seconds a disc, on one core, again each time the same file was added. Here:

- `fast_digest` gives the same digest from `native/disc_stream`: several threads decode, one stream comes back in order. Anything it
  cannot do (another container, no build tools, a damaged file) is left to the first reader, which says what is wrong in its own words.
- `remembered` keeps the digests of a scan in datas/settings/disc-digests.json, by the disc's files with their sizes and dates. Only a scan
  reads them (batch._identified); a conversion computes the digest of what it converts.
- `known_identity` and `remember_identity` keep, in datas/settings/disc-identities.json, what a scan learned of a whole disc file (its machine,
  digest, size and video hint), by the files it is read from with their sizes and dates, and by the converter's code: a scan of the
  same files again (the window opened again, its ROMS folder, the same drop) names the disc without opening it (a player's 12 CD-i
  discs, 16 December 2026: reopening took as long as the import). Only a scan asks (batch.identify_all); a conversion reads.
  Both stores are written for the discs of a moment at once (`flush`: FLUSH_AFTER, FLUSH_MOST, the process's exit), over what the
  file holds then; an entry lost to another process writing at the same moment costs one reading.
- `bind` also shares a CHD's tables between the readers that open the same file in one process: each machine's recognition opened it
  again and decoded its map in Python, about half of a CHD's import over the network.

`bind` puts the fast digest in the shared reader's place, as imported_store does for the paths: psx_disc is a game input of every disc
machine, so writing it there would convert every disc again for the same result (tests/test_disc_digests.py compares the two). Judge
module: it says which disc a file is, and puts nothing into a game."""
from __future__ import annotations

from collections import OrderedDict
import atexit
import contextlib
import contextvars
import functools
import hashlib
import json
import os
import struct
import subprocess
import sys
import threading
from pathlib import Path

from . import cd_chd, psx_disc

SOURCE = Path('native') / 'disc_stream' / 'disc_stream.c'
NAME = 'disc-digests.json'
IDENTITIES = 'disc-identities.json'
MOST = 20_000                   # discs remembered; past it the oldest go
CHUNK = 4 << 20
BUILD_TIMEOUT = 900
# the first reader's: the reference, and what is left to it (kept across a reload of this module, which would find itself there)
_SLOW = getattr(psx_disc.Disc.digest, '_first', psx_disc.Disc.digest)
_PARSE = getattr(cd_chd.Chd._parse, '_first', cd_chd.Chd._parse)
# Raised when this module changes what a digest is; the readers' own code is in `revision` too.
REVISION = 1
# Raised when what is remembered of a disc file (IDENTITY_FIELDS, the files it is read from) changes.
IDENTITY_REVISION = 1
IDENTITY_FIELDS = (('system', str), ('sha256', str), ('size', int), ('video_hint', str))
FLUSH_AFTER = 2.0               # seconds a newly remembered disc waits for the next ones before the store is written
FLUSH_MOST = 64                 # entries that wait at most
PARSED_MOST = 8                 # CHD tables kept in one process: the discs a scan reads side by side, and a few more
_LOCK = threading.Lock()
_PARSED_LOCK = threading.Lock()
_SCANNING = contextvars.ContextVar('scanning', default=False)
_unavailable = False            # the tool could not be built in this process: not tried again for each disc
_cache: dict = {}               # each store as last read: {its path: (its size and date, its revision, its contents)}
_pending: dict = {}             # entries not written yet: {store path: (its name, revision, {key: entry})}
_timer = None                   # the write of the waiting entries, FLUSH_AFTER after the first
_hooked = False                 # the waiting entries are written at the process's exit
_parsed: OrderedDict = OrderedDict()   # (CHD path, its file's device, number, size and date): its tables, as cd_chd.Chd._parse leaves them
_code: str | None = None        # the converter's code identity (`code_identity`), once per process


# --- the reader ------------------------------------------------------------------------------------------------------
def tool_folder() -> Path:
    from . import pcecd_build
    from .core import ASSETS, ROOT
    from .toolchain import suffix
    key = hashlib.sha256((ASSETS / SOURCE).read_bytes() + b'\0' + pcecd_build.LIBCHDR_REV.encode()).hexdigest()[:12]
    return ROOT / '.deps' / f'disc-stream-{key}{suffix()}'


def ensure_tool(emit=lambda text: None, build: bool = True) -> Path | None:
    """The reader, built when absent (a few seconds, once), or None when `build` is False: a conversion never waits here for the
    shared setup another conversion holds (the old reader's fourth review, N1); a scan builds it."""
    from .core import serialized_setup
    from .platforms import build_executable
    exe = build_executable(tool_folder() / 'build', 'disc_stream')
    if exe.is_file():
        return exe
    return serialized_setup(_build)(exe, emit) if build else None


def _build(exe: Path, emit) -> Path:
    from . import pcecd_build
    from .core import ASSETS, ConversionError, run, toolchain
    from .platforms import cmake_target_args
    if exe.is_file():
        return exe
    checkout = pcecd_build.ensure_libchdr(emit)
    folder = tool_folder()
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'disc_stream.c').write_bytes((ASSETS / SOURCE).read_bytes())
    lines = ['cmake_minimum_required(VERSION 3.16)', 'project(disc_stream C)', *pcecd_build.libchdr_cmake_lines(checkout),
             'find_package(Threads REQUIRED)', 'add_executable(disc_stream disc_stream.c)',
             'target_link_libraries(disc_stream PRIVATE chdr-static)',
             'if(NOT WIN32)', '  target_link_libraries(disc_stream PRIVATE Threads::Threads)', 'endif()']
    (folder / 'CMakeLists.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
    cmake, generator = toolchain()
    log, build = folder / 'build.log', folder / 'build'
    run([cmake, '-S', folder, '-B', build, '-G', generator, *cmake_target_args()], log=log, emit=emit, timeout=BUILD_TIMEOUT)
    run([cmake, '--build', build, '--config', 'Release', '--target', 'disc_stream'], log=log, emit=emit, timeout=BUILD_TIMEOUT)
    if not exe.is_file():
        raise ConversionError(f'The disc reader was not built (see {log}).')
    return exe


def threads() -> int:
    """Half the PC's threads: the player is at the window, and conversions may run."""
    return max(2, min(16, (os.cpu_count() or 2) // 2))


def _runs(disc) -> list | None:
    """(first CD frame, frames, audio) of every stretch the digest covers, in its order; None for a disc that is not one CHD of raw
    sectors."""
    source = disc.tracks[0].source
    if not isinstance(source, psx_disc._ChdSource):
        return None
    runs = []
    for track in disc.tracks:
        if track.source is not source or not track.raw or track.offset % psx_disc.SECTOR:
            return None
        sector, left = track.offset // psx_disc.SECTOR, track.length
        while left > 0:
            span = next((span for span in source.spans if span[0] <= sector < span[0] + span[1]), None)
            if span is None:
                return None
            first, count, frame, audio = span
            run = min(count - (sector - first), left)
            runs.append((frame + sector - first, run, int(bool(audio))))
            sector, left = sector + run, left - run
    return runs


def fast_digest(disc) -> str | None:
    """`Disc.digest` of a CHD, or None when it is the first reader's to compute."""
    global _unavailable
    runs = _runs(disc)
    if not runs or _unavailable:
        return None
    from .core import ConversionError, StopRequested, core_process, stop_requested
    from .core_budget import parked
    try:
        exe = ensure_tool(build=_SCANNING.get())
    except StopRequested:
        raise
    except ConversionError:
        _unavailable = True             # the build failed: the first reader for the rest of this process
        return None
    except (OSError, subprocess.SubprocessError, TimeoutError):
        return None                     # a passing fault: tried again at the next disc
    if exe is None:
        return None
    digest = hashlib.sha256(b'rr-psx-disc\0' + json.dumps(disc.geometry(), sort_keys=True).encode() + b'\0')
    flags = subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS if os.name == 'nt' else 0
    process = None
    try:
        process = subprocess.Popen([str(exe), str(disc.tracks[0].source.path), str(threads())], stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=flags)
        core_process(process)                   # within a conversion, the window's Pause and Stop reach it
        with parked():
            process.stdin.write(struct.pack('<I', len(runs)) + b''.join(struct.pack('<III', *run) for run in runs))
            process.stdin.close()
            left = sum(run[1] for run in runs) * psx_disc.SECTOR
            while data := process.stdout.read(CHUNK):
                digest.update(data)
                left -= len(data)
            if process.wait() == 0 and left == 0:
                return digest.hexdigest()
    except OSError:
        pass
    finally:
        if process is not None:
            if process.poll() is None:
                process.kill()
                process.wait()
            for stream in (process.stdin, process.stdout):
                with contextlib.suppress(OSError):
                    stream.close()
            core_process(process, False)
    if stop_requested():
        raise StopRequested()           # Stop ended the reader: no whole disc read again by the first reader
    return None


# --- what a scan remembers -------------------------------------------------------------------------------------------
def _files(disc) -> list | None:
    """The disc's files as they are now: path, size and date of each; None when a source has no file of its own."""
    paths = {Path(disc.path)}
    for source in disc.sources:
        if getattr(source, 'path', None) is None:
            return None
        paths.add(Path(source.path))
    found = []
    for path in sorted(paths):
        stat = path.stat()
        found.append([str(path), stat.st_size, stat.st_mtime_ns])
    return found


def _store(name: str = NAME) -> Path:
    from . import data_places
    from .paths import data_directory
    return data_places.file(name, data_directory())


def revision() -> str | None:
    """What a remembered digest was computed with: this module and the readers it stands for (their code as the stamps read it).
    None: unknown, nothing is remembered."""
    from .compilation_inputs import _code_digest
    try:
        forms = [_code_digest(f'retrorecomp.{name}', 0, 0) for name in ('psx_disc', 'cd_chd', 'chd_native')]
    except (OSError, ValueError):
        return None
    return hashlib.sha256('\0'.join([str(REVISION), *forms]).encode()).hexdigest()[:16]


def _load(name: str = NAME, rev: str | None = None, store: Path | None = None) -> dict:
    """The entries of a store remembered with this revision (read again only when the file or the revision changed)."""
    rev = revision() if name == NAME else rev
    store = store or _store(name)
    try:
        stat = store.stat()
        seen = (stat.st_size, stat.st_mtime_ns)
    except OSError:
        return {}
    cached = _cache.get(str(store))
    if cached is not None and cached[:2] == (seen, rev):
        return cached[2]
    try:
        data = json.loads(store.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        data = None
    discs = data.get('discs') if isinstance(data, dict) and data.get('revision') == rev and rev else None
    _cache[str(store)] = (seen, rev, discs if isinstance(discs, dict) else {})
    return _cache[str(store)][2]


def _entry(name: str, rev: str | None, key: str):
    """One remembered entry, the ones still waiting to be written included."""
    with _LOCK:
        waiting = _pending.get(str(_store(name)))
        if waiting is not None and waiting[1] == rev and key in waiting[2]:
            return waiting[2][key]
    return _load(name, rev).get(key)


def _known(key: str, files: list) -> str | None:
    entry = _entry(NAME, revision(), key)
    if isinstance(entry, dict) and entry.get('files') == files and isinstance(entry.get('digest'), str) and len(entry['digest']) == 64:
        return entry['digest']
    return None


def _remember(key: str, files: list, digest: str) -> None:
    _write(NAME, revision(), key, {'files': files, 'digest': digest})


def _write(name: str, rev: str | None, key: str, entry: dict) -> None:
    """Keep an entry; the store is written with the others that come within FLUSH_AFTER seconds (or FLUSH_MOST of them, or at the
    process's exit): written whole for each disc, a scan of a large library spent most of its time there."""
    global _timer, _hooked
    if rev is None:
        return
    with _LOCK:
        store = str(_store(name))
        waiting = _pending.get(store)
        if waiting is not None and waiting[1] != rev:
            _flush_one(store)
            waiting = None
        if waiting is None:
            waiting = _pending[store] = (name, rev, {})
        waiting[2].pop(key, None)
        waiting[2][key] = entry
        if not _hooked:
            atexit.register(flush)
            _hooked = True
        if len(waiting[2]) >= FLUSH_MOST:
            _flush_one(store)
        elif _timer is None:
            _timer = threading.Timer(FLUSH_AFTER, flush)
            _timer.daemon = True
            _timer.start()


def flush() -> None:
    """Write every entry still waiting (the timer, the exit, and a test before it reads a store do it)."""
    global _timer
    with _LOCK:
        if _timer is not None:
            _timer.cancel()
            _timer = None
        for store in list(_pending):
            _flush_one(store)


def _flush_one(store: str) -> None:
    """Write one store's waiting entries over what the file holds now (another process may have added some); under _LOCK."""
    from .library import _atomic_text_write
    name, rev, entries = _pending.pop(store)
    from . import data_places
    path = data_places.now(store)           # moved since, by another start (data_places.settle)
    data = dict(_load(name, rev, path))
    for key, entry in entries.items():
        data.pop(key, None)
        data[key] = entry
    for old in list(data)[:max(0, len(data) - MOST)]:
        del data[old]
    with contextlib.suppress(OSError):
        path.parent.mkdir(parents=True, exist_ok=True)
        _atomic_text_write(path, lambda file: json.dump({'revision': rev, 'discs': data}, file, separators=(',', ':')))
        stat = path.stat()
        _cache[str(path)] = ((stat.st_size, stat.st_mtime_ns), rev, data)     # not parsed again by the next write


# --- what a scan remembers of a whole disc file ------------------------------------------------------------------------
def _state(path: Path) -> list:
    """[path, size, date] of a file, [path, -1, -1] when there is none."""
    try:
        stat = path.stat()
    except FileNotFoundError:
        return [str(path), -1, -1]
    return [str(path), stat.st_size, stat.st_mtime_ns]


@functools.lru_cache(maxsize=4096)
def _sheet_names(sheet: str, _size: int, _date: int) -> tuple:
    """The file names a CUE sheet gives, as they are written but without their folder; kept for as long as the sheet does not change."""
    lines = Path(sheet).read_bytes()[:1 << 20].decode('utf-8', errors='replace').splitlines()
    named = (tokens[1] for tokens in map(psx_disc._cue_tokens, lines) if len(tokens) > 1 and tokens[0].upper() == 'FILE')
    return tuple(Path(name.replace('\\', '/')).name for name in named)


def _named_by(path: Path, depth: int = 0) -> set:
    """The files a disc input is read from, as the shared reader finds them (psx_disc: a sheet's own files, a playlist's discs), and
    the sheets whose arrival beside a raw image would change its reading; OSError or DiscError when one cannot be named."""
    suffix = path.suffix.casefold()
    found = {path}
    if suffix in ('.cue', '.ccd'):
        disc = psx_disc.open_disc(path)         # the sheet alone: no sector is read
        try:
            for source in disc.sources:
                found.add(Path(source.path))
        finally:
            disc.close()
        if suffix == '.ccd':
            found.add(path.with_suffix('.sub'))
    elif suffix == '.m3u' and depth == 0:
        for disc in psx_disc.read_m3u(path):
            found |= _named_by(Path(disc), 1)
    elif suffix in ('.bin', '.img', '.iso'):
        # A raw image is read as the disc of a sheet that names it, whatever that sheet's name (psx.described_by_sheet asks every
        # sheet of the folder): the folder itself (a sheet that arrives or leaves) and each of its sheets (one edited to name it).
        found |= {path.with_suffix('.cue'), path.with_suffix('.ccd'), path.parent}
        sheets = {sheet for sheet in path.parent.iterdir() if sheet.suffix.casefold() in ('.cue', '.ccd')}
        found |= sheets
        for sheet in sheets:                    # one track of several is read as its sheet's disc (Saturn): the others are its files too
            if sheet.suffix.casefold() == '.cue' and sheet.is_file():
                names = _sheet_names(*_state(sheet))
                if path.name.casefold() in map(str.casefold, names):
                    found |= {path.parent / name for name in names}
    return found


def input_files(path) -> list | None:
    """The files a scan of `path` reads, each [path, size, date] ([path, -1, -1]: one whose arrival would change the reading); None
    when they cannot all be named. Read from the sheets and playlists only, never from a disc."""
    try:
        return [_state(file) for file in sorted(_named_by(Path(path)), key=str)]
    except Exception:       # whatever a damaged sheet raises (IndexError on a cut line): the reading itself says what is wrong
        return None


def code_identity() -> str:
    """What the converter's code is, for a remembered identification: frozen, its version and the forms of all its modules (packaging
    writes them); from sources, every module's size and date, so that any edit forgets what was remembered."""
    global _code
    if _code is None:
        from . import __version__
        from .compilation_inputs import FORMS_RESOURCE
        from .paths import ASSETS
        digest = hashlib.sha256(__version__.encode() + b'\0')
        if getattr(sys, 'frozen', False) or not (ASSETS / 'retrorecomp').is_dir():
            with contextlib.suppress(OSError):
                digest.update((ASSETS / FORMS_RESOURCE).read_bytes())
        else:
            package = ASSETS / 'retrorecomp'
            for module in sorted(package.rglob('*.py')):
                with contextlib.suppress(OSError):
                    stat = module.stat()
                    digest.update(f'{module.relative_to(package).as_posix()}|{stat.st_size}|{stat.st_mtime_ns}\n'.encode())
        _code = digest.hexdigest()
    return _code


def identity_revision() -> str | None:
    """What a remembered identification was made with: the converter's code (the digests' readers among it) and the machines that
    look at a file, in their order. Never the readers' forms (`revision`): parsing their sources is most of a scan that reads nothing."""
    from .systems.registry import path_stage
    machines = ','.join(str(getattr(profile, 'id', '')) for profile in path_stage())
    return hashlib.sha256('\0'.join([str(IDENTITY_REVISION), str(REVISION), code_identity(), machines]).encode()).hexdigest()[:16]


def _identity_key(path, selected: str) -> str:
    return f'{Path(path)}|{selected}'


def known_identity(path, selected: str = '') -> dict | None:
    """What a scan learned of `path` (IDENTITY_FIELDS) when every file it is read from is as it was then, with the same code; None
    otherwise. Nothing of the disc is read: a `stat` of each file."""
    rev = identity_revision()
    entry = _entry(IDENTITIES, rev, _identity_key(path, selected)) if rev else None
    if not isinstance(entry, dict) or not isinstance(entry.get('files'), list) or not entry['files']:
        return None
    try:
        if [_state(Path(file[0])) for file in entry['files']] != entry['files']:
            return None
    except (OSError, TypeError, IndexError, KeyError, ValueError):     # a damaged entry: read again, and written anew
        return None
    item = entry.get('item')
    if not isinstance(item, dict) or any(type(item.get(name)) is not kind for name, kind in IDENTITY_FIELDS):
        return None
    if len(item['sha256']) != 64 or not item['system']:
        return None
    return {name: item[name] for name, _ in IDENTITY_FIELDS}


def remember_identity(path, selected: str, files: list | None, item) -> None:
    """Keep what a scan learned of `path` (a BatchItem's IDENTITY_FIELDS), with its files as they were before it was read (`input_files`):
    a file that changed while it was read is read again next time."""
    if not files:
        return
    values = {name: getattr(item, name, None) for name, _ in IDENTITY_FIELDS}
    if any(type(values[name]) is not kind for name, kind in IDENTITY_FIELDS) or len(values['sha256']) != 64:
        return
    _write(IDENTITIES, identity_revision(), _identity_key(path, selected), {'files': files, 'item': values})


# --- a CHD's tables, decoded once a process ----------------------------------------------------------------------------
def _shared_parse(chd) -> None:
    """`cd_chd.Chd._parse`, the tables of a file already decoded in this process given again: the same attributes, never read twice
    while the open file is the same one with the same size and date (each disc machine's recognition opens the same CHD)."""
    try:
        stat = os.fstat(chd._file.fileno())       # the file this reader opened, not whatever the path names a moment later
        key = (str(chd.path), stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns)
    except (OSError, AttributeError, ValueError):
        return _PARSE(chd)
    with _PARSED_LOCK:
        state = _parsed.get(key)
        if state is not None:
            _parsed.move_to_end(key)
    if state is not None:
        chd.__dict__.update(state)
        return None
    before = set(chd.__dict__)
    _PARSE(chd)
    state = {name: value for name, value in chd.__dict__.items() if name not in before}
    with _PARSED_LOCK:
        _parsed[key] = state
        while len(_parsed) > PARSED_MOST:
            _parsed.popitem(last=False)
    return None


@contextlib.contextmanager
def remembered():
    """Around a scan's identification: a disc whose files did not change since is known at once."""
    token = _SCANNING.set(True)
    try:
        yield
    finally:
        _SCANNING.reset(token)


def digest(disc) -> str:
    """`psx_disc.Disc.digest`: the same value, sooner."""
    files = key = None
    if _SCANNING.get():
        try:
            files = _files(disc)
        except OSError:
            files = None
        if files:
            key = f'{disc.path}|{disc.index}'
            if getattr(disc, 'rebuilt', False):       # tracks worked out by a machine's own reader (saturn_tracks): what it found counts too
                key += '|' + json.dumps(disc.geometry(), sort_keys=True)
            if (known := _known(key, files)) is not None:
                return known
    value = fast_digest(disc) or _SLOW(disc)
    if files:
        _remember(key, files, value)
    return value


def bind() -> None:
    """Every disc machine's digest, and every CHD's tables, go through here in this process (batch does it)."""
    digest._first = _SLOW
    psx_disc.Disc.digest = digest
    _shared_parse._first = _PARSE
    cd_chd.Chd._parse = _shared_parse
