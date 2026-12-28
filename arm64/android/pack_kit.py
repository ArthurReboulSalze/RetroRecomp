"""pack_kit.py <fetch_kit.sh's folder> <build_sdl.sh's install> <SDL2's source> <archive.zip>: the one archive a computer needs to make a game for the Android app
(retrorecomp/android_kit.py): Android's C headers, start files and libraries for 64-bit ARM, its C++ library, and the SDL2 the app carries, each with its terms. No program.
Only what a game can read: the C library's own headers, and of the kernel's those they ask for. Same bytes each time. MIT, Retro-Recomp."""
from __future__ import annotations

import hashlib
import re
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[2]))
from retrorecomp.android_kit import KIT, NDK_VERSION  # noqa: E402

API, ABI = 29, 'aarch64-linux-android'
LIBRARIES = ('crtbegin_so.o', 'crtend_so.o', 'libc.so', 'libm.so', 'libdl.so', 'liblog.so')
SITE = 'https://android.googlesource.com/platform/'
SYSCALL_NOTE = '''   NOTE! This copyright does *not* cover user programs that use kernel
 services by normal system calls - this is merely considered normal use
 of the kernel, and does *not* fall under the heading of "derived work".
 Also note that the GPL below is copyrighted by the Free Software
 Foundation, but the instance of code that it refers to (the Linux
 kernel) is copyrighted by me and others who actually wrote it.

 Also note that the only valid version of the GPL as far as the kernel
 is concerned is _this_ particular version of the license (ie v2, not
 v2.2 or v3.x or whatever), unless explicitly otherwise stated.

			Linus Torvalds
'''


def included(path: Path) -> list[str]:
    return re.findall(r'^\s*#\s*include(?:_next)?\s*[<"]([^>"]+)[>"]', path.read_text(encoding='utf-8', errors='replace'), re.M)


def headers(root: Path) -> list[str]:
    """The C library's headers and every other one they read, which brings the kernel's."""
    kept = {path.name for path in root.iterdir() if path.is_file()} | {'android/log.h', 'android/api-level.h', 'android/versioning.h'}
    for folder in ('arpa', 'bits', 'net', 'netinet', 'sys'):
        kept |= {path.relative_to(root).as_posix() for path in (root / folder).rglob('*.h')}
    left = sorted(kept)
    while left:
        name = left.pop()
        for one in included(root / name):
            for place in (one, f'{ABI}/{one}', (Path(name).parent / one).as_posix()):
                if place not in kept and (root / place).is_file():
                    kept.add(place)
                    left.append(place)
    return sorted(kept)


def kernel_terms(root: Path, names: list[str], kernel: Path) -> str:
    """The page of the kernel's headers: Android removes every comment from them, their licence's line too."""
    rows, own = [], []
    for name in names:
        if 'auto-generated' not in (root / name).read_text(encoding='utf-8', errors='replace')[:400]:
            continue
        original = kernel / 'original/uapi' / name.replace(f'{ABI}/', 'asm-arm64/')
        text = original.read_text(encoding='utf-8', errors='replace') if original.is_file() else ''           # one is written by the kernel's own build
        line = re.search(r'SPDX-License-Identifier: *(.*?) *(?:\*/)?$', text, re.M)
        words = re.match(r'/\*.*?\*/', text, re.S)
        if not line and words and re.search('Redistribution|Permission', words[0]):
            own.append(f'{name}\n\n{words[0]}\n')
        rows.append(f'{line[1] if line else "its own terms, below" if own and own[-1].startswith(name) else "no line of its own: the kernel, GPL-2.0 WITH Linux-syscall-note"}: {name}')
    assert len(rows) > 100, 'the kernel headers were not recognised'
    return ('The Linux kernel\'s headers for programs, in sysroot/usr/include\n\nThey were cleaned by Android (every comment removed, which their licence\'s line was). Their originals:\n'
            f'{SITE}external/kernel-headers (original/uapi). A program that includes them does not come under the GPL: that is the Linux-syscall-note.\n\n'
            + '\n'.join(sorted(rows)) + '\n\n' + '\n'.join(own) + '\n---- Linux-syscall-note\n\n' + SYSCALL_NOTE + '\n---- GPL-2.0\n\n' + (kernel / 'NOTICE').read_text(encoding='utf-8'))


