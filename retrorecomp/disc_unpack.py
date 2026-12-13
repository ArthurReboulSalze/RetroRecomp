"""The sectors of a game's disc pack written out again, for the take-back of an original from its export (rom_from_export).

A pack holds CD audio as FLAC frames and may hold Mode 1 sectors by their data alone: the game's own reader decodes them (native/disc_pack.c),
so it is built here once into a small helper, native/disc_pack_unpack.c, with the converter's toolchain and kept under `.deps`. An interface
module: no stamp hashes it, and nothing of the helper is in a game.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import subprocess
from typing import Callable

from . import disc_pack
from .core import ASSETS, ROOT, core_process, run, serialized_setup, toolchain
from .platforms import build_executable, build_jobs, cmake_target_args

SOURCES = ('native/disc_pack_unpack.c', *(f'native/{name}' for name in disc_pack.FILES))
BUILD_TIMEOUT = 1800


def _folder() -> Path:
    from . import pcecd_build
    from .toolchain import suffix
    built_from = b''.join((ASSETS / name).read_bytes().replace(b'\r\n', b'\n') + b'\0' for name in SOURCES)
    key = hashlib.sha256(built_from + pcecd_build.LIBCHDR_REV.encode()).hexdigest()[:12]
    return ROOT / '.deps' / f'disc-unpack-{key}{suffix()}'


@serialized_setup
def ensure_tool(emit: Callable[[str], None] = print) -> Path:
    """The helper, built when absent."""
    folder = _folder()
    exe = build_executable(folder / 'build', 'disc_pack_unpack')
    if exe.is_file():
        return exe
    emit("Disc: building the converter's disc reader (first use)...")
    folder.mkdir(parents=True, exist_ok=True)
    disc_pack.stage_decoder(folder, emit)
    for name in SOURCES:
        (folder / Path(name).name).write_bytes((ASSETS / name).read_bytes())
    lines = ['cmake_minimum_required(VERSION 3.16)', 'project(disc_pack_unpack C)', 'set(CMAKE_C_STANDARD 11)', disc_pack.DECODER_CMAKE,
             f'add_executable(disc_pack_unpack disc_pack_unpack.c {" ".join(disc_pack.SOURCES)})']
    (folder / 'CMakeLists.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
    cmake, generator = toolchain()
    log, build = folder / 'build.log', folder / 'build'
    run([cmake, '-S', folder, '-B', build, '-G', generator, *cmake_target_args(), '-DCMAKE_BUILD_TYPE=Release'], log=log, emit=emit, timeout=BUILD_TIMEOUT)
    run([cmake, '--build', build, '--config', 'Release', '--target', 'disc_pack_unpack', '--parallel', build_jobs()], log=log, emit=emit,
        timeout=BUILD_TIMEOUT)
    if not exe.is_file():
        raise RuntimeError(f'The disc reader was not built (see {log}).')
    return exe


def unpack(executable: Path, directory: Path, emit: Callable[[str], None] = print) -> None:
    """"1.bin", "2.bin"... in `directory`: the stored sectors of each track of the one disc the game at `executable` holds. OSError when a file
    cannot be written, RuntimeError with the reader's reason otherwise."""
    process = subprocess.Popen([str(ensure_tool(emit))], cwd=directory, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                               creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    core_process(process)                      # the window's Pause and Stop reach it (U13)
    try:
        _, said = process.communicate(str(Path(executable).resolve()).encode('utf-8') + b'\n')
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
        core_process(process, False)
    if process.returncode:
        reason = said.decode('utf-8', 'replace').strip() or f'the disc reader stopped ({process.returncode})'
        if 'written' in reason or 'cannot be made' in reason:
            raise OSError(reason)
        raise RuntimeError(reason)
