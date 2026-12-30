"""The Android app's own file (docs/ANDROID.md), fetched for the player to put on a phone: the one attached to this converter's own release,
never the latest, because the app and the converter must speak the same way (phone_link.VERSION). It is kept alone in `datas/android-app`, so that
the folder a file manager shows holds nothing else. The converter installs nothing on a phone.

An interface module: no game is built with it, so it is in no stamp.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

from . import __version__, android_kit
from .paths import data_directory

NAME = 'Retro-Recomp-Android-beta.apk'
SHA256 = ''                               # empty: not published yet, and the window says nothing of the app
BYTES = 0
FILE_VARIABLE = 'RETRO_RECOMP_ANDROID_APP'              # a local file, copied instead of the download (a trial, a test)


def address() -> str:
    from .updater import RELEASE_BASE
    return f'{RELEASE_BASE}/download/v{__version__}/{NAME}'


def local() -> Path | None:
    path = Path(os.environ.get(FILE_VARIABLE, '').strip() or '-')
    return path if path.is_file() else None


def available() -> bool:
    """Whether the app can be had here: published with this release (or a local file stands for it), and the games it plays can be made."""
    return bool(SHA256 or local()) and android_kit.available()


def place() -> Path:
    return data_directory() / 'android-app' / NAME


def wanted() -> tuple[int, str]:
    """The size and the SHA-256 the file must have."""
    source = local()
    if source is None:
        return BYTES, SHA256
    data = source.read_bytes()
    return len(data), hashlib.sha256(data).hexdigest()


def here() -> bool:
    """The file is in its place, whole, and it is this release's."""
    from .updater import _same_file
    return _same_file(place(), *wanted())


def get(progress=lambda done, total: None, stopped=lambda: False) -> Path:
    """The file in its place, fetched when it is not there yet; `progress(done, total)`. InterruptedError once `stopped()`. What came of an
    unfinished download is removed, and an older app stays until the new one is whole."""
    from .transfers import transfer
    from .updater import ToolInstallError, download_pinned
    if not available():
        raise ToolInstallError('The Android app is not published with this release.')
    target, (size, digest) = place(), wanted()
    if here():
        return target
    if stopped():
        raise InterruptedError('The download was stopped.')
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(f'.{NAME}.part')
    try:
        if (source := local()) is not None:
            data = source.read_bytes()
            # the very bytes that were measured: a file being built again meanwhile is refused, as a download that does not match is
            if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
                raise ToolInstallError(f'{NAME}: the file changed while it was read.')
            part.write_bytes(data)
            progress(size, size)
        else:
            # the window's bar shows it too: the player may have gone on meanwhile
            with transfer('file', NAME, size) as told:
                def moved(done):
                    told.moved(done)
                    progress(done, size)
                download_pinned(address(), part, size, digest, size + 1, f'{NAME}: the file does not match its expected checksum.', stopped=stopped, progress=moved)
        os.replace(part, target)
    finally:
        part.unlink(missing_ok=True)
    return target
