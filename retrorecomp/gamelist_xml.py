"""EmulationStation's `gamelist.xml` (Batocera, ES-DE, RetroBat), read and written beside the converted games.

* Write (`write_games`): one `<game>` per executable of a machine folder, with the card's name, description, date,
  developer, publisher, genre and players, and in `<image>` the relative path of the game's cover (what Batocera's and
  RetroBat's EmulationStation show). The cover is copied to
  Artwork/<machine folder>/covers/<exe name>.png in the program's folder (paths.artwork_directory: beside the default Games,
  also when the player's games folder is elsewhere; `move_old_media` brings what older versions put in <games folder>/media).
  The program's datas/artwork-users/<machine folder>.json keeps the hash of each picture written and the games folders that
  use it (`_Users`): only those pictures are ever replaced or removed, one leaves with its last user, and another game of
  the same name is neither given it nor written over it. The older datas/gamelist-images.json of a machine folder is read
  (the move, and 1.20.0's pictures), never added to. An `<image>` is written only into an entry that has
  none; datas/gamelist-links.json keeps what was written, so that a player's or a scraper's is never taken for ours. With the
  games folder on another disk there is no relative path, and no `<image>`; nor is one written whose path would go through a
  folder named after the player's profile, so that their name never lands in a gamelist. A deleted or renamed game and a removed box art
  take our link and our picture with them: the gamelist is saved first, the picture deleted after.
  A file the player or a scraper already holds is merged, never replaced: entries that
  are not ours stay as they are, a field of ours that has text is never overwritten, unknown tags, attributes and comments are
  kept, and the file is written atomically. The content is English only (the card's English record only; a field with no English text is left empty).
* Read (`entry_for`): the fields of the entry that names a game, for the card's empty fields and the cover (a picture inside
  the folder, or in our Artwork). A folder's file is
  parsed once and remembered by size and date. A file with a DTD or an entity, a malformed one or a huge one is ignored with
  one log line; a path that leaves the folder is never followed.

Interface only: nothing here reaches a conversion or a stamp."""
from __future__ import annotations

import hashlib
import logging
import os
from pathlib import Path
import re
import stat
import tempfile
import threading
import time
import xml.etree.ElementTree as ET

from .game_logs import swallowed
from .paths import data_directory, artwork_directory, real_data_directory

NAME = 'gamelist.xml'
MEDIA = 'media'
COVERS = 'covers'
MAX_BYTES = 16 * 1024 * 1024
FIELDS = ('desc', 'releasedate', 'developer', 'publisher', 'genre', 'players')
_log = logging.getLogger('retrorecomp.gamelist')
_lock = threading.RLock()
_parsed: dict[str, tuple[tuple, dict]] = {}     # folder -> ((size, mtime_ns), {normalised path: fields})
_complained: set[tuple] = set()
_write_lock = threading.RLock()      # one writer at a time: the gamelist files and datas/gamelist-images.json
_PARSED_MAX = 128
_GONE_SECONDS = 120
_gone: dict[str, float] = {}         # a source ROM's folder that was not reachable (or had no gamelist), by when


def _refuse(*_):
    raise ValueError('DTD or entity refused')


# --- parsing --------------------------------------------------------------------------------------------------------------

def _parse(path: Path):
    """The tree of a gamelist file, comments and processing instructions kept; None when it is not safe or well formed."""
    stat = path.stat()
    if stat.st_size > MAX_BYTES:
        raise ValueError('file too large')
    data = path.read_bytes()
    # expat's own parser feeding a TreeBuilder (comments and processing instructions kept); a DTD or an entity declaration is
    # refused inside the parser, whatever the encoding of the file (UTF-16 included), and no external entity is ever fetched
    from xml.parsers import expat
    builder = ET.TreeBuilder(insert_comments=True, insert_pis=True)
    parser = expat.ParserCreate()
    parser.buffer_text = True
    parser.StartElementHandler = builder.start
    parser.EndElementHandler = builder.end
    parser.CharacterDataHandler = builder.data
    parser.CommentHandler = builder.comment
    parser.ProcessingInstructionHandler = builder.pi
    parser.StartDoctypeDeclHandler = _refuse
    parser.EntityDeclHandler = _refuse
    parser.ExternalEntityRefHandler = _refuse
    try:
        parser.Parse(data, True)
    except expat.ExpatError as error:
        raise ET.ParseError(str(error)) from None
    root = builder.close()
    if root.tag != 'gameList':
        raise ValueError('not a gameList')
    return root


def _complain(path: Path, stat_key, error) -> None:
    mark = (str(path), stat_key)
    if mark not in _complained:
        _complained.add(mark)
        _log.warning('gamelist.xml ignored (%s): %s', error, path)


def _relative(value: str) -> str | None:
    """A `<path>` as a relative path with its own case, or None when it leaves the folder."""
    text = (value or '').strip().replace('\\', '/')
    if not text or text.startswith('/') or re.match(r'^[A-Za-z]:', text):
        return None
    parts = [part for part in text.split('/') if part not in ('', '.')]
    if not parts or '..' in parts:
        return None
    return '/'.join(parts)


