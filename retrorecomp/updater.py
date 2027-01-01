"""User-initiated, platform-specific portable converter updates from GitHub."""
from __future__ import annotations

from dataclasses import dataclass
import ctypes
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import select
import zipfile

from . import __label__, __version__, tls_roots
from .game_logs import swallowed
from .platforms import target_id
from .throttle import Throttle

tls_roots.ensure()      # Linux: find the distribution's CA bundle before the first HTTPS request


REPOSITORY = "ArthurReboulSalze/RetroRecomp"
API_URL = f"https://api.github.com/repos/{REPOSITORY}/releases?per_page=100"
RELEASE_BASE = f"https://github.com/{REPOSITORY}/releases"
MAX_ARCHIVE_BYTES = 200 * 1024 * 1024
# The base copy of the same release (the installer's Retro-Recomp-base.zip):
# the release tooling attaches it under exactly this name, and the update
# places it beside the converter under the same name.
BASE_ASSET = 'Retro-Recomp-base.zip'
# The same limit as the online update of the base (online_base.BASE_FULL_LIMIT): 433 MB on 1 January 2027, and growing.
MAX_BASE_BYTES = 1024 * 1024 * 1024
UPDATE_PREFIX = ".RetroRecomp-update-"


class UpdateConnectionError(Exception):
    """The release server could not be reached through the current network."""


class UpdateServiceError(Exception):
    """The release server responded, but could not serve the request."""


def _open_release_url(request: urllib.request.Request, timeout: int):
    try:
        return urllib.request.urlopen(request, timeout=timeout)
    except urllib.error.HTTPError as error:
        if error.code in (401, 403, 407):
            raise UpdateConnectionError() from error
        raise UpdateServiceError() from error
    except OSError as error:
        tls_roots.note_failure(error)
        raise UpdateConnectionError() from error


def _read_release_bytes(response, size: int) -> bytes:
    try:
        block = response.read(size)
    except (OSError, http.client.IncompleteRead) as error:
        raise UpdateConnectionError() from error
    if not block and getattr(response, 'length', None):     # closed before the end: read(n) says nothing of it
        raise UpdateConnectionError()
    return block


@dataclass(frozen=True)
class Update:
    version: str
    url: str
    page: str
    digest: str
    size: int
    target: str = 'windows-x86_64'
    # Plain-text release notes of every version newer than the installed one,
    # newest first, so a skipped version's changes are shown too.
    notes: str = ''
    # The base copy attached to the same release; empty when the release has none.
    base_url: str = ''
    base_digest: str = ''
    base_size: int = 0


NOTES_LIMIT = 12000


def release_notes(body, limit: int = NOTES_LIMIT) -> str:
    """The GitHub release body as readable plain text.

    The notes are written in Markdown and hard-wrapped; a dialog wraps them
    itself. Headings, emphasis, code marks and link targets are dropped, the
    lines of one paragraph or bullet are joined, and the text is bounded."""
    if not isinstance(body, str) or not body.strip():
        return ''
    text = body.replace('\r\n', '\n')[:limit * 2]
    text = re.sub(r'\[([^\]]+)\]\([^)]*\)', r'\1', text)
    text = re.sub(r'(\*\*|__|`)', '', text)
    blocks, current = [], []
    def flush():
        if current:
            blocks.append(' '.join(part.strip() for part in current))
            current.clear()
    for line in text.split('\n'):
        stripped = line.strip()
        if not stripped or stripped == '---':
            flush()
            continue
        if stripped.startswith('#'):
            flush()
            blocks.append(stripped.lstrip('#').strip())
            continue
        if re.match(r'^[-*+]\s+', stripped):
            flush()
            current.append('• ' + stripped[1:].strip())
            continue
        current.append(stripped)
    flush()
    result = '\n\n'.join(block for block in blocks if block)
    if len(result) > limit:
        cut = result[:limit].rsplit('\n', 1)[0].rstrip()
        result = cut + '\n…'
    return result


def release_asset(target: str) -> str:
    names = {'windows-x86_64': 'Retro-Recomp.exe',
             'linux-x86_64': 'Retro-Recomp-linux-x86_64'}
    if target not in names:
        raise ValueError('No compatible converter update is available for this platform.')
    return names[target]


def _asset_fields(asset: dict, name: str, limit: int):
    """(digest, size) of an uploaded asset called `name`, checked the same way
    for the converter and for its base copy; None for anything else."""
    digest = asset.get("digest", "")
    size = asset.get("size", 0)
    if (asset.get("name") == name and asset.get("state") == "uploaded"
            and isinstance(digest, str) and re.fullmatch(r"sha256:[0-9a-fA-F]{64}", digest)
            and isinstance(size, int) and not isinstance(size, bool) and 0 < size <= limit):
        return digest[7:].lower(), size
    return None


def _target_platform(executable: Path) -> str:
    if executable.name.casefold() == 'retro-recomp.exe':
        return 'windows-x86_64'
    if executable.name in ('Retro-Recomp', 'Retro-Recomp-linux-x86_64'):
        return 'linux-x86_64'
    raise ValueError('Update is only available in the packaged converter')


_NUMBERS = re.compile(r"v?(\d{1,5})\.(\d{1,5})\.(\d{1,5})")


def parse_version(text) -> tuple[int, int, int] | None:
    """The one parser of a converter version: '1.10.0' or 'v1.10.0' as (1, 10, 0).
    Anything else (a development build, '', None, four numbers, a part above 65535) is None: unknown."""
    found = _NUMBERS.fullmatch(text.strip()) if isinstance(text, str) else None
    numbers = tuple(int(part) for part in found.groups()) if found else None
    return numbers if numbers and max(numbers) <= 0xffff else None


def version_sort_key(text) -> tuple:
    """A key that orders versions as numbers (1.6.4 < 1.8.0 < 1.9.1 < 1.10.0); what does not parse comes after every
    real version, among themselves by text, and never raises."""
    numbers = parse_version(text)
    return (0, numbers, '') if numbers else (1, (), str(text or ''))


def _version(value: str) -> tuple[int, int, int] | None:
    """A release tag: the 'v' is required."""
    return parse_version(value) if isinstance(value, str) and value.startswith('v') else None


STABLE = 1 << 30        # a release comes after every beta of its version


def _stage(label: str) -> int:
    """Where a build stands among those of its version: its beta's number ('beta' is the first), STABLE without a label, 0 for
    any other label (older than all)."""
    if not label:
        return STABLE
    found = re.fullmatch(r'beta(?:\.([1-9][0-9]{0,3}))?', label)
    return int(found.group(1) or 1) if found else 0


def _release(tag) -> tuple | None:
    """A release tag as (its numbers, its stage): 'v1.15.1' is a release, 'v1.15.1-beta.2' a beta. Anything else is None. The
    converters of before 1.15.0 read no beta tag at all, so none of them is ever offered one."""
    numbers, dash, label = tag.partition('-') if isinstance(tag, str) else ('', '', '')
    number = _version(numbers)
    stage = _stage(label) if label or not dash else 0
    return (number, stage) if number and stage else None


def is_beta(version: str) -> bool:
    """A found update's version ('1.15.1-beta.2') is a beta's."""
    number = _release('v' + version) if isinstance(version, str) else None
    return number is not None and number[1] != STABLE


