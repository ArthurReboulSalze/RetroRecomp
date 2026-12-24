"""The bundle file (« Coffret », EN « Bundle »): several converted games of one machine in one executable (Retro-Recomp's own
code, MIT; read by native/bundle/bundle_launcher.c). Plan: U16, way C, decided by Arthur on 6 December 2026.

A bundle is a small launcher program followed by the games' own executables, stored byte for byte as their conversions
published and checked them, then a manifest and a fixed footer. Every offset counts from the start of the file::

    [launcher program][game 1's executable][game 2's executable]...[covers][manifest][footer]

    footer    64 bytes, little-endian: SHA-256 of the manifest (32 bytes), u64 offset of the manifest, u64 bytes of the manifest,
              u32 games, u32 version (FOOTER_VERSION), b'RRBUNDL1'; nothing may follow it
    manifest  compact UTF-8 JSON, schema MANIFEST_SCHEMA (below)

PE and ELF loaders ignore what follows the launcher's image, as they do for the identity trailer and the disc packs. Two
small reads find the manifest, even in a bundle of several gigabytes, and nothing is ever run to read it. The bundle never
ends with a game's identity trailer (export_identity): no release takes it for one game. Each stored executable keeps its
own trailer and marker, so the batch's `_embedded_export_identity` sees several dumps in a bundle and calls it unknown.

Manifest, schema 2::

    {"schema": 2, "kind": "retro-recomp-bundle", "name": <shown name>, "folder": <its folder in datas/bundles>,
     "system": <machine id>, "target": <platforms.target_id()>, "converter": <version that assembled it>,
     "created_utc": <ISO time>, "launcher": {"bytes": n, "sha256": hex, "stamp": hex},
     "games": [{"id": <the dump's SHA-256>, "title": str, "executable": <its file name when alone>,
                "offset": n, "bytes": n, "sha256": hex, "report": {<GAME_REPORT_KEYS of its conversion report>},
                "cover": {"offset": n, "bytes": n, "sha256": hex}  (when the game has one)}, ...]}

A game's cover is a small picture for the bundle's screen of covers: a BMP (24 bits, at most COVER_WIDTH x COVER_HEIGHT pixels,
its own proportions), which SDL reads without an image library. The covers follow the games, in the games' order; the launcher
writes them out beside its menu file (covers/<id>.bmp) and the host kit draws them. Schema 1 (step 1, no covers) was never in a
release: nothing reads it.

`id` is the dump's SHA-256: the launcher and the game's screen of covers name a game by it, so the last game played is
still found after the bundle is assembled again. `report` keeps, for each game, what the freshness check, the lobby and the
lists need without its report folder: the receipt (request, game and host parts, SHA-256 of the published file), the
converter version, the simulation identity, the scan level, the interpreter's figures and the replay checks. A game is
never in a bundle twice; a bundle holds two games at least, all of one machine.

`read` never raises on a damaged or foreign file: it answers None. `verify` also checks every stored game against its
recorded SHA-256 (it reads the whole file).

Every offset counts from the start of the file and the launcher's size is part of them: changing the launcher (its icon, decision
6) rewrites the manifest and the footer, never the resources alone. The launcher's C reader checks the same rules (file names
in UTF-8 bytes, the names its folder keeps for itself); the assembly runs the staged bundle with --bundle-check before it is put
in place, so the two readers never disagree on a file a player gets.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import struct

MAGIC = b'RRBUNDL1'
FOOTER_VERSION = 1
FOOTER = struct.Struct('<32sQQII8s')
MANIFEST_SCHEMA = 2
KIND = 'retro-recomp-bundle'
MAX_MANIFEST = 4 << 20            # far above a real manifest (about 3 KiB a game)
MAX_GAMES = 256
MIN_GAMES = 2
COVER_WIDTH, COVER_HEIGHT = 240, 336        # a box's front near its drawn size on a 1080p screen (the card: 58 units of 4 px); 241,974 bytes
MAX_COVER = 256 << 10
# The version of the contract between the launcher and a stored game (RETRO_RECOMP_HOME and the menu file, below). A
# conversion whose machine honours it records it in its report as `bundle_home`; a game without it is refused.
HOME_CONTRACT = 1
# The variables the launcher gives the game it starts (docs/BUNDLES.md):
HOME_ENV = 'RETRO_RECOMP_HOME'               # the folder whose `datas` the game uses: the bundle's, so saves are the single exe's
MENU_ENV = 'RETRO_RECOMP_BUNDLE'             # the menu file the « Switch game » tile reads
GAME_ENV = 'RETRO_RECOMP_BUNDLE_GAME'        # the running game's id
MENU_HEADER = 'RRBUNDLE-MENU 1'
# The launcher's own options; every other argument goes to the game.
OPTION_GAME = '--bundle-game'
OPTION_CHECK = '--bundle-check'
# The report keys a manifest keeps for each game, each limited to the fields named (None: the value as it is).
GAME_REPORT_KEYS = {
    'version': None,
    'system': ('id',),
    'rom': ('sha256', 'bytes'),
    'export_receipt': None,
    'simulation_identity': None,
    'scan_level': None,
    'packed_candidate_sha256': None,
    'identity_trailer': None,
    'cover_applied': None,
    'native_validation': ('passed', 'packed_reference_match'),
    'bundle_home': None,
    'target': None,
}
FOLDER = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}')
NAME_BYTES = 200                  # a stored game's file name, in UTF-8 bytes (the launcher's limit)
# Names the bundle's folder keeps for itself (datas/bundles/<folder>): no stored game is called so (a game without .exe on Linux).
RESERVED = frozenset(('menu.txt', 'menu.txt.choice', 'last.txt', 'bundle.json', 'reports', 'launcher.lock', 'covers'))
SHA = re.compile(r'[0-9a-f]{64}')
# A Windows file name, as the stored game keeps its own (its D36 profile is found by it): no folder, no reserved character.
_BAD_NAME = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


class BundleError(ValueError):
    pass


@dataclass(frozen=True)
class StoredGame:
    id: str
    title: str
    executable: str
    offset: int
    bytes: int
    sha256: str
    report: dict
    cover: dict | None = None      # {'offset', 'bytes', 'sha256'} of its BMP, or None


@dataclass(frozen=True)
class Bundle:
    manifest: dict
    games: tuple
    manifest_offset: int
    file_bytes: int

    @property
    def system(self) -> str:
        return self.manifest['system']

    @property
    def name(self) -> str:
        return self.manifest['name']

    @property
    def folder(self) -> str:
        return self.manifest['folder']

    def game(self, game_id: str) -> StoredGame | None:
        return next((game for game in self.games if game.id == game_id), None)


def report_record(report: dict) -> dict:
    """What a manifest keeps of one conversion report: its GAME_REPORT_KEYS, each limited to its fields."""
    kept = {}
    for key, fields in GAME_REPORT_KEYS.items():
        value = report.get(key) if isinstance(report, dict) else None
        if value is None:
            continue
        if fields is not None:
            if not isinstance(value, dict):
                continue
            value = {field: value[field] for field in fields if field in value}
            if not value:
                continue
        kept[key] = value
    return kept


def executable_name_ok(name: str) -> bool:
    stem = name[:-4] if name.lower().endswith('.exe') else name
    return (bool(name) and len(name.encode('utf-8')) <= NAME_BYTES and not _BAD_NAME.search(name) and name not in ('.', '..')
            and name.casefold() not in RESERVED and not name.casefold().endswith('.part')
            and not name.endswith((' ', '.')) and stem.split('.')[0].upper() not in
            {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{n}' for n in range(1, 10)), *(f'LPT{n}' for n in range(1, 10))})


def title_ok(title: str) -> bool:
    return isinstance(title, str) and 0 < len(title) <= 200 and not any(c in title for c in '\t\r\n\x00')


def check_manifest(manifest: dict, *, prefix: int | None = None, end: int | None = None) -> tuple:
    """The stored games of a manifest, checked; raises BundleError. With `prefix` (the launcher's bytes) and `end` (the
    manifest's offset), the games must follow one another from there, in order, without a gap or an overlap."""
    if not isinstance(manifest, dict) or manifest.get('schema') != MANIFEST_SCHEMA or manifest.get('kind') != KIND:
        raise BundleError('not a bundle manifest of schema 1')
    for key in ('name', 'folder', 'system', 'target', 'converter'):
        if not isinstance(manifest.get(key), str) or not manifest[key]:
            raise BundleError(f'manifest: {key} missing')
    if not title_ok(manifest['name']):
        raise BundleError('manifest: a bad name')
    if not FOLDER.fullmatch(manifest['folder']):
        raise BundleError('manifest: a bad folder name')
    launcher = manifest.get('launcher')
    if (not isinstance(launcher, dict) or type(launcher.get('bytes')) is not int or launcher['bytes'] <= 0
            or not SHA.fullmatch(str(launcher.get('sha256', '')))):
        raise BundleError('manifest: launcher record missing')
    raw = manifest.get('games')
    if not isinstance(raw, list) or not MIN_GAMES <= len(raw) <= MAX_GAMES:
        raise BundleError(f'manifest: a bundle holds {MIN_GAMES} to {MAX_GAMES} games')
    games, ids, names = [], set(), set()
    position = launcher['bytes']
    for entry in raw:
        if not isinstance(entry, dict):
            raise BundleError('manifest: a game entry is not an object')
        game = StoredGame(**{field: entry.get(field) for field in StoredGame.__dataclass_fields__})
        if not SHA.fullmatch(str(game.id)) or not SHA.fullmatch(str(game.sha256)):
            raise BundleError('manifest: a game without its digests')
        if not title_ok(game.title) or not isinstance(game.executable, str) or not executable_name_ok(game.executable):
            raise BundleError('manifest: a game without a title or a usable file name')
        if type(game.offset) is not int or type(game.bytes) is not int or game.bytes <= 0 or game.offset < 0:
            raise BundleError('manifest: a game without its place')
        if not isinstance(game.report, dict) or (game.report.get('system') or {}).get('id') != manifest['system']:
            raise BundleError('manifest: every game must be of the bundle\'s machine')
        if game.id in ids or game.executable.casefold() in names:
            raise BundleError('manifest: a game is listed twice')
        if prefix is not None and game.offset != position:
            raise BundleError('manifest: the games do not follow one another')
        ids.add(game.id)
        names.add(game.executable.casefold())
        position = game.offset + game.bytes
        games.append(game)
    for game in games:                       # the covers, after the games, in their order
        if game.cover is None:
            continue
        cover = game.cover
        if (not isinstance(cover, dict) or type(cover.get('offset')) is not int or type(cover.get('bytes')) is not int
                or not 0 < cover['bytes'] <= MAX_COVER or not SHA.fullmatch(str(cover.get('sha256', '')))):
            raise BundleError('manifest: a cover without its place')
        if prefix is not None and cover['offset'] != position:
            raise BundleError('manifest: the covers do not follow the games')
        position = cover['offset'] + cover['bytes']
    if end is not None and position != end:
        raise BundleError('manifest: the games do not end where the manifest starts')
    return tuple(games)


def manifest_bytes(manifest: dict) -> bytes:
    text = json.dumps(manifest, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
    if len(text) > MAX_MANIFEST:
        raise BundleError('a manifest too large')
    return text


def footer(manifest: bytes, offset: int, games: int) -> bytes:
    return FOOTER.pack(hashlib.sha256(manifest).digest(), offset, len(manifest), games, FOOTER_VERSION, MAGIC)


def _copy(source: Path, out, digest) -> int:
    count = 0
    with open(source, 'rb') as stream:
        while chunk := stream.read(1 << 20):
            out.write(chunk)
            digest.update(chunk)
            count += len(chunk)
    return count


def write(destination: Path, launcher: Path, games: list, header: dict) -> Bundle:
    """Write a bundle at `destination` (a staged path: the caller moves it into place): the `launcher` program, then each
    game of `games`, a list of dicts {'path', 'id', 'title', 'executable', 'report'} and optionally 'cover' (its BMP bytes), in
    that order, then their covers in the same order, then the manifest made
    of `header` (name, folder, system, target, converter, created_utc, launcher stamp) and the footer. Each stored file is
    hashed as it is copied, so the manifest records the bytes the bundle really holds."""
    destination = Path(destination)
    entries = []
    with open(destination, 'wb') as out:
        launcher_digest = hashlib.sha256()
        launcher_bytes = _copy(Path(launcher), out, launcher_digest)
        offset = launcher_bytes
        for game in games:
            digest = hashlib.sha256()
            size = _copy(Path(game['path']), out, digest)
            entries.append({'id': game['id'], 'title': game['title'], 'executable': game['executable'], 'offset': offset,
                            'bytes': size, 'sha256': digest.hexdigest(), 'report': report_record(game['report'])})
            offset += size
        for game, entry in zip(games, entries):
            picture = game.get('cover')
            if picture:
                out.write(picture)
                entry['cover'] = {'offset': offset, 'bytes': len(picture), 'sha256': hashlib.sha256(picture).hexdigest()}
                offset += len(picture)
        manifest = {**{key: header[key] for key in ('name', 'folder', 'system', 'target', 'converter', 'created_utc')},
                    'schema': MANIFEST_SCHEMA, 'kind': KIND, 'games': entries,
                    'launcher': {'bytes': launcher_bytes, 'sha256': launcher_digest.hexdigest(),
                                 'stamp': header.get('launcher_stamp', '')}}
        stored = check_manifest(manifest, prefix=launcher_bytes, end=offset)
        text = manifest_bytes(manifest)
        out.write(text)
        out.write(footer(text, offset, len(entries)))
        out.flush()
        os.fsync(out.fileno())
    return Bundle(manifest, stored, offset, offset + len(text) + FOOTER.size)


def renamed(source, destination: Path, name: str, folder: str) -> Bundle:
    """Write at `destination` (a staged path) the bundle `source` under another name and folder: the launcher, the games and the
    covers byte for byte, each stored file checked as it is copied, then the manifest with the two fields changed and its footer.
    Raises BundleError."""
    bundle = read(source)
    if bundle is None:
        raise BundleError('not a bundle, or a damaged one')
    manifest = {**bundle.manifest, 'name': name, 'folder': folder}
    games = check_manifest(manifest, prefix=manifest['launcher']['bytes'], end=bundle.manifest_offset)
    text = manifest_bytes(manifest)
    with open(source, 'rb') as stream, open(destination, 'wb') as out:
        left = bundle.manifest_offset
        while left:
            chunk = stream.read(min(left, 1 << 20))
            if not chunk:
                raise BundleError('a bundle that ends too early')
            out.write(chunk)
            left -= len(chunk)
        out.write(text)
        out.write(footer(text, bundle.manifest_offset, len(games)))
        out.flush()
        os.fsync(out.fileno())
    return verify(destination)


def read(path) -> Bundle | None:
    """The bundle `path` holds (its manifest checked against the footer's digest and its places against the file), or None:
    not a bundle, a damaged one, another version. Reads the footer and the manifest only; never raises."""
    try:
        with open(path, 'rb') as stream:
            stream.seek(0, os.SEEK_END)
            length = stream.tell()
            if length < FOOTER.size:
                return None
            stream.seek(length - FOOTER.size)
            digest, offset, size, count, version, magic = FOOTER.unpack(stream.read(FOOTER.size))
            if magic != MAGIC or version != FOOTER_VERSION or size > MAX_MANIFEST or offset + size + FOOTER.size != length:
                return None
            stream.seek(offset)
            text = stream.read(size)
        if len(text) != size or hashlib.sha256(text).digest() != digest:
            return None
        manifest = json.loads(text.decode('utf-8'))
        games = check_manifest(manifest, prefix=manifest.get('launcher', {}).get('bytes'), end=offset)
        if len(games) != count:
            return None
        return Bundle(manifest, games, offset, length)
    except (OSError, ValueError, TypeError, AttributeError, UnicodeDecodeError, BundleError, struct.error):
        return None


def is_bundle(path) -> bool:
    """Whether `path` ends with a bundle's footer (its magic only: two small reads). `read` checks the rest."""
    try:
        with open(path, 'rb') as stream:
            stream.seek(0, os.SEEK_END)
            length = stream.tell()
            if length < FOOTER.size:
                return False
            stream.seek(length - 8)
            return stream.read(8) == MAGIC
    except OSError:
        return False


def _range_sha256(stream, offset: int, size: int) -> str:
    digest = hashlib.sha256()
    stream.seek(offset)
    left = size
    while left:
        chunk = stream.read(min(left, 1 << 20))
        if not chunk:
            break
        digest.update(chunk)
        left -= len(chunk)
    return digest.hexdigest()


def verify(path) -> Bundle:
    """The bundle `path` holds, with the launcher and every stored game checked against their recorded SHA-256; raises
    BundleError otherwise."""
    bundle = read(path)
    if bundle is None:
        raise BundleError('not a bundle, or a damaged one')
    with open(path, 'rb') as stream:
        launcher = bundle.manifest['launcher']
        if _range_sha256(stream, 0, launcher['bytes']) != launcher['sha256']:
            raise BundleError('the launcher was changed')
        for game in bundle.games:
            if _range_sha256(stream, game.offset, game.bytes) != game.sha256:
                raise BundleError(f'{game.title}: its stored executable was changed')
            if game.cover and _range_sha256(stream, game.cover['offset'], game.cover['bytes']) != game.cover['sha256']:
                raise BundleError(f'{game.title}: its cover was changed')
    return bundle


def extract(path, game: StoredGame, destination: Path) -> None:
    """Write the stored executable of `game` to `destination` (a staged path), checking its SHA-256. The converter's own
    copy of what the launcher does (tests, « Take out of the bundle »)."""
    digest = hashlib.sha256()
    with open(path, 'rb') as stream, open(destination, 'wb') as out:
        stream.seek(game.offset)
        left = game.bytes
        while left:
            chunk = stream.read(min(left, 1 << 20))
            if not chunk:
                break
            out.write(chunk)
            digest.update(chunk)
            left -= len(chunk)
    if left or digest.hexdigest() != game.sha256:
        Path(destination).unlink(missing_ok=True)
        raise BundleError(f'{game.title}: its stored executable was changed')


def cover_bytes(path, game: StoredGame) -> bytes | None:
    """The stored cover of `game` (its BMP), checked against its SHA-256; None when it has none or it was changed."""
    if not game.cover:
        return None
    with open(path, 'rb') as stream:
        stream.seek(game.cover['offset'])
        data = stream.read(game.cover['bytes'])
    return data if hashlib.sha256(data).hexdigest() == game.cover['sha256'] else None


def menu_text(bundle: Bundle) -> str:
    """The menu file the launcher writes for the game it starts (MENU_ENV): the header, the bundle's name, then one line per
    game, its id and its title separated by a tab. The launcher writes the same text (bundle_launcher.c); tests compare."""
    lines = [MENU_HEADER, bundle.name, *(f'{game.id}\t{game.title}' for game in bundle.games)]
    return '\n'.join(lines) + '\n'
