"""Files fetched one by one from a project's pinned revision, each checked by its size and SHA-256 (docs/UPSTREAMS.md):
the 32X's SH-2 core, the System 32's MAME cores, the ZX Spectrum's ROMs and the Amstrad CPC's firmware.

The machine's module says what is fetched, from where, into which folder and in which words; only the fetching is here.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

RETRY_SECONDS = 3


def good(path: Path, size: int, digest: str) -> bool:
    try:
        return path.stat().st_size == size and hashlib.sha256(path.read_bytes()).hexdigest() == digest
    except OSError:
        return False


def fetch(folder: Path, url: str, files: dict, *, announce: str, offline: str, mismatch: str, emit=print,
          problem=None) -> Path:
    """`folder`, holding every file of `files` ({path below `url`: (size, SHA-256)}), fetched and checked on first use
    (conversions wait on one lock); nothing is fetched when they are all there. `announce` is said before the first download;
    `offline` is the player's sentence when a file cannot be had, `{cause}` in it being what failed; `mismatch` names a file
    of the wrong bytes (`{name}`). `problem(name, data)`, when given, is a further check of the machine: why `data` is not
    that file, or None."""
    from .library import entry_lock

    def held(name: str) -> bool:
        size, digest = files[name]
        if digest is None or not good(folder / name, size, digest):
            return False
        return problem is None or problem(name, (folder / name).read_bytes()) is None

    with entry_lock(folder, timeout=900):
        missing = [name for name in files if not held(name)]
        if not missing:
            return folder
        from .updater import download_pinned
        folder.mkdir(parents=True, exist_ok=True)
        emit(announce)
        for name in missing:
            size, digest = files[name]
            target = folder / name
            target.parent.mkdir(parents=True, exist_ok=True)
            partial = target.with_name(target.name + '.partial')
            try:
                partial.unlink(missing_ok=True)
                if digest is None:
                    raise ValueError('no pinned SHA-256')
                download_pinned(url + name, partial, size, digest, size, mismatch.format(name=name), wait=RETRY_SECONDS)
                reason = problem(name, partial.read_bytes()) if problem else None
                if reason:
                    raise ValueError(reason)
                partial.replace(target)
            except Exception as exc:  # noqa: BLE001 - every failure is the same sentence for the player
                partial.unlink(missing_ok=True)
                raise ValueError(offline.format(cause=exc.__class__.__name__)) from exc
    return folder
