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
# The FAQ when the site's own page does not answer (3 December 2026: the site's page comes later). The window's other
# addresses (Help, Discord, the credits) are its own: gui/src/extras.rs and credits.rs.
FAQ_FALLBACK_URL = 'https://github.com/ArthurReboulSalze/RetroRecomp/blob/main/docs/FAQ.md'


def update_error_text(error: Exception | str, language: str) -> str:
    """Keep network diagnostics out of the player-facing update dialog."""
    if isinstance(error, UpdateConnectionError):
        return tr('update_connection_failed', language)
    if isinstance(error, UpdateServiceError):
        return tr('update_service_failed', language)
    return tr('update_failed', language, error=str(error))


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
                         # The ROM folder mapping (rom_folder_map): where the ROMs are looked for.
                         'rom_root', 'rom_model', 'rom_folder_names',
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
                         # « Machine icons » (machine_icons.PREFERENCE): artwork.prepare_icon reads it itself, so that it is
                         # no part of any request and changing it asks for no reconversion.
                         'machine_icon_always',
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