def _key(folder: Path, value: str) -> str | None:
    """A `<path>` as a comparable key (no case), or None when it leaves the folder."""
    relative = _relative(value)
    return relative.casefold() if relative is not None else None


def _text(game, tag) -> str:
    node = game.find(tag)
    return (node.text or '').strip() if node is not None else ''


def _entries(folder: Path):
    """{key: game element} of a parsed folder; the first entry of a path wins."""
    root = _parse(folder / NAME)
    found = {}
    for game in root.findall('game'):
        key = _key(folder, _text(game, 'path'))
        if key is not None and key not in found:
            found[key] = game
    return root, found


def _read_folder(folder: Path) -> dict:
    path = folder / NAME
    try:
        stat = path.stat()
    except OSError:
        return {}
    mark = (stat.st_size, stat.st_mtime_ns)
    with _lock:
        known = _parsed.get(str(folder))
        if known and known[0] == mark:
            return known[1]
        try:
            _, found = _entries(folder)
            table = {key: {tag: _text(game, tag) for tag in ('name', 'image', *FIELDS)} for key, game in found.items()}
        except (OSError, ValueError, ET.ParseError) as error:
            _complain(path, stat.st_mtime_ns, error)
            table = {}
        _parsed.pop(str(folder), None)
        _parsed[str(folder)] = (mark, table)
        while len(_parsed) > _PARSED_MAX:
            _parsed.pop(next(iter(_parsed)))
        return table


def entry_for(executable) -> dict:
    """What the folder's gamelist.xml says of this executable: name, desc, image (a file inside the folder, else ''),
    releasedate, developer, publisher, genre, players. Empty when there is none."""
    path = Path(executable)
    return _named(path.parent, path.name)


def _named(folder: Path, name: str) -> dict:
    key = _key(folder, name)
    entry = _read_folder(folder).get(key) if key else None
    if entry is None:
        return {}
    entry = dict(entry)
    entry['image'] = _inside(folder, entry.get('image', ''))
    return entry


def source_rom(game) -> Path | None:
    """The ROM file a game was converted from: the row's source, else the one its report names."""
    from .compiled_games import read_json
    named = [getattr(game, 'source', '')]
    try:
        report = read_json(game.report) if game.report else {}
        rom = report.get('rom') if isinstance(report.get('rom'), dict) else {}
        named += [report.get('source_rom'), rom.get('path')]
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    for value in named:
        if isinstance(value, str) and value.strip():
            return Path(value)
    return None


def rom_entry(game) -> dict:
    """The entry of a scraped gamelist.xml (Batocera, ES-DE, RetroBat) beside the game's SOURCE ROM, matched by the ROM's file
    name, no case; for a playlist (.m3u) its own name, else its first disc. Empty when the folder is not reachable."""
    import time
    rom = source_rom(game)
    if rom is None:
        return {}
    place = str(rom.parent)
    if time.monotonic() - _gone.get(place, -1e9) < _GONE_SECONDS:
        return {}
    try:
        present = (rom.parent / NAME).is_file()
    except OSError:
        present = False
    if not present:
        _gone[place] = time.monotonic()      # a NAS that is off is asked once, not for every game
        return {}
    _gone.pop(place, None)
    entry = _named(rom.parent, rom.name)
    if not entry and rom.suffix.lower() == '.m3u':
        try:
            lines = rom.read_text(encoding='utf-8', errors='replace').splitlines()
            first = next((line.strip() for line in lines if line.strip() and not line.startswith('#')), '')
        except OSError:
            first = ''
        if first:
            entry = _named(rom.parent, first)
    return entry


def _inside(folder: Path, value: str) -> str:
    """The image path as a real file inside the folder, or inside our Artwork folder (the link we write), else ''."""
    relative = _relative(value)      # its own case: a Linux folder is case-sensitive
    text = (value or '').strip().replace('\\', '/')
    try:
        if relative is not None:
            target, bound = (folder / relative).resolve(), folder
        elif text.startswith(('./../', '../')):      # leaves the folder: our Artwork only
            target, bound = Path(os.path.normpath(folder / text)).resolve(), artwork_directory()
        else:
            return ''
        if target.is_file() and target.is_relative_to(bound.resolve()):
            return str(target)
    except (OSError, ValueError):
        pass
    return ''


def fill_metadata(record: dict, executable, game=None) -> dict:
    """The card's record with its empty fields filled from the gamelist (title, release, developer, publisher, genre,
    players, description). A field the card has is kept."""
    entry = entry_for(executable) if executable else {}
    for field, value in (rom_entry(game) if game is not None else {}).items():
        if field != 'image' and not entry.get(field):
            entry[field] = value
    if not entry:
        return record
    wanted = {'title': entry.get('name', ''), 'description': entry.get('desc', ''), 'developer': entry.get('developer', ''),
              'publisher': entry.get('publisher', ''), 'genre': entry.get('genre', ''), 'players': entry.get('players', ''),
              'release': _release_text(entry.get('releasedate', ''))}
    merged = dict(record)
    for field, value in wanted.items():
        if value and not str(merged.get(field) or '').strip():
            merged[field] = value[:6000 if field == 'description' else 600]
    return merged


