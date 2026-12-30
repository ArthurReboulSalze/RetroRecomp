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
import os
from pathlib import Path
import re

from . import firmware_search
from .console_menu import FAMILY, alphabetical, family, maker, menu_label
from .firmware_store import _digest, _recognised, copy_file, store_directory

FORBIDDEN = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
FOLDER_STATES = ('found', 'set', 'missing', 'optional')


RESERVED = re.compile(r'^(con|prn|aux|nul|com[0-9]|lpt[0-9])(\..*)?$', re.IGNORECASE)


def safe_name(text: str) -> str:
    """A label as a folder name: the characters Windows refuses become a dash, no trailing dot or space, and a name Windows
    reserves (CON, NUL, COM1, LPT1...) gets an underscore."""
    name = FORBIDDEN.sub('-', text).strip().rstrip('. ') or '-'
    return '_' + name if RESERVED.match(name) else name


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
    folder), by content, wherever it lies in the tree. The cautions of `firmware_search.review` apply: a match that cannot be told
    from other files of its size (weak), or two different files ranking equally (ambiguous), is left for the dialog to ask about."""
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
        if not hits:
            continue
        if len({hit.digest for hit in hits if hit.rank == hits[0].rank}) > 1:
            continue                      # ambiguous
        if firmware_search.RECOGNISERS[name].near is not None and not hits[0].known and len({hit.digest for hit in hits}) > 1:
            continue                      # weak
        if firmware_search.lacks(name, hits[0].roles):
            continue                      # one ROM of two: the game's own may still be given back (firmware_back)
        found[name] = str(hits[0].path)
    return found


def free_choices(saved: dict, values: dict) -> list:
    """The firmware options the player chose to run with the free replacement (OpenBIOS, C-BIOS, EmuTOS...): those that held a path
    and were emptied (`saved` is the file as it was, `values` the fields as saved now), and those that were already so and stay
    empty. A field never set and left empty is no choice, nor is one nothing replaces (`replaceable`): the tree may fill it. A field that names something is not free."""
    held = saved.get('bios_free')
    free = {str(name) for name in held} if isinstance(held, (list, tuple, set)) else set()
    for name, value in values.items():
        if str(value or '').strip():
            free.discard(name)
        elif str(saved.get(name) or '').strip():
            free.add(name)
    return sorted(name for name in free if replaceable(name))


def fill_options(options: dict, root=None, free=()) -> dict:
    """`options` with the empty firmware fields filled from the tree: every conversion looks there when a field says nothing,
    except for the options in `free`, where the player emptied the field to use the free replacement (up to 1.15.6 the settings
    also named there fields that have none: they are filled)."""
    from .paths import path_option_names
    free = {str(name) for name in free if replaceable(str(name))} if isinstance(free, (list, tuple, set, frozenset)) else set()
    empty = [name for name in path_option_names() if name not in free and not str(options.get(name) or '').strip()]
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


def _siblings(source: Path, option: str) -> list:
    """The files beside `source` the option's check could take as its other half (the 128K editor ROM's BASIC ROM, a CPC or 1541 half)."""
    check = firmware_search.RECOGNISERS[option].check
    found = []
    try:
        names = sorted(source.parent.iterdir())[:200]
    except OSError:
        return found
    for other in names:
        try:
            if other == source or other.is_symlink() or not other.is_file():
                continue
            size = other.stat().st_size
        except OSError:
            continue
        if size <= firmware_search.MAX_FILE_BYTES and check.accepts(size, other.suffix.casefold()):
            found.append(other)
    return found[:20]


def _copy_one(source: Path, folder: Path, option: str, done: Fetched) -> Path:
    """One file into `folder`, skipped when the same content is already there; its SHA-256 is compared by `copy_file`, then the
    option's own check is run on the copy when it passed on the original. A firmware whose check needs another file (a second half)
    gets its companion copied too, tried among the files beside it, and is checked as a set in the folder. A file that was already
    in the folder is never removed."""
    target = folder / source.name
    if target.is_file() and _digest(target) == _digest(source):
        done.same.append((option, target.name))
        return target
    before = set(folder.iterdir()) if folder.is_dir() else set()
    made = copy_file(source, folder)
    new = [made] if made not in before else []
    companions = []
    if firmware_search.holds(option, source) and not firmware_search.holds(option, made):
        for other in _siblings(source, option):
            try:
                extra = copy_file(other, folder)
            except OSError:
                continue
            fresh = extra not in before and extra != made and extra not in new
            if fresh:
                new.append(extra)
            companions.append(extra)
            if firmware_search.holds(option, made):
                break
            companions.remove(extra)
            if fresh:              # tried and not the other half: only a file made now is taken away again
                extra.unlink(missing_ok=True)
                new.remove(extra)
        if not firmware_search.holds(option, made):
            for path in new:
                path.unlink(missing_ok=True)
            raise OSError('The copy does not pass the firmware check.')
    done.copied.append((option, made.name))
    done.copied.extend((option, path.name) for path in companions if path in new)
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


def _choice_folder(folder: Path, source: Path) -> Path:
    """A folder of its own, inside the machine's, for a firmware the player chose as a folder: the field then names a folder that holds
    that choice only, whatever else the machine's folder holds."""
    import hashlib
    place = hashlib.sha256(os.path.normcase(str(source.resolve())).encode('utf-8')).hexdigest()[:8]
    return folder / f'{safe_name(source.name)} ({place})'


