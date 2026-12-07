"""Constants and small helpers shared by the interface modules."""
from __future__ import annotations

import os

from . import online
from .i18n import tr
from .systems import available_profiles
from .updater import UpdateConnectionError, UpdateServiceError
from .platforms import target_id


PROFILES = available_profiles()


LOCAL_PLATFORM = 'windows-x64' if os.name == 'nt' else target_id()
PLATFORMS = {LOCAL_PLATFORM: 'Windows version' if os.name == 'nt' else 'Linux version'}
# The window's side margin: the header's banner and fields, every row of the body and the status bar keep it, so the
# panels' edges line up with the green dot (bottom-left corner) and the gold squares (bottom-right corner).
EDGE = 12
# The status bar's marks: the dot and the squares' outer edges sit EDGE from the window's side and bottom.
STATUS_MARK = 12
HELP_URL = 'https://github.com/ArthurReboulSalze/RetroRecomp/blob/main/docs/INDEX.md'
# The FAQ when the site's own page does not answer (3 December 2026: the site's page comes later).
FAQ_FALLBACK_URL = 'https://github.com/ArthurReboulSalze/RetroRecomp/blob/main/docs/FAQ.md'
# The Retro-Recomp community's Discord server (Arthur, 21 Nov 2026), opened by the toolbar's Discord button.
DISCORD_URL = 'https://discord.gg/VZeJYfNZgz'
MULTIPLAYER_URL = 'https://github.com/ArthurReboulSalze/RetroRecomp/blob/main/docs/MULTIPLAYER.md'
UPX_SOURCE_URL = ('https://github.com/ArthurReboulSalze/RetroRecomp/blob/'
                  '3846c13bf21575ecb9dbaecead2943f72403e5c9/licenses/upx-5.3.0-src.tar.xz')


def update_error_text(error: Exception | str, language: str) -> str:
    """Keep network diagnostics out of the player-facing update dialog."""
    if isinstance(error, UpdateConnectionError):
        return tr('update_connection_failed', language)
    if isinstance(error, UpdateServiceError):
        return tr('update_service_failed', language)
    return tr('update_failed', language, error=str(error))


