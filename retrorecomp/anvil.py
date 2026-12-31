"""Retro-Anvil: the converter's own build toolkit (docs/BUILDING.md#retro-anvil).

Windows: the portable llvm-mingw, CMake and Ninja of `toolchain` (unchanged archives, now under this name) and a prebuilt
static SDL2, so that a first conversion does not configure and compile SDL (about two minutes measured, almost all of it
CMake's checks). Linux: one pinned archive holding Zig (clang, libc++ and the glibc headers of every version) aimed at a
fixed glibc, CMake, Ninja, a prebuilt static SDL2 that loads X11, Wayland and the sound servers when a game starts
(so no development package is needed), the X11 headers a game includes, and pkg-config. Nothing needs sudo; everything
stays in `toolchain.tools_directory()`. System tools stay the fallback when the kit cannot be fetched.

A build input (`stamp_inputs.BUILD_MODULES`): it chooses and drives the compiler, never which guest code a game runs.
"""
from __future__ import annotations

import json
import os
import shutil
import stat
import sys
import threading
from pathlib import Path

NAME = 'Retro-Anvil'
KIT = 1                                   # the kit's version: a new kit is a new folder and a new release, never an edit
GLIBC = '2.28'                            # manylinux_2_28 / RHEL 8 / Debian 10 / Steam Linux Runtime 2 « soldier »
ZIG_TARGET = f'x86_64-linux-gnu.{GLIBC}'
ZIG_CPU = 'baseline'                      # plain x86-64, like gcc's default; never Zig's own default, the build PC's CPU
ZIG_VERSION = '0.17.1'
CMAKE_VERSION = '4.4.4'
NINJA_VERSION = '1.13.2'
MANIFEST = 'retro-anvil.json'
LINKER_FLAGS = '-Wl,--strip-all'
ARCHIVE_VARIABLE = 'RETRO_RECOMP_ANVIL_ARCHIVE'      # a local copy of a kit archive instead of the download

# The published archives: both files of a kit version are the assets of one release of the kit's own repository, tagged
# anvil-<KIT> and independent of the converter's releases (Arthur, 16 December 2026); pinned here by size and SHA-256. An
# empty digest means the asset is not published yet: only a local archive (ARCHIVE_VARIABLE) installs it.
REPOSITORY = 'https://github.com/ArthurReboulSalze/RetroRecomp-anvil'
RELEASE_TAG = f'anvil-{KIT}'
RELEASE_URL = f'{REPOSITORY}/releases/download/{RELEASE_TAG}/'
LINUX_ASSET = f'retro-anvil-{KIT}-linux-x86_64.tar.xz'
LINUX_SHA256 = '7497e37301a866232244b86867c3140eebc1dc3e9b5638cca137067804897a46'
LINUX_BYTES = 67255884
LINUX_INSTALLED_BYTES = 417004096         # before Zig's cache of the install check (about 150 MB more)
WINDOWS_SDL_ASSET = f'retro-anvil-sdl-{KIT}-windows-x86_64.zip'
WINDOWS_SDL_SHA256 = 'b4ecbc627d43b04985307d7ca31257f9e7f5a94b1a947fb391d134d9db0b3f93'
WINDOWS_SDL_BYTES = 1508001

# What a Linux kit must hold to be used (relative to its folder).
LINUX_PROGRAMS = ('bin/cc', 'bin/c++', 'bin/ar', 'bin/ranlib', 'bin/strip', 'bin/cmake', 'bin/ninja', 'bin/pkg-config',
                  'zig/zig', 'cmake/bin/cmake', 'ninja/ninja', 'sdl/lib/libSDL2.a',
                  # LLVM's compiler-rt builtins, which the wrappers link so that Zig's compiler_rt never replaces the glibc's
                  # memcmp, memcpy or libm functions (tools/retro_anvil.py, wrapper)
                  'lib/libclang_rt.builtins-x86_64.a',
                  # clang's profile tools: the profile runtime the wrappers link with -fprofile-instr-generate, and llvm-profdata,
                  # which merges a training run's counters (console16_optimization, nes_optimization)
                  'lib/libclang_rt.profile-x86_64.a', 'bin/llvm-profdata')
GIT_FRONT = 'git-front'                   # folder of the `git` that serves pinned archives (anvil_git)
PROGRAM_VARIABLE = 'RETRO_RECOMP_ANVIL_PROGRAM'
SCRIPT_VARIABLE = 'RETRO_RECOMP_ANVIL_SCRIPT'
SYSTEM_GIT_VARIABLE = 'RETRO_RECOMP_ANVIL_SYSTEM_GIT'


