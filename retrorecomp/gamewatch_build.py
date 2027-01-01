"""The project of one LCD handheld game: the engine at its pin, our player around it, and the program. MIT, Retro-Recomp.

The engine is gw-libretro (zlib licence, docs/UPSTREAMS.md): its script library, timers, pictures and sounds, Lua 5.3 and bzip2. Its sources are
copied from the pinned checkout into the project and four of them are edited at exact places (`EDITS`): the player's limits are set before the
game's script runs, a sound's channel stays in its table, a sound is stopped before it is freed, and bzip2's known fault is closed. Its libretro layer, its file reader, its
word reader and its drawing are not compiled: native/gamewatch_player takes their places.

Nothing is recompiled: the script is interpreted, and the report says 0 % native.
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from . import resource_rebuild

ENGINE_URL = 'https://github.com/libretro/gw-libretro.git'
ENGINE_REV = '864cffd1a73acfecc79c9e9daec9f45d71b44efd'        # 15 December 2026

PLAYER_SOURCES = ('gw_main.c', 'gw_engine.c', 'gw_archive.c', 'gw_picture.c', 'gw_window.c')
PLAYER_FILES = (*PLAYER_SOURCES, 'gw_player.h')
# What the player shares with the other machines' (native/): the menu's letters and icons, the languages, the files.
SHARED_SOURCES = ('retro_menu.c', 'platform_io.c')
SHARED_FILES = (*SHARED_SOURCES, 'retro_menu.h', 'font6x10.h', 'font10x20.h', 'runtime_i18n.h', 'runtime_catalog.inc', 'platform_io.h',
                'embedded_resources.h')
LUA_SOURCES = ('lapi', 'lcode', 'lctype', 'ldebug', 'ldo', 'ldump', 'lfunc', 'lgc', 'llex', 'lmem', 'lobject', 'lopcodes', 'lparser', 'lstate',
               'lstring', 'ltable', 'ltm', 'lundump', 'lvm', 'lzio', 'lauxlib', 'lbaselib', 'lbitlib', 'lcorolib', 'ldblib', 'lmathlib', 'lstrlib',
               'ltablib', 'lutf8lib', 'loadlib')
ENGINE_SOURCES = ('src/libretro_version.c', 'gwlua/functions.c', 'gwlua/gwlua.c', 'gwlua/image.c', 'gwlua/ref.c', 'gwlua/sound.c', 'gwlua/timer.c',
                  'retroluxury/src/rl_rand.c', 'retroluxury/src/rl_sound.c',
                  'bzip2/huffman.c', 'bzip2/crctable.c', 'bzip2/randtable.c', 'bzip2/decompress.c', 'bzip2/bzlib.c', 'bzip2/compress.c', 'bzip2/blocksort.c',
                  *(f'lua/src/{name}.c' for name in LUA_SOURCES))
# Folders whose headers and included files are copied with the sources.
ENGINE_HEADERS = ('gwlua', 'gwlua/lua', 'gwlua/png', 'gwrom', 'bzip2', 'lua/src', 'retroluxury/src')
ENGINE_INCLUDED = ('gwlua/entries.c', 'retroluxury/src/rl_endian.c')

EDITS = {
    'gwlua/gwlua.c': (
        ('void register_functions( lua_State* L, gwlua_t* state );\n',
         'void register_functions( lua_State* L, gwlua_t* state );\nvoid gw_engine_script_ready( lua_State* L ); /* Retro-Recomp: gw_engine.c */\n'),
        ('  register_functions( L, state );\n',
         '  register_functions( L, state );\n  gw_engine_script_ready( L ); /* Retro-Recomp: the limits, before the game\'s script */\n'),
    ),
    'gwlua/functions.c': (
        ('  int channel = luaL_checkinteger( L, 2 );\n',
         '  int channel = luaL_checkinteger( L, 2 );\n  if ( channel < -1 || channel >= RL_MAX_VOICES ) channel = -1; /* Retro-Recomp: in the table */\n'),
        ('  int channel = luaL_checkinteger( L, 1 );\n',
         '  int channel = luaL_checkinteger( L, 1 );\n  if ( channel < -1 || channel >= RL_MAX_VOICES ) return 0; /* Retro-Recomp: in the table */\n'),
    ),
    # CVE-2019-12900, in the version of bzip2 the engine carries (1.0.6): as the 1.0.8 release does, selectors past the table are read and left out.
    'bzip2/decompress.c': (
        ('         s->selectorMtf[i] = j;\n',
         '         if (i < BZ_MAX_SELECTORS) s->selectorMtf[i] = j; /* Retro-Recomp: CVE-2019-12900 */\n'),
        ('      /*--- Undo the MTF values for the selectors. ---*/\n',
         '      if (nSelectors > BZ_MAX_SELECTORS) nSelectors = BZ_MAX_SELECTORS; /* Retro-Recomp */\n'
         '      /*--- Undo the MTF values for the selectors. ---*/\n'),
    ),
    'gwlua/sound.c': (
        ('    rl_sound_destroy( self->data );\n',
         '    rl_sound_stop_all(); /* Retro-Recomp: no voice plays a sound that is gone */\n    rl_sound_destroy( self->data );\n'),
    ),
}


class GamewatchBuildError(RuntimeError):
    """The engine could not be fetched, staged or built."""


def checkout() -> Path:
    from .core import ROOT
    return ROOT / '.deps' / 'gw-libretro'


def prepare_tools(emit: Callable[[str], None] = print) -> Path:
    """The pinned engine's sources and the static SDL2, fetched and built once. Returns the engine's checkout."""
    from . import core
    return core.serialized_setup(_prepare_tools)(emit)


def _prepare_tools(emit: Callable[[str], None]) -> Path:
    from . import core
    from .platforms import sdl_install, sdl_install_current
    deps = core.ROOT / '.deps'
    deps.mkdir(exist_ok=True)
    log = deps / 'setup.log'
    engine = checkout()
    core.follow_pin(engine, ENGINE_URL, ENGINE_REV, log, emit)
    if not sdl_install_current():
        cmake, generator = core.toolchain()
        core.follow_pin(deps / 'SDL', 'https://github.com/libsdl-org/SDL.git', core.SDL_REV, log, emit)
        core.ensure_sdl(cmake, generator, deps / 'SDL', sdl_install(), log, emit)
    return engine


def edited(name: str, text: str) -> str:
    """One engine source with its edits; an engine whose text moved is refused, never edited blindly."""
    from .conversion_common import replace_counted
    for old, new in EDITS.get(name, ()):
        text = replace_counted(text, old, new, error=lambda place: GamewatchBuildError(
            f'The engine source {name} is not the one this converter knows ({place.strip()[:60]}).'))
    return text


def stage_engine(work: Path, engine: Path) -> None:
    """The engine's compiled sources and headers, below `work/engine`, with the edits (only what changed is written)."""
    from .conversion_common import write_if_changed
    names = {*ENGINE_SOURCES, *ENGINE_INCLUDED}
    for folder in ENGINE_HEADERS:
        names.update(path.relative_to(engine).as_posix() for path in sorted((engine / folder).glob('*.h')))
    for name in sorted(names):
        data = (engine / name).read_bytes().replace(b'\r\n', b'\n')
        if name in EDITS:
            data = edited(name, data.decode('utf-8')).encode('utf-8')
        write_if_changed(work / 'engine' / name, data)