UPSTREAM_CREDITS = (
    ('Master System', (
        ('mstan/smsggrecomp', 'https://github.com/mstan/smsggrecomp', 'credits_sms_recompiler'),
        ('mstan/z80-recomp-core', 'https://github.com/mstan/z80-recomp-core', 'credits_native_core'),
        ('superzazu/z80', 'https://github.com/superzazu/z80', 'credits_reference_cpu'),
    )),
    ('Game Gear', (
        ('mstan/smsggrecomp', 'https://github.com/mstan/smsggrecomp', 'credits_sms_recompiler'),
        ('mstan/z80-recomp-core', 'https://github.com/mstan/z80-recomp-core', 'credits_native_core'),
        ('superzazu/z80', 'https://github.com/superzazu/z80', 'credits_reference_cpu'),
    )),
    ('Game Boy', (
        ('arcanite24/gb-recompiled', 'https://github.com/arcanite24/gb-recompiled', 'credits_recompiler'),
    )),
    ('Nintendo NES', (
        ('mstan/nesrecomp', 'https://github.com/mstan/nesrecomp', 'credits_recompiler'),
    )),
    ('Mega Drive', (
        ('mstan/segagenesisrecomp', 'https://github.com/mstan/segagenesisrecomp', 'credits_recompiler'),
        ('mstan/m68k-recomp-core', 'https://github.com/mstan/m68k-recomp-core', 'credits_68000'),
    )),
    ('Super Nintendo', (
        ('RetroPortingToolKit/snesrecomp', 'https://github.com/RetroPortingToolKit/snesrecomp', 'credits_recompiler'),
    )),
    ('Neo Geo', (
        ('libretro/geolith-libretro', 'https://github.com/libretro/geolith-libretro', 'credits_hardware'),
        ('carmiker/lithogen', 'https://github.com/carmiker/lithogen', 'credits_cartridge_loader'),
        ('mstan/segagenesisrecomp', 'https://github.com/mstan/segagenesisrecomp', 'credits_68000'),
    )),
    ('Capcom CPS-1', (
        ('mamedev/mame', 'https://github.com/mamedev/mame', 'credits_cps1_board'),
        ('aaronsgiles/ymfm', 'https://github.com/aaronsgiles/ymfm', 'credits_cps1_sound'),
        ('libretro/geolith-libretro', 'https://github.com/libretro/geolith-libretro', 'credits_cps1_cpu'),
        ('mstan/m68k-recomp-core', 'https://github.com/mstan/m68k-recomp-core', 'credits_68000'),
    )),
    ('Sharp X68000', (
        ('hissorii/px68k', 'https://github.com/hissorii/px68k', 'credits_x68_hardware'),
        ('libretro/geolith-libretro', 'https://github.com/libretro/geolith-libretro', 'credits_x68_cpu'),
        ('mstan/segagenesisrecomp', 'https://github.com/mstan/segagenesisrecomp', 'credits_68000'),
        ('mstan/m68k-recomp-core', 'https://github.com/mstan/m68k-recomp-core', 'credits_68000'),
        ('libretro/px68k-libretro', 'https://github.com/libretro/px68k-libretro', 'credits_x68_reference'),
    )),
    ('Capcom CPS-2', (
        ('mamedev/mame', 'https://github.com/mamedev/mame', 'credits_cps2_board'),
        ('libretro/geolith-libretro', 'https://github.com/libretro/geolith-libretro', 'credits_cps1_cpu'),
        ('mstan/m68k-recomp-core', 'https://github.com/mstan/m68k-recomp-core', 'credits_68000'),
    )),
    ('PC Engine / TurboGrafx-16', (
        ('rages4calm/pcenginerecomp', 'https://github.com/rages4calm/pcenginerecomp', 'credits_recompiler'),
    )),
    ('PC Engine CD / TurboGrafx-CD', (
        ('rages4calm/pcenginerecomp', 'https://github.com/rages4calm/pcenginerecomp', 'credits_recompiler'),
        ('rtissera/libchdr', 'https://github.com/rtissera/libchdr', 'credits_chd'),
    )),
    ('Game Boy Advance', (
        ('mstan/gbarecomp', 'https://github.com/mstan/gbarecomp', 'credits_recompiler'),
        ('mstan/arm-recomp-core', 'https://github.com/mstan/arm-recomp-core', 'credits_arm_core'),
    )),
    # Credited before they join the converter: their upstreams are chosen and in use on the specialists' branches.
    ('Commodore Amiga', (
        ('dirkwhoffmann/vAmiga', 'https://github.com/dirkwhoffmann/vAmiga', 'credits_amiga_hardware'),
        ('temisu/ancient', 'https://github.com/temisu/ancient', 'credits_amiga_crunchmania'),
        ('mstan/m68k-recomp-core', 'https://github.com/mstan/m68k-recomp-core', 'credits_68000'),
    )),
    ('Atari ST', (
        ('hatari/hatari', 'https://github.com/hatari/hatari', 'credits_atarist_hardware'),
    )),
    ('Nintendo 64', (
        ('libretro/mupen64plus-libretro-nx', 'https://github.com/libretro/mupen64plus-libretro-nx', 'credits_n64_machine'),
    )),
    ('Sony PlayStation', (
        ('libretro/beetle-psx-libretro', 'https://github.com/libretro/beetle-psx-libretro', 'credits_psx_machine'),
    )),
    ('Adventure (ScummVM)', (
        ('scummvm/scummvm', 'https://github.com/scummvm/scummvm', 'credits_scummvm_engine'),
        ('freetype/freetype', 'https://github.com/freetype/freetype', 'credits_scummvm_font'),
    )),
)
# People outside the project whose work is in it, oldest first: the name, the address of the contribution (it opens on a
# click), the key of the line that says what it brought. Shown in the credits after « Made by Retro-Recomp » (Arthur,
# 4 December 2026); a new contributor is one row here and one line in the eight languages.
CONTRIBUTORS = (
    ('popcar2', 'https://github.com/ArthurReboulSalze/RetroRecomp/pull/11', 'credits_contributor_snes_rom_map'),
)
# A line under a machine's name in the credits: its terms, or where it stands.
UPSTREAM_CREDIT_NOTES = {
    'Sharp X68000': 'credits_x68_status',
    'Adventure (ScummVM)': 'credits_emulated',
}


def typed_pseudonym(typed, proposed):
    """The pseudonym the sign-in sends: the field's text once the player
    changed the proposal, else None. Then the server generates one and marks it
    as generated, so the header's invitation and the pseudonym dialog still
    offer to choose one."""
    name = ' '.join(str(typed).split())
    return name if name and name != ' '.join(str(proposed).split()) else None


# Sending discoveries needs the Retro-Recomp web service (online.py); until it
# opens, the closing card offers to recompile and its Send button stays off.
SENDING_AVAILABLE = online.sending_available()
# During a long batch, new discoveries also leave every 15 minutes (one request then).
SEND_EVERY = 15 * 60
UPDATE_CHECK_EVERY = 6 * 3600   # seconds between two start-up looks for something new


def base_is_newer(info) -> bool:
    """A base check that found a published base beyond the local one."""
    return (isinstance(info, dict) and not info.get('error')
            and bool(info.get('newer')) and info.get('latest') is not None)
CLOSING_SEND = 10   # seconds a closing window waits for a send left waiting
BUSY_SEND_RETRY = 30   # seconds a waiting send waits again behind an import, export or ROM search