def fetch(lines, current: dict, root=None, ticked: dict | None = None) -> Fetched:
    """Copy the firmware into its machine's folder (`sources`): the ticked lines' and the fields' already set, or, without `ticked`,
    everything found or already set. Originals are never changed, and a fetch never changes which firmware was picked: a field that
    named one file names its copy, a field that named a folder names a folder of the tree holding the copies of that folder only."""
    done = Fetched({}, [], [], [])
    listed = machines()
    base = store_directory(root)
    for option, (source, files) in sources(lines, current, ticked).items():
        machine = home_of(option, listed)
        if machine is None:
            continue
        folder = machine_folder(machine, root)
        try:
            if not files and Path(source).resolve().is_relative_to(base.resolve()):
                done.values[option] = str(source)          # already in the tree: nothing to copy
                continue
            if files:
                target = folder / 'gathered'
                for path in files:
                    _copy_one(Path(path), target, option, done)
                done.values[option] = str(target)
            elif Path(source).is_dir():
                kept = _recognised(option, Path(source))
                if not kept:
                    raise OSError('No recognised file in the folder.')
                target = _choice_folder(folder, Path(source))
                for path in kept:
                    _copy_one(path, target, option, done)
                done.values[option] = str(target)
            else:
                done.values[option] = str(_copy_one(Path(source), folder, option, done))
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


# Fields whose label does not say « optional » although a free replacement runs without them: EmuTOS, and C-BIOS for the MSX2+'s
# cartridges (its disks need the player's own).
REPLACED = frozenset(('atarist_tos', 'msx2plus_bios', 'msx2plus_subrom'))


def _comes_with_us(option: str) -> bool:
    """A free BIOS that comes with the converter takes this one's place. Emptying the field is no choice of it, it has a setting of its
    own (bios_choice.py): so it is not in `REPLACED`."""
    from .bios_choice import CHOICES, of
    return any(choice.path == option and of(system) is not None for system, choice in CHOICES.items())


def _fetched(option: str) -> bool:
    """Every machine that reads it starts without the player's (registry.FIRMWARE_NEED): the Amstrad CPC's are fetched."""
    from .systems.registry import FIRMWARE_NEED, NOTHING
    needs = {need[0] for need in FIRMWARE_NEED.values() if option in need[1:]}
    return needs == {NOTHING}


def replaceable(option: str) -> bool:
    """A firmware whose empty field can be the player's choice: a free replacement takes its place, or the machine does without."""
    return option in REPLACED or optional(option)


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
            elif line is not None and not firmware_search.lacks(option, line.candidates[0].roles):
                state, name, ticked = 'set', Path(value).name, False
            elif firmware_search.present(option, value):
                from .paths import selected_bios_path
                state, name, ticked = 'set', selected_bios_path(value).name, False
            elif option in tree:
                state, name, ticked = 'set', Path(tree[option]).name, False
            else:
                state, name, ticked = ('optional' if optional(option) or _comes_with_us(option) or _fetched(option) else 'missing'), '', False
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