def cover_bytes(executable) -> bytes | None:
    """The picture the gamelist beside this executable names, as a valid image's bytes; None when none."""
    image = entry_for(executable).get('image', '') if executable else ''
    if not image:
        return None
    try:
        from .artwork import _read_image
        return _read_image(Path(image))
    except Exception as error:
        swallowed('gamelist image', error, ValueError)
        return None


def _release_text(value: str) -> str:
    match = re.match(r'^(\d{4})(\d\d)(\d\d)', value or '')
    if not match:
        return ''
    year, month, day = match.groups()
    return year if (month, day) in (('00', '00'), ('01', '01')) else f'{year}-{month}-{day}'


def _release_xml(value: str) -> str:
    match = re.match(r'^\s*(\d{4})(?:-(\d\d)(?:-(\d\d))?)?\s*$', value or '')
    if not match:
        return ''
    year, month, day = match.groups()
    return f'{year}{month or "01"}{day or "01"}T000000'


# --- writing --------------------------------------------------------------------------------------------------------------

def _record(cards, game) -> dict:
    """The card's English record; a field with no English text stays empty (the gamelist is English only)."""
    data = cards.load(game).get('languages', {})
    if not isinstance(data, dict):
        return {}
    record = data.get('en')
    return record if isinstance(record, dict) else {}


def _wanted(game, cards, shown_name: str) -> dict:
    record = _record(cards, game)
    return {'name': shown_name or game.title, 'desc': record.get('description', ''),
            'releasedate': _release_xml(record.get('release', '')), 'developer': record.get('developer', ''),
            'publisher': record.get('publisher', ''), 'genre': record.get('genre', ''), 'players': record.get('players', '')}


def _blank(node) -> bool:
    return node is None or not (node.text or '').strip()


def _set(game, tag, value, indent) -> bool:
    """Fill `tag` of a game element only when it is missing or empty. True when it changed."""
    value = str(value or '').strip()
    if not value:
        return False
    node = game.find(tag)
    if node is not None:
        if not _blank(node):
            return False
        node.text = value
        return True
    node = ET.SubElement(game, tag)
    node.text = value
    children = list(game)
    if len(children) > 1:
        previous = children[-2]
        node.tail = previous.tail
        previous.tail = indent
    else:
        node.tail = indent[:-1] if len(indent) > 1 else '\n'
        game.text = indent
    return True


def _indent_of(game) -> str:
    text = game.text or ''
    return text if text.strip() == '' and text.startswith('\n') else '\n\t\t'


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _atomic(path: Path, data: bytes) -> None:
    handle, name = tempfile.mkstemp(prefix=path.name + '.', suffix='.tmp', dir=str(path.parent))
    try:
        with os.fdopen(handle, 'wb') as stream:
            stream.write(data)
        os.replace(name, path)
    except BaseException:
        try:
            os.unlink(name)
        except OSError:
            pass
        raise


atomic_write = _atomic        # the one atomic writer of the interface files (folder_icons.py writes through it too)


# a machine folder's, as 1.20.0 wrote it, read and only ever shortened since: {picture file name: sha256 of what we wrote}
_COVERS_RECORD = 'gamelist-images.json'
_LINKS_RECORD = 'gamelist-links.json'        # a machine folder's: {executable file name: the <image> we wrote in its entry}
_USERS = 'artwork-users'                     # the program's, in datas: who uses each picture of Artwork (_Users)
_fold = str.casefold if os.name == 'nt' else str        # two spellings of one file there
_refused: set = set()                        # the Artwork folders a failed write was already logged for


def _read(path: Path) -> tuple[dict, bool]:
    """(the record, whether it may be written): a missing or damaged file is empty; one that is there and cannot be read for
    now is empty too, and is left as it is."""
    import json
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {}, True
    except OSError:
        return {}, False
    except (ValueError, RecursionError):
        return {}, True
    return (data if isinstance(data, dict) else {}), True


def _keep(path: Path, table: dict) -> bool:
    """Write a record, only when it differs from what the file holds. False when the file does not hold it."""
    import json
    data = json.dumps(table, sort_keys=True).encode('utf-8')
    try:
        try:
            if path.read_bytes() == data:
                return True
        except FileNotFoundError:
            if not table:
                return True
        path.parent.mkdir(parents=True, exist_ok=True)
        _atomic(path, data)
        return True
    except OSError:
        return False


def _datas(folder: Path, record: str) -> Path:
    return folder / 'datas' / record


def _plain(name: str) -> bool:
    return Path(name).name == name


def _names(folder: Path, record: str) -> tuple[dict, bool]:
    """A machine folder's {file name: text} record and whether it may be written."""
    table, writable = _read(_datas(folder, record))
    return {name: text for name, text in table.items() if _plain(name) and isinstance(text, str)}, writable