def stage_player(work: Path) -> None:
    from .conversion_common import write_if_changed
    from .paths import ASSETS
    native = ASSETS / 'native'
    for folder, names in ((native / 'gamewatch_player', PLAYER_FILES), (native, SHARED_FILES), (native / 'hostkit', ('hostkit_home.h',))):
        for name in names:
            write_if_changed(work / name, (folder / name).read_bytes())
    words = 'hostkit/words/gamewatch.inc'
    write_if_changed(work / words, (native / words).read_bytes())


def start_text(engine: Path, start) -> bytes:
    """The engine's own start script of a game with what its row changes (gamewatch_start.Start), one zero byte when the game keeps its own."""
    if not start.script:
        return b'\0'
    text = (engine / 'games' / start.script / 'main.lua').read_bytes().replace(b'\r\n', b'\n').decode('utf-8')
    for old, new in start.edits:
        if old not in text:
            raise GamewatchBuildError(f'The start script {start.script} is not the one this converter knows ({old}).')
        text = text.replace(old, new)
    return (start.before + text).encode('utf-8')


def _c_string(text: str) -> str:
    """A C string literal of `text` as UTF-8 bytes (octal escapes for everything outside printable ASCII)."""
    return '"' + ''.join('\\' + chr(byte) if chr(byte) in '"\\' else chr(byte) if 32 <= byte < 127 and byte != 63 else f'\\{byte:03o}'
                         for byte in text.encode('utf-8')) + '"'


