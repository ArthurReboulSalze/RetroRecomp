"""The compiled-code cache: C objects and compiler profiles a conversion can take back from an earlier one.

A conversion deletes its game's build project once the game is published, so the next conversion of the same game (an
upgrade after a release, a Reconvert) compiled everything again. The cache keeps what the compiler produced, keyed by
what went into it, and gives it back only when every input is the same:

* **objects**, through ccache (https://ccache.dev, GPL-3.0-or-later, a separate program the converter starts like the
  compiler; nothing of it is linked into a game). It runs in preprocessor mode only: the key of an object is the
  preprocessed text of its file (so a header that changes always changes it, and a definition the file does not use,
  such as the converter's version label, does not), the options that shape code, the compiler's own bytes and, when one
  is used, the bytes of the compiler profile. The project's folder is part of the preprocessed text, so two folders
  never share an object;
* **compiler profiles** of the Mega Drive and Super Nintendo (`console16_optimization`): the profile a training run
  measured, keyed by the game-side sources it was measured on (`recorded_profile`, `record_profile`).

It changes how long a build takes, never what it builds: a build with the cache gives the same bytes as one without it
(docs/BUILDING.md, « Compiled-code cache »). Like `core_budget`, this module is hashed by no stamp.

The cache lives in `.build/object-store` (beside the game projects, removed with the other build caches by Options ›
Common › Disk space). Its size is the player's choice (Options › Common): one cap for the whole cache, 5 GB by default,
with no low upper limit; the oldest entries go first, so that the folder never grows past the cap. ccache keeps its
objects under `CCACHE_SHARE` of the cap (it evicts by least recent use, a sixteenth of the store at a time), the profiles
under `PROFILE_SHARE`; the rest is margin.

CMake records the launcher in the cache of every folder it configures, shared helpers included. So the program lives at
one pinned place (`datas/tools/ccache`, beside the portable compiler, installed and checked the same way) and turning
the cache off keeps the launcher and sets `CCACHE_DISABLE`: a configured folder never points at a missing program.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import threading
from pathlib import Path

# ccache 4.14.3 (8 November 2026), the Windows x86-64 release archive. Its minisign signature was checked at pinning time
# against the key the project publishes (ccache/ccache.github.io, minisign.pub:
# RWQX7yXbBedVfI4PNx6FLdFXu9GHUFsr28s4BVGxm4BeybtnX3P06saF); the converter checks the archive's size and SHA-256.
CCACHE_VERSION = '4.14.3'
CCACHE_URL = (f'https://github.com/ccache/ccache/releases/download/v{CCACHE_VERSION}/'
              f'ccache-{CCACHE_VERSION}-windows-x86_64.zip')
CCACHE_SHA256 = 'c845c3d65be81954c75659145a522a793a27586bf940c5dcfe18af33fa1a67dd'
CCACHE_BYTES = 1855889
# Linux, with Retro-Anvil only (the kit's Zig): the static build of the same version, fetched from ccache's own release like the
# Windows one (a GPL program the kit itself does not carry).
CCACHE_LINUX_URL = (f'https://github.com/ccache/ccache/releases/download/v{CCACHE_VERSION}/'
                    f'ccache-{CCACHE_VERSION}-linux-x86_64-musl-static.tar.xz')
CCACHE_LINUX_SHA256 = 'd553fac006ed93a37342cee9228cf4e13dd66690fa1a8075c54c7bace9b72ae6'
CCACHE_LINUX_BYTES = 1597944
STAMP = 'retro-recomp-tool.json'          # the same marker as the portable compiler's folders (toolchain.STAMP)

DEFAULT_GB = 5
CCACHE_SHARE = 0.90                      # of the player's cap: the objects
PROFILE_SHARE = 0.05                     # of the player's cap: the compiler profiles
PREFERENCE_ENABLED = 'object_store'          # Options › Common: on (the default) or off
PREFERENCE_SIZE = 'object_store_gb'          # Options › Common: the cap in GB (binary: GiB, as the system shows sizes)
# A developer's or a test's switch: 0 turns the cache off for this process whatever Options says; 1 lets a test use it (a
# test run has it off otherwise).
VARIABLE = 'RETRO_RECOMP_OBJECT_STORE'
LAUNCHERS = ('CMAKE_C_COMPILER_LAUNCHER', 'CMAKE_CXX_COMPILER_LAUNCHER')
PROFILE_SUFFIX = '.profdata'

_INSTALL_LOCK = threading.Lock()
_INSTALL_TRIED = False


def supported() -> bool:
    """Whether this system has a pinned ccache: Windows x86-64 (beside the portable compiler), and Linux with Retro-Anvil,
    fetched beside it, the same ccache version."""
    if os.name == 'nt':
        return True
    from . import anvil
    return anvil.installed()


def tool_folder() -> Path:
    from .toolchain import tools_directory
    return tools_directory() / 'ccache'


def executable(folder: Path | None = None) -> Path | None:
    """The pinned ccache when it is installed completely (its marker names this version and archive), else None. `folder`:
    another place to judge (a copy being put in place), the installed one by default."""
    if os.name != 'nt' and not supported():
        return None                      # Linux without Retro-Anvil: the system's gcc goes without the cache
    folder = folder or tool_folder()
    try:
        stamp = json.loads((folder / STAMP).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    program = folder / ('ccache.exe' if os.name == 'nt' else 'ccache')
    pinned = CCACHE_SHA256 if os.name == 'nt' else CCACHE_LINUX_SHA256
    if not isinstance(stamp, dict) or stamp.get('version') != CCACHE_VERSION or stamp.get('sha256') != pinned:
        return None
    return program if program.is_file() else None


def store_directory() -> Path:
    from .paths import ROOT
    return ROOT / '.build' / 'object-store'


def objects_directory() -> Path:
    return store_directory() / 'objects'


def profiles_directory() -> Path:
    return store_directory() / 'profiles'


def settings(preferences: dict | None = None) -> dict:
    """{'enabled': bool, 'gb': int} from the preferences (Options › Common); a missing or odd value is the default."""
    if preferences is None:
        from .paths import load_preferences
        preferences = load_preferences()
    enabled = preferences.get(PREFERENCE_ENABLED, True) is not False
    size = preferences.get(PREFERENCE_SIZE, DEFAULT_GB)
    if isinstance(size, bool) or not isinstance(size, (int, float)) or size < 1:
        size = DEFAULT_GB
    # A test run never fills the real cache: it is off there unless the test turns it on (VARIABLE=1).
    flag = os.environ.get(VARIABLE, '').strip()
    if flag == '0' or (flag != '1' and _testing()):
        enabled = False
    return {'enabled': enabled, 'gb': int(size)}


def cap_bytes(gb: int) -> int:
    return int(gb) * 1024 ** 3


def environment(chosen: dict | None = None, program: Path | None = None) -> dict:
    """The variables a build needs to go through the cache: {} when ccache is not installed (no launcher at all), else the
    launcher, the store and the settings; with the cache turned off, the same launcher with CCACHE_DISABLE."""
    program = program if program is not None else executable()
    if program is None:
        return {}
    chosen = chosen if chosen is not None else settings()
    mebibytes = max(1, int(cap_bytes(chosen['gb']) * CCACHE_SHARE) >> 20)
    values = {name: Path(program).as_posix() for name in LAUNCHERS}
    values.update(CCACHE_DIR=str(objects_directory()),
                  # Its own configuration only: a ccache.conf of the player's (or a CCACHE_* of theirs) never steers ours.
                  CCACHE_CONFIGPATH=str(store_directory() / 'ccache.conf'),
                  # The games' folders are named from this one, so the same file built for two games is one object.
                  CCACHE_BASEDIR=str(store_directory().parent),
                  CCACHE_NODIRECT='1', CCACHE_COMPILERCHECK='content', CCACHE_MAXSIZE=f'{mebibytes}Mi')
    if not chosen['enabled']:
        values['CCACHE_DISABLE'] = '1'
    return values


def _testing() -> bool:
    from . import paths
    return paths.running_tests()


def activate(environ=None) -> dict:
    """Set the cache's variables for the builds this process starts (core_budget.enter: a conversion starts). Every
    CMake build of a conversion inherits them. A test run is left alone unless its test asks (`environ`). Installs the
    pinned ccache in the background the first time it is missing (the next conversion uses it)."""
    target = os.environ if environ is None else environ
    if environ is None and _testing():
        return {}
    values = environment()
    for name in (*LAUNCHERS, 'CCACHE_DIR', 'CCACHE_CONFIGPATH', 'CCACHE_BASEDIR', 'CCACHE_NODIRECT', 'CCACHE_COMPILERCHECK',
                 'CCACHE_MAXSIZE', 'CCACHE_DISABLE'):
        if name not in values:
            target.pop(name, None)
    target.update(values)
    if not values and environ is None and supported() and settings()['enabled']:
        install_in_background()
    return values


def install_in_background() -> None:
    """Once per session: fetch the pinned ccache beside the portable compiler (updater.install_object_store)."""
    global _INSTALL_TRIED
    with _INSTALL_LOCK:
        if _INSTALL_TRIED:
            return
        _INSTALL_TRIED = True

    def worker():
        from .game_logs import swallowed
        from .updater import ToolInstallError, UpdateConnectionError, UpdateServiceError, install_object_store
        try:
            install_object_store(lambda *args: None)
        except Exception as error:       # offline, or the download refused: the builds go on without the cache
            swallowed('object store', error, ToolInstallError, UpdateConnectionError, UpdateServiceError)
    threading.Thread(target=worker, name='object-store-install', daemon=True).start()


def run_ccache(*arguments: str, chosen: dict | None = None, timeout: int = 600) -> subprocess.CompletedProcess | None:
    program = executable()
    if program is None:
        return None
    env = dict(os.environ, **environment(chosen, program))
    env.pop('CCACHE_DISABLE', None)
    return subprocess.run([str(program), *arguments], env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout,
                          creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))


def folder_size(folder: Path) -> int:
    total = 0
    for parent, _folders, names in os.walk(folder):
        for name in names:
            try:
                total += (Path(parent) / name).stat().st_size
            except OSError:
                pass
    return total


def usage() -> int:
    """Bytes the cache takes on disk now."""
    return folder_size(store_directory()) if store_directory().is_dir() else 0


def free_bytes() -> int | None:
    """Free space on the disk that holds the cache."""
    folder = store_directory()
    while not folder.exists() and folder.parent != folder:
        folder = folder.parent
    try:
        return shutil.disk_usage(folder).free
    except OSError:
        return None


def larger_than_disk(gb: int) -> bool:
    """True when a cap of `gb` would not fit: more than the free space plus what the cache takes already. A warning for
    the player, never a refusal."""
    free = free_bytes()
    return free is not None and cap_bytes(gb) > free + usage()


def apply_cap(gb: int) -> None:
    """After the player chose a size: bring the cache under it now (ccache evicts its oldest objects, then the oldest
    profiles go), rather than at the next build."""
    chosen = {'enabled': True, 'gb': int(gb)}
    if objects_directory().is_dir():
        run_ccache('--cleanup', chosen=chosen)
    _trim_profiles(int(cap_bytes(gb) * PROFILE_SHARE))


def clear() -> int:
    """« Clear the cache »: remove every object and profile; returns the bytes freed. Never while a conversion runs (the
    window asks first)."""
    before = usage()
    if objects_directory().is_dir() and executable() is not None:
        run_ccache('--clear')
    shutil.rmtree(profiles_directory(), ignore_errors=True)
    shutil.rmtree(objects_directory(), ignore_errors=True)
    return max(0, before - usage())


# --- compiler profiles --------------------------------------------------------------------------------------------

def _profile_path(key: str) -> Path:
    if len(key) != 64 or any(c not in '0123456789abcdef' for c in key):
        raise ValueError('A profile key is a SHA-256 in hexadecimal.')
    return profiles_directory() / (key + PROFILE_SUFFIX)


def recorded_profile(key: str) -> Path | None:
    """The profile recorded under `key`, its use noted (the oldest unused go first), or None (also with the cache off)."""
    if not settings()['enabled']:
        return None
    path = _profile_path(key)
    try:
        os.utime(path)
    except OSError:
        return None
    return path


def record_profile(key: str, profile: Path) -> Path | None:
    """Keep a copy of `profile` under `key` (written whole, then renamed); then the oldest profiles go while the profiles
    take more than their share of the cap. Nothing with the cache off."""
    chosen = settings()
    if not chosen['enabled']:
        return None
    target = _profile_path(key)
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + f'.{os.getpid()}.{threading.get_ident()}.part')
    shutil.copyfile(profile, partial)
    os.replace(partial, target)
    _trim_profiles(int(cap_bytes(chosen['gb']) * PROFILE_SHARE), keep=target)
    return target


def _trim_profiles(limit: int, keep: Path | None = None) -> None:
    folder = profiles_directory()
    if not folder.is_dir():
        return
    entries = []
    for path in folder.glob('*' + PROFILE_SUFFIX):
        try:
            entries.append((path.stat().st_mtime, path.stat().st_size, path))
        except OSError:
            pass
    total = sum(size for _, size, _ in entries)
    for _, size, path in sorted(entries):
        if total <= limit:
            break
        if keep is not None and path == keep:
            continue
        try:
            path.unlink()
            total -= size
        except OSError:
            pass


def file_key(*parts) -> str:
    """A SHA-256 over labelled parts (str or bytes), each with its length, so that no two lists give the same text."""
    digest = hashlib.sha256()
    for part in parts:
        data = part if isinstance(part, bytes) else str(part).encode('utf-8')
        digest.update(len(data).to_bytes(8, 'little') + data)
    return digest.hexdigest()