def select_update(releases: list[dict], current: str = __version__, *, target: str | None = None,
                  label: str = __label__, beta: bool = False) -> Update | None:
    """The newest release above the installed build; `beta` (the player's choice) counts the betas too. Never an older one: a
    player who leaves the betas waits for the release that follows."""
    target = target or target_id()
    wanted = release_asset(target)
    installed = _version("v" + current)
    if installed is None:
        raise ValueError("Invalid installed version")
    installed = installed, _stage(label)
    candidates = []
    notes = []
    for release in releases:
        tag = release.get("tag_name", "")
        number = _release(tag)
        # A labelled build (a beta) is older than its own version's release: that release is offered too.
        if not number or number <= installed or release.get("draft") or (number[1] != STABLE and not beta):
            continue
        text = release_notes(release.get("body"))
        if text:
            notes.append((number, f"{tag[1:]}\n\n{text}" if not text.startswith(tag[1:]) else text))
        # Pre-releases are intentional in this project; GitHub's /latest omits them.
        assets = release.get("assets", [])
        base = next((fields for asset in assets
                     if (fields := _asset_fields(asset, BASE_ASSET, MAX_BASE_BYTES))), None)
        for asset in assets:
            fields = _asset_fields(asset, wanted, MAX_ARCHIVE_BYTES)
            if fields:
                candidates.append((number, tag, wanted, fields[0], fields[1], base))
    if not candidates:
        return None
    number, tag, name, digest, size, base = max(candidates, key=lambda item: item[0])
    # Only versions up to the offered one; newest first, bounded as a whole.
    text = "\n\n".join(entry for n, entry in sorted(notes, reverse=True) if n <= number)
    if len(text) > NOTES_LIMIT:
        text = text[:NOTES_LIMIT].rsplit("\n", 1)[0].rstrip() + "\n…"
    return Update(tag[1:], f"{RELEASE_BASE}/download/{tag}/{name}",
                  f"{RELEASE_BASE}/tag/{tag}", digest, size, target, text,
                  f"{RELEASE_BASE}/download/{tag}/{BASE_ASSET}" if base else "",
                  base[0] if base else "", base[1] if base else 0)


def check_for_update(beta: bool = False) -> Update | None:
    request = urllib.request.Request(API_URL, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": f"RetroRecomp/{__version__}",
    })
    with _open_release_url(request, timeout=15) as response:
        payload = _read_release_bytes(response, 2 * 1024 * 1024 + 1)
    if len(payload) > 2 * 1024 * 1024:
        raise ValueError("GitHub release response is too large")
    releases = json.loads(payload)
    if not isinstance(releases, list):
        raise ValueError("Invalid GitHub release response")
    return select_update(releases, beta=beta)


def _safe_job_dir(job_dir: Path, target: Path) -> Path:
    root = job_dir.resolve()
    if root.parent != target.resolve().parent or not root.name.startswith(UPDATE_PREFIX):
        raise ValueError("Invalid update directory")
    return root


def _make_writable(function, path, error) -> None:
    """rmtree helper: the base copy is read only, so unlock it and try again."""
    os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
    function(path)


def _remove_job_dir(job_dir: Path, target: Path) -> None:
    root = _safe_job_dir(job_dir, target)
    if sys.version_info >= (3, 12):
        shutil.rmtree(root, onexc=_make_writable)
    else:
        shutil.rmtree(root, onerror=_make_writable)


def _only_the_helper(folder: Path) -> bool:
    """An update that ended: finish_update removed all but the helper, whose program was still closing (an update under way
    has its download or its job beside it)."""
    return {item.name for item in folder.iterdir()} <= {'updater-helper.exe', 'updater-helper'}


def clean_leftovers(executable: Path, older: float = 86400.0, now: float | None = None, patience: float = 10.0) -> int:
    """Remove the update folders left beside `executable`: the one of the update that has just ended, for which this waits up to
    `patience` seconds until its helper has closed, and those a converter closed during a download left, once a day old (a
    running update takes minutes). How many were removed; a folder that cannot be removed is left."""
    now, removed, ends = time.time() if now is None else now, 0, time.monotonic() + patience
    for folder in executable.resolve().parent.glob(UPDATE_PREFIX + '*'):
        try:
            ended = folder.is_dir() and any(folder.iterdir()) and _only_the_helper(folder)
            if not ended and not (folder.is_dir() and now - folder.stat().st_mtime > older):
                continue
            while True:
                try:
                    _remove_job_dir(folder, executable)
                    break
                except OSError:
                    if not ended or time.monotonic() >= ends:
                        raise
                    time.sleep(0.5)
            removed += 1
        except (OSError, ValueError):
            pass
    return removed


def discard_update(job_dir: Path, executable: Path) -> None:
    """Remove a prepared update if its detached helper could not be started."""
    _remove_job_dir(job_dir, executable)


def _download_verified(url: str, destination: Path, size: int, digest: str, limit: int, mismatch: str, stopped=None,
                       progress=None) -> None:
    """Fetch `url` into `destination`; the size and SHA-256 must be the ones GitHub published. `stopped()` is asked between
    two pieces: true ends the download with InterruptedError. `progress(received)` is told the bytes received so far."""
    request = urllib.request.Request(url, headers={"User-Agent": f"RetroRecomp/{__version__}"})
    hasher = hashlib.sha256()
    received = 0
    with _open_release_url(request, timeout=60) as response, destination.open("wb") as output:
        while chunk := _read_release_bytes(response, 1024 * 1024):
            received += len(chunk)
            if stopped is not None and stopped():
                raise InterruptedError('The download was stopped.')
            if received > limit:
                raise ValueError("Release download is too large")
            output.write(chunk)
            hasher.update(chunk)
            if progress is not None:
                progress(received)
    if received != size or hasher.hexdigest() != digest:
        raise ValueError(mismatch)


def _same_file(path: Path, size: int, digest: str) -> bool:
    """`path` holds exactly the published file (its size, then its SHA-256): a base already beside the converter needs no
    second download (a player of 1.15.0 waited minutes for the 336 MB base he had, without a sign: 15 December 2026)."""
    try:
        if not path.is_file() or path.stat().st_size != size:
            return False
        hasher = hashlib.sha256()
        with path.open('rb') as stream:
            for block in iter(lambda: stream.read(1 << 20), b''):
                hasher.update(block)
        return hasher.hexdigest() == digest
    except OSError:
        return False


def download_pinned(url: str, destination: Path, size: int, digest: str, limit: int, mismatch: str, *,
                    attempts: int = 3, wait: float = 3, stopped=None, progress=None) -> None:
    """A pinned file from a project's download site (C-BIOS, EmuTOS), or the converter's own update. SourceForge sends each request to a mirror and a
    mirror may refuse it, which is not the player's network: a refused or broken connection is tried again, up to
    `attempts` times, waiting a little longer each time. A wrong size or hash is never retried. `stopped` and `progress`:
    _download_verified's; `stopped` ends the waits too. Without `progress` its caller has no line of its own: the window's bar
    shows it (transfers.py)."""
    if progress is None:
        from .transfers import transfer
        with transfer('file', urllib.parse.unquote(url.split('?', 1)[0].rsplit('/', 1)[-1]), size) as told:
            download_pinned(url, destination, size, digest, limit, mismatch, attempts=attempts, wait=wait, stopped=stopped,
                            progress=told.moved)
        return
    import time
    for attempt in range(attempts):
        try:
            _download_verified(url, destination, size, digest, limit, mismatch, stopped, progress)
            return
        except UpdateConnectionError:
            if attempt == attempts - 1:
                raise
            if stopped is None:
                time.sleep(wait * (attempt + 1))
                continue
            for _ in range(round(wait * (attempt + 1) * 4)):
                if stopped():
                    raise InterruptedError('The download was stopped.') from None
                time.sleep(0.25)


