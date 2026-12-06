"""Sega System 32 romsets (MAME ZIP). Read-only: nothing is extracted or written.

The reading is the Capcom boards' (capcom_sets.py), on the System 32 catalogue: members are matched by CRC32 and size, then checked
against the SHA-1, so renamed members and older romsets are accepted; a split clone reads its shared files from the parent ZIP beside it.
"""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path

from . import capcom_sets, sys32_catalogue

FAMILY = capcom_sets.Family('System 32', sys32_catalogue)
# Romsets MAME renamed: an archive that still carries the former name stands for the set of today when it holds several complete revisions.
FORMER_NAMES = {'spidey': 'spidman'}


@dataclass(frozen=True)
class Sys32Set(capcom_sets.CapcomSet):
    """A System 32 set; `board` is the board's kind (plain, 4p, v25-ga2, v25-arf, analog, trackball)."""
    system_id: str = 'sys32'
    tier: str = 'experimental'


def display_title(title: str) -> str:
    """MAME's title with the subtitle separated as in the other consoles' names ("Spider-Man - The Videogame")."""
    return title.replace(': ', ' - ')


def looks_like_sys32_zip(path: Path, games: list[dict] | None = None) -> bool:
    """At least two program ROMs of one catalogued set must be present (all of them for the sets whose program is one ROM)."""
    games = sys32_catalogue.games() if games is None else games
    present = {(item['crc32'], item['bytes']) for item in capcom_sets.archive_members(path, FAMILY)}
    programs = [sys32_catalogue.program_files(game) for game in games]
    return any(sum((item['crc32'], item['bytes']) in present for item in needed) >= min(2, len(needed)) for needed in programs if needed)


def _set_name(path: Path, set_name: str | None) -> str | None:
    return set_name or FORMER_NAMES.get(path.stem.casefold())


def identify_set(path: Path, games: list[dict] | None = None, *, set_name: str | None = None) -> dict:
    return capcom_sets.identify(FAMILY, path, games, _set_name(path, set_name))[0]


def cover_titles(path: Path) -> tuple[str, ...]:
    return capcom_sets.cover_titles(FAMILY, path, display_title)


def clone_titles(path: Path) -> tuple[str, ...]:
    return capcom_sets.clone_titles(FAMILY, path, display_title)


def read_set(path: Path, games: list[dict] | None = None, *, set_name: str | None = None) -> Sys32Set:
    """Identify, then hash every required file; CRC and SHA-1 must both agree."""
    found = capcom_sets.read_set(FAMILY, path, games, _set_name(path, set_name), lambda game: display_title(game['title']), 'sys32',
                                 lambda game: 'experimental')
    return Sys32Set(**{name: getattr(found, name) for name in found.__dataclass_fields__})
