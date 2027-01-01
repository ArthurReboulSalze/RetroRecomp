"""Constants and small helpers shared by the interface modules."""
from __future__ import annotations

import os

from . import online
from .i18n import tr
from .systems import available_profiles
from .paths import console_options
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


# Preferences that only the interface reads: none of them reaches a conversion, which takes what `run_options` names and
# nothing else (tests/test_bridge_reports.py holds the two apart). Each is said here with what reads it.
INTERFACE_PREFERENCES = ('bios_free', 'coverage_default_revision', 'gb_validation_default_revision', 'custom_output',
                         'system_mode', 'platform', 'feedback_paths', 'rom_paths', 'send_after_batch',
                         # The ROM folder mapping (rom_folder_map): where the ROMs are looked for.
                         'rom_root', 'rom_model', 'rom_folder_names',
                         # Read by packing.set_compression before the batch (the window), never by a converter.
                         'compress_games',
                         'startup_update_check', 'last_update_check', 'discoveries_waiting',
                         # Start in the front-end (and in full screen): read by the window at start only.
                         'start_front_end', 'start_front_end_fullscreen',
                         # Write gamelist.xml beside the converted games (gamelist_xml.py): read by the bridge after a conversion.
                         'write_gamelist',
                         # « Folder icons » (folder_icons.PREFERENCE): placed by the bridge after a conversion and at start.
                         'folder_icons', 'folder_icons_revision', 'folder_icons_cleanup',
                         # Read by the bridge's start_roms: whether the ROMS folder is queued at start.
                         'load_roms_at_start', 'restore_queue_at_start',
                         # Which of the first start's panels the player went through (first_start.py), window only.
                         'setup',
                         # The front-end's actions menu, a wheel or the whole list: read by the front-end as it draws it.
                         'front_end_menu',
                         # « Pad light » (HOST_KIT D61): the window lights its pads and copies it into the games' settings files.
                         'pad_light',
                         # Where the player left the handle between the list and the log (gui_panel), the list's share.
                         'log_split', 'log_closed',
                         # The Play view's cover: its width in units of 1x, and whether the player closed it.
                         'card_width', 'card_closed',
                         # The Play view's multiplayer pane: its height in units of 1x, and whether the player left it open.
                         'multi_height', 'multi_open',
                         # « For: PC + Android » (the left panel's list): the window says it with each conversion it asks for.
                         'convert_android',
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
                         # « Tips » (Options, 18 December 2026): the card at the foot of the main window's left panel, window only.
                         'show_tips',
                         # The addresses added by hand on the Multiplayer window's Nearby page, never read by a converter.
                         'nearby_friends',
                         # The online list's block list (tags of accounts, per host), never read by a converter.
                         'online_blocked',
                         # Rounded corners of the window (Options), applied live by the window, never read by a converter; since
                         # 1.15.4 how round, 0 (square) to 100 (pills), 25 the former « on » (corner_strength below).
                         'rounded_corners', 'corner_strength',
                         # The window's style (Options › Appearance, 1.20.0), window_style below, and whether « Moderne »'s side bar is folded:
                         # True or False once the player pressed its button, absent before (its width then decides).
                         'window_style', 'bar_closed',
                         # The time of each line in the window's log (Options, on by default, 1.15.4), window only.
                         'log_timestamps',
                         # The box-art cache's size (Options › Disk space, box_art_cache.py): the window's pictures only.
                         'box_art_cache_mb',
                         # The window's colour theme (Options, themes.py), read when the interface modules are imported.
                         'theme', 'theme_random', 'theme_last',
                         # The custom theme's two colours, [background, accent] as '#RRGGBB' (Options, 1.15.2), window only.
                         'theme_custom',
                         # The window's look reset once to its new defaults (reset_look, 1.15.2): the revision applied.
                         'look_reset',
                         # The player's named custom themes (Options › Appearance, the floppy disk), window only: saved_themes.
                         'theme_saved',
                         # Which of them the custom theme shows (its name), window only: saved_theme_shown.
                         'theme_saved_name',
                         # The player was told that the number of games goes with the discoveries (ui_bridge_online.send_counts).
                         'counts_told', 'counts_chosen',
                         # When the account's reports were last read from the site (ui_bridge_extras.refresh_reported).
                         'reports_checked', 'reports_site_answers',
                         # The queue's and Compiled Games' columns: their widths set by hand, the hidden ones (gui/src/columns.rs).
                         'queue_columns', 'games_columns')