def prepare_update(update: Update, executable: Path, stopped=None, progress=None) -> tuple[Path, str]:
    """Download only after a click; stage on the install volume without touching games. `stopped()` true ends it, and
    nothing of it is left. `progress(done, total)` follows the bytes of every download together; the base is not
    downloaded when the copy beside the converter is already the release's (it is then left in place)."""
    executable = executable.resolve()
    if _target_platform(executable) != update.target:
        raise ValueError('Downloaded update targets a different platform.')
    base_needed = bool(update.base_url) and not _same_file(executable.parent / BASE_ASSET, update.base_size, update.base_digest)
    total = update.size + (update.base_size if base_needed else 0)
    told = (lambda before: (lambda received: progress(before + received, total))) if progress is not None else (lambda before: None)
    job_dir = Path(tempfile.mkdtemp(prefix=UPDATE_PREFIX, dir=executable.parent)).resolve()
    archive_path = job_dir / "download"
    try:
        download_pinned(update.url, archive_path, update.size, update.digest, MAX_ARCHIVE_BYTES,
                        "Downloaded release checksum does not match GitHub", stopped=stopped, progress=told(0))
        staged = job_dir / 'files' / executable.name
        staged.parent.mkdir(parents=True)
        archive_path.replace(staged)
        with staged.open("rb") as candidate:
            header = candidate.read(20)
            if update.target == 'windows-x86_64' and header[:2] != b"MZ":
                raise ValueError("Release does not contain a Windows executable")
            if update.target == 'linux-x86_64' and (len(header) < 20 or
                    header[:7] != b'\x7fELF\x02\x01\x01' or header[18:20] != b'\x3e\x00'
                    or int.from_bytes(header[16:18], 'little') not in (2, 3)):
                raise ValueError('Release does not contain a Linux x86-64 executable')
        if update.target == 'linux-x86_64':
            staged.chmod((executable.stat().st_mode & 0o777) | 0o100)
        files = {executable.name: update.digest}
        if base_needed:
            # The base copy of the same release, checked like the converter and
            # installed beside it, replacing the previous copy.
            base = job_dir / 'files' / BASE_ASSET
            download_pinned(update.base_url, base, update.base_size, update.base_digest, MAX_BASE_BYTES,
                            "Downloaded base checksum does not match GitHub", stopped=stopped, progress=told(update.size))
            with base.open("rb") as candidate:
                if candidate.read(4) != b"PK" + bytes((3, 4)) or not zipfile.is_zipfile(base):
                    raise ValueError("Release does not contain a base archive")
            base.chmod(stat.S_IREAD)       # like the installer's copy: read only
            files[BASE_ASSET] = update.base_digest
        if getattr(sys, "frozen", False):
            environment = os.environ.copy()
            environment["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
            subprocess.run([str(staged), "_verify-update", update.version],
                           cwd=job_dir, env=environment, stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                           timeout=45, check=True)
        token = uuid.uuid4().hex
        job = {"token": token, "version": update.version, "target": str(executable),
               "parent_pid": os.getpid(), "files": files}
        (job_dir / "job.json").write_text(json.dumps(job), encoding="utf-8")
        shutil.copy2(executable, job_dir / ('updater-helper.exe' if update.target.startswith('windows') else 'updater-helper'))
        return job_dir, token
    except BaseException:
        _remove_job_dir(job_dir, executable)
        raise


def _start_detached(command: list[str], cwd: Path) -> None:
    """Start a converter process that outlives this one: no console, no inherited handles, its own session on Linux.
    PYINSTALLER_RESET_ENVIRONMENT makes a packaged (onefile) converter unpack its own bundle instead of reusing this
    process's, which this process's bootloader removes when it exits."""
    environment = os.environ.copy()
    environment["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    subprocess.Popen(command, cwd=cwd, env=environment, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                     close_fds=True, start_new_session=os.name != 'nt')


def start_update_helper(job_dir: Path, token: str) -> None:
    job, target = _read_job(job_dir, token)
    helper = job_dir / ('updater-helper.exe' if _target_platform(target).startswith('windows') else 'updater-helper')
    _start_detached([str(helper), "_apply-update", str(job_dir), token], job_dir)


def restart_command(pid: int) -> tuple[list[str], Path]:
    """Options › « Save and restart Retro-Recomp »: the command (and its folder) that opens this converter again once
    process `pid` has closed. The packaged converter starts its own executable; a source run starts this Python with
    RetroRecomp.py. The new process waits for `pid` first (`wait_for_restart`), as `_finish-update` waits for the update
    helper: the single-instance check (gui.claim_instance) would otherwise find the old window and leave."""
    if getattr(sys, "frozen", False):
        from .paths import program
        executable = program().resolve()
        return [str(executable), "_restart", str(pid)], executable.parent
    from .paths import ROOT                 # the checkout this source run belongs to (never this module's own file)
    script = ROOT / "RetroRecomp.py"
    return [sys.executable, str(script), "_restart", str(pid)], script.parent


def start_restart() -> None:
    """Start the converter again; it opens its window once this process has exited. OSError when it cannot start."""
    command, folder = restart_command(os.getpid())
    _start_detached(command, folder)


def wait_for_restart(pid: int) -> None:
    """In the restarted converter: wait (two minutes at most) for the previous one to close, then let it open."""
    try:
        _wait_for_process(pid)
    except (OSError, ValueError, TimeoutError):
        pass


def _read_job(job_dir: Path, token: str) -> tuple[dict, Path]:
    job = json.loads((job_dir / "job.json").read_text(encoding="utf-8"))
    target = Path(job["target"]).resolve()
    _target_platform(target)
    if (job.get("token") != token
            or _safe_job_dir(job_dir, target) != job_dir.resolve()):
        raise ValueError("Invalid update job")
    return job, target


def _wait_for_process(pid: int, timeout_ms: int = 120000) -> None:
    if os.name != "nt":
        if not isinstance(pid, int) or pid <= 0 or pid == os.getpid():
            raise ValueError('Invalid update process identity')
        try:
            descriptor = os.pidfd_open(pid)
        except ProcessLookupError:
            return
        try:
            if not select.select([descriptor], [], [], timeout_ms/1000)[0]:
                raise TimeoutError('The previous converter did not close')
        finally:
            os.close(descriptor)
        return
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
    kernel.OpenProcess.restype = ctypes.c_void_p
    kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    kernel.WaitForSingleObject.restype = ctypes.c_uint32
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = kernel.OpenProcess(0x100000, False, pid)
    if not handle:
        return
    try:
        if kernel.WaitForSingleObject(handle, timeout_ms) != 0:
            raise TimeoutError("The previous converter did not close")
    finally:
        kernel.CloseHandle(handle)


def _install_files(job_dir: Path, target: Path, files: dict[str, str]) -> None:
    """Replace only the converter; reverse the change if installation fails."""
    staged = job_dir / "files"
    backup = job_dir / "backup"
    _target_platform(target)
    if target.name not in files or not set(files) <= {target.name, BASE_ASSET}:
        raise ValueError("Invalid update manifest")
    changed = []
    try:
        for relative, expected in files.items():
            source = staged / relative
            if hashlib.sha256(source.read_bytes()).hexdigest() != expected:
                raise ValueError("Staged update changed after verification")
        # The previous EXE remains recoverable until the restarted app cleans up.
        for relative in sorted(files):
            destination = target.parent / relative
            previous = backup / relative
            if destination.parent != target.parent and destination.parent.is_symlink():
                raise ValueError("Update target is a linked directory")
            destination.parent.mkdir(parents=True, exist_ok=True)
            previous.parent.mkdir(parents=True, exist_ok=True)
            had_previous = destination.exists()
            if had_previous:
                os.replace(destination, previous)
            changed.append((relative, had_previous))
            os.replace(staged / relative, destination)
    except BaseException:
        _rollback_files(job_dir, target, changed)
        raise


def _rollback_files(job_dir: Path, target: Path, changed: list[tuple[str, bool]]) -> None:
    for relative, had_previous in reversed(changed):
        destination = target.parent / relative
        previous = job_dir / "backup" / relative
        if destination.exists():
            os.replace(destination, job_dir / "files" / relative)
        if had_previous:
            os.replace(previous, destination)


def apply_update(job_dir: Path, token: str) -> int:
    """Run from a temporary copy of the old EXE, then restart the new one."""
    job_dir = job_dir.resolve()
    job, target = _read_job(job_dir, token)
    try:
        _wait_for_process(job["parent_pid"])
        _install_files(job_dir, target, job["files"])
    except Exception as error:
        job["error"] = str(error)
        (job_dir / "job.json").write_text(json.dumps(job), encoding="utf-8")
        if not target.is_file():
            return 1
    try:
        _start_detached([str(target), "_finish-update", str(job_dir), token, str(os.getpid())], target.parent)
    except OSError as error:
        if not job.get("error"):
            _rollback_files(job_dir, target, [(name, (job_dir / "backup" / name).exists())
                                               for name in job["files"]])
        job["error"] = str(error)
        (job_dir / "job.json").write_text(json.dumps(job), encoding="utf-8")
        return 1
    return 1 if job.get("error") else 0


def finish_update(job_dir: Path, token: str, helper_pid: int) -> str | None:
    """Run in the restarted EXE; remove temporary files after the helper exits."""
    job, target = _read_job(job_dir.resolve(), token)
    _wait_for_process(helper_pid, timeout_ms=30000)
    error = job.get("error")
    try:
        _remove_job_dir(job_dir, target)
    except OSError:
        # The installed converter should still open if cleanup is briefly
        # delayed by an antivirus scanner. No games or user data are touched.
        pass
    return error


# --- Build tools ------------------------------------------------------------
# Converting a game compiles its generated C code on this computer (the ROM
# never leaves it), so conversion needs a C/C++ toolchain; playing does not.
# The converter installs the smallest set itself, with the user's consent:
# on Windows a portable Git and the portable compiler (llvm-mingw, CMake and
# Ninja, about 400 MB, no administrator rights; see toolchain.py), on
# Debian/Ubuntu the apt packages below. This lives beside the converter
# updater, which is interface code: it never changes a generated game.

MINGIT_URL = ('https://github.com/git-for-windows/git/releases/download/'
              'v2.56.0.windows.3/MinGit-2.56.0.3-64-bit.zip')
MINGIT_SHA256 = '2e5619966e588fde5f8122c5557cad50c0fbafcaed736689f40ec1dfb1d78ea7'
MINGIT_BYTES = 39854943
# Debian 13 / Ubuntu: what a conversion and the pinned SDL2 build use.
LINUX_PACKAGES = ('build-essential', 'cmake', 'ninja-build', 'pkg-config', 'git', 'curl',
                  'libx11-dev', 'libxext-dev', 'libxrandr-dev', 'libxcursor-dev', 'libxi-dev',
                  'libxinerama-dev', 'libxss-dev', 'libxfixes-dev', 'libxkbcommon-dev', 'libwayland-dev',
                  'libasound2-dev', 'libpulse-dev', 'libudev-dev', 'libgl-dev', 'libegl-dev', 'libgles-dev',
                  'libdrm-dev', 'libgbm-dev', 'libdbus-1-dev',
                  # What the converter's own window loads by name when it starts on X11, absent from a minimal system and
                  # brought by none of the above: it reads the keyboard's layout through it (gui/, winit).
                  'libxkbcommon-x11-0')


# The same set for Fedora (and RHEL-like systems), one name for one name: build-essential becomes gcc, gcc-c++ and make.
# The OpenGL ES headers come from libglvnd-devel since Fedora 45 (mesa-libGLES-devel is gone); dnf_packages() gives the
# older name back to the releases that still have it.
DNF_PACKAGES = ('gcc', 'gcc-c++', 'make', 'cmake', 'ninja-build', 'pkgconf-pkg-config', 'git', 'curl',
                'libX11-devel', 'libXext-devel', 'libXrandr-devel', 'libXcursor-devel', 'libXi-devel',
                'libXinerama-devel', 'libXScrnSaver-devel', 'libXfixes-devel', 'libxkbcommon-devel',
                'wayland-devel', 'alsa-lib-devel', 'pulseaudio-libs-devel', 'systemd-devel',
                'mesa-libGL-devel', 'mesa-libEGL-devel', 'libglvnd-devel', 'libdrm-devel',
                'mesa-libgbm-devel', 'dbus-devel', 'libxkbcommon-x11')
FEDORA_GLES_REPLACED_IN = 45        # first Fedora release without mesa-libGLES-devel
LEGACY_GLES_PACKAGE = 'mesa-libGLES-devel'
GLES_PACKAGE = 'libglvnd-devel'

# A package is only a means: what a conversion needs is its files. When one of these headers is on the system the
# package that normally brings them counts as installed, whatever the release calls it (the package check alone sent a
# Fedora 45 user round a loop: dnf had nothing to install and the check still failed).
PACKAGE_FILES = {
    'mesa-libGL-devel': ('GL/gl.h',), 'libgl-dev': ('GL/gl.h',),
    'mesa-libEGL-devel': ('EGL/egl.h',), 'libegl-dev': ('EGL/egl.h',),
    'libglvnd-devel': ('GLES2/gl2.h', 'EGL/egl.h'), LEGACY_GLES_PACKAGE: ('GLES2/gl2.h',), 'libgles-dev': ('GLES2/gl2.h',),
}
HEADER_DIRECTORIES = ('/usr/include', '/usr/local/include')


class ToolInstallError(Exception):
    """A build tool could not be installed; the message is for the user."""


def tools_directory() -> Path:
    from .toolchain import tools_directory as directory
    return directory()


def use_installed_tools() -> None:
    """Put the converter's own portable tools first on PATH (call at start)."""
    git = tools_directory() / 'mingit' / 'cmd'
    if os.name == 'nt' and (git / 'git.exe').is_file():
        entries = os.environ.get('PATH', '').split(os.pathsep)
        if str(git) not in entries:
            os.environ['PATH'] = os.pathsep.join([str(git), *entries])
    from .toolchain import ToolchainError, select
    try:
        select()   # puts Retro-Anvil on PATH when installed: llvm-mingw, CMake and Ninja (Windows), Zig and its tools (Linux)
    except ToolchainError:
        pass


def _windows_compiler() -> bool:
    try:
        from .core import ConversionError, toolchain
        toolchain()
        return True
    except (ConversionError, OSError, ValueError, KeyError, subprocess.SubprocessError):
        return False


def _os_release_values(os_release: str | None = None) -> dict | None:
    """ID, ID_LIKE and VERSION_ID of /etc/os-release (its text when given); None without the file."""
    if os_release is None:
        for path in ('/etc/os-release', '/usr/lib/os-release'):
            try:
                os_release = Path(path).read_text(encoding='utf-8', errors='replace')
                break
            except OSError:
                continue
    if os_release is None:
        return None
    values = {}
    for line in os_release.splitlines():
        key, separator, value = line.partition('=')
        if separator and key.strip() in ('ID', 'ID_LIKE', 'VERSION_ID'):
            values[key.strip()] = value.strip().strip('"\'').lower()
    return values


def linux_family(os_release: str | None = None) -> str | None:
    """'debian' (Debian, Ubuntu and their derivatives), 'fedora' (Fedora, RHEL and
    their derivatives, Bazzite among them) or None, from /etc/os-release (ID, then
    ID_LIKE). `os_release` is that file's text (read from the system when None).
    Without the file, the package tool that is there decides."""
    values = _os_release_values(os_release)
    if values is not None:
        names = (values.get('ID', '') + ' ' + values.get('ID_LIKE', '')).split()
        if any(name in ('debian', 'ubuntu') for name in names):
            return 'debian'
        if any(name in ('fedora', 'rhel', 'centos') for name in names):
            return 'fedora'
    if shutil.which('dpkg-query'):
        return 'debian'
    if shutil.which('rpm') and shutil.which('dnf'):
        return 'fedora'
    return None


def fedora_release(os_release: str | None = None) -> int | None:
    """The number of a Fedora release (45 for Fedora 45; Bazzite and the other Fedora derivatives carry it as their VERSION_ID);
    None on a RHEL-like system (its VERSION_ID is the RHEL one), on an unknown one or when the file says no number."""
    values = _os_release_values(os_release) or {}
    names = (values.get('ID', '') + ' ' + values.get('ID_LIKE', '')).split()
    version = values.get('VERSION_ID', '').split('.')[0]
    if 'fedora' in names and not {'rhel', 'centos'} & set(names) and version.isdigit():
        return int(version)
    return None


def dnf_packages(os_release: str | None = None) -> tuple[str, ...]:
    """DNF_PACKAGES with the OpenGL ES package of this release: libglvnd-devel on Fedora 45 and later (and when the release
    cannot be read), mesa-libGLES-devel on the older Fedora releases and on the RHEL-like systems."""
    values = _os_release_values(os_release) or {}
    names = (values.get('ID', '') + ' ' + values.get('ID_LIKE', '')).split()
    release = fedora_release(os_release)
    if (release is not None and release < FEDORA_GLES_REPLACED_IN) or {'rhel', 'centos'} & set(names):
        return tuple(LEGACY_GLES_PACKAGE if name == GLES_PACKAGE else name for name in DNF_PACKAGES)
    return DNF_PACKAGES


def linux_packages(family: str | None = None) -> tuple[str, ...]:
    """The build packages of a distribution family: the dnf names for 'fedora', else the apt names."""
    return dnf_packages() if (family or linux_family()) == 'fedora' else LINUX_PACKAGES


def linux_install_hint() -> str:
    """A sentence naming the command that installs the build packages of this distribution (apt or dnf), to follow a
    missing-tools error; empty on a distribution that is neither."""
    family = linux_family()
    if family is None:
        return ''
    return '. Install the build packages: sudo ' + ' '.join(linux_install_command(linux_packages(family), family))


def _provided_by_files(name: str) -> bool:
    """Whether the files package `name` is there for (PACKAGE_FILES) are on the system, whatever the package is called."""
    files = PACKAGE_FILES.get(name)
    return bool(files) and all(any((Path(root) / file).is_file() for root in HEADER_DIRECTORIES) for file in files)


def _linux_missing_packages() -> list[str]:
    family = linux_family()
    if family == 'fedora' and shutil.which('rpm'):
        names = dnf_packages()
        command = ['rpm', '-q', '--qf', '%{NAME}\n', *names]
    elif family == 'debian' and shutil.which('dpkg-query'):
        command = ['dpkg-query', '-W', '-f', '${Package} ${db:Status-Status}\n', *LINUX_PACKAGES]
        names = LINUX_PACKAGES
    else:
        return []
    try:
        result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding='utf-8', errors='replace', timeout=30)
    except (OSError, subprocess.SubprocessError):
        return []
    if family == 'fedora':
        # rpm prints the name of an installed package and "package X is not installed" for the others.
        installed = {line.strip() for line in result.stdout.splitlines()}
    else:
        installed = {line.split()[0] for line in result.stdout.splitlines()
                     if line.strip().endswith(' installed')}
    return [name for name in names if name not in installed and not _provided_by_files(name)]


def missing_build_tools() -> dict:
    """What a conversion still needs on this computer: {} when ready.

    Windows: {'git': bool, 'compiler': bool}; Linux: {'anvil': True} while Retro-Anvil, the converter's own build kit, is
    not installed (every player gets it, no sudo), else {}; without a kit to fetch (another processor, a release whose kit
    is not published, RETRO_RECOMP_TOOLCHAIN=system), as before: {'packages': [...]} (Debian/Ubuntu: apt names; Fedora and
    relatives: dnf names), or {'commands': [...]} on other distributions."""
    use_installed_tools()
    if os.name == 'nt':
        needs = {'git': not shutil.which('git'), 'compiler': not _windows_compiler()}
        return {key: True for key, value in needs.items() if value}
    if linux_kit_offered():
        from . import anvil
        return {} if anvil.installed() else {'anvil': True}
    return system_build_tools_missing()


def tools_download_bytes(missing: dict) -> int:
    """What `missing` (missing_build_tools) downloads here, from the pinned archives' sizes, the compiled-code cache and the prebuilt SDL2
    that come with the compiler included. The system's packages are not counted: only their manager knows."""
    from . import anvil, object_store, toolchain as pins
    kit, windows_tools = bool(missing.get('anvil')), bool(missing.get('compiler'))
    size = MINGIT_BYTES if missing.get('git') else 0
    if windows_tools:
        size += pins.CMAKE_BYTES + pins.NINJA_BYTES + pins.LLVM_MINGW_BYTES + anvil.WINDOWS_SDL_BYTES
    if kit and not os.environ.get(anvil.ARCHIVE_VARIABLE):          # a local copy of the kit downloads nothing
        size += anvil.LINUX_BYTES
    if (kit or windows_tools) and object_store.executable() is None:
        size += object_store.CCACHE_BYTES if windows_tools else object_store.CCACHE_LINUX_BYTES
    return size


def linux_kit_offered() -> bool:
    """Retro-Anvil is the build kit of this Linux computer: an x86-64 system, a kit this converter can fetch (published, or
    a local copy named by anvil.ARCHIVE_VARIABLE) or one already installed, and the system's tools not asked for by name."""
    from . import anvil
    from .toolchain import SYSTEM, requested
    if os.name == 'nt' or requested() == SYSTEM or not anvil.linux_supported():
        return False
    return anvil.installed() or bool(anvil.LINUX_SHA256) or bool(os.environ.get(anvil.ARCHIVE_VARIABLE))


def system_build_tools_missing() -> dict:
    """Linux without Retro-Anvil: the system's compiler, tools and SDL development packages that are missing."""
    commands = [name for name in ('cmake', 'ninja', 'cc', 'c++', 'git', 'pkg-config') if not shutil.which(name)]
    packages = _linux_missing_packages()
    if packages:
        return {'packages': packages}
    return {'commands': commands} if commands else {}


def _download(url: str, destination: Path, progress, *, limit: int, label: str) -> None:
    request = urllib.request.Request(url, headers={'User-Agent': f'RetroRecomp/{__version__}'})
    try:
        with urllib.request.urlopen(request, timeout=60) as response, destination.open('wb') as out:
            total = int(response.headers.get('Content-Length') or 0)
            done = 0
            while True:
                block = response.read(1 << 16)
                if not block:
                    break
                done += len(block)
                if done > limit:
                    raise ToolInstallError(f'{label}: unexpected download size.')
                out.write(block)
                progress(label, done, total)
            if done < total:
                raise ConnectionError('the connection closed before the end')
    except urllib.error.URLError as error:
        raise ToolInstallError(f'{label}: download failed ({error.reason}).') from error
    except OSError as error:
        raise ToolInstallError(f'{label}: download failed ({error}).') from error


def _download_retried(url: str, destination: Path, progress, *, limit: int, label: str, attempts: int = 3,
                      wait: float = 3, step=None) -> None:
    """_download, a refused or broken connection tried again (waiting a little longer each time), as the git front does;
    a wrong size is never retried. `step(key, **values)` says each new try (« trying again (2/3) »)."""
    import time
    for attempt in range(attempts):
        try:
            _download(url, destination, progress, limit=limit, label=label)
            return
        except ToolInstallError as error:
            import errno
            cause = error.__cause__
            full = isinstance(cause, OSError) and cause.errno == errno.ENOSPC      # a full disk: trying again changes nothing
            if not isinstance(cause, (urllib.error.URLError, OSError)) or full or attempt == attempts - 1:
                raise
            if step is not None:
                step('tools_step_retry', name=label, attempt=attempt + 2, attempts=attempts)
            time.sleep(wait * (attempt + 1))


def install_git(progress) -> None:
    """Portable MinGit, pinned and hash-checked, in datas/tools/mingit."""
    import zipfile
    target = tools_directory() / 'mingit'
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        archive = Path(temp) / 'mingit.zip'
        _download_retried(MINGIT_URL, archive, progress, limit=MINGIT_BYTES + 1, label='Git')
        if hashlib.sha256(archive.read_bytes()).hexdigest() != MINGIT_SHA256:
            raise ToolInstallError('Git: the download does not match its expected checksum.')
        unpacked = Path(temp) / 'mingit'
        with zipfile.ZipFile(archive) as package:
            for member in package.infolist():
                if not (unpacked / member.filename).resolve().is_relative_to(unpacked.resolve()):
                    raise ToolInstallError('Git: unsafe archive member.')
            package.extractall(unpacked)
        # A marker naming the archive, so that place_folder keeps only a copy of exactly this one (an older one is replaced).
        stamp = '.retro-recomp-mingit.json'
        (unpacked / stamp).write_text(json.dumps({'sha256': MINGIT_SHA256}), encoding='utf-8')

        def current(folder: Path) -> bool:
            try:
                return json.loads((folder / stamp).read_text(encoding='utf-8')).get('sha256') == MINGIT_SHA256
            except (OSError, ValueError, AttributeError):
                return False
        from .anvil import place_folder
        place_folder(unpacked, target, current)
    use_installed_tools()


def _unpack(archive: Path, destination: Path, keep, label: str) -> None:
    """Extract only the members `keep(relative_name)` accepts, below the
    archive's single top folder (stripped when there is one)."""
    import zipfile
    root = destination.resolve()
    with zipfile.ZipFile(archive) as package:
        names = [member.filename for member in package.infolist()]
        first = names[0].split('/', 1)[0] + '/' if names and '/' in names[0] else ''
        top = first if first and all(name.startswith(first) for name in names) else ''
        for member in package.infolist():
            relative = member.filename[len(top):]
            if not relative or member.is_dir() or not keep(relative):
                continue
            target = (destination / relative).resolve()
            if not target.is_relative_to(root):
                raise ToolInstallError(f'{label}: unsafe archive member.')
            target.parent.mkdir(parents=True, exist_ok=True)
            with package.open(member) as source, target.open('wb') as out:
                shutil.copyfileobj(source, out, 1 << 20)


def _keep_llvm(name: str) -> bool:
    """x64 compiler, linker, resource compiler and libraries only: the
    32-bit, ARM, Python and debugger parts of llvm-mingw are not needed."""
    top = name.split('/', 1)[0]
    if top in ('i686-w64-mingw32', 'aarch64-w64-mingw32', 'armv7-w64-mingw32', 'python', 'busybox', 'share'):
        return False
    if name.startswith(('lib/libear/', 'lib/libscanbuild/')):
        return False
    if top == 'bin':
        leaf = name.rsplit('/', 1)[-1].lower()
        return not leaf.startswith(('lldb', 'liblldb', 'libpython', 'clangd', 'clang-tidy', 'clang-format',
                                    'git-clang', 'run-clang', 'scan-build', 'python')) \
            and not leaf.endswith(('.py', '.sh'))
    # Resource directory: Windows libraries and headers, not Linux sanitizers.
    return '/lib/linux/' not in '/' + name and '/lib/darwin/' not in '/' + name


def _keep_cmake(name: str) -> bool:
    if name.startswith(('doc/', 'man/', 'share/vim', 'share/emacs', 'share/bash-completion', 'share/aclocal')):
        return False
    if name.startswith('share/cmake-') and '/Help/' in name:
        return False
    return not (name.startswith('bin/') and name.rsplit('/', 1)[-1].lower() in ('cmake-gui.exe', 'cpack.exe', 'ctest.exe'))


def _verify_toolchain(root: Path) -> None:
    """Compile and run one program with the unpacked tools, so a bad archive
    or a pruned file fails here, not in the middle of someone's conversion."""
    clang = root / 'llvm-mingw' / 'bin' / 'clang.exe'
    environment = {**os.environ, 'PATH': os.pathsep.join(
        [str(root / 'llvm-mingw' / 'bin'), str(root / 'cmake' / 'bin'), str(root / 'ninja'), os.environ.get('PATH', '')])}
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    with tempfile.TemporaryDirectory() as temp:
        source = Path(temp) / 'check.c'
        source.write_text('#include <stdio.h>\n#include <windows.h>\nint main(void){puts("ok");return 0;}\n', encoding='ascii')
        program = Path(temp) / 'check.exe'
        commands = [[str(clang), '-O2', '-static', str(source), '-o', str(program)], [str(program)],
                    [str(root / 'llvm-mingw' / 'bin' / 'llvm-windres.exe'), '--version'],
                    [str(root / 'cmake' / 'bin' / 'cmake.exe'), '--version'], [str(root / 'ninja' / 'ninja.exe'), '--version']]
        for command in commands:
            try:
                result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace',
                                        timeout=120, env=environment, creationflags=flags)
            except (OSError, subprocess.SubprocessError) as error:
                raise ToolInstallError(f'Build tools: {Path(command[0]).name} does not run ({error}).') from error
            if result.returncode:
                raise ToolInstallError(f'Build tools: {Path(command[0]).name} failed: {result.stdout.strip()[-300:]}')


