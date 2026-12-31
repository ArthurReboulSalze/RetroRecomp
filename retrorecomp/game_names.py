"""The names the game list shows (Compiled Games, its card, the front-end, the search): presentation only (1.15.2).

Three things change a name there, and nothing else reads them:

* a name the player gave (« Rename », every machine), kept on this PC in the converter's data folder (`game-names.json`, versioned),
  keyed by the game's machine and identity (its dump's SHA-256), never by its path: a Windows and a Linux export of one dump share
  it, and a moved export keeps it;
* an exe made of one disc alone (« (Disc 2 of 3) », `disc_tags`) while the game of all its discs is listed too;
* when two games of the library show the same title, the difference their arcade catalogue gives (players, then the set's own
  words: region, version), computed each time the list is built: MAME's Turtles in Time in its 2- and 4-player sets read
  « … (2P) » and « … (4P) ».

A given name replaces the title, and the automatic difference follows it (« Turtles (4P) ») unless the player already typed it.
Neither is written into an export, a report, a request or a stamp: no game
is converted again for a name, and box-art searches keep the real title (`compiled_games.Game.title`)."""
from __future__ import annotations

from functools import lru_cache
import json
import os
from pathlib import Path
import re
import threading

from . import data_places
from .paths import data_directory

FILE = 'game-names.json'
FORMAT = 1
LONGEST = 120
_lock = threading.Lock()
_sets: dict[tuple[str, int], str] = {}          # a report's set name, by its path and modification time
_discs: dict[tuple[str, int], tuple] = {}       # a report's `rom.disc_games`, by its path and modification time


def _path() -> Path:
    return data_places.file(FILE, data_directory())


def _aside(path: Path) -> Path:
    """Where a damaged names file goes: `game-names.json.bad`, then `.bad2`, `.bad3`… (an earlier one is never written over)."""
    number = 1
    while (found := path.with_name(FILE + '.bad' + (str(number) if number > 1 else ''))).exists():
        number += 1
    return found


def key(system: str, identity: str) -> str:
    return f'{system}/{identity}'


def names() -> dict[str, str]:
    """The given names, by `key`. A missing, unreadable or newer-format file gives none (and is never overwritten by a reader)."""
    try:
        data = json.loads(_path().read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict) or data.get('format') != FORMAT or not isinstance(data.get('names'), dict):
        return {}
    return {str(k): v for k, v in data['names'].items() if isinstance(v, str) and v.strip()}


def clean(name: str | None) -> str:
    """One line, no control characters, at most LONGEST characters."""
    text = ''.join(' ' if ch.isspace() else ch for ch in str(name or '') if ch.isprintable() or ch.isspace())
    return ' '.join(text.split())[:LONGEST].strip()


def rename(system: str, identity: str, name: str | None, title: str = '') -> str:
    """Give a game a name, or take it back (empty, or the real `title`): the name kept, '' when none."""
    from .library import atomic_json
    text = clean(name)
    if text == title:
        text = ''
    with _lock:
        path = _path()
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
        except FileNotFoundError:
            data = {'format': FORMAT, 'names': {}}
        except ValueError:                                  # damaged: kept aside, never written over
            data = None
        if isinstance(data, dict) and data.get('format', FORMAT) != FORMAT:
            raise ValueError('game-names.json comes from a newer converter.')
        if not isinstance(data, dict) or not isinstance(data.get('names', {}), dict):
            path.replace(_aside(path))
            data = {}
        kept = dict(data.get('names') or {})
        if text:
            kept[key(system, identity)] = text
        else:
            kept.pop(key(system, identity), None)
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_json(path, {'format': FORMAT, 'names': dict(sorted(kept.items()))})
    return text


# --- the automatic difference -------------------------------------------------------------------------------------------

@lru_cache(maxsize=None)
def _catalogue(system: str) -> dict:
    """The arcade catalogue of a machine, by set ({} for a machine without one)."""
    from .systems import get_profile
    catalogues = getattr(get_profile(system), 'catalogues', None)
    if not catalogues or not catalogues.local_catalogue:
        return {}
    from . import catalogue_record
    table = catalogue_record.module_for(catalogues.local_catalogue).catalogue()   # catalogue_record is stamped: read, never changed
    rows = table.get('games') if isinstance(table, dict) else table                    # the Neo Geo's catalogue() is its list of games
    return {row['set']: row for row in rows or () if isinstance(row, dict) and 'set' in row}


def _set_name(game) -> str:
    """The set a game was converted from, as its report says (arcade boards only); '' when unknown."""
    try:
        stamp = os.stat(game.report).st_mtime_ns
    except (OSError, TypeError, ValueError):
        return ''
    found = _sets.get((game.report, stamp))
    if found is None:
        try:
            rom = json.loads(Path(game.report).read_text(encoding='utf-8')).get('rom') or {}
            found = str(rom.get('set') or '') if isinstance(rom, dict) else ''
        except (OSError, ValueError, AttributeError):
            found = ''
        _sets[(game.report, stamp)] = found
    return found


