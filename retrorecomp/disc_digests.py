"""A disc's digest, fast and remembered (Retro-Recomp's own code, MIT; a player's remark of 15 December 2026: 213 Mega-CD discs took more
than an hour to join the list).

The identity of a Mega-CD, PlayStation, CD-i or Saturn game is the digest of its discs as raw sectors (psx_disc.Disc.digest), the same
for a CHD and for the CUE sheet it was made from. Out of a CHD that means decoding the whole disc: one hunk asked at a time from one
reader took ten seconds a disc, on one core, again each time the same file was added. Here:

- `fast_digest` gives the same digest from `native/disc_stream`: several threads decode, one stream comes back in order. Anything it
  cannot do (another container, no build tools, a damaged file) is left to the first reader, which says what is wrong in its own words.
- `remembered` keeps the digests of a scan in datas/disc-digests.json, by the disc's files with their sizes and dates. Only a scan
  reads them (batch._identified); a conversion computes the digest of what it converts.

`bind` puts the fast digest in the shared reader's place, as imported_store does for the paths: psx_disc is a game input of every disc
machine, so writing it there would convert every disc again for the same result (tests/test_disc_digests.py compares the two). Judge
module: it says which disc a file is, and puts nothing into a game."""
from __future__ import annotations

import contextlib
import contextvars
import hashlib
import json
import os
import struct
import subprocess
import threading
from pathlib import Path

from . import psx_disc

SOURCE = Path('native') / 'disc_stream' / 'disc_stream.c'
NAME = 'disc-digests.json'
MOST = 20_000                   # discs remembered; past it the oldest go
CHUNK = 4 << 20
BUILD_TIMEOUT = 900
_SLOW = psx_disc.Disc.digest    # the first reader's: the reference, and what is left to it
_LOCK = threading.Lock()
_SCANNING = contextvars.ContextVar('scanning', default=False)
_unavailable = False            # the tool could not be built in this process: not tried again for each disc


# --- the reader ------------------------------------------------------------------------------------------------------
def tool_folder() -> Path:
    from . import pcecd_build
    from .core import ASSETS, ROOT
    from .toolchain import suffix
    key = hashlib.sha256((ASSETS / SOURCE).read_bytes() + b'\0' + pcecd_build.LIBCHDR_REV.encode()).hexdigest()[:12]
    return ROOT / '.deps' / f'disc-stream-{key}{suffix()}'


def ensure_tool(emit=lambda text: None) -> Path:
    """The reader, built when absent (a few seconds, once)."""
    from .core import serialized_setup
    from .platforms import build_executable
    exe = build_executable(tool_folder() / 'build', 'disc_stream')
    return exe if exe.is_file() else serialized_setup(_build)(exe, emit)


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
    from .core import ConversionError, core_process
    from .core_budget import parked
    try:
        exe = ensure_tool()
    except (ConversionError, OSError, subprocess.SubprocessError):
        _unavailable = True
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
            return digest.hexdigest() if process.wait() == 0 and left == 0 else None
    except OSError:
        return None
    finally:
        if process is not None:
            if process.poll() is None:
                process.kill()
                process.wait()
            for stream in (process.stdin, process.stdout):
                with contextlib.suppress(OSError):
                    stream.close()
            core_process(process, False)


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


def _store() -> Path:
    from .paths import data_directory
    return data_directory() / NAME


def _load() -> dict:
    try:
        data = json.loads(_store().read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _known(key: str, files: list) -> str | None:
    entry = _load().get(key)
    if isinstance(entry, dict) and entry.get('files') == files and isinstance(entry.get('digest'), str) and len(entry['digest']) == 64:
        return entry['digest']
    return None


def _remember(key: str, files: list, digest: str) -> None:
    from .library import atomic_json
    with _LOCK:
        data = _load()
        data.pop(key, None)
        data[key] = {'files': files, 'digest': digest}
        for old in list(data)[:max(0, len(data) - MOST)]:
            del data[old]
        with contextlib.suppress(OSError):
            _store().parent.mkdir(parents=True, exist_ok=True)
            atomic_json(_store(), data)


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
            if (known := _known(key, files)) is not None:
                return known
    value = fast_digest(disc) or _SLOW(disc)
    if files:
        _remember(key, files, value)
    return value


def bind() -> None:
    """Every disc machine's digest goes through here in this process (batch does it)."""
    psx_disc.Disc.digest = digest
