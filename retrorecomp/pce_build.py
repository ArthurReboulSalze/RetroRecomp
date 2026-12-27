"""The pinned PC Engine engine (pcenginerecomp): fetch it, build its hosts, emit a game's native module.

Everything the engine does is driven from here, through its own documented interfaces only:

* the checkout is `.deps/pcenginerecomp` at `pce_conversion.ENGINE_REV` (`core.follow_pin`, like the other engines);
* a game's module is emitted from the code its runs observed (`compose-observations`, then `emit-profile`, or a history with
  declared roots), run inside the converter's own Python with the checkout on the import path, in the engine's `shared` layout;
* the game itself (native/pce_main.c, pce_machine.cpp and the host kit) is built with the pinned engine as a CMake
  subproject (`pce-runtime` and `pce_add_native_module`), in the game's project folder.

Nine engine files are patched (`PATCHED_ENGINE_FILES`, our own patches, docs/UPSTREAMS.md): the game compiles our copies under `native/pce_engine/` in place of
the pinned `runtime/src/` files of the same names. Each pinned original is checked by its SHA-256 whenever the engine is fetched, so a bump of the pin cannot
pass unnoticed.
The engine names the object library of a module after a 64-digit hash, and Visual Studio
writes `<name>.dir/Release/<name>.lib` below the build folder (166 characters): the game compiles the module's sources in an
object library of its own short name instead (`game_cmake`), so a deep application folder still links. The engine refuses what it does not model (an unsupported I/O access faults), and the
converter reports that refusal; it never hides it.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import sys
from pathlib import Path
from typing import Callable

from .core import serialized_setup

ENGINE_URL = 'https://github.com/rages4calm/pcenginerecomp.git'
BUILD_TIMEOUT = 4 * 3600     # the Street Fighter II board's module takes an hour of eight compiler jobs: two jobs on a small machine need much longer


class PceBuildError(RuntimeError):
    """The engine could not be fetched, built or asked to emit."""


def _core():
    from . import core
    return core


def checkout_path() -> Path:
    return _core().ROOT / '.deps' / 'pcenginerecomp'


# Engine files the game builds from our own copy instead (our patch of the pinned engine, 20 November 2026; docs/UPSTREAMS.md):
# the engine's path, then our file under native/ and the SHA-256 of the pinned original it was made from (line endings as LF).
PATCHED_ENGINE_FILES = {
    'runtime/src/pcm.cpp': ('pce_engine/pcm.cpp', '8ca39d6f8915246a98539b296ef13e89a0991911da7cab7a69719797622f10b7'),
    'runtime/src/scanline.cpp': ('pce_engine/scanline.cpp', '57213f2d7727fb84eb14aa02f036f93ca308f1e893a33ea92a05c5c9f5aab35a'),
    'runtime/src/video.cpp': ('pce_engine/video.cpp', 'aec288fd94dc9b72543deee392e42f20460312e75cdb161a2e447ebc567e18e5'),
    'runtime/src/raster.cpp': ('pce_engine/raster.cpp', 'ef6b8cd20c53d72d03c6ef5b3e9b77625e705e1c09503eadfe361a5fecfc6d10'),
    # patch 8 (28 November 2026): the developer's disc-origin observer is not asked at every access (+1 to +3 % of the frame without it)
    'runtime/src/runtime.cpp': ('pce_engine/runtime.cpp', '7d5656a680f3d990a07f6d98b148dd36d4e530a8d612928e4fea791604dbcebf'),
    'runtime/src/block.cpp': ('pce_engine/block.cpp', '5ff04a28cba88fd411ea7004ab30f71fa8cbe7e06839495db7ae929102e07833'),
    'runtime/src/scsi.cpp': ('pce_engine/scsi.cpp', '4dc7870354ed34a576b9faa4800e2fcedb3016c7d65b40a091440675c2e6dfc0'),
    'runtime/src/adpcm.cpp': ('pce_engine/adpcm.cpp', '6721dd3d2169e149060b039cfe79a72f1a4377c7a2663bffe6b84a3d26b1dd29'),
    # patch 14 (13 December 2026): what the drive answers to a track number past the disc (players' reports), as Mednafen does
    'runtime/src/cdda.cpp': ('pce_engine/cdda.cpp', '28450e5ca8325ef14f339f055f6df6c6b9530a52a511f4ea3c3a884970d53e35'),
}
# The layout of every game's native module: the engine's `shared` one (identical guarded ranges of different bank contexts share one function): the
# Street Fighter II board's module builds in under a minute instead of eleven (28 November 2026), the same instructions.
MODULE_LAYOUT = ('--partition-layout', 'shared', '--partition-size', 1024)
# Compile options the engine's own CMake gives a file, which our copy needs too (the picture's floating point stays strict).
PATCHED_ENGINE_OPTIONS = {'runtime/src/video.cpp': ('/fp:strict', '-ffp-contract=off')}
ENGINE_PATCH_BEGIN, ENGINE_PATCH_END = '# begin engine patch', '# end engine patch'


def verify_patched_base(checkout: Path) -> None:
    """Every patched file of the checkout is the original our copy was made from (the pin moved otherwise: review the patch)."""
    import hashlib
    for relative, (_native, expected) in PATCHED_ENGINE_FILES.items():
        path = checkout / relative
        if not path.is_file():
            raise PceBuildError(f'The pinned PC Engine engine has no {relative} any more; review our patch of it (native/pce_engine).')
        if hashlib.sha256(path.read_bytes().replace(b'\r\n', b'\n')).hexdigest() != expected:
            raise PceBuildError(f'{relative} of the pinned PC Engine engine is not the file our patch was made from; review native/pce_engine.')


def engine_patch_lines(engine: str, folder: str = '${CMAKE_CURRENT_SOURCE_DIR}/engine_patch') -> list[str]:
    """CMake lines (after the engine is added as a subproject): its patched files are not compiled, our copies staged in `engine_patch/` are."""
    lines = [ENGINE_PATCH_BEGIN]
    for relative, (native, _sha) in PATCHED_ENGINE_FILES.items():
        ours = f'{folder}/{Path(native).name}'
        lines += [f'set_property(SOURCE "{engine}/{relative}" TARGET_DIRECTORY pce-runtime PROPERTY HEADER_FILE_ONLY TRUE)',
                  f'target_sources(pce-runtime PRIVATE "{ours}")']
        if relative in PATCHED_ENGINE_OPTIONS:
            msvc, other = PATCHED_ENGINE_OPTIONS[relative]
            lines += ['if(MSVC)', f'  set_source_files_properties("{ours}" TARGET_DIRECTORY pce-runtime PROPERTIES COMPILE_OPTIONS "{msvc}")',
                      'else()', f'  set_source_files_properties("{ours}" TARGET_DIRECTORY pce-runtime PROPERTIES COMPILE_OPTIONS "{other}")', 'endif()']
    return lines + [ENGINE_PATCH_END]


def stage_engine_patch(project: Path) -> None:
    """Our copies of the patched engine files, in the folder the CMake lines name."""
    from .core import ASSETS
    for _relative, (native, _sha) in PATCHED_ENGINE_FILES.items():
        _write(project / 'engine_patch' / Path(native).name, (ASSETS / 'native' / native).read_bytes().decode('utf-8').replace('\r\n', '\n'))


@serialized_setup
def ensure_engine(emit: Callable[[str], None] = print) -> Path:
    """A clean checkout of the pinned revision (cloned when absent; never reset when it carries edits). Under the shared
    setup gate like every engine fetch, so two cards converted at once on a fresh `.deps` never clone it together."""
    from .pce_conversion import ENGINE_REV
    core = _core()
    deps = core.ROOT / '.deps'
    deps.mkdir(exist_ok=True)
    checkout = checkout_path()
    core.follow_pin(checkout, ENGINE_URL, ENGINE_REV, deps / 'pcenginerecomp-setup.log', emit)
    verify_patched_base(checkout)
    return checkout


@contextlib.contextmanager
def _engine_on_path():
    source = str(checkout_path())
    sys.path.insert(0, source)
    try:
        yield
    finally:
        with contextlib.suppress(ValueError):
            sys.path.remove(source)


def engine_cli(arguments: list[str]) -> str:
    """Run one `python -m pcerecomp` command in this process; its output, or PceBuildError with it."""
    output = io.StringIO()
    with _engine_on_path(), contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
        from pcerecomp import cli
        try:
            status = cli.main([str(argument) for argument in arguments])
        except SystemExit as stop:
            status = stop.code
    if status not in (None, 0):
        raise PceBuildError(f'pcerecomp {arguments[0]} failed ({status}):\n{output.getvalue()[-4000:]}')
    return output.getvalue()


def emit_module(profile: Path, module: Path) -> dict:
    """Emit the guarded native module of a composed observation profile (`compose`) into the new folder `module`."""
    engine_cli(['emit-profile', profile, '--out', module, *MODULE_LAYOUT])
    return json.loads((module / 'module.json').read_text(encoding='utf-8'))


def listed_capture(path: Path, folder: Path, position: int) -> Path:
    """`path` as the history tool accepts it. A capture that saw instructions run from memory the engine cannot read (`unreadable_instructions`: there are no bytes to keep)
    is marked incomplete and the tool refuses it whole. Those instructions have no identity to translate and stay interpreted, counted by every run; a copy leaves them out of
    the capture's own count. A capture that dropped identities is left as it is."""
    raw = Path(path).read_bytes()
    extended = raw.startswith(b'{"format":"pce-code-capture-2"')
    head = raw.split(b'\n', 2) if extended else [raw]
    counters = json.loads(head[1] if extended else head[0])
    unreadable = counters.get('unreadable_instructions', 0)
    if not unreadable or counters.get('dropped_instructions'):
        return Path(path)
    counters.update(unreadable_instructions=0, retired_instructions=counters['retired_instructions'] - unreadable, complete=True)
    rewritten = json.dumps(counters, separators=(',', ':')).encode()
    if extended:
        rewritten = b'\n'.join((head[0], rewritten, head[2]))
    folder.mkdir(parents=True, exist_ok=True)
    copy = folder / f'{position}-{Path(path).name}'
    copy.write_bytes(rewritten)
    return copy