def files(public: Path, sdl: Path, source: Path) -> dict[str, bytes]:
    sysroot, clang = public / 'sysroot/platform/sysroot', next((public / 'clang').glob('clang-r*'))
    found, root = {}, sysroot / 'usr/include'
    names = headers(root)
    for name in names:
        found['sysroot/usr/include/' + name] = root / name
    for folder in (clang / 'include/c++/v1', clang / 'android_libc++/ndk/aarch64/include/c++/v1'):
        for path in folder.rglob('*'):
            if path.is_file():
                found['sysroot/usr/include/c++/v1/' + path.relative_to(folder).as_posix()] = path
    for name in LIBRARIES:
        found[f'sysroot/usr/lib/{ABI}/{API}/{name}'] = sysroot / f'usr/lib/{ABI}/{API}' / name
    for name in ('libc++_static.a', 'libc++abi.a'):
        found[f'sysroot/usr/lib/{ABI}/{name}'] = clang / 'android_libc++/ndk/aarch64/lib' / name
    for name in ('libclang_rt.builtins-aarch64-android.a', 'aarch64/libunwind.a'):
        found['clang/' + Path(name).name] = clang / 'lib/clang/19/lib/linux' / name
    for path in (sdl / 'include').rglob('*'):
        if path.is_file():
            found['sdl/include/' + path.relative_to(sdl / 'include').as_posix()] = path
    found['sdl/lib/libSDL2.so'] = sdl / 'lib/libSDL2.so'
    found['licences/android.txt'], found['licences/clang.txt'] = sysroot / 'NOTICE', clang / 'NOTICE'
    found['licences/SDL2.txt'], found['licences/start-files-and-SDL2-parts.md'] = source / 'LICENSE.txt', HERE.parents[2] / 'licenses/android.md'
    out = {name: path.read_bytes() for name, path in found.items()}
    out['licences/kernel-headers.txt'] = kernel_terms(root, names, public / 'kernel').encode()
    return out


def main(public: Path, sdl: Path, source: Path, archive: Path) -> None:
    packed = files(public, sdl, source)
    note = f'''Retro-Anvil Android kit {KIT}: what Retro-Recomp needs to make a game for its Android app, beside its own compiler. No program. Not made nor endorsed by Google.

sysroot  Android's C library for 64-bit ARM, API {API}: headers, start files, and the names its libraries have. {SITE}prebuilts/ndk, tag ndk-r{NDK_VERSION}
         Its terms (BSD, MIT, ISC, Apache-2.0...): licences/android.txt. The kernel's headers among them: licences/kernel-headers.txt
         The C++ library, libc++ (Apache-2.0 with LLVM exceptions). {SITE}prebuilts/clang/host/linux-x86, tag ndk-r{NDK_VERSION}: licences/clang.txt
clang    The compiler's own runtime, compiler-rt and libunwind: from the same place, under the same terms.
sdl      SDL2 (zlib licence), built by arm64/android/build_sdl.sh of Retro-Recomp: licences/SDL2.txt, licences/start-files-and-SDL2-parts.md

licences/clang.txt is the notice of the whole compiler: the GPL and LGPL texts in it are those of tools that are not here.
'''
    packed['android-kit.txt'] = note.encode()
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as out:
        for name, data in sorted(packed.items()):
            entry = zipfile.ZipInfo('android-kit/' + name, (2026, 1, 1, 0, 0, 0))
            entry.compress_type, entry.external_attr, entry.create_system = zipfile.ZIP_DEFLATED, 0o644 << 16, 3
            out.writestr(entry, data)
    lower = [name.casefold() for name in packed]
    assert len(set(lower)) == len(lower), 'two names differ by their capitals alone: Windows cannot hold both'
    print(archive.name, len(packed), 'files,', archive.stat().st_size, 'bytes, sha256', hashlib.sha256(archive.read_bytes()).hexdigest())


if __name__ == '__main__':
    main(*(Path(name) for name in sys.argv[1:5]))
