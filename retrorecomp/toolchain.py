"""Which C toolchain builds the games on this computer.

Windows has two: the portable one, Retro-Anvil (llvm-mingw clang with CMake and Ninja, kept in datas/tools by the
converter's installer, no administrator rights; retrorecomp/anvil.py), and a Visual Studio Build Tools installation,
asked for by name only. Linux has two as well: Retro-Anvil (Zig aimed at glibc 2.28, CMake, Ninja and a prebuilt SDL2,
in datas/tools, no sudo), the one every player gets, and the distribution's own compiler and packages, the fallback when
the kit cannot be fetched (RETRO_RECOMP_TOOLCHAIN=system asks for it by name).
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

LLVM = 'llvm'
MSVC = 'msvc'
NATIVE = 'native'          # Linux: the system's compiler and packages
ANVIL = 'anvil'            # Linux: Retro-Anvil's Zig
SYSTEM = 'system'          # RETRO_RECOMP_TOOLCHAIN=system: asks for NATIVE on Linux


# Pinned portable tools. The installer (updater.install_toolchain) downloads
# these exact archives and checks their SHA-256 before unpacking.
LLVM_MINGW_VERSION = '20261006'
LLVM_MINGW_URL = ('https://github.com/mstorsjo/llvm-mingw/releases/download/'
                  f'{LLVM_MINGW_VERSION}/llvm-mingw-{LLVM_MINGW_VERSION}-ucrt-x86_64.zip')
LLVM_MINGW_SHA256 = '317492c456aa27ee607a5919f1d2d38dcdc1112516a24d0bf4b00d078f52d17a'
LLVM_MINGW_BYTES = 190836485
CMAKE_VERSION = '4.4.4'
CMAKE_URL = f'https://github.com/Kitware/CMake/releases/download/v{CMAKE_VERSION}/cmake-{CMAKE_VERSION}-windows-x86_64.zip'
CMAKE_SHA256 = 'bace36e94b31c68ab6fa295f26dfa11219e0701cf7c94b0284a7d1cb13dac536'
CMAKE_BYTES = 54400562
NINJA_VERSION = '1.13.2'
NINJA_URL = f'https://github.com/ninja-build/ninja/releases/download/v{NINJA_VERSION}/ninja-win.zip'
NINJA_SHA256 = '07fc8261b42b20e71d1720b39068c2e14ffcee6396b76fb7a795fb460b78dc65'
NINJA_BYTES = 291570
STAMP = 'retro-recomp-tool.json'
LLVM_LINKER_FLAGS = '-static -s -Wl,--no-insert-timestamp,--gc-sections'
# One section per function and per table, so that the linker leaves out what nothing refers to (the Linux kit's linker does it unasked).
# The code of a function is the same with or without. Visual Studio's Release settings already do both (/Gy, /OPT:REF).
SECTION_FLAGS = '-ffunction-sections -fdata-sections'
SECTION_ARGUMENTS = [f'-DCMAKE_C_FLAGS={SECTION_FLAGS}', f'-DCMAKE_CXX_FLAGS={SECTION_FLAGS}']
NATIVE_LINKER_FLAGS = '-Wl,--gc-sections,--strip-all'       # Linux, the system's compiler: stripped as the kit's programs are


class ToolchainError(RuntimeError):
    """No usable toolchain; the message is for the user."""


@dataclass(frozen=True)
class Selection:
    kind: str
    cmake: Path
    generator: str


def tools_directory() -> Path:
    """The installed build tools. They are the converter's own equipment, not the player's data: a test run or a
    scratch data folder (paths.data_directory) still builds with the tools installed beside the real one."""
    from .paths import real_data_directory
    return real_data_directory() / 'tools'


def _pinned() -> dict[str, tuple[str, str]]:
    """folder -> (version, a file that must exist, relative to the folder)."""
    return {'llvm-mingw': (LLVM_MINGW_VERSION, 'bin/clang.exe'),
            'cmake': (CMAKE_VERSION, 'bin/cmake.exe'),
            'ninja': (NINJA_VERSION, 'ninja.exe')}


def portable_installed() -> bool:
    """True when all three tools are present at exactly the pinned versions."""
    tools = tools_directory()
    for folder, (version, marker) in _pinned().items():
        try:
            stamp = json.loads((tools / folder / STAMP).read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return False
        if not isinstance(stamp, dict) or stamp.get('version') != version or not (tools / folder / marker).is_file():
            return False
    return True


def portable_path_entries() -> list[Path]:
    tools = tools_directory()
    return [tools / 'llvm-mingw' / 'bin', tools / 'cmake' / 'bin', tools / 'ninja']


@lru_cache(maxsize=1)
def visual_studio() -> tuple[Path, str] | None:
    """(cmake, generator) of a Visual Studio with the x64 C++ tools, if any."""
    vswhere = Path(os.environ.get('ProgramFiles(x86)', 'C:/Program Files (x86)')) / 'Microsoft Visual Studio/Installer/vswhere.exe'
    if not vswhere.exists():
        return None
    try:
        result = subprocess.run([str(vswhere), '-all', '-products', '*', '-requires',
                                 'Microsoft.VisualStudio.Component.VC.Tools.x86.x64', '-format', 'json'],
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, encoding='utf-8',
                                errors='replace', timeout=120, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        installations = json.loads(result.stdout or '[]')
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    for major, generator in ((17, 'Visual Studio 17 2022'), (18, 'Visual Studio 18 2026')):
        for install in installations:
            if not str(install.get('installationVersion', '')).startswith(f'{major}.'):
                continue
            cmake = Path(install['installationPath']) / 'Common7/IDE/CommonExtensions/Microsoft/CMake/CMake/bin/cmake.exe'
            candidate = shutil.which('cmake')
            if not cmake.exists() and candidate:
                cmake = Path(candidate)
            if cmake.exists():
                return cmake, generator
    return None


def requested() -> str | None:
    value = os.environ.get('RETRO_RECOMP_TOOLCHAIN', '').strip().lower()
    return value if value in (LLVM, MSVC, ANVIL, SYSTEM) else None


def select() -> Selection:
    """The toolchain every build uses: the converter's own portable tools (llvm-mingw, CMake, Ninja), the ones every
    check of every machine runs with. Visual Studio only when asked for by name (RETRO_RECOMP_TOOLCHAIN=msvc, a
    developer's or the CI's choice), never because it happens to be installed: nobody needs Visual Studio (the owner's
    rule), and a silent fallback built a player's Game Boy Advance recompiler as Debug (GitHub issue 1, 1.7.8)."""
    if os.name != 'nt':
        return select_linux()
    if requested() == MSVC:
        studio = visual_studio()
        if studio:
            return Selection(MSVC, *studio)
        raise ToolchainError('RETRO_RECOMP_TOOLCHAIN=msvc asks for Visual Studio, which is not installed.')
    if portable_installed():
        _prepare_path()
        return Selection(LLVM, tools_directory() / 'cmake' / 'bin' / 'cmake.exe', 'Ninja')
    raise ToolchainError('The build tools are not installed: Retro-Recomp offers to download its own (llvm-mingw, '
                         'CMake, Ninja) when a conversion starts.')


