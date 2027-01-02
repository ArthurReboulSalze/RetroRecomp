"""The project of one LCD handheld game: the engine at its pin, our player around it, and the program. MIT, Retro-Recomp.

The engine is gw-libretro (zlib licence, docs/UPSTREAMS.md): its script library, timers, pictures and sounds, and bzip2. Its sources are copied from the
pinned checkout into the project and edited at exact places (`EDITS`), so that a stranger's script stays in its limits. Its libretro layer, its file reader,
its word reader and its drawing are not compiled: native/gamewatch_player takes their places. Nor is its Lua, 5.3.0, in which a plain `for` line can write
outside the interpreter's memory: Lua 5.3.6, the last of the same version, is taken from Lua's own repository, unchanged.

Nothing is recompiled: the script is interpreted, and the report says 0 % native.
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from . import resource_rebuild

ENGINE_URL = 'https://github.com/libretro/gw-libretro.git'
ENGINE_REV = '864cffd1a73acfecc79c9e9daec9f45d71b44efd'        # 15 December 2026
LUA_URL = 'https://github.com/lua/lua.git'
LUA_REV = '75ea9ccbea7c4886f30da147fb67b693b2624c26'           # tag v5.3.6, the last 5.3

PLAYER_SOURCES = ('gw_main.c', 'gw_engine.c', 'gw_archive.c', 'gw_picture.c', 'gw_window.c')
PLAYER_FILES = (*PLAYER_SOURCES, 'gw_player.h', 'gw_phone.inc')     # the .inc: the phone's screen, compiled for Android alone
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
LUA_FOLDER = 'lua/src/'             # where the engine has its own Lua: in the project, Lua's checkout is there
# Folders whose headers and included files are copied with the sources.
ENGINE_HEADERS = ('gwlua', 'gwlua/lua', 'gwlua/png', 'gwrom', 'bzip2', 'retroluxury/src')
ENGINE_INCLUDED = ('gwlua/entries.c', 'retroluxury/src/rl_endian.c')

# The engine's sources as they are compiled: (the text, what takes its place, how many times it is there). A .mgw is a stranger's program, and the engine
# trusts it: most of these lines are what a script could do to the player's memory, each tried by tools/gamewatch_selftest.py.
CHECKED = '  {type}* self = ({type}*)lua_touserdata( L, 1 );\n'
NO_METATABLE = ('    luaL_setfuncs( L, methods, 0 );\n',
                '    luaL_setfuncs( L, methods, 0 );\n    lua_pushboolean( L, 0 ); lua_setfield( L, -2, "__metatable" ); /* Retro-Recomp: kept from the script */\n')


def _checked(type_: str, name: str, count: int) -> tuple[str, str, int]:
    """An object's functions look at what they are given: a script may hand them another object."""
    old = CHECKED.format(type=type_)
    return old, old.replace('lua_touserdata( L, 1 );', f'luaL_checkudata( L, 1, "{name}" ); /* Retro-Recomp */'), count


