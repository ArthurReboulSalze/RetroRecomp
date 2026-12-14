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


class _Refused(Exception):
    """The bytes arrived and are not the file: the reason."""


def _disk(path: Path, exc: OSError, instead: str) -> ValueError:
    return ValueError(f'Could not write {path}: {exc.strerror or exc.__class__.__name__}. Free some disk space or check '
                      f'that folder, then try again.{instead}')


def fetch(folder: Path, url: str, files: dict, *, announce: str, offline: str, mismatch: str, emit=print,
          problem=None, instead: str = '') -> Path:
    """`folder`, holding every file of `files` ({path below `url`: (size, SHA-256)}), fetched and checked on first use
    (conversions wait on one lock); nothing is fetched when they are all there. `announce` is said before the first download.
    Each failure is told for what it is, in a ValueError: `offline` when the file cannot be had from the network (`{cause}` in
    it being what failed), `mismatch` when other bytes arrived (`{name}`), and a sentence of its own when this PC cannot
    write the file. `instead` is the player's other way out, added to the last two (the offline sentence names it itself).
    `problem(name, data)`, when given, is a further check of the machine: why `data` is not that file, or None."""
    from .library import entry_lock
    from .updater import UpdateConnectionError, UpdateServiceError

    def held(name: str) -> bool:
        size, digest = files[name]
        if digest is None or not good(folder / name, size, digest):
            return False
        return problem is None or problem(name, (folder / name).read_bytes()) is None

    def wrong(name: str, reason: str = '') -> ValueError:
        reason = reason.removeprefix(f'{name}: ')
        return ValueError(mismatch.format(name=name) + (f' ({reason})' if reason else '')
                          + f' Nothing of it was kept: try again later.{instead}')

    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise _disk(folder, exc, instead) from exc
    with entry_lock(folder, timeout=900):
        missing = [name for name in files if not held(name)]
        if not missing:
            return folder
        from .updater import download_pinned
        emit(announce)
        for name in missing:
            size, digest = files[name]
            target = folder / name
            partial = target.with_name(target.name + '.partial')
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                partial.unlink(missing_ok=True)
                if digest is None:
                    raise _Refused('no pinned SHA-256')
                download_pinned(url + name, partial, size, digest, size, mismatch.format(name=name), wait=RETRY_SECONDS)
                reason = problem(name, partial.read_bytes()) if problem else None
                if reason:
                    raise _Refused(reason)
                partial.replace(target)
            except (UpdateConnectionError, UpdateServiceError) as exc:
                raise ValueError(offline.format(cause=exc.__class__.__name__)) from exc
            except _Refused as exc:
                raise wrong(name, str(exc)) from exc
            except ValueError as exc:        # the downloader's refusal: another size or SHA-256 than the pinned one
                raise wrong(name) from exc
            except OSError as exc:
                raise _disk(target, exc, instead) from exc
            except Exception as exc:  # noqa: BLE001 - anything else from the network's side is told as not fetched
                raise ValueError(offline.format(cause=exc.__class__.__name__)) from exc
            finally:
                try:
                    partial.unlink(missing_ok=True)
                except OSError:
                    pass
    return folder