# What a run reads besides the machines' own options; output, jobs and use_shared_base are taken out before.
CONVERSION_KEYS = frozenset(('language', 'backend', 'console_scan', 'passes', 'frames', 'use_cover', 'online_cover', 'icon_tags',
                             'overwrite', 'force'))


def run_options(preferences: dict) -> dict:
    """The preferences a run hands its converters, from the queue or Compiled Games: the options named here and the machines' own.
    The file also holds the interface's and what another version wrote: a converter that names its options fails on those, and
    they would change what the conversion says it was asked."""
    known = {key.name for _, key in console_options('path', 'choice')}
    known.update(key.name for _, key in console_options('flag') if key.label)
    chosen = {key: value for key, value in preferences.items() if key in known or key in CONVERSION_KEYS}
    # a firmware field that says nothing: the converter's own BIOS folder is looked at (bios_tree.py)
    from .bios_tree import fill_options
    from .bios_choice import apply
    from .machine_cores import apply_default
    return apply_default(apply(fill_options(chosen, free=preferences.get('bios_free')), preferences))


# The options that show only once Retro-Recomp starts again: each is a key of `preferences()` and the window's Tk variable of
# the same name. Options › « Save and restart Retro-Recomp » is enabled once one of them differs from the value the window
# started with (restart_needed). Rounded corners are not here: they apply at once (gui_options.apply_rounded_corners).
RESTART_OPTIONS = ('theme',)


def random_theme(saved: dict) -> bool:
    """Whether the window takes another theme at each start: as the player saved it, else off (Arthur, 16 December 2026; from 15
    December it was on until a theme was chosen). Options writes the box at every save since 1.15.1, so a player who saved them
    keeps what the box showed. The window reads the preferences the same way (gui/src/local.rs)."""
    chosen = saved.get('theme_random')
    return chosen if isinstance(chosen, bool) else False


CUSTOM_THEME = 'custom'
# The colours the custom theme starts from before the player chose any, Retro-Recomp's own: the anthracite of the window and the
# theme gold (branding.COLORS, the Retro preset's background and gold). The window keeps the same pair (gui/src/theme.rs,
# CUSTOM_START).
CUSTOM_THEME_START = ('#232323', '#D4A737')
# The theme of a player who never chose one (Arthur, 16 December 2026): the custom one in those colours, the same on every start.
DEFAULT_THEME = CUSTOM_THEME
# The window's look, reset once for every player (Arthur, 16 December 2026: « tu remets quand même sur carré et il ira choisir
# derrière »): raise it to reset the look again at the next start. The window reads the preferences the same way before the
# bridge answers (gui/src/local.rs, LOOK_RESET).
LOOK_RESET = 1


# The player's named custom themes (Arthur, 16 December 2026: the floppy disk beside the colours): `theme_saved` is
# {'version': SAVED_THEMES_VERSION, 'themes': [{'name': ..., 'colours': [background, accent]}, ...]}, written by the window
# (gui/src/options_app.rs, the same bounds), read here for the Options page.
SAVED_THEMES_VERSION = 1
SAVED_THEME_NAME_MOST = 24      # characters of a name
SAVED_THEMES_MOST = 40          # themes kept


def saved_themes(saved: dict) -> list[dict]:
    """The player's named themes, as the Options page lists them: each {'name', 'colours'}, the names trimmed and unique (the first
    kept, names compared as the window compares them: str.lower, Rust's to_lowercase), within the bounds; nothing when the value is
    not of this version. A format of another version is not read, and the window's next saved theme writes this one over it."""
    value = saved.get('theme_saved')
    if not isinstance(value, dict) or value.get('version') != SAVED_THEMES_VERSION or not isinstance(value.get('themes'), list):
        return []
    themes, names = [], set()
    for theme in value['themes']:
        if not isinstance(theme, dict) or not isinstance(theme.get('name'), str):
            continue
        name = ' '.join(theme['name'].split())[:SAVED_THEME_NAME_MOST].strip()
        colours = custom_theme({'theme_custom': theme.get('colours')})
        if name and colours and name.lower() not in names and len(themes) < SAVED_THEMES_MOST:
            names.add(name.lower())
            themes.append({'name': name, 'colours': colours})
    return themes