def compose_history(captures: list[Path], out: Path, capacity: int) -> Path:
    """Several captures, of the engine's larger format or not, as one version 2 history in the new folder `out`. Returns its index."""
    captures = [listed_capture(capture, out.parent / f'{out.name}-listed', position) for position, capture in enumerate(captures)]
    engine_cli(['compose-history', *captures, '--history-version', '2', '--capacity', capacity, '--out', out])
    return out / 'history.json'


def emit_history_module(history: Path, module: Path) -> dict:
    """Emit the guarded native module of a version 2 history into the new folder `module`."""
    engine_cli(['emit-history', history, '--out', module, *MODULE_LAYOUT])
    return json.loads((module / 'module.json').read_text(encoding='utf-8'))


def emit_roots_module(roots: Path, image: Path, history: Path, module: Path) -> dict:
    """Emit the guarded native module of a history and of paths declared as roots (their format holds numbers; the engine reads the bytes from `image`)."""
    engine_cli(['emit-roots', roots, '--image', image, '--history', history, '--out', module, *MODULE_LAYOUT])
    return json.loads((module / 'module.json').read_text(encoding='utf-8'))


# The engine's static discovery (its docs/STATIC_DISCOVERY.md): from entry points, direct jumps and branches, and calls with their balanced returns, in the
# card's own bytes. The engine refuses a report past its size bound (Boxyboy at 8 levels of calls): the settings are tried from the widest to the most sober.
# Its wider policies (register and stack facts, jump tables) were refused on the first card measured and are not tried.
DISCOVERY_LADDER = (('calls, 8 levels', ('--call-depth', 8)), ('calls, 2 levels', ('--call-depth', 2)), ('direct jumps and branches', ()))
DISCOVERY_BOUNDS = ('--limit', 1048576, '--context-limit', 4096)


