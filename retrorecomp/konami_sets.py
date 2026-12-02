"""Romsets of the Konami 68000 boards (MAME or FBNeo ZIP). Read-only: nothing is extracted or written.

The reading is the arcade romset reader of the Capcom boards (capcom_sets.py): members are matched by CRC32 and size, then checked
against the catalogue's SHA-1, so renamed members and both romset dialects are accepted, and a split clone reads its shared files from
the parent ZIP in the same folder. The ZIP name never creates a match on its own.
"""
from __future__ import annotations
from dataclasses import dataclass, replace
import hashlib
from pathlib import Path
from zipfile import ZipFile

from . import capcom_sets, konami_catalogue, zip_sets

FAMILY = capcom_sets.Family(konami_catalogue.LABEL, konami_catalogue)


def display_title(title: str) -> str:
    """MAME's title with the subtitle separated as in the other consoles' names (no ": ", which a Windows file name cannot hold)."""
    return title.replace(': ', ' - ')


@dataclass(frozen=True)
class KonamiSet(capcom_sets.CapcomSet):
    """A set of a Konami board. `board` is the catalogue's board type; `mapper` is unused (the Capcom boards' column)."""
    system_id: str = 'konami'
    tier: str = 'experimental'
    # The starting contents of the board's EEPROM when the archive carries them: a record like a member's. None: a blank chip, or a
    # board without one. Not a member: the same ROMs are the same game with or without it.
    eeprom: dict | None = None

    def metadata(self):
        data = super().metadata()
        data['eeprom'] = None if self.eeprom is None else {k: v for k, v in self.eeprom.items() if k not in ('archive', 'archive_path')}
        return data


def looks_like_konami_zip(path: Path, games: list[dict] | None = None) -> bool:
    """At least two program ROMs of one catalogued set must be present."""
    return capcom_sets.looks_like_zip(FAMILY, path, games)


def identify_set(path: Path, games: list[dict] | None = None, *, set_name: str | None = None) -> dict:
    return capcom_sets.identify(FAMILY, path, games, set_name)[0]


def cover_titles(path: Path) -> tuple[str, ...]:
    return capcom_sets.cover_titles(FAMILY, path, display_title)


def clone_titles(path: Path) -> tuple[str, ...]:
    return capcom_sets.clone_titles(FAMILY, path, display_title)


def _eeprom(path: Path, game: dict) -> dict | None:
    """The set's starting EEPROM in its archive or its parent's, recognised by CRC and size, then by SHA-1; None when absent."""
    wanted = konami_catalogue.eeprom_file(game)
    if wanted is None:
        return None
    for source in (path, path.parent / (game['parent'] + '.zip') if game['parent'] else None):
        if source is None or not source.is_file():
            continue
        record = next((r for r in capcom_sets.archive_members(source, FAMILY)
                       if (r['crc32'], r['bytes']) == (wanted['crc32'], wanted['bytes'])), None)
        if record is None:
            continue
        with zip_sets.zip_errors(FAMILY.label), ZipFile(source) as archive:
            digests = zip_sets.read_member_digests(archive, record['archive_path'], record['bytes'], ('sha1', 'sha256'),
                                                   label=FAMILY.label)
        if digests['sha1'] == wanted['sha1']:
            return {'name': wanted['name'], 'region': 'eeprom', 'bytes': wanted['bytes'], 'crc32': wanted['crc32'],
                    'sha256': digests['sha256'], 'archive': str(source), 'archive_path': record['archive_path']}
    return None


def eeprom_bytes(game_set: KonamiSet) -> bytes | None:
    """The starting EEPROM contents of an identified set, read again from the player's archive; None for a blank chip."""
    record = game_set.eeprom
    if record is None:
        return None
    with zip_sets.zip_errors(FAMILY.label), ZipFile(record['archive']) as archive:
        data = archive.read(record['archive_path'])
    if hashlib.sha256(data).hexdigest() != record['sha256']:
        raise ValueError('Konami EEPROM file ' + record['name'] + ' changed after identification.')
    return data


def read_set(path: Path, games: list[dict] | None = None, *, set_name: str | None = None) -> KonamiSet:
    """Identify, then hash every required file; CRC and SHA-1 must both agree."""
    found = capcom_sets.read_set(FAMILY, path, games, set_name, lambda game: display_title(game['title']), 'konami',
                                 lambda game: 'experimental')
    known = {game['set']: game for game in games} if games is not None else konami_catalogue.by_set()
    result = KonamiSet(**{name: getattr(found, name) for name in found.__dataclass_fields__})
    return replace(result, eeprom=_eeprom(path, known[result.set_name]))
