"""pack_kit.py <NDK folder> <build_sdl.sh's install> <archive.zip>: the one archive a computer needs to make a game for the Android app (retrorecomp/android_kit.py):
Android's headers, start files and libraries for 64-bit ARM out of Google's NDK, with its notices, and the SDL2 the app carries. No program. Same bytes each time. MIT, Retro-Recomp."""
from __future__ import annotations

import hashlib
import sys
import zipfile
from pathlib import Path

API, ABI = 30, 'aarch64-linux-android'
OTHERS = ('arm-linux-androideabi', 'i686-linux-android', 'x86_64-linux-android', 'riscv64-linux-android')


def files(ndk: Path, sdl: Path) -> dict[str, Path]:
    llvm = next((ndk / 'toolchains/llvm/prebuilt').iterdir())
    found, headers = {}, llvm / 'sysroot/usr/include'
    for path in headers.rglob('*'):
        name = path.relative_to(headers).as_posix()
        # the kernel's packet filters have names that differ by their capitals alone, which Windows cannot hold; no game reads them
        if path.is_file() and name.split('/')[0] not in OTHERS and '/netfilter' not in name:
            found['sysroot/usr/include/' + name] = path
    libraries = llvm / 'sysroot/usr/lib' / ABI
    for path in [*libraries.glob('*.a'), *(libraries / str(API)).iterdir()]:
        found['sysroot/usr/lib/' + path.relative_to(libraries.parent).as_posix()] = path
    clang = next((llvm / 'lib/clang').iterdir()) / 'lib/linux'
    for path in (clang / 'libclang_rt.builtins-aarch64-android.a', clang / 'aarch64/libunwind.a', clang / 'aarch64/libatomic.a'):
        found['clang/' + path.name] = path
    for path in (sdl / 'include').rglob('*'):
        if path.is_file():
            found['sdl/include/' + path.relative_to(sdl / 'include').as_posix()] = path
    found['sdl/lib/libSDL2.so'] = sdl / 'lib/libSDL2.so'
    found['NOTICE'], found['NOTICE.toolchain'] = ndk / 'NOTICE', ndk / 'NOTICE.toolchain'
    return found


def main(ndk: Path, sdl: Path, archive: Path) -> None:
    version = next(line.split('=')[1].strip() for line in (ndk / 'source.properties').read_text(encoding='utf-8').splitlines() if line.startswith('Pkg.Revision'))
    note = (f'What Retro-Recomp needs to make a game for its Android app, beside its own compiler. No program.\nsysroot, clang: from the Android NDK {version} (Google), '
            f'64-bit ARM, Android API {API}; NOTICE and NOTICE.toolchain are its own.\nsdl: SDL2 (zlib licence), built by arm64/android/build_sdl.sh.\n')
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as out:
        for name, data in sorted([('android-kit.txt', note.encode()), *((name, path.read_bytes()) for name, path in files(ndk, sdl).items())]):
            entry = zipfile.ZipInfo('android-kit/' + name, (2026, 1, 1, 0, 0, 0))
            entry.compress_type, entry.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
            out.writestr(entry, data)
    print(archive.name, archive.stat().st_size, 'bytes, sha256', hashlib.sha256(archive.read_bytes()).hexdigest())


if __name__ == '__main__':
    main(*(Path(name) for name in sys.argv[1:4]))
