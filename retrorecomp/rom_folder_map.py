"""The player's ROM folders: one root, a front-end's folder names, one folder per machine (interface code, MIT).

The reviewed table `assets/rom-folders.json` (its sources are cited in it) says, for each front-end family (Batocera and
Recalbox; RetroPie, ES-DE and EmuDeck; RetroBat), which folder names under the ROM root hold each machine's games, and which
of those folders are shared by many arcade boards. The preferences are:

* `rom_root`: the player's ROM folder;
* `rom_model`: the family, optional ('' or unset: none, only the folders typed by hand);
* `rom_folder_names`: {machine: folder inside the root} for the machines the player set by hand.

They add to `rom_paths` (rom_sources.rom_folders), which keeps working as it did; a release that does not know them ignores
them. Only `create` writes anything on the disk, and only on the player's order: it creates missing folders and never
overwrites, renames or deletes, nor writes through a link. A machine's folder may itself be a link (a symbolic link or a
junction to a network share): it is found and read as a folder. Every function here reads the disk, which may be a network share: the window calls them
through background bridge requests only.
"""
from __future__ import annotations

from functools import lru_cache
import json
import os
from pathlib import Path, PurePosixPath

from .compiled_games import linked
from .paths import ASSETS, export_directory
from .rom_sources import real_place
from .systems import ALL_PROFILES, get_profile
from .systems.registry import in_development

TABLE = 'assets/rom-folders.json'
FORMAT = 1
MAX_NAME_PARTS = 4
MAX_LISTED = 500
_FORBIDDEN = set('<>:"|?*')


@lru_cache(maxsize=1)
def table() -> dict:
    value = json.loads((ASSETS / TABLE).read_text(encoding='utf-8'))
    if value.get('format') != FORMAT:
        raise ValueError(f'{TABLE}: unknown format')
    return value


def models() -> list[dict]:
    return [{'id': key, 'label': entry['label']} for key, entry in table()['models'].items()]


def model(preferences: dict) -> str:
    """The family chosen, '' when the player chose none."""
    chosen = preferences.get('rom_model')
    return chosen if chosen in table()['models'] else ''


def root_path(preferences: dict) -> Path | None:
    value = preferences.get('rom_root')
    if not isinstance(value, str) or not value.strip():
        return None
    path = Path(value.strip()).expanduser()
    return path if path.is_absolute() else export_directory() / path


def clean_name(name) -> str:
    """A folder name inside the root, with `/` between parts, or '' when `name` is not one: no drive, no leading separator,
    no `..`, no character a Windows disk or share refuses."""
    if not isinstance(name, str):
        return ''
    text = name.strip().replace('\\', '/')
    if not text or text.startswith('/') or _FORBIDDEN & set(text) or any(ord(c) < 32 for c in text):
        return ''
    parts = [part for part in PurePosixPath(text).parts]
    if not parts or len(parts) > MAX_NAME_PARTS:
        return ''
    if any(part in ('.', '..') or part != part.strip(' ') or part.endswith('.') for part in parts):
        return ''
    return '/'.join(parts)


def custom_names(preferences: dict) -> dict:
    saved = preferences.get('rom_folder_names')
    if not isinstance(saved, dict):
        return {}
    known = {profile.id for profile in ALL_PROFILES}
    return {system: name for system, raw in saved.items() if system in known and (name := clean_name(raw))}


def model_names(preferences: dict, system: str) -> list[str]:
    """The family's folder names for a machine, the main one first; [] when the family has none for it."""
    return list(table()['machines'].get(system, {}).get(model(preferences), ()))


def candidate_names(preferences: dict, system: str) -> list[str]:
    custom = custom_names(preferences).get(system)
    return [custom] if custom else model_names(preferences, system)


def _children(folder: Path) -> dict:
    """{casefolded name: real name} of the directories in `folder`, links to a directory included while it is there (Windows calls a
    junction that leads nowhere a directory); {} when it cannot be read."""
    try:
        with os.scandir(folder) as entries:
            return {entry.name.casefold(): entry.name for entry in entries
                    if entry.is_dir() and (not linked(Path(entry.path)) or os.path.isdir(entry.path))}
    except OSError:
        return {}


def find_folder(root: Path, name: str, cache: dict | None = None) -> tuple[Path, str] | None:
    """(the folder, its name as the disk spells it) of `name` inside `root`, whatever the letters' case; None when absent."""
    cache = {} if cache is None else cache
    folder, spelled = root, []
    for part in name.split('/'):
        if folder not in cache:
            cache[folder] = _children(folder)
        real = cache[folder].get(part.casefold())
        if real is None:
            return None
        folder = folder / real
        spelled.append(real)
    return folder, '/'.join(spelled)


def _found(root: Path, names, cache: dict) -> list[tuple[Path, str]]:
    """The folders of these names that exist, each real folder once (a front-end's second name is often a link to the first)."""
    found: list = []
    for name in names:
        hit = find_folder(root, name, cache)
        if hit and all(real_place(hit[0]) != real_place(folder) for folder, _ in found):
            found.append(hit)
    return found


@lru_cache(maxsize=None)
def shared_names(family: str) -> frozenset:
    """The folder names that several machines use: in this family's lists (in any family's when none is chosen), or by
    several arcade boards in any family (mame, fbneo and arcade hold every board's sets whatever the front-end)."""
    machines, arcade = table()['machines'], table()['catalogues']
    shared = set()
    for model_id in table()['models']:
        users: dict = {}
        for system, families in machines.items():
            if family in ('', model_id) or system in arcade:
                for name in families.get(model_id, ()):
                    users.setdefault(name.casefold(), set()).add(system)
        shared.update(name for name, systems in users.items() if len(systems) > 1)
    return frozenset(shared)


