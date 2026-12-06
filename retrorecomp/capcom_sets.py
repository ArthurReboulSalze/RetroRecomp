"""Capcom arcade romsets (MAME or FBNeo ZIP), identified against a catalogue. Read-only: nothing is extracted or written.

Shared by the CPS-1 (`cps1.py`) and the CPS-2 (`cps2.py`): a `Family` names the catalogue and the wording of its messages, and the
functions here do the rest. Members are matched by CRC32 and size, then checked against the catalogue's SHA-1 when read, so renamed
members and both romset dialects are accepted. A split clone reads its shared files from the parent ZIP in the same folder. The ZIP
name never creates a match on its own.
"""
from __future__ import annotations
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
from typing import Callable
from zipfile import ZipFile
import zlib

from . import zip_sets

MAX_ARCHIVE_BYTES = 128 * 1024 * 1024
# A merged ZIP holds every revision of a game; read members by streaming.
MAX_EXPANDED_BYTES = 512 * 1024 * 1024
MAX_MEMBER_BYTES = 16 * 1024 * 1024
MAX_MEMBERS = 1024


@dataclass(frozen=True)
class Family:
    """One board family: its label in messages, its catalogue module (games(), files(game), program_files(game)) and, optionally,
    a sentence added to the "incomplete set" refusal for the missing file names."""
    label: str
    catalogue: object
    missing_hint: Callable[[dict, list], str] | None = None
    # Names of members that a romset dialect stores twice over (FBNeo keeps some 1 MiB ROMs as 2 MiB files whose two halves are the ROM): such a
    # member also counts as the ROM that is its half, when both halves are equal.
    doubled: frozenset = frozenset()


@dataclass(frozen=True)
class CapcomSet:
    path: Path
    title: str
    set_name: str
    parent: str
    members: tuple[dict, ...]
    sha256: str
    support: str
    reason: str
    rotation: int
    board: str
    mapper: str
    alternatives: tuple[str, ...] = ()
    system_id: str = 'cps1'
    tier: str = 'supported'

    @property
    def size(self):
        return sum(item['bytes'] for item in self.members)

    @property
    def supported(self):
        return self.support == 'phase1'

    def metadata(self):
        return {'console': self.system_id, 'title': self.title, 'set': self.set_name,
                'parent': self.parent, 'sha256': self.sha256,
                # the key file of a CPS-2 set is read to decrypt the program and never appears in a report (not even its name or hashes)
                'members': [{k: v for k, v in item.items() if k not in ('archive', 'archive_path')}
                            for item in self.members if item.get('region') != 'key'],
                'support': self.support, 'reason': self.reason, 'rotation': self.rotation,
                'board': self.board, 'mapper': self.mapper, 'alternatives': list(self.alternatives), 'tier': self.tier}


def archive_members(path: Path, family: Family) -> tuple[dict, ...]:
    """Bounds are checked before any decompression."""
    records = []
    with zip_sets.zip_errors(family.label):
        zip_sets.check_size(path, MAX_ARCHIVE_BYTES, label=family.label)
        with ZipFile(path) as archive:
            for entry in zip_sets.bounded_entries(archive, label=family.label,
                                                  max_members=MAX_MEMBERS, max_expanded=MAX_EXPANDED_BYTES):
                if entry.flag_bits & 1:
                    raise ValueError(f'Encrypted {family.label} archive member.')
                if entry.file_size > MAX_MEMBER_BYTES:
                    raise ValueError(f'{family.label} archive member exceeds the size limit.')
                records.append({'name': zip_sets.flat_name(entry.filename),
                                'archive_path': entry.filename, 'bytes': entry.file_size, 'crc32': entry.CRC})
            records += _halves(archive, records, family)
    return tuple(sorted(records, key=lambda item: item['archive_path']))


def _halves(archive: ZipFile, records: list, family: Family) -> list:
    """The ROM that is the half of each doubled member (`Family.doubled`) whose two halves are equal."""
    found = []
    for record in records:
        if record['name'] in family.doubled and record['bytes'] % 2 == 0:
            data = archive.read(record['archive_path'])
            half = len(data) // 2
            if data[:half] == data[half:]:
                found.append({**record, 'bytes': half, 'crc32': zlib.crc32(data[:half]), 'half': True})
    return found


def _keys(records) -> set:
    return {(item['crc32'], item['bytes']) for item in records}


def _parent_path(path: Path, game: dict) -> Path | None:
    if not game['parent']:
        return None
    parent = path.parent / (game['parent'] + '.zip')
    return parent if parent.is_file() and parent.resolve() != path.resolve() else None


