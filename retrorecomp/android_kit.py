"""What building a game for the Android app needs beside the converter's own compiler: one pinned archive, the same for Windows and Linux.

It holds no program: Android's headers, start files and C and C++ libraries for 64-bit ARM (those of the NDK r28c, out of Android's public
source repositories), and the SDL2 the app carries, each with its terms (arm64/android/pack_kit.py). The compiler is the one that already makes the PC's games: llvm-mingw's clang on Windows, the clang of
Retro-Anvil's Zig on Linux. Installed in `toolchain.tools_directory()` the first time a phone asks for a game.

An interface module: no game of the PC is built with it, so it is in no stamp of theirs. A phone's game records `KIT` (android_build.made).
"""
from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

NAME = 'Android kit'
NDK_VERSION = '28c'                       # the kit is packed from Android's repositories at the tag ndk-r28c (arm64/android/fetch_kit.sh)
KIT = 1                                   # a new kit is a new folder and a new archive, never an edit
MARK = 'android-kit.txt'                  # the archive's own note: its version, what is in it
ASSET = f'retro-anvil-android-{KIT}.zip'
SHA256 = ''                               # empty: not published yet, only a local archive (ARCHIVE_VARIABLE) installs it
BYTES = 0
RELEASE_URL = f'https://github.com/ArthurReboulSalze/RetroRecomp-anvil/releases/download/android-{KIT}/'
ARCHIVE_VARIABLE = 'RETRO_RECOMP_ANDROID_KIT'          # a local copy of the archive instead of the download
NEEDED = (MARK, 'licences/android.txt', 'licences/clang.txt', 'sysroot/usr/include/stdio.h', 'sysroot/usr/include/c++/v1/__config_site', 'sysroot/usr/lib/aarch64-linux-android/30/crtbegin_so.o', 'sysroot/usr/lib/aarch64-linux-android/libc++_static.a',
          'clang/libclang_rt.builtins-aarch64-android.a', 'clang/libunwind.a', 'sdl/lib/libSDL2.so', 'sdl/include/SDL2/SDL.h')


def directory() -> Path:
    from .toolchain import tools_directory
    return tools_directory() / f'android-kit-{KIT}'


def _complete(folder: Path) -> bool:
    return all((folder / name).is_file() for name in NEEDED)


def installed() -> bool:
    return _complete(directory())


def available() -> bool:
    """Whether a phone's game can be made here: the kit is there, or can be fetched."""
    return installed() or bool(SHA256) or Path(os.environ.get(ARCHIVE_VARIABLE, '').strip() or '-').is_file()


def install(progress=lambda *told: None, step=None) -> Path:
    from .anvil import place_folder
    from .updater import ToolInstallError, _download_retried, _file_matches, _unpack
    target = directory()
    if _complete(target):
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        local = os.environ.get(ARCHIVE_VARIABLE, '').strip()
        archive = Path(local) if local else Path(temp) / ASSET
        if not local:
            if not SHA256:
                raise ToolInstallError(f'{NAME}: this release has no published kit to download.')
            _download_retried(RELEASE_URL + ASSET, archive, progress, limit=BYTES + 1, label=NAME, step=step)
        if not archive.is_file() or SHA256 and not _file_matches(archive, BYTES, SHA256):
            raise ToolInstallError(f'{NAME}: the archive does not match its expected checksum.')
        staged = Path(temp) / 'kit'
        _unpack(archive, staged, lambda name: True, NAME)
        if not _complete(staged):
            raise ToolInstallError(f'{NAME}: the archive is not the kit.')
        place_folder(staged, target, _complete)            # a complete copy another process put there is kept
    return target


# What each name of a compiler folder does with Zig's one program (Linux). `llvm-strip`: the linker has left the names out already.
_ZIG = {'clang': 'clang {own}', 'clang++': 'clang --driver-mode=g++ {own}', 'ld.lld': 'ld.lld', 'llvm-ar': 'ar', 'llvm-ranlib': 'ranlib', 'llvm-strip': ''}


def compiler() -> Path:
    """The folder of clang, clang++, ld.lld, llvm-ar, llvm-ranlib and llvm-strip on this computer."""
    from .toolchain import tools_directory
    from .updater import ToolInstallError
    if os.name == 'nt':
        folder = tools_directory() / 'llvm-mingw/bin'
        if not (folder / 'clang.exe').is_file():
            raise ToolInstallError('The build tools are not installed.')
        return folder
    from .anvil import kit_directory
    zig = kit_directory() / 'zig'
    if not (zig / 'zig').is_file():
        raise ToolInstallError('Making a game for a phone needs Retro-Anvil on this computer (Options, Build tools).')
    from shlex import quote
    folder = directory() / 'bin'
    folder.mkdir(parents=True, exist_ok=True)
    for name, what in _ZIG.items():
        own = f'-resource-dir {quote(str(zig / "lib"))} -B {quote(str(folder))}'
        text = f'#!/bin/sh\nexec {quote(str(zig / "zig"))} {what.format(own=own)} "$@"\n' if what else '#!/bin/sh\nexit 0\n'
        path = folder / name
        if not path.is_file() or path.read_text(encoding='utf-8') != text:
            made = path.with_name(f'.{name}.{os.getpid()}')
            made.write_text(text, encoding='utf-8', newline='\n')
            made.chmod(0o755)
            os.replace(made, path)
    return folder


def cmake() -> tuple[Path, Path]:
    """This computer's CMake and Ninja, the ones that make the PC's games."""
    from .updater import ToolInstallError
    if os.name == 'nt':
        from .toolchain import tools_directory
        tools = tools_directory()
        found = tools / 'cmake/bin/cmake.exe', tools / 'ninja/ninja.exe'
    else:
        from .anvil import kit_directory
        found = kit_directory() / 'bin/cmake', kit_directory() / 'bin/ninja'
    if not all(path.is_file() for path in found):
        found = tuple(Path(shutil.which(name) or '-') for name in ('cmake', 'ninja'))
    if not all(path.is_file() for path in found):
        raise ToolInstallError('The build tools are not installed.')
    return found