def _disc_games(game) -> tuple:
    """The identities of each disc alone as a game that a game of several discs names (its report's `rom.disc_games`; psx.py)."""
    try:
        stamp = os.stat(game.report).st_mtime_ns
    except (OSError, TypeError, ValueError):
        return ()
    found = _discs.get((game.report, stamp))
    if found is None:
        try:
            rom = json.loads(Path(game.report).read_text(encoding='utf-8')).get('rom') or {}
            listed = rom.get('disc_games') if isinstance(rom, dict) else None
            found = tuple(value for value in listed if isinstance(value, str)) if isinstance(listed, list) else ()
        except (OSError, ValueError, AttributeError):
            found = ()
        _discs[(game.report, stamp)] = found
    return found


def _exports_discs(system) -> bool:
    """Its profile names the discs of a game as games of their own (`earlier_games`): other machines' reports are never read here."""
    try:
        from .systems import find_profile
        return getattr(find_profile(system), 'earlier_games', None) is not None
    except Exception:
        return False


def disc_tags(games) -> dict:
    """{game key: ' (Disc 2 of 3)'} for an exe made of one disc alone (before the discs of a game were one game, 1.20.0) while the
    game of all its discs is in the same list: the two are told apart. The words follow the discs' own file names (« (Disc 2) »),
    like the catalogue's « (4P) »."""
    games = list(games)
    parts, readable = {}, {}
    for game in games:
        if game.system not in readable:         # only a machine whose discs were exported one per disc before reads its reports
            readable[game.system] = _exports_discs(game.system)
        listed = _disc_games(game) if readable[game.system] and getattr(game, 'report', None) else ()
        for number, identity in enumerate(listed, 1):
            parts.setdefault((game.system, identity), (number, len(listed)))
    tags = {}
    for game in games:
        found = parts.get((game.system, game.identity))
        if found is not None:
            tags[game.key] = f' (Disc {found[0]} of {found[1]})'
    return tags


def catalogue_row(game) -> dict | None:
    try:
        return _catalogue(game.system).get(_set_name(game)) if _set_name(game) else None
    except (KeyError, ValueError, ImportError):
        return None


_PLAYERS = re.compile(r'\b\d\s*Players?\b,?\s*', re.I)


def _own_words(row: dict) -> str:
    """The set's own words in its catalogue title, its players left out: « (4 Players ver UAA) » gives « ver UAA »."""
    found = re.search(r'\(([^()]*)\)\s*$', str(row.get('title') or ''))
    words = _PLAYERS.sub('', found.group(1)).strip(' ,') if found else ''
    return words or str(row.get('set') or '')


def differences(rows: dict) -> dict:
    """What tells apart games that show one title: {its key: ' (…)' or ''}. `rows` holds each game's catalogue row (None: none)."""
    parts = {k: [] for k in rows}
    players = {k: row.get('players') for k, row in rows.items() if row and row.get('players')}
    if len(set(players.values())) > 1:
        for k, count in players.items():
            parts[k].append(f'{count}P')
    alike: dict[tuple, list] = {}
    for k, row in rows.items():
        if row:
            alike.setdefault(tuple(parts[k]), []).append(k)
    for same in alike.values():
        sets = {rows[k].get('set') for k in same}
        if len(same) > 1 and len(sets) > 1:           # one set exported twice is one game: nothing to tell apart
            for k in same:
                parts[k].append(_own_words(rows[k]))
    return {k: f' ({", ".join(words)})' if words else '' for k, words in parts.items()}


def shown_names(games, given: dict | None = None) -> dict:
    """{game key: (the title the list shows, its automatic difference or '')}: a given name or the real title, then the
    difference from a namesake (same real title), unless the player's name already holds it."""
    given = names() if given is None else given
    games = list(games)
    discs = disc_tags(games)
    alike: dict[str, list] = {}
    for game in games:
        alike.setdefault(game.title.casefold(), []).append(game)
    shown = {}
    for group in alike.values():
        found = differences({game.key: catalogue_row(game) for game in group}) if len(group) > 1 else {}
        for game in group:
            name, tag = given.get(key(game.system, game.identity)), found.get(game.key, '')
            if name and tag and re.search(rf'(?<!\w){re.escape(tag.strip()[1:-1])}(?!\w)', name, re.I):
                tag = ''                                    # typed by the player: not twice
            tag += discs.get(game.key, '')
            shown[game.key] = ((name or game.title) + tag, tag)
    return shown


def shown_titles(games, given: dict | None = None) -> dict:
    """{game key: the title the list shows} (shown_names without the difference apart)."""
    return {k: title for k, (title, _tag) in shown_names(games, given).items()}
