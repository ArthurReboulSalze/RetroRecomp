"""The sources of the host kit that exported games link (docs/HOST_KIT.md).

The player shell of a generated game (window, picture, controls, menus,
audio output, quick-state requests) is a set of files below native/hostkit: a
shell shared by every machine, and one adapter per machine (phase 1: Mega Drive,
Super Nintendo, Neo Geo, CPS-1; phase 2: NES; phase 4: Master System and Game Gear,
which share one adapter; phase 5: Game Boy). This module lists
them and copies them into a game project. It is a host input: a change here or
in the kit upgrades an export without rediscovering its code, and the headless
runs that discover and validate a game never use the shell.
"""
from pathlib import Path

from .paths import ASSETS
from .systems.registry import all_profiles

HEADERS = ('hostkit.h', 'hostkit_internal.h', 'hostkit_session.h',
           'hostkit_home.h')    # where a game keeps its files: beside it, or in a bundle's folder (docs/BUNDLES.md)
SHELL = tuple(f'shell/rrhk_{name}.c' for name in
              ('audio', 'events', 'input', 'main', 'menu', 'options', 'pointer', 'ring', 'timing', 'video'))
# Shell files rrhk_main.c includes (staged beside it, never compiled by themselves): multiplayer stays out of every machine's
# build list, so the machines that compile the kit from their own CMake file need no change.
SHELL_INCLUDED = ('shell/rrhk_session.inc', 'shell/rrhk_chat.inc',   # rrhk_session.inc includes the chat
                  'shell/rrhk_crt_shader.inc', 'shell/rrhk_crts.inc',   # rrhk_video.c: the CRT looks' GPU pass (D35)
                  'shell/rrhk_lcd_sameboy.inc', 'shell/rrhk_lcd_gbc.inc', 'shell/rrhk_crt_hyllian.inc',   # rrhk_crt_shader.inc: more looks on the card (16 December 2026)
                  'shell/rrhk_fit.inc',   # rrhk_menu.c: « Fit the picture », the player's own size (D65, 13 December 2026)
                  'shell/rrhk_help.inc',   # rrhk_menu.c: the F1 page (D66, 14 December 2026)
                  'shell/rrhk_mice.inc',   # rrhk_pointer.c: two mice, one gun each (28 November 2026)
                  'shell/rrhk_motion.inc',   # rrhk_pointer.c: a pad's gyro and touchpad as a gun's aim or a mouse (D47, 3 December 2026)
                  'shell/rrhk_wheel.inc',   # rrhk_input.c: wheels and pedals (D40, 2 December 2026)
                  'shell/rrhk_flash.inc',   # rrhk_video.c: a light gun's flash, not shown to the player (D64, 13 December 2026)
                  'shell/rrhk_light.inc',   # rrhk_input.c: a pad's light (D61, 7 December 2026); also the converter's bridge
                  'shell/rrhk_place.inc',   # rrhk_input.c: a default button by its place on the pad in hand (D73, 30 December 2026)
                  'shell/rrhk_rewind.inc',   # rrhk_main.c: rewind, held in play, off by default (D53, 6 December 2026)
                  'shell/rrhk_profile_switch.inc',   # rrhk_input.c: this game's own settings, switched on F2 (D36, 3 December 2026)
                  'shell/rrhk_touch.inc',   # rrhk_events.c: the menus by finger and with the mouse (26 December 2026)
                  'shell/rrhk_padkeys.inc',   # rrhk_menu.c: a machine's key on a control of the pad (D48, 3 December 2026)
                  'shell/rrhk_bundle.inc',   # rrhk_menu.c: « Switch game » of a bundle's game (docs/BUNDLES.md)
                  'shell/rrhk_heavy.inc',   # rrhk_main.c: a resolution too heavy for this PC, said once (D72, 28 December 2026)
                  'shell/rrhk_refresh.inc',   # rrhk_main.c: the screen's rate in full screen (D54, 6 December 2026)
                  'shell/rrhk_shot.inc',   # rrhk_main.c: screenshots (D43, 3 December 2026)
                  'shell/rrhk_saves.inc',   # rrhk_main.c: the save menu, slots with their pictures (the first F2 tile)
                  'shell/rrhk_pack.inc',    # rrhk_main.c: deflate and inflate; the packed quick states and pictures
                  'shell/rrhk_icon.inc',    # rrhk_main.c: the window's icon, unpacked beside the opening (elsewhere than on Windows)
                  'shell/rrhk_resume.inc',   # rrhk_main.c: « Resume last session » (D38, 29 November 2026)
                  'shell/rrhk_last_session.inc',   # rrhk_resume.inc: one that a newer save makes past, kept with its date (28 December 2026)
                  'shell/rrhk_restart.inc',   # rrhk_main.c: a game that starts itself again comes back in front (D71)
                  'shell/rrhk_script.inc')   # rrhk_main.c: a test run's controls from a script (3 December 2026)
# The adapter file of each machine on the kit, below native/hostkit: the profile's `host_adapter` (the Master
# System and the Game Gear share one; an adapter an engine's own platform file includes, `.inc`, is staged but
# not compiled by itself). A new machine adds no line here.
ADAPTERS = {profile.id: profile.host_adapter for profile in all_profiles() if profile.host_adapter}
# A piece several adapters include and that no build lists by itself: staged beside the adapter that includes it.
ADAPTER_PIECES = ('adapters/rrhk_sprite_option.inc', 'adapters/rrhk_save_held.inc')


def sources(family: str) -> list[str]:
    """The kit's C files of one machine, as the project-relative paths a build lists."""
    return ['hostkit/' + name for name in (*SHELL, ADAPTERS[family]) if name.endswith('.c')]


def word_table(family: str) -> str:
    """The machine's own game-menu words (stamps after 1.15.0, P4): the table named after its adapter,
    words/<group>.inc for adapters/rrhk_<group>.*, generated by tools/build_languages.py from the locales' section
    runtime:<group> and registered in its RrhkMachine (`words`). '' when the adapter has none."""
    group = Path(ADAPTERS[family]).stem.removeprefix('rrhk_')
    return f'words/{group}.inc' if (ASSETS / 'native/hostkit/words' / f'{group}.inc').is_file() else ''


def adapter_includes(family: str) -> list[str]:
    """The shared adapter pieces the machine's adapter includes that are staged with it (ADAPTER_PIECES, below native/hostkit),
    then its own word table (word_table)."""
    adapter = (ASSETS / 'native/hostkit' / ADAPTERS[family]).read_text(encoding='utf-8')
    return [*(name for name in ADAPTER_PIECES if f'#include "hostkit/{name}"' in adapter), *filter(None, [word_table(family)])]


def stage(project: Path, family: str) -> list[str]:
    """Copy the kit's headers, shell and the machine's adapter into `project/hostkit`; returns the C files to compile."""
    for name in (*HEADERS, *SHELL, *SHELL_INCLUDED, ADAPTERS[family], *adapter_includes(family)):
        target = project / 'hostkit' / name
        data = (ASSETS / 'native/hostkit' / name).read_bytes()
        if target.is_file() and target.read_bytes() == data:
            continue  # keep the timestamp: an unchanged file rebuilds nothing
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return sources(family)