def _our_covers(folder: Path) -> dict:
    """The pictures 1.20.0 wrote for this folder (the move out of Games/media, and knowing them as ours since)."""
    return _names(folder, _COVERS_RECORD)[0]


def _found(table: dict, name: str) -> str:
    """The key of `table` naming the same file as `name` (a Windows file renamed in its case only), else `name`."""
    if name in table:
        return name
    folded = _fold(name)
    return next((key for key in table if _fold(key) == folded), name)


def _game_there(folder: Path, stem: str) -> bool:
    """A game of this picture's name is in the folder (a Windows .exe, or a Linux game with no suffix)."""
    return any((folder / name).is_file() for name in (stem, stem + '.exe'))


def _files(folder: Path) -> set | None:
    """The names of the files of a folder (folded as the system compares them), in one listing; none when it is not there,
    None when it cannot be listed."""
    try:
        with os.scandir(folder) as entries:
            return {_fold(entry.name) for entry in entries if entry.is_file()}
    except (FileNotFoundError, NotADirectoryError):
        return set()
    except OSError:
        return None


def _shaped(table: dict) -> bool:
    """The users record has the shape of its schema: nothing in it is trusted otherwise."""
    folders, pictures = table.get('folders'), table.get('pictures')
    if not isinstance(folders, list) or not all(isinstance(place, str) for place in folders) or not isinstance(pictures, dict):
        return False
    known = {str(index) for index in range(len(folders))}
    return all(_plain(name) and isinstance(entry, list) and len(entry) == 2 and isinstance(entry[0], str)
               and isinstance(entry[1], dict) and all(index in known and isinstance(game, str) for index, game in entry[1].items())
               for name, entry in pictures.items())


class _Users:
    """Who uses each picture of one machine folder in Artwork (datas/artwork-users/<folder>.json): {schema: 1,
    folders: [games folder], pictures: {picture: [sha, {index of a folder: game}]}}; a game '' is one moved out of
    Games/media and not written since. Several games folders can hold games of one file name: a picture leaves with its last
    user, and is written over only for the same game. A damaged record is an empty one. One of a later version, or held by
    another program, is left as it is and no picture is touched (`writable`)."""
    SCHEMA = 1

    def __init__(self, folder: Path):
        self.path = data_directory() / _USERS / f'{folder.name}.json'
        table, self.writable = _read(self.path)
        version = table.get('schema')
        if type(version) is int and version > self.SCHEMA:
            self.writable = False
        if version != self.SCHEMA or not _shaped(table):
            table = {}
        self.folders = table.get('folders', [])
        self.pictures = table.get('pictures', {})

    def _index(self, folder: Path) -> str:
        place = _fold(str(folder))
        return str(self.folders.index(place)) if place in self.folders else ''

    def _by(self, picture: Path) -> dict:
        return self.pictures.get(_fold(picture.name), ('', {}))[1]

    def sha(self, picture: Path) -> str:
        return self.pictures.get(_fold(picture.name), ('', {}))[0]

    def has(self, picture: Path, folder: Path) -> bool:
        return self._index(folder) in self._by(picture)

    def of(self, folder: Path) -> list:
        """The pictures this folder's games use."""
        index = self._index(folder)
        return [name for name, (_, by) in self.pictures.items() if index in by]

    def others(self, picture: Path, folder: Path) -> list:
        """The games of other folders that use this picture. One whose folder is there and whose game is gone no longer
        counts; a folder that is away (disk unplugged) still does."""
        mine = self._index(folder)
        return [game for index, game in self._by(picture).items()
                if index != mine
                and not ((place := Path(self.folders[int(index)])).is_dir() and not _game_there(place, picture.stem))]

    def claim(self, picture: Path, folder: Path, game: str, sha: str) -> None:
        if not self._index(folder):
            self.folders.append(_fold(str(folder)))
        entry = self.pictures.setdefault(_fold(picture.name), ['', {}])
        entry[0] = sha
        entry[1][self._index(folder)] = game

    def drop(self, picture: Path, folder: Path) -> None:
        self._by(picture).pop(self._index(folder), None)
        if not self._by(picture):
            self.forget(picture)

    def forget(self, picture: Path) -> None:
        self.pictures.pop(_fold(picture.name), None)

    def save(self) -> bool:
        """False when the record does not hold what is here."""
        if not self.writable:
            return False
        if not self.pictures and not self.path.exists():
            return True
        return _keep(self.path, {'schema': self.SCHEMA, 'folders': self.folders, 'pictures': self.pictures})


def _refusal(picture: Path, error: OSError) -> None:
    """A picture that cannot be read or written never stops the gamelist; logged once a folder."""
    if picture.parent not in _refused:
        _refused.add(picture.parent)
        _log.warning('cover for front-ends left as it is (%s): %s', error, picture)