def patched_set_name(family: Family, source: Path, members, games: list[dict] | None = None) -> str | None:
    """The set a player's patch turned a ZIP into (rom_patch's romset route, profile.patched_set_name), or None.

    `members` is the patched ZIP as [(name, CRC-32, size)]. The answer is the one catalogued set that is complete in the patched
    ZIP and was not complete in `source`: the set the patches made. A merged ZIP keeps its other complete clones, so it is the change
    that names the hack (ffight + the 30th Anniversary patches = ffightae), never the ZIP's old name. None when no set or several
    sets were made: the copy is refused rather than guessed (identify would choose by name). A doubled member left unchanged still
    counts as its half (Family.doubled); a patched one does not. Sets are completed by the ZIP alone, never by a parent beside it."""
    try:
        before = archive_members(source, family)
    except (OSError, ValueError):
        return None
    after = {(crc, size) for _, crc, size in members}
    full = {item['archive_path']: (item['crc32'], item['bytes']) for item in before if not item.get('half')}
    for item in before:
        if item.get('half') and full.get(item['archive_path']) in {(crc, size) for name, crc, size in members if name == item['archive_path']}:
            after.add((item['crc32'], item['bytes']))
    before = _keys(before)
    made = []
    for game in family.catalogue.games() if games is None else games:
        needed = {(item['crc32'], item['bytes']) for item in family.catalogue.files(game)}
        if needed and needed <= after and not needed <= before:
            made.append(game['set'])
    return made[0] if len(made) == 1 else None


def looks_like_zip(family: Family, path: Path, games: list[dict] | None = None) -> bool:
    """At least two program ROMs of one catalogued set must be present."""
    games = family.catalogue.games() if games is None else games
    present = _keys(archive_members(path, family))
    return any(sum((item['crc32'], item['bytes']) in present for item in family.catalogue.program_files(game)) >= 2
               for game in games)


def identify(family: Family, path: Path, games: list[dict] | None = None, set_name: str | None = None) -> tuple[dict, list[dict]]:
    """Return the chosen set and every other complete set in the archive."""
    games = family.catalogue.games() if games is None else games
    catalogue = family.catalogue
    own = _keys(archive_members(path, family))
    parents = {}

    def available(game):
        parent = _parent_path(path, game)
        if parent is None:
            return own
        if parent not in parents:
            parents[parent] = _keys(archive_members(parent, family))
        return own | parents[parent]

    def needed(game):
        return {(item['crc32'], item['bytes']) for item in catalogue.files(game)}

    def programs(game):
        return {(item['crc32'], item['bytes']) for item in catalogue.program_files(game)}

    # A candidate's program must come from this ZIP, at least in part.
    partial = [game for game in games if (set_name is None or game['set'] == set_name) and programs(game) & own]
    if not partial:
        raise ValueError(f'{family.label} program ROMs not recognized. Use a MAME or FBNeo {family.label} romset; '
                         'a renamed set from another board cannot be used.')
    candidates = [game for game in partial if programs(game) <= available(game)] or partial
    complete = [game for game in candidates if needed(game) <= available(game)]
    stem = path.stem.casefold()
    named = [game for game in complete if game['set'].casefold() == stem]
    if len(named) == 1 or len(complete) == 1:
        chosen = (named or complete)[0]
        return chosen, [game for game in complete if game is not chosen]
    # A merged archive from an older romset can lack the current parent
    # revision while holding several complete clones. Stay within the family
    # its name designates: supported boards first, then MAME's driver order.
    family_sets = [game for game in complete if stem in (game['set'].casefold(), game['parent'].casefold())]
    if family_sets:
        order = {game['set']: index for index, game in enumerate(games)}
        chosen = min(family_sets, key=lambda game: (game['support'] != 'phase1', order[game['set']]))
        return chosen, [game for game in complete if game is not chosen]
    if len(complete) > 1:
        raise ValueError(f'Ambiguous {family.label} set: select ' + ', '.join(game['set'] for game in complete))
    best = max(candidates, key=lambda game: len(needed(game) & available(game)))
    missing = sorted(item['name'] for item in catalogue.files(best)
                     if (item['crc32'], item['bytes']) not in available(best))
    hint = f' Place {best["parent"]}.zip beside it.' if best['parent'] and _parent_path(path, best) is None else ''
    extra = (' ' + family.missing_hint(best, missing)) if family.missing_hint and family.missing_hint(best, missing) else ''
    raise ValueError(f'{family.label} set {best["set"]} is incomplete: missing {", ".join(missing)}.{hint}{extra}')