EDITS = {
    'gwlua/gwlua.c': (
        ('void register_functions( lua_State* L, gwlua_t* state );\n',
         'void register_functions( lua_State* L, gwlua_t* state );\n/* Retro-Recomp: gw_engine.c */\n'
         'void gw_engine_limits( lua_State* L );\nvoid gw_engine_script_ready( lua_State* L );\n'
         'static int l_collect( lua_State* L ) { lua_gc( L, LUA_GCSTEP, 0 ); return 0; }\n', 1),
        ('  register_functions( L, state );\n',
         '  gw_engine_limits( L ); /* Retro-Recomp: before any script, the engine\'s own included */\n'
         '  register_functions( L, state );\n  gw_engine_script_ready( L ); /* Retro-Recomp: before the game\'s script */\n', 1),
        # A step that fails leaves nothing on the stack, and the line that takes its answer off took the game's own step with it: nothing ran any more.
        ('  l_pcall( state->L, 0, 1 );\n',
         '  if ( l_pcall( state->L, 0, 1 ) ) lua_pushnil( state->L ); /* Retro-Recomp: a failed step has an answer too */\n', 1),
        ('  lua_gc( state->L, LUA_GCSTEP, 0 );\n',
         '  lua_pushcfunction( state->L, l_collect ); /* Retro-Recomp: what fails in the collector is caught */\n  l_pcall( state->L, 0, 0 );\n', 1),
    ),
    'gwlua/image.c': (
        ('(rl_image_t***)lua_touserdata( L, 1 );\n', '(rl_image_t***)luaL_checkudata( L, 1, "picture" ); /* Retro-Recomp */\n', 2),
        _checked('gwlua_image_t', 'image', 4), (*NO_METATABLE, 2),
    ),
    'gwlua/timer.c': (_checked('gwlua_timer_t', 'timer', 4), (*NO_METATABLE, 1)),
    'gwlua/sound.c': (
        ('static int l_gc( lua_State* L )\n', 'void gw_sound_free( rl_sound_t* sound ); /* Retro-Recomp: rl_sound.c */\n\nstatic int l_gc( lua_State* L )\n', 1),
        _checked('gwlua_sound_t', 'sound', 3), (*NO_METATABLE, 1),
        ('    rl_sound_destroy( self->data );\n', '    gw_sound_free( self->data ); self->data = NULL; /* Retro-Recomp */\n', 1),
        # The engine never freed the sound that new data replaces. Freed, it stops if it plays; none of the 54 games replaces one (37 hours of their time).
        ('    self->data = rl_sound_create( data, len, 0 );\n',
         '    gw_sound_free( self->data ); self->data = NULL; /* Retro-Recomp: the one it had */\n    self->data = rl_sound_create( data, len, 0 );\n', 1),
    ),
    'gwlua/functions.c': (
        ('#include <bsreader.h>\n', '#include <bsreader.h>\nvoid* gw_words_new( lua_State* L, void* data ); /* Retro-Recomp: gw_archive.c */\n', 1),
        ('  int channel = luaL_checkinteger( L, 2 );\n',
         '  int channel = luaL_checkinteger( L, 2 );\n  if ( channel < -1 || channel >= RL_MAX_VOICES ) channel = -1; /* Retro-Recomp: in the table */\n', 1),
        ('  int channel = luaL_checkinteger( L, 1 );\n',
         '  int channel = luaL_checkinteger( L, 1 );\n  if ( channel < -1 || channel >= RL_MAX_VOICES ) return 0; /* Retro-Recomp: in the table */\n', 1),
        ('  struct tm* tm = localtime( &tt );\n', '  struct tm* tm = localtime( &tt );\n  if ( !tm ) return luaL_error( L, "no such date" ); /* Retro-Recomp */\n', 1),
        ('  rl_image_t* bg = **picture;\n',
         '  rl_image_t* bg = **picture;\n  if ( !bg ) return luaL_error( L, "the background has no picture" ); /* Retro-Recomp */\n', 1),
        # The reader of a script's words was freed at its end and still held by the function that reads: the script's memory holds it now.
        ('  free( bs );\n  return 0;\n', '  return 0; /* Retro-Recomp: the collector frees it */\n', 1),
        ('    void* bs = bsnew( entry.data );\n', '    void* bs = gw_words_new( L, entry.data ); /* Retro-Recomp: pushed as well */\n', 1),
        ('      lua_pushlightuserdata( L, bs );\n', '', 1),
    ),
    'retroluxury/src/rl_sound.c': (
        ('void rl_sound_stop_all( void )\n',
         '/* Retro-Recomp: no voice plays a sound that is gone */\nvoid gw_sound_free( rl_sound_t* sound )\n{\n  int i;\n\n'
         '  for ( i = 0; sound && i < RL_MAX_VOICES; i++ )\n  {\n    if ( voices[ i ].sound == sound ) rl_sound_stop( i );\n  }\n\n  rl_free( sound );\n}\n\n'
         'void rl_sound_stop_all( void )\n', 1),
    ),
    'retroluxury/src/rl_config.h': (
        ('#define rl_malloc  malloc\n#define rl_realloc realloc\n#define rl_free    free\n',
         '/* Retro-Recomp: the sounds are in the script\'s memory budget (gw_engine.c) */\n#include <stddef.h>\n'
         'void* gwlua_malloc( size_t size );\nvoid* gwlua_realloc( void* pointer, size_t size );\nvoid  gwlua_free( void* pointer );\n'
         '#define rl_malloc  gwlua_malloc\n#define rl_realloc gwlua_realloc\n#define rl_free    gwlua_free\n', 1),
    ),
    # CVE-2019-12900, in the version of bzip2 the engine carries (1.0.6): as the 1.0.8 release does, selectors past the table are read and left out.
    'bzip2/decompress.c': (
        ('         s->selectorMtf[i] = j;\n',
         '         if (i < BZ_MAX_SELECTORS) s->selectorMtf[i] = j; /* Retro-Recomp: CVE-2019-12900 */\n', 1),
        ('      /*--- Undo the MTF values for the selectors. ---*/\n',
         '      if (nSelectors > BZ_MAX_SELECTORS) nSelectors = BZ_MAX_SELECTORS; /* Retro-Recomp */\n'
         '      /*--- Undo the MTF values for the selectors. ---*/\n', 1),
    ),
}


# The same for the engine's own Lua, which is compiled in as a table of bytes: the texts are those of gwlua/lua/<name>.lua.
# Five of the 54 games (Egg, Mario Bros., the wide Mickey Mouse, Banana, Sleep Walker) know a button by two keys of the original program, up and left for the one at
# the upper left. With one still held, the next button's two keys made four: the game saw none of the two, and the press was lost for a player with two thumbs.
SCRIPT_EDITS = {
    'gwlua/lua/system.h': (
        ("    local sendcontrol = function( control, pressed )\n      if control.xkeys then\n",
         "    local pair -- Retro-Recomp: the control known by two keys that is held; the next one takes its place\n"
         "    local sendcontrol = function( control, pressed )\n      if control.xkeys and #control.xkeys > 1 then\n"
         "        if pair and pair ~= control then\n          if not pressed then return end\n"
         "          for i = 1, #pair.xkeys do options.onkey( pair.xkeys[ i ], false ) end\n"
         "        elseif not pair and not pressed then\n          return\n        end\n        pair = pressed and control or nil\n      end\n"
         "      if control.xkeys then\n", 1),
    ),
}