def _copy_cover(folder: Path, executable: str, game: str, source: Path, ours: dict, users: _Users) -> bool | None:
    """Put the card's cover (`source`) at Artwork/<machine folder>/covers/<game>.png (paths.artwork_directory). A picture of
    the player's there is left as it is. True: the picture there is this game's to name in `<image>` (ours, or the
    player's). False: there is none, or it is another game's. None: it cannot be read, the entry stays as it is."""
    picture = _cover_path(folder, executable)
    if not users.writable:
        return None
    try:
        data = source.read_bytes() if source.is_file() else None
        held = _sha(picture.read_bytes()) if picture.is_file() else None
    except OSError as error:
        _refusal(picture, error)
        return None
    key = _found(ours, picture.name)
    fresh = None if data is None else _sha(data)
    if held is not None and held != fresh and held not in (ours.get(key), users.sha(picture)):
        return True                     # the player's own
    others = users.others(picture, folder)
    if data is None:
        if held is None or not (held == ours.get(key) or users.has(picture, folder) or game in others):
            return False
        fresh = held
    elif fresh != held:
        if any(other != game for other in others):      # another game of this name has the picture
            users.drop(picture, folder)
            ours.pop(key, None)
            return False
        try:
            picture.parent.mkdir(parents=True, exist_ok=True)
            _atomic(picture, data)
        except OSError as error:
            _refusal(picture, error)
            return held is not None     # the picture written earlier still stands
    users.claim(picture, folder, game, fresh)
    return True


def _release(folder: Path, executable: str, ours: dict, users: _Users) -> None:
    """The game left, or its box art did: its picture leaves Artwork, unless another game uses it or it is not the one we
    wrote. Called once the gamelist no longer names it."""
    picture = _cover_path(folder, executable)
    key = _found(ours, picture.name)
    if not users.writable or (key not in ours and not users.has(picture, folder)):
        return
    try:
        if (not users.others(picture, folder) and picture.is_file()
                and _sha(picture.read_bytes()) in (ours.get(key), users.sha(picture))):
            picture.unlink()
            users.forget(picture)
            _drop_empty(picture.parent, picture.parent.parent, picture.parent.parent.parent)
        else:
            users.drop(picture, folder)
        ours.pop(key, None)
    except OSError as error:
        _log.info('cover not removed (%s): %s', error, picture)


def _cover_path(folder: Path, executable: str) -> Path:
    # only « .exe » comes off: a Linux game has no suffix, and « Super Mario Bros. 3 » keeps its number
    stem = executable[:-4] if executable.lower().endswith('.exe') else executable
    return artwork_directory() / folder.name / COVERS / f'{stem}.png'


def _profile_name() -> str:
    """The name of the player's profile folder (their own under Users, or under /home), '' when there is none."""
    try:
        return Path.home().name.casefold()
    except RuntimeError:
        return ''


def _link_to(folder: Path, picture: Path) -> str | None:
    """The picture as the relative path an `<image>` holds, « ./ » first (Batocera's and RetroBat's EmulationStation resolve
    only that form against the system's folder); None on another disk, where there is none, and when the path would go
    through a folder named after the player (a program in their profile, games outside it): a gamelist travels."""
    try:
        relative = os.path.relpath(picture, folder)
    except ValueError:
        return None
    if _profile_name() in [part.casefold() for part in Path(relative).parts[:-1]]:
        return None
    return './' + relative.replace(os.sep, '/')


def _drop_node(game, node) -> None:
    children = list(game)
    place = children.index(node)
    if place and place == len(children) - 1:
        children[place - 1].tail = node.tail
    game.remove(node)


def _link(folder: Path, game, name: str, picture: Path, links: dict, indent: str, added: list) -> bool:
    """Name our cover in the game's `<image>` when it has none, or has the one we wrote. True when the entry changed."""
    node = game.find('image')
    current = '' if node is None else (node.text or '').strip()
    key = _found(links, name) if current else name
    if current and current != links.get(key):
        links.pop(key, None)       # the player's or a scraper's
        return False
    wanted = _link_to(folder, picture)
    links.pop(key, None)
    if wanted is None:
        if current:
            _drop_node(game, node)
        return bool(current)
    links[name] = wanted
    if current == wanted:
        return False
    added.append((game, None if node is None else node.text))       # to undo, if it cannot be recorded
    if not current:
        return _set(game, 'image', wanted, indent)
    node.text = wanted
    return True


def _unlink(game, name: str, links: dict) -> bool:
    """Our `<image>` leaves the entry; one the player put or changed stays. True when the entry changed."""
    written = links.pop(_found(links, name), None)
    if game is None or written is None:
        return False
    node = game.find('image')
    if node is None or (node.text or '').strip() != written:
        return False
    _drop_node(game, node)
    return True


