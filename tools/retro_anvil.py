"""Build Retro-Anvil's release archives (docs/BUILDING.md#retro-anvil), the recipe the converter's pins come from.

    linux    (on Linux x86-64, in WSL Debian 13 for the release): retro-anvil-<kit>-linux-x86_64.tar.xz
             python3 tools/retro_anvil.py linux --sdl <SDL source at core.SDL_REV> --cache <download folder> --out <folder>
    windows  (on Windows, with the portable llvm-mingw installed): retro-anvil-sdl-<kit>-windows-x86_64.zip
             python tools/retro_anvil.py windows --sdl <SDL source at core.SDL_REV> --out <folder>

Every upstream archive is pinned below by size and SHA-256 (official sources only: ziglang.org, Kitware's and ninja-build's
GitHub releases) and checked before use. SDL is configured and compiled by the converter's own `core.ensure_sdl`, with the
kit's compiler, so the prebuilt library is the one a conversion would build for the same `platforms.sdl_install_key`.
The archives are written in a fixed order with fixed owners and times (SOURCE_DATE_EPOCH), so the same inputs give the
same bytes; the manifest records what went in, including the Debian header packages SDL was configured against.
After a build, copy the printed size and SHA-256 into retrorecomp/anvil.py.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import lzma
import os
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp import anvil, toolchain as windows_tools  # noqa: E402
from retrorecomp.anvil_git import load_sources  # noqa: E402

EPOCH = 1797292800                      # 15 December 2026 00:00 UTC: every file of the archives carries this time
# The versions come from where the converter declares them (anvil.py for the Linux kit, toolchain.py for the Windows tools, the
# sources file for SDL's release, from git's own description of the pinned commit); only the archives' sizes and SHA-256 are here.
ZIG_VERSION, CMAKE_VERSION, NINJA_VERSION = anvil.ZIG_VERSION, anvil.CMAKE_VERSION, anvil.NINJA_VERSION
LLVM_VERSION = '22.1.8'                 # the version of Zig's clang, whose compiler-rt and llvm-profdata the kit builds


def sdl_version() -> str:
    """SDL's release at core.SDL_REV, as git describes the pinned commit (assets/anvil-sources.json: release-2.32.10-0-g…)."""
    from retrorecomp.core import SDL_REV
    described = load_sources()['sources'][f'libsdl-org/SDL@{SDL_REV}']['describe']
    return described.removeprefix('release-').split('-', 1)[0]


SDL_VERSION = sdl_version()
ZIG = (f'https://ziglang.org/download/{ZIG_VERSION}/zig-x86_64-linux-{ZIG_VERSION}.tar.xz', 57411036,
       '3581863e3cbcfd0fce0efc682ce7e9e93da96668a977791d356a26d2a7e9b17a')
CMAKE = (f'https://github.com/Kitware/CMake/releases/download/v{CMAKE_VERSION}/cmake-{CMAKE_VERSION}-linux-x86_64.tar.gz', 64865570,
         'e5bb807f7728cb60cd8b27ebc97a2edb469b68655f21e844a600c3575b76f5bb')
NINJA = (f'https://github.com/ninja-build/ninja/releases/download/v{NINJA_VERSION}/ninja-linux.zip', 134040,
         '5749cbc4e668273514150a80e387a957f933c6ed3f5f11e03fb30955e2bbead6')
# LLVM at the version of Zig's clang: its compiler-rt builtins and profile runtime are built from it (no separate compiler-rt
# archive is published for 22.x). Only compiler-rt/ and cmake/ are unpacked.
LLVM_SOURCE = (f'https://github.com/llvm/llvm-project/releases/download/llvmorg-{LLVM_VERSION}/llvm-project-{LLVM_VERSION}.src.tar.xz',
               167061596, '922f1817a0df7b1489272d18134ee0087a8b068828f87ac63b9861b1a9965888')
BUILTINS = 'libclang_rt.builtins-x86_64.a'
# Zig's clang keeps frame pointers and writes debug information unless told otherwise; gcc at -O2/-O3 on x86-64 does neither.
# Given first, so that a project's own -g or -fno-omit-frame-pointer still wins.
DEFAULT_FLAGS = '-fomit-frame-pointer -g0'
PROFILE = 'libclang_rt.profile-x86_64.a'
# The Debian packages whose headers SDL is configured against and whose X11 headers a game includes (recorded, with their
# versions, in the manifest; their copyright files go into licenses/).
HEADER_PACKAGES = ('libx11-dev', 'x11proto-dev', 'libxext-dev', 'libxi-dev', 'libxfixes-dev', 'libxrandr-dev',
                   'libxcursor-dev', 'libxinerama-dev', 'libxss-dev', 'libxrender-dev', 'libwayland-dev', 'wayland-protocols',
                   'libxkbcommon-dev', 'libasound2-dev', 'libpulse-dev', 'libudev-dev', 'libdbus-1-dev', 'libdrm-dev',
                   'libgbm-dev', 'libegl-dev', 'libgles-dev', 'libgl-dev')
X11_HEADER_PACKAGES = ('libx11-dev', 'x11proto-dev', 'libxext-dev', 'libxi-dev', 'libxfixes-dev', 'libxrandr-dev',
                       'libxcursor-dev', 'libxinerama-dev', 'libxss-dev', 'libxrender-dev')