def _read_member(archive: ZipFile, record: dict, family: Family) -> dict:
    if record.get('half'):
        data = archive.read(record['archive_path'])
        half = data[:len(data) // 2]
        if len(half) != record['bytes'] or data[len(half):] != half:
            raise ValueError(f'{family.label} member {record["archive_path"]} changed while it was being read.')
        return {'sha1': hashlib.sha1(half).hexdigest(), 'sha256': hashlib.sha256(half).hexdigest()}
    return zip_sets.read_member_digests(archive, record['archive_path'], record['bytes'],
                                        ('sha1', 'sha256'), label=family.label)


def cover_titles(family: Family, path: Path, title_of: Callable[[str], str]) -> tuple[str, ...]:
    """The catalogue titles under which a set's box may be filed, for the profiles' `cover_titles` capability: the set's own title, then
    its parent's (a clone shows the art of its parent). The file is named after its set, as the romset dialects name them; a file that
    carries another name offers none."""
    by_set = {game['set']: game for game in family.catalogue.games()}
    game = by_set.get(path.stem.casefold())
    if game is None:
        return ()
    parent = by_set.get(game.get('parent') or '')
    return tuple(title_of(g['title']) for g in (game, parent) if g is not None)


# A clone named like this is not the game's own edition: its box never stands for the set.
_NOT_AN_EDITION = re.compile(r'bootleg|hack|prototype|location test|unlicensed|unofficial', re.I)


def clone_titles(family: Family, path: Path, title_of: Callable[[str], str]) -> tuple[str, ...]:
    """The titles of the other official editions of the set's game (its parent's clones, the set and its parent left out), for
    the profiles' `cover_fallback_titles`: a box filed only under another region's set (megaman2's under rockman2j) stands for
    the game when nothing else does. Only the maker's own editions: bootlegs, hacks and prototypes are left out."""
    games = family.catalogue.games()
    by_set = {game['set']: game for game in games}
    game = by_set.get(path.stem.casefold())
    if game is None:
        return ()
    root = game.get('parent') or game['set']
    maker = (by_set.get(root) or game).get('company')
    return tuple(title_of(g['title']) for g in sorted(games, key=lambda g: g['set'])
                 if g.get('parent') == root and g['set'] != game['set'] and g.get('company') == maker
                 and not _NOT_AN_EDITION.search(g['title']))


def read_set(family: Family, path: Path, games: list[dict] | None, set_name: str | None, title_of: Callable[[dict], str],
             system_id: str, tier_of: Callable[[dict], str]) -> CapcomSet:
    """Identify, then hash every required file; CRC and SHA-1 must both agree."""
    catalogue = family.catalogue
    game, others = identify(family, path, games, set_name)
    sources = [path] + ([parent] if (parent := _parent_path(path, game)) else [])
    members = []
    for source in sources:
        if len(members) == len(catalogue.files(game)):
            break
        records = archive_members(source, family)
        wanted = [item for item in catalogue.files(game)
                  if item['name'] not in {member['name'] for member in members}]
        with zip_sets.zip_errors(family.label), ZipFile(source) as archive:
            for item in wanted:
                record = next((r for r in records if (r['crc32'], r['bytes']) == (item['crc32'], item['bytes'])), None)
                if record is None:
                    continue
                digests = _read_member(archive, record, family)
                if digests['sha1'] != item['sha1']:
                    raise ValueError(f'{family.label} member {record["archive_path"]} has the CRC of {item["name"]} '
                                     'but different contents.')
                members.append({'name': item['name'], 'region': item['region'], 'bytes': item['bytes'],
                                'crc32': item['crc32'], 'sha256': digests['sha256'],
                                'archive': str(source), 'archive_path': record['archive_path'],
                                **({'half': True} if record.get('half') else {})})
    if len(members) != len(catalogue.files(game)):
        raise ValueError(f'{family.label} set ' + game['set'] + ' changed while it was being read.')
    members.sort(key=lambda item: item['name'])
    # Archive names, dialect and member aliases do not change the board's bytes.
    identity = hashlib.sha256(json.dumps({'set': game['set'], 'files': [
        [item['name'], item['bytes'], item['sha256']] for item in members]}).encode()).hexdigest()
    return CapcomSet(path, title_of(game), game['set'], game['parent'], tuple(members), identity,
                     game['support'], game['reason'], game['rotation'], game['board'], game['mapper'],
                     tuple(other['set'] for other in others), system_id=system_id, tier=tier_of(game))
