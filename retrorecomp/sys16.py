"""Sega System 16 and System 18 romsets (MAME or FBNeo ZIP). Read-only: nothing is extracted or written.

The reading is the Capcom boards' (capcom_sets.py): members are matched by CRC32 and size, then checked against the catalogue's SHA-1. Many
sets carry the key of their encrypted 68000 or Z80 (`317-0130.key`) and some the program of their microcontroller (`317-0078.c2`): the
converter reads them from the player's own archive and never supplies, embeds or downloads one. A set without one is refused by name.
"""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path

from . import capcom_sets, sys16_catalogue, sys18_catalogue, taken_keys


def display_title(title: str) -> str:
    """MAME's title with the subtitle separated as in the other consoles' names (a colon is no Windows file name character)."""
    return title.replace(': ', ' - ')


def _hint(catalogue):
    def missing_hint(game: dict, missing: list) -> str:
        absent = [item['name'] for item in catalogue.files(game)
                  if item['name'] in missing and item['region'] in (*sys16_catalogue.KEY_REGIONS, 'mcu')]
        if not absent:
            return ''
        return (f'The set needs {", ".join(absent)} from its own archive (the key or the microcontroller program): recent MAME romsets hold '
                'every key, FBNeo romsets do not hold those of the FD1089 processors, and the converter never supplies one.')
    return missing_hint


SYS16 = capcom_sets.Family('Sega System 16', sys16_catalogue, _hint(sys16_catalogue))
SYS18 = capcom_sets.Family('Sega System 18', sys18_catalogue, _hint(sys18_catalogue))
FAMILIES = {'sys16': SYS16, 'sys18': SYS18}


@dataclass(frozen=True)
class SegaSet(capcom_sets.CapcomSet):
    """A System 16 or System 18 set. `board` is its ROM board and `mapper` what encrypts or protects its processors."""
    system_id: str = 'sys16'
    tier: str = 'supported'

    def metadata(self):
        """The key files never appear in a report, not even by name or hash (the rule of the CPS-2 sets)."""
        data = super().metadata()
        data['members'] = [item for item in data['members'] if item.get('region') not in sys16_catalogue.KEY_REGIONS]
        return data


def looks_like_zip(path: Path, system: str, games: list[dict] | None = None) -> bool:
    """At least two program ROMs of one catalogued set must be present."""
    return capcom_sets.looks_like_zip(FAMILIES[system], path, games)


def identify_set(path: Path, system: str, games: list[dict] | None = None, *, set_name: str | None = None) -> dict:
    return capcom_sets.identify(FAMILIES[system], path, games, set_name)[0]


def cover_titles(path: Path, system: str) -> tuple[str, ...]:
    return capcom_sets.cover_titles(FAMILIES[system], path, display_title)


def clone_titles(path: Path, system: str) -> tuple[str, ...]:
    return capcom_sets.clone_titles(FAMILIES[system], path, display_title)


def read_set(path: Path, system: str, games: list[dict] | None = None, *, set_name: str | None = None) -> SegaSet:
    """Identify, then hash every required file; CRC and SHA-1 must both agree. A set rebuilt from its own game without its key file is read
    with its stand-ins (taken_keys)."""
    found = taken_keys.read(path, games, set_name, {'sys16': sys16_catalogue, 'sys18': sys18_catalogue}[system].by_set, lambda games, set_name: capcom_sets.read_set(
        FAMILIES[system], path, games, set_name, lambda game: display_title(game['title']), system,
                                 lambda game: 'experimental'))
    return SegaSet(**{name: getattr(found, name) for name in found.__dataclass_fields__})
