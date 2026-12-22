"""The label that tells apart editions of one game (same machine, same title, other dumps): « A-Train (De) », « A-Train (Fr) ».

Several dumps of one game read as one title (an Amiga slave names « A-Train » in its Czech, German, French and Polish installs,
21 December 2026). Their executables need a name each, and the queue shows the same one (Arthur, 21 December 2026). The label
is chosen, for the whole group at once, from the first of these that gives every edition its own:

1. the machine's own label (`EDITION_READERS`, by the media kind a profile declares): language, chipset, video, platform. A
   reader gives each dump its parts by position; a part every edition shares is left out (« De » and « Fr », not
   « De, OCS » and « Fr, OCS »);
2. the labels in brackets of the file's name (« Game (Europe) », « Game [b] »), as up to 1.15.6;
3. the part of the file's name that differs (« ATrainDe » and « ATrainFr »: « De » and « Fr »);
4. the kind of file, for names that differ in it alone (« 1943_v1.2.lha » and « 1943_v1.2.hdf »: « LHA » and « HDF »);
5. the brackets with « version A », « version B »... in the order of the dumps' SHA-256, as up to 1.15.6.

A game converted already keeps its executable's name (batch._OutputNames.reserve): the label names a new export only.

A judge module: it names files, it puts nothing into a game (stamp_inputs.JUDGE_MODULES).
"""
from __future__ import annotations

from collections import defaultdict
from importlib import import_module
import os
import re

# The machines' readers of an edition's own label, by the kind of media a profile declares (`media_kinds`): the module's
# `edition_parts(path, variant, read)`, a tuple of short strings by position (`read` False: from the name alone). A table here, not a profile method: a profile's
# module is hashed as code into its machine's game stamps, and a file's name must move no export.
EDITION_READERS = {'whdload': 'amiga_edition'}
_SEPARATORS = ' _-.,;+'


def bracket_hint(path) -> str:
    """The labels in brackets of a file's name (« Game (Europe) [b] »: « Europe, b »); never proof of PAL or NTSC timing."""
    return ', '.join(re.findall(r'[\(\[]([^\)\]]+)[\)\]]', os.path.splitext(os.path.basename(str(path)))[0])).strip()


def version_letter(number: int) -> str:
    label = ''
    while number >= 0:
        label = chr(65 + number % 26) + label
        number = number // 26 - 1
    return label


def machine_parts(item, read: bool = True) -> tuple[str, ...]:
    """The parts of an edition's own label its machine reads (`EDITION_READERS`), without opening its file unless `read`; ()
    for a machine without a reader."""
    from .systems import get_profile
    try:
        kinds = getattr(get_profile(item.system), 'media_kinds', None) or ()
    except (KeyError, ValueError):
        return ()
    for kind in kinds:
        if kind in EDITION_READERS:
            try:
                reader = import_module('.' + EDITION_READERS[kind], __package__)
                found = reader.edition_parts(item.path, getattr(item, 'variant', '') or '', read)
            except (OSError, ValueError):
                return ()
            return tuple(str(part or '') for part in found)
    return ()


def _machine_labels(members) -> list[str] | None:
    """The machine's labels: from the names alone when they tell the editions apart, else with what the files say."""
    named = _part_labels([machine_parts(item, False) for item in members])
    return named if _distinct(named) else _part_labels([machine_parts(item) for item in members])


def _part_labels(parts) -> list[str] | None:
    width = max((len(found) for found in parts), default=0)
    if not width:
        return None
    parts = [found + ('',) * (width - len(found)) for found in parts]
    kept = [position for position in range(width) if len({found[position].casefold() for found in parts}) > 1]
    return [', '.join(found[position] for position in kept if found[position]) for found in parts]


def _common_prefix(names) -> int:
    first = min(names, key=len)
    for size in range(len(first)):
        if any(name[size].casefold() != first[size].casefold() for name in names):
            return size
    return len(first)


def _boundary(stem: str, position: int) -> bool:
    if position >= len(stem):
        return True
    before, after = stem[position - 1], stem[position]
    return before in _SEPARATORS + '()[]' or after in _SEPARATORS + '()[]' or after.isupper() or after.isdigit() != before.isdigit()


def name_labels(paths) -> list[str]:
    """The part of each file's name that the others' names do not share (« ATrainDe », « ATrain.Pl »: « De », « Pl »), its
    separators trimmed; '' for a name that holds nothing more than the others'."""
    stems = [os.path.splitext(os.path.basename(str(path)))[0] for path in paths]
    if len(stems) < 2:
        return [''] * len(stems)
    start = _common_prefix(stems)
    end = _common_prefix([stem[::-1] for stem in stems])
    # Never inside a word: the shared start ends before a separator, a capital or a digit (« ATrain|De », « Lotus|2 »), the
    # shared end begins with a separator (« Sonic Alpha » and « Sonic Beta » keep their « a »).
    while start and not all(_boundary(stem, start) for stem in stems):
        start -= 1
    while end and not all(stem[len(stem) - end] in _SEPARATORS + '()[]' for stem in stems):
        end -= 1
    found = []
    for stem in stems:
        middle = stem[start:max(start, len(stem) - end)]
        found.append(middle.strip(_SEPARATORS + '()[]'))
    return found


