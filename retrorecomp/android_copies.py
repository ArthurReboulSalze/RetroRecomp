"""The Android versions of games kept on this computer, and which of them a phone gets (Arthur, 28 December 2026).

A copy is a folder of `datas/android`: the game, `card.json` and `cover.png` (android_build.Made.folder), under its machine and dump. It stays after it was
sent. A phone is given by itself the copies that were asked for here; anything else it has to tick. The phone says what it holds and what its player
deleted there (phone_link, GET /have); beside the copies, `phones.json` keeps the last answer of each phone, for the window to show while it is away,
and the digest of what this computer sent it: a copy made since takes that one's place whatever the clocks say.

An interface module: no game of the PC is built with it, so it is in no stamp of theirs.
"""
from __future__ import annotations

import contextlib
import json
import os
import shutil
import threading
import time
from dataclasses import dataclass
from pathlib import Path

ROOM_LEFT = 32 << 20            # what the phone keeps free (Calls.java, put)
PHONES = 8                      # as many as phone_link.keep


def key_of(system: str, identity: str) -> str:
    """A game here and on the phone: its machine and its dump, never a file's name (Library.java has the same)."""
    return f'{system}:{identity}'


@dataclass(frozen=True)
class Copy:
    key: str
    system: str
    identity: str
    console: str                # its machine's folder on the phone
    file: str                   # its file in `folder`, and its name on the phone unless another game has it there
    title: str
    made: str                   # android_build.made
    sha256: str
    converted: int              # milliseconds
    contract: int               # what it asks of the app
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
                    int(card.get('converted') or 0), int(card.get('contract') or 0), size, folder)
    except (OSError, ValueError, KeyError, TypeError):
        return None


