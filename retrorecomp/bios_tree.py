"""The converter's own BIOS folder, organised like the machine picker (interface code, MIT).

`datas/bios` holds one folder per machine that takes firmware, grouped as every list of machines in the window is: family, then
maker, then the machine's brand-free name (`console_menu`: FAMILY, MAKER, MENU_LABELS, and the `family_*` words of the interface in
English), for instance `bios/Home consoles/Sega/Mega-CD/`, `bios/Arcade/SNK/Neo Geo/`, `bios/Computers/Commodore/Amiga 500/`. The tree is
read from the registry, never written down here: a machine added to the picker (with a firmware option) gets its folder, and its
line in the firmware dialog, by itself.

* `create_tree` makes the folders (at the first start, and again whenever it is asked: it only adds).
* A player drops their own BIOS in the right folder; `lookup` and `fill_options` find it by content (the recognisers of
  `firmware_search`), so every run that has an empty firmware field looks in the tree.
* `fetch` copies the firmware the search found, or the fields already hold, into each machine's folder and says which
  fields now name the copies. The originals are only read; a file already there with the same content is skipped; each copy is
  checked by its SHA-256 and, where the converter has a check for that firmware, by that check.
* `rows` is the dialog's list: families, makers, machines, and for each firmware found, already set, missing or optional.

Nothing here reads a ROM; the files are the player's, copied on their word.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re

from . import firmware_search
from .console_menu import FAMILY, alphabetical, family, maker, menu_label
from .firmware_store import _digest, _recognised, copy_file, store_directory

FORBIDDEN = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
FOLDER_STATES = ('found', 'set', 'missing', 'optional')


def safe_name(text: str) -> str:
    """A label as a folder name: the characters Windows refuses become a dash, no trailing dot or space."""
    return FORBIDDEN.sub('-', text).strip().rstrip('. ') or '-'


@dataclass(frozen=True)
class Machine:
    id: str
    family: str
    maker: str
    label: str
    options: tuple           # the firmware options the machine reads, in the registry's order

    def parts(self) -> tuple:
        from .i18n import tr
        return tuple(safe_name(part) for part in (tr('family_' + self.family, 'en'), self.maker, self.label) if part)


def machines() -> tuple:
    """The machines that take firmware, in the picker's order, each with the options it reads (those in development are left
    out, as in the search)."""
    ordered = {}
    for name, _key, labels in firmware_search.path_options():
        ordered[name] = labels
    from .paths import console_options
    from .systems import ALL_PROFILES
    from .systems.registry import in_development
    names = [key.name for _, key in console_options('path') if key.name in ordered]
    shown = alphabetical([profile for profile in ALL_PROFILES if not in_development(profile)])
    found = []
    for profile in shown:
        options = tuple(name for name in names if name in profile.option_key_names)
        if options:
            found.append(Machine(profile.id, family(profile), maker(profile), menu_label(profile), options))
    return tuple(found)


def home_of(option: str, listed=None) -> Machine | None:
    """The machine whose folder receives the copies of an option (the first of those that read it, in the picker's order)."""
    return next((machine for machine in (listed or machines()) if option in machine.options), None)


def machine_folder(machine: Machine, root=None) -> Path:
    return store_directory(root).joinpath(*machine.parts())


def create_tree(root=None) -> list:
    """Make the folder of every machine that takes firmware; the folders that were made now (empty when the tree was there)."""
    made = []
    for machine in machines():
        folder = machine_folder(machine, root)
        if not folder.is_dir():
            folder.mkdir(parents=True, exist_ok=True)
            made.append(folder)
    return made


def listing(root=None) -> list:
    """The tree as relative folder paths, one per line, the way the picker orders it (for a report)."""
    base = store_directory(root)
    return [machine_folder(machine, root).relative_to(base).as_posix() + '/' for machine in machines()]


# --- looking in the tree ----------------------------------------------------------------------------------------------------

def lookup(wanted, root=None) -> dict:
    """{option: path} of the firmware options in `wanted` that the tree holds (a file, or the folder of a machine that reads a
    folder), by content, wherever it lies in the tree."""
    base = store_directory(root)
    wanted = [name for name in wanted if name in firmware_search.RECOGNISERS]
    if not wanted or not base.is_dir():
        return {}
    try:
        result = firmware_search.search(base)
    except OSError:
        return {}
    found = {}
    for name in wanted:
        hits = [hit for hit in result.hits.get(name, ()) if not hit.files]
        if hits:
            found[name] = str(hits[0].path)
    return found


def fill_options(options: dict, root=None) -> dict:
    """`options` with the empty firmware fields filled from the tree: every conversion looks there when a field says nothing."""
    from .paths import path_option_names
    empty = [name for name in path_option_names() if not str(options.get(name) or '').strip()]
    if not empty:
        return options
    found = lookup(empty, root)
    return {**options, **found} if found else options


# --- the copy -----------------------------------------------------------------------------------------------------------------

@dataclass
class Fetched:
    values: dict       # {option: path of the copy}
    copied: list       # (option, file name) of the files written now
    same: list         # (option, file name) of the files already there with the same content
    failed: list       # (option, reason)


def _copy_one(source: Path, folder: Path, option: str, done: Fetched) -> Path:
    """One file into `folder`, skipped when the same content is already there; its SHA-256 is compared by `copy_file`, then the
    option's own check is run on the copy when it passed on the original."""
    target = folder / source.name
    if target.is_file() and _digest(target) == _digest(source):
        done.same.append((option, target.name))
        return target
    made = copy_file(source, folder)
    # a new file: the option's own check (the profile's digest) must pass wherever it passed on the original
    if firmware_search.holds(option, source) and not firmware_search.holds(option, made):
        made.unlink()
        raise OSError('The copy does not pass the firmware check.')
    done.copied.append((option, made.name))
    return made


def sources(lines, current: dict, ticked: dict | None = None) -> dict:
    """{option: (what to copy, or its files)}. With `ticked` ({option: bool}, the dialog's boxes): the best candidate of each ticked
    line, then the value a field already holds; without it: the value the field holds when it names something, else the best
    candidate the search found (a line the search could not tell from other files of its size is left out)."""
    chosen = {}
    by_option = {line.option: line for line in lines}
    for name, _key, _labels in firmware_search.path_options():
        value = str(current.get(name) or '').strip()
        if ticked is not None and not ticked.get(name):
            if not (value and firmware_search.present(name, value)):
                continue
        elif ticked is not None and name in by_option:
            value = ''          # ticked: the file the search found is the one to use, not what the field held
        if value and firmware_search.present(name, value):
            from .paths import selected_bios_path
            chosen[name] = (selected_bios_path(value), ())
            continue
        line = by_option.get(name)
        if line is None or (line.weak and not (ticked or {}).get(name)):
            continue
        hit = line.candidates[0]
        chosen[name] = (hit.path, hit.files)
    return chosen


def fetch(lines, current: dict, root=None, ticked: dict | None = None) -> Fetched:
    """Copy the firmware into its machine's folder (`sources`): the ticked lines' and the fields' already set, or, without `ticked`,
    everything found or already set. Originals are never changed."""
    done = Fetched({}, [], [], [])
    listed = machines()
    base = store_directory(root)
    for option, (source, files) in sources(lines, current, ticked).items():
        machine = home_of(option, listed)
        if machine is None:
            continue
        folder = machine_folder(machine, root)
        try:
            recogniser = firmware_search.RECOGNISERS[option]
            if files:
                for path in files:
                    _copy_one(Path(path), folder, option, done)
                done.values[option] = str(folder)
            elif Path(source).is_dir():
                if Path(source).resolve() == folder.resolve():
                    done.values[option] = str(folder)
                    continue
                kept = _recognised(option, Path(source))
                if not kept:
                    raise OSError('No recognised file in the folder.')
                for path in kept:
                    _copy_one(path, folder, option, done)
                done.values[option] = str(folder)
            else:
                source = Path(source)
                if source.resolve().is_relative_to(base.resolve()) and source.parent.resolve() == folder.resolve():
                    done.values[option] = str(source)
                    continue
                made = _copy_one(source, folder, option, done)
                done.values[option] = str(folder if recogniser.target == 'folder' else made)
        except OSError as error:
            done.failed.append((option, str(error)))
    return done


# --- the dialog's list ----------------------------------------------------------------------------------------------------------

def optional(option: str) -> bool:
    """A firmware the machine runs without (its label says « optional »: C-BIOS, OpenBIOS, kanji font...)."""
    from .i18n import STRINGS
    from .paths import console_options
    label = next((key.label for _, key in console_options('path') if key.name == option), '') or ''
    return option == 'psx_bios' or ('optional' in STRINGS[label][0] if label in STRINGS else False)


def short_label(text: str, machine: str) -> str:
    """An option's label as the line of its machine: « MSX2: its sub-ROM (16 KiB; optional) » gives « its sub-ROM »."""
    text = re.sub(r'\s*\([^)]*\)\s*$', '', text)
    for sep in (': ', ' : '):
        if sep in text:
            head, tail = text.split(sep, 1)
            if head and (machine.startswith(head) or head.startswith(machine) or head in machine):
                return tail.strip()
    return text.strip()


def rows(result, lines, current: dict, language: str, tree=None) -> list:
    """The dialog's rows. Each is a dict: `kind` ('family', 'maker', 'machine', 'item'), `text`; an item also has `option`, `state`
    (FOLDER_STATES), `name` (the file or folder), `what` (which firmware) and `ticked`. `tree` is the firmware the BIOS folder already
    holds ({option: path}, see `lookup`): a firmware found only there counts as already set."""
    from .i18n import STRINGS, tr
    by_option = {line.option: line for line in lines}
    tree = tree or {}
    labels = {name: key.label for name, key, _ in firmware_search.path_options()}
    out, last_family, last_maker = [], None, None
    listed = machines()
    for machine in listed:
        items = []
        for option in machine.options:
            if home_of(option, listed) is not machine:
                continue          # an option several machines read is listed once, at its home
            line = by_option.get(option)
            value = str(current.get(option) or '').strip()
            label = labels.get(option) or option
            text = tr(label, language) if label in STRINGS else label
            what = short_label(text, machine.label)
            if line is not None and not line.same:
                state, name, ticked = 'found', Path(line.candidates[0].path).name, bool(line.ticked)
            elif line is not None:
                state, name, ticked = 'set', Path(value).name, False
            elif firmware_search.present(option, value):
                from .paths import selected_bios_path
                state, name, ticked = 'set', selected_bios_path(value).name, False
            elif option in tree:
                state, name, ticked = 'set', Path(tree[option]).name, False
            else:
                state, name, ticked = ('optional' if optional(option) else 'missing'), '', False
            items.append({'kind': 'item', 'option': option, 'state': state, 'name': name, 'what': what, 'ticked': ticked})
        if not items:
            continue
        if machine.family != last_family:
            out.append({'kind': 'family', 'text': tr('family_' + machine.family, language)})
            last_family, last_maker = machine.family, None
        if machine.maker and machine.maker != last_maker:
            out.append({'kind': 'maker', 'text': machine.maker})
        last_maker = machine.maker
        if len(items) > 1:
            out.append({'kind': 'machine', 'text': machine.label})
            out.extend({**item, 'grouped': True} for item in items)
        else:
            items[0]['grouped'] = False
            items[0]['what'] = machine.label if items[0]['what'] in ('', machine.label) else f"{machine.label} · {items[0]['what']}"
            out.append(items[0])
    return out
