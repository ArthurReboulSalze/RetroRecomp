"""The front-end's « Other » category: any program of the player's own, with a name and a picture (Arthur, 27 December 2026).

They are kept in `settings/front-end-other.json` of the data folder, and their pictures in its folder `front-end-other` (docs/FRONT_END_OTHER.md has
the format, which the Android front end shares). None is a game of Retro-Recomp's: they are not in Compiled Games, the queue or the statistics.

A path to run comes from one place only: what the player chose in a file window of this PC (`other_shortcuts.read`, then `Programs.add`).
Nothing here is sent, and no downloaded or shared file, bundle or match is ever read for one. The file is refused as a whole when it does not read; an entry
that breaks a rule is not shown, never repaired by guess, and stays in the file as it is."""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path, PureWindowsPath
import re
import secrets
import shlex
import threading
import time

from .compiled_games import SHA, read_json
from .library import atomic_json
from . import data_places
from .paths import data_directory

FORMAT = 1
SYSTEM = 'other'                    # how the front-end's memory names them: `other:<id>`
NAME, FOLDER = 'front-end-other.json', 'front-end-other'
MOST_BYTES, MOST = 1 << 20, 1000
FILE, LINK = 'file', 'link'         # `app`, an installed Android app, is the phone's
OWN, CHOSEN = 'own', 'chosen'       # the program's icon, or a picture the player gave
WINDOWS_PROGRAMS = ('.exe', '.com', '.bat', '.cmd')
# What a launcher's shortcut may open (`.url` files on the desktop): the start of one installed game, nothing else. Never a web page.
LINKS = tuple(re.compile(pattern, re.IGNORECASE) for pattern in (
    r'steam://(?:rungameid|run)/\d{1,20}/?',
    r'com\.epicgames\.launcher://apps/[\w.%:-]{1,300}\?action=launch(?:&silent=(?:true|false))?',
    r'uplay://launch/\d{1,10}(?:/\d{1,3})?/?',
    # the game's number alone: EA's addresses can also carry a command line for the game (`cmdParams`)
    r'origin2?://game/launch/?\?offerIds=[\w.,:%-]{1,200}(?:&autoDownload=[01])?',
    r'(?:origin2?|link2ea)://launchgame/[\w.:%-]{1,200}(?:\?platform=\w{1,20}(?:&theme=\w{1,20})?)?',
    r'amazon-games://play/[\w.-]{1,120}',
    r'battlenet://[\w]{1,40}/?'))


class Refused(ValueError):
    """Why something cannot be taken, as a string's key."""


def here() -> str:
    return 'windows' if os.name == 'nt' else 'linux'


def plain(text, most) -> bool:
    return isinstance(text, str) and len(text) <= most and not re.search(r'[\x00-\x1f\x7f]', text)


def link_allowed(target) -> bool:
    return isinstance(target, str) and any(rule.fullmatch(target) for rule in LINKS)


def file_allowed(target, platform) -> bool:
    """A program's full path, as that system writes it; whether it is there is another question."""
    if not plain(target, 4096) or not target:
        return False
    if platform == 'windows':
        path = PureWindowsPath(target)
        return (path.is_absolute() and '"' not in target and not target.startswith(('\\\\?\\', '\\\\.\\', '//'))
                and path.suffix.lower() in WINDOWS_PROGRAMS)
    return target.startswith('/')


@dataclass(frozen=True)
class Program:
    """An entry that may be shown here."""
    id: str
    name: str
    kind: str
    target: str
    arguments: str = ''
    folder: str = ''
    picture: str = OWN
    favorite: bool = False
    added: float = 0.0

    system = SYSTEM

    @property
    def key(self) -> str:
        return f'{SYSTEM}:{self.id}'

    @property
    def identity(self) -> str:
        return self.id

    @property
    def executable(self) -> str:
        """What game_presence asks for."""
        return self.target

    @property
    def shown(self) -> str:
        """What the line under the wall says of it: its file's name, or its launcher's."""
        if self.kind == LINK:
            return self.target.split(':', 1)[0].rsplit('.', 1)[-1].capitalize()
        return (PureWindowsPath(self.target) if here() == 'windows' else Path(self.target)).name