def shared_folders(preferences: dict) -> frozenset:
    """The folders the player's choices give to several machines (the same name typed for two of them, say)."""
    users: dict = {}
    for system in {*table()['machines'], *custom_names(preferences)}:
        for name in candidate_names(preferences, system):
            users.setdefault(name.casefold(), set()).add(system)
    return frozenset(name for name, systems in users.items() if len(systems) > 1)


def is_shared(preferences: dict, name: str) -> bool:
    """Several machines keep files in this folder (a name inside the root): only the files of one machine are taken."""
    return (name.rsplit('/', 1)[-1].casefold() in shared_names(model(preferences))
            or name.casefold() in shared_folders(preferences))


def mapped_folders(preferences: dict, system: str, cache: dict | None = None) -> list[Path]:
    """The machine's folders that exist under the root, the main one first."""
    root = root_path(preferences)
    if root is None:
        return []
    return [folder for folder, _ in _found(root, candidate_names(preferences, system), {} if cache is None else cache)]


def state(preferences: dict, language: str = 'en') -> dict:
    """What the window's sheet shows: the root, the family, and each machine's folder, the machines in the order every list of
    the window shows them (console_menu: by family, then maker, then name) with their name, family and maker."""
    from .console_menu import alphabetical, family, machine_tip, maker, menu_label
    root = root_path(preferences)
    root_ok = bool(root) and root.is_dir()
    cache: dict = {}
    custom = custom_names(preferences)
    machines = []
    shown = lambda profile: menu_label(profile, language)
    for profile in alphabetical([profile for profile in ALL_PROFILES if not in_development(profile)], shown):
        names = candidate_names(preferences, profile.id)
        found = _found(root, names, cache) if root_ok else []
        folder = found[0][1] if found else (names[0] if names else '')
        machines.append({'id': profile.id, 'name': profile.name, 'label': shown(profile), 'family': family(profile),
                         'maker': maker(profile), 'tip': machine_tip(profile, language), 'folder': folder, 'custom': profile.id in custom,
                         'exists': bool(found), 'shared': bool(folder) and is_shared(preferences, folder),
                         'others': [hit[1] for hit in found[1:]]})
    return {'root': str(root) if root else '', 'root_ok': root_ok, 'model': model(preferences), 'models': models(),
            'machines': machines}


def list_folders(preferences: dict, inside: str = '') -> dict:
    """The directories of the root (or of `inside`, itself inside the root), for choosing an existing one."""
    root = root_path(preferences)
    if root is None or not root.is_dir():
        return {'inside': '', 'folders': [], 'ok': False}
    relative = clean_name(inside) if inside else ''
    if inside and not relative:
        return {'inside': '', 'folders': [], 'ok': False}
    folder = root
    if relative:
        hit = find_folder(root, relative)
        if hit is None:
            return {'inside': relative, 'folders': [], 'ok': False}
        folder, relative = hit
    names = sorted(_children(folder).values(), key=str.casefold)
    return {'inside': relative, 'folders': names[:MAX_LISTED], 'ok': True}


def create(preferences: dict, systems) -> tuple[list, list]:
    """Create the missing folder of each machine in `systems` (the player's order): (machines done, (machine, error)).

    A folder that exists, whatever its letters' case, is left as it is and counts as done. The root is never created, nor a
    folder inside one that is a link."""
    root = root_path(preferences)
    if root is None or not root.is_dir():
        return [], [(system, 'root') for system in systems]
    done, failed = [], []
    for system in systems:
        names = candidate_names(preferences, system)
        if not names:
            failed.append((system, 'no_folder'))
            continue
        if any(find_folder(root, name) for name in names):
            done.append(system)
            continue
        try:
            folder = root
            for part in names[0].split('/'):
                hit = find_folder(folder, part)
                if not hit and folder != root and linked(folder):
                    raise OSError(f'{folder} is a link')
                folder = hit[0] if hit else folder / part
                if not hit:
                    folder.mkdir()
            done.append(system)
        except OSError as error:
            failed.append((system, str(error)))
    return done, failed


@lru_cache(maxsize=None)
def set_names(system: str) -> frozenset:
    """The set names of an arcade machine's catalogue, casefolded; empty for a machine the table gives no catalogue."""
    asset = table()['catalogues'].get(system)
    if not asset:
        return frozenset()
    games = json.loads((ASSETS / asset).read_text(encoding='utf-8'))['games']
    return frozenset(game['set'].casefold() for game in games)


def keeper(preferences: dict, system: str, folder: Path):
    """The test a file of `folder` must pass to be a game of `system`; None when the folder is not shared (all pass).
    In a shared folder, an arcade board takes the sets of its catalogue only."""
    try:
        name = folder.relative_to(root_path(preferences)).as_posix()
    except (TypeError, ValueError):
        name = folder.name
    if not is_shared(preferences, name):
        return None
    names = set_names(system)
    return lambda path: not names or path.stem.casefold() in names


def add_paths(preferences: dict, system: str, files_in) -> list[Path]:
    """What « add this machine's games » hands to the queue: the machine's own folders whole, and from a shared folder
    only the files of the machine (its extensions; for an arcade board, the sets of its catalogue).
    `files_in(folder, extensions)` lists a folder's files (rom_sources.walk_files).

    The folders named in the preferences' `rom_paths` for the machine come first."""
    from .rom_sources import search_folders
    extensions = {*get_profile(system).extensions, *table()['shared_extensions'].get(system, ())}
    paths: list[Path] = []
    for folder in search_folders(preferences, system):
        keep = keeper(preferences, system, folder)
        if keep is None:
            paths.append(folder)
            continue
        paths.extend(path for path in files_in(folder, extensions) if keep(path))
    return paths