def _save_linked(folder: Path, root, old: bytes, changed: bool, before: dict, links: dict, recordable: bool,
                 added: list = ()) -> bool:
    """Save the gamelist with the record of our links right at every step: a link written is known as ours even if we stop
    here, and one that could not be removed (file held, a form we do not keep) stays known, to be tried again. When the
    record cannot be saved, the file is written without the new links (`added`). False only when the file should have
    changed and could not: nothing it may still name is then deleted."""
    record = _datas(folder, _LINKS_RECORD)
    if not changed:
        if recordable:
            _keep(record, links)
        return True
    if not (recordable and _keep(record, before | links)):
        for game, text in added:
            node = game.find('image')
            if text is None:
                _drop_node(game, node)
            else:
                node.text = text
        return _save(folder, root, old)
    saved = False
    try:
        saved = _save(folder, root, old)
    finally:
        _keep(record, links if saved else before)
    return saved


def take_back(executables) -> None:
    """For games just deleted, or whose box art was just removed: our `<image>` leaves the entry, then our picture leaves
    Artwork. Never adds or fills anything. A record that cannot be read for now: everything waits for the next write."""
    folders = {}
    for executable in map(Path, executables):
        folders.setdefault(executable.parent, []).append(executable.name)
    for folder, names in folders.items():
        with _write_lock:
            (links, recordable), ours = _names(folder, _LINKS_RECORD), _our_covers(folder)
            if not recordable:
                continue
            links_before, ours_before = dict(links), dict(ours)
            root, found, old, changed = None, {}, b'', False
            try:
                if (folder / NAME).is_file():
                    old = (folder / NAME).read_bytes()
                    root, found = _entries(folder)
            except (OSError, ValueError, ET.ParseError) as error:
                swallowed('gamelist take back', error, ValueError)
                continue        # our links may still be in that file: pictures and records stay for the next write
            for name in names:
                changed |= _unlink(found.get(name.casefold()), name, links)
            try:
                if not _save_linked(folder, root, old, changed, links_before, links, True):
                    continue
            except OSError as error:
                _log.warning('gamelist.xml not written in %s: %s', folder, error)
                continue
            users = _Users(folder)
            for name in names:
                _release(folder, name, ours, users)
            if ours != ours_before:
                _keep(_datas(folder, _COVERS_RECORD), ours)
            users.save()


def _drop_empty(*places: Path) -> None:
    """Remove these folders, deepest first, while they are empty (rmdir refuses the others)."""
    for place in places:
        try:
            place.rmdir()
        except FileNotFoundError:
            continue
        except OSError:
            break


_PICTURES = ('.png', '.jpg', '.jpeg', '.webp', '.bmp', '.gif')


def _old_covers(folder: Path) -> Path:
    return folder.parent / MEDIA / folder.name / COVERS


def _counted(number: int, one: str, many: str) -> str:
    return f'{number:,} {one if number == 1 else many}'


class _Told:
    """What the move of the covers says in the log (English), for the first start of 1.21: a line when there is something to
    move (`total`: the pictures 1.20.0 recorded that are still at their old place), one at the end with what was done, and what
    a disk refused. Nothing when there is nothing to move."""

    def __init__(self, say=None, total=0):
        self.say, self.total = say or (lambda line: None), total
        self.begun, self.started = time.monotonic(), False
        self.moved = self.taken = self.failed = self.yours = 0
        self.error, self.places = '', set()

    def moving(self) -> None:
        if not self.started:
            self.started = True
            self.say('Moving the covers for front-ends to the Artwork folder: '
                     f'{_counted(self.total, "picture", "pictures")}…')

    def refused(self, number: int, error) -> None:
        self.failed += number
        self.error = self.error or f'{type(error).__name__}: {error}'

    def away(self, place: Path, error: OSError) -> None:
        self.say(f'Covers not moved from {place}: it does not answer ({type(error).__name__}: {error}). '
                 'Tried again at the next start.')

    def stay(self, old: Path, ours: int) -> None:
        """The pictures still in `old` that are the player's (`ours`: those of them we know are not)."""
        try:
            with os.scandir(old) as entries:
                left = sum(entry.is_file() and entry.name.lower().endswith(_PICTURES) for entry in entries) - ours
        except OSError:
            return
        if left > 0:
            self.yours += left
            self.places.add(old.parent.parent)

    def done(self) -> None:
        if self.started:
            spent = time.monotonic() - self.begun
            parts = [f'{self.moved:,} moved']
            if self.yours:
                where = next(iter(self.places)) if len(self.places) == 1 else 'their media folders'
                parts.append(f'{self.yours:,} of yours {"stays" if self.yours == 1 else "stay"} in {where}')
            if self.taken:
                parts.append(f'{self.taken:,} {"stays" if self.taken == 1 else "stay"} there: another games folder has a '
                             'picture of that name')
            self.say(f'Covers: done in {"under 1" if spent < 1 else f"{spent:,.0f}"} s, {", ".join(parts)}.')
        if self.failed:
            self.say(f'Covers: {_counted(self.failed, "picture", "pictures")} could not be moved, tried again at the next start '
                     f'({self.error}).')