def select_linux() -> Selection:
    """Linux: Retro-Anvil when it is installed (one path for every player, the one the checks run with), the system's
    compiler otherwise or when asked for by name (RETRO_RECOMP_TOOLCHAIN=system); RETRO_RECOMP_TOOLCHAIN=anvil refuses
    to fall back."""
    from . import anvil
    wanted = requested()
    if wanted != SYSTEM and anvil.installed():
        anvil.prepare_path()
        return Selection(ANVIL, anvil.cmake(), 'Ninja')
    if wanted == ANVIL:
        raise ToolchainError('RETRO_RECOMP_TOOLCHAIN=anvil asks for Retro-Anvil, which is not installed.')
    from .paths import ROOT
    anvil.keep_git(ROOT / '.deps')
    _prepare_architecture()
    return Selection(NATIVE, Path(shutil.which('cmake') or 'cmake'), 'Ninja')


def active() -> str:
    """'llvm' or 'msvc' (Windows; 'msvc' also when nothing is installed yet), 'anvil' or 'native' (Linux)."""
    try:
        return select().kind
    except ToolchainError:
        return MSVC if os.name == 'nt' else NATIVE


def _prepare_path() -> None:
    entries = os.environ.get('PATH', '').split(os.pathsep)
    wanted = [str(path) for path in portable_path_entries() if str(path) not in entries]
    if wanted:
        os.environ['PATH'] = os.pathsep.join([*wanted, *entries])