def fetch(pin: tuple, cache: Path) -> Path:
    url, size, digest = pin
    target = cache / url.rsplit('/', 1)[1]
    if not target.is_file() or target.stat().st_size != size:
        cache.mkdir(parents=True, exist_ok=True)
        print(f'download {url} ({size} bytes)')
        request = urllib.request.Request(url, headers={'User-Agent': 'Retro-Anvil recipe'})
        with urllib.request.urlopen(request, timeout=120) as response, target.open('wb') as out:
            shutil.copyfileobj(response, out, 1 << 20)
    found = hashlib.sha256(target.read_bytes()).hexdigest()
    if target.stat().st_size != size or found != digest:
        raise SystemExit(f'{target.name}: size or SHA-256 differs from the pin ({found})')
    return target


def unpack_tar(archive: Path, destination: Path, keep=lambda name: True) -> None:
    """Below the archive's single top folder."""
    with tarfile.open(archive) as package:
        for member in package.getmembers():
            name = member.name.split('/', 1)[1] if '/' in member.name else ''
            if not name or not keep(name):
                continue
            member.name = name
            package.extract(member, destination, filter='data')


# --------------------------------------------------------------------------- the programs of bin/

def wrapper(tool: str) -> str:
    """A compiler wrapper. The kit's number and Zig's version are written in it: ccache keys an object by the compiler's
    bytes (CCACHE_COMPILERCHECK=content), so another kit never reuses this one's objects.

    A link (no -c, -S, -E, -M, -MM) gets LLVM's compiler-rt builtins at its end: one function per archive member, no libc
    function. Without them a helper that only Zig's compiler_rt defines (libc++'s __divti3) pulled Zig's whole compiler_rt,
    a single object whose memcmp, bcmp, memcpy, memset and libm functions then replaced the glibc's in the program (measured:
    the Game Boy's validation 24 times slower in its byte-by-byte bcmp). A link with -fprofile-instr-generate also gets the
    profile runtime."""
    return f'''#!/bin/sh
# {anvil.NAME} {anvil.KIT}, zig {anvil.ZIG_VERSION}: {tool} for {anvil.ZIG_TARGET}, CPU {anvil.ZIG_CPU}.
here=$(dirname "$(readlink -f "$0")")
: "${{ZIG_GLOBAL_CACHE_DIR:=$here/../zig-cache}}"
export ZIG_GLOBAL_CACHE_DIR
link=1
profile=0
for argument in "$@"; do
  case "$argument" in
    -c|-S|-E|-M|-MM|-fsyntax-only|--version|-dumpversion|-dumpmachine|-print-*|--print-*|-'###') link=0 ;;
    -fprofile-instr-generate*|-fprofile-generate*) profile=1 ;;
  esac
done
[ $# -gt 0 ] || link=0
# An instrumented build writes its function names uncompressed: the kit's llvm-profdata is built without zlib, and Zig's clang
# would compress them otherwise (« profile uses zlib compression but the profile reader was built without zlib support »).
[ $profile = 1 ] && set -- -mllvm -enable-name-compression=false "$@"
# The recipe's SDL2 build only: the system's headers after Zig's own (X11, ALSA, Wayland... for SDL's checks; the C library's
# headers stay Zig's, glibc 2.28).
[ -n "$RETRO_ANVIL_SYSTEM_HEADERS" ] && set -- "$@" -idirafter /usr/include
if [ $link = 1 ]; then
  # As clang's own driver does: -u pulls the runtime that writes the counters at exit (Zig's driver adds neither).
  [ $profile = 1 ] && set -- "$@" -Wl,-u,__llvm_profile_runtime "$here/../lib/{PROFILE}"
  set -- "$@" "$here/../lib/{BUILTINS}"
fi
exec "$here/../zig/zig" {tool} -target {anvil.ZIG_TARGET} -mcpu={anvil.ZIG_CPU} {DEFAULT_FLAGS} "$@"
'''


TOOL = '''#!/bin/sh
# {name} {kit}, zig {zig}: `{tool}` through zig.
here=$(dirname "$(readlink -f "$0")")
: "${{ZIG_GLOBAL_CACHE_DIR:=$here/../zig-cache}}"
export ZIG_GLOBAL_CACHE_DIR
exec "$here/../zig/zig" {tool} "$@"
'''

# strip, as CMake post-build steps and scummvm_build call it: `strip [--strip-all|-s|--strip-debug] [-o out] file...`. The kit links
# every program stripped already (anvil.LINKER_FLAGS), and `zig objcopy --strip-all` answers « unimplemented » on these programs
# (Zig 0.17.1, the Game Boy and NES games), so strip has nothing left to do: it copies to -o when one is named, else leaves the
# file as it is.
STRIP = '''#!/bin/sh
# {name} {kit}, zig {zig}: strip. Programs are linked stripped already (-Wl,--strip-all): nothing left to remove.
out=""
files=""
while [ $# -gt 0 ]; do
  case "$1" in
    -o) out="$2"; shift 2 ;;
    -o*) out="${{1#-o}}"; shift ;;
    -*) shift ;;
    *) files="$1"; shift ;;
  esac
done
[ -n "$files" ] || {{ echo "strip: no file" >&2; exit 1; }}
[ -f "$files" ] || {{ echo "strip: $files: no such file" >&2; exit 1; }}
if [ -n "$out" ] && [ "$out" != "$files" ]; then cp -f "$files" "$out"; fi
exit 0
'''

