from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
from contextlib import contextmanager
import sys
import csv
import unicodedata
import zlib
import threading
import time
from functools import wraps
from threading import Event, Lock, RLock, Thread
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable
from .library import (GameMemory, entry_lock, library_root, read_observations, write_manifest,
                      write_code_patterns)
from .report_schema import write_report
from .conversion_common import (check_run_budget, convert_single, export_identity_marker, pinned_checkout, prepare_game_icon,
                                probe_environment, replace_counted, resolve_scan_level, spawn)
from .paths import ROOT, ASSETS, games_directory, games_root, data_directory
from . import __version__, core_budget, hostkit, sega_dumps, timings
from .i18n import log_text
from .languages import GAME_LANGUAGES
from .publishing import publish_executable
from .systems import MASTER_SYSTEM, archive_rom, find_profile, profile_for_path
from .z80_chain import CODEMASTERS_MAPPER, banked_emitter, banked_runtime, generator_main
from .platforms import (build_executable, cmake_target_args, build_jobs, target_id, claim_cache, sdl_install, sdl_library,
                        sdl_install_current, sdl_install_key, sdl_compiler_flags, SDL_INSTALL_MARKER)
from .toolchain import active as active_toolchain, suffix, describe as toolchain_description

ENGINE_REV = "224d5bb2c150a2c295033d35dec629ef9ee42940"
SDL_REV = "5d249570393f7a37e037abf22cd6012a4cc56a71"
# The pinned SDL is compiled at the player's computer: a first build with all the CPUs takes minutes, one with a single job of a
# crowded batch much longer. The limit only stops a build that hangs.
SDL_STEP_TIMEOUT = 3600
_SHARED_SETUP_LOCK = RLock()
_SHARED_SETUP_DEPTH = 0


def serialized_setup(function):
    """Protect shared setup across threads and independent converter processes.

    Setup functions can call one another. The RLock and depth counter keep
    those calls reentrant without trying to acquire the same file range twice.
    ROM analysis, game compilation and validation run outside this short gate.
    """
    @wraps(function)
    def wrapper(*args, **kwargs):
        global _SHARED_SETUP_DEPTH
        with _SHARED_SETUP_LOCK:
            if _SHARED_SETUP_DEPTH:
                return function(*args, **kwargs)
            # A setup step (the SDL build) may run past its limit while it is still writing (run_process), so its waiters wait as long.
            with entry_lock(ROOT / '.deps/shared-setup', timeout=SDL_STEP_TIMEOUT * PROGRESS_LIMIT_FACTOR):
                _SHARED_SETUP_DEPTH += 1
                try:
                    return function(*args, **kwargs)
                finally:
                    _SHARED_SETUP_DEPTH -= 1
    return wrapper


class ConversionError(RuntimeError):
    pass


class StopRequested(ConversionError):
    """The player pressed Stop: the running step was killed on purpose."""


# Stop, from the window: every build or validation process of the batch is
# registered while it runs, so it can be killed at once rather than finishing
# a conversion that may last minutes. Nothing is published before the end of a
# conversion, so an earlier export is never left half replaced.
_STOP = Event()
_PROCESSES: set[subprocess.Popen] = set()
_PROCESSES_LOCK = Lock()


def reset_stop() -> None:
    _STOP.clear()


def stop_requested() -> bool:
    return _STOP.is_set()


def stop_processes() -> int:
    """Kill the registered processes; later run_process calls raise at once."""
    _STOP.set()
    with _PROCESSES_LOCK:
        running = list(_PROCESSES)
    for process in running:
        try:
            process.kill()
        except OSError:
            pass
    return len(running)


# A step that is still writing (a compiler prints a line per finished file) is not stopped at its time limit: it goes on while
# its last line is younger than the limit, up to this many times the limit. A slow computer then finishes a long build that a
# fixed limit would have cut (a player's small PC needed more than 30 minutes for Kirby's Adventure); a step that hangs writes
# nothing and is stopped at the limit as before.
PROGRESS_LIMIT_FACTOR = 4


# Work of the window's own that is no batch's conversion (a cover applied to an export, the ScummVM pack built from Options): its
# processes are left alone by the Pause and by Stop (the second review's R3). Marked on the thread that does it.
_OUTSIDE = threading.local()


@contextmanager
def outside_conversions():
    """Around work of the window's own: the processes it starts are plain ones (conversion_run), never held nor stopped."""
    before = getattr(_OUTSIDE, 'on', False)
    _OUTSIDE.on = True
    try:
        yield
    finally:
        _OUTSIDE.on = before


def _window_own() -> bool:
    """What this thread starts is the window's own, never a conversion's: the window's thread itself (the third review's B1: a
    disc identified there while a batch converts must never be frozen under it), or a thread marked by outside_conversions."""
    return threading.current_thread() is threading.main_thread() or getattr(_OUTSIDE, 'on', False)


def _in_conversions() -> bool:
    """A batch's conversion may own what this thread starts: a conversion is counted and the thread is not the window's own."""
    from . import core_budget
    return core_budget.counted() and not _window_own()


def _read_as_utf8(kwargs: dict) -> None:
    """A program's text is UTF-8 unless its caller names another encoding, never the code page of Windows: a character that page does
    not hold (the dash of the Mega Drive reference's first line, on a Chinese, Japanese or Korean Windows) stops the reader's thread,
    and the whole output comes back as None (issue 35)."""
    if (kwargs.get('text') or kwargs.get('universal_newlines') or kwargs.get('errors')) and not kwargs.get('encoding'):
        kwargs.update(encoding='utf-8', errors=kwargs.get('errors') or 'replace')


def conversion_run(*args, **kwargs):
    """subprocess.run for a converter's helper (the Z80 chain's and the MSX's runs, the Game Boy's state checks, the ScummVM
    build, UPX): through run_process within a batch's conversions, so the window's Pause suspends it, its limit skips the pause
    and Stop kills it; a plain subprocess.run otherwise (R3). One place for what five modules did (their `_run_registered`)."""
    if _in_conversions():
        return run_process(*args, **kwargs)
    kwargs.pop('progress', None)
    _read_as_utf8(kwargs)
    return subprocess.run(*args, **kwargs)       # no batch converting, or the window's own thread: a plain run


def core_process(process: subprocess.Popen, add: bool = True) -> None:
    """A helper process a converter keeps open (a pipe worker: the disc encoder, the CHD reader). Within a batch's conversions it
    is registered as a step's is, so the window's Pause suspends it and Stop kills it (U13), from a pool's thread too (R2);
    outside them, and always on the window's thread or its marked workers (identifying a file, a cover, the ScummVM pack), it
    is not. `add` False: it is closed."""
    if add and not _in_conversions():
        return
    with _PROCESSES_LOCK:
        if add:
            _PROCESSES.add(process)
        else:
            _PROCESSES.discard(process)


def _work_clock() -> float:
    """time.monotonic without the time the window's Pause held the conversions (core_budget.paused_seconds): a step's limit
    counts only the time it could run, so a step suspended for twenty minutes goes on at the resume (U13, the lead's B)."""
    from .core_budget import paused_seconds
    return time.monotonic() - paused_seconds()


