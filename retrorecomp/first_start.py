"""The panels of a first start (Arthur, 29 December 2026): the language, the colours, the style, the ROM folder, the BIOS, the Android app where it can be had;
the same once after an update that brings them (gui/src/first_start.rs draws them, ui_bridge_setup.py answers them).

What this module decides, with no window and no bridge: whether they are due, the language a new player's window opens in, what the names of a
folder say of it, and which machines ask for a BIOS. The ROM folder is only kept (Arthur, 30 December 2026: « Surtout pas » a scan there): the
names of its direct subfolders are listed, for WAIT seconds at most, nothing inside them is ever looked at.

Interface module: no stamp hashes it.
"""
from __future__ import annotations

import os
from pathlib import Path
import threading

# Raised when the panels change enough to be shown again to everybody, once. The preference `setup` keeps the last one a player went
# through, and whether they were new when they first saw them: a player who closes them in the middle is still new at the next start.
NUMBER = 1
PREFERENCE = 'setup'
# How long a folder may take to say its names, and the most of them: a share that does not answer is kept as it was given.
WAIT = 3.0
MOST_NAMES = 5000
# A family is recognised from this many machines on: a folder that happens to hold one `snes` says nothing.
FEWEST = 2
# `rom_model` of a folder that did not answer when it was given: no family yet (rom_folder_map.model says ''), recognised when it answers.
LATER = 'later'


def state(saved: dict) -> dict:
    kept = saved.get(PREFERENCE)
    return kept if isinstance(kept, dict) else {}


def due(saved: dict) -> bool:
    number = state(saved).get('number')
    return not (type(number) is int and number >= NUMBER)


def installation_only() -> bool:
    """A window of the player's: not a test, nor a scratch run beside the installation (the same two marks as its single instance)."""
    from .paths import running_tests
    return os.environ.get('RETRO_RECOMP_SINGLE_INSTANCE', '1') != '0' and not running_tests()


# --- the language of a new player ------------------------------------------------------------------------------------------

def known_language(*values) -> str | None:
    """The first of these that is one of the interface's languages (`fr_FR.UTF-8`, `pt-BR`...), else None."""
    from .languages import LANGUAGES
    for value in values:
        code = str(value or '').replace('_', '-').split('.')[0].split('-')[0].lower()
        if code in LANGUAGES:
            return code
    return None


# The names of tools/installers/windows.iss, which Windows' list of programs keeps as the player chose one.
INSTALLER = {'english': 'en', 'french': 'fr', 'german': 'de', 'italian': 'it', 'spanish': 'es', 'russian': 'ru'}


def installer_language() -> str | None:
    """The language the player chose in the installer of this very folder: Windows keeps it with the entry of the program. Only read."""
    if os.name != 'nt':
        return None
    import winreg
    from .paths import program
    here = os.path.normcase(str(program().resolve().parent))
    listed = r'Software\Microsoft\Windows\CurrentVersion\Uninstall'
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, listed) as programs:
                names = [winreg.EnumKey(programs, at) for at in range(winreg.QueryInfoKey(programs)[0])]
        except OSError:
            continue
        for name in names:
            if not name.endswith('_is1'):               # an Inno Setup entry
                continue
            try:
                with winreg.OpenKey(hive, listed + '\\' + name) as entry:
                    folder = winreg.QueryValueEx(entry, 'Inno Setup: App Path')[0]
                    if os.path.normcase(str(folder).rstrip('\\')) == here:
                        return INSTALLER.get(str(winreg.QueryValueEx(entry, 'Inno Setup: Language')[0]).lower())
            except OSError:
                continue
    return None


def computer_language() -> str | None:
    """The language this computer's own windows are in, when it is one of the interface's."""
    if os.name == 'nt':
        import ctypes
        import locale
        try:
            return known_language(locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage()))
        except (AttributeError, OSError):
            return None
    return known_language(*(os.environ.get('LANGUAGE') or '').split(':'), os.environ.get('LC_ALL'), os.environ.get('LC_MESSAGES'), os.environ.get('LANG'))


def first_language() -> str | None:
    return installer_language() or computer_language()


# --- the ROM folder --------------------------------------------------------------------------------------------------------

def within(seconds: float, call, otherwise=None):
    """What `call` gives, or `otherwise` when it fails or is not back in time (it then ends by itself, unheard)."""
    answer = []

    def run():
        try:
            answer.append(call())
        except (OSError, ValueError):
            pass
    worker = threading.Thread(target=run, daemon=True, name='retro-recomp-folder')
    worker.start()
    worker.join(seconds)
    return answer[0] if answer else otherwise


