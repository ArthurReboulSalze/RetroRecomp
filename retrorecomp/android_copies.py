"""The Android versions of games kept on this computer (Arthur, 28 December 2026): made ahead of time, or for a phone's tick, and there for the next phone.

A copy is a folder of `datas/android`: the game, `card.json` and `cover.png` (android_build.Made.folder), under its machine and dump. It stays after a phone
fetched it; it goes when the player removes it. A phone's list has these first (`rows`), then the games that would be made for it.

An interface module: no game of the PC is built with it, so it is in no stamp of theirs.
"""
from __future__ import annotations

import contextlib
import json
import os
import shutil
import threading
from dataclasses import dataclass
from pathlib import Path


def key_of(system: str, identity: str) -> str:
    """A game here and on the phone: its machine and its dump, never a file's name (Library.java has the same)."""
    return f'{system}:{identity}'


@dataclass(frozen=True)
class Copy:
    key: str
    system: str
    identity: str
    console: str                # its machine's folder on the phone
    file: str                   # its file in `folder`, and its name on the phone unless another game has it
    title: str
    made: str                   # android_build.made
    sha256: str
    converted: int              # milliseconds
    contract: int               # what it asks of the app
    beside: str                 # android_build.beside: the PC game it goes with
    size: int                   # the three files
    folder: Path


def read(folder: Path) -> Copy | None:
    """A copy's folder; None for one that is not whole."""
    try:
        card = json.loads((folder / 'card.json').read_text(encoding='utf-8'))
        file, console = card['file'], card['console']
        if not all(isinstance(card[name], str) and card[name] for name in ('file', 'console', 'system', 'identity', 'title', 'made', 'sha256')) or Path(file).name != file or not (folder / file).is_file():
            return None
        size = sum(path.stat().st_size for path in folder.iterdir())
        return Copy(key_of(card['system'], card['identity']), card['system'], card['identity'], console, file, card['title'], card['made'], card['sha256'],
                    int(card.get('converted') or 0), int(card.get('contract') or 0), str(card.get('beside') or ''), size, folder)
    except (OSError, ValueError, KeyError, TypeError):
        return None


class Copies:
    """The copies of this computer. One for the converter's life; every method may be called from any thread."""

    def __init__(self, folder: Path | None = None):
        if folder is None:
            from .paths import data_directory
            folder = data_directory() / 'android'
        self.folder = folder
        self.lock = threading.Condition(threading.RLock())
        self.using: dict[str, int] = {}             # copies that are read now: neither replaced nor removed under the reader
        self.version = 0                            # grows with every change: a phone's page is given the list again
        self._copies: dict[str, Copy] | None = None

    # --- the folders

    def all(self) -> dict[str, Copy]:
        with self.lock:
            if self._copies is None:
                self._copies = {}
                with contextlib.suppress(OSError):
                    self._tidy()
                    for folder in sorted(self.folder.iterdir()):
                        if folder.is_dir() and (copy := read(folder)) is not None:
                            self._copies[copy.key] = copy
            return dict(self._copies)

    def _tidy(self) -> None:
        """What a converter closed in the middle of `put` left: the copy of before comes back, a half-written one goes."""
        for folder in list(self.folder.iterdir()):
            if folder.name.endswith('.old'):
                place = folder.with_name(folder.name[:-4])
                if place.exists():
                    shutil.rmtree(folder, ignore_errors=True)
                else:
                    os.replace(folder, place)
            elif folder.name.endswith('.new'):
                shutil.rmtree(folder, ignore_errors=True)

    def get(self, key: str) -> Copy | None:
        return self.all().get(key)

    def put(self, made: Path) -> Copy:
        """The folder android_build left becomes this game's copy; the one before stays whole until then."""
        from .anvil import _rename_retrying
        fresh = read(made)
        if fresh is None:
            raise RuntimeError('The Android version of this game is not whole.')
        place = self.folder / f'{fresh.system}-{fresh.identity[:12]}'
        coming, former = place.with_name(place.name + '.new'), place.with_name(place.name + '.old')
        self.all()
        with self.lock:
            self.folder.mkdir(parents=True, exist_ok=True)
            shutil.rmtree(coming, ignore_errors=True)
            shutil.move(made, coming)
            self._free(fresh.key)
            shutil.rmtree(former, ignore_errors=True)
            if place.exists():
                _rename_retrying(place, former)
            try:
                _rename_retrying(coming, place)
            except OSError:
                if former.exists():
                    _rename_retrying(former, place)
                raise
            shutil.rmtree(former, ignore_errors=True)
            copy = self._copies[fresh.key] = read(place)
            self.version += 1
        return copy

    def remove(self, keys=None) -> int:
        """These copies (all: None) leave this computer; the phones keep their games. The room given back."""
        freed = 0
        with self.lock:
            for key, copy in self.all().items():
                if keys is not None and key not in keys:
                    continue
                self._free(key)
                shutil.rmtree(copy.folder, ignore_errors=True)
                if not (copy.folder / 'card.json').exists():
                    del self._copies[key]
                    freed += copy.size
            self.version += 1
        return freed

    def _free(self, key: str) -> None:
        self.lock.wait_for(lambda: not self.using.get(key))

    @contextlib.contextmanager
    def reading(self, key: str):
        """The copy as it is now, whole until the end of the block; None when there is none."""
        with self.lock:
            copy = self.get(key)
            self.using[key] = self.using.get(key, 0) + 1
        try:
            yield copy
        finally:
            with self.lock:
                self.using[key] -= 1
                self.lock.notify_all()

    def rows(self, games: list[dict]) -> list[dict]:
        """The rows of `POST /games`: the collection's (`phone_link.offered`), each with its copy when there is one, and the copies whose game is not in it any more.
        Those that are here come first. `size`: 0 for a game that would be made; `sha256` and `converted`: which version this is."""
        from .android_build import contract
        copies = self.all()
        known = {row['key'] for row in games}
        alone = [{'key': copy.key, 'system': copy.system, 'identity': copy.identity, 'console': copy.console, 'file': copy.file, 'title': copy.title, 'ready': True, 'made': copy.made}
                 for key, copy in copies.items() if key not in known]
        rows, taken = [], set()
        for row in sorted([*games, *alone], key=lambda row: row['key']):        # the names do not depend on what is ready: a game keeps its own while the phone waits for it
            copy, name, number = copies.get(row['key']), row['file'], 2
            while (row['console'], name) in taken:              # two games of one name, a hack in a folder of its own: two games there too
                name, number = f"{row['file']} ({number})", number + 1
            taken.add((row['console'], name))
            rows.append({**row, 'file': name, 'size': copy.size if copy else 0, 'sha256': copy.sha256 if copy else '', 'converted': copy.converted if copy else 0,
                         'contract': copy.contract if copy else contract(row['system'])})
        return sorted(rows, key=lambda row: (not row['size'], row['title'].casefold(), row['console'], row['key']))
