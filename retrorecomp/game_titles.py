"""Readable game titles from what a dump is, not from what its file is called (R23).

A file named `SMW_final2.sfc` or `Kickoff2_v1.3_0034.lha` is still one known game. The title comes, in this order, from
  1. a title the player typed for this game (`remember(..., typed=True)`), always kept;
  2. the media itself, where it carries one: an Amiga WHDLoad slave names its game (`media_title`);
  3. an answer an earlier search learned for this dump (`remember`: the ScreenScraper name a cover search received);
  4. the dump's fingerprint in the libretro-database No-Intro DAT of its machine (CRC32 and size, or SHA-1, names by checksum
     « regardless of filename »): `fingerprint_title`;
and the file's own name stays the last resort, which the caller already has.

The DATs are read at run time into the player's cache (`BoxArt/<machine>/Downloaded/dat-index.json`, 7 days, a bounded
download through the hosts' health of `cover_sources.request`) from raw.githubusercontent.com at a pinned commit
(`DAT_COMMIT`); they are never shipped in the repository, the executable or our base. The request carries nothing about the
player or the file: a whole DAT per machine is fetched and matched locally. The libretro-database repository is CC BY-SA 4.0
(credited in THIRD_PARTY_NOTICES.md and the credits window), and the names it carries are those of the libretro thumbnails: a
title found here is also the exact name of the box. Nothing here asks a server unless `download` is True, and never for a disc
image (bytes of a disc are not what a disc DAT lists)."""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import threading
import time
import urllib.parse
import zlib
from dataclasses import dataclass
from pathlib import Path

from . import cover_sources
from .cover_titles import clean_title

# The libretro-database revision the DATs are read at (6 December 2026): a commit, never the moving branch, so what a player's
# converter reads is what was reviewed. raw.githubusercontent.com only; raising the pin refreshes every cached index.
DAT_COMMIT = '5be9953e8eeb78db39ae269e8db40aadb03843f0'
DAT_URL = f'https://raw.githubusercontent.com/libretro/libretro-database/{DAT_COMMIT}/metadat/no-intro/'
DAT_LIMIT = 8 * 1024 * 1024
DAT_DAYS = 7
INDEX_FORMAT = 1
# The machines whose dumps are one cartridge file the No-Intro DAT lists by checksum. Disc machines (Redump keys a disc by its
# tracks or its serial), computers and arcade boards (a set's description is already its title) are not asked.
DAT_SYSTEMS = frozenset(('nes', 'snes', 'gb', 'gbc', 'gba', 'sms', 'gg', 'md', 's32x', 'pce', 'n64', 'sg1000', 'coleco',
                         'msx', 'msx2', 'msx2plus', 'cpc'))
# Machines whose media names the game (a profile's `cover_titles` gives the slave's name first).
MEDIA_SYSTEMS = frozenset(('amiga', 'a1200'))
_locks = threading.Lock()
_index_cache: dict[str, tuple[float, dict]] = {}


@dataclass(frozen=True)
class Found:
    text: str        # the title to show and name the executable by: brackets and article fixed (clean_title)
    full: str        # the name as the source gave it (« Legend of Zelda, The - A Link to the Past (USA) »)
    source: str      # typed, media, learned, dat


# --- the DAT ------------------------------------------------------------------------------------------------------------

def parse_dat(text: str) -> dict:
    """The names by checksum of a clrmamepro DAT: {'sha1': {sha1: name}, 'crc': {'crc32-size': name}} (lower case). The first
    game listing a checksum keeps it; 'other' holds the further names of a checksum several games share (one ROM sold under
    two names, a region apiece), so that the one named like the file can be chosen (`lookup`)."""
    sha1: dict[str, str] = {}
    crc: dict[str, str] = {}
    other: dict[str, list[str]] = {}

    def keep(table, key, game):
        first = table.setdefault(key, game)
        if first != game and game not in other.setdefault(key, []):
            other[key].append(game)
    name = None
    inside = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith('game ('):
            name, inside = None, True
        elif inside and name is None and stripped.startswith('name "'):
            end = stripped.rfind('"')
            name = stripped[6:end] if end > 6 else None
        elif inside and name and stripped.startswith('rom ('):
            size = re.search(r'\bsize (\d+)', stripped)
            check = re.search(r'\bcrc ([0-9A-Fa-f]{8})\b', stripped)
            digest = re.search(r'\bsha1 ([0-9A-Fa-f]{40})\b', stripped)
            if digest:
                keep(sha1, digest[1].casefold(), name)
            if size and check:
                keep(crc, f'{check[1].casefold()}-{size[1]}', name)
        elif stripped == ')':
            name, inside = None, False
    return {'sha1': sha1, 'crc': crc, 'other': other}