# What an ARM64 compiler is told so that it computes as the x86-64 one does. Its processor can fuse a multiply and an add into
# one rounding, which the compilers do unasked there and cannot do at our x86-64 baseline (no such instruction): a sound filter
# or a coprocessor in floating point would drift. Plain `char` is unsigned there.
ARM64_COMPILER_FLAGS = ('-ffp-contract=off', '-fsigned-char')


def architecture_flags(machine: str | None = None) -> tuple[str, ...]:
    """The flags above on an ARM64 computer, nothing elsewhere: for the few places that call a compiler without CMake."""
    return ARM64_COMPILER_FLAGS if (machine or platform.machine()).lower() in ('aarch64', 'arm64') else ()


def _prepare_architecture(machine: str | None = None) -> None:
    """ARM64: the flags go with the compiler's name (CC, CXX), which CMake keeps apart from CMAKE_<LANG>_FLAGS. Joined there to
    SECTION_FLAGS they would be lost with them wherever a machine passes a value of its own (SDL's path map, for every machine)
    or an engine sets the variable: the last value wins. This way each keeps its own, and a build that never asks
    cmake_arguments (ScummVM) has them too."""
    flags = architecture_flags(machine)
    for name, default in (('CC', 'cc'), ('CXX', 'c++')) if flags else ():
        words = (os.environ.get(name) or default).split()
        os.environ[name] = ' '.join([*words, *(flag for flag in flags if flag not in words)])


def cmake_arguments() -> list[str]:
    """Generator-independent configure arguments for the active toolchain."""
    if os.name != 'nt':
        from .paths import ASSETS
        # LIBDIR=lib: CMake's GNUInstallDirs default is lib64 on Fedora and its relatives, and the converter looks for
        # what a CMake install leaves (the static SDL2 above all) in lib/ on every system. A deviation can never loop.
        common = ['-DCMAKE_BUILD_TYPE=Release', '-DCMAKE_INSTALL_LIBDIR=lib', *SECTION_ARGUMENTS,
                  f'-DCMAKE_PROJECT_INCLUDE={(ASSETS / "native/cmake/build_common.cmake").as_posix()}']
        if select().kind == ANVIL:
            from . import anvil
            return [*common, *anvil.cmake_arguments()]
        return [*common, f'-DCMAKE_EXE_LINKER_FLAGS={NATIVE_LINKER_FLAGS}']
    if select().kind != LLVM:
        return ['-A', 'x64']
    llvm = tools_directory() / 'llvm-mingw' / 'bin'
    # -static keeps clang's C++ runtime (libc++, libunwind, winpthread) inside
    # every program, converter tools included: nothing needs this folder at run
    # time. -s drops the symbol and debug tables (a quarter of the raw size).
    # --no-insert-timestamp writes 0 instead of the link time in the PE header: the same game built twice, in any
    # folder, gives the same bytes (1.6.7; LLVM_LINKER_FLAGS).
    return ['-DCMAKE_BUILD_TYPE=Release', *SECTION_ARGUMENTS,
            f'-DCMAKE_C_COMPILER={(llvm / "clang.exe").as_posix()}',
            f'-DCMAKE_CXX_COMPILER={(llvm / "clang++.exe").as_posix()}',
            f'-DCMAKE_RC_COMPILER={(llvm / "llvm-windres.exe").as_posix()}',
            f'-DCMAKE_MAKE_PROGRAM={(tools_directory() / "ninja" / "ninja.exe").as_posix()}',
            f'-DCMAKE_EXE_LINKER_FLAGS={LLVM_LINKER_FLAGS}']


def suffix() -> str:
    """Folder suffix for caches that two toolchains must not share."""
    kind = active()
    if os.name == 'nt':
        return '-llvm' if kind == LLVM else ''
    return '-anvil' if kind == ANVIL else ''