def discover_roots(seeds: Path, image: Path, rom_bytes: int, out: Path, options: tuple = DISCOVERY_LADDER[0][1]) -> Path:
    """The engine's static candidates from the entry points `seeds` (pce-declared-roots-1) over the whole card `image` (`rom_bytes` once decoded): the new
    folder `out`; returns its roots, which hold the entry points too. A candidate is not an observation: nothing ran it."""
    engine_cli(['discover-roots', seeds, '--image', image, '--rom-range', f'0:{rom_bytes}', *options, *DISCOVERY_BOUNDS, '--out', out])
    return out / 'roots.json'


def compose(captures: list[Path], out: Path) -> Path:
    """Several captures of one game as one observation profile (`compose-observations`), for one module."""
    engine_cli(['compose-observations', *captures, '--out', out])
    return out


# ------------------------------------------------------------------ the game project

# Files of native/ a PC Engine game is built from beside the host kit (hostkit.stage) and the feedback recorder
# (feedback.stage): the bridge to the engine, the game's entry, the quick-state file of the 16-bit family, the menu.
GAME_FILES = ('pce_main.c', 'pce_machine.cpp', 'pce_machine.h', 'pce_machine_internal.hpp', 'pce_snapshot.cpp', 'pce_snapshot.h', 'pce_backup.c', 'pce_backup.h', 'cart_save.c', 'cart_save.h', 'save_read.h', 'save_set_aside.h', 'console16_state.c', 'console16_state.h',
              'console16_video.h', 'platform_io.c', 'platform_io.h', 'embedded_resources.h', 'retro_menu.c',
              'retro_menu.h', 'font6x10.h', 'font10x20.h', 'runtime_i18n.h', 'runtime_catalog.inc', 'retro_keyboard.h',
              'display_settings.h', 'autofire.h', 'game_options.h', 'audio_filter.h', 'audio_cushion.h',
              'scanline_sdl.h', 'scanlines.h', 'xbr_sdl.h', 'xbr_filter.h', 'scale2x.h')