def install_toolchain(progress) -> None:
    """Portable llvm-mingw, CMake and Ninja, pinned and hash-checked, in
    datas/tools. No administrator rights; nothing outside that folder."""
    from . import toolchain as pins
    tools = tools_directory()
    tools.mkdir(parents=True, exist_ok=True)
    packages = (('CMake', 'cmake', pins.CMAKE_URL, pins.CMAKE_SHA256, pins.CMAKE_BYTES, pins.CMAKE_VERSION, _keep_cmake),
                ('Ninja', 'ninja', pins.NINJA_URL, pins.NINJA_SHA256, pins.NINJA_BYTES, pins.NINJA_VERSION, lambda name: True),
                ('LLVM-MinGW', 'llvm-mingw', pins.LLVM_MINGW_URL, pins.LLVM_MINGW_SHA256, pins.LLVM_MINGW_BYTES,
                 pins.LLVM_MINGW_VERSION, _keep_llvm))
    with tempfile.TemporaryDirectory(dir=tools) as temp:
        staged = Path(temp) / 'staged'
        for label, folder, url, sha256, size, version, keep in packages:
            archive = Path(temp) / (folder + '.zip')
            _download_retried(url, archive, progress, limit=size + 1, label=label)
            digest = hashlib.sha256()
            with archive.open('rb') as stream:
                for block in iter(lambda: stream.read(1 << 20), b''):
                    digest.update(block)
            if digest.hexdigest() != sha256:
                raise ToolInstallError(f'{label}: the download does not match its expected checksum.')
            _unpack(archive, staged / folder, keep, label)
            archive.unlink()
            (staged / folder / pins.STAMP).write_text(json.dumps({'version': version, 'sha256': sha256}), encoding='utf-8')
        _verify_toolchain(staged)
        # The tools move to their final folder only once everything is checked, each by anvil.place_folder (a lock across
        # processes, a complete folder kept): the window and a command line may install at once.
        from .anvil import place_folder
        pinned = pins._pinned()

        def current(folder: Path) -> bool:
            version, marker = pinned[folder.name]
            try:
                stamp = json.loads((folder / pins.STAMP).read_text(encoding='utf-8'))
            except (OSError, ValueError):
                return False
            return isinstance(stamp, dict) and stamp.get('version') == version and (folder / marker).is_file()

        for folder in ('llvm-mingw', 'cmake', 'ninja'):
            place_folder(staged / folder, tools / folder, current)
    use_installed_tools()
    # The compiled-code cache and the prebuilt SDL2 come with the tools; without them the builds simply go without the cache
    # or compile SDL, so nothing that goes wrong with them (offline, a refused download) fails the tools' installation.
    for extra in (install_object_store, install_windows_sdl):
        try:
            extra(progress)
        except Exception as error:
            swallowed('optional tool', error, UpdateConnectionError, UpdateServiceError, ToolInstallError)


