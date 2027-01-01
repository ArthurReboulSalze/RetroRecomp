"""EmulationStation's `gamelist.xml` (Batocera, ES-DE, RetroBat), read and written beside the converted games.

* Write (`write_games`): one `<game>` per executable of a machine folder, with the card's name, description, date,
  developer, publisher, genre and players, and in `<image>` the relative path of the game's cover (what Batocera's and
  RetroBat's EmulationStation show). The cover is copied to
  Artwork/<machine folder>/covers/<exe name>.png in the program's folder (paths.artwork_directory: beside the default Games,
  also when the player's games folder is elsewhere; `move_old_media` brings what older versions put in <games folder>/media). The machine folder's
  datas/gamelist-images.json keeps the hash of each picture written: only those are ever replaced or moved, and of two games
  folders with the same machine and file name the first picture stays. An `<image>` is written only into an entry that has
  none; datas/gamelist-links.json keeps what was written, so that a player's or a scraper's is never taken for ours. With the
  games folder on another disk there is no relative path, and no `<image>`; nor is one written whose path would go through a
  folder named after the player's profile, so that their name never lands in a gamelist. A deleted or renamed game and a removed box art
  take our link and our picture with them.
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
import tempfile
import threading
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


_COVERS_RECORD = 'gamelist-images.json'      # {picture file name: sha256 of the picture we wrote}
_LINKS_RECORD = 'gamelist-links.json'        # {executable file name: the <image> we wrote in its entry}


def _kept(folder: Path, record: str) -> dict:
    import json
    try:
        data = json.loads((folder / 'datas' / record).read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _keep(folder: Path, record: str, table: dict) -> None:
    import json
    try:
        (folder / 'datas').mkdir(parents=True, exist_ok=True)
        _atomic(folder / 'datas' / record, json.dumps(table, sort_keys=True).encode('utf-8'))
    except OSError:
        pass


def _our_covers(folder: Path) -> dict:
    """So that a picture of the player's with the same name is never replaced."""
    return _kept(folder, _COVERS_RECORD)


def _copy_cover(folder: Path, stem: str, source: Path, ours: dict) -> str:
    """Put the card's cover at Artwork/<machine folder>/covers/<stem>.png (paths.artwork_directory; found from the game's file
    name, the gamelist names no image) when it is missing, or when it is the picture we wrote earlier and the
    card's changed. A picture of the player's there is left as it is."""
    try:
        data = source.read_bytes()
    except OSError:
        return ''
    target = _cover_path(folder, stem)
    name = target.name
    fresh = _sha(data)
    if target.is_file():
        try:
            held = _sha(target.read_bytes())
        except OSError:
            return ''
        if held == fresh:
            ours[name] = fresh
        elif ours.get(name) == held:
            _atomic(target, data)
            ours[name] = fresh
        # else: the player's own picture, left as it is
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        _atomic(target, data)
        ours[name] = fresh
    return str(target)


def _cover_path(folder: Path, stem: str) -> Path:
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


def _link(folder: Path, game, name: str, picture: Path, links: dict, indent: str) -> bool:
    """Name our cover in the game's `<image>` when it has none, or has the one we wrote. True when the entry changed."""
    node = game.find('image')
    current = '' if node is None else (node.text or '').strip()
    if current and current != links.get(name):
        links.pop(name, None)       # the player's or a scraper's
        return False
    wanted = _link_to(folder, picture)
    if wanted is None:
        links.pop(name, None)
        if current:
            _drop_node(game, node)
        return bool(current)
    links[name] = wanted
    if not current:
        return _set(game, 'image', wanted, indent)
    node.text = wanted
    return current != wanted


def _take_back(folder: Path, game, name: str, links: dict, ours: dict) -> bool:
    """The game left, or its box art did: our `<image>` leaves its entry and our picture leaves Artwork. What the player put
    or changed stays. True when the entry changed."""
    written, changed = links.pop(name, None), False
    if game is not None and written is not None:
        node = game.find('image')
        if node is not None and (node.text or '').strip() == written:
            _drop_node(game, node)
            changed = True
    picture = _cover_path(folder, Path(name).stem)
    try:
        if picture.is_file() and ours.get(picture.name) == _sha(picture.read_bytes()):
            picture.unlink()
            del ours[picture.name]
            _drop_empty(picture.parent, picture.parent.parent, picture.parent.parent.parent)
    except OSError as error:
        _log.info('cover not removed (%s): %s', error, picture)
    return changed


def _save_linked(folder: Path, root, old: bytes, changed: bool, before: dict, links: dict) -> bool:
    """Save the gamelist with the record of our links right at every step: a link written is known as ours even if we stop
    here, and one that could not be removed (file held, a form we do not keep) stays known, to be tried again."""
    if not changed:
        if links != before:
            _keep(folder, _LINKS_RECORD, links)
        return False
    _keep(folder, _LINKS_RECORD, before | links)
    saved = False
    try:
        saved = _save(folder, root, old)
    finally:
        _keep(folder, _LINKS_RECORD, links if saved else before)
    return saved