class GamewatchBuildError(RuntimeError):
    """The engine could not be fetched, staged or built."""


def checkout() -> Path:
    from .core import ROOT
    return ROOT / '.deps' / 'gw-libretro'


def lua_checkout() -> Path:
    from .core import ROOT
    return ROOT / '.deps' / 'lua'


def prepare_tools(emit: Callable[[str], None] = print) -> Path:
    """The pinned engine's and Lua's sources and the static SDL2, fetched and built once. Returns the engine's checkout."""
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
    core.follow_pin(lua_checkout(), LUA_URL, LUA_REV, log, emit)
    if not sdl_install_current():
        cmake, generator = core.toolchain()
        core.follow_pin(deps / 'SDL', 'https://github.com/libsdl-org/SDL.git', core.SDL_REV, log, emit)
        core.ensure_sdl(cmake, generator, deps / 'SDL', sdl_install(), log, emit)
    return engine


def edited_script(name: str, text: str) -> str:
    """One of the engine's tables of bytes with the edits of the Lua it holds."""
    import re
    found = re.fullmatch(r'(const unsigned char \w+\[\] = \{)([^}]*)(\};\nconst unsigned int \w+ = )(\d+)(;\n*)', text)
    data = bytes(int(value, 16) for value in re.findall(r'0x([0-9a-f]{2})', found[2])) if found else b''
    if not found or len(data) != int(found[4]):
        raise GamewatchBuildError(f'The engine source {name} is not the one this converter knows.')
    data = edited(name, data.decode('utf-8'), SCRIPT_EDITS).encode('utf-8')
    rows = ',\n'.join('  ' + ', '.join(f'0x{value:02x}' for value in data[at:at + 12]) for at in range(0, len(data), 12))
    return f'{found[1]}\n{rows}\n{found[3]}{len(data)}{found[5]}'


def edited(name: str, text: str, edits: dict = EDITS) -> str:
    """One engine source with its edits; an engine whose text moved is refused, never edited blindly."""
    from .conversion_common import replace_counted
    for old, new, count in edits.get(name, ()):
        text = replace_counted(text, old, new, count=count, error=lambda place: GamewatchBuildError(
            f'The engine source {name} is not the one this converter knows ({place.strip()[:60]}).'))
    return text


def stage_engine(work: Path, engine: Path) -> None:
    """The engine's compiled sources and headers, below `work/engine`, with the edits (only what changed is written)."""
    from .conversion_common import write_if_changed
    names = {*ENGINE_SOURCES, *ENGINE_INCLUDED}
    for folder in ENGINE_HEADERS:
        names.update(path.relative_to(engine).as_posix() for path in sorted((engine / folder).glob('*.h')))
    lua = lua_checkout()
    names.update(LUA_FOLDER + path.name for path in sorted(lua.glob('*.h')) if path.name != 'ltests.h')       # ltests.h: Lua's own tests
    for name in sorted(names):
        source = lua / name.removeprefix(LUA_FOLDER) if name.startswith(LUA_FOLDER) else engine / name
        data = source.read_bytes().replace(b'\r\n', b'\n')
        if name in EDITS:
            data = edited(name, data.decode('utf-8')).encode('utf-8')
        elif name in SCRIPT_EDITS:
            data = edited_script(name, data.decode('ascii')).encode('ascii')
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
    changed = (f'-- gw-libretro\'s games/{start.script}/main.lua, changed by Retro-Recomp (retrorecomp/gamewatch_start.py): not the original\n'
               if start.before or start.edits else '')          # the zlib licence asks for it
    return (changed + start.before + text).encode('utf-8')


def _c_string(text: str) -> str:
    """A C string literal of `text` as UTF-8 bytes (octal escapes for everything outside printable ASCII)."""
    return '"' + ''.join('\\' + chr(byte) if chr(byte) in '"\\' else chr(byte) if 32 <= byte < 127 and byte != 63 else f'\\{byte:03o}'
                         for byte in text.encode('utf-8')) + '"'


def game_header(title: str, identity: str) -> str:
    """`gw_game.h`: the title, the name of its folder below datas/games and the .mgw file's SHA-256."""
    from .core import slug
    return f'#pragma once\n#define GW_TITLE {_c_string(title)}\n#define GW_NAME "{slug(title)}"\n#define GW_IDENTITY "{identity}"\n'


def project_cmake(version: str) -> str:
    """The project: the engine as a library (its warnings are its own), and the game. Its stack is Linux's 8 MB on Windows too: Lua lets a script nest two hundred
    calls of its C functions, each with a buffer of 8 KB, and Windows' 1 MB ended the game without a word."""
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
        'if(WIN32)', '  target_link_options(game PRIVATE -Wl,--subsystem,windows -Wl,--entry,mainCRTStartup -Wl,--stack,8388608)', 'endif()', ''))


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