def install_object_store(progress) -> Path:
    """The pinned ccache of the compiled-code cache (object_store), checked by size and SHA-256, in datas/tools/ccache.
    It is moved into place only once it has run; an installation already current is left as it is."""
    from . import object_store as pins
    current = pins.executable()
    if current is not None:
        return current
    tools = tools_directory()
    tools.mkdir(parents=True, exist_ok=True)
    label = 'ccache'
    windows = os.name == 'nt'
    url, size, digest = ((pins.CCACHE_URL, pins.CCACHE_BYTES, pins.CCACHE_SHA256) if windows else
                         (pins.CCACHE_LINUX_URL, pins.CCACHE_LINUX_BYTES, pins.CCACHE_LINUX_SHA256))
    program = 'ccache.exe' if windows else 'ccache'
    with tempfile.TemporaryDirectory(dir=tools) as temp:
        archive = Path(temp) / ('ccache.zip' if windows else 'ccache.tar.xz')
        _download(url, archive, progress, limit=size + 1, label=label)
        if archive.stat().st_size != size or hashlib.sha256(archive.read_bytes()).hexdigest() != digest:
            raise ToolInstallError(f'{label}: the download does not match its expected checksum.')
        staged = Path(temp) / 'ccache'
        keep = lambda name: name.rsplit('/', 1)[-1].lower() in (program, 'license.md', 'license.html', 'license.adoc')
        if windows:
            _unpack(archive, staged, keep, label)
        else:
            import tarfile
            with tarfile.open(archive, 'r:xz') as package:
                for member in package.getmembers():
                    if member.isfile() and keep(member.name):
                        member.name = member.name.rsplit('/', 1)[-1]
                        package.extract(member, staged, filter='data')
            (staged / program).chmod(0o755)
        try:
            ran = subprocess.run([str(staged / program), '--version'], stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', timeout=60,
                                 creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except (OSError, subprocess.SubprocessError) as error:
            raise ToolInstallError(f'{label}: does not run ({error}).') from error
        if ran.returncode or f'ccache version {pins.CCACHE_VERSION}' not in ran.stdout:
            raise ToolInstallError(f'{label}: unexpected program ({ran.stdout.strip()[:120]}).')
        (staged / pins.STAMP).write_text(json.dumps({'version': pins.CCACHE_VERSION, 'sha256': digest}),
                                         encoding='utf-8')
        from .anvil import place_folder
        target = pins.tool_folder()
        place_folder(staged, target, lambda folder: pins.executable(folder) is not None)    # a current copy is never replaced
    return target / program


def _file_matches(path: Path, size: int, digest: str) -> bool:
    if path.stat().st_size != size:
        return False
    hasher = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            hasher.update(block)
    return hasher.hexdigest() == digest


def _kit_archive(temp: Path, progress, label: str, asset: str, digest: str, size: int, suffix: str, step=None) -> Path:
    """The kit archive: a local copy (anvil.ARCHIVE_VARIABLE) or the release asset, checked by size and SHA-256 when the
    asset is pinned. A local copy of a kit not published yet is taken as it is (the release check, a developer)."""
    from . import anvil
    local = os.environ.get(anvil.ARCHIVE_VARIABLE, '').strip()
    if local and Path(local).name.endswith(suffix):
        archive = Path(local)
        if not archive.is_file():
            raise ToolInstallError(f'{label}: {archive} does not exist.')
    elif not digest:
        raise ToolInstallError(f'{label}: this release has no published kit to download.')
    else:
        archive = temp / asset
        _download_retried(anvil.RELEASE_URL + asset, archive, progress, limit=size + 1, label=label, step=step)
    if digest and not _file_matches(archive, size, digest):
        raise ToolInstallError(f'{label}: the download does not match its expected checksum.')
    return archive


def _verify_linux_kit(root: Path) -> None:
    """Compile and run a C and a C++ program with the unpacked kit, through CMake and Ninja as a game is built, so that a
    damaged archive fails here and not in someone's conversion. Zig prepares its glibc stubs and libc++ once, here."""
    from . import anvil
    environment = dict(os.environ)
    environment['ZIG_GLOBAL_CACHE_DIR'] = str(root / 'zig-cache')
    environment['PATH'] = os.pathsep.join([str(root / 'bin'), environment.get('PATH', '')])
    with tempfile.TemporaryDirectory() as temp:
        source = Path(temp) / 'src'
        source.mkdir()
        (source / 'check.c').write_text('#include <stdio.h>\n#include <SDL.h>\nint main(void){SDL_version v; SDL_GetVersion(&v);'
                                        'printf("ok %d\\n", v.major); return 0;}\n', encoding='ascii')
        (source / 'check.cpp').write_text('#include <string>\n#include <cstdio>\nint main(){std::string s("ok");'
                                          'std::puts(s.c_str());return 0;}\n', encoding='ascii')
        (source / 'CMakeLists.txt').write_text(
            'cmake_minimum_required(VERSION 3.16)\nproject(check C CXX)\nfind_package(SDL2 CONFIG REQUIRED)\n'
            'add_executable(check_c check.c)\ntarget_link_libraries(check_c PRIVATE SDL2::SDL2-static m)\n'
            'add_executable(check_cpp check.cpp)\n', encoding='ascii')
        build = Path(temp) / 'build'
        tools = root / 'bin'
        commands = [[str(tools / 'cmake'), '-S', str(source), '-B', str(build), '-G', 'Ninja', '-DCMAKE_BUILD_TYPE=Release',
                     f'-DCMAKE_PREFIX_PATH={(root / "sdl").as_posix()}',
                     *anvil.cmake_arguments(tools)],
                    [str(tools / 'cmake'), '--build', str(build)],
                    [str(build / 'check_c')], [str(build / 'check_cpp')]]
        for command in commands:
            try:
                result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', timeout=900,
                                        env={**environment, 'SDL_AUDIODRIVER': 'dummy', 'SDL_VIDEODRIVER': 'dummy'})
            except (OSError, subprocess.SubprocessError) as error:
                raise ToolInstallError(f'{anvil.NAME}: {Path(command[0]).name} does not run ({error}).') from error
            if result.returncode:
                raise ToolInstallError(f'{anvil.NAME}: {Path(command[0]).name} failed: {result.stdout.strip()[-400:]}')