def describe() -> dict:
    """Receipt fields: which compiler built an export."""
    kind = active()
    if kind == LLVM:
        # Unchanged since 1.5.0: console16_optimization keys its recorded profiles with it.
        return {'kind': LLVM, 'compiler': f'llvm-mingw {LLVM_MINGW_VERSION}', 'cmake': CMAKE_VERSION, 'ninja': NINJA_VERSION}
    if kind == ANVIL:
        from . import anvil
        return {'kind': ANVIL, **anvil.describe()}
    return {'kind': kind}


def identity() -> str:
    """Which toolchain builds the games now, for the export receipts (freshness.request_parts): 'anvil-<kit>' (Linux,
    Retro-Anvil), 'native' (Linux, the system's compiler), 'llvm' or 'msvc' (Windows). An export built by another one is
    not current: it is upgraded (built again from its project, no rediscovery), so a game built offline with the system's
    gcc is rebuilt by the kit once the kit is there.

    Windows: the toolchain the next build will use, not the one found now: llvm-mingw unless Visual Studio is asked for by
    name, also before the portable tools are installed (active() then says msvc, and every export built with llvm-mingw
    would look stale until they arrive; no Windows build uses Visual Studio unasked, select). Linux: the one found now, as
    the batch judges after the kit was installed, and an offline build really uses the system's tools."""
    if os.name == 'nt':
        return MSVC if requested() == MSVC else LLVM
    kind = active()
    if kind == ANVIL:
        from . import anvil
        return f'{ANVIL}-{anvil.KIT}'
    return kind


def reset_incompatible_cache(command, cwd=None) -> None:
    """Delete a CMake build folder configured by another generator or compiler.

    A folder cannot be reused after switching between Visual Studio and the
    portable tools; rebuilding it is the only correct outcome.
    """
    if len(command) < 4 or Path(str(command[0])).stem.lower() != 'cmake':
        return
    command = [str(part) for part in command]
    if '-B' not in command or '-G' not in command:
        return
    build = Path(command[command.index('-B') + 1])
    if not build.is_absolute() and cwd:
        build = Path(cwd) / build
    try:
        entries = dict(line.split('=', 1) for line in (build / 'CMakeCache.txt').read_text(
            encoding='utf-8', errors='replace').splitlines() if '=' in line and not line.startswith(('//', '#')))
    except OSError:
        return
    generator = command[command.index('-G') + 1]
    compiler = next((part.split('=', 1)[1] for part in command if part.startswith('-DCMAKE_C_COMPILER=')), None)
    cached_compiler = entries.get('CMAKE_C_COMPILER:FILEPATH', '')
    stale = os.name == 'nt' and entries.get('CMAKE_GENERATOR:INTERNAL') != generator      # Windows: Visual Studio or the portable tools
    # A folder configured from another source directory: a packaged converter unpacks itself into a new temporary folder
    # (_MEIxxxx) at every launch, so a build it left half done (closed during a conversion) names a source CMake refuses
    # (« does not match the source ... used to generate cache ») at the next launch, every time (Amiga, Atari ST, N64; 1.7.9). On Linux too: the packaged converter unpacks into /tmp/_MEIxxxx.
    if '-S' in command:
        source = Path(command[command.index('-S') + 1])
        if not source.is_absolute() and cwd:
            source = Path(cwd) / source
        cached_source = entries.get('CMAKE_HOME_DIRECTORY:INTERNAL', '')
        fold = (lambda text: text.lower()) if os.name == 'nt' else (lambda text: text)      # Windows paths ignore case
        if cached_source and fold(Path(cached_source).as_posix()) != fold(source.as_posix()):
            stale = True
    if os.name == 'nt' and compiler and cached_compiler and Path(cached_compiler).as_posix().lower() != Path(compiler).as_posix().lower():
        stale = True
    # Linux: a folder configured by Retro-Anvil's compiler and now by the system's (no compiler named), or the reverse, or
    # by another kit: CMake would keep the compiler it found first.
    if os.name != 'nt' and cached_compiler:
        if compiler:
            stale = stale or Path(cached_compiler) != Path(compiler)
        else:
            stale = stale or Path(cached_compiler).is_relative_to(tools_directory())
    if stale:
        shutil.rmtree(build, ignore_errors=True)
