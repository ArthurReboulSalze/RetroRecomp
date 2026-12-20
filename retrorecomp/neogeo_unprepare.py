"""The files of a Neo Geo romset cut back out of the cartridge image its exported game holds (rom_from_export).

The image was made from the player's files by the pinned loader (lithogen), which lays them out, undoes the board's scrambling and trims the
regions. native/neogeo_unprepare.c runs that same loader on made-up files to learn where each byte or bit went, and reads the image the other
way; it is built here once with the converter's toolchain and kept under `.deps`. What it gives proves nothing by itself: a file is returned only
when its CRC-32 is the loader's table's, and the caller asks for the SHA-256 the game's report recorded. An interface module: no stamp hashes it, and nothing
of the helper is in a game. The system ROMs a game carries (resource 202) are never read.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
from typing import Callable
import zlib

from .core import ASSETS, ROOT, core_process, run, serialized_setup, toolchain
from .platforms import build_executable, build_jobs, cmake_target_args

SOURCE = 'native/neogeo_unprepare.c'
CHECKS = 'native/neogeo_unprepare_checks.c'       # tools/neogeo_unprepare_selftest.py
BUILD_TIMEOUT = 1800
MAX_CARTRIDGE = 512 << 20


def cartridge(blob: bytes) -> bytes:
    """The NEO image of resource 201 of a game (neogeo_build.prepare_project's « NGZ1 »)."""
    if blob[:4] != b'NGZ1':
        raise ValueError('not the cartridge of a Neo Geo game')
    size = int.from_bytes(blob[4:8], 'little')
    if not 4096 <= size <= MAX_CARTRIDGE:
        raise ValueError('a cartridge of an impossible size')
    stream = zlib.decompressobj()
    data = stream.decompress(blob[8:], size + 1)
    if len(data) != size or not stream.eof:
        raise ValueError('the cartridge does not decode to its size')
    return data


@serialized_setup
def ensure_tool(emit: Callable[[str], None] = print, checks: bool = False) -> Path:
    """The helper, built when absent; with `checks`, the self-test's program around it."""
    from .neogeo_build import LITHOGEN_REV, pinned_dependency
    from .toolchain import suffix
    sources = (SOURCE, CHECKS) if checks else (SOURCE,)
    name = Path(sources[-1]).stem
    key = hashlib.sha256(b''.join((ASSETS / source).read_bytes().replace(b'\r\n', b'\n') for source in sources) + LITHOGEN_REV.encode()).hexdigest()[:12]
    folder = ROOT / '.deps' / f'{name.replace("_", "-")}-{key}{suffix()}'
    exe = build_executable(folder / 'build', name)
    if exe.is_file():
        return exe
    emit("Neo Geo: building the converter's cartridge reader (first use)...")
    loader = pinned_dependency('lithogen', 'https://github.com/carmiker/lithogen.git', LITHOGEN_REV)
    folder.mkdir(parents=True, exist_ok=True)
    for source in sources:
        (folder / Path(source).name).write_bytes((ASSETS / source).read_bytes())
    (folder / 'CMakeLists.txt').write_text(f'''cmake_minimum_required(VERSION 3.16)
project({name} C)
set(CMAKE_C_STANDARD 11)
set(LITHO "{loader.as_posix()}/src")
file(GLOB CRYPTO "${{LITHO}}/crypt/*.c")
list(FILTER CRYPTO EXCLUDE REGEX "nc_cmc.c$")
add_executable({name} {name}.c ${{CRYPTO}} "${{LITHO}}/lithogen.c" "${{LITHO}}/games_db.c" "${{LITHO}}/meta_db.c" "${{LITHO}}/regions.c")
target_include_directories({name} PRIVATE "${{LITHO}}")
''', encoding='utf-8', newline='\n')
    cmake, generator = toolchain()
    log, build = folder / 'build.log', folder / 'build'
    run([cmake, '-S', folder, '-B', build, '-G', generator, *cmake_target_args(), '-DCMAKE_BUILD_TYPE=Release'], log=log, emit=emit, timeout=BUILD_TIMEOUT)
    run([cmake, '--build', build, '--config', 'Release', '--target', name, '--parallel', build_jobs()], log=log, emit=emit,
        timeout=BUILD_TIMEOUT)
    if not exe.is_file():
        raise RuntimeError(f'The cartridge reader was not built (see {log}).')
    return exe


def files_of(set_name: str, image: bytes, emit: Callable[[str], None] = print) -> tuple[dict[str, bytes], list[str]]:
    """(the files of a set that its game's cartridge image gives with the CRC-32 of the loader's table, {name: bytes}; the names of those it does
    not give). OSError when the scratch folder is full."""
    from .romset_from_export import Region, candidates
    tool = ensure_tool(emit)
    found, missing = {}, []
    with tempfile.TemporaryDirectory(prefix='rr-neo-', ignore_cleanup_errors=True) as folder:
        folder = Path(folder)
        (folder / 'cartridge.neo').write_bytes(image)
        process = subprocess.Popen([str(tool), set_name, 'cartridge.neo'], cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        core_process(process)                  # the window's Pause and Stop reach it (U13)
        try:
            listing, said = process.communicate()
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
            core_process(process, False)
        if process.returncode:
            reason = said.decode('utf-8', 'replace').strip() or f'the cartridge reader stopped ({process.returncode})'
            raise OSError(reason) if 'written' in reason else ValueError(reason)
        for line in listing.decode('utf-8').splitlines():
            number, _, crc32, _, name = line.split(' ', 4)
            data, crc32 = (folder / f'{number}.bin').read_bytes(), int(crc32)
            mask = folder / f'{number}.known'
            known = mask.read_bytes() if mask.is_file() else b'\xff' * len(data)
            # No solving here (`crc32` None): a file made to have the CRC-32 asked for would prove nothing without another digest.
            ways = candidates(Region(bytearray(data), bytearray(known)), None) if any(known) else ()
            right = next((whole for whole in ways if zlib.crc32(whole) == crc32), None)
            if right is None:
                missing.append(name)
            else:
                found[name] = right
    return found, missing