def unpack_kit(archive: Path, staged: Path, step=None, total: int = 0) -> None:
    """Unpack the kit's .tar.xz below its single top folder. A hard link names its target by its path in the archive,
    top folder included: it loses the folder too, or it would point at nothing. Read as a stream (getmembers would first
    decompress all of it, a silent wait); `step('tools_step_unpack', done=, total=)` follows the bytes written, at most a
    few times a second, `total` being the installed size the kit pins (anvil.LINUX_INSTALLED_BYTES)."""
    import tarfile
    from . import anvil
    written, top, every = 0, None, Throttle(0.25)
    with tarfile.open(archive, 'r:xz') as package:
        for member in package:
            if top is None:
                top = member.name.split('/', 1)[0] + '/'
            if not member.name.startswith(top) or member.name == top.rstrip('/'):
                continue
            written += member.size if member.isfile() else 0
            if step is not None and every.due():
                step('tools_step_unpack', name=anvil.NAME, done=written, total=max(total, written))
            member.name = member.name[len(top):]
            if member.islnk():
                if not member.linkname.startswith(top):
                    raise tarfile.TarError(f'{member.name}: a hard link outside the kit ({member.linkname})')
                member.linkname = member.linkname[len(top):]
            package.extract(member, staged, filter='data')


# How long an install waits for another one of this computer (a second command line, the window and a command line): the
# other is downloading and unpacking the same kit, which it then shares.
KIT_LOCK_SECONDS = 3600


