"""What an exported game does not hold of its original, kept at the end of its file for a later reconversion or update (1.15.7).

Most games give their original back from what they play (rom_from_export). A few do not: a ZX Spectrum game holds the machine as its program left it,
not the tape or the snapshot; some arcade romsets have a file the board's model never reads. The batch asks this module once the game is built:
what the finished program cannot give back, and only that, is compressed and put after the published program, before its identity trailer. The
program itself is the bytes the conversion replayed, and reads nothing of it: PE and ELF loaders, and UPX's stub, ignore what follows the image.

Layout: « the block, zlib: the length of the list (4 bytes), the list in JSON ([[name, size, SHA-256]...]), the files one after the other »,
the block's length (8 bytes), `MAGIC`; then the identity trailer (export_identity), which stays the file's last bytes.

Never kept: a key file. The firmware a game carries is taken back from the game itself (firmware_back); the one a game holds only in part, the
QSound DSP dump (its first 8 KiB), is kept here whole. A file comes back only when its SHA-256 is the list's, and the original only when the game's
recorded identity says so (the reader's own check). An interface module: no stamp hashes it, and no game already converted is asked for.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import struct
import tempfile
import zlib

from . import export_identity
from .game_logs import swallowed

MAGIC = b'RRORIG01'
TRAILER = struct.Struct('<Q8s')
MAX_BYTES = 64 << 20                    # of the files kept; a few hundred KB in practice


def block(files: dict[str, bytes]) -> bytes:
    """What `insert` writes for `files` ({name: bytes})."""
    listed = json.dumps([[name, len(data), hashlib.sha256(data).hexdigest()] for name, data in files.items()], separators=(',', ':')).encode('utf-8')
    if sum(map(len, files.values())) > MAX_BYTES:
        raise ValueError('too much to keep beside a game')
    packed = zlib.compress(struct.pack('<I', len(listed)) + listed + b''.join(files.values()), 9)
    return packed + TRAILER.pack(len(packed), MAGIC)


def split(program: bytes) -> tuple[bytes, bytes]:
    """(the program alone, the block kept after it or nothing) of an executable's bytes without its identity trailer."""
    if program[-8:] != MAGIC or len(program) < TRAILER.size:
        return program, b''
    length, _ = TRAILER.unpack(program[-TRAILER.size:])
    start = len(program) - TRAILER.size - length
    return (program[:start], program[start:]) if start > 0 else (program, b'')


def read(executable) -> dict[str, bytes]:
    """{name: bytes} kept in the game at `executable`, each checked; {} when it keeps nothing, or a damaged block. Only the end of the file is
    read. OSError as reading does."""
    try:
        return _read(executable)
    except (ValueError, TypeError, struct.error, zlib.error) as error:
        swallowed('kept_original.read', error)
        return {}


def _read(executable) -> dict[str, bytes]:
    with open(executable, 'rb') as stream:
        size = stream.seek(0, os.SEEK_END)
        stream.seek(max(0, size - export_identity.TAIL))
        tail = stream.read()
        end = size - (len(tail) - len(export_identity.split(tail)[0]))
        if end < TRAILER.size:
            return {}
        stream.seek(end - TRAILER.size)
        length, magic = TRAILER.unpack(stream.read(TRAILER.size))
        start = end - TRAILER.size - length
        if magic != MAGIC or start <= 0 or length > MAX_BYTES:
            return {}
        stream.seek(start)
        packed = stream.read(length)
    decoder = zlib.decompressobj()
    raw = decoder.decompress(packed, MAX_BYTES + (1 << 20))
    count, = struct.unpack_from('<I', raw)
    found, at = {}, 4 + count
    for name, size, sha256 in json.loads(raw[4:at]):
        data = raw[at:at + size]
        at += size
        if hashlib.sha256(data).hexdigest() != sha256:
            raise ValueError('a damaged file beside the game')
        found[name] = data
    return found


def insert(whole: bytes, files: dict[str, bytes]) -> bytes:
    """An executable's bytes with `files` kept after its program, its identity trailer last as before."""
    program = export_identity.split(whole)[0]
    return split(program)[0] + block(files) + whole[len(program):]


def missing(system: str, source: Path, program: Path, options: dict | None = None) -> dict[str, bytes]:
    """What `program` (the game as built, not packed) does not give back of the player's `source`: {name: bytes}, empty for most games."""
    from . import rom_from_export
    reader = rom_from_export.KEEPERS.get(system)
    if reader is None:
        return {}
    try:
        return reader(Path(source), Path(program), options)
    except Exception as error:                                  # a finished game is published whatever happens here: it only keeps nothing
        swallowed('kept_original', error)
        return {}


def publish(target: Path, files: dict[str, bytes], report: dict, pending: bool, emit=None) -> bool:
    """Put `files` into the game just published as `target` (or waiting to be, `pending`), by the same atomic replacement; returns whether it
    waits for the game to close. The report's record of the identity trailer names the new bytes; the program's own hash does not change.
    The game is already published when this is called: a failure here leaves it, and its report, as they are."""
    from .publishing import is_pending
    try:
        return _publish(Path(target), files, report, pending, emit)
    except Exception as error:
        swallowed('kept_original.publish', error)
        return is_pending(Path(target))


def _publish(target: Path, files: dict[str, bytes], report: dict, pending: bool, emit) -> bool:
    from .publishing import is_pending, job_path, publish_executable
    pending = pending and is_pending(target)                    # the game may have closed since: the new one is then in its place
    source = Path(json.loads(job_path(target).read_text(encoding='utf-8'))['staged']) if pending else target
    added = block(files)
    whole = insert(source.read_bytes(), files)
    folder = job_path(target).parent
    folder.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(prefix='kept-', dir=folder)
    staged = Path(name)
    try:
        with os.fdopen(handle, 'wb') as stream:
            stream.write(whole)
        if os.name != 'nt':
            staged.chmod(source.stat().st_mode & 0o777)
        waits = publish_executable(staged, target, compact=False, emit=emit)
    finally:
        staged.unlink(missing_ok=True)
    trailer = report.get('identity_trailer')
    if isinstance(trailer, dict):
        trailer['sha256'] = hashlib.sha256(whole).hexdigest()
    report['kept_original'] = {'files': len(files), 'bytes': len(added)}
    return waits