def kit_directory() -> Path:
    from .toolchain import tools_directory
    return tools_directory() / f'retro-anvil-{KIT}'


def manifest(folder: Path | None = None) -> dict | None:
    """The kit's own description (versions, pieces, the SDL key it was built for), or None when absent or unreadable."""
    try:
        value = json.loads(((folder or kit_directory()) / MANIFEST).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def linux_supported() -> bool:
    """The Linux kit is built for x86-64 only."""
    import platform
    return sys.platform.startswith('linux') and platform.machine().lower() in ('x86_64', 'amd64')


def installed(folder: Path | None = None) -> bool:
    """The Linux kit of this release is unpacked completely (its manifest names this kit and every program is there)."""
    folder = folder or kit_directory()
    value = manifest(folder)
    if not value or value.get('kit') != KIT or value.get('glibc') != GLIBC or value.get('zig') != ZIG_VERSION:
        return False
    return all((folder / name).is_file() for name in LINUX_PROGRAMS)


def bin_directory() -> Path:
    return kit_directory() / 'bin'


def cmake() -> Path:
    return bin_directory() / 'cmake'


def sdl_prefix() -> Path:
    """The prebuilt static SDL2 inside the Linux kit (its headers, library, CMake package and the X11 headers)."""
    return kit_directory() / 'sdl'


def cmake_arguments(tools: Path | None = None) -> list[str]:
    """The kit's tools, named for CMake: no `cc` of the system can slip in, and every helper is the kit's. `tools`: the
    kit's bin folder somewhere else (a kit being checked before it is moved into place)."""
    tools = tools or bin_directory()
    return [f'-DCMAKE_C_COMPILER={(tools / "cc").as_posix()}',
            f'-DCMAKE_CXX_COMPILER={(tools / "c++").as_posix()}',
            f'-DCMAKE_AR={(tools / "ar").as_posix()}',
            f'-DCMAKE_RANLIB={(tools / "ranlib").as_posix()}',
            # Link-time optimisation (CMake's INTERPROCEDURAL_OPTIMIZATION, the Neo Geo's hardware library) archives with
            # CMAKE_<LANG>_COMPILER_AR, which CMake looks for as llvm-ar beside the compiler: the kit's ar is LLVM's (Zig's).
            *(f'-DCMAKE_{language}_COMPILER_{tool.upper()}={(tools / tool).as_posix()}'
              for language in ('C', 'CXX') for tool in ('ar', 'ranlib')),
            f'-DCMAKE_STRIP={(tools / "strip").as_posix()}',
            f'-DCMAKE_MAKE_PROGRAM={(tools / "ninja").as_posix()}',
            # Every program is linked stripped, as on Windows (-s): Zig's runtime (compiler-rt, the glibc stubs) carries debug
            # sections gcc's has not (Alex Kidd: 13.7 MB raw with them, 6.8 MB with gcc), and the kit's `strip` cannot strip
            # afterwards (zig objcopy answers « unimplemented » on these programs), so it has nothing left to do. Nothing of the
            # converter reads a game's symbols.
            f'-DCMAKE_EXE_LINKER_FLAGS={LINKER_FLAGS}']


def llvm_profdata() -> Path | None:
    program = bin_directory() / 'llvm-profdata'
    return program if program.is_file() else None


def describe() -> dict:
    return {'kit': f'{NAME} {KIT}', 'compiler': f'zig {ZIG_VERSION}', 'glibc': GLIBC, 'cmake': CMAKE_VERSION,
            'ninja': NINJA_VERSION}


# --------------------------------------------------------------------------- PATH and the git front

def _converter_command() -> tuple[str, str]:
    """(program, script) that runs this converter: the packaged program alone, or Python with RetroRecomp.py."""
    if getattr(sys, 'frozen', False):
        return sys.executable, ''
    from .paths import ROOT
    return sys.executable, str(ROOT / 'RetroRecomp.py')


GIT_FRONT_SCRIPT = '''#!/bin/sh
# Retro-Anvil's git: the pinned upstream sources as archives, for a system without git (retrorecomp/anvil_git.py).
if [ -n "$RETRO_RECOMP_ANVIL_SCRIPT" ]; then
  exec "$RETRO_RECOMP_ANVIL_PROGRAM" "$RETRO_RECOMP_ANVIL_SCRIPT" _anvil-git "$@"
fi
exec "$RETRO_RECOMP_ANVIL_PROGRAM" _anvil-git "$@"
'''


def write_git_front(folder: Path | None = None) -> Path:
    """The kit's `git` (a short script that hands the command to the converter); written when missing or different."""
    target = (folder or kit_directory()) / GIT_FRONT / 'git'
    if not target.is_file() or target.read_text(encoding='utf-8') != GIT_FRONT_SCRIPT:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(GIT_FRONT_SCRIPT, encoding='utf-8', newline='\n')
    target.chmod(target.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return target


def prepare_path(environ=None) -> None:
    """Put the kit's programs first on PATH (cc, c++, cmake, ninja, pkg-config...) and its `git` after them.

    The kit's `git` comes before the system's too: a new checkout is then an archive of the pinned revision, without
    history (SDL: about 9 MB instead of 160 MB). The front hands to the system's git (SYSTEM_GIT_VARIABLE), when there is
    one, a checkout git made itself (an existing `.deps` keeps working), a new `git init`, and any revision the sources
    file does not record (anvil_git.Unrecorded: a pin that moved before the file was written again), so a computer with git
    never gets « install git ». The variables tell the front how to reach the converter."""
    environ = os.environ if environ is None else environ
    _put_first(environ, [str(bin_directory())])
    # Zig keeps what it compiles once for a target (the glibc stubs, libc++) in its global cache: inside the kit, so that
    # removing the kit removes it and nothing is written in the player's home folder.
    environ.setdefault('ZIG_GLOBAL_CACHE_DIR', str(kit_directory() / 'zig-cache'))


def _put_first(environ, programs: list[str]) -> None:
    """`programs`, then the kit's `git`, before what PATH holds; the variables that tell this `git` how to reach the converter."""
    entries = [entry for entry in environ.get('PATH', '').split(os.pathsep) if entry]
    front = kit_directory() / GIT_FRONT
    if SYSTEM_GIT_VARIABLE not in environ:
        system_git = shutil.which('git', path=os.pathsep.join(entry for entry in entries if Path(entry) != front))
        environ[SYSTEM_GIT_VARIABLE] = system_git or ''
    write_git_front()
    wanted = [*programs, str(front)]
    environ['PATH'] = os.pathsep.join([*wanted, *(entry for entry in entries if entry not in wanted)])
    program, script = _converter_command()
    environ[PROGRAM_VARIABLE] = program
    environ[SCRIPT_VARIABLE] = script


def keep_git(deps: Path, environ=None) -> None:
    """The system's own tools, on an installation the kit has already fetched sources for: their folders are archives, no git repositories,
    and the system's git stopped there on « not a git repository » (a player's Nintendo 64, 31 December 2026). The kit's `git` alone
    goes first: it knows them, and hands every other checkout to the system's."""
    if any(deps.glob('*/.git/retro-anvil.json')):
        _put_first(os.environ if environ is None else environ, [])


# --------------------------------------------------------------------------- the prebuilt SDL2

SDL_MANIFEST = 'retro-anvil-sdl.json'


_SDL_LOCK = threading.Lock()


# --------------------------------------------------------------------------- putting a tools folder in place

PLACING_LOCK = '.placing'            # beside the folders: library.entry_lock's folder, one per parent folder
PLACING_SECONDS = 600


def place_folder(staged: Path, target: Path, complete) -> bool:
    """Put `staged` (a finished folder beside `target`, on the same disk) at `target`: the one rule of every tools folder
    the converter installs (the Linux kit, the Windows tools and prebuilt SDL2, ccache, an SDL2 install).

    Under a lock across processes and threads (library.entry_lock in `<parent>/.placing`): when `complete(target)` says a
    complete folder is there already (another process put it), it is kept and `staged` is removed (False). Otherwise an
    unfinished folder at `target` is renamed aside first, `staged` renamed into place, and the old one removed (True). A
    complete folder is never deleted, and nothing is ever moved into an existing folder.

    Windows: an antivirus or an indexer may hold a file of a folder for a moment, so each rename is tried again for a few
    seconds (as library._atomic_text_write); when `staged` still cannot take its place, the folder set aside is put back before
    the error goes up, so `target` is never left missing. Aside folders a stopped process left (`<name>.old-<pid>-<thread>`)
    are removed under the lock."""
    import threading
    from .library import entry_lock
    with entry_lock(target.parent / PLACING_LOCK, timeout=PLACING_SECONDS):
        _sweep_asides(target)
        if complete(target):
            shutil.rmtree(staged, ignore_errors=True)
            return False
        aside = None
        if target.exists() or target.is_symlink():
            aside = target.with_name(f'{target.name}.old-{os.getpid()}-{threading.get_ident()}')
            shutil.rmtree(aside, ignore_errors=True)
            _rename_retrying(target, aside)
        try:
            _rename_retrying(staged, target)
        except OSError:
            if aside is not None:
                try:
                    _rename_retrying(aside, target)       # the folder that was there goes back: never left missing
                except OSError:
                    pass
            raise
        if aside is not None:
            shutil.rmtree(aside, ignore_errors=True)
    return True


RENAME_SECONDS = 5.0


def _rename_retrying(source: Path, target: Path, seconds: float = RENAME_SECONDS) -> None:
    """One rename, tried again while Windows says a file is in use (an antivirus, an indexer), up to `seconds`."""
    import time
    deadline = time.monotonic() + seconds
    while True:
        try:
            source.rename(target)
            return
        except PermissionError as error:
            if getattr(error, 'winerror', None) not in (5, 32, 33, None) or time.monotonic() >= deadline:
                raise
            time.sleep(0.1)


def _sweep_asides(target: Path) -> None:
    """The `<name>.old-<pid>-<thread>` folders a process that stopped left beside `target` (before its last rmtree)."""
    from .platforms import _process_running
    for aside in target.parent.glob(f'{target.name}.old-*'):
        try:
            pid = int(aside.name.rsplit('.old-', 1)[1].split('-', 1)[0])
        except (IndexError, ValueError):
            continue
        if pid != os.getpid() and not _process_running(pid):
            shutil.rmtree(aside, ignore_errors=True)


def place_sdl(source: Path, prefix: Path, key: str) -> bool:
    """Copy a prebuilt SDL2 (`source`: an install prefix whose SDL_MANIFEST names `key`) to `prefix` and write the
    install marker last, as a build would (platforms.sdl_install_current then finds it current). False, and nothing
    written, when the prebuilt one was made for other settings: the converter then builds SDL itself, as before."""
    from .platforms import SDL_INSTALL_MARKER
    try:
        built_for = json.loads((source / SDL_MANIFEST).read_text(encoding='utf-8')).get('sdl_install_key')
    except (OSError, ValueError, AttributeError):
        return False
    if built_for != key:
        return False
    def complete(folder: Path) -> bool:
        # platforms.sdl_install_current's rule, for this key: the marker (written last) names it and the library is there. A
        # prebuilt SDL2 is always a libSDL2.a (llvm-mingw or the kit's Zig; never Visual Studio's).
        try:
            return ((folder / 'lib' / 'libSDL2.a').is_file()
                    and (folder / SDL_INSTALL_MARKER).read_text(encoding='utf-8').strip() == key)
        except OSError:
            return False
    staging = prefix.with_name(f'{prefix.name}.anvil-{os.getpid()}')
    shutil.rmtree(staging, ignore_errors=True)
    prefix.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(source, staging, symlinks=True)
    # The marker is written in the copy, last: the folder arrives complete by one rename (place_folder), or not at all.
    (staging / SDL_INSTALL_MARKER).write_text(key + '\n', encoding='utf-8')
    place_folder(staging, prefix, complete)
    return complete(prefix)


def windows_sdl_directory() -> Path:
    from .toolchain import tools_directory
    return tools_directory() / f'retro-anvil-sdl-{KIT}'


def prebuilt_sdl(kind: str) -> Path | None:
    """The prebuilt SDL2 of toolchain `kind`, when this installation has one."""
    from . import toolchain
    folder = {toolchain.ANVIL: sdl_prefix(), toolchain.LLVM: windows_sdl_directory()}.get(kind)
    return folder if folder is not None and (folder / SDL_MANIFEST).is_file() else None


_FETCH_TRIED = False


def toolchain_llvm() -> str:
    from .toolchain import LLVM
    return LLVM


def _fetch_windows_sdl_once(progress=None, step=None) -> Path | None:
    """An installation whose portable tools came before Retro-Anvil: its prebuilt SDL2 (about 2 MB) is fetched the first
    time SDL is needed, once per session; offline or refused, SDL is compiled as before. `progress` and `step`: what the
    window shows of it (updater.install_windows_sdl)."""
    global _FETCH_TRIED
    from .paths import running_tests
    if _FETCH_TRIED or running_tests():
        return None                      # a test never downloads
    _FETCH_TRIED = True
    try:
        from .updater import install_windows_sdl
        return install_windows_sdl(progress or (lambda *arguments: None), step)
    except Exception:
        return None


# '0' turns the prebuilt SDL2 off (Windows and Linux): the converter then configures and compiles SDL itself, as before
# Retro-Anvil (the exact path a prebuilt one replaces; the two give the same library, BUILDING.md « The prebuilt SDL2 »).
PREBUILT_SDL_VARIABLE = 'RETRO_RECOMP_PREBUILT_SDL'


def prebuilt_sdl_enabled() -> bool:
    return os.environ.get(PREBUILT_SDL_VARIABLE, '1').strip() != '0'


def place_prebuilt_sdl(prefix: Path, key: str, kind: str, fetch: bool = True, progress=None, step=None) -> bool:
    """Put the kit's prebuilt SDL2 at `prefix` (platforms.sdl_install, when the SDL2 of the current settings is missing).
    True when it was placed. Never raises: without it the converter builds SDL itself, as before. `fetch`: an installation
    without the Windows one may download it (about 2 MB) now; a status query passes False and never downloads.
    `progress(label, done, total)` and `step(key, **values)`: what the window shows (the tools install)."""
    if not prebuilt_sdl_enabled():
        return False
    source = prebuilt_sdl(kind)
    if source is None and kind == toolchain_llvm() and fetch:
        source = _fetch_windows_sdl_once(progress, step)
    if source is None:
        return False
    with _SDL_LOCK:
        from .platforms import sdl_install_current
        if sdl_install_current(prefix):
            return True
        if step is not None:
            step('tools_step_place_sdl')
        try:
            return place_sdl(source, prefix, key)
        except OSError:
            return False


# --------------------------------------------------------------------------- the glibc ceiling of what the kit built

VERNEED = 0x6ffffffe          # SHT_GNU_verneed: the versions of the shared libraries' symbols a program needs


def glibc_needed(path: Path) -> tuple[int, ...] | None:
    """The highest GLIBC_x.y version a 64-bit little-endian ELF program needs (read from its .gnu.version_r section), or
    None when the file is no such program or needs no versioned glibc symbol. Never raises on a file of another kind."""
    import re
    import struct
    try:
        data = Path(path).read_bytes()
    except OSError:
        return None
    if len(data) < 64 or data[:4] != b'\x7fELF' or data[4] != 2 or data[5] != 1:
        return None
    try:
        shoff, = struct.unpack_from('<Q', data, 0x28)
        shentsize, shnum = struct.unpack_from('<HH', data, 0x3a)
        sections = [struct.unpack_from('<IIQQQQIIQQ', data, shoff + index * shentsize) for index in range(shnum)]
        found = []
        for _name, kind, _flags, _address, offset, _size, link, count, _align, _entsize in sections:
            if kind != VERNEED:
                continue
            strings = sections[link][4]
            entry = offset
            for _ in range(count):
                _version, auxiliaries, _file, aux, following = struct.unpack_from('<HHIII', data, entry)
                position = entry + aux
                for _ in range(auxiliaries):
                    _hash, _vflags, _other, name, after = struct.unpack_from('<IHHII', data, position)
                    end = data.index(b'\0', strings + name)
                    match = re.fullmatch(rb'GLIBC_(\d+(?:\.\d+)+)', data[strings + name:end])
                    if match:
                        found.append(tuple(int(part) for part in match.group(1).split(b'.')))
                    if not after:
                        break
                    position += after
                if not following:
                    break
                entry += following
    except (struct.error, IndexError, ValueError):
        return None
    return max(found) if found else None


def check_glibc_ceiling(path: Path) -> None:
    """A program the kit built must start on glibc GLIBC: a newer symbol (a system header or library that leaked into the
    build) stops the publication here, with what it needs, instead of a game that fails on a Steam Deck. Nothing to check
    for another toolchain (the system's gcc builds for its own system) or another kind of file."""
    from . import toolchain
    if toolchain.active() != toolchain.ANVIL:          # never on Windows
        return
    needed = glibc_needed(path)
    ceiling = tuple(int(part) for part in GLIBC.split('.'))
    if needed is not None and needed > ceiling:
        raise RuntimeError(f'{NAME}: {Path(path).name} needs glibc {".".join(map(str, needed))}, above the kit\'s {GLIBC}: '
                           'a library or header of the system went into the build. Nothing was published.')