def read_entry(entry) -> Program | None:
    """The program of an entry of the file, or None: another platform's, a kind unknown here, or a rule broken."""
    if not isinstance(entry, dict) or entry.get('platform') != here():
        return None
    kind, target = entry.get('kind'), entry.get('target')
    allowed = file_allowed(target, here()) if kind == FILE else link_allowed(target) if kind == LINK and here() == 'windows' else False
    name, arguments, folder = entry.get('name'), entry.get('arguments', ''), entry.get('folder', '')
    added = entry.get('added', 0)
    if not (allowed and isinstance(entry.get('id'), str) and SHA.fullmatch(entry['id']) and plain(name, 200) and name.strip()
            and plain(arguments, 8000) and plain(folder, 4096) and '"' not in folder and entry.get('picture', OWN) in (OWN, CHOSEN)
            and isinstance(added, (int, float)) and 0 <= added < 1e11):
        return None
    if arguments and here() != 'windows' and not _cuts(arguments):
        return None
    if folder and not (PureWindowsPath(folder).is_absolute() if here() == 'windows' else folder.startswith('/')):
        return None
    return Program(entry['id'], name.strip(), kind, target, arguments, folder, entry.get('picture', OWN), entry.get('favorite') is True, float(added))


def _cuts(arguments) -> bool:
    try:
        return bool(shlex.split(arguments))
    except ValueError:
        return False


