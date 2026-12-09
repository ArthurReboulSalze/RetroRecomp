"""The packaged converter's one file: the window (gui/, Rust) with the converter's folder appended (format 1).

The window is what the player starts. Its first start of a build unpacks the converter (a PyInstaller folder build) once
into the user's cache, in a folder named after the build (gui/src/runtime.rs); later starts, the window's services
(`_bridge`) and the command line run the unpacked converter directly, with no unpacking at each start.

Layout, little-endian: the window's own bytes, then one record per file, then the trailer (TRAILER, the last 40 bytes).
A record is ENTRY (kind, method, path length, size, stored size), the path (UTF-8, '/'), then the stored bytes: a zlib
stream (method 1) or the bytes themselves (method 0). Kinds: a file, an executable file, a symbolic link (its target).
The trailer: where the records start, their length, the build id (the first 8 bytes of their SHA-256), the format, the
number of records, then MAGIC. gui/src/runtime.rs reads it; tests/test_runtime_payload.py checks both agree.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path, PurePosixPath
import struct
import zlib

MAGIC = b'RRRUNTIM'
FORMAT = 1
TRAILER = struct.Struct('<QQ8sII8s')       # start, length, id, format, entries, magic: 40 bytes
ENTRY = struct.Struct('<BBHQQ')            # kind, method, path length, size, stored size
FILE, EXECUTABLE, LINK = 0, 1, 2
STORED, ZLIB = 0, 1


def _records(folder: Path):
    """(path, kind, bytes) for every file under `folder`, sorted, so the same folder gives the same payload."""
    for path in sorted(folder.rglob('*'), key=lambda item: item.relative_to(folder).as_posix()):
        name = path.relative_to(folder).as_posix()
        if path.is_symlink():
            target = os.readlink(path)
            if Path(target).is_absolute() or not (path.parent / target).resolve().is_relative_to(folder.resolve()):
                raise ValueError(f'A link leaves the converter folder: {name} -> {target}')
            yield name, LINK, target.encode('utf-8')
        elif path.is_file():
            yield name, EXECUTABLE if os.access(path, os.X_OK) and os.name != 'nt' else FILE, path.read_bytes()


def payload(folder: Path) -> tuple[bytes, int]:
    """The records of `folder` and their count."""
    parts, count = [], 0
    for name, kind, data in _records(folder):
        packed = zlib.compress(data, 9) if kind != LINK else data
        method = ZLIB if kind != LINK and len(packed) < len(data) else STORED
        stored = packed if method == ZLIB else data
        path = name.encode('utf-8')
        parts += [ENTRY.pack(kind, method, len(path), len(data), len(stored)), path, stored]
        count += 1
    return b''.join(parts), count


def write(window: Path, folder: Path, destination: Path) -> str:
    """Write the one file: `window` with `folder` (the converter) appended. Returns the build id (hex)."""
    head = window.read_bytes()
    if read_trailer(head) is not None:
        raise ValueError('The window already carries a converter.')
    body, count = payload(folder)
    build = hashlib.sha256(body).digest()[:8]
    destination.write_bytes(head + body + TRAILER.pack(len(head), len(body), build, FORMAT, count, MAGIC))
    return build.hex()


def read_trailer(data: bytes) -> tuple[int, int, str, int] | None:
    """(start, length, build id, entries) of a file's converter, or None when it carries none."""
    if len(data) < TRAILER.size:
        return None
    start, length, build, version, count, magic = TRAILER.unpack(data[-TRAILER.size:])
    if magic != MAGIC:
        return None
    if version != FORMAT or start + length + TRAILER.size != len(data):
        raise ValueError('The converter appended to this file has an unknown or damaged form.')
    return start, length, build.hex(), count


def read(data: bytes) -> dict[str, tuple[int, bytes]]:
    """Every record of a one file: {path: (kind, bytes)}, checked the way the window checks it."""
    found = read_trailer(data)
    if found is None:
        raise ValueError('This file carries no converter.')
    start, length, build, count = found
    body = data[start:start + length]
    if hashlib.sha256(body).digest()[:8].hex() != build:
        raise ValueError('The converter appended to this file is damaged.')
    records, at = {}, 0
    while at < len(body):
        kind, method, size, raw, stored = ENTRY.unpack_from(body, at)
        at += ENTRY.size
        name = body[at:at + size].decode('utf-8')
        at += size
        part = PurePosixPath(name)
        if part.is_absolute() or '..' in part.parts or not name or kind not in (FILE, EXECUTABLE, LINK):
            raise ValueError(f'A record of the converter is not a plain path: {name}')
        content = body[at:at + stored]
        at += stored
        content = zlib.decompress(content) if method == ZLIB else content
        if len(content) != raw:
            raise ValueError(f'A record of the converter has the wrong size: {name}')
        records[name] = (kind, content)
    if len(records) != count:
        raise ValueError('The converter appended to this file is incomplete.')
    return records