def _drain(descriptor: int, chunks: list, seen: list) -> None:
    """Read a pipe to its end, noting when the last bytes came, then close it.

    The descriptor is the reader's own duplicate: when the step is killed while a grandchild (the compiler under a killed build
    tool) still holds the pipe, Popen closes its end and its number may be given to another file, but this one stays ours."""
    try:
        while True:
            try:
                data = os.read(descriptor, 65536)
            except OSError:
                break
            if not data:
                break
            chunks.append(data)
            seen[0] = _work_clock()
    finally:
        os.close(descriptor)


def _run_with_progress(args, timeout, kwargs, owned=True, stoppable=True) -> subprocess.CompletedProcess:
    """run_process for piped output in bytes or with a named encoding, when a limit is set (see PROGRESS_LIMIT_FACTOR)."""
    encoding, errors = kwargs.pop('encoding', None), kwargs.pop('errors', None) or 'strict'
    text = encoding is not None
    kwargs.pop('text', None)
    kwargs.pop('universal_newlines', None)
    with subprocess.Popen(args, **kwargs) as process:
        if owned:
            with _PROCESSES_LOCK:
                _PROCESSES.add(process)
        try:
            started = _work_clock()
            seen = [started]
            pipes = [(stream, []) for stream in (process.stdout, process.stderr) if stream is not None]
            readers = [Thread(target=_drain, args=(os.dup(stream.fileno()), chunks, seen), daemon=True)
                       for stream, chunks in pipes]
            for reader in readers:
                reader.start()
            ceiling = started + timeout * PROGRESS_LIMIT_FACTOR
            with core_budget.parked():     # a step's wait: while paused its process is suspended, the conversion is held
                while True:
                    now = _work_clock()
                    if now >= started + timeout:
                        if now - seen[0] >= timeout or now >= ceiling:
                            break
                        wait = min(seen[0] + timeout, ceiling) - now
                    else:
                        wait = started + timeout - now
                    try:
                        process.wait(timeout=max(0.01, min(wait, 1.0)))
                        break
                    except subprocess.TimeoutExpired:
                        continue
            expired = process.poll() is None
            if expired:
                process.kill()
                process.wait()
            elapsed = _work_clock() - started
            killed = expired or (stoppable and _STOP.is_set())
            for reader in readers:
                # After a kill, a grandchild may keep the pipe open: the output it still writes is not waited for long. (On
                # Windows, closing the pipe at the end of `with` still waits for that grandchild, as communicate() did.)
                reader.join(timeout=5 if killed else None)
        finally:
            with _PROCESSES_LOCK:
                _PROCESSES.discard(process)
    outputs = []
    for _stream, chunks in pipes:
        data = b''.join(chunks)
        outputs.append(data.decode(encoding, errors).replace('\r\n', '\n').replace('\r', '\n') if text else data)
    out = outputs[0] if process.stdout is not None else None
    err = outputs[-1] if process.stderr is not None else None
    if expired:
        if stoppable and _STOP.is_set():
            raise StopRequested('Arrêt demandé.')
        # The limit it was stopped at: the step's own, or the time it was let run because it was still writing.
        raise subprocess.TimeoutExpired(args, timeout if elapsed < timeout + 1 else round(elapsed), output=out, stderr=err)
    if stoppable and _STOP.is_set():
        raise StopRequested('Arrêt demandé.')
    return subprocess.CompletedProcess(args, process.returncode, out, err)


def run_process(args, *, timeout=None, capture_output=False, input=None, progress=False, **kwargs) -> subprocess.CompletedProcess:
    """subprocess.run for the conversion path, interruptible by Stop.

    With `progress` (the build and generation steps of `run`), a step still writing goes past its limit (see above). Replays and
    probes keep their fixed limit: a game that loops printing warnings must not run four times longer.

    On a thread of the window's own work (outside_conversions: a cover, the ScummVM pack and its SDL step, the scan's first
    detection build) no Pause gate holds it, it is never registered and never refused by Stop (the third review's S1), and a
    build step still writing keeps its extension (the fourth review's N3). On the window's thread itself it is never
    registered either (B1): the Pause can never freeze what the window waits for."""
    outside = getattr(_OUTSIDE, 'on', False)
    if not outside:
        if _STOP.is_set():
            raise StopRequested('Arrêt demandé.')
        from .core_budget import wait_resumed
        wait_resumed()      # the window's Pause: no new step starts until the resume (never on the window's thread)
    owned = not _window_own()
    if capture_output:
        kwargs['stdout'] = kwargs['stderr'] = subprocess.PIPE
    piped = subprocess.PIPE in (kwargs.get('stdout'), kwargs.get('stderr'))
    plain = not (kwargs.get('text') or kwargs.get('universal_newlines') or kwargs.get('errors')) or kwargs.get('encoding')
    _read_as_utf8(kwargs)
    if progress and timeout is not None and input is None and piped and plain and kwargs.get('stdin') != subprocess.PIPE:
        return _run_with_progress(args, timeout, kwargs, owned, stoppable=not outside)
    if outside:
        return subprocess.run(args, timeout=timeout, input=input, **kwargs)
    if input is not None:
        kwargs['stdin'] = subprocess.PIPE      # as subprocess.run: the input reaches the program
    with subprocess.Popen(args, **kwargs) as process:
        if owned:
            with _PROCESSES_LOCK:
                _PROCESSES.add(process)
        try:
            deadline = None if timeout is None else _work_clock() + timeout
            wait = timeout                  # the first wait is the step's own limit, as subprocess.run's
            while True:
                try:
                    with core_budget.parked():    # a step's wait: while paused its process is suspended, the conversion is held
                        out, err = process.communicate(input, timeout=wait)
                    break
                except subprocess.TimeoutExpired:
                    input = None            # sent already; asking again loses no output
                    if _work_clock() < deadline:
                        wait = max(0.01, deadline - _work_clock())
                        continue            # paused meanwhile: the step has the rest of its time back
                    process.kill()
                    process.communicate()
                    raise subprocess.TimeoutExpired(args, timeout)      # the step's own limit, not the last slice waited
        finally:
            with _PROCESSES_LOCK:
                _PROCESSES.discard(process)
    if _STOP.is_set():
        raise StopRequested('Arrêt demandé.')
    return subprocess.CompletedProcess(args, process.returncode, out, err)


def module_fingerprint(name: str) -> str:
    """Hash compiler inputs even when PyInstaller stores code without .py files."""
    from types import CodeType
    from .compilation_inputs import code_fingerprint
    module = sys.modules[name]
    path = getattr(module, '__file__', None)
    if path and Path(path).is_file() and Path(path).suffix == '.py':
        code = compile(Path(path).read_bytes(), '', 'exec', dont_inherit=True, optimize=0)
    else:
        loader = getattr(module, '__loader__', None)
        code = loader.get_code(name) if loader and hasattr(loader, 'get_code') else None
    if not isinstance(code, CodeType):
        raise ConversionError(f'Cannot verify the bundled compiler module: {name}.')
    # PyInstaller extraction folders vary on each launch. Neither they nor a
    # developer's source path or the loader's constant interning may invalidate
    # otherwise identical caches and runtime state identities.
    return code_fingerprint(code)