def kind_labels(paths) -> list[str]:
    """Each file's extension in capitals (« HDF », « LHA »), '' for a file without one."""
    return [os.path.splitext(str(path))[1].lstrip('.').upper() for path in paths]


def _distinct(labels) -> bool:
    return labels is not None and all(labels) and len({label.casefold() for label in labels}) == len(labels)


def _old_suffixes(editions, given) -> list[str]:
    """Up to 1.15.6: the brackets, with « version A », « version B »... where they do not tell editions apart (by SHA-256). A
    label given already, or that a file's own brackets say (« Game (version A) »), is replaced by the first free letter's."""
    hints = defaultdict(list)
    for position, item in enumerate(editions):
        hints[bracket_hint(item.path).casefold()].append((item.sha256, position, item))
    found = [''] * len(editions)
    for members in hints.values():
        for number, (_, position, item) in enumerate(sorted(members, key=lambda entry: entry[0])):
            hint = bracket_hint(item.path)
            found[position] = (hint + ', ' if hint else '') + 'version ' + version_letter(number) \
                if len(members) > 1 or not hint else hint
    used = {label.casefold() for label in given.values()}
    # The files whose brackets are their whole label first, then by SHA-256: the same labels whatever the queue's order.
    left = sorted((position for position, item in enumerate(editions) if item.sha256 not in given),
                  key=lambda position: (found[position] != bracket_hint(editions[position].path), editions[position].sha256))
    wanted = used | {found[position].casefold() for position in left}
    for position in left:
        if found[position].casefold() in used:
            hint, number = bracket_hint(editions[position].path), 0
            while (label := (hint + ', ' if hint else '') + 'version ' + version_letter(number)).casefold() in wanted:
                number += 1
            wanted.add(label.casefold())
            found[position] = label
        used.add(found[position].casefold())
    return found


def group_labels(editions, given=None) -> list[str]:
    """The label of each edition of one group (one item per dump), in the order given (see the module's text). `given`: SHA-256 ->
    the label an edition has already; a way that would give one of these to another edition is passed over."""
    given = given or {}
    kept = {label.casefold() for label in given.values()}
    for labels in (_machine_labels(editions), [bracket_hint(item.path) for item in editions],
                   name_labels([item.path for item in editions]), kind_labels([item.path for item in editions])):
        if _distinct(labels) and not any(label.casefold() in kept for label, item in zip(labels, editions) if item.sha256 not in given):
            return labels
    return _old_suffixes(editions, given)


def labels(items) -> dict[int, str]:
    """index -> label for the items that share their machine and title with another dump; the others have none. An item the
    queue already labelled (`edition`, over the whole queue) keeps its label, alone in the batch too, so that the executable
    is named as its row; the others of its group are labelled as the whole group would be, never as one of those. Every alias of one dump (the same
    file twice) has its label."""
    groups = defaultdict(list)
    result = {}
    for index, item in enumerate(items):
        if item.system and item.sha256 and not item.error:
            groups[(item.system, item.title.casefold())].append((index, item))
            if getattr(item, 'edition', ''):
                result[index] = item.edition
    for group in groups.values():
        if len({item.sha256 for _, item in group}) < 2:
            continue
        given = {item.sha256: item.edition for _, item in group if getattr(item, 'edition', '')}
        editions = {}
        for index, item in group:
            editions.setdefault(item.sha256, item)
        chosen = dict(zip(editions, group_labels(list(editions.values()), given))) if len(given) < len(editions) else {}
        chosen.update(given)
        for index, item in group:
            if chosen.get(item.sha256):
                result[index] = chosen[item.sha256]
    return result


# The label in an executable's name, after its title: everything between the first bracket and the last, so a name with several
# groups (« Game (version B) (2) », « Game (Europe) (Beta) ») is one label, and « title (label) » is that name again.
# batch._OutputNames.reserve keeps by it the names `exported_label` reads by it.
LABEL_PATTERN = r' \((.+)\)'


def exported_label(title: str, executable) -> str:
    """The label an export's name carries (« A-Train (version B).exe » of « A-Train »: « version B »), '' for none: a game
    converted already is shown as its executable is named, which a reconversion keeps (batch._OutputNames.reserve)."""
    from .core import executable_name
    plain = os.path.splitext(executable_name(title))[0] if os.name == 'nt' else executable_name(title)
    stem = os.path.splitext(os.path.basename(str(executable)))[0] if os.name == 'nt' else os.path.basename(str(executable))
    found = re.fullmatch(re.escape(plain) + LABEL_PATTERN, stem, flags=re.IGNORECASE)
    return found.group(1) if found else ''


def queue_titles(rows) -> dict:
    """The queue's titles, as the executables are or will be named: `rows` is [(key, item, executable or None)] of the whole
    queue. Each item's `edition` is set (a converted game: its executable's label; the others: `labels`, over the whole
    queue), and key -> « title (label) » is answered for every row (« title » alone without a label)."""
    usable = [(key, item, executable) for key, item, executable in rows if item.system and item.sha256 and not item.error]
    for key, item, executable in usable:
        item.edition = exported_label(item.title, executable) if executable else ''
    found = labels([item for _, item, _ in usable])
    titles = {}
    for position, (key, item, executable) in enumerate(usable):
        if not executable:
            item.edition = found.get(position, '')
        titles[key] = f'{item.title} ({item.edition})' if item.edition else item.title
    return titles