def take_back(executables) -> None:
    """For games just deleted, or whose box art was just removed: see `_take_back`. Never adds or fills anything."""
    folders = {}
    for executable in map(Path, executables):
        folders.setdefault(executable.parent, []).append(executable.name)
    for folder, names in folders.items():
        with _write_lock:
            links, ours = _kept(folder, _LINKS_RECORD), _our_covers(folder)
            links_before, ours_before = dict(links), dict(ours)
            root, found, old, changed, readable = None, {}, b'', False, True
            try:
                if (folder / NAME).is_file():
                    old = (folder / NAME).read_bytes()
                    root, found = _entries(folder)
            except (OSError, ValueError, ET.ParseError) as error:
                readable = False
                swallowed('gamelist take back', error, ValueError)
            for name in names:
                changed |= _take_back(folder, found.get(name.casefold()), name, links, ours)
            if ours != ours_before:
                _keep(folder, _COVERS_RECORD, ours)
            if readable:        # else our links are still in that file: the record stays for the next write
                try:
                    _save_linked(folder, root, old, changed, links_before, links)
                except OSError as error:
                    _log.warning('gamelist.xml not written in %s: %s', folder, error)


def _linked(path: Path) -> bool:
    return path.is_symlink() or path.is_junction()


def _drop_empty(*places: Path) -> None:
    """Remove these folders, deepest first, while they are empty (rmdir refuses the others)."""
    for place in places:
        try:
            place.rmdir()
        except FileNotFoundError:
            continue
        except OSError:
            break


def _move_covers(folder: Path) -> None:
    """The covers 1.20.0 and before put at <games folder>/media/<machine folder>/covers go to the new place. Ours only: the
    names of the folder's record whose picture still has the hash written there. On the same disk the file is renamed (nothing
    is written); else its copy is whole before the old file goes. A name another picture holds is left where it is, and whatever could not move is tried again the next time. Nothing moves
    when the data folder is redirected: the games folder may then be the player's and the new place a scratch one."""
    tree = folder.parent / MEDIA
    old = tree / folder.name / COVERS
    new = artwork_directory() / folder.name / COVERS
    try:
        # a linked folder is the player's arrangement; a new place that is linked to the old one has the pictures already
        if not tree.is_dir() or any(map(_linked, (tree, old.parent, old))) or (new.is_dir() and old.is_dir() and old.samefile(new)):
            return
    except OSError:
        return
    ours = _our_covers(folder)
    if not ours or data_directory() != real_data_directory():
        return
    failed = False
    for name, written in ours.items():
        source, target = old / name, new / name
        try:
            if Path(name).name != name or not source.is_file():
                continue
            data = source.read_bytes()
            if _sha(data) != written:
                continue        # the player changed it: theirs now
            if not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                try:
                    os.replace(source, target)
                    continue
                except OSError:         # another disk, or a file held: a copy, then the old file goes
                    _atomic(target, data)
            elif _sha(target.read_bytes()) != written:
                continue        # the same machine and file name in another games folder got there first
            source.unlink()
        except OSError as error:
            failed = True
            _log.info('cover not moved, tried again later (%s): %s', error, source)
    _drop_empty(old, old.parent, tree)
    if failed:
        _drop_empty(new, new.parent, new.parent.parent)      # a kind's folder is there only when it holds something


def move_old_media(roots, folders=()) -> None:
    """Once per start (the window): move the covers of the machine folders of these games folders, and of these other folders."""
    places = dict.fromkeys(map(Path, folders))
    for root in map(Path, roots):
        try:
            if (root / MEDIA).is_dir():
                places.update(dict.fromkeys(path for path in root.iterdir() if path.is_dir()))
        except OSError:
            pass
    for folder in places:
        with _write_lock:
            _move_covers(folder)


def write_folder(folder, games, cards, *, names=None) -> bool:
    with _write_lock:
        return _write_folder(folder, games, cards, names or {})


def _write_folder(folder, games, cards, names) -> bool:
    """Write or merge `folder`/gamelist.xml for these games (the executables in that folder). True when the file changed.
    A file that cannot be read safely is left untouched."""
    folder = Path(folder)
    games = [game for game in games if Path(game.executable).parent == folder and Path(game.executable).is_file()]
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
    ours, links = _our_covers(folder), _kept(folder, _LINKS_RECORD)
    covers_before, links_before = dict(ours), dict(links)
    for name in list(links):            # deleted or renamed since
        if not (folder / name).is_file():
            changed |= _take_back(folder, found.get(name.casefold()), name, links, ours)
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
            changed |= _take_back(folder, element, exe.name, links, ours)
        else:
            source = cards.folder(game) / 'cover.png'
            if source.is_file():
                _copy_cover(folder, exe.stem, source, ours)
            picture = _cover_path(folder, exe.stem)
            if picture.is_file():
                changed |= _link(folder, element, exe.name, picture, links, indent)
        for tag in FIELDS:
            changed |= _set(element, tag, want[tag], indent)
    if ours != covers_before:
        _keep(folder, _COVERS_RECORD, ours)
    return _save_linked(folder, root, old, changed, links_before, links)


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
