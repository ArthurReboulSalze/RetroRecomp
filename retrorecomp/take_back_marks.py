"""The games whose last reconversion from their own export failed: their original is asked for until a conversion of the game succeeds (1.15.7).

A take-back can fail in many ways: the export does not give its original back, the rebuilt file is refused, or the conversion from it fails (a later
change that breaks it). Each time the game is marked here, its original's folder is asked for at once (reconvert_run, ui_bridge_games), and every
later reconversion asks for the original instead of trying the export again, until one conversion of the game succeeds, from any source.

One small file in the data folder: {"schema": 1, "games": ["<system>:<identity>", ...]}. Losing it only means the export is tried again. An interface
module: no stamp hashes it.
"""
from __future__ import annotations

import json
import threading

FILE = 'take-back-failed.json'
SCHEMA = 1
_LOCK = threading.Lock()


def _path():
    from . import data_places
    from .paths import data_directory
    return data_places.file(FILE, data_directory())


def _read() -> set[str]:
    try:
        data = json.loads(_path().read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return set()
    games = data.get('games') if isinstance(data, dict) and data.get('schema') == SCHEMA else None
    return {game for game in games if isinstance(game, str)} if isinstance(games, list) else set()


def _write(games: set[str]) -> None:
    from .library import atomic_json
    try:
        if games or _path().exists():
            _path().parent.mkdir(parents=True, exist_ok=True)
            atomic_json(_path(), {'schema': SCHEMA, 'games': sorted(games)})
    except OSError:
        pass                    # the export is tried again next time: nothing worse


def marked(system: str, identity: str) -> bool:
    with _LOCK:
        return f'{system}:{identity}' in _read()


def mark(system: str, identity: str) -> None:
    with _LOCK:
        games = _read()
        if f'{system}:{identity}' not in games:
            _write(games | {f'{system}:{identity}'})


def clear(system: str, identity: str) -> None:
    """A conversion of the game succeeded: its export may be asked again."""
    with _LOCK:
        games = _read()
        if f'{system}:{identity}' in games:
            _write(games - {f'{system}:{identity}'})