STATE_SYSTEM = 5      # the quick-state header's machine number (1 Mega Drive, 2 Super Nintendo, 3 Neo Geo, 4 CPS-1)


def _write(path: Path, text: str) -> bool:
    from .conversion_common import write_if_changed
    return write_if_changed(path, text.encode('utf-8'))


def state_config(card, title: str, disc_files: tuple = ()) -> str:
    """Quick states load only into the same HuCard, the same engine revision and the same bridge sources (the PC Engine CD adds its disc files and
    its disc, `card` being then the disc's input: its `sha256` is the disc's digest)."""
    import hashlib
    from .core import ASSETS, executable_name
    from .pce_conversion import ENGINE_REV
    abi = hashlib.sha256(b'PCE-frame-state-v1:' + ENGINE_REV.encode())
    for name in ('pce_machine.cpp', 'pce_machine.h', 'pce_main.c', *disc_files, *(native for native, _sha in PATCHED_ENGINE_FILES.values())):
        abi.update((ASSETS / 'native' / name).read_bytes())
    if os.name != 'nt':
        from .platforms import target_id
        abi.update(target_id().encode())
    stem = Path(executable_name(title)).stem if os.name == 'nt' else executable_name(title)
    return (f'#pragma once\n#define RR16_STATE_SYSTEM {STATE_SYSTEM}\n#define RR16_STATE_PAL 0\n'
            f'#define RR16_STATE_ROM {json.dumps(card.sha256)}\n#define RR16_STATE_ABI {json.dumps(abi.hexdigest())}\n'
            f'#define RR16_STATE_NAME {json.dumps(stem)}\n')