@dataclass(frozen=True)
class Rom:
    path: Path
    data: bytes
    crc32: int
    sha256: str
    copier_header: bool
    header_offset: int | None
    region: int | None
    system_id: str = "sms"

    def metadata(self) -> dict:
        return {"name": self.path.name, "bytes": len(self.data),
                "crc32": f"{self.crc32:08X}", "sha256": self.sha256,
                "copier_header_removed": self.copier_header,
                "header_offset": self.header_offset, "region": self.region,
                "system_id": self.system_id}


def _read_rom(path: Path, system_id: str) -> Rom:
    path = path.resolve()
    suffix = ".gg" if system_id == "gg" else ".sms"
    if path.suffix.lower() not in ('.sms', '.sc', '.gg', '.zip', '.bin', '.rom'):
        raise ConversionError(f"Choisis une ROM au format {suffix}.")
    if path.suffix.lower() == '.zip':
        archived_suffix, data = archive_rom(path)
        if archived_suffix not in ('.sms', '.sc', '.gg', '.bin', '.rom'):
            raise ConversionError(f"Ce ZIP ne contient pas de ROM {suffix}.")
        source_suffix = archived_suffix
    else:
        data = path.read_bytes()
        source_suffix = path.suffix.lower()
    if source_suffix == '.sc':
        source_suffix = '.sms'                      # a Sega Card dump: a Master System name
    copier = len(data) % 16384 == 512
    if copier:
        data = data[512:]
    if len(data) < 8192 or len(data) > 4 * 1024 * 1024 or len(data) % 8192:
        raise ConversionError("Taille de ROM non prise en charge (8 Ko à 4 Mo, multiple de 8 Ko).")
    header = next((offset for offset in (0x7FF0, 0x3FF0, 0x1FF0)
                   if data[offset:offset + 8] == b"TMR SEGA"), None)
    region = data[header + 15] >> 4 if header is not None else None
    sha256 = hashlib.sha256(data).hexdigest()
    # A reviewed dump whose header names the other console (sega_dumps): the review wins over the nibble; the report keeps the nibble.
    reviewed = sega_dumps.console_of(sha256)
    if reviewed is not None:
        if reviewed != system_id:
            raise ConversionError("Cette ROM est identifiée comme Game Gear ; cette version cible la Master System." if reviewed == "gg"
                                  else "Ce dump est un jeu Master System (entrée révisée), pas Game Gear.")
        return Rom(path, data, zlib.crc32(data), sha256, copier, header, region, system_id)
    if system_id == "sms" and region in (5, 6, 7):
        raise ConversionError("Cette ROM est identifiée comme Game Gear ; cette version cible la Master System.")
    if system_id == "gg" and region in (3, 4):
        raise ConversionError("L'en-tête indique une ROM Master System, pas Game Gear.")
    if (source_suffix in ('.sms', '.gg') and source_suffix != suffix
            and region not in ((5, 6, 7) if system_id == 'gg' else (3, 4))):
        raise ConversionError(f"Choisis une ROM au format {suffix} : aucun en-tête ne confirme la console.")
    return Rom(path, data, zlib.crc32(data), sha256, copier, header, region, system_id)


def read_rom(path: Path) -> Rom:
    return _read_rom(path, "sms")


def read_game_gear_rom(path: Path) -> Rom:
    return _read_rom(path, "gg")


def video_standard(rom: Rom) -> str:
    """Compatibility wrapper for the Master System console profile."""
    return MASTER_SYSTEM.default_video_mode(rom.path)


def set_video_standard(config: str, standard: str) -> str:
    """Set one profile's [video] timing while preserving its other sections."""
    if standard not in MASTER_SYSTEM.video_modes:
        raise ConversionError("Le profil vidéo doit préciser ntsc ou pal.")
    import tomllib
    parsed = tomllib.loads(config)
    if "video" in parsed and not isinstance(parsed["video"], dict):
        raise ConversionError("Section [video] invalide dans le profil.")
    lines = config.splitlines(keepends=True)
    section_start = section_end = None
    for index, line in enumerate(lines):
        if re.match(r"^\s*\[video\]\s*(?:#.*)?$", line.strip()):
            section_start = index
            continue
        if section_start is not None and section_end is None and re.match(r"^\s*\[", line):
            section_end = index
            break
    if section_start is None:
        if "video" in parsed:
            raise ConversionError("Le profil vidéo doit utiliser la section [video].")
        result = config.rstrip("\r\n") + f'\n\n[video]\nstandard = "{standard}"\n'
    else:
        end = section_end if section_end is not None else len(lines)
        matches = [i for i in range(section_start + 1, end)
                   if re.match(r"^\s*standard\s*=", lines[i])]
        if len(matches) > 1:
            raise ConversionError("Le profil vidéo contient plusieurs valeurs standard.")
        if matches:
            lines[matches[0]] = f'standard = "{standard}"\n'
        else:
            lines.insert(section_start + 1, f'standard = "{standard}"\n')
        result = "".join(lines)
    if tomllib.loads(result).get("video", {}).get("standard") != standard:
        raise ConversionError("Impossible d'enregistrer le profil vidéo.")
    return result


def slug(title: str) -> str:
    value = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    value = re.sub(r"[^A-Za-z0-9]+", "_", value).strip("_")[:60]
    if not value or value[0].isdigit():
        value = "Game_" + value
    if value.upper() in {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}:
        value = "Game_" + value
    return value


def executable_name(title: str, *, suffix: str = '') -> str:
    """Keep the readable title, removing only Windows filename restrictions."""
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', title).strip().rstrip(' .')
    if not value:
        value = 'Game'
    if value.split('.')[0].upper() in {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}:
        value = '_' + value
    # Reserve the collision suffix *before* truncating. Otherwise long titles
    # produce the same filename for (2), (3), ... and name reservation never ends.
    value = value[:max(1, 150 - len(suffix))]
    if os.name == 'nt':
        value = value.encode('utf-16-le')[:max(2, 300 - len(suffix.encode('utf-16-le')))].decode('utf-16-le', errors='ignore')
    else:
        value = value.encode('utf-8')[:max(1, 240 - len(suffix.encode('utf-8')))].decode('utf-8', errors='ignore')
    return (value.rstrip(' .') or 'Game') + suffix + ('.exe' if os.name == 'nt' else '')


def git_environment() -> dict:
    """The environment of a git step: it never waits for a password nobody can type, and a download that stalls for a minute fails.
    The player's own settings win."""
    return {'GIT_TERMINAL_PROMPT': '0', 'GCM_INTERACTIVE': 'never', 'GIT_HTTP_LOW_SPEED_LIMIT': '1000', 'GIT_HTTP_LOW_SPEED_TIME': '60',
            **os.environ}


def run(args: list[str | Path], *, cwd: Path = ROOT, log: Path | None = None,
        emit: Callable[[str], None] = print, timeout: int = 600) -> str:
    command = [str(arg) for arg in args]
    from .toolchain import reset_incompatible_cache
    reset_incompatible_cache(command, cwd)
    extra = {'env': git_environment()} if Path(command[0]).stem.lower() == 'git' else {}
    result = run_process(command, cwd=cwd, stdout=subprocess.PIPE, progress=True,
        stderr=subprocess.STDOUT, encoding="utf-8", errors="replace", timeout=timeout,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0, **extra)
    if log:
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("a", encoding="utf-8") as out:
            out.write("\n> " + subprocess.list2cmdline(command) + "\n" + result.stdout)
    if result.returncode:
        raise ConversionError(f"Commande interrompue ({result.returncode}).\n{result.stdout[-6500:]}")
    return result.stdout


