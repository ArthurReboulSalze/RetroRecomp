"""The exported Mega-CD game: the project of its executable, its build, and the disc appended to it (docs/MEGACD.md).

The program holds the machine, the native steps of the conversion, the host kit and the player's BIOS (resource 103); the disc follows it as the common pack
(disc_pack.py), read in place. Nothing of the game, of its BIOS or of the steps generated from them leaves the player's PC.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Callable

from . import __version__, disc_pack, guns16, hostkit, megacd_build, megacd_engine, z80_boards
from .conversion_common import export_identity_marker, write_if_changed
from .core import ASSETS, ConversionError, executable_name, run, toolchain
from .platforms import build_executable, build_jobs, cmake_target_args, target_id

# Files of native/ a game is built from beside the machine's own, the host kit (hostkit.stage) and the recorder the kit links (feedback.stage).
GAME_FILES = ('cart_save.c', 'cart_save.h', 'save_read.h', 'save_set_aside.h', 'console16_state.c', 'console16_state.h', 'console16_video.h', 'platform_io.c', 'platform_io.h', 'embedded_resources.h',
              'retro_menu.c', 'retro_menu.h', 'font6x10.h', 'font10x20.h', 'runtime_i18n.h', 'runtime_catalog.inc', 'retro_keyboard.h', 'display_settings.h', 'autofire.h',
              'game_options.h', 'audio_filter.h', 'audio_cushion.h', 'scanline_sdl.h', 'scanlines.h', 'xbr_sdl.h', 'xbr_filter.h', 'scale2x.h')
PLAYER = ('megacd_main.c', 'megacd_backup.c', 'megacd_sound.cpp', 'megacd_sound.h')
ZONES = {'us': 'RR_MEGACD_US', 'eu': 'RR_MEGACD_EU', 'jp': 'RR_MEGACD_JP'}
STATE_SYSTEM = 14        # the quick-state header's machine number
BUILD_TIMEOUT = 2 * 3600


def cmake(pal: bool, steps: list[str]) -> str:
    """The game's project: the machine as the probe has it, the sound, the kit, SDL2, the resources."""
    engine = [f'engine/{name}' for name in (*megacd_engine.COMPILED, *megacd_engine.SOUND)]
    kit = hostkit.sources('megacd')
    lines = ['cmake_minimum_required(VERSION 3.20)', 'project(RetroMegaCd LANGUAGES C CXX)', 'set(CMAKE_C_STANDARD 11)', 'set(CMAKE_CXX_STANDARD 17)',
             'set(CMAKE_CXX_STANDARD_REQUIRED ON)', 'set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")',
             'if(MSVC)', '  add_compile_options(/utf-8 /wd4996 /wd4244 /wd4267)', 'endif()',
             'if(WIN32)', '  enable_language(RC)', 'else()', '  enable_language(ASM)', 'endif()', 'find_package(SDL2 CONFIG REQUIRED)',
             z80_boards.cmake(megacd_build.Z80S).rstrip(),
             disc_pack.DECODER_CMAKE,
             'add_executable(game ' + '\n  '.join([*(name for name in (*megacd_build.MACHINE, *PLAYER) if not name.endswith('.h')), 'gun16.c', *disc_pack.SOURCES, 'cart_save.c',
                                                   'console16_state.c', 'retro_menu.c', *kit, *(steps or ['megacd_no_steps.c']), *engine]) + ')',
             'target_include_directories(game PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}" ' + ' '.join(f'engine/{name}' for name in (*megacd_engine.INCLUDES, megacd_engine.YMFM)) + ')',
             f'target_compile_definitions(game PRIVATE SDL_MAIN_HANDLED RR_MEGACD_PAL={int(pal)} [[RR_RECOMP_VERSION="{__version__}"]])']
    if steps:
        lines.append('if(NOT MSVC)\n  set_source_files_properties(' + ' '.join(steps) + ' PROPERTIES COMPILE_OPTIONS "-O1")\nendif()')
    lines += ['if(WIN32)', '  target_sources(game PRIVATE content.rc)', '  target_link_libraries(game PRIVATE shell32 user32 gdi32)',
              'else()', '  target_sources(game PRIVATE embedded_resources.c embedded_resources.S)', '  target_link_libraries(game PRIVATE m)', 'endif()',
              'target_link_libraries(game PRIVATE z80_cpu0 SDL2::SDL2-static)',
              'if(MSVC)', '  target_link_options(game PRIVATE /SUBSYSTEM:WINDOWS /ENTRY:mainCRTStartup)',
              'elseif(WIN32)', '  target_link_options(game PRIVATE -static -Wl,--subsystem,windows -Wl,--entry,mainCRTStartup)', 'endif()']
    return '\n'.join(lines) + '\n'


def state_abi(project: Path) -> str:
    """What a quick state of this build is made of: the machine, the sound and the engine's own structures (a state holds them as they are), and the platform.
    A state of another build is refused, never read."""
    abi = hashlib.sha256(b'MEGACD-state-v1:' + megacd_engine.SEGACD_REV.encode() + target_id().encode())
    names = (*megacd_build.MACHINE, *megacd_build.MACHINE_HEADERS, *PLAYER, 'z80_board_cpu.c', *megacd_build.GUN, 'retro_gun_game.h')
    for path in (*(project / name for name in names), *sorted((project / 'engine').rglob('*.[ch]'))):
        abi.update(path.name.encode() + b'\0' + path.read_bytes())
    return abi.hexdigest()


