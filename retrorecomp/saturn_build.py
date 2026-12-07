"""Building a Sega Saturn game with the staged engine (private branch).

A game's project folder holds its title (`title/`: the manifest written from the disc, a CMake file that includes the staged engine's title
rules, an empty source and a placeholder cover), a working copy of its disc with one file per track (the layout the engine's CUE reader
takes, made from any container through the common reader), and the engine's build folder. The build is the engine's own title build
(`tools/build_title.py`, adapted in `saturn_engine.ADAPTATIONS`): a preparation run of the original code, the native modules generated from
what it saw, then the game itself, with our portable tools and the core budget's jobs.

The engine's build runs Python scripts and CMake looks for a Python install: the frozen converter cannot run them yet, so the machine stays
developer only (docs: private burndown).
"""
from __future__ import annotations

import json
import struct
import sys
import zlib
from pathlib import Path
from typing import Callable

from . import psx_disc, saturn_disc, saturn_engine, saturn_title
from .conversion_common import write_if_changed
from .core import ConversionError
from .paths import data_directory

SECTOR = 2352
BUILD_TIMEOUT = 4 * 3600
DISC_MARKER = 'disc.json'


def engine_cache() -> Path:
    return data_directory() / 'engines' / 'saturn'


def _png_1x1() -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 1, 1, 8, 2, 0, 0, 0)) +
            chunk(b'IDAT', zlib.compress(b'\x00\x00\x00\x00')) + chunk(b'IEND', b''))


def write_title(project: Path, identity: saturn_disc.DiscIdentity, engine: Path) -> Path:
    """The title folder of the game (rewritten only where it changes, so the engine's build keeps its receipts)."""
    title = project / 'title'
    write_if_changed(title / 'title.json', (json.dumps(saturn_title.manifest(identity), indent=2) + '\n').encode('utf-8'))
    write_if_changed(title / 'CMakeLists.txt', (
        'cmake_minimum_required(VERSION 3.20)\n'
        'project(RetroRecompSaturn LANGUAGES C CXX)\n'
        f'include("{(engine / "cmake" / "SaturnTitle.cmake").as_posix()}")\n'
        'saturnllr_add_title(MANIFEST "${CMAKE_CURRENT_SOURCE_DIR}/title.json")\n').encode('ascii'))
    write_if_changed(title / 'src' / 'empty.c', b'/* A Retro-Recomp Saturn title adds no source of its own. */\n')
    write_if_changed(title / 'assets' / 'cover.png', _png_1x1())
    return title


def _msf(sectors: int) -> str:
    return f'{sectors // 4500:02d}:{sectors // 75 % 60:02d}:{sectors % 75:02d}'


def write_disc(source: Path, project: Path, digest: str) -> Path:
    """A working copy of the disc with one file per track, each starting at its index 00 (an unstored pregap is written as silence)."""
    folder = project / 'disc'
    cue = folder / 'disc.cue'
    marker = folder / DISC_MARKER
    if cue.is_file() and marker.is_file() and json.loads(marker.read_text(encoding='utf-8')).get('sha256') == digest:
        return cue
    folder.mkdir(parents=True, exist_ok=True)
    disc = saturn_disc.open_disc(source)
    lines = []
    try:
        for track in disc.tracks:
            name = f'track{track.number:02d}.bin'
            with open(folder / name, 'wb') as out:
                for lba in range(track.start - track.pregap, track.start + track.length):
                    stored = lba >= track.start - track.stored_pregap
                    raw = disc.raw(lba) if stored else None
                    out.write(raw if raw is not None else bytes(SECTOR))
            mode = track.mode if track.mode in ('MODE1/2352', 'MODE2/2352', 'AUDIO') else 'MODE1/2352'
            lines += [f'FILE "{name}" BINARY', f'  TRACK {track.number:02d} {mode}']
            if track.pregap:
                lines += ['    INDEX 00 00:00:00', f'    INDEX 01 {_msf(track.pregap)}']
            else:
                lines.append('    INDEX 01 00:00:00')
    except (psx_disc.DiscError, OSError) as error:
        raise ConversionError(f'{source.name}: {error}') from None
    finally:
        disc.close()
    cue.write_text('\n'.join(lines) + '\n', encoding='ascii', newline='\n')
    marker.write_text(json.dumps({'sha256': digest}) + '\n', encoding='utf-8')
    return cue


def _configure_values() -> list[str]:
    """Our toolchain's values the engine's configure does not set itself: the build program, the resource compiler and the linker
    flags (a static runtime, no link timestamp)."""
    from . import toolchain
    keep = ('-DCMAKE_MAKE_PROGRAM=', '-DCMAKE_RC_COMPILER=', '-DCMAKE_EXE_LINKER_FLAGS=')
    return [value for value in toolchain.cmake_arguments() if value.startswith(keep)]


def build(project: Path, identity: saturn_disc.DiscIdentity, disc: Path, digest: str, bios: Path, *,
          profile: str = 'release', emit: Callable[[str], None] = print) -> Path:
    """The game's executable, built by the engine's title build. Returns its path in the build folder."""
    if getattr(sys, 'frozen', False):
        raise ConversionError('The Sega Saturn build runs Python scripts: it needs a developer install of Retro-Recomp for now.')
    from . import core
    from .platforms import build_jobs
    from .toolchain import tools_directory
    try:
        engine = saturn_engine.stage(engine_cache())
    except saturn_engine.EngineError as error:
        raise ConversionError(str(error)) from None
    title = write_title(project, identity, engine)
    cue = write_disc(disc, project, digest)
    cmake, _ = core.toolchain()
    llvm = tools_directory() / 'llvm-mingw' / 'bin'
    command = [sys.executable, '-I', '-B', engine / 'tools' / 'build_title.py', '--title-root', title, '--disc', cue, '--bios', bios,
               '--build', project / 'build', '--profile', profile, '--jobs', build_jobs(), '--cmake', cmake,
               '--cc', (llvm / 'clang.exe').as_posix(), '--cxx', (llvm / 'clang++.exe').as_posix(),
               '--rr-engine-id', saturn_engine.identity(), '--rr-core-id', saturn_engine.identity()]
    for value in _configure_values():
        command.append('--rr-configure=' + value)       # the equals form: the value itself starts with a dash
    core.run(command, cwd=project, log=project / 'build.log', emit=emit, timeout=BUILD_TIMEOUT)
    exe = project / 'build' / 'saturnllr' / ('game.exe' if sys.platform == 'win32' else 'game')
    if not exe.is_file():
        raise ConversionError(f'The Sega Saturn build left no game at {exe}.')
    return exe
