"""The project of a CD-i game (Retro-Recomp's own code, MIT): the adapted machine and its native steps, the host kit with the CD-i adapter, the player's own
ROM embedded as resource 103. The disc is not in the project: a run names its pack (`--disc`) and the delivered game holds it (`disc_pack`)."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Callable, Iterable

from . import __version__, cdi_codegen, cdi_dvc, cdi_engine, cdi_translate, disc_pack, hostkit
from .conversion_common import write_if_changed
from .core import ASSETS, executable_name

BUILD_TIMEOUT = 2 * 3600
STATE_SYSTEM = 13     # the quick-state header's machine number (1 to 6: the released machines; 7 to 12: the arcade boards, arcade_machine.py)
MACHINE = 'machine'   # folder of the adapted engine and of our own machine files, in the project
STEPS = 'g'           # folder of the generated files
# Two lines of the F1 page for a disc whose controls a player cannot guess, in English and French (rrhk_tr), keyed by the disc's digest; reviewed. The
# letters are the font's (no accent), at most 45 to a line (the page's width in its 5-unit cells).
HELP_WIDTH = 45
# Discs with help lines of their own, by the disc's SHA-256: the name picks the lines written in rrhk_cdi.c (words in runtime:cdi).
HELP = {
    # Hotel Mario (France): button 1 jumps, button 2 shuts a door, up takes a lift; a floor is cleared when every door is shut (MobyGames, The Cutting Room Floor).
    '2a136cb148adf1409752398a2b1ab877c076f4fe499c28d853d52ca592a6a8e1': 'HOTEL_MARIO'}
# Files of native/ a CD-i game is built from beside the host kit (hostkit.stage), the machine (cdi_engine.stage) and the recorder (feedback.stage).
GAME_FILES = ('cdi_machine/cdi_game.c', 'cdi_machine/cdi_host.h', *disc_pack.FILES, 'cart_save.c', 'cart_save.h', 'save_read.h', 'save_set_aside.h', 'console16_state.c',
              'console16_state.h', 'console16_video.h', 'platform_io.c', 'platform_io.h', 'embedded_resources.h', 'retro_menu.c', 'retro_menu.h',
              'font6x10.h', 'font10x20.h', 'runtime_i18n.h', 'runtime_catalog.inc', 'retro_keyboard.h', 'display_settings.h', 'autofire.h',
              'game_options.h', 'audio_filter.h', 'audio_cushion.h', 'scanline_sdl.h', 'scanlines.h', 'xbr_sdl.h', 'xbr_filter.h', 'scale2x.h')


def _write(path: Path, text: str) -> bool:
    return write_if_changed(path, text.encode('utf-8'))


def state_config(sha256: str, title: str, rom_sha256: str, pal: bool, cartridge_sha256: str = '') -> str:
    """Quick states load only into the same disc, the same player ROM, the same engine revision and the same machine sources (with the
    Digital Video cartridge, its sources and its ROM too)."""
    abi = hashlib.sha256(b'CDI-field-state-v1:' + cdi_engine.ENGINE_REV.encode() + rom_sha256.encode())
    for name in (*cdi_engine.OWN_SOURCES, *cdi_engine.OWN_HEADERS, 'cdi_game.c', *(cdi_dvc.OWN_HEADERS if cartridge_sha256 else ())):
        abi.update((ASSETS / 'native/cdi_machine' / name).read_text(encoding='utf-8').encode('utf-8'))
    if cartridge_sha256:
        abi.update(cartridge_sha256.encode() + repr((cdi_dvc.EDITS, cdi_dvc.APPENDS)).encode())
    if os.name != 'nt':
        from .platforms import target_id
        abi.update(target_id().encode())
    name = executable_name(title)
    return (f'#pragma once\n#define RR16_STATE_SYSTEM {STATE_SYSTEM}\n#define RR16_STATE_PAL {int(pal)}\n'
            f'#define RR16_STATE_ROM {json.dumps(sha256)}\n#define RR16_STATE_ABI {json.dumps(abi.hexdigest())}\n'
            f'#define RR16_STATE_NAME {json.dumps(Path(name).stem if os.name == "nt" else name)}\n')


def game_cmake(cartridge: bool = False) -> str:
    machine = ' '.join(f'{MACHINE}/{name}' for name in cdi_engine.machine_sources(cartridge))
    lines = [
        'cmake_minimum_required(VERSION 3.20)', 'project(RetroCdi LANGUAGES C)', 'set(CMAKE_C_STANDARD 11)',
        'if(WIN32)', '  enable_language(RC)', 'else()', '  enable_language(ASM)', 'endif()',
        'find_package(SDL2 CONFIG REQUIRED)',
        disc_pack.DECODER_CMAKE,
        # The machine and its steps: the engine's own warnings are its author's; the steps are optimised like the interpreter they come from.
        f'file(GLOB RR_STEPS CONFIGURE_DEPENDS "${{CMAKE_CURRENT_SOURCE_DIR}}/{STEPS}/rr_cdi_*.c")',
        f'add_library(cdi_machine OBJECT {machine} ${{RR_STEPS}})',
        f'target_include_directories(cdi_machine PRIVATE {MACHINE} "${{CMAKE_CURRENT_SOURCE_DIR}}")',
        'target_compile_options(cdi_machine PRIVATE -O2 -w)',
        f'add_executable(game cdi_game.c {" ".join(disc_pack.SOURCES)} cart_save.c {" ".join(hostkit.sources("cdi"))} console16_state.c retro_menu.c',
        '  $<TARGET_OBJECTS:cdi_machine>)',
        f'target_include_directories(game PRIVATE "${{CMAKE_CURRENT_SOURCE_DIR}}" {MACHINE} {STEPS})',
        'if(WIN32)', '  target_sources(game PRIVATE content.rc)', '  target_link_libraries(game PRIVATE shell32 user32 gdi32)',
        'else()', '  target_sources(game PRIVATE embedded_resources.c embedded_resources.S)', '  target_link_libraries(game PRIVATE m)', 'endif()',
        'target_link_libraries(game PRIVATE SDL2::SDL2-static)',
        f'target_compile_definitions(game PRIVATE SDL_MAIN_HANDLED [[RR_RECOMP_VERSION="{__version__}"]])',
        'if(WIN32)', '  target_link_options(game PRIVATE -Wl,--subsystem,windows -Wl,--entry,mainCRTStartup)', 'endif()',
    ]
    if cartridge:
        # The decoders' arithmetic is the same on every system: no multiply and add made one.
        lines += ['target_compile_options(cdi_machine PRIVATE -ffp-contract=off)', 'target_compile_definitions(game PRIVATE RR_CDI_CARTRIDGE)']
    return '\n'.join(lines) + '\n'


def write_steps(project: Path, instructions: Iterable[tuple[int, ...]], names: list[str], regions=()) -> dict:
    """The translated regions and the native steps of the game, below the project (none: everything is interpreted)."""
    (project / STEPS).mkdir(parents=True, exist_ok=True)
    return cdi_codegen.write_steps(project / STEPS, instructions, names) | {'translated': cdi_translate.write_regions(project / STEPS, regions)}


def prepare_game(project: Path, item, rom, *, title: str, pal: bool, checkout: Path, presentation: dict | None = None, cartridge=None) -> dict:
    """Everything of the project but the steps (`write_steps`). Files are only written when they change."""
    from .feedback import stage
    from .metadata import write_game_metadata
    from .notices import notice_text
    from .resources import embed_resources
    project.mkdir(parents=True, exist_ok=True)
    cdi_engine.stage(checkout, project / MACHINE, cartridge is not None)
    for name in GAME_FILES:
        _write(project / Path(name).name, (ASSETS / 'native' / name).read_text(encoding='utf-8'))
    disc_pack.stage_decoder(project)
    hostkit.stage(project, 'cdi')
    _write(project / 'notices.txt', notice_text('cdi'))
    if write_if_changed(project / 'player.rom', rom.data()) and (project / 'content.rc').is_file():
        (project / 'content.rc').touch()      # the resource compiler does not track the file it includes
    resources = {103: project / 'player.rom', 203: project / 'notices.txt', 205: project / 'export-identity.bin'}
    if cartridge is not None:
        resources[cdi_dvc.ROM_RESOURCE] = project / 'cartridge.rom'
        if write_if_changed(project / 'cartridge.rom', cartridge.data) and (project / 'content.rc').is_file():
            (project / 'content.rc').touch()
    icon, artwork = False, {'embedded': False, 'source': 'disabled'}
    if presentation is not None:
        from .artwork import prepare_icon
        from .core import ROOT
        from .paths import boxart_cache_directory
        artwork = prepare_icon(project, presentation['rom_path'], title, presentation.get('boxart_dir') or ROOT / 'BoxArt',
                               explicit=presentation.get('cover'), online=presentation.get('online_cover', True), enabled=presentation.get('use_cover', True),
                               cache_directory=boxart_cache_directory('cdi'), system_id='cdi', emit=presentation.get('emit', print))
        icon = artwork['embedded']
    _write(project / 'artwork.json', json.dumps(artwork, indent=2))
    metadata = write_game_metadata(project, title, executable_name(title), light_phaser=False, icon=icon, standard='pal' if pal else 'ntsc', system_id='cdi')
    from .conversion_common import export_identity_marker
    write_if_changed(project / 'export-identity.bin', export_identity_marker(item.sha256))
    _write(project / 'content.rc', '#pragma code_page(65001)\n103 RCDATA "player.rom"\n203 RCDATA "notices.txt"\n'
                                   '205 RCDATA "export-identity.bin"\n' + (f'{cdi_dvc.ROM_RESOURCE} RCDATA "cartridge.rom"\n' if cartridge is not None else '')
                                   + '#include "game_resources.rc"\n')
    embed_resources(project, resources)
    _write(project / STEPS / 'cdi_game.h', '#pragma once\n'
           f'#define RR_CDI_TITLE {json.dumps(title)}\n#define RR_CDI_VERSION {json.dumps(__version__)}\n#define RR_CDI_PAL {int(pal)}\n'
           + (f'#define RR_CDI_HELP_{HELP[item.disc_sha256]}\n' if item.disc_sha256 in HELP else '')
           # A game with the Digital Video cartridge is another machine: two players match only with the same one.
           + (f'#define RR_CDI_CARTRIDGE_ROM "{cartridge.sha256}"\n' if cartridge is not None else ''))
    _write(project / 'retro16_state_config.h', state_config(item.sha256, title, rom.sha256, pal, cartridge.sha256 if cartridge is not None else ''))
    _write(project / 'CMakeLists.txt', game_cmake(cartridge is not None))
    stage(project, 'cdi', item.sha256)
    return {'artwork': artwork, 'windows_metadata': metadata}


def build_game(project: Path, emit: Callable[[str], None] = print) -> Path:
    """Build the game project's `game` target against the static SDL2 of the converter."""
    from . import core
    from .platforms import build_executable, sdl_install, sdl_library
    sdl = sdl_install()
    if not (sdl / sdl_library()).exists():
        _, sdl, _, _ = core.dependencies(emit)
    cmake, generator = core.toolchain()
    log = project / 'build.log'
    core.run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *core.cmake_target_args(),
              f'-DCMAKE_PREFIX_PATH={Path(sdl).as_posix()}'], log=log, emit=emit, timeout=BUILD_TIMEOUT)
    core.run([cmake, '--build', project / 'build', '--config', 'Release', '--target', 'game', '--parallel', core.build_jobs()],
             log=log, emit=emit, timeout=BUILD_TIMEOUT)
    return build_executable(project / 'build', 'game')