def game_cmake(module: Path | None, version: str, *, disc: bool = False, family: str = 'pce') -> str:
    """The game's CMake project: the pinned engine as a subproject, its module, the bridge, the kit, SDL2. A PC Engine CD game (`disc`) also builds
    libchdr as a static library and the disc provider and pack reader, and defines RR_PCE_DISC for the bridge and the entry."""
    from . import hostkit
    engine = checkout_path().as_posix()
    if module is None:
        module_line = f'pce_add_native_module(PCE_MODULE MODULE "{engine}/runtime/src/no_module.cpp")'
    else:
        module_line = (f'pce_add_native_module(PCE_MODULE MODULE "{(module / "module.cpp").as_posix()}" '
                       f'MANIFEST "{(module / "module.json").as_posix()}")')
    kit = ' '.join(hostkit.sources(family))
    disc_sources = ' pcecd_disc.cpp pcecd_pack.c' if disc else ''
    libchdr_lines = []
    if disc:
        from . import pcecd_build
        libchdr_lines = pcecd_build.libchdr_cmake_lines()
    lines = [
        'cmake_minimum_required(VERSION 3.20)',
        'project(RetroPce LANGUAGES C CXX)',
        'set(CMAKE_C_STANDARD 11)',
        'set(CMAKE_CXX_STANDARD 20)',
        'set(CMAKE_CXX_STANDARD_REQUIRED ON)',
        'set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")',
        'if(MSVC)', '  add_compile_options(/utf-8 /wd4996 /wd4244 /wd4267)', 'endif()',
        'set(PCE_BUILD_TOOLS OFF CACHE BOOL "" FORCE)',
        'set(PCE_BUILD_TESTS OFF CACHE BOOL "" FORCE)',
        'set(PCE_BUILD_DESKTOP OFF CACHE BOOL "" FORCE)',
        f'add_subdirectory("{engine}" engine EXCLUDE_FROM_ALL)',
        *engine_patch_lines(engine),
        *libchdr_lines,
        module_line,
        # The engine's own target (named after a SHA-256, 75 characters) validates the manifest and lists the sources; it is
        # never built. Its object folder and library (166 characters under the build folder) passed Windows' 260-character
        # limit in a deep application folder (LNK1104), so the sources are compiled in an object library with a short name.
        'get_target_property(PCE_MODULE_SOURCES ${PCE_MODULE} SOURCES)',
        'add_library(pce_module OBJECT ${PCE_MODULE_SOURCES})',
        'target_link_libraries(pce_module PUBLIC pce-runtime)',
        'set_target_properties(pce_module PROPERTIES CXX_EXTENSIONS OFF)',
        'if(WIN32)', '  enable_language(RC)', 'else()', '  enable_language(ASM)', 'endif()',
        'find_package(SDL2 CONFIG REQUIRED)',
        f'add_executable(game pce_main.c pce_machine.cpp pce_snapshot.cpp pce_backup.c cart_save.c {kit} console16_state.c retro_menu.c{disc_sources}',
        '  $<TARGET_OBJECTS:pce_module>)',
        'target_include_directories(game PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}")',
        'if(WIN32)', '  target_sources(game PRIVATE content.rc)',
        '  target_link_libraries(game PRIVATE shell32 user32 gdi32)',
        'else()', '  target_sources(game PRIVATE embedded_resources.c embedded_resources.S)',
        '  target_link_libraries(game PRIVATE m)', 'endif()',
        f'target_link_libraries(game PRIVATE pce-runtime {"chdr-static " if disc else ""}SDL2::SDL2-static)',
        f'target_compile_definitions(game PRIVATE SDL_MAIN_HANDLED{" RR_PCE_DISC=1" if disc else ""} [[RR_RECOMP_VERSION="{version}"]])',
        'if(MSVC)', '  target_link_options(game PRIVATE /SUBSYSTEM:WINDOWS /ENTRY:mainCRTStartup)', 'endif()',
        'if(WIN32 AND NOT MSVC)',
        '  target_link_options(game PRIVATE -Wl,--subsystem,windows -Wl,--entry,mainCRTStartup)', 'endif()',
    ]
    return '\n'.join(lines) + '\n'


# The games that take more than two players through the multitap, keyed by the dump (a reviewed table, never a condition on a game in code): the players of
# the dump, at most four (a room seats four; the console takes five). A game that is not listed takes two. Bomberman '93 reads the multitap for up to five.
# The console has one pad port, so every game built for two players or more is built with the multitap plugged: without it the engine reads pad 1 for
# every port and pad II of a two-player game copies pad I (docs/PC_ENGINE.md, "Multiplayer").
MULTITAP_PLAYERS = {
    '678a097de779f3b24fc535e1de55448b754be6abe203a060e8f43c5c78899c8e': 4,    # Bomberman '93 (USA)
}


def players_of(card) -> int:
    """The players a converted game is built for: its entry of MULTITAP_PLAYERS, else two."""
    return MULTITAP_PLAYERS.get(card.sha256, 2)