PKG_CONFIG = '''#!/bin/sh
# {name} {kit}: pkg-config. The system's when there is one (a build that looks for system libraries, SDL2's own build above
# all, finds them as before); else no package: the kit carries what a conversion needs.
here=$(dirname "$(readlink -f "$0")")
IFS=:
for folder in $PATH; do
  [ -n "$folder" ] || continue
  [ "$(readlink -f "$folder")" = "$here" ] && continue
  if [ -x "$folder/pkg-config" ]; then unset IFS; exec "$folder/pkg-config" "$@"; fi
done
unset IFS
case "$1" in
  --version) echo "0.29.2" ; exit 0 ;;
esac
echo "{name}: pkg-config finds no system package (the kit carries what a conversion needs)" >&2
exit 1
'''


def write_programs(kit: Path) -> None:
    bin_folder = kit / 'bin'
    bin_folder.mkdir(parents=True, exist_ok=True)
    values = dict(name=anvil.NAME, kit=anvil.KIT, zig=anvil.ZIG_VERSION)
    texts = {'cc': wrapper('cc'), 'c++': wrapper('c++'), 'ar': TOOL.format(tool='ar', **values),
             'ranlib': TOOL.format(tool='ranlib', **values), 'strip': STRIP.format(**values),
             'pkg-config': PKG_CONFIG.format(**values)}
    for name, text in texts.items():
        (bin_folder / name).write_text(text, encoding='utf-8', newline='\n')
    for name, target in (('cmake', '../cmake/bin/cmake'), ('ninja', '../ninja/ninja')):
        link = bin_folder / name
        if link.is_symlink() or link.exists():
            link.unlink()
        link.symlink_to(target)
    anvil.write_git_front(kit)
    for path in [*bin_folder.iterdir(), kit / anvil.GIT_FRONT / 'git']:
        if not path.is_symlink():
            path.chmod(0o755)


# --------------------------------------------------------------------------- LLVM's compiler-rt, built by the kit itself