def prepare(engine: Path, project: Path, item, bios, *, title: str, steps: Path | None, z80_seen: dict | None = None,
            presentation: dict | None = None, geolith: Path | None = None) -> dict:
    """The game's project folder. `steps`: the folder of the generated native steps (megacd_build.native), or none."""
    from .feedback import stage as stage_feedback
    from .metadata import write_game_metadata
    from .notices import notice_text
    from .resources import embed_resources
    megacd_engine.stage(engine, project / 'engine')
    machine = (*megacd_build.MACHINE, *megacd_build.MACHINE_HEADERS, 'megacd_no_steps.c', *PLAYER)
    for folder, names in (('native/megacd_machine', machine), ('native', (*megacd_build.PACK, *GAME_FILES))):
        for name in names:
            write_if_changed(project / name, (ASSETS / folder / name).read_bytes().replace(b'\r\n', b'\n'))
    disc_pack.stage_decoder(project)
    gun = guns16.disc_gun(item.identity.serial)
    megacd_build.stage_gun(project, gun)
    body = megacd_build.step_body((project / 'engine/runner/cd/m68k_floor.c').read_text(encoding='utf-8'))
    write_if_changed(project / 'megacd_step_body.h', body.encode('utf-8'))
    megacd_build.stage_z80(project, geolith or megacd_build.z80_core(), z80_seen)
    names = []
    for source in sorted(steps.glob('steps_*.c')) if steps else ():
        write_if_changed(project / 'steps' / source.name, source.read_bytes())
        names.append(f'steps/{source.name}')
    for old in (project / 'steps').glob('steps_*.c'):
        if f'steps/{old.name}' not in names:
            old.unlink()
    hostkit.stage(project, 'megacd')
    write_if_changed(project / 'notices.txt', notice_text('megacd').encode('utf-8'))
    if write_if_changed(project / 'bios.bin', bios.data()) and (project / 'content.rc').is_file():
        (project / 'content.rc').touch()                      # the resource compiler does not track the file it includes
    icon, artwork = False, {'embedded': False, 'source': 'disabled'}
    if presentation is not None:
        from .artwork import prepare_icon
        from .core import ROOT
        from .paths import boxart_cache_directory
        artwork = prepare_icon(project, item.path, title, presentation.get('boxart_dir') or ROOT / 'BoxArt', explicit=presentation.get('cover'),
                               online=presentation.get('online_cover', True), enabled=presentation.get('use_cover', True), tags=('shooting',) if gun else (),
                               cache_directory=boxart_cache_directory('megacd'), system_id='megacd', emit=presentation.get('emit', print))
        icon = artwork['embedded']
    (project / 'artwork.json').write_text(json.dumps(artwork, indent=2), encoding='utf-8')
    video = item.identity.video
    metadata = write_game_metadata(project, title, executable_name(title), light_phaser=False, icon=icon, standard=video, system_id='megacd', gun_device=gun.device if gun else None)
    write_if_changed(project / 'export-identity.bin', export_identity_marker(item.sha256))
    write_if_changed(project / 'content.rc', b'#pragma code_page(65001)\n103 RCDATA "bios.bin"\n203 RCDATA "notices.txt"\n205 RCDATA "export-identity.bin"\n'
                                             b'#include "game_resources.rc"\n')
    embed_resources(project, {103: project / 'bios.bin', 203: project / 'notices.txt', 205: project / 'export-identity.bin'})
    write_if_changed(project / 'megacd_game.h', f'#pragma once\n#include "megacd_machine.h"\n#define RR_MEGACD_TITLE {json.dumps(title)}\n'
                                                f'#define RR_MEGACD_VERSION {json.dumps(__version__)}\n#define RR_MEGACD_ZONE {ZONES[item.zone]}\n'
                                                f'#define RR_MEGACD_SIX_BUTTONS {int(item.identity.six_buttons)}\n'.encode('utf-8'))
    stem = Path(executable_name(title)).stem
    write_if_changed(project / 'retro16_state_config.h', f'#pragma once\n#define RR16_STATE_SYSTEM {STATE_SYSTEM}\n#define RR16_STATE_PAL {int(video == "pal")}\n'
                     f'#define RR16_STATE_ROM {json.dumps(item.sha256)}\n#define RR16_STATE_ABI {json.dumps(state_abi(project))}\n'
                     f'#define RR16_STATE_NAME {json.dumps(stem)}\n'.encode('utf-8'))
    (project / 'CMakeLists.txt').write_text(cmake(video == 'pal', names), encoding='utf-8', newline='\n')
    stage_feedback(project, 'megacd', item.sha256)
    return {'artwork': artwork, 'windows_metadata': metadata}


def build(project: Path, emit: Callable[[str], None] = print) -> Path:
    """The program, without its disc."""
    from . import core
    from .platforms import sdl_install, sdl_library
    sdl = sdl_install()
    if not (sdl / sdl_library()).exists():
        _, sdl, _, _ = core.dependencies(emit)
    program, generator = toolchain()
    folder = project / 'build'
    run([program, '-S', project, '-B', folder, '-G', generator, *cmake_target_args(), f'-DCMAKE_PREFIX_PATH={Path(sdl).as_posix()}'], log=project / 'build.log', emit=emit,
        timeout=BUILD_TIMEOUT)
    run([program, '--build', folder, '--config', 'Release', '--target', 'game', '--parallel', build_jobs()], log=project / 'build.log', emit=emit, timeout=BUILD_TIMEOUT)
    built = build_executable(folder, 'game')
    if not built.is_file():
        raise ConversionError(f'The Mega-CD game was not built (see {project / "build.log"}).')
    return built


def with_disc(program: Path, pack: Path, output: Path) -> Path:
    """The delivered file: the program, then the disc's pack (already written for the conversion's runs: nothing is decoded again)."""
    disc_pack.attach(program, pack, output)
    return output