def toolchain() -> tuple[Path, str]:
    if os.name != "nt":
        try:
            target_id()
        except RuntimeError as exc:
            raise ConversionError(str(exc)) from exc
        required = ('cmake', 'ninja', 'cc', 'c++', 'git', 'pkg-config')
        missing = [name for name in required if not shutil.which(name)]
        if missing:
            raise ConversionError('Missing Linux build tools: ' + ', '.join(missing))
        return Path(shutil.which('cmake')), 'Ninja'
    from . import toolchain as selection
    try:
        chosen = selection.select()
    except selection.ToolchainError as exc:
        raise ConversionError(str(exc)) from exc
    return chosen.cmake, chosen.generator


def dependencies_ready() -> bool:
    """Whether the shared pieces every conversion needs are already built:
    the pinned engine sources, the Z80 → C translator and the static SDL2."""
    try:
        dep = ROOT / ".deps"
        return ((dep / "smsggrecomp/external/z80-recomp-core/include/sms_runtime.h").exists()
                and build_executable(dep / ('recompiler-build' + suffix()), 'SmsRecomp').exists()
                and sdl_install_current())
    except Exception:
        return False


def ensure_sdl(cmake, generator, sdl: Path, prefix: Path, log: Path, emit: Callable[[str], None] = print) -> None:
    """Build and install the static SDL2 of the current settings (platforms.sdl_install_key) unless it is installed.

    The install and the build folder are named after the settings, so nothing of another configuration is overwritten or
    deleted. A build that stops (a timeout, Stop, a crash) leaves its build folder, and the next one goes on from it; the
    install has no marker until its last step, so an unfinished install is never taken as current."""
    if sdl_install_current(prefix):
        return
    others = [path for path in sdl.glob("install*") if path.is_dir() and path != prefix]     # INSTALL.txt is not one
    emit("Compilation de SDL2 statique (nouveaux réglages)…" if others
         else "Compilation de SDL2 statique (première utilisation)…")
    sdl_build = sdl / prefix.name.replace("install", "build", 1)        # platforms.sdl_build_folder()
    steps = ([cmake, "-S", sdl, "-B", sdl_build, "-G", generator, *cmake_target_args(),
              "-DSDL_SHARED=OFF", "-DSDL_STATIC=ON", "-DSDL_TEST=OFF", "-DSDL_TESTS=OFF",
              *(["-DSDL_FORCE_STATIC_VCRT=ON"] if active_toolchain() == "msvc" else []),
              *sdl_compiler_flags(sdl), f"-DCMAKE_INSTALL_PREFIX={prefix.as_posix()}"],
             [cmake, "--build", sdl_build, "--config", "Release", "--parallel", build_jobs()],
             [cmake, "--install", sdl_build, "--config", "Release"])
    for step in steps:
        run(step, log=log, timeout=SDL_STEP_TIMEOUT)
    (prefix / SDL_INSTALL_MARKER).write_text(sdl_install_key() + "\n", encoding="utf-8")


def follow_pin(checkout: Path, url: str, revision: str, log: Path, emit: Callable[[str], None] = print) -> None:
    """Make `checkout` a clean git checkout of `revision` of `url` (the engine sources and SDL of dependencies()).

    A missing or empty folder is cloned. A clean checkout of another revision, such as the .deps of a release made
    before the pin moved, fetches the pinned revision and checks it out: the SDL install is keyed by its revision
    (platforms.sdl_install_key) and the Z80 → C translator by its patched sources, so both rebuild by themselves.
    Nothing is used or written when the folder is not a git checkout, when tracked files carry edits, or when the
    revision cannot be fetched (offline): the conversion stops with the reason."""
    name = checkout.name

    def git(*arguments, **options):
        return run(["git", "-C", checkout, *arguments], **options)

    def clone():
        emit(f"Téléchargement de {name}…")
        run(["git", "clone", url, checkout], log=log)
        git("checkout", "--detach", revision, log=log)

    present = (checkout / ".git").exists()
    if not present and checkout.exists() and not (checkout.is_dir() and not any(checkout.iterdir())):
        raise ConversionError(f"Le dossier {checkout} n’est pas un dépôt git : il n’est ni utilisé ni remplacé. "
                              "Supprime-le pour qu’il soit téléchargé à nouveau.")
    pinned_checkout(checkout, revision, git, present=present, clone=clone, upstream=name, remote=url, options=dict(log=log), emit=emit,
                    dirty=lambda: ConversionError(f"Le dossier {checkout} contient des modifications locales : il n’est "
                                                  "ni utilisé ni remplacé. Annule-les, ou supprime le dossier pour "
                                                  "qu’il soit téléchargé à nouveau."))


@serialized_setup
def dependencies(emit: Callable[[str], None] = print, machine=None) -> tuple[Path, Path, Path, str]:
    """The pinned engine, the Z80 -> C translator of one machine of the banked chain (`z80_chain.Z80Machine`; the Sega mapper
    unless another is given: each machine builds its own, in its own folders) and the static SDL2."""
    machine = machine or MASTER_SYSTEM.z80_machine
    cmake, generator = toolchain()
    dep = ROOT / ".deps"
    dep.mkdir(exist_ok=True)
    claim_cache(dep)
    log = dep / "setup.log"
    engine = dep / "smsggrecomp"
    sdl = dep / "SDL"
    for path, url, revision in ((engine, "https://github.com/mstan/smsggrecomp.git", ENGINE_REV),
                                (sdl, "https://github.com/libsdl-org/SDL.git", SDL_REV)):
        follow_pin(path, url, revision, log, emit)
    if not (engine / "external/z80-recomp-core/include/sms_runtime.h").exists():
        run(["git", "-C", engine, "submodule", "update", "--init", "--recursive"], log=log)
    # The runner mirrors oversized Sega bank register values onto physical ROM.
    # Upstream discovery rejected those same values, producing empty routines in
    # Alex Kidd (which writes 0x82..0x87 to an eight-bank cartridge).
    source = dep / machine.generator_source
    parser_source = (engine / "recompiler/src/rom_parser.c").read_text(encoding="utf-8")
    parser_source = replace_once(parser_source,
        "size_t off = (size_t)bank * SMS_BANK_SIZE + slot_off;",
        "size_t off = ((size_t)bank * SMS_BANK_SIZE + slot_off) % rom->size;")
    generator_source = patched_generator_source((engine / "recompiler/src/code_generator.c").read_text(encoding="utf-8"), machine)
    main_source = (engine / "recompiler/src/main_sms.c").read_text(encoding="utf-8")
    main_source = replace_once(main_source, '    bool flat_step = false;', '''    bool flat_step = false;
    bool banked_step = false;''')
    main_source = replace_once(main_source, '        else if (strcmp(argv[i],"--flat-step")==0) flat_step = true;', '''        else if (strcmp(argv[i],"--flat-step")==0) flat_step = true;
        else if (strcmp(argv[i],"--banked-step")==0) banked_step = true;''')
    main_source = replace_once(main_source, '    if (flat_step) {', '''    if (banked_step) {
        extern void cg_emit_banked_step(const SmsRom *, const GameConfig *, const char *);
        char dir[260]; dirname_of(game_toml, dir, sizeof(dir));
        char gendir[300]; snprintf(gendir, sizeof(gendir), "%sgenerated", dir);
        cg_emit_banked_step(&rom, &cfg, gendir);
        rom_free(&rom); return 0;
    }
    if (flat_step) {''')
    # A machine keyed by a region map has its own front end; the Sega mapper's entry point is unchanged.
    main_source = generator_main(machine, main_source)
    expected = hashlib.sha256((parser_source + generator_source + main_source).encode()).hexdigest()
    marker = source / "smsrecomp-patch.sha256"
    patch_changed = not marker.exists() or marker.read_text() != expected
    if patch_changed:
        shutil.copytree(engine / "recompiler", source, dirs_exist_ok=True, ignore=shutil.ignore_patterns("build"))
        (source / "src/rom_parser.c").write_text(parser_source, encoding="utf-8")
        (source / "src/code_generator.c").write_text(generator_source, encoding="utf-8")
        (source / "src/main_sms.c").write_text(main_source, encoding="utf-8")
        marker.write_text(expected)
    recomp_build = dep / (machine.generator_build + suffix())
    recomp = build_executable(recomp_build, 'SmsRecomp')
    compiled_marker = recomp_build / "compiled.sha256"
    if patch_changed or not recomp.exists() or not compiled_marker.exists() or compiled_marker.read_text() != expected:
        emit("Compilation du traducteur Z80 → C…")
        run([cmake, "-S", source, "-B", recomp_build, "-G", generator, *cmake_target_args()], log=log)
        run([cmake, "--build", recomp_build, "--config", "Release", "--parallel", build_jobs()], log=log)
        compiled_marker.write_text(expected)
    prefix = sdl_install()
    ensure_sdl(cmake, generator, sdl, prefix, log, emit)
    return engine, prefix, cmake, generator


