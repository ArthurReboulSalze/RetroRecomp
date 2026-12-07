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
from .paths import ASSETS, data_directory

SECTOR = 2352
BUILD_TIMEOUT = 4 * 3600
DISC_MARKER = 'disc.json'
# The player shell's files of native/ beside the host kit (stage_host), and those of them the game compiles itself.
HOST_SOURCES = ('saturn_game.c', 'saturn_host.c', 'retro_menu.c', 'runtime_feedback.c')
HOST_FILES = ('saturn_machine/saturn_game.c', 'saturn_machine/saturn_host.c', 'saturn_machine/saturn_host.h', 'platform_io.h',
              'platform_io.c', 'embedded_resources.h', 'retro_menu.c', 'retro_menu.h', 'font6x10.h', 'font10x20.h', 'runtime_i18n.h',
              'runtime_catalog.inc', 'retro_keyboard.h', 'display_settings.h', 'autofire.h', 'game_options.h', 'audio_filter.h',
              'audio_cushion.h', 'scanline_sdl.h', 'scanlines.h', 'xbr_sdl.h', 'xbr_filter.h', 'scale2x.h', 'console16_video.h')


def engine_cache() -> Path:
    return data_directory() / 'engines' / 'saturn'


def _png_1x1() -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 1, 1, 8, 2, 0, 0, 0)) +
            chunk(b'IDAT', zlib.compress(b'\x00\x00\x00\x00')) + chunk(b'IEND', b''))


def stage_host(project: Path, digest: str) -> Path:
    """The player shell of the game, below `host/`: our game entry and host (native/saturn_machine), the host kit with the Saturn
    adapter, the shared menu and the exit-only recorder, the notices and the export marker as resources. Unchanged files keep
    their timestamps."""
    from . import feedback, hostkit
    from .conversion_common import export_identity_marker
    from .notices import notice_text
    host = project / 'host'
    for name in HOST_FILES:
        write_if_changed(host / Path(name).name, (ASSETS / 'native' / name).read_bytes())
    hostkit.stage(host, 'saturn')
    feedback.stage(host, 'saturn', digest, cmake=False)
    write_if_changed(host / 'notices.txt', notice_text('saturn').encode('utf-8'))
    write_if_changed(host / 'export-identity.bin', export_identity_marker(digest))
    write_if_changed(host / 'content.rc', b'#pragma code_page(65001)\n203 RCDATA "notices.txt"\n205 RCDATA "export-identity.bin"\n')
    return host


def host_cmake(host: Path) -> str:
    """The title's CMake lines that put our shell in the game (RR_SATURN_HOST, set by the adapted title build on the game's own
    configure only): the engine's runner becomes `saturn_runner_main`, called by our entry point, and hands the machine to our host
    (SATURNLLR_EXTERNAL_HOST, engine.patch). The engine's own SDL3 window and launcher are off (the game is configured as the
    preparation build is); the shell links the converter's static SDL2."""
    from . import __version__, hostkit
    sources = ' '.join(f'"${{RR_HOST}}/{name}"' for name in (*HOST_SOURCES, *hostkit.sources('saturn')))
    return '\n'.join((
        'if(RR_SATURN_HOST)',
        f'  set(RR_HOST "{host.as_posix()}")',
        '  if(WIN32)', '    enable_language(RC)', '  endif()',
        '  find_package(SDL2 CONFIG REQUIRED)',
        f'  target_sources(saturn-bios PRIVATE {sources})',
        '  if(WIN32)', '    target_sources(saturn-bios PRIVATE "${RR_HOST}/content.rc")',
        '    target_link_libraries(saturn-bios PRIVATE shell32 user32 gdi32)',
        '    target_link_options(saturn-bios PRIVATE -Wl,--subsystem,windows -Wl,--entry,mainCRTStartup)',
        '  else()', '    target_sources(saturn-bios PRIVATE "${RR_HOST}/platform_io.c")', '  endif()',
        '  target_include_directories(saturn-bios PRIVATE "${RR_HOST}")',
        '  target_link_libraries(saturn-bios PRIVATE SDL2::SDL2-static)',
        '  target_compile_definitions(saturn-bios PRIVATE SATURNLLR_RUNNER_ENTRY=saturn_runner_main SATURNLLR_EXTERNAL_HOST=1',
        f'                             SDL_MAIN_HANDLED [[RR_RECOMP_VERSION="{__version__}"]])',
        'endif()', ''))


def write_title(project: Path, identity: saturn_disc.DiscIdentity, engine: Path, host: Path | None = None) -> Path:
    """The title folder of the game (rewritten only where it changes, so the engine's build keeps its receipts)."""
    title = project / 'title'
    write_if_changed(title / 'title.json', (json.dumps(saturn_title.manifest(identity), indent=2) + '\n').encode('utf-8'))
    write_if_changed(title / 'CMakeLists.txt', (
        'cmake_minimum_required(VERSION 3.20)\n'
        'project(RetroRecompSaturn LANGUAGES C CXX)\n'
        f'include("{(engine / "cmake" / "SaturnTitle.cmake").as_posix()}")\n'
        'saturnllr_add_title(MANIFEST "${CMAKE_CURRENT_SOURCE_DIR}/title.json")\n'
        + (host_cmake(host) if host else '')).encode('utf-8'))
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
    host = stage_host(project, digest)
    title = write_title(project, identity, engine, host)
    cue = write_disc(disc, project, digest)
    cmake, _ = core.toolchain()
    llvm = tools_directory() / 'llvm-mingw' / 'bin'
    command = [sys.executable, '-I', '-B', engine / 'tools' / 'build_title.py', '--title-root', title, '--disc', cue, '--bios', bios,
               '--build', project / 'build', '--profile', profile, '--jobs', build_jobs(), '--cmake', cmake,
               '--cc', (llvm / 'clang.exe').as_posix(), '--cxx', (llvm / 'clang++.exe').as_posix(),
               '--rr-engine-id', saturn_engine.identity(), '--rr-core-id', saturn_engine.identity()]
    from .platforms import sdl_install, sdl_library
    sdl = sdl_install()
    if not (sdl / sdl_library()).exists():
        _, sdl, _, _ = core.dependencies(emit)
    for value in (*_configure_values(), f'-DCMAKE_PREFIX_PATH={Path(sdl).as_posix()}'):
        command.append('--rr-configure=' + value)       # the equals form: the value itself starts with a dash
    core.run(command, cwd=project, log=project / 'build.log', emit=emit, timeout=BUILD_TIMEOUT)
    exe = project / 'build' / 'saturnllr' / ('game.exe' if sys.platform == 'win32' else 'game')
    if not exe.is_file():
        raise ConversionError(f'The Sega Saturn build left no game at {exe}.')
    return exe