def dat_name(system: str) -> str | None:
    """The DAT's file name: the machine's libretro-thumbnails folder (`Sony_-_PlayStation`) with its spaces back."""
    from .systems import get_profile
    try:
        catalogues = get_profile(system).catalogues
    except (KeyError, ValueError):
        return None
    repository = getattr(catalogues, 'libretro', '') if catalogues else ''
    folder = repository.rsplit('/', 1)[-1] if repository else ''
    return folder.replace('_', ' ') + '.dat' if folder else None


def _cache_file(system: str) -> Path:
    from .paths import boxart_cache_directory
    return boxart_cache_directory(system) / 'Downloaded' / 'dat-index.json'


def _write(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name + '.', suffix='.tmp', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as out:
            json.dump(value, out)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def dat_index(system: str, *, download: bool = False) -> dict | None:
    """The machine's names by checksum from the cache; with `download` a missing or stale one is fetched first (a bounded
    HTTPS read through the hosts' health). None when the machine has no DAT, or none is cached and none may be fetched.
    A DAT the server does not have is remembered as absent for the same 7 days, so it is not asked for again per game."""
    if system not in DAT_SYSTEMS:
        return None
    name = dat_name(system)
    if not name:
        return None
    cache = _cache_file(system)
    with _locks:
        record = None
        try:
            record = json.loads(cache.read_text(encoding='utf-8'))
            if record.get('format') != INDEX_FORMAT or record.get('name') != name:
                record = None
            elif record.get('commit') != DAT_COMMIT:
                record['downloaded_at'] = 0          # read at another revision: usable offline, fetched again when allowed
        except (OSError, ValueError, AttributeError):
            record = None
        fresh = bool(record) and time.time() - float(record.get('downloaded_at', 0)) < DAT_DAYS * 86400
        if download and not fresh:
            try:
                text = cover_sources.request(DAT_URL + urllib.parse.quote(name), DAT_LIMIT).decode('utf-8', 'replace')
                record = {'format': INDEX_FORMAT, 'name': name, 'commit': DAT_COMMIT, 'downloaded_at': time.time(),
                          **parse_dat(text)}
                if not (record['sha1'] or record['crc']):
                    record = {'format': INDEX_FORMAT, 'name': name, 'commit': DAT_COMMIT, 'downloaded_at': time.time(),
                              'sha1': {}, 'crc': {}, 'other': {}}
                _write(cache, record)
            except cover_sources.CoverServiceError as error:
                if not error.down and not error.temporary:
                    record = {'format': INDEX_FORMAT, 'name': name, 'commit': DAT_COMMIT, 'downloaded_at': time.time(),
                              'sha1': {}, 'crc': {}, 'other': {}}
                    try:
                        _write(cache, record)
                    except OSError:
                        pass
            except OSError:
                pass
        if not record or not (record.get('sha1') or record.get('crc')):
            return None
        return {'sha1': record.get('sha1') or {}, 'crc': record.get('crc') or {}, 'other': record.get('other') or {}}


def variants(data: bytes):
    """The bytes a DAT may have hashed: the file, and the file without the header a dumper or an emulator adds (iNES and FDS
    16 bytes, Lynx 64, Atari 7800 128, a 512-byte copier header), and a Nintendo 64 dump put back in the DAT's byte order."""
    yield data
    if data[:4] == b'\x37\x80\x40\x12':                # Nintendo 64, byte-swapped pairs (.v64): the DAT lists big-endian
        yield bytes(b for pair in zip(data[1::2], data[0::2]) for b in pair)
    elif data[:4] == b'\x40\x12\x37\x80':              # Nintendo 64, little-endian words (.n64)
        yield b''.join(data[i:i + 4][::-1] for i in range(0, len(data) - 3, 4))
    elif data[:4] in (b'NES\x1a', b'FDS\x1a'):
        yield data[16:]
    elif data[:4] == b'LYNX':
        yield data[64:]
    elif data[1:10] == b'ATARI7800':
        yield data[128:]
    elif len(data) % 1024 == 512 and len(data) > 512:
        yield data[512:]


def _tags(name: str) -> frozenset:
    return frozenset(tag.strip().casefold() for group in re.findall(r'\(([^)]*)\)', name) for tag in group.split(','))


def lookup(index: dict, data: bytes, hint: str = '') -> str | None:
    """The DAT's name for these bytes. When several games share them (a ROM sold in two regions under two names), the one whose
    tags (USA, Europe, Rev 1...) share most with `hint`, the file's own name, wins; else the first listed."""
    other = index.get('other') or {}
    for part in variants(data):
        for table, key in (('sha1', hashlib.sha1(part).hexdigest()),
                           ('crc', f'{zlib.crc32(part) & 0xffffffff:08x}-{len(part)}')):
            name = index[table].get(key)
            if not name:
                continue
            names = [name, *other.get(key, [])]
            if len(names) > 1 and hint:
                wanted = _tags(hint)
                best = max(names, key=lambda candidate: len(_tags(candidate) & wanted))
                if _tags(best) & wanted:
                    return best
            return name
    return None


def title_of(name: str) -> str:
    """A DAT name as a title: « Legend of Zelda, The - A Link to the Past (USA) » -> « The Legend of Zelda - A Link to the Past »."""
    return re.sub(r'\s+', ' ', clean_title(name)).strip()


# --- what was learned about a dump -------------------------------------------------------------------------------------

def _store(system: str) -> Path:
    return _cache_file(system).with_name('titles.json')


_stores: dict[Path, tuple[tuple[int, int], dict]] = {}


def _read_store(system: str) -> dict:
    """The titles kept for a machine's dumps. Read again only when the file changed: a library scan asks once per game."""
    path = _store(system)
    try:
        status = path.stat()
        stamp = (status.st_mtime_ns, status.st_size)
        known = _stores.get(path)
        if known is not None and known[0] == stamp:
            return known[1]
        value = json.loads(path.read_text(encoding='utf-8'))
        value = value if isinstance(value, dict) else {}
        _stores[path] = (stamp, value)
        return value
    except (OSError, ValueError):
        _stores.pop(path, None)
        return {}


def saved(system: str, identity: str) -> Found | None:
    row = _read_store(system).get(identity)
    if isinstance(row, dict) and isinstance(row.get('title'), str) and row['title'].strip():
        return Found(row['title'].strip(), row.get('full') or row['title'], 'typed' if row.get('typed') else 'learned')
    # The name a cover search received with the picture (ScreenScraper identified the file by its checksums): it is in the saved
    # cover's own record (artwork._remember_cover), so the search needs no call into this module.
    if re.fullmatch(r'[0-9a-f]{64}', identity or ''):
        from .paths import boxart_cache_directory
        for style in ('front', 'box3d'):
            try:
                record = json.loads((boxart_cache_directory(system) / 'Saved' / f'{identity}-{style}.json').read_text(encoding='utf-8'))
            except (OSError, ValueError):
                continue
            name = record.get('title') if isinstance(record, dict) else None
            if isinstance(name, str) and name.strip() and len(name) <= 160 and not any(ord(c) < 32 for c in name):
                return Found(name.strip(), name.strip(), 'learned')
    return None


def remember(system: str, identity: str, title: str, *, full: str = '', typed: bool = False) -> bool:
    """Keep the title found or typed for this dump (its SHA-256). A title the player typed is never replaced by a learned one."""
    title = re.sub(r'\s+', ' ', title or '').strip()
    if not identity or not title or len(title) > 160 or any(ord(c) < 32 for c in title):
        return False
    with _locks:
        store = dict(_read_store(system))
        previous = store.get(identity)
        if isinstance(previous, dict) and previous.get('typed') and not typed:
            return False
        store[identity] = {'title': title, 'full': (full or title)[:240], 'typed': bool(typed)}
        if len(store) > 20000:
            return False
        try:
            _write(_store(system), store)
        except OSError:
            return False
    return True


def forget(system: str, identity: str) -> None:
    with _locks:
        store = dict(_read_store(system))
        if store.pop(identity, None) is not None:
            try:
                _write(_store(system), store)
            except OSError:
                pass


# --- the title of a game ------------------------------------------------------------------------------------------------

def media_title(system: str, path: Path) -> str:
    """The title the game's own media gives (an Amiga slave's name), '' when this machine's media does not or cannot be read."""
    if system not in MEDIA_SYSTEMS:
        return ''
    from .artwork import profile_cover_titles
    names = profile_cover_titles(system, Path(path))
    return names[0] if names else ''


def fingerprint_title(system: str, path: Path, *, download: bool = False) -> Found | None:
    """The DAT's name for this file's bytes, through the same identity as the cover search (`cover_sources._identity`: a ZIP of
    one file is its dump, a folder or a file over 128 MiB is not hashed)."""
    index = dat_index(system, download=download)
    if index is None:
        return None
    _, data, _ = cover_sources._identity(Path(path), system)
    if data is None:
        return None
    name = lookup(index, data, Path(path).stem)
    return Found(title_of(name), name, 'dat') if name else None


def readable_title(system: str, path: Path, identity: str = '', *, download: bool = False) -> Found | None:
    """The best title known for this file, or None: the caller keeps the title from the file's name then. Typed first, then
    the media, then what an earlier search learned, then the DAT."""
    known = saved(system, identity) if identity else None
    if known is not None and known.source == 'typed':
        return known
    media = media_title(system, path)
    if media:
        return Found(media, media, 'media')
    if known is not None:
        return known
    return fingerprint_title(system, path, download=download)
