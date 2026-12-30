"""The Game Boy Advance player: the engine's machine, driven one frame at a time by the host kit (docs/HOST_KIT.md).

The executable of an exported game links four things: the engine's runtime with the cartridge's generated code and the
player's own BIOS code (both derived from files the player owns, so the export stays private to them), the host kit's shell
with the machine's adapter (`native/hostkit/adapters/rrhk_gba.c`), and `native/gba_machine.cpp`, which carries the cartridge
and the system ROM as resources and hands the engine a driver in place of its own window loop (the anchored patches of
`gba_patches.py`, `native/gba_driver.h`). Nothing here changes what the generated code does: this module is a host input.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Callable

from . import gba_link, hostkit
from .conversion_common import write_if_changed
from .core import ConversionError, run
from .gba_build import NO_SYSTEM_SDL
from .paths import ASSETS
from .platforms import build_executable, build_jobs, cmake_target_args

# The shell's own support files (menus, fonts, languages, filters, options) and the machine's two, copied beside the project.
SUPPORT = ('platform_io.c', 'platform_io.h', 'embedded_resources.h', 'retro_menu.c', 'retro_menu.h', 'font6x10.h', 'font10x20.h',
           'runtime_i18n.h', 'runtime_catalog.inc', 'retro_keyboard.h', 'display_settings.h', 'autofire.h', 'game_options.h',
           'audio_filter.h', 'audio_cushion.h', 'scanline_sdl.h', 'scanlines.h', 'xbr_sdl.h', 'xbr_filter.h', 'scale2x.h',
           'console16_video.h', 'runtime_feedback.h', 'runtime_feedback.c', 'runtime_feedback_sdl.h',
           'gba_machine.h', 'gba_machine.cpp', 'state_envelope.h', 'state_io.h', 'gamestate.h', 'save_read.h', 'save_misspelled.h', 'save_set_aside.h', 'save_set_aside.c')
ROM_RESOURCE, BIOS_RESOURCE, NOTICES_RESOURCE, IDENTITY_RESOURCE = 201, 202, 203, 205
SOURCES_RESOURCE = 297     # emibios's source, in a game that holds it: the game writes it and its notices out with --write-sources
EMIBIOS_NOTICE = ('licenses/emibios.md',)

CMAKE = '''cmake_minimum_required(VERSION 3.20)
project(gba_game C CXX)
if(WIN32)
  enable_language(RC)
else()
  enable_language(ASM)
endif()
set(CMAKE_C_STANDARD 11)
set(GBARECOMP_COMPILER_CACHE OFF CACHE STRING "")
set(GBARECOMP_GENERATED_BIOS_DIR "@BIOS@" CACHE PATH "")
@NO_SYSTEM_SDL@add_subdirectory("@ENGINE@" engine EXCLUDE_FROM_ALL)
include("${CMAKE_CURRENT_BINARY_DIR}/engine/runtime.cmake")
gbarecomp_add_runtime_target(game GAME_GENERATED_DIR "@GAME@")
if(NOT WIN32 AND NOT APPLE)
  # The engine's four archives call each other; GNU ld needs them in a group (the engine's own tools do the same).
  target_link_libraries(game PRIVATE -Wl,--start-group gbarecomp_armv4t gbarecomp_gba gbarecomp_runtime gbarecomp_debug -Wl,--end-group)
endif()
find_package(SDL2 CONFIG REQUIRED)
target_sources(game PRIVATE gba_machine.cpp retro_menu.c platform_io.c save_set_aside.c runtime_feedback.c @KIT@ "@ENGINE@/src/runtime/multiplayer_view.cpp")
# The link cable (gba_machine.cpp) reads the engine's session headers, which are C++20; the generated code and the engine keep their own settings.
set_source_files_properties(gba_machine.cpp "@ENGINE@/src/runtime/multiplayer_view.cpp" PROPERTIES COMPILE_OPTIONS "-std=c++20")
target_include_directories(game PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}" "@ENGINE@/src/runtime")
target_compile_definitions(game PRIVATE SDL_MAIN_HANDLED RR_RECOMP_VERSION="@VERSION@")
if(WIN32)
  target_sources(game PRIVATE content.rc)
  target_link_libraries(game PRIVATE shell32 user32 gdi32)
else()
  target_sources(game PRIVATE embedded_resources.c embedded_resources.S)
  target_link_libraries(game PRIVATE m)
endif()
target_link_libraries(game PRIVATE SDL2::SDL2-static)
if(WIN32 AND NOT MSVC)
  target_link_options(game PRIVATE -Wl,--subsystem,windows -Wl,--entry,mainCRTStartup)
endif()
'''


# The size of the save file of each chip family (an EEPROM's is this one or 512 bytes): the player sets a file of another size aside.
SAVE_LIMITS = {'sram': 32768, 'flash64': 65536, 'flash128': 131072, 'eeprom': 8192}


def engine_save_type(data: bytes) -> str:
    """The chip the engine gives this cartridge (gba_rom_header.cpp, detect_save_type): the first identification string on a word boundary. A game that holds
    two of them (Super Monkey Ball Jr.: an EEPROM's, then a Flash's) can have another one named first by the reader's report (gba.save_type)."""
    from .gba import SAVE_SIGNATURES
    found = []
    for signature, kind in SAVE_SIGNATURES:
        at = data.find(signature.encode('ascii'))
        while at >= 0 and at % 4:
            at = data.find(signature.encode('ascii'), at + 1)
        if 0 <= at < len(data) - 16:
            found.append((at, kind))
    return min(found)[1] if found else 'none'


