"""Sega System 24 romsets (MAME or FBNeo ZIP). Read-only: nothing is extracted or written.

The reading is the Capcom boards' (capcom_sets.py): members are matched by CRC32 and size, then checked against the catalogue's SHA-1. An encrypted set
carries the key of its second 68000 (`317-0058-03d.key`): the converter reads it from the player's own archive and never supplies, embeds or downloads one.
"""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path

from . import capcom_sets, sys24_catalogue, taken_keys


def display_title(title: str) -> str:
    """MAME's title with the subtitle separated as in the other consoles' names; neither a colon, a slash nor a question mark is a file name character."""
    return title.replace(': ', ' - ').replace(' / ', ' - ').replace('/', '-').replace('?', '')


def _missing_hint(game: dict, missing: list) -> str:
    absent = [item['name'] for item in sys24_catalogue.key_files(game) if item['name'] in missing]
    if not absent:
        return ''
    return (f'The set needs {", ".join(absent)} from its own archive (the key of its encrypted processor): recent MAME romsets hold it, and the '
            'converter never supplies one.')


FAMILY = capcom_sets.Family('Sega System 24', sys24_catalogue, _missing_hint)


@dataclass(frozen=True)
class System24Set(capcom_sets.CapcomSet):
    """A System 24 set. `mapper`: fd1094 when the second 68000 is encrypted."""
    system_id: str = 'sys24'
    tier: str = 'supported'

    def metadata(self):
        """The key file never appears in a report, not even by name or hash (the rule of the CPS-2 sets)."""
        data = super().metadata()
        data['members'] = [item for item in data['members'] if item.get('region') not in sys24_catalogue.KEY_REGIONS]
        return data


def looks_like_zip(path: Path, games: list[dict] | None = None) -> bool:
    """At least two program ROMs of one catalogued set must be present."""
    return capcom_sets.looks_like_zip(FAMILY, path, games)


def identify_set(path: Path, games: list[dict] | None = None, *, set_name: str | None = None) -> dict:
    return capcom_sets.identify(FAMILY, path, games, set_name)[0]


def cover_titles(path: Path) -> tuple[str, ...]:
    return capcom_sets.cover_titles(FAMILY, path, display_title)


def clone_titles(path: Path) -> tuple[str, ...]:
    return capcom_sets.clone_titles(FAMILY, path, display_title)


def read_set(path: Path, games: list[dict] | None = None, *, set_name: str | None = None) -> System24Set:
    """Identify, then hash every required file; CRC and SHA-1 must both agree. A set rebuilt from its own game without its key file is read
    with its stand-ins (taken_keys)."""
    found = taken_keys.read(path, games, set_name, sys24_catalogue.by_set, lambda games, set_name: capcom_sets.read_set(
        FAMILY, path, games, set_name, lambda game: display_title(game['title']), 'sys24', lambda game: 'experimental'))
    return System24Set(**{name: getattr(found, name) for name in found.__dataclass_fields__})