class Programs:
    """The file, read again before each change and written whole. The entries it does not understand are written back as they were."""

    path = data_places.Kept()

    def __init__(self, directory=None):
        self.directory = Path(directory) if directory else data_directory()
        self.path = data_places.file(NAME, self.directory)
        self.lock = threading.RLock()
        self.data, self.newer, self.unreadable = {'format': FORMAT, 'programs': []}, False, False
        self.held = False                   # it is there and cannot be opened now: nothing is known of it, and nothing is written
        self.read()

    def read(self):
        """What the file says now. One held by another program (an antivirus, a backup) is not a damaged one: `held`, and what was known stays."""
        with self.lock:
            for again in (0.05, 0.15, None):
                try:
                    data = read_json(self.path, MOST_BYTES)
                    break
                except FileNotFoundError:
                    self.held = self.newer = self.unreadable = False
                    return
                except (ValueError, RecursionError):
                    self.held, self.newer, self.unreadable = False, False, True
                    self.data = {'format': FORMAT, 'programs': []}
                    return
                except OSError:
                    if again is None:
                        self.held = True
                        return
                    time.sleep(again)
            number = data.get('format')
            good = number == FORMAT and type(number) is int and isinstance(data.get('programs'), list)
            self.held = False
            self.newer = type(number) is int and number > FORMAT        # a later converter's: never shown, never written over
            self.unreadable = not good and not self.newer
            self.data = data if good else {'format': FORMAT, 'programs': []}

    def all(self) -> list:
        """The programs to show, each id once."""
        with self.lock:
            found = {}
            for entry in self.data['programs'][:MOST]:
                program = read_entry(entry)
                if program is not None:
                    found.setdefault(program.id, program)
            return list(found.values())

    def get(self, key) -> Program | None:
        return next((program for program in self.all() if program.key == key), None)

    def _put_aside(self):
        """A file that was read and says nothing: the player's, whatever is in it. Beside it under a name of its own, never over an earlier one."""
        stamp = time.strftime('%Y%m%d-%H%M%S')
        for number in range(100):
            aside = self.path.with_name(f'{self.path.stem}.unreadable-{stamp}{f"-{number}" if number else ""}.json')
            if not aside.exists():
                os.rename(self.path, aside)
                self.unreadable = False
                return
        raise OSError('no free name')

    def _before_change(self):
        """The file as it is now, another window's changes included; Refused when it may not be written."""
        self.read()
        if self.newer:
            raise Refused('other_newer')
        if self.held:
            raise Refused('other_not_kept')

    def _write(self, entries):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self.unreadable:
                self._put_aside()
            data = {**self.data, 'programs': entries}
            atomic_json(self.path, data)
        except OSError:
            raise Refused('other_not_kept') from None
        self.data = data

    def _changed(self, identity, change):
        """The entries with the one of `identity` changed (`change(entry)`: the new one, None to take it out)."""
        entries = []
        for entry in self.data['programs']:
            if isinstance(entry, dict) and entry.get('id') == identity:
                entry = change(dict(entry))
                if entry is None:
                    continue
            entries.append(entry)
        return entries

    def picture_path(self, identity) -> Path:
        return self.directory / FOLDER / f'{identity}.png'

    def icon_path(self, identity) -> Path:
        return self.directory / FOLDER / f'{identity}.icon.png'

    def _keep(self, path, payload):
        """`payload` as this picture; None: as it was; empty: none any more."""
        if payload is None:
            return
        try:
            if not payload:
                path.unlink(missing_ok=True)
                return
            path.parent.mkdir(parents=True, exist_ok=True)
            partial = path.with_suffix('.part')
            partial.write_bytes(payload)
            os.replace(partial, path)
        except OSError:
            raise Refused('other_not_kept') from None

    def save(self, choice, name, picture=None, icon=None, identity=None) -> Program:
        """A program added, or the one of `identity` changed: `choice` (other_shortcuts.Choice), its name, and the PNG of a picture given and of its
        icon (None: as it was; empty: it has none)."""
        name = ' '.join(str(name or '').split())[:200]
        with self.lock:
            self._before_change()
            fields = {'platform': here(), 'kind': choice.kind, 'target': choice.target, 'name': name}
            fields.update({key: value for key, value in (('arguments', choice.arguments), ('folder', choice.folder)) if value})
            new = identity is None
            identity = secrets.token_hex(32) if new else identity
            if new:
                if len(self.all()) >= MOST:
                    raise Refused('other_not_kept')
                entries = [*self.data['programs'], {'id': identity, **fields, 'picture': CHOSEN if picture else OWN, 'added': int(time.time())}]
            else:
                def change(entry):
                    entry = {key: value for key, value in entry.items() if key not in ('arguments', 'folder')}
                    return {**entry, **fields, **({'picture': CHOSEN} if picture else {})}
                entries = self._changed(identity, change)
            if not any(read_entry(entry) and entry['id'] == identity for entry in entries):
                raise Refused('other_not_program')
            self._keep(self.picture_path(identity), picture)
            self._keep(self.icon_path(identity), icon)
            self._write(entries)
            return self.get(f'{SYSTEM}:{identity}')

    def favorite(self, keys, value):
        with self.lock:
            self._before_change()
            entries = self.data['programs']
            wanted = {key.partition(':')[2] for key in keys if isinstance(key, str)}
            entries = [{**entry, 'favorite': bool(value)} if isinstance(entry, dict) and entry.get('id') in wanted else entry for entry in entries]
            self._write(entries)

    def remove(self, key):
        """Out of the list, with the two pictures kept for it. The program itself is not touched."""
        with self.lock:
            self._before_change()
            program = self.get(key)
            if program is None:
                return
            self._write(self._changed(program.id, lambda entry: None))
            for path in (self.picture_path(program.id), self.icon_path(program.id)):
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass

    def picture(self, program) -> bytes | None:
        """The picture the player gave, or None: its icon stands for it."""
        return _bytes(self.picture_path(program.id)) if program.picture == CHOSEN else None

    def icon(self, program) -> bytes | None:
        return _bytes(self.icon_path(program.id))


def _bytes(path) -> bytes | None:
    try:
        return path.read_bytes() if path.stat().st_size <= 16 << 20 else None
    except OSError:
        return None