def subfolders(root: Path) -> list[str]:
    """The names of the folders directly in `root`, and nothing of what is in them."""
    names = []
    with os.scandir(root) as entries:
        for entry in entries:
            if entry.is_dir():
                names.append(entry.name)
                if len(names) >= MOST_NAMES:
                    break
    return names


def folders_of(names, model: str, custom: dict | None = None) -> list[tuple]:
    """[(profile, its folder)] of the offered machines that have one among `names`, as the family `model` calls it or as the player did."""
    from .rom_folder_map import table
    from .systems import PROFILES
    real, machines, found = {name.casefold(): name for name in names}, table()['machines'], []
    for profile in PROFILES:
        wanted = [custom[profile.id]] if custom and profile.id in custom else machines.get(profile.id, {}).get(model, ())
        for name in wanted:
            first, _, rest = name.partition('/')
            if first.casefold() in real:
                found.append((profile, real[first.casefold()] + ('/' + rest if rest else '')))
                break
    return found


def recognise(names, root='') -> str:
    """The front-end whose names these are, '' for none: the one that finds the most machines there, then the one that knows the most of the
    names. Two that agree on both: the one the path itself names, else the first of the table (the folders are then the same)."""
    from .rom_folder_map import table
    models, machines = list(table()['models']), table()['machines'].values()
    real = {name.casefold() for name in names}
    known = {model: {name.casefold() for families in machines for name in families.get(model, ())} for model in models}
    score = {model: (len(folders_of(names, model)), len(real & known[model])) for model in models}
    best = max(score.values(), default=(0, 0))
    if best[0] < FEWEST:
        return ''
    equal = [model for model in models if score[model] == best]
    return next((model for model in equal if model in str(root).casefold()), equal[0])


def own_folder(root) -> bool:
    """The installation's ROMS folder, which an option of its own puts in the list at each start."""
    from .paths import ROOT
    plain = lambda path: os.path.normcase(os.path.abspath(path))
    return bool(root) and plain(root) == plain(ROOT / 'ROMS')


def rom_folder_path(saved: dict) -> Path | None:
    from .rom_folder_map import root_path
    return root_path(saved)


def rom_folder(saved: dict, language: str, names=None, answered: bool | None = None) -> dict:
    """What the panel shows of the folder kept in `saved`. `names`: its subfolders, looked up here (WAIT seconds at most) when not given."""
    from .console_menu import alphabetical, menu_label
    from .rom_folder_map import custom_names, model, table
    root = rom_folder_path(saved)
    if root is None:
        return {'root': ''}
    if names is None and answered is None:
        names = within(WAIT, lambda: subfolders(root))
        answered = names is not None
    family = model(saved)
    found = dict(folders_of(names or [], family, custom_names(saved)))
    shown = lambda profile: menu_label(profile, language)
    return {'root': str(root), 'answered': bool(answered), 'model': table()['models'][family]['label'] if family else '',
            'machines': [[shown(profile), found[profile]] for profile in alphabetical(found, shown)],
            'listed_at_start': own_folder(root) and saved.get('load_roms_at_start', True) is not False,
            'bios': bios_beside(root) if answered else ''}


def bios_beside(root) -> str:
    """The BIOS folder a front-end keeps beside this ROM folder, '' for none."""
    from .firmware_search import sibling_bios_folders
    found = within(WAIT, lambda: sibling_bios_folders(Path(root)), [])
    return str(found[0]) if found else ''


# --- the BIOS --------------------------------------------------------------------------------------------------------------

def bios_machines(language: str, held) -> dict:
    """{'own': [[label, held]], 'some': [...]}: the machines whose games need the player's own BIOS, all of them or some; every machine a player
    can be offered, the experimental ones and the X68000 (it waits for these very files) too. `held`: the firmware options there is a file for."""
    from .console_menu import alphabetical, menu_label
    from .systems import ALL_PROFILES
    from .systems.registry import OWN, SOME, firmware_need, in_development
    groups = {OWN: [], SOME: []}
    shown = lambda profile: menu_label(profile, language)
    for profile in alphabetical([profile for profile in ALL_PROFILES if not in_development(profile)], shown):
        need, options = firmware_need(profile.id)
        if need in groups:
            groups[need].append([shown(profile), all(option in held for option in options)])
    return groups


def held_firmware(saved: dict) -> set:
    """The firmware options that have a file already: named in the settings, or lying in the converter's own BIOS folder."""
    from . import bios_tree, firmware_search
    from .paths import path_option_names
    value = lambda name: str(saved.get(name) or '')
    named = {name for name in path_option_names() if firmware_search.present(name, value(name)) and not firmware_search.incomplete(name, value(name))}
    return named | set(bios_tree.lookup([name for name in path_option_names() if name not in named]))