def game_header(title: str, identity: str) -> str:
    """`gw_game.h`: the title, the name of its folder below datas/games and the .mgw file's SHA-256."""
    from .core import slug
    return f'#pragma once\n#define GW_TITLE {_c_string(title)}\n#define GW_NAME "{slug(title)}"\n#define GW_IDENTITY "{identity}"\n'


def project_cmake(version: str) -> str:
    """The project: the engine as a library (its warnings are its own), and the game."""
    sources = '\n  '.join(f'engine/{name}' for name in ENGINE_SOURCES)
    includes = ' '.join(f'engine/{name}' for name in ('gwlua', 'gwrom', 'bzip2', 'lua/src', 'retroluxury/src'))
    return '\n'.join((
        'cmake_minimum_required(VERSION 3.20)', 'project(RetroGamewatch C)', 'set(CMAKE_C_STANDARD 11)', 'set(CMAKE_C_EXTENSIONS ON)',
        f'add_library(gw_engine STATIC\n  {sources})',
        f'target_include_directories(gw_engine PUBLIC {includes})',
        'target_compile_definitions(gw_engine PUBLIC BZ_NO_STDIO NDEBUG)',
        'target_compile_options(gw_engine PRIVATE -w)',
        'if(WIN32)', '  enable_language(RC)', 'else()', '  enable_language(ASM)', 'endif()',
        'find_package(SDL2 CONFIG REQUIRED)',
        f'add_executable(game {" ".join((*PLAYER_SOURCES, *SHARED_SOURCES))})',
        'target_include_directories(game PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}")',
        'if(WIN32)', '  target_sources(game PRIVATE content.rc)',
        'else()', '  target_sources(game PRIVATE embedded_resources.c embedded_resources.S)', 'endif()',
        *resource_rebuild.CMAKE_LINES,
        'target_link_libraries(game PRIVATE gw_engine SDL2::SDL2-static)',
        'if(WIN32)', '  target_link_libraries(game PRIVATE shell32 user32 gdi32)', 'else()', '  target_link_libraries(game PRIVATE m)', 'endif()',
        f'target_compile_definitions(game PRIVATE SDL_MAIN_HANDLED _CRT_SECURE_NO_WARNINGS [[RR_RECOMP_VERSION="{version}"]])',
        'if(WIN32)', '  target_link_options(game PRIVATE -Wl,--subsystem,windows -Wl,--entry,mainCRTStartup)', 'endif()', ''))


def build(work: Path, emit: Callable[[str], None] = print) -> Path:
    """Configure and build the game in `work`; its executable."""
    from . import __version__, core, timings
    from .conversion_common import write_if_changed
    from .platforms import build_executable, sdl_install
    write_if_changed(work / 'CMakeLists.txt', project_cmake(__version__).encode('utf-8'))
    cmake, generator = core.toolchain()
    log = work / 'build.log'
    try:
        with timings.phase('compile'):
            core.run([cmake, '-S', work, '-B', work / 'build', '-G', generator, *core.cmake_target_args(), '-DCMAKE_BUILD_TYPE=Release',
                      f'-DCMAKE_PREFIX_PATH={Path(sdl_install()).as_posix()}'], log=log, emit=emit)
            core.run([cmake, '--build', work / 'build', '--config', 'Release', '--target', 'game', '--parallel', core.build_jobs()], log=log, emit=emit)
    except core.StopRequested:
        raise
    except core.ConversionError as error:
        raise GamewatchBuildError(f'The game could not be built ({str(error)[-400:]}); see {log}.') from None
    return build_executable(work / 'build', 'game')