class Copies:
    """The copies of this computer and what each phone last said. One for the converter's life; every method may be called from any thread."""

    def __init__(self, folder: Path | None = None):
        if folder is None:
            from .paths import data_directory
            folder = data_directory() / 'android'
        self.folder = folder
        self.lock = threading.Condition(threading.RLock())
        self.using: dict[str, int] = {}             # copies that are read now: neither replaced nor removed under the reader
        self.version = 0                            # grows with every change a phone should hear of
        self._copies: dict[str, Copy] | None = None
        self._state: dict | None = None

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
                os.replace(place, former)
            os.replace(coming, place)
            shutil.rmtree(former, ignore_errors=True)
            copy = self._copies[fresh.key] = read(place)
            self._changed()
        return copy

    def remove(self, keys=None) -> int:
        """These copies (all: None) leave this computer; the phones keep their games. The room given back."""
        freed, gone = 0, set()
        with self.lock:
            for key, copy in self.all().items():
                if keys is not None and key not in keys:
                    continue
                self._free(key)
                shutil.rmtree(copy.folder, ignore_errors=True)
                if not (copy.folder / 'card.json').exists():
                    del self._copies[key]
                    freed += copy.size
                    gone.add(key)
            state = self._read()
            state['asked'] = [key for key in state['asked'] if key not in gone]
            self._save()
            self._changed()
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

    # --- what was asked for here, and what the phones said

    def _read(self) -> dict:
        if self._state is None:
            state = {}
            with contextlib.suppress(OSError, ValueError):
                state = json.loads((self.folder / 'phones.json').read_text(encoding='utf-8'))
            state = state if isinstance(state, dict) else {}
            names = lambda where, name: [key for key in where[name] if isinstance(key, str)] if isinstance(where.get(name), list) else []
            phones = state.get('phones')
            self._state = {'schema': 1, 'asked': names(state, 'asked'), 'held': names(state, 'held'), 'phones': {}}
            for phone, said in (phones.items() if isinstance(phones, dict) else ()):
                if isinstance(said, dict) and isinstance(said.get('since'), int):
                    self._state['phones'][phone] = {'since': said['since'], **{name: said[name] if isinstance(said.get(name), dict) else {} for name in ('have', 'sent')},
                                                    **{name: names(said, name) for name in ('without', 'again')}}
        return self._state

    def _save(self) -> None:
        from .library import atomic_json
        with contextlib.suppress(OSError):          # what a phone holds is asked again at its next visit
            self.folder.mkdir(parents=True, exist_ok=True)
            atomic_json(self.folder / 'phones.json', self._read())

    def _changed(self) -> None:
        self.version += 1

    def ask(self, key: str) -> None:
        """Asked for on this computer: it goes by itself to the phones, one where it was deleted too, from now on."""
        with self.lock:
            state = self._read()
            state['asked'] = [*(one for one in state['asked'] if one != key), key]
            state['held'] = [one for one in state['held'] if one != key]
            for said in state['phones'].values():
                said['without'] = [one for one in said['without'] if one != key]
                said['again'] = [*(one for one in said['again'] if one != key), key]
            self._save()
            self._changed()

    def drop(self, key: str) -> None:
        """The cross of the window's card: it goes to no phone by itself any more. The copy stays, and a phone may still tick it."""
        with self.lock:
            state = self._read()
            state['asked'] = [one for one in state['asked'] if one != key]
            state['held'] = [*(one for one in state['held'] if one != key), key]
            self._save()
            self._changed()

    def heard(self, phone: str, answer: dict) -> None:
        """A phone's own word (GET /have): the games it holds, and those its player deleted there."""
        have = {}
        for one in answer.get('games') or ():
            if isinstance(one, dict) and all(isinstance(one.get(name), str) and one[name] for name in ('system', 'identity', 'console', 'file')):
                have[key_of(one['system'], one['identity'])] = {'console': one['console'], 'file': one['file'], 'made': str(one.get('made') or ''),
                                                               'sha256': str(one.get('sha256') or ''), 'converted': one['converted'] if isinstance(one.get('converted'), int) else 0}
        with self.lock:
            phones = self._read()['phones']
            said = phones.pop(phone, None) or {'since': int(time.time() * 1000), 'sent': {}, 'again': []}
            again = [key for key in said['again'] if key not in have]
            phones[phone] = {'since': said['since'], 'have': have, 'sent': {key: digest for key, digest in said['sent'].items() if key in have},
                             'without': [key for key in answer.get('without') or () if isinstance(key, str) and key not in have and key not in again], 'again': again}
            for old in list(phones)[:-PHONES]:
                del phones[old]
            self._save()

    def received(self, phone: str, copy: Copy, console: str, file: str) -> None:
        with self.lock:
            if (said := self._read()['phones'].get(phone)) is None:
                return
            said['have'][copy.key] = {'console': console, 'file': file, 'made': copy.made, 'sha256': copy.sha256, 'converted': copy.converted}
            said['sent'][copy.key] = copy.sha256
            said['without'] = [key for key in said['without'] if key != copy.key]
            said['again'] = [key for key in said['again'] if key != copy.key]
            self._read()['held'] = [key for key in self._read()['held'] if key != copy.key]        # ticked there: its next versions follow
            self._save()

    def forget(self, phone: str) -> None:
        with self.lock:
            if self._read()['phones'].pop(phone, None) is not None:
                self._save()

    def on(self, phone: str) -> dict:
        """What this phone said it holds, by key: console, file, made, sha256, converted."""
        with self.lock:
            return dict(self._read()['phones'].get(phone, {}).get('have', {}))

    def goes(self, phone: str) -> list[Copy]:
        """The copies this phone is given without a tick, in the order they were asked for:
        - newer than the one it holds: made since this computer sent that one, or made later than another computer's;
        - not there, asked for here: made since the two know each other, or on no phone yet. Never one that was deleted there, unless it was asked for again since."""
        with self.lock:
            state, copies = self._read(), self.all()
            said = state['phones'].get(phone) or {'since': 1 << 62, 'have': {}, 'sent': {}, 'without': [], 'again': []}        # one that has said nothing yet
            elsewhere = {key for one in state['phones'].values() for key in one['have']}
            out = []
            for key in [*state['asked'], *(key for key in said['have'] if key not in state['asked'])]:
                copy, there = copies.get(key), said['have'].get(key)
                if copy is None or key in state['held']:
                    continue
                if there is not None:
                    if there['sha256'] != copy.sha256 and (said['sent'].get(key) == there['sha256'] or copy.converted > there['converted']):
                        out.append(copy)
                elif key not in said['without'] and (copy.converted > said['since'] or key not in elsewhere or key in said['again']):
                    out.append(copy)
            return out

    def rows(self, phone: str, games: list[dict], room: int, contract: int, refused=()) -> tuple[list[dict], dict]:
        """The rows of `POST /games`, and {key: 'no_room' or 'app_old'} for the copies that cannot go. `games`: the collection's (`phone_link.offered`), whose
        copies are added here, with the copies whose game is not in it any more. `refused`: not sent again during this visit."""
        from .android_build import CONTRACT
        with self.lock:
            copies, have, gives = self.all(), self.on(phone), {copy.key: copy for copy in self.goes(phone)}
            said = self._read()['phones'].get(phone) or {'since': 0, 'without': []}
            since, without = said['since'], set(said['without'])
        held, left, taken = {}, room - ROOM_LEFT, {(one['console'], one['file']): key for key, one in have.items()}
        for key, copy in gives.items():
            if copy.contract > contract:
                held[key] = 'app_old'
            elif copy.size > left:
                held[key] = 'no_room'
            else:
                left -= copy.size
        known = {row['key'] for row in games}
        alone = [{'key': copy.key, 'system': copy.system, 'identity': copy.identity, 'console': copy.console, 'file': copy.file, 'title': copy.title, 'ready': True, 'made': copy.made}
                 for key, copy in copies.items() if key not in known]
        rows = []
        for row in [*games, *alone]:
            key, copy, there = row['key'], copies.get(row['key']), have.get(row['key'])
            row = {**row, 'ready': row['ready'] and (CONTRACT if copy is None else copy.contract) <= contract}
            if there is not None:                   # the name it has there: its custom settings follow it
                row['console'], row['file'] = there['console'], there['file']
            else:                                   # two games of one name, a hack in a folder of its own: neither takes the other's place
                name, number = row['file'], 2
                while taken.get((row['console'], row['file']), key) != key:
                    row['file'], number = f'{name} ({number})', number + 1
            taken[row['console'], row['file']] = key
            newer = key in gives and there is not None
            row['state'] = 'new' if there is None else 'update' if newer or copy is None and there['made'] != row['made'] else 'same'
            row['send'] = key in gives and key not in held and key not in refused
            # a phone that was just paired is shown everything that is ready for it
            row['tick'] = not row['send'] and copy is not None and there is None and copy.converted <= since and key not in without and key not in refused
            row['size'] = copy.size if copy is not None else 0
            rows.append(row)
        rows.sort(key=lambda row: (row['title'].casefold(), row['console']))
        order = {key: at for at, key in enumerate(gives)}
        return sorted(rows, key=lambda row: order.get(row['key'], len(order)) if row['send'] else len(order)), held
