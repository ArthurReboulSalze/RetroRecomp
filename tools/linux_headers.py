"""The headers a Linux build asks for, held against those Retro-Anvil's Linux kit gives (tests/test_linux_headers.py).

    python -B tools/linux_headers.py --write <folder of the Linux kit>     the kit's header names -> tests/anvil_kit_headers.txt

A player's PC compiles with the kit alone, which holds the C and C++ libraries' headers, Linux's, SDL2's and X11's, and none of the system's: a
header that only a development package has (<GL/gl.h>, Nintendo 64, December 2026) stops every conversion there, and none here, where a
Windows compiler or a full Debian has it. The compiler's own preprocessor reads each source as on Linux, on any computer: no Linux header is
needed, a header it does not find is named (-M -MG) and the build goes on.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

LIST = ROOT / 'tests' / 'anvil_kit_headers.txt'
# The folders the kit's wrappers search (zig cc -v for x86_64-linux-gnu), then the prebuilt SDL2's as CMake gives them.
FOLDERS = ('zig/lib/libcxx/include', 'zig/lib/libcxxabi/include', 'zig/lib/include', 'zig/lib/libc/include/x86-linux-gnu',
           'zig/lib/libc/include/generic-glibc', 'zig/lib/libc/include/x86-linux-any', 'zig/lib/libc/include/any-linux-any',
           'zig/lib/libunwind/include', 'sdl/include/SDL2', 'sdl/include')
PRIVATE = re.compile(r'(^|/)__|^(bits|ppc_wrappers|llvm_libc_wrappers|openmp_wrappers)/')      # no source names these itself
BRACKETS = re.compile(r'^\s*#\s*include\s*<([^>]+)>', re.M)


def headers_of(kit: Path) -> list[str]:
    names = {path.relative_to(kit / folder).as_posix() for folder in FOLDERS for path in (kit / folder).rglob('*') if path.is_file()}
    return sorted(name for name in names if not PRIVATE.search(name) and (name.endswith('.h') or '.' not in name))


def write_list(kit: Path) -> int:
    """One line for each folder: its name, a colon, its headers."""
    number = json.loads((kit / 'retro-anvil.json').read_text(encoding='utf-8'))['kit']
    folders: dict[str, list[str]] = {}
    for name in headers_of(kit):
        folder, _, file = name.rpartition('/')
        folders.setdefault(folder, []).append(file)
    lines = [f'kit {number}', *(f'{folder}: {" ".join(files)}' for folder, files in sorted(folders.items()))]
    LIST.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
    return sum(map(len, folders.values()))


def kit_headers() -> tuple[int, frozenset[str]]:
    """(the kit's version, the names an #include finds in it)."""
    first, *lines = LIST.read_text(encoding='utf-8').splitlines()
    names = set()
    for line in lines:
        folder, _, files = line.partition(': ')
        names.update(f'{folder}/{file}' if folder else file for file in files.split())
    return int(first.split()[1]), frozenset(names)


def compiler() -> list[str] | None:
    """A compiler that reads a source as on Linux without its headers: the pinned clang on Windows, the system's on Linux."""
    if os.name == 'nt':
        from retrorecomp.toolchain import tools_directory
        clang = tools_directory() / 'llvm-mingw/bin/clang.exe'
        return [str(clang), '--target=x86_64-linux-gnu', '-nostdlibinc', '-nostdinc++'] if clang.is_file() else None
    found = shutil.which('clang') or shutil.which('gcc') or shutil.which('cc')
    # GCC names no missing header when it has no folder at all to search: it gets one that holds none.
    return [found, '-nostdinc', '-idirafter', str(ROOT / 'docs')] if found and sys.platform.startswith('linux') else None


def not_found(command: list[str], source: Path, arguments=()) -> set[str]:
    """The headers `source` and the ones it includes ask for on Linux that are no file where they are searched."""
    done = subprocess.run([*command, *arguments, '-w', '-M', '-MG', str(source)], capture_output=True, text=True, errors='replace',
                          creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if not done.stdout.strip():
        raise RuntimeError(f'{source}: not read ({done.stderr[-600:].strip()})')      # an #error is no matter: the names come with it
    names = done.stdout.replace('\\\r\n', ' ').replace('\\\n', ' ').split()[1:]
    return {name for name in names if not Path(name).is_file()}


def each(action, items) -> list:
    with ThreadPoolExecutor(max(2, (os.cpu_count() or 4) // 4)) as pool:
        return list(pool.map(action, items))


def cmake_commands(source: Path, build: Path, definitions, targets) -> list[tuple[Path, list[str]]]:
    """(source, its include folders and definitions) of each file CMake compiles for `targets` of a Linux build, from any computer: CMake writes
    its list of commands, nothing is compiled. The SDL2 package is an empty one: its headers are the kit's."""
    from retrorecomp.core import toolchain
    cmake, _ = toolchain()
    package = build / 'sdl'
    package.mkdir(parents=True)
    (package / 'SDL2Config.cmake').write_text('add_library(SDL2::SDL2-static INTERFACE IMPORTED)\n', encoding='utf-8')
    tools = []
    if os.name == 'nt':
        from retrorecomp.toolchain import tools_directory
        folder = tools_directory() / 'llvm-mingw/bin'
        tools = [f'-DCMAKE_{language}_COMPILER={(folder / name).as_posix()}' for language, name in (('C', 'clang.exe'), ('CXX', 'clang++.exe'))]
        tools += [f'-DCMAKE_{language}_COMPILER_{what}' for language in ('C', 'CXX') for what in ('TARGET=x86_64-linux-gnu', 'WORKS=1')]
        tools += ['-DCMAKE_SYSTEM_NAME=Linux', '-DCMAKE_SYSTEM_PROCESSOR=x86_64']
    done = subprocess.run([str(cmake), '-S', str(source), '-B', str(build / 'cmake'), '-G', 'Ninja', '-DCMAKE_EXPORT_COMPILE_COMMANDS=ON',
                           '-DCMAKE_BUILD_TYPE=Release', f'-DSDL2_DIR={package.as_posix()}', *tools, *definitions], capture_output=True, text=True,
                          errors='replace', creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if done.returncode:
        raise RuntimeError(done.stdout[-1500:] + done.stderr[-3000:])
    found = []
    for entry in json.loads((build / 'cmake/compile_commands.json').read_text(encoding='utf-8')):
        if not any(f'CMakeFiles/{target}.dir' in entry['command'].replace('\\', '/') for target in targets):
            continue
        words = [word.replace('\\"', '"') for word in re.findall(r'(?:[^\s"\\]|\\.|"(?:[^"\\]|\\.)*"|\\)+', entry['command'])]
        words = [word[1:-1] if word.startswith('"') and word.endswith('"') else word for word in words]
        kept = [f'{word}{words[n + 1]}' if word in ('-isystem', '-include') else word
                for n, word in enumerate(words) if word.startswith(('-I', '-D', '-isystem', '-include', '-std', '-m'))]
        found.append((Path(entry['file']), kept))
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--write', type=Path, required=True, metavar='KIT')
    print(write_list(parser.parse_args().write), 'headers')
    return 0


if __name__ == '__main__':
    sys.exit(main())
