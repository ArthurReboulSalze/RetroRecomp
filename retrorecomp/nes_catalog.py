"""NES Zapper catalogue: the NES 2.0 device byte, then exact title aliases.

No database is imported. A cartridge uses the Zapper when its NES 2.0 header says so (default expansion device 8,
https://www.nesdev.org/wiki/NES_2.0), or when its file name is the exact title of a game known to support it. The
titles are the games' own names: the nine licensed games that need the Zapper and the licensed and unlicensed ones
that support it as an option, as the compatible-games list of the Wikipedia article on the NES Zapper names them
(read on 2 November 2026; facts only, no text taken; its entry for The Hunt for Red October is not taken: no other source
says the NES game uses the gun), plus the aliases this converter already carried (regional
spellings and two translated or unlicensed releases). Before 1.6.7 the catalogue also held 122 payload CRCs taken from
MesenNesDB, a file of the GPL-3 Mesen2 repository; they are gone, and a revision, hack or translation of these games
whose file name is not one of these titles and whose header does not name the Zapper is no longer recognised (the game
then runs with the two controllers). No ROM bytes or program code are included.
"""
from pathlib import Path
import re

from . import nes_rows

ZAPPER_OPTIONAL = nes_rows.ZAPPER_OPTIONAL

ZAPPER_TITLES = nes_rows.ZAPPER_TITLES

def _title(value: str) -> str:
    name = Path(value).name
    if Path(name).suffix.casefold() in {'.nes', '.zip', '.bin', '.rom'}:
        name = Path(name).stem
    return re.sub(r"[^a-z0-9]", "", re.sub(r"\([^)]*\)|\[[^]]*\]", "", name).casefold())

def zapper_optional(filename: str) -> bool:
    """The Zapper is only an option of this game (ZAPPER_OPTIONAL): the pad plays it. A game named only by its header is not."""
    name = _title(filename)
    return any(name == _title(title) for title in ZAPPER_OPTIONAL)

def zapper_game(data: bytes, filename: str) -> bool:
    if len(data) < 16 or data[:4] != b"NES\x1a":
        return False
    if data[7] & 12 == 8 and data[15] & 63 == 8:
        return True
    name = _title(filename)
    return any(name == _title(title) for title in ZAPPER_TITLES)


FOUR_SCORE_TITLES = nes_rows.FOUR_SCORE_TITLES

def four_score_game(data: bytes, filename: str) -> bool:
    """The game reads the Four Score: its NES 2.0 header names the adapter (default expansion device 2), or its file name is
    the exact title of a game known to use it. A Zapper game never is one (port 2 holds the gun)."""
    if len(data) < 16 or data[:4] != b"NES" or zapper_game(data, filename):
        return False
    if data[7] & 12 == 8 and data[15] & 63 == 2:
        return True
    name = _title(filename)
    return any(name == _title(title) for title in FOUR_SCORE_TITLES)


def game_rows(data: bytes, filename: str) -> dict:
    """What the conversion takes from the lists for this cartridge, for its request (request_rows.py)."""
    gun = zapper_game(data, filename)
    return {'zapper': gun, 'zapper_optional': gun and zapper_optional(filename), 'four_score': four_score_game(data, filename)}