def prepare(player: Path, stage: Path, game: Path, bios_code: Path, rom_file: Path, bios: tuple, *, title: str, name: str,
            sha1: str, sha256: str, version: str, presentation: dict | None = None) -> dict | None:
    """Write the player's project: the sources, the generated header and resources, and the CMake file. `bios`: its file, the file's SHA-1 and
    its record (gba_bios.record). A game that holds emibios carries its notice and its source too."""
    from . import gba_bios, gba_emibios
    bios_file, bios_sha1, bios_record = bios
    emibios = gba_bios.holds_emibios(bios_record)
    player.mkdir(parents=True, exist_ok=True)
    artwork = icon = None
    if presentation is not None:
        from .conversion_common import prepare_game_icon
        from .paths import ROOT, boxart_cache_directory
        artwork = prepare_game_icon(player, presentation['rom_path'], title,
                                    presentation.get('boxart_dir') or ROOT / 'BoxArt/Game Boy Advance',
                                    explicit=presentation.get('cover'), online=presentation.get('online_cover', True),
                                    enabled=presentation.get('use_cover', True), cache_directory=boxart_cache_directory('gba'),
                                    system_id='gba', emit=presentation.get('emit', print))
        icon = artwork['embedded']
    player.mkdir(parents=True, exist_ok=True)
    kit = hostkit.stage(player, 'gba')
    for file in SUPPORT:
        data = (ASSETS / 'native' / file).read_bytes()
        write_if_changed(player / file, data)
    save_limit = SAVE_LIMITS.get(engine_save_type(Path(rom_file).read_bytes()), 0)
    write_if_changed(player / 'gba_game.h', ('#pragma once\n#define RR_GBA_TITLE %s\n#define RR_GBA_NAME %s\n#define RR_GBA_ROM_SHA1 "%s"\n'
                                              '#define RR_GBA_ROM_RESOURCE %d\n#define RR_GBA_BIOS_RESOURCE %d\n#define RR_GBA_SAVE_LIMIT %d\n#define RR_GBA_ROM_SHA256 "%s"\n'
                                              '#define RR_GBA_LINK_SEATS %d\n#define RR_GBA_BIOS_SHA1 "%s"\n#define RR_GBA_BIOS_STATE %du\n'
                                              '#define RR_GBA_NOTICES_RESOURCE %d\n#define RR_GBA_SOURCES_RESOURCE %d\n#define RR_GBA_SOURCES_NAME "%s"\n'
                                              % (json.dumps(title), json.dumps(name), sha1, ROM_RESOURCE, BIOS_RESOURCE, save_limit, sha256,
                                                 gba_link.seats(sha256), bios_sha1, gba_bios.state_number(bios_record),
                                                 NOTICES_RESOURCE, SOURCES_RESOURCE if emibios else 0, Path(gba_emibios.SOURCE).name if emibios else '')).encode('utf-8'))
    write_if_changed(player / 'runtime_feedback_config.h', f'#define RR_FEEDBACK_SYSTEM "gba"\n#define RR_FEEDBACK_IDENTITY "{sha256}"\n'.encode('ascii'))
    from .notices import notice_text
    # The submodule's own licence file at the pin, beside the page that quotes it (licenses/gbarecomp.md).
    arm_core = stage / 'external/arm-recomp-core/LICENSE'
    extra = [('arm-recomp-core', arm_core.read_text(encoding='utf-8'))] if arm_core.is_file() else []
    write_if_changed(player / 'notices.txt', notice_text('gba', optional=EMIBIOS_NOTICE if emibios else (), extra=extra).encode('utf-8'))
    write_if_changed(player / 'export-identity.bin', b'[Retro-Recomp]\0' + sha256.encode('ascii') + b'\0')
    from .metadata import write_game_metadata
    metadata = player / 'game_resources.rc'
    previous = (metadata.read_bytes(), metadata.stat().st_mtime_ns) if metadata.is_file() else None
    write_game_metadata(player, title, name + '.exe', light_phaser=False, icon=bool(icon), system_id='gba')
    if previous and metadata.read_bytes() == previous[0]:
        os.utime(metadata, ns=(previous[1], previous[1]))      # the same resource keeps its time: nothing rebuilds
    resources = {ROM_RESOURCE: rom_file, BIOS_RESOURCE: bios_file, NOTICES_RESOURCE: player / 'notices.txt',
                 IDENTITY_RESOURCE: player / 'export-identity.bin', **({SOURCES_RESOURCE: ASSETS / gba_emibios.SOURCE} if emibios else {})}
    rc = '#pragma code_page(65001)\n' + ''.join(f'{number} RCDATA "{path.resolve().as_posix()}"\n' for number, path in resources.items())
    write_if_changed(player / 'content.rc', (rc + '#include "game_resources.rc"\n').encode('utf-8'))
    from .resources import embed_resources
    embed_resources(player, resources)
    cmake = (CMAKE.replace('@NO_SYSTEM_SDL@', NO_SYSTEM_SDL).replace('@ENGINE@', (stage / 'engine').as_posix()).replace('@GAME@', game.as_posix())
             .replace('@BIOS@', bios_code.as_posix()).replace('@VERSION@', version).replace('@KIT@', ' '.join(kit)))
    write_if_changed(player / 'CMakeLists.txt', cmake.encode('utf-8'))
    return artwork


def build(player: Path, cmake, generator: str, sdl: Path, emit: Callable[[str], None]) -> Path:
    """Compile the player; returns the executable."""
    folder = player / 'build'
    configuration = sdl / 'lib/cmake/SDL2'
    run([cmake, '-S', player, '-B', folder, '-G', generator, *cmake_target_args(), f'-DSDL2_DIR={configuration.as_posix()}',
         '-DCMAKE_BUILD_TYPE=Release'], log=player / 'build.log', timeout=900)
    emit('Building the Game Boy Advance player…')
    run([cmake, '--build', folder, '--config', 'Release', '--target', 'game', '--parallel', build_jobs()], log=player / 'build.log', timeout=7200)
    program = build_executable(folder, 'game')
    if not program.is_file():
        raise ConversionError('The Game Boy Advance player was not built.')
    return program