# Preferences that only the interface reads: never passed to a conversion. The
# Neo Geo converter refuses unknown keywords, so a key missing here fails every
# Neo Geo conversion (1.5.4 shipped `discoveries_waiting` that way); the test
# test_gui_state.InterfacePreferences checks the list against `preferences()`.
INTERFACE_PREFERENCES = ('coverage_default_revision', 'gb_validation_default_revision', 'custom_output',
                         'system_mode', 'platform', 'feedback_paths', 'rom_paths', 'send_after_batch',
                         # Read by packing.set_compression before the batch (the window), never by a converter.
                         'compress_games',
                         'startup_update_check', 'last_update_check', 'discoveries_waiting',
                         # Start in the front-end (and in full screen): read by the window at start only.
                         'start_front_end', 'start_front_end_fullscreen',
                         # The front-end's actions menu, a wheel or the whole list: read by the front-end as it draws it.
                         'front_end_menu',
                         # « Pad light » (HOST_KIT D61): the window lights its pads and copies it into the games' settings files.
                         'pad_light',
                         # Where the player left the handle between the list and the log (gui_panel), the list's share.
                         'log_split',
                         # The Help window's size the player left it at (gui_window.show_help), read when it opens again.
                         'help_window_size',
                         # The « Box art not found » window (gui_covers): asked by the window, never by a converter.
                         'ask_missing_cover',
                         # « Convert at low priority » (run_priority): the window lowers the process while its line runs.
                         'low_priority_conversions',
                         # The compiled-code cache (object_store): read from the preferences file when a conversion starts.
                         'object_store', 'object_store_gb',
                         # Games converted at once per console: the window cuts the queue by it.
                         'console_jobs',
                         # A guest's « Ready automatically » in the Multiplayer window, never read by a converter.
                         'multiplayer_auto_ready',
                         # « Internet warning » (Options): the Multiplayer window's warnings before Internet, window only.
                         'internet_warning',
                         # The addresses added by hand on the Multiplayer window's Nearby page, never read by a converter.
                         'nearby_friends',
                         # The online list's block list (tags of accounts, per host), never read by a converter.
                         'online_blocked',
                         # Rounded corners of the window (Options), applied live by the window, never read by a converter.
                         'rounded_corners',
                         # The window's colour theme (Options, themes.py), read when the interface modules are imported.
                         'theme')

# The options that show only once Retro-Recomp starts again: each is a key of `preferences()` and the window's Tk variable of
# the same name. Options › « Save and restart Retro-Recomp » is enabled once one of them differs from the value the window
# started with (restart_needed). Rounded corners are not here: they apply at once (gui_options.apply_rounded_corners).
RESTART_OPTIONS = ('theme',)


def restart_needed(started: dict, current: dict) -> bool:
    """True when an option of RESTART_OPTIONS is not what the window started with."""
    return any(started.get(name) != current.get(name) for name in RESTART_OPTIONS)


MONO_FAMILIES = ('RetroRecomp Mono', 'Consolas', 'DejaVu Sans Mono', 'Liberation Mono', 'Noto Sans Mono', 'Cascadia Mono', 'Menlo',
                 'Monaco', 'Courier New', 'Courier')
_mono_cache: dict = {}


def mono_family(root) -> str:
    """A true fixed-width family for the log, on Windows and Linux. Tk draws a missing family (Consolas on Linux) with
    a proportional face, so the candidates are checked for being installed and for -fixed metrics, then Tk's own
    TkFixedFont, then the first family Tk reports as fixed. The answer is kept per window."""
    key = str(root)
    if key in _mono_cache:
        return _mono_cache[key]
    import tkinter.font as tkfont
    try:
        from .ui_fonts import load_fonts
        load_fonts()      # the bundled Share Tech Mono subset first (no-op once the window has loaded it): the same log face everywhere
    except Exception:
        pass
    found = None
    try:
        installed = {name.lower(): name for name in tkfont.families(root)}

        def fixed(family):
            font = tkfont.Font(root=root, family=family, size=9)
            try:
                return bool(font.metrics('fixed')) and font.measure('i') == font.measure('W') > 0
            finally:
                del font
        for family in MONO_FAMILIES:
            if family.lower() in installed and fixed(installed[family.lower()]):
                found = installed[family.lower()]
                break
        if found is None:
            actual = tkfont.nametofont('TkFixedFont', root=root).actual('family')
            if actual and fixed(actual):
                found = actual
        if found is None:
            found = next((name for name in sorted(installed.values()) if not name.startswith('@') and fixed(name)),
                         None)
    except Exception:
        found = None
    if found is None:
        try:
            found = tkfont.nametofont('TkFixedFont', root=root).actual('family')
        except Exception:
            found = None
    _mono_cache[key] = found or 'Courier'
    return _mono_cache[key]
