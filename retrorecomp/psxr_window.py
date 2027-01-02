"""The window of a game on PSXRecomp: our own main over the host kit (native/psxr_machine/psxr_main.c), linked beside the engine.

The engine's sources stay as they are: seven names of its main.cpp, one of its savestate.c and one of its boot_state.c are given to our file (HOOKS, STATE_HOOKS, SNAPSHOT_HOOKS), and its
main() is the SDL_main that SDL's header makes of it, called by ours. The checks run a build with the engine's diagnostics and no window; the played game is the plain
build of the same sources, and the conversion compares what both consoles do (`psxr_conversion.same_console`)."""
import json
from pathlib import Path

from . import hostkit
from .paths import ASSETS

# The kit's own parts: what every machine's game compiles beside native/hostkit (psx_build.GAME_FILES has more, for its core and its states).
FILES = ('platform_io.c', 'platform_io.h', 'embedded_resources.h', 'console16_video.h', 'retro_menu.c', 'retro_menu.h', 'font6x10.h', 'font10x20.h',
         'runtime_i18n.h', 'runtime_catalog.inc', 'retro_keyboard.h', 'display_settings.h', 'autofire.h', 'game_options.h', 'audio_filter.h',
         'audio_cushion.h', 'scanline_sdl.h', 'scanlines.h', 'xbr_sdl.h', 'xbr_filter.h', 'scale2x.h', 'save_set_aside.c', 'save_set_aside.h', 'save_read.h',
         'psx_controls.h')     # the controls, the other core's too
MAIN, VIDEO = 'psxr_machine/psxr_main.c', ('psxr_machine/psxr_video.h', 'psxr_machine/psxr_video.c', 'psxr_machine/psxr_match.inc', 'psxr_machine/psxr_gun.inc')
PACK = ('psxr_machine/psxr_pack.hpp', 'psxr_machine/psxr_pack.cpp')
HOOKS = {'gpu_set_vblank_callback': 'rr_psxr_vblank', 'spu_output_pop': 'rr_psxr_sound', 'memcard_init_slots': 'rr_psxr_cards',
         'debug_server_set_shutdown_callback': 'rr_psxr_stop', 'freeze_heartbeat_start': 'rr_psxr_watch',
         'GetModuleFileNameW': 'rr_psxr_module', 'psx_frontend_on_savestate_loaded': 'rr_psxr_restored'}
STATE_HOOKS = {'cdrom_accelerate_after_savestate': 'rr_psxr_drive_as_saved'}       # of its savestate.c
SNAPSHOT = ('boot_state.c', 'boot_state_capture_jobs.c')     # the second includes the first; the engine compiles the one its options ask for
SNAPSHOT_HOOKS = {'getenv': 'rr_psxr_setting'}            # of its boot_state.c, which leaves three parts of the console out of a state unless its debug build is asked for them


def stage(project: Path, *, title: str, identity: str, description: str, sheets: list[str], guns: tuple[int, int] = (0, 0), gun_choice: int = 0) -> Path:
    """Our main, the kit and this game's names in `project/window`; the folder. `description`: the engine's of the game, without its discs: the
    game writes where they are itself, from the names of their `sheets`. `guns`: 1 for a GunCon in that port, and `gun_choice` psx_guns.py's (psxr_conversion.guns_of)."""
    from .conversion_common import write_if_changed
    from .core import executable_name
    from .psxr_conversion import state_build
    from .feedback import stage as stage_feedback
    folder = project / 'window'
    folder.mkdir(parents=True, exist_ok=True)
    for name in (*FILES, MAIN, *VIDEO, *PACK):
        write_if_changed(folder / Path(name).name, (ASSETS / 'native' / name).read_bytes())
    hostkit.stage(folder, 'psx')
    stage_feedback(folder, 'psx', identity, cmake=False)     # the kit links the recorder; this main never starts it
    write_if_changed(folder / 'psxr_game.h', (
        f'#pragma once\n#define RR_PSXR_TITLE {json.dumps(title)}\n#define RR_PSXR_STATE_NAME {json.dumps(Path(executable_name(title)).stem)}\n'
        f'#define RR_PSXR_DISC_SHA {json.dumps(identity)}\n#define RR_PSXR_STATE_BUILD {json.dumps(state_build())}\n#define RR_PSXR_SHEETS {", ".join(map(json.dumps, sheets))}\n'
        f'#define RR_PSX_GUN1 {guns[0]}\n#define RR_PSX_GUN2 {guns[1]}\n#define RR_PSX_GUN_CHOICE {gun_choice}\n'
        f'#define RR_PSXR_DESCRIPTION {json.dumps(description)}\n').encode('utf-8'))
    return folder


def cmake(folder: Path, sdl: Path, target: str, *, checked: bool, alone: bool = False) -> tuple[str, ...]:
    """The lines after the engine's target: our objects, compiled with our own options, and the names main.cpp calls. `checked`: the build of
    the checks, which opens no window; else the game a player opens. `alone`: our C files only, for a check without the engine."""
    from . import __version__
    sources = ('psxr_main.c', 'psxr_video.c', *('hostkit/' + name for name in hostkit.SHELL), 'retro_menu.c', 'runtime_feedback.c', 'save_set_aside.c')
    def given(source, names):
        renamed = ' '.join(f'{theirs}={ours}' for theirs, ours in names.items())
        return f'set_property(SOURCE "${{PSXRECOMP_ROOT}}/runtime/src/{source}" APPEND PROPERTY COMPILE_DEFINITIONS {renamed})'
    return (
        'add_library(rr_window OBJECT ' + ' '.join(f'"{(folder / name).as_posix()}"' for name in sources) + ')',
        f'target_include_directories(rr_window PRIVATE "{folder.as_posix()}" "{(sdl / "include" / "SDL2").as_posix()}" "${{PSXRECOMP_ROOT}}/runtime/include")',
        f'target_compile_definitions(rr_window PRIVATE SDL_MAIN_HANDLED RR_PSXR_CHECKED={int(checked)} [[RR_RECOMP_VERSION="{__version__}"]])',
        'target_compile_options(rr_window PRIVATE -O2)',
        f'target_sources({target} PRIVATE $<TARGET_OBJECTS:rr_window>)',
        *([f'target_sources({target} PRIVATE "{(folder / Path(PACK[1]).name).as_posix()}")'] if not alone else []),
        given('main.cpp', HOOKS), given('savestate.c', STATE_HOOKS), *(line for source in SNAPSHOT for line in (given(source, SNAPSHOT_HOOKS),
        f'set_property(SOURCE "${{PSXRECOMP_ROOT}}/runtime/src/{source}" APPEND PROPERTY COMPILE_OPTIONS -UPSX_NO_DEBUG_TOOLS)')))
