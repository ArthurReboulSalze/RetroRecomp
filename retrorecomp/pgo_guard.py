"""The guard of a runtime built with a recorded clang profile, shared by every machine that has one (gameboy_pgo.py, sega8_pgo.py).

A profile is a file of counters recorded once and shipped; the compiler silently ignores the counters of a function that changed.
So a machine gives its profile to a build only when three things still hold, and says why when one does not (`why_refused`):
the profile file is the recorded one, the compiler is the one that recorded it, and the digest of what the profiled files are
built from is the recorded one. Each machine keeps what is its own: the list of profiled files, where their includes are found,
what else its digest covers, its CMake text, its messages' frame and its recorder.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
from collections.abc import Callable, Iterable
from pathlib import Path

_INCLUDE = re.compile(rb'^[ \t]*#[ \t]*include[ \t]+"([^"]+)"', re.MULTILINE)


def lf(data: bytes) -> bytes:
    """Line endings do not count (Windows writes CRLF, Linux LF)."""
    return data.replace(b'\r\n', b'\n')


def include_closure(roots: Iterable[Path], folders: Iterable[Path], *, skip: Iterable[str] = (), resolve: bool = False) -> list[Path]:
    """The files `roots` that exist and every file they include (quoted includes, looked up beside the including file, then in
    `folders`), sorted. An include whose file name is in `skip` is not followed. `resolve` lists each file once by its real path;
    without it a file is listed as it was spelled."""
    folders = tuple(folders)
    skip = tuple(skip)
    found: dict[Path, None] = {}
    pending = list(roots)
    while pending:
        path = pending.pop()
        if resolve:
            path = path.resolve()
        if path in found or not path.is_file():
            continue
        found[path] = None
        for raw in _INCLUDE.findall(path.read_bytes()):
            name = raw.decode('utf-8', 'replace')
            if Path(name).name in skip:
                continue
            for folder in (path.parent, *folders):
                if (folder / name).is_file():
                    pending.append(folder / name)
                    break
    return sorted(found)


def digest(entries: Iterable[tuple[str, bytes]]) -> str:
    """SHA-256 of (name, content) pairs in the given order, with LF line endings."""
    result = hashlib.sha256()
    for name, data in entries:
        result.update(name.encode() + b'\0' + lf(data) + b'\0')
    return result.hexdigest()


def active_compiler() -> str | None:
    """'llvm-mingw <version>' when the converter builds with its portable clang, else None (Visual Studio, a Linux distribution's compiler):
    no profile exists for those, and a conversion says nothing about it."""
    from . import toolchain
    description = toolchain.describe()
    return description.get('compiler') if description.get('kind') == toolchain.LLVM else None


def load_record(path: Path) -> dict:
    """The record of a profile, or {} when it is missing or not a JSON object (never stops a conversion)."""
    try:
        entry = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return entry if isinstance(entry, dict) else {}


def why_refused(record: dict, profile: Path, compiler: str, runtime_fits: Callable[[object], bool], recorder: str) -> str:
    """Why the profile must not be given to this build, or '' when it fits.

    `runtime_fits` is given the record's `runtime_sha256` and is only called when the rest holds; `recorder` is the tool that records again."""
    try:
        data = profile.read_bytes() if record else b''
    except OSError:
        data = b''
    if not record or not data:
        return 'no recorded profile for this machine'
    if hashlib.sha256(data).hexdigest() != record.get('profile_sha256'):
        return 'the recorded profile file does not match its record'
    if record.get('compiler') != compiler:
        return (f'the profile was recorded with {record.get("compiler") or "an unknown compiler"}, this build uses {compiler} '
                f'(run {recorder} record)')
    if not runtime_fits(record.get('runtime_sha256')):
        return f'the runtime changed since the profile was recorded (run {recorder} record)'
    return ''


def place_profile(copy: Path, profile: Path | None) -> None:
    """The project's own copy of the profile, so a kept build does not depend on where the converter keeps its files.
    A copy an earlier conversion left is removed first: with None, none stays."""
    copy.unlink(missing_ok=True)
    if profile is not None:
        shutil.copyfile(profile, copy)