def _move_covers(folder: Path, told: _Told | None = None) -> None:
    """The covers 1.20.0 and before put at <games folder>/media/<machine folder>/covers go to the new place. Ours only: the
    names of the folder's record whose picture still has the hash written there. On the same disk the file is renamed (nothing
    is written); else its copy is whole before the old file goes. A name another picture holds is left where it is, and
    whatever could not move is tried again the next time. Nothing moves when the data folder is redirected: the games folder may
    then be the player's and the new place a scratch one. `told` counts what the window's start says."""
    from .compiled_games import linked
    told = told or _Told()
    tree = folder.parent / MEDIA
    old = _old_covers(folder)
    new = artwork_directory() / folder.name / COVERS
    try:
        os.stat(tree)                   # raises on a disk that does not answer; is_dir() would only say « no »
        # a linked folder is the player's arrangement; a new place that is linked to the old one has the pictures already
        if not tree.is_dir() or any(linked(part) for part in (tree, old.parent, old) if os.path.lexists(part)) or (new.is_dir() and old.is_dir() and old.samefile(new)):
            return
    except (FileNotFoundError, NotADirectoryError):
        return
    except OSError as error:
        told.away(tree, error)
        return
    if data_directory() != real_data_directory():
        return
    ours, taken, failed = _our_covers(folder), 0, 0
    if ours:
        users, moving = _Users(folder), []
        for name, written in ours.items() if users.writable else ():
            source, target = old / name, new / name
            try:
                if not source.is_file() or _sha(source.read_bytes()) != written:
                    continue        # gone, or the player changed it: theirs now
                if target.exists() and _sha(target.read_bytes()) != written:
                    taken += 1      # the same machine and file name in another games folder got there first
                    continue
            except OSError as error:
                failed += 1
                told.refused(1, error)
                _log.info('cover not moved, tried again later (%s): %s', error, source)
                continue
            moving.append((source, target, written))
            told.moving()
            if not users.has(target, folder):       # its game is not known until this folder is written
                users.claim(target, folder, '', written)
        if moving and not users.save():             # first: a picture moved is never taken for the player's
            failed += len(moving)
            told.refused(len(moving), OSError('their record cannot be written'))
            moving = []
        for source, target, written in moving:
            try:
                if not target.exists():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    try:
                        os.replace(source, target)
                        told.moved += 1
                        continue
                    except OSError:         # another disk, or a file held: a copy, then the old file goes
                        data = source.read_bytes()
                        if _sha(data) != written:
                            continue
                        _atomic(target, data)
                source.unlink()
                told.moved += 1
            except OSError as error:
                failed += 1
                told.refused(1, error)
                _log.info('cover not moved, tried again later (%s): %s', error, source)
    told.taken += taken
    told.stay(old, taken + failed)
    if ours:
        _drop_empty(old, old.parent, tree)
        if failed:
            _drop_empty(new, new.parent, new.parent.parent)      # a kind's folder is there only when it holds something


def _to_move(folder: Path) -> int:
    """How many of the pictures 1.20.0 recorded for this folder are still at their old place (one listing, nothing read)."""
    ours = _our_covers(folder)
    if not ours:
        return 0
    present = _files(_old_covers(folder)) or set()
    return sum(_fold(name) in present for name in ours)


def move_old_media(roots, folders=(), say=None) -> None:
    """Once per start (the window): move the covers of the machine folders of these games folders, and of these other folders.
    `say` gets the lines of the log (_Told)."""
    places, silent = dict.fromkeys(map(Path, folders)), []
    for root in map(Path, roots):
        try:
            if stat.S_ISDIR(os.stat(root / MEDIA).st_mode):
                places.update(dict.fromkeys(path for path in root.iterdir() if path.is_dir()))
        except (FileNotFoundError, NotADirectoryError):
            pass
        except OSError as error:
            silent.append((root / MEDIA, error))
    told = _Told(say, sum(_to_move(folder) for folder in places))
    for place, error in silent:
        told.away(place, error)
    for folder in places:
        if any(folder.parent / MEDIA == place for place, _ in silent):
            continue                                    # said already
        with _write_lock:
            _move_covers(folder, told)
    told.done()


def write_folder(folder, games, cards, *, names=None) -> bool:
    with _write_lock:
        return _write_folder(folder, games, cards, names or {})