def install_anvil(progress, step=None) -> Path:
    """Retro-Anvil for Linux: one pinned archive (Zig, CMake, Ninja, ccache, SDL2...) unpacked in datas/tools, checked by
    compiling with it, and moved into place only then. No sudo, nothing outside that folder. `progress` follows the
    download; `step(key, **values)` says what comes after it (unpacking, with the bytes written; checking).

    One install at a time across processes (library.entry_lock beside the kit): a second one waits, then finds the kit the
    first one installed and returns it. A complete kit is never deleted: only an unfinished folder is replaced, by one rename."""
    from contextlib import ExitStack
    from . import anvil
    from .library import entry_lock
    target = anvil.kit_directory()
    target.parent.mkdir(parents=True, exist_ok=True)
    folder = target.parent / 'retro-anvil-install'
    with ExitStack() as held:
        try:
            held.enter_context(entry_lock(folder, timeout=0))
        except TimeoutError:
            # Another install of this computer holds it (a second command line, the window): say so, then wait for it.
            if step is not None:
                step('tools_step_waiting', name=anvil.NAME)
            try:
                held.enter_context(entry_lock(folder, timeout=KIT_LOCK_SECONDS))
            except TimeoutError as error:
                raise ToolInstallError(f'{anvil.NAME}: another install of the kit has been running on this computer for more '
                                       f'than {KIT_LOCK_SECONDS // 60} minutes; it is left alone. Try again once it has '
                                       'ended.') from error
        if not anvil.installed():
            _install_anvil_now(target, progress, step)
        use_installed_tools()
        try:
            install_object_store(progress)   # the compiled-code cache, from ccache's own release; optional; under the same lock
        except Exception as error:
            swallowed('optional tool', error, UpdateConnectionError, UpdateServiceError, ToolInstallError)
    return target