def replace_once(source: str, old: str, new: str) -> str:
    return replace_counted(source, old, new, error=lambda old: ConversionError(
        f"L'interface du moteur a changé ; adaptation nécessaire : {old[:90]!r}"))


def patched_generator_source(generator_source: str, machine=None) -> str:
    """The pinned Z80 generator with our patches applied (the text the unit test checks), for one machine of the banked Z80
    chain (`z80_chain.Z80Machine`; the Sega mapper of the Master System and the Game Gear unless another is given)."""
    generator_source = replace_once(generator_source,
        '    fprintf(o,"        do {\\n");',
        '''    /* A repeating block instruction has no pre-tick of its own (its iterations tick after their effect): without a sync before
     * the first iteration the interrupt asserted at the start of the instruction was sampled one iteration late (Sonic Spinball:
     * accepted after the second iteration of an LDIR, the reference accepts it after the first). sms_tick(0) is the sync every
     * other instruction has at its start, with no cycles of its own. */
    fprintf(o,"        sms_tick(0);\\n");
    fprintf(o,"        int sms_block_first = 1;\\n        uint16_t sms_block_pc = g_dbg_pc;\\n        do {\\n");
    fprintf(o,"            if (!sms_block_first) s->r = (uint8_t)((s->r & 0x80) | ((s->r + 2) & 0x7f));\\n");
    fprintf(o,"            sms_block_first = 0;\\n");''')
    # A repeating block instruction that goes on (BC or B not exhausted, no CPIR/CPDR match) leaves the flags of the NMOS repeat
    # cycle: X and Y from the high byte of the instruction's address (the PC is wound back to it) and, for INIR/INDR/OTIR/OTDR, H
    # and P adjusted from B. An interrupt accepted between two iterations pushes AF with them. The banked emitter and the corrected
    # reference (retrorecomp/cpu.py) already follow this rule, checked against independent vectors; the address is read once
    # from g_dbg_pc before the loop (the runner also restores g_dbg_pc after an accepted interrupt, see prepare_functions_irq).
    generator_source = replace_once(generator_source,
        "    /* post-body tick: this iteration's effect already ran (see sms_tick_post) */\n",
        '''    fprintf(o,"            if (%s) {\\n", contc);
    fprintf(o,"                s->f = (uint8_t)((s->f & ~0x28) | ((sms_block_pc >> 8) & 0x28)); s->wz = (uint16_t)(sms_block_pc + 1);\\n");
    if (grp >= 2) fprintf(o,"                { uint8_t b = s->b; if (s->f & Z80_FLAG_C) { int neg = (s->f & Z80_FLAG_N) != 0; "
        "z80f_set(s, Z80_FLAG_H, (b & 15) == (neg ? 0 : 15)); b = (uint8_t)(b + (neg ? -1 : 1)); } "
        "if (!z80_parity8(b & 7)) s->f ^= Z80_FLAG_P; }\\n");
    fprintf(o,"            }\\n");
    /* post-body tick: this iteration's effect already ran (see sms_tick_post) */
''')
    # A RET that pops a slot the function pushed itself ("push continuation; jump; ret", "push de; ret"): the generated RET was
    # `sp += 2; return;`, which resumes the CALLER, while the Z80 continues at the popped address. Each function now keeps its entry
    # SP (the slot of its own return address). A RET with SP below it pops a local address: the continuation runs as a nested call
    # (a function entry, or the counted hybrid interpreter), whose own RET pops the real return address, then this function returns
    # with the SP its caller expects. A RET at the entry SP is the ordinary return, one above it unwinds several frames (the call
    # sites already propagate that). The nesting is bounded (256): beyond it the continuation goes to the counted hybrid interpreter
    # (sms_dispatch_miss, counted in the [exec] summary as ret_nest_overflow), never silently back to the plain return.
    generator_source = replace_once(generator_source,
        '        "#include \\"%s_funcs.h\\"\\n\\n", pfx, pfx);',
        '''        "#include \\"%s_funcs.h\\"\\n"
        "static uint16_t rr_ret_nest;\\n"
        "uint32_t rr_ret_deep;   /* continuations beyond the nesting bound, run by the counted interpreter */\\n"
        "/* The Z80 continues at a popped address p that this function pushed itself: run it as a nested call; beyond 256 levels the\\n"
        " * counted hybrid interpreter runs it (never a silent fallback to the plain return). */\\n"
        "#define RR_LOCAL(p) do { if (rr_ret_nest < 256) { rr_ret_nest++; call_by_address(p); rr_ret_nest--; } "
        "else { rr_ret_deep++; sms_dispatch_miss(p); } } while (0)\\n"
        "/* A tail jump to another function: if the callee returned with SP below this function's own return slot, it consumed\\n"
        " * a continuation this function pushed, so the Z80 continues there (the popped address) and not in the caller. */\\n"
        "#define RR_TAIL(call) do { call; if ((int16_t)(g_z80.sp - _esp) < 2) { "
        "uint16_t _p = sms_read16((uint16_t)(g_z80.sp - 2)); RR_LOCAL(_p); } return; } while (0)\\n"
        "/* After a call: the callee returned at the SP the call left, but through another address than the one this call site pushed (it\\n"
        " * rewrote its own return slot, as RST routines that read inline data do: ex (sp),hl ... ret). The slot below SP still holds the address\\n"
        " * it popped: the Z80 goes on there, not at the next instruction of this function. */\\n"
        "static int rr_ret_moved(uint16_t csp, uint16_t ret){\\n"
        "    if (g_z80.sp != csp || sms_read16((uint16_t)(csp - 2)) == ret) return 0;\\n"
        "    uint16_t q = sms_read16((uint16_t)(csp - 2)); RR_LOCAL(q); return 1;\\n"
        "}\\n"
        "#define RR_CHECK_RET(csp, ret) do { if (rr_ret_moved((csp), (ret))) return; } while (0)\\n\\n", pfx, pfx);''')
    generator_source = replace_once(generator_source,
        '        if (nm) fprintf(o,"%s(); return; }\\n", nm);\n        else    fprintf(o,"call_by_address(0x%04X); return; }\\n", T);',
        '        if (nm) fprintf(o,"RR_TAIL(%s()); }\\n", nm);\n        else    fprintf(o,"RR_TAIL(call_by_address(0x%04X)); }\\n", T);')
    generator_source = replace_once(generator_source,
        '        if (nm) fprintf(o,"        %s(); return;\\n", nm);\n        else    fprintf(o,"        call_by_address(0x%04X); return;\\n", T);',
        '        if (nm) fprintf(o,"        RR_TAIL(%s());\\n", nm);\n        else    fprintf(o,"        RR_TAIL(call_by_address(0x%04X));\\n", T);')
    generator_source = replace_once(generator_source,
        '                    fprintf(o,"        call_by_address(%s); return;\\n", idx);            /* tail jump */',
        '                    fprintf(o,"        RR_TAIL(call_by_address(%s));\\n", idx);            /* tail jump */')
    # A jump that crosses a 16 KiB slot (a function that starts in one slot and continues in another) must not become a goto: the
    # bank of the other slot may have changed since the static walk decoded it (Sonic Triple Trouble: `call $349A` pages slot 2, then
    # `jp $B811`). It goes through the bank-checking dispatch, like the calls to paged addresses since 1.6.3. Jumps inside one slot
    # stay direct, and so do jumps to the fixed first KiB ($0000-$03FF, never paged on the Sega mapper).
    generator_source = replace_once(generator_source,
        "static void emit_jump_target(FILE *o, uint16_t T, const char *condexpr, int extra){\n    if (tr_has(T)){",
        "static uint16_t rr_cf_addr;\nstatic void emit_jump_target(FILE *o, uint16_t T, const char *condexpr, int extra){\n"
        "    if (tr_has(T) && (T < 0x0400 || ((rr_cf_addr ^ T) & 0xC000) == 0)){")
    # The labels of the targets that stay direct are the only ones emitted (a label no goto uses is a compiler warning).
    generator_source = replace_once(generator_source,
        "        if ((in->cf==Z80_CF_JUMP || in->cf==Z80_CF_JUMP_COND) && in->has_target){ lt=in->target; have=true; }",
        "        if ((in->cf==Z80_CF_JUMP || in->cf==Z80_CF_JUMP_COND) && in->has_target){\n"
        "            lt=in->target; have=(lt < 0x0400 || ((tr.insns[k].addr ^ lt) & 0xC000) == 0);\n        }")
    generator_source = replace_once(generator_source,
        "static void emit_cf(FILE *o, const Z80Insn *in, uint16_t addr){\n    uint16_t next = (uint16_t)(addr + in->length);",
        "static void emit_cf(FILE *o, const Z80Insn *in, uint16_t addr){\n    uint16_t next = (uint16_t)(addr + in->length);\n    rr_cf_addr = addr;")
    generator_source = replace_once(generator_source,
        '    fprintf(o,"    sms_enter(0x%04X);\\n", fe->addr);',
        '    fprintf(o,"    sms_enter(0x%04X);\\n    uint16_t _esp = s->sp; (void)_esp;\\n", fe->addr);')
    generator_source = replace_once(generator_source,
        '            fprintf(o,"        s->sp = (uint16_t)(s->sp + 2); return;\\n");',
        '''            fprintf(o,"        { uint16_t _p = sms_read16(s->sp); s->wz = _p;\\n");
            fprintf(o,"        if ((int16_t)(s->sp - _esp) < 0) { s->sp = (uint16_t)(s->sp + 2); RR_LOCAL(_p); return; }\\n");
            fprintf(o,"        s->sp = (uint16_t)(s->sp + 2); return; }\\n");''')
    generator_source = replace_once(generator_source,
        '            fprintf(o,"        if (%s) { s->cyc += 6; s->sp = (uint16_t)(s->sp + 2); return; }\\n", cond(cc));',
        '''            fprintf(o,"        if (%s) { s->cyc += 6; uint16_t _p = sms_read16(s->sp); s->wz = _p; "
                      "if ((int16_t)(s->sp - _esp) < 0) { s->sp = (uint16_t)(s->sp + 2); RR_LOCAL(_p); return; } "
                      "s->sp = (uint16_t)(s->sp + 2); return; }\\n", cond(cc));''')
    # WZ (the Z80's internal MEMPTR) in the functions engine. The only reader is BIT n,(HL), which takes its X and Y flags from the high
    # byte of WZ (the banked engine and the corrected reference do); the generator passed H. WZ is now kept as the banked emitter keeps
    # it: banked_wz() for the memory, I/O, index and 16-bit arithmetic instructions (one store each), the target for jumps, calls and
    # returns (conditional ones as the Z80 does: a taken RET cc or JR cc, always for JP cc and CALL cc), the instruction address + 1
    # while a block instruction repeats. An accepted interrupt sets it to $0038 (see prepare_functions_irq).
    generator_source = replace_once(generator_source,
        '#include <stdlib.h>\n#include <string.h>\n',
        '#include <stdlib.h>\n#include <string.h>\n'
        'static void banked_wz(FILE *o, const Z80Insn *in);   /* defined with the banked emitter, appended below */\n'
        'static int rr_wz_taken;   /* the jump being emitted sets WZ only when taken (JR cc, DJNZ) */\n'
        'static void rr_block_wz(FILE *o, uint8_t op) { Z80Insn t; memset(&t, 0, sizeof t); t.prefix = Z80_PFX_ED; t.opcode = op; banked_wz(o, &t); }\n')
    generator_source = replace_once(generator_source,
        '        if (z==6) fprintf(o,"        z80_bit(s, %d, sms_read8(ea), (uint8_t)(z80_hl(s) >> 8));\\n", y);',
        '        if (z==6) fprintf(o,"        z80_bit(s, %d, sms_read8(ea), (uint8_t)(s->wz >> 8));\\n", y);')
    generator_source = replace_once(generator_source,
        '        if (in->cf==Z80_CF_NONE){\n            fprintf(o,"    {\\n");\n            emit_op(o,in);',
        '        if (in->cf==Z80_CF_NONE){\n'
        '            if (!(in->prefix == Z80_PFX_ED && (in->opcode & 0xF4) == 0xB0)) banked_wz(o, in);   /* repeating block ops: per iteration */\n'
        '            fprintf(o,"    {\\n");\n            emit_op(o,in);')
    generator_source = replace_once(generator_source,
        '    emit_block_body(o, op, "            ");\n',
        '    rr_block_wz(o, op);\n    emit_block_body(o, op, "            ");\n')
    generator_source = replace_once(generator_source,
        '            } else emit_jump_target(o, in->target, NULL, 0);',
        '            } else { fprintf(o,"        s->wz = 0x%04X;\\n", in->target); emit_jump_target(o, in->target, NULL, 0); }')
    generator_source = replace_once(generator_source,
        '                emit_jump_target(o, in->target, "s->b != 0", 5);',
        '                rr_wz_taken = 1; emit_jump_target(o, in->target, "s->b != 0", 5); rr_wz_taken = 0;')
    generator_source = replace_once(generator_source,
        '                emit_jump_target(o, in->target, cond((in->opcode>>3)&3), 5);',
        '                rr_wz_taken = 1; emit_jump_target(o, in->target, cond((in->opcode>>3)&3), 5); rr_wz_taken = 0;')
    generator_source = replace_once(generator_source,
        '                emit_jump_target(o, in->target, cond((in->opcode>>3)&7), 0);',
        '                fprintf(o,"        s->wz = 0x%04X;\\n", in->target);\n'
        '                emit_jump_target(o, in->target, cond((in->opcode>>3)&7), 0);')
    generator_source = replace_once(generator_source,
        '            if (extra) fprintf(o,"s->cyc += %d; ", extra);\n            fprintf(o,"goto L_%04X; }\\n", T);',
        '            if (extra) fprintf(o,"s->cyc += %d; ", extra);\n            if (rr_wz_taken) fprintf(o,"s->wz = 0x%04X; ", T);\n            fprintf(o,"goto L_%04X; }\\n", T);')
    generator_source = replace_once(generator_source,
        '        if (extra) fprintf(o,"s->cyc += %d; ", extra);\n        if (nm) fprintf(o,"RR_TAIL(%s()); }\\n", nm);',
        '        if (extra) fprintf(o,"s->cyc += %d; ", extra);\n        if (rr_wz_taken) fprintf(o,"s->wz = 0x%04X; ", T);\n        if (nm) fprintf(o,"RR_TAIL(%s()); }\\n", nm);')
    # The call sites check that the callee came back through the address they pushed (RR_CHECK_RET above).
    generator_source = replace_once(generator_source,
        '''        fprintf(o,"        if (%s) { s->cyc += %d; uint16_t _csp = s->sp; s->sp = (uint16_t)(s->sp - 2); sms_write16(s->sp, 0x%04X); %s if ((int16_t)(s->sp - _csp) > 0) return; }\\n",
                condexpr, extra, ret, call);''',
        '''        fprintf(o,"        if (%s) { s->cyc += %d; uint16_t _csp = s->sp; s->sp = (uint16_t)(s->sp - 2); sms_write16(s->sp, 0x%04X); %s if ((int16_t)(s->sp - _csp) > 0) return; RR_CHECK_RET(_csp, 0x%04X); }\\n",
                condexpr, extra, ret, call, ret);''')
    generator_source = replace_once(generator_source,
        '''        fprintf(o,"        { uint16_t _csp = s->sp; s->sp = (uint16_t)(s->sp - 2); sms_write16(s->sp, 0x%04X); %s if ((int16_t)(s->sp - _csp) > 0) return; }\\n", ret, call);''',
        '''        fprintf(o,"        { uint16_t _csp = s->sp; s->sp = (uint16_t)(s->sp - 2); sms_write16(s->sp, 0x%04X); %s if ((int16_t)(s->sp - _csp) > 0) return; RR_CHECK_RET(_csp, 0x%04X); }\\n", ret, call, ret);''')
    generator_source = replace_once(generator_source,
        '            emit_call_target(o, in->target, next, NULL, 0);',
        '            fprintf(o,"        s->wz = 0x%04X;\\n", in->target);\n            emit_call_target(o, in->target, next, NULL, 0);')
    generator_source = replace_once(generator_source,
        '            emit_call_target(o, in->target, next, cond(cc), 7);',
        '            fprintf(o,"        s->wz = 0x%04X;\\n", in->target);\n            emit_call_target(o, in->target, next, cond(cc), 7);')
    generator_source = replace_once(generator_source,
        "static void write_dispatch(const char *path, const char *pfx, const FuncList *fl){",
        "static void write_dispatch(const char *path, const char *pfx, const FuncList *fl, const SmsRom *rom){")
    generator_source = replace_once(generator_source, "write_dispatch(path, pfx, fl);", "write_dispatch(path, pfx, fl, rom);")
    generator_source = replace_once(generator_source,
        '            fprintf(d,"    case 0x%04X: %s(); return;\\n", a, fl->items[vidx[0]].name);',
        '''            int bank = fl->items[vidx[0]].bank;
            int physical = ((bank >= 0) ? bank : (a >> 14)) % rom->num_banks;
            if (a < 0x0400)
                fprintf(d,"    case 0x%04X: %s(); return;\\n", a, fl->items[vidx[0]].name);
            else
                fprintf(d,"    case 0x%04X: if ((sms_slot_bank(addr) %% %d) == %d) { %s(); return; } break;\\n", a, rom->num_banks, physical, fl->items[vidx[0]].name);''')
    generator_source = replace_once(generator_source,
        'fprintf(d,"    case 0x%04X: switch (sms_slot_bank(0x%04X)){\\n", a, a);',
        'fprintf(d,"    case 0x%04X: switch (sms_slot_bank(0x%04X) %% %d){\\n", a, a, rom->num_banks);')
    generator_source = replace_once(generator_source, "int rb = (b >= 0) ? b : (a >> 14);",
        "int rb = ((b >= 0) ? b : (a >> 14)) % rom->num_banks;")
    # A call or jump to a paged address (>= $0400) must never become a direct C
    # call: one bank variant seen by the static walk does not prove which bank
    # is mapped when the code runs. Only the fixed first KiB may be called
    # directly; every other target goes through call_by_address, whose dispatch
    # checks the bank mapped in the slot (sms_slot_bank).
    generator_source = replace_once(generator_source,
        "static const char *name_for_target(uint16_t T){",
        """static const char *name_for_target(uint16_t T){
    /* Retro-Recomp: only the fixed first KiB may be called directly; the rest
     * dispatches on the bank mapped at run time (call_by_address). */
    if (T >= 0x0400) return NULL;""")
    # HALT (functions engine only; the banked emitter handles HALT before it reaches emit_op).
    # Two defects of the pinned generator, both met on the Master System and the Game Gear:
    # 1. The interrupt that ends a HALT pushes the address AFTER the HALT, as the interpreter does.
    #    The runner pushes its breadcrumb, which is the HALT's own address, one byte lower: a
    #    different return address stayed in the stale stack bytes (Alex Kidd in Miracle World).
    # 2. An interrupt handler may drop the interrupted context (pop the saved return and the callers
    #    above it, then RET to an ancestor): the "abort N frames" idiom that the call sites already
    #    propagate. A HALT is where the interrupt arrives in a wait loop, and it is not a call site:
    #    execution went on after it with SP above its frame, the next RET unwound the whole C stack
    #    and the run ended (Factory Panic). SP above its value at the HALT now ends the function.
    generator_source = replace_once(generator_source,
        '    if (in->is_halt){ fprintf(o,"        sms_halt();\\n"); return; }',
        '''    if (in->is_halt || ((in->prefix == Z80_PFX_DD || in->prefix == Z80_PFX_FD) && in->opcode == 0x76)){
        /* Retro-Recomp: the interrupt that ends a HALT pushes the address after it, and a handler
         * that dropped the halted frame (SP above its value here) ends this function. DD 76 and FD 76 are a HALT behind a prefix
         * that does nothing: the decoder calls only the unprefixed one a halt, and the generic path wrote through an `ea` that
         * nothing declares (a function found in data made the build fail: Shining Force II). */
        fprintf(o,"        { uint16_t _hsp = s->sp; g_dbg_pc = (uint16_t)(g_dbg_pc + %u); sms_halt(); if ((int16_t)(s->sp - _hsp) > 0) return; }\\n", (unsigned)in->length);
        return;
    }''')
    generator_source += "\n" + banked_emitter(machine or MASTER_SYSTEM.z80_machine, ASSETS)
    return generator_source