def prepare_game(project: Path, card, *, title: str, module: Path | None = None, players: int = 2,
                 presentation: dict | None = None) -> dict:
    """A playable game project: the bridge, the kit, the emitted `module` (or none: everything interpreted) and the
    HuCard file embedded as resource 103, decoded by the engine with the reader's explicit header and bit order."""
    import hashlib
    from . import __version__, hostkit
    from .core import ASSETS, executable_name
    from .feedback import stage
    from .metadata import write_game_metadata
    project.mkdir(parents=True, exist_ok=True)
    for name in GAME_FILES:
        _write(project / name, (ASSETS / 'native' / name).read_text(encoding='utf-8'))
    stage_engine_patch(project)
    hostkit.stage(project, 'pce')
    from .notices import notice_text
    _write(project / 'notices.txt', notice_text('pce'))
    rom = project / 'hucard.pce'
    from .pce_rom import file_bytes
    data = file_bytes(card.path)
    if hashlib.sha256(data).hexdigest() != card.sha256:
        raise PceBuildError('The HuCard changed while it was being converted.')
    rom_changed = not rom.is_file() or rom.read_bytes() != data
    if rom_changed:
        rom.write_bytes(data)
    icon, artwork = False, {'embedded': False, 'source': 'disabled'}
    if presentation is not None:
        from .artwork import prepare_icon
        from .paths import boxart_cache_directory
        artwork = prepare_icon(project, presentation['rom_path'], title,
            presentation.get('boxart_dir') or _core().ROOT / 'BoxArt', explicit=presentation.get('cover'),
            online=presentation.get('online_cover', True), enabled=presentation.get('use_cover', True),
            cache_directory=boxart_cache_directory('pce'), system_id='pce', emit=presentation.get('emit', print))
        icon = artwork['embedded']
    (project / 'artwork.json').write_text(json.dumps(artwork, indent=2), encoding='utf-8')
    metadata = write_game_metadata(project, title, executable_name(title), light_phaser=False, icon=icon,
                                   standard='ntsc', system_id='pce')
    (project / 'export-identity.bin').write_bytes(b'[Retro-Recomp]\0' + card.sha256.encode('ascii') + b'\0')
    _write(project / 'content.rc', '#pragma code_page(65001)\n103 RCDATA "hucard.pce"\n203 RCDATA "notices.txt"\n'
                                   '205 RCDATA "export-identity.bin"\n#include "game_resources.rc"\n')
    if rom_changed and (project / 'content.rc').is_file():
        (project / 'content.rc').touch()   # the resource compiler does not track the file it includes
    from .resources import embed_resources
    embed_resources(project, {103: rom, 203: project / 'notices.txt', 205: project / 'export-identity.bin'})
    six = card.board == 'sf2'
    seats = max(1, min(players, 4))
    _write(project / 'pce_game.h', '#pragma once\n#include "pce_machine.h"\n'
           f'#define RR_PCE_TITLE {json.dumps(title)}\n#define RR_PCE_VERSION {json.dumps(__version__)}\n'
           f'#define RR_PCE_BOARD {"PCE_BOARD_SF2" if six else "PCE_BOARD_BASE"}\n'
           f'#define RR_PCE_COPIER_HEADER {int(card.header == "copier512")}\n'
           f'#define RR_PCE_BIT_REVERSED {int(card.encoding == "bit-reversed")}\n'
           f'#define RR_PCE_PAD_BUTTONS {6 if six else 2}\n#define RR_PCE_MULTITAP {int(seats > 1)}\n'
           f'#define RR_PCE_PLAYERS {seats}\n')
    _write(project / 'retro16_state_config.h', state_config(card, title))
    _write(project / 'CMakeLists.txt', game_cmake(module, __version__))
    stage(project, 'pce', card.sha256)
    return {'artwork': artwork, 'windows_metadata': metadata, 'pad_buttons': 6 if six else 2,
            'multitap': seats > 1, 'players': seats}


def build_game(project: Path, emit: Callable[[str], None] = print) -> Path:
    """Build the game project's `game` target against the static SDL2 of the converter."""
    from .platforms import build_executable, sdl_install, sdl_library
    core = _core()
    sdl = sdl_install()
    if not (sdl / sdl_library()).exists():
        _, sdl, _, _ = core.dependencies(emit)
    cmake, generator = core.toolchain()
    log = project / 'build.log'
    core.run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *core.cmake_target_args(),
              f'-DCMAKE_PREFIX_PATH={Path(sdl).as_posix()}'], log=log, emit=emit, timeout=BUILD_TIMEOUT)
    core.run([cmake, '--build', project / 'build', '--config', 'Release', '--target', 'game', '--parallel',
              core.build_jobs()], log=log, emit=emit, timeout=BUILD_TIMEOUT)
    return build_executable(project / 'build', 'game')