def _install_anvil_now(target: Path, progress, step) -> None:
    import tarfile
    from . import anvil
    label = anvil.NAME
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        archive = _kit_archive(Path(temp), progress, label, anvil.LINUX_ASSET, anvil.LINUX_SHA256, anvil.LINUX_BYTES,
                               '-linux-x86_64.tar.xz', step=step)
        staged = Path(temp) / 'kit'
        if step is not None:
            step('tools_step_unpack', name=label, done=0, total=anvil.LINUX_INSTALLED_BYTES)
        try:
            unpack_kit(archive, staged, step, anvil.LINUX_INSTALLED_BYTES)
        except (tarfile.TarError, OSError, EOFError) as error:
            raise ToolInstallError(f'{label}: the archive cannot be unpacked ({error}).') from error
        if not anvil.installed(staged):
            raise ToolInstallError(f'{label}: the archive is not the kit this converter expects '
                                   f'({anvil.NAME} {anvil.KIT}, glibc {anvil.GLIBC}).')
        if step is not None:
            step('tools_step_check', name=label)
        _verify_linux_kit(staged)
        anvil.place_folder(staged, target, anvil.installed)     # a complete kit kept; an unfinished one replaced


def install_kit_or_system(progress, step=None, use_kit: bool = True) -> tuple[str, dict, str]:
    """The fallback rule of the build tools on Linux, shared by the window (ui_bridge_extras) and the command line
    (cli_commands): install Retro-Anvil (`use_kit`), and when it cannot come (offline, a refused download, a folder that
    cannot be written) or was refused, the system's tools convert when they are all there.

    Returns (outcome, missing, error): 'kit' (installed); 'system' (the system's tools are used: step('tools_step_fallback',
    error=...) said it); or 'missing' (the system's tools are not all there: `missing` is system_build_tools_missing()'s
    answer, {'packages': [...]} or {'commands': [...]}, for the caller to install or to name). `error`: why the kit is not
    used ('' when it was refused)."""
    error = ''
    if use_kit:
        try:
            install_anvil(progress, step)
            return 'kit', {}, ''
        except (ToolInstallError, OSError) as failure:
            error = str(failure) or type(failure).__name__
    missing = system_build_tools_missing()
    if missing:
        return 'missing', missing, error
    if step is not None:
        step('tools_step_fallback', error=error)
    return 'system', {}, error


def install_windows_sdl(progress, step=None) -> Path | None:
    """Retro-Anvil's prebuilt SDL2 for Windows (the same library the converter would build with the pinned llvm-mingw), in
    datas/tools; platforms.sdl_install puts it in place of a build. None when the release has none published."""
    import zipfile
    from . import anvil
    target = anvil.windows_sdl_directory()
    if (target / anvil.SDL_MANIFEST).is_file():
        return target
    if not anvil.WINDOWS_SDL_SHA256 and not os.environ.get(anvil.ARCHIVE_VARIABLE, '').endswith('-windows-x86_64.zip'):
        return None
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        # The label is what the window says: « Downloading SDL2 (Retro-Anvil)… x / 1.4 MB ».
        archive = _kit_archive(Path(temp), progress, f'SDL2 ({anvil.NAME})', anvil.WINDOWS_SDL_ASSET, anvil.WINDOWS_SDL_SHA256,
                               anvil.WINDOWS_SDL_BYTES, '-windows-x86_64.zip', step=step)
        staged = Path(temp) / 'sdl'
        _unpack(archive, staged, lambda name: True, 'SDL2')
        if not (staged / anvil.SDL_MANIFEST).is_file() or not (staged / 'lib/libSDL2.a').is_file():
            raise ToolInstallError('SDL2: the archive is not Retro-Anvil\'s prebuilt SDL2.')
        complete = lambda folder: (folder / anvil.SDL_MANIFEST).is_file() and (folder / 'lib/libSDL2.a').is_file()
        anvil.place_folder(staged, target, complete)            # a complete copy another process put there is kept
    return target


def linux_install_command(packages, family: str | None = None) -> list[str]:
    """The command (without sudo) that installs `packages` on this distribution family."""
    if (family or linux_family()) == 'fedora':
        return ['dnf', 'install', '-y', '--setopt=install_weak_deps=False', *packages]
    return ['apt-get', 'install', '-y', '--no-install-recommends', *packages]


def linux_immutable() -> bool:
    """An image-based system (Fedora Atomic, Bazzite): the packages go in a toolbox, not on the system."""
    return Path('/run/ostree-booted').exists()


def in_container() -> bool:
    """A container (Distrobox, Toolbox, Docker, Podman): it usually has no pkexec and no polkit agent."""
    return any(Path(path).exists() for path in ('/run/.containerenv', '/.dockerenv')) or bool(os.environ.get('container'))


def install_linux_packages(packages, progress) -> None:
    """apt (or dnf) through pkexec (the desktop asks for the password); with apt the
    progress comes from its status lines. Without pkexec (a container has none) the error names the command to run in a
    terminal with sudo; after an install that reported success the check must agree, or the error names what is missing."""
    family = linux_family()
    manual = 'sudo ' + ' '.join(linux_install_command(packages, family))
    if family == 'fedora' and linux_immutable():
        raise ToolInstallError('This system is image-based (rpm-ostree): its packages cannot be added here. '
                               'Open a toolbox or distrobox container and run: ' + manual)
    if not shutil.which('pkexec'):
        raise ToolInstallError(('This is a container, which has no pkexec. ' if in_container() else 'pkexec is not installed. ')
                               + 'Run this command in a terminal (inside the container, with sudo), then convert again: ' + manual)
    if family == 'fedora':
        try:
            process = subprocess.run(['pkexec', *linux_install_command(packages, family)],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3600)
        except (OSError, subprocess.SubprocessError) as error:
            raise ToolInstallError(str(error)) from error
        if process.returncode != 0:
            raise ToolInstallError('The packages could not be installed (dnf stopped or the password was refused). '
                                   'To do it yourself, run: ' + manual)
        progress('Install', 1000, 1000)
        _require_installed(manual)
        return
    command = ['pkexec', *linux_install_command(packages)[:1], '-o', 'APT::Status-Fd=1',
               *linux_install_command(packages)[1:]]
    try:
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace',
                                   env={**os.environ, 'DEBIAN_FRONTEND': 'noninteractive'})
    except OSError as error:
        raise ToolInstallError(str(error)) from error
    for line in process.stdout:
        parts = line.strip().split(':', 3)
        if len(parts) >= 3 and parts[0] in ('dlstatus', 'pmstatus'):
            try:
                percent = float(parts[2])
            except ValueError:
                continue
            label = 'Download' if parts[0] == 'dlstatus' else 'Install'
            progress(label, int(percent * 10), 1000)
    if process.wait() != 0:
        raise ToolInstallError('The packages could not be installed (apt-get stopped or the password was refused). '
                               'To do it yourself, run: ' + manual)
    _require_installed(manual)


def _require_installed(manual: str) -> None:
    """After an install that reported success the check must agree, or the user is told which package is still missing
    (a name this release does not provide) instead of being asked the same question again."""
    still = _linux_missing_packages()
    if still:
        raise ToolInstallError('The install finished, but these packages are still missing: ' + ' '.join(still)
                               + '. This release may name them differently; try: ' + manual)


def unready_dependencies() -> list[str]:
    """What core.dependencies_ready() finds missing, file by file: the engine header, the Z80 translator, the static SDL2
    library or its marker. Empty when all is there. Read right after the shared pieces were built, so that a check that
    still fails says which file is missing instead of asking to prepare them again."""
    from .core import ROOT, build_executable, sdl_install, sdl_install_current, sdl_library, suffix, SDL_INSTALL_MARKER
    dep = ROOT / '.deps'
    missing = []
    header = dep / 'smsggrecomp/external/z80-recomp-core/include/sms_runtime.h'
    if not header.exists():
        missing.append(str(header))
    translator = build_executable(dep / ('recompiler-build' + suffix()), 'SmsRecomp')
    if not translator.exists():
        missing.append(str(translator))
    if not sdl_install_current():
        prefix = sdl_install()
        library = prefix / sdl_library()
        missing.append(str(library if not library.exists() else prefix / SDL_INSTALL_MARKER))
    return missing