def probe(executable: Path, directory: Path, frames: int, *, strict: bool = False,
          press: list[str] | None = None, reference: bool = False) -> dict:
    executable, directory = executable.resolve(), directory.resolve()
    log = directory / "runtime.log"
    args = [str(executable), "--headless", "--frames", str(frames), "--log", str(log),
            "--vdp-trace", str(directory / "vdp.csv"), "--dump-frame", str(frames),
            "--dump-out", str(directory / "frame.png")]
    if strict:
        args.append("--strict")
    if reference:
        args.append("--interp")
    for value in press or []:
        args.extend(["--press", value])
    # Automated/reference probes stay isolated from the user's library. Their
    # verified observations are imported deliberately by convert(), not by the
    # reference interpreter or diagnostic launches.
    env = probe_environment(("SMSRECOMP_STRICT",), SMSRECOMP_LIBRARY_DIR=str(directory / "learning"),
        RETRO_RECOMP_LIBRARY_DIR=str(directory / "learning"), RETRO_RECOMP_LEARNING="1")
    started = time.perf_counter()
    result = spawn(args, cwd=directory, env=env, timeout=max(60, frames // 15), stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, phase='reference_runs' if reference else 'native_runs')
    text = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
    completed = re.search(r"stopped after (\d+) frames; dispatch misses: (\d+)", text)
    percent = re.search(r"([\d.]+)% interp / ([\d.]+)% static", text)
    output = {"requested_frames": frames, "exit_code": result.returncode,
        "wall_seconds": round(time.perf_counter() - started, 6),
        "completed_frames": int(completed[1]) if completed else None,
        "dispatch_misses": int(completed[2]) if completed else None,
        "interpreter_percent": float(percent[1]) if percent else None,
        "static_percent": float(percent[2]) if percent else None,
        "strict": strict, "scripted_input": press or [], "reference": reference}
    output["passed"] = result.returncode == 0 and output["completed_frames"] == frames
    cycles = re.search(r"\[exec\] hybrid\(interp\): (\d+) calls, (\d+) of (\d+) Z80 cyc", text)
    if cycles:
        output.update(interpreter_calls=int(cycles[1]), interpreter_cycles=int(cycles[2]), total_cycles=int(cycles[3]))
    overflow = re.search(r"\[exec\] ret_nest_overflow: (\d+)", text)
    if overflow:
        output["ret_nest_overflow"] = int(overflow[1])
    cpu = re.search(r"\[cpu\] (\{[^\n]+\})", text)
    if cpu:
        output["final_cpu"] = json.loads(cpu[1])
    banked = re.search(r"\[banked\] native_steps=(\d+) halt_steps=(\d+) fallback_steps=(\d+) banks_seen=(\d+)/(\d+)/(\d+)", text)
    if banked:
        output["banked"] = {"native_steps": int(banked[1]), "halt_steps": int(banked[2]),
            "fallback_steps": int(banked[3]), "banks_seen": [int(banked[i]) for i in (4, 5, 6)]}
        guards = re.search(r"\[banked-guards\] native_steps=(\d+)", text)
        if guards:
            output["banked"]["guarded_native_steps"] = int(guards[1])
        prefixes = re.search(r"\[banked-prefixes\] native_fragments=(\d+)", text)
        if prefixes:
            output["banked"]["native_prefix_fragments"] = int(prefixes[1])
    (directory / "result.json").write_text(json.dumps(output, indent=2), encoding="utf-8")
    return output


def convert(rom_path: Path, *, title: str | None = None, output: Path | None = None,
            profile: Path | None = None, passes: int = 3, frames: int = 1200,
            backend: str = "banked", language: str = "en",
            cover: Path | None = None, boxart_dir: Path | None = None,
            online_cover: bool = True, use_cover: bool = True, icon_tags: bool = True,
            standard_override: str | None = None,
            md_advanced_scan: bool = False,
            scan_level: str | None = None,
            publish_result: bool = True,
            emit: Callable[[str], None] = print) -> Path:
    system = profile_for_path(rom_path)
    if os.name != 'nt' and system.id not in ('sms', 'gg'):
        raise ConversionError(f'{system.name}: this Linux prototype currently qualifies Master System and Game Gear only.')
    if system.id in ('md', 'snes'):
        from .console16 import convert16
        return convert16(rom_path, system_id=system.id, title=title, output=output,
            profile=profile, passes=passes, frames=frames, backend=backend, language=language,
            cover=cover, boxart_dir=boxart_dir, online_cover=online_cover, use_cover=use_cover,
            icon_tags=icon_tags, standard_override=standard_override, md_advanced_scan=md_advanced_scan,
            scan_level=scan_level, publish_result=publish_result, emit=emit)
    if system.id == "gb":
        from .gameboy import convert_game_boy
        return convert_game_boy(rom_path, title=title, output=output, profile=profile,
            passes=passes, frames=frames, backend=backend, language=language,
            cover=cover, boxart_dir=boxart_dir, online_cover=online_cover,
            use_cover=use_cover, icon_tags=icon_tags, standard_override=standard_override,
            scan_level=scan_level, emit=emit)
    if system.id == "nes":
        from .nes import convert_nes
        return convert_nes(rom_path, title=title, output=output, profile=profile,
            passes=passes, frames=frames, backend=backend, language=language,
            cover=cover, boxart_dir=boxart_dir, online_cover=online_cover,
            use_cover=use_cover, icon_tags=icon_tags, standard_override=standard_override,
            scan_level=scan_level, emit=emit)
    from .sega8_conversion import convert_sega8
    # The Master System and the Game Gear: their converter is its own module (owned by those two machines only).
    return convert_sega8(system, rom_path, title=title, output=output, profile=profile, passes=passes, frames=frames,
                         backend=backend, language=language, cover=cover, boxart_dir=boxart_dir, online_cover=online_cover,
                         use_cover=use_cover, icon_tags=icon_tags, standard_override=standard_override,
                         md_advanced_scan=md_advanced_scan, scan_level=scan_level, publish_result=publish_result, emit=emit)
