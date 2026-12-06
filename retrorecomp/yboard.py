"""Sega Y Board romsets (MAME or FBNeo ZIP). Read-only: nothing is extracted or written.

The reading is the Capcom boards' (capcom_sets.py): members are matched by CRC32 and size, then checked against the catalogue's SHA-1. The program of a
cabinet's drive board is not asked for: nothing runs it.
"""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path

from . import capcom_sets, yboard_catalogue

FAMILY = capcom_sets.Family('Sega Y Board', yboard_catalogue)


@dataclass(frozen=True)
class YBoardSet(capcom_sets.CapcomSet):
    """A Y Board set."""
    system_id: str = 'yboard'
    tier: str = 'experimental'


def display_title(title: str) -> str:
    """MAME's title without the characters a file name cannot hold."""
    return title.replace(': ', ' - ').replace(' / ', ' - ').replace('/', '-')


def looks_like_zip(path: Path, games: list[dict] | None = None) -> bool:
    """At least two program ROMs of one catalogued set must be present."""
    return capcom_sets.looks_like_zip(FAMILY, path, games)


def identify_set(path: Path, games: list[dict] | None = None, *, set_name: str | None = None) -> dict:
    return capcom_sets.identify(FAMILY, path, games, set_name)[0]


def cover_titles(path: Path) -> tuple[str, ...]:
    return capcom_sets.cover_titles(FAMILY, path, display_title)


def clone_titles(path: Path) -> tuple[str, ...]:
    return capcom_sets.clone_titles(FAMILY, path, display_title)


def read_set(path: Path, games: list[dict] | None = None, *, set_name: str | None = None) -> YBoardSet:
    """Identify, then hash every required file; CRC and SHA-1 must both agree."""
    found = capcom_sets.read_set(FAMILY, path, games, set_name, lambda game: display_title(game['title']), 'yboard', lambda game: 'experimental')
    return YBoardSet(**{name: getattr(found, name) for name in found.__dataclass_fields__})