def saved_theme_shown(saved: dict, colours) -> str:
    """The saved theme the custom one shows, by its name (`theme_saved_name`): '' when the name is no saved theme's or the colours
    are no longer its own. By name, not by colours: two saved themes may share them, and Custom stays Custom."""
    name = saved.get('theme_saved_name')
    found = [theme for theme in saved_themes(saved) if isinstance(name, str) and theme['name'] == name.strip()]
    return found[0]['name'] if found and found[0]['colours'] == colours else ''


def reset_look(saved: dict) -> dict | None:
    """The preferences with the window's look put back to its defaults, once (`look_reset` below LOOK_RESET): the custom theme in
    Retro-Recomp's colours (a pair the player typed included), the random theme off, square corners. None when it was done: what
    the player chose after it stays, start after start and update after update."""
    done = saved.get('look_reset')
    if isinstance(done, int) and not isinstance(done, bool) and done >= LOOK_RESET:
        return None
    return {**saved, 'theme': CUSTOM_THEME, 'theme_custom': list(CUSTOM_THEME_START), 'theme_random': False,
            'rounded_corners': False, 'corner_strength': 0, 'look_reset': LOOK_RESET}


# The window's corners (Options › « Corners », 17 December 2026): 0 square, CORNERS_USUAL the radius each shape asks (the former
# « Rounded corners » on), 100 pills. A save of before it gives its box's answer.
CORNERS_USUAL = 25


def corner_strength(saved) -> int:
    value = saved.get('corner_strength')
    if isinstance(value, int) and not isinstance(value, bool):
        return max(0, min(100, value))
    return CORNERS_USUAL if saved.get('rounded_corners') is True else 0


# The window's two styles (Arthur, 30 December 2026): « Retro », the one every player had, and « Modern ». Anything else saved is the first.
# The window has the same names (gui/src/theme.rs, WindowStyle).
WINDOW_STYLES = ('classic', 'modern')


def window_style(saved) -> str:
    value = saved.get('window_style')
    return value if isinstance(value, str) and value in WINDOW_STYLES else WINDOW_STYLES[0]


def hex_colour(value) -> str | None:
    """A colour as the player may type it ('#1a2b3c', '1A2B3C', '#abc', 'rgb(26, 43, 60)') as '#1A2B3C'; None for anything else.
    The window reads the same forms (gui/src/theme.rs, parse_colour)."""
    text = value.strip().lower() if isinstance(value, str) else ''
    if text.startswith('rgb(') and text.endswith(')'):
        channels = [part.strip() for part in text[4:-1].split(',')]
        if len(channels) != 3 or not all(part.isascii() and part.isdigit() and int(part) <= 255 for part in channels):
            return None
        return '#' + ''.join(f'{int(part):02X}' for part in channels)
    digits = text[1:] if text.startswith('#') else text
    if not digits or not all(c in '0123456789abcdef' for c in digits):
        return None
    if len(digits) == 3:
        digits = ''.join(c * 2 for c in digits)
    return '#' + digits.upper() if len(digits) == 6 else None


def custom_theme(saved: dict) -> list[str] | None:
    """The custom theme's [background, accent] (Options, 1.15.2), or None when the saved value is not two colours: the window
    then shows the default theme (gui/src/theme.rs, Palette::of)."""
    pair = saved.get('theme_custom')
    if not isinstance(pair, list) or len(pair) != 2:
        return None
    colours = [hex_colour(colour) for colour in pair]
    return colours if all(colours) else None


def restart_needed(started: dict, current: dict) -> bool:
    """True when an option of RESTART_OPTIONS is not what the window started with."""
    return any(started.get(name) != current.get(name) for name in RESTART_OPTIONS)