def build_compiler_rt(kit: Path, archive: Path, work: Path) -> None:
    """compiler-rt's builtins (LLVM_VERSION) and profile runtime for x86_64-linux-gnu, compiled by the kit's own Zig, into kit/lib."""
    source = work / 'llvm'
    shutil.rmtree(source, ignore_errors=True)
    unpack_tar(archive, source, keep=lambda name: name.startswith(('compiler-rt/', 'cmake/', 'llvm/cmake/')))
    build = work / 'compiler-rt-build'
    shutil.rmtree(build, ignore_errors=True)
    tools = kit / 'bin'
    # No debug information and no folder of this machine in the objects: two builds in two folders give the same archive.
    fixed = f'-g0 -fomit-frame-pointer -ffile-prefix-map={work.as_posix()}=work'
    # The wrappers would add the builtins being built to these links: CMake's own checks compile with the bare compiler.
    configure = [str(tools / 'cmake'), '-S', str(source / 'compiler-rt'), '-B', str(build), '-G', 'Ninja',
                 '-DCMAKE_BUILD_TYPE=Release', f'-DCMAKE_MAKE_PROGRAM={(tools / "ninja").as_posix()}',
                 f'-DCMAKE_C_COMPILER={(kit / "zig" / "zig").as_posix()}', '-DCMAKE_C_COMPILER_ARG1=cc',
                 f'-DCMAKE_CXX_COMPILER={(kit / "zig" / "zig").as_posix()}', '-DCMAKE_CXX_COMPILER_ARG1=c++',
                 f'-DCMAKE_ASM_COMPILER={(kit / "zig" / "zig").as_posix()}', '-DCMAKE_ASM_COMPILER_ARG1=cc',
                 f'-DCMAKE_C_FLAGS=-target {anvil.ZIG_TARGET} -mcpu={anvil.ZIG_CPU} {fixed}',
                 f'-DCMAKE_CXX_FLAGS=-target {anvil.ZIG_TARGET} -mcpu={anvil.ZIG_CPU} {fixed}',
                 f'-DCMAKE_ASM_FLAGS=-target {anvil.ZIG_TARGET} -mcpu={anvil.ZIG_CPU} {fixed}',
                 f'-DCMAKE_AR={(tools / "ar").as_posix()}', f'-DCMAKE_RANLIB={(tools / "ranlib").as_posix()}',
                 '-DCMAKE_C_COMPILER_TARGET=x86_64-linux-gnu', '-DCMAKE_CXX_COMPILER_TARGET=x86_64-linux-gnu',
                 '-DCMAKE_ASM_COMPILER_TARGET=x86_64-linux-gnu',
                 '-DCOMPILER_RT_DEFAULT_TARGET_ONLY=ON', '-DCOMPILER_RT_BUILD_BUILTINS=ON', '-DCOMPILER_RT_BUILD_PROFILE=ON',
                 '-DCOMPILER_RT_BUILD_SANITIZERS=OFF', '-DCOMPILER_RT_BUILD_XRAY=OFF', '-DCOMPILER_RT_BUILD_LIBFUZZER=OFF',
                 '-DCOMPILER_RT_BUILD_MEMPROF=OFF', '-DCOMPILER_RT_BUILD_ORC=OFF', '-DCOMPILER_RT_BUILD_CTX_PROFILE=OFF',
                 '-DCOMPILER_RT_BUILD_GWP_ASAN=OFF', '-DCOMPILER_RT_INCLUDE_TESTS=OFF', '-DCOMPILER_RT_USE_LIBCXX=OFF',
                 '-DCOMPILER_RT_BUILTINS_HIDE_SYMBOLS=ON', '-DLLVM_ENABLE_PER_TARGET_RUNTIME_DIR=OFF',
                 '-DCMAKE_C_FLAGS_RELEASE=-O2']
    env = {**os.environ, 'ZIG_GLOBAL_CACHE_DIR': str(kit / 'zig-cache')}
    for command in (configure, [str(tools / 'cmake'), '--build', str(build)]):
        result = subprocess.run(command, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if result.returncode:
            raise SystemExit(f'compiler-rt: {Path(command[0]).name} failed:\n{result.stdout[-4000:]}')
    (kit / 'lib').mkdir(exist_ok=True)
    for name in (BUILTINS, PROFILE):
        found = next(build.rglob(name), None)
        if found is None:
            raise SystemExit(f'compiler-rt: {name} was not built')
        shutil.copyfile(found, kit / 'lib' / name)
    shutil.copyfile(source / 'compiler-rt' / 'LICENSE.TXT', kit / 'licenses' / 'compiler-rt.LICENSE.txt')


def build_llvm_profdata(kit: Path, archive: Path, work: Path) -> None:
    """llvm-profdata at LLVM_VERSION (the version of Zig's clang, whose profiles it merges), built from the LLVM source by the kit itself
    (its wrappers, so libc++ and the builtins are the kit's and the program needs only the glibc), into kit/bin."""
    source = work / 'llvm-tools'
    shutil.rmtree(source, ignore_errors=True)
    unpack_tar(archive, source, keep=lambda name: name.startswith(('llvm/', 'cmake/', 'third-party/'))
               and not name.startswith(('llvm/test/', 'llvm/unittests/', 'llvm/docs/', 'llvm/benchmarks/', 'third-party/benchmark/',
                                        'third-party/unittest/')))
    build = work / 'llvm-build'
    shutil.rmtree(build, ignore_errors=True)
    tools = kit / 'bin'
    fixed = f'-g0 -ffile-prefix-map={work.as_posix()}=work'
    configure = [str(tools / 'cmake'), '-S', str(source / 'llvm'), '-B', str(build), '-G', 'Ninja', '-DCMAKE_BUILD_TYPE=Release',
                 *anvil.cmake_arguments(tools), f'-DCMAKE_C_FLAGS={fixed}', f'-DCMAKE_CXX_FLAGS={fixed}',
                 '-DLLVM_TARGETS_TO_BUILD=', '-DLLVM_ENABLE_PROJECTS=', '-DLLVM_ENABLE_RUNTIMES=',
                 '-DLLVM_INCLUDE_TESTS=OFF', '-DLLVM_INCLUDE_BENCHMARKS=OFF', '-DLLVM_INCLUDE_EXAMPLES=OFF',
                 '-DLLVM_INCLUDE_DOCS=OFF', '-DLLVM_BUILD_TESTS=OFF', '-DLLVM_ENABLE_ASSERTIONS=OFF', '-DLLVM_ENABLE_BINDINGS=OFF',
                 '-DLLVM_ENABLE_ZLIB=OFF', '-DLLVM_ENABLE_ZSTD=OFF', '-DLLVM_ENABLE_LIBXML2=OFF', '-DLLVM_ENABLE_LIBEDIT=OFF',
                 '-DLLVM_ENABLE_LIBPFM=OFF', '-DLLVM_ENABLE_CURL=OFF', '-DLLVM_ENABLE_HTTPLIB=OFF', '-DLLVM_ENABLE_TERMINFO=OFF',
                 '-DLLVM_ENABLE_Z3_SOLVER=OFF', '-DLLVM_ENABLE_LLD=OFF', '-DLLVM_USE_LINKER=', '-DLLVM_ENABLE_PER_TARGET_RUNTIME_DIR=OFF']
    env = {**os.environ, 'ZIG_GLOBAL_CACHE_DIR': str(kit / 'zig-cache')}
    for command in (configure, [str(tools / 'cmake'), '--build', str(build), '--target', 'llvm-profdata']):
        result = subprocess.run(command, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if result.returncode:
            raise SystemExit(f'llvm-profdata: {Path(command[0]).name} failed:\n{result.stdout[-4000:]}')
    program = build / 'bin' / 'llvm-profdata'
    shutil.copyfile(program, tools / 'llvm-profdata')
    (tools / 'llvm-profdata').chmod(0o755)
    shutil.copyfile(source / 'llvm' / 'LICENSE.TXT', kit / 'licenses' / 'llvm.LICENSE.txt')
    version = subprocess.run([str(tools / 'llvm-profdata'), '--version'], capture_output=True, text=True).stdout
    if LLVM_VERSION not in version:
        raise SystemExit(f'llvm-profdata: unexpected version: {version.strip()[:200]}')


def check_profile_round_trip(kit: Path, work: Path) -> None:
    """A program instrumented by the kit's clang writes its counters, the kit's llvm-profdata merges them, and the same program
    built with the profile compiles without a warning about an unreadable profile: the three versions agree."""
    source = work / 'pgo.c'
    source.write_text('#include <stdio.h>\nstatic int f(int x){return x%3?x*7:x/2;}\n'
                      'int main(int c,char**v){long s=0;for(int i=0;i<100000;i++)s+=f(i+c);printf("%ld\\n",s);return 0;}\n',
                      encoding='ascii')
    env = {**os.environ, 'ZIG_GLOBAL_CACHE_DIR': str(kit / 'zig-cache'), 'LLVM_PROFILE_FILE': str(work / 'pgo-%p.profraw')}
    subprocess.run([str(kit / 'bin' / 'cc'), '-O2', '-fprofile-instr-generate', str(source), '-o', str(work / 'pgo-gen')],
                   env=env, check=True)
    subprocess.run([str(work / 'pgo-gen')], env=env, check=True, stdout=subprocess.DEVNULL)
    raw = sorted(work.glob('pgo-*.profraw'))
    if not raw:
        raise SystemExit('profile runtime: the instrumented program wrote no counters')
    subprocess.run([str(kit / 'bin' / 'llvm-profdata'), 'merge', '-o', str(work / 'pgo.profdata'), *map(str, raw)], env=env, check=True)
    built = subprocess.run([str(kit / 'bin' / 'cc'), '-O2', f'-fprofile-instr-use={work / "pgo.profdata"}', '-Werror=profile-instr-unprofiled',
                            str(source), '-o', str(work / 'pgo-use')], env=env, capture_output=True, text=True)
    if built.returncode or 'warning' in built.stderr:
        raise SystemExit(f'profile: the merged profile was not taken: {built.stderr.strip()[:400]}')


def check_no_libc_override(kit: Path, work: Path) -> None:
    """A C++ program that needs __divti3 (libc++'s to_chars of a 128-bit value) and uses memcmp and sin: the program must
    import memcmp and sin from the glibc, never carry a copy (Zig's compiler_rt)."""
    source = work / 'override.cpp'
    source.write_text('#include <charconv>\n#include <cstring>\n#include <cmath>\n#include <cstdio>\n'
                      'int main(int c, char **v) { char b[64]; __int128 x = (__int128)c << 70;'
                      ' auto r = std::to_chars(b, b + 64, x); *r.ptr = 0;'
                      ' std::printf("%s %d %.17g\\n", b, std::memcmp(b, v[0], (unsigned)c + 1), std::sin(c * 0.5)); return 0; }\n',
                      encoding='ascii')
    program = work / 'override'
    env = {**os.environ, 'ZIG_GLOBAL_CACHE_DIR': str(kit / 'zig-cache')}
    subprocess.run([str(kit / 'bin' / 'c++'), '-O2', str(source), '-o', str(program)], env=env, check=True)
    symbols = subprocess.run(['nm', str(program)], capture_output=True, text=True, check=True).stdout
    imported = subprocess.run(['nm', '-D', '--undefined-only', str(program)], capture_output=True, text=True, check=True).stdout
    copies = [line.split()[-1] for line in symbols.splitlines() if line.split()[-1].startswith('compiler_rt.')]
    if copies or ' memcmp' not in imported.replace('@', ' ') or ' sin' not in imported.replace('@', ' '):
        raise SystemExit(f'Zig compiler_rt still in the program: {copies[:8]}; imported: {imported.split()[:20]}')
    subprocess.run([str(program)], check=True, stdout=subprocess.DEVNULL)


# --------------------------------------------------------------------------- SDL2 with the converter's own build

def build_sdl(kit_parent: Path, kind: str, sdl_source: Path, work: Path) -> tuple[Path, str]:
    """core.ensure_sdl with the kit as the active toolchain; (install prefix, its sdl_install_key)."""
    from retrorecomp import core, platforms, toolchain
    toolchain.tools_directory = lambda: kit_parent
    toolchain.active = lambda: kind
    if kind == toolchain.ANVIL:
        anvil.prepare_path()
        os.environ['RETRO_ANVIL_SYSTEM_HEADERS'] = '1'
        # CMake learns the multiarch library folder from gcc's implicit link folders, not from Zig: SDL's checks for X11 and ALSA
        # find their libraries there (SDL loads them when a game starts; nothing links them).
        os.environ['CMAKE_LIBRARY_PATH'] = '/usr/lib/x86_64-linux-gnu'
        toolchain.select = lambda: toolchain.Selection(toolchain.ANVIL, anvil.cmake(), 'Ninja')
        cmake = anvil.cmake()
    else:
        cmake = toolchain.select().cmake
    source = work / 'SDL'
    if source.exists():
        shutil.rmtree(source)
    # With its .git: SDL's CMake writes `git describe` into the library (SDL_REVISION); without it, git would describe the
    # repository around the copy instead (measured: « SDL-v1.15.1-1-gd36b5ddf2 », the converter's own tag).
    shutil.copytree(sdl_source, source, ignore=shutil.ignore_patterns('build-*', 'install*', 'aside-*'))
    key = platforms.sdl_install_key()
    prefix = work / 'install'
    core.ensure_sdl(cmake, 'Ninja', source, prefix, work / 'sdl.log', emit=print)
    os.environ.pop('RETRO_ANVIL_SYSTEM_HEADERS', None)
    os.environ.pop('CMAKE_LIBRARY_PATH', None)
    (prefix / platforms.SDL_INSTALL_MARKER).unlink()
    if kind == toolchain.ANVIL:
        # The prebuilt SDL2 loads every display and sound back end the build system has headers for: a missing one would be a
        # game that cannot open a Wayland window or play through PulseAudio (found 15 December 2026: kit 1's SDL had neither,
        # its pkg-config hiding the system's from SDL's CMake).
        config = (prefix / 'include' / 'SDL2' / 'SDL_config.h').read_text(encoding='utf-8')
        wanted = ('SDL_VIDEO_DRIVER_X11', 'SDL_VIDEO_DRIVER_X11_XINPUT2', 'SDL_VIDEO_DRIVER_WAYLAND', 'SDL_VIDEO_DRIVER_KMSDRM',
                  'SDL_AUDIO_DRIVER_ALSA', 'SDL_AUDIO_DRIVER_PULSEAUDIO', 'SDL_VIDEO_OPENGL', 'SDL_VIDEO_OPENGL_ES2',
                  'SDL_VIDEO_VULKAN', 'SDL_USE_IME', 'HAVE_LIBUDEV_H', 'HAVE_DBUS_DBUS_H')
        missing = [name for name in wanted if f'#define {name} 1' not in config]
        if missing:
            raise SystemExit('SDL2 was configured without: ' + ', '.join(missing))
    (prefix / anvil.SDL_MANIFEST).write_text(json.dumps({'sdl_install_key': key, 'sdl_revision': core.SDL_REV}, indent=1),
                                             encoding='utf-8')
    shutil.copyfile(source / 'LICENSE.txt', prefix / 'LICENSE-SDL2.txt')
    # The pkg-config file names its own folder instead of the recipe's (scummvm_build reads its Libs.private).
    for pc in (prefix / 'lib' / 'pkgconfig').glob('*.pc'):
        lines = pc.read_text(encoding='utf-8').splitlines()
        pc.write_text('\n'.join('prefix=${pcfiledir}/../..' if line.startswith('prefix=') else line for line in lines) + '\n',
                      encoding='utf-8', newline='\n')
    return prefix, key


def is_notice(name: str) -> bool:
    """A licence or copyright file of an upstream archive (kept when the rest of its folder is left out)."""
    leaf = name.rsplit('/', 1)[-1].lower()
    return name.startswith('doc/') and any(word in leaf for word in ('copyright', 'license', 'licence', 'copying', 'notice'))


def write_ninja_licence(target: Path, llvm_licence: Path) -> None:
    """Ninja's licence is the Apache License 2.0 (its archive holds the program only): the full text, as LLVM's licence file carries
    it before its LLVM exceptions."""
    text = llvm_licence.read_text(encoding='utf-8')
    start = text.index('                                 Apache License')
    end = text.index('---- LLVM Exceptions to the Apache 2.0 License ----')
    target.write_text(f'Ninja {NINJA_VERSION} (https://github.com/ninja-build/ninja) is licensed under the Apache License, Version 2.0.\n'
                      'Its text follows.\n\n' + text[start:end].rstrip() + '\n', encoding='utf-8', newline='\n')


# Every component of the Linux archive, its licence and where its text is (licenses/README.md).
LINUX_NOTICES = (
    (f'Zig {ZIG_VERSION} (zig/): the compiler driver, with LLVM, clang and lld', 'MIT; LLVM Apache-2.0 with LLVM exceptions', 'zig.LICENSE, llvm.LICENSE.txt'),
    ("Zig's lib/ (libc++, libc++abi, libunwind, glibc and kernel headers, musl...)", 'each folder\'s own licence', 'zig/lib/**/LICENSE*'),
    (f'CMake {CMAKE_VERSION} (cmake/) and the libraries it carries', 'BSD-3-Clause and each library\'s terms', 'cmake/'),
    (f'Ninja {NINJA_VERSION} (ninja/)', 'Apache-2.0', 'ninja.COPYING'),
    (f'LLVM compiler-rt {LLVM_VERSION} builtins and profile runtime (lib/)', 'Apache-2.0 with LLVM exceptions', 'compiler-rt.LICENSE.txt'),
    (f'llvm-profdata {LLVM_VERSION} (bin/llvm-profdata)', 'Apache-2.0 with LLVM exceptions', 'llvm.LICENSE.txt'),
    (f'SDL2 {SDL_VERSION} (sdl/)', 'zlib', 'SDL2.LICENSE.txt'),
    ('X11 headers (sdl/include/X11/)', 'MIT/X11 terms of each package', '*.copyright'),
    ("Retro-Anvil's own scripts (bin/cc, c++, ar, ranlib, strip, pkg-config; git-front/git)", 'MIT', 'retro-anvil.LICENSE'),
)


def write_licence_index(licenses: Path, rows) -> None:
    lines = ['# Licences of this archive', '', 'Retro-Anvil, the build kit of Retro-Recomp (https://github.com/ArthurReboulSalze/RetroRecomp).',
             'Nothing of it is part of a game except what a build links into it.', '',
             '| Component | Licence | Text |', '|---|---|---|']
    lines += [f'| {component} | {licence} | {text} |' for component, licence, text in rows]
    (licenses / 'README.md').write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')


def add_windows_notices(prefix: Path) -> None:
    """The Windows SDL2 archive's notices: SDL2's licence (already in it) and an index naming what built it."""
    (prefix / 'NOTICE.md').write_text(
        '# Retro-Anvil: prebuilt SDL2 for Windows x64\n\n'
        f'SDL2 {SDL_VERSION} (libsdl-org/SDL at core.SDL_REV), built static by the Retro-Anvil recipe (tools/retro_anvil.py of\n'
        f'https://github.com/ArthurReboulSalze/RetroRecomp) with llvm-mingw {windows_tools.LLVM_MINGW_VERSION}, '
        f'CMake {windows_tools.CMAKE_VERSION} and Ninja {windows_tools.NINJA_VERSION}.\n\n'
        '| Component | Licence | Text |\n|---|---|---|\n'
        f'| SDL2 {SDL_VERSION} (include/, lib/, cmake/) | zlib | LICENSE-SDL2.txt |\n'
        '| The recipe that built it | MIT | https://github.com/ArthurReboulSalze/RetroRecomp/blob/main/LICENSE |\n\n'
        'Nothing of llvm-mingw, CMake or Ninja is in this archive.\n', encoding='utf-8', newline='\n')


def debian_versions(packages) -> dict:
    """{package: version}, or 'absent' for a package this system does not have."""
    versions = {}
    for package in packages:
        result = subprocess.run(['dpkg-query', '-W', '-f', '${Version}', package], capture_output=True, text=True)
        versions[package] = result.stdout.strip() if result.returncode == 0 and result.stdout.strip() else 'absent'
    return versions


def copy_x11_headers(destination: Path, licenses: Path) -> None:
    """The X11 headers a game includes (SDL_syswm.h, the two-mice code's XInput2), from the packages that own them."""
    listed = []
    for package in X11_HEADER_PACKAGES:                     # a package this system lacks is left out (the manifest says which)
        result = subprocess.run(['dpkg-query', '-L', package], capture_output=True, text=True)
        listed += result.stdout.splitlines() if result.returncode == 0 else []
    for line in sorted(set(listed)):
        path = Path(line)
        if line.startswith('/usr/include/X11/') and path.is_file():
            target = destination / path.relative_to('/usr/include')
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
    for package in X11_HEADER_PACKAGES:
        copyright_file = Path('/usr/share/doc') / package / 'copyright'
        if copyright_file.is_file():
            shutil.copyfile(copyright_file, licenses / f'{package}.copyright')


# --------------------------------------------------------------------------- deterministic archives

def _normalised(info: tarfile.TarInfo) -> tarfile.TarInfo:
    info.uid = info.gid = 0
    info.uname = info.gname = ''
    info.mtime = EPOCH
    if info.isfile():
        info.mode = 0o755 if info.mode & 0o111 else 0o644
    elif info.isdir():
        info.mode = 0o755
    return info


def pack_tar_xz(folder: Path, top: str, target: Path) -> None:
    entries = sorted(folder.rglob('*'), key=lambda path: path.relative_to(folder).as_posix())
    with lzma.open(target, 'wb', preset=9 | lzma.PRESET_EXTREME) as stream, \
            tarfile.open(fileobj=stream, mode='w', format=tarfile.PAX_FORMAT) as archive:
        archive.addfile(_normalised(archive.gettarinfo(str(folder), top)))
        for path in entries:
            info = _normalised(archive.gettarinfo(str(path), f'{top}/{path.relative_to(folder).as_posix()}'))
            if info.isfile():
                with path.open('rb') as data:
                    archive.addfile(info, data)
            else:
                archive.addfile(info)


def pack_zip(folder: Path, target: Path) -> None:
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(folder.rglob('*'), key=lambda item: item.relative_to(folder).as_posix()):
            if path.is_file():
                info = zipfile.ZipInfo(path.relative_to(folder).as_posix(), date_time=(2026, 12, 15, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                archive.writestr(info, path.read_bytes())


def describe(target: Path) -> dict:
    return {'file': target.name, 'bytes': target.stat().st_size, 'sha256': hashlib.sha256(target.read_bytes()).hexdigest()}


# --------------------------------------------------------------------------- the two recipes

def linux(arguments) -> dict:
    from retrorecomp import toolchain
    work = arguments.out / 'work-linux'
    shutil.rmtree(work, ignore_errors=True)
    kit_parent = work / 'tools'
    kit = kit_parent / f'retro-anvil-{anvil.KIT}'
    licenses = kit / 'licenses'
    licenses.mkdir(parents=True)
    zig, cmake, ninja, llvm = (fetch(pin, arguments.cache) for pin in (ZIG, CMAKE, NINJA, LLVM_SOURCE))
    unpack_tar(zig, kit / 'zig')
    unpack_tar(cmake, kit / 'cmake', keep=lambda name: is_notice(name) or not name.startswith(('doc/', 'man/', 'share/vim', 'share/emacs',
                                                                             'share/bash-completion', 'share/aclocal'))
               and '/Help/' not in name
               and name not in ('bin/cmake-gui', 'bin/ccmake', 'bin/cpack', 'bin/ctest'))
    with zipfile.ZipFile(ninja) as package:
        (kit / 'ninja').mkdir()
        (kit / 'ninja' / 'ninja').write_bytes(package.read('ninja'))
    (kit / 'ninja' / 'ninja').chmod(0o755)
    shutil.copyfile(kit / 'zig' / 'LICENSE', licenses / 'zig.LICENSE')
    for notice in sorted((kit / 'cmake' / 'doc').rglob('*')):       # CMake's notice and those of the libraries it carries
        if notice.is_file():
            target = licenses / 'cmake' / notice.relative_to(kit / 'cmake' / 'doc')
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(notice, target)
    shutil.copyfile(ROOT / 'LICENSE', licenses / 'retro-anvil.LICENSE')     # the kit's own scripts (bin/, git-front/): MIT
    write_programs(kit)
    build_compiler_rt(kit, llvm, work)
    write_ninja_licence(licenses / 'ninja.COPYING', licenses / 'compiler-rt.LICENSE.txt')
    check_no_libc_override(kit, work)
    build_llvm_profdata(kit, llvm, work)
    check_profile_round_trip(kit, work)
    manifest = {'kit': anvil.KIT, 'name': anvil.NAME, 'glibc': anvil.GLIBC, 'zig_target': anvil.ZIG_TARGET,
                'zig_cpu': anvil.ZIG_CPU, 'zig': anvil.ZIG_VERSION, 'cmake': anvil.CMAKE_VERSION, 'ninja': anvil.NINJA_VERSION,
                'compiler_rt': LLVM_VERSION, 'llvm_profdata': LLVM_VERSION, 'inputs': {Path(pin[0]).name: pin[2] for pin in (ZIG, CMAKE, NINJA, LLVM_SOURCE)}}
    (kit / anvil.MANIFEST).write_text(json.dumps(manifest, indent=1), encoding='utf-8')
    prefix, key = build_sdl(kit_parent, toolchain.ANVIL, arguments.sdl, work / 'sdl')
    shutil.copytree(prefix, kit / 'sdl', symlinks=True)
    shutil.copyfile(prefix / 'LICENSE-SDL2.txt', licenses / 'SDL2.LICENSE.txt')
    copy_x11_headers(kit / 'sdl' / 'include', licenses)
    manifest.update(sdl_install_key=key, header_packages=debian_versions(HEADER_PACKAGES))
    (kit / anvil.MANIFEST).write_text(json.dumps(manifest, indent=1), encoding='utf-8')
    write_licence_index(licenses, LINUX_NOTICES)
    if not anvil.installed(kit):
        raise SystemExit('the kit is incomplete: ' + ', '.join(name for name in anvil.LINUX_PROGRAMS if not (kit / name).exists()))
    from retrorecomp.updater import _verify_linux_kit
    _verify_linux_kit(kit)
    shutil.rmtree(kit / 'zig-cache', ignore_errors=True)        # made by the check; each installation makes its own
    target = arguments.out / anvil.LINUX_ASSET
    pack_tar_xz(kit, f'retro-anvil-{anvil.KIT}', target)
    installed = sum(path.stat().st_size for path in kit.rglob('*') if path.is_file() and not path.is_symlink())
    return {**describe(target), 'installed_bytes': installed, 'sdl_install_key': key}


def windows(arguments) -> dict:
    from retrorecomp import toolchain
    if not toolchain.portable_installed():
        raise SystemExit('the portable llvm-mingw, CMake and Ninja must be installed (the converter installs them)')
    work = arguments.out / 'work-windows'
    shutil.rmtree(work, ignore_errors=True)
    prefix, key = build_sdl(toolchain.tools_directory(), toolchain.LLVM, arguments.sdl, work)
    add_windows_notices(prefix)
    target = arguments.out / anvil.WINDOWS_SDL_ASSET
    pack_zip(prefix, target)
    return {**describe(target), 'sdl_install_key': key}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('system', choices=('linux', 'windows'))
    parser.add_argument('--sdl', type=Path, required=True, help='the SDL2 source tree at core.SDL_REV')
    parser.add_argument('--cache', type=Path, default=Path('retro-anvil-downloads'),
                        help='where the pinned downloads are kept (default: retro-anvil-downloads in the current folder)')
    parser.add_argument('--out', type=Path, default=Path('retro-anvil-out'),
                        help='where the archive is written (default: retro-anvil-out in the current folder)')
    arguments = parser.parse_args()
    arguments.out = arguments.out.resolve()
    arguments.out.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault('SOURCE_DATE_EPOCH', str(EPOCH))
    result = (linux if arguments.system == 'linux' else windows)(arguments)
    print(json.dumps(result, indent=1))
    (arguments.out / f'{arguments.system}.json').write_text(json.dumps(result, indent=1), encoding='utf-8')
    return 0


if __name__ == '__main__':
    sys.exit(main())