def _write_folder(folder, games, cards, names) -> bool:
    """Write or merge `folder`/gamelist.xml for these games (the executables in that folder). True when the file changed.
    A file that cannot be read safely is left untouched."""
    folder = Path(folder)
    present = _files(folder)
    if present is None:
        return False
    games = [game for game in games
             if Path(game.executable).parent == folder and _fold(Path(game.executable).name) in present]
    if not games:
        return False
    path = folder / NAME
    try:
        if path.is_file():
            old = path.read_bytes()
            root, found = _entries(folder)
        else:
            old, root, found = b'', ET.Element('gameList'), {}
            root.text = '\n\t'
    except (OSError, ValueError, ET.ParseError) as error:
        try:
            _complain(path, path.stat().st_mtime_ns, error)
        except OSError:
            pass
        return False
    changed = False
    _move_covers(folder)              # before the record changes: it says which old pictures are ours
    ours, (links, recordable) = _our_covers(folder), _names(folder, _LINKS_RECORD)
    ours_before, links_before, users, added = dict(ours), dict(links), _Users(folder), []
    # deleted or renamed since: the games we linked, then those we gave a picture (another disk: no link; 1.20.0's)
    gone = [name for name in links if _fold(name) not in present]
    gone += [picture[:-4] for picture in {*ours, *users.of(folder)}
             if not {_fold(picture[:-4]), _fold(picture[:-4] + '.exe')} & present]
    for name in gone:
        changed |= _unlink(found.get(name.casefold()), name, links)
    from .game_names import disc_tags
    discs = disc_tags(games)            # an exe of one disc alone beside the game of all its discs: « (Disc 2 of 3) »
    for game in sorted(games, key=lambda g: Path(g.executable).name.lower()):
        exe = Path(game.executable)
        try:        # a scraped gamelist beside the source ROM is taken into the card now (and its cover, once)
            cards.from_rom_gamelist(game)
        except Exception as error:
            _log.warning('card not completed from a gamelist.xml (%s): %s', error, exe)
        shown = names.get(f'{game.system}/{game.identity}', '')
        want = _wanted(game, cards, (shown or game.title) + discs[game.key] if game.key in discs else shown)
        element = found.get(exe.name.casefold())
        if element is None:
            element = ET.Element('game')
            children = list(root)
            if children:
                children[-1].tail = '\n\t' if not (children[-1].tail or '').strip() else children[-1].tail
            element.tail = '\n'
            element.text = '\n\t\t'
            root.append(element)
            changed = True
            _set(element, 'path', f'./{exe.name}', '\n\t\t')
            found[exe.name.casefold()] = element
        indent = _indent_of(element)
        changed |= _set(element, 'name', want['name'], indent)
        if cards.removed(game):
            changed |= _unlink(element, exe.name, links)
            gone.append(exe.name)
        else:
            named = _copy_cover(folder, exe.name, f'{game.system}/{game.identity[:16]}', cards.folder(game) / 'cover.png', ours, users)
            if named:
                changed |= _link(folder, element, exe.name, _cover_path(folder, exe.name), links, indent, added)
            elif named is False:
                changed |= _unlink(element, exe.name, links)
        for tag in FIELDS:
            changed |= _set(element, tag, want[tag], indent)
    if links:                           # a link of ours whose picture is gone leads nowhere
        pictures = _files(artwork_directory() / folder.name / COVERS)
        for name in list(links):
            if pictures is not None and _fold(_cover_path(folder, name).name) not in pictures:
                changed |= _unlink(found.get(name.casefold()), name, links)
    users.save()                        # before the gamelist: what it names is recorded
    if not _save_linked(folder, root, old, changed, links_before, links, recordable, added):
        return False
    if recordable:                      # else the file may name a picture we cannot tell is ours
        for name in gone:
            _release(folder, name, ours, users)
    if ours != ours_before:
        _keep(_datas(folder, _COVERS_RECORD), ours)
    users.save()
    return changed


def _save(folder: Path, root, old: bytes) -> bool:
    """Write the tree over the gamelist read as `old` (b'' for a new one); False when that file's form cannot be kept."""
    path = folder / NAME
    body = ET.tostring(root, encoding='unicode')
    prefix, suffix = '<?xml version="1.0" encoding="UTF-8"?>\n', '\n'
    crlf = False
    if old:
        # what stands before and after the root element, and the file's line endings, are kept
        if old[:2] in (b'\xff\xfe', b'\xfe\xff') or b'\x00' in old[:4]:
            return False
        try:
            text = old.decode('utf-8')
        except UnicodeError:
            return False
        declared = re.match(r'\s*<\?xml[^>]*encoding\s*=\s*["\']([^"\']+)', text[:300])
        if declared and declared.group(1).lower().replace('_', '-') not in ('utf-8', 'utf8'):
            return False
        crlf = '\r\n' in text
        start, end = text.find('<gameList'), text.rfind('</gameList>')
        if start >= 0 and end >= 0:
            prefix, suffix = text[:start], text[end + len('</gameList>'):]
    new = prefix + body + suffix
    if crlf:
        new = new.replace('\r\n', '\n').replace('\n', '\r\n')
    for leftover in folder.glob(NAME + '.*.tmp'):       # a write that was cut short earlier
        try:
            leftover.unlink()
        except OSError:
            pass
    _atomic(path, new.encode('utf-8'))
    return True


def write_games(games, cards=None, *, names=None) -> list:
    """Write the gamelist of each folder these games sit in; returns the folders whose file changed. Cheap: a folder whose
    merged content is unchanged is not rewritten. `names` is game_names.names() (the player's given names by `system/identity`)."""
    from .game_details import Cards
    cards = cards or Cards()
    folders = {}
    for game in games:
        folders.setdefault(Path(game.executable).parent, []).append(game)
    changed = []
    for folder, group in folders.items():
        try:
            if write_folder(folder, group, cards, names=names):
                changed.append(str(folder))
        except OSError as error:
            _log.warning('gamelist.xml not written in %s: %s', folder, error)
    return changed
