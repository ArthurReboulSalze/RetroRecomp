"""Explicit Master System peripheral catalogue; no instruction-pattern probing.

The cartridges are data in gun_rows.py, which no stamp hashes: a game's own row is in its request (`row_of`).
See docs/LIGHT_PHASER.md for sources and scope.
"""
from dataclasses import asdict, dataclass
from pathlib import Path
import re
import unicodedata

from . import gun_rows


@dataclass(frozen=True)
class LightPhaserGame:
    title: str
    crcs: tuple[int, ...]
    hcounter_offset: int = 20
    trigger_on_p2: bool = False


LIGHT_PHASER_GAMES = tuple(LightPhaserGame(**row) for row in gun_rows.LIGHT_PHASER)


def _name(value: str) -> str:
    value = re.sub(r"\([^)]*\)|\[[^]]*\]", "", value)
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", value.lower())


def light_phaser_game(crc32: int, filename: str) -> LightPhaserGame | None:
    # Identity wins over filename.
    if crc32 in gun_rows.LIGHT_PHASER_NOT:
        return None
    for game in LIGHT_PHASER_GAMES:
        if crc32 in game.crcs:
            return game
    stem = Path(filename).stem
    title = _name(stem)
    if title in gun_rows.LIGHT_PHASER_NAMES:
        other, needs = gun_rows.LIGHT_PHASER_NAMES[title]
        if needs and not re.search(needs, stem, re.I):
            return None
        # A title removed from the table while a name still says it: no gun, never an empty error.
        return next((g for g in LIGHT_PHASER_GAMES if g.title == other), None)
    return next((game for game in LIGHT_PHASER_GAMES if _name(game.title) == title), None)


def row_of(game) -> dict | None:
    """A game's own gun row as its request holds it (request_rows.py). The dumps a row lists are not part of it: one more dump
    of a title converts that dump alone."""
    return {key: value for key, value in asdict(game).items() if key != 'crcs'} if game else None


def light_phaser_rows(rom) -> dict:
    """The Light Phaser row of a cartridge, found as its conversion finds it (the CRC, the file's name)."""
    return {'gun': row_of(light_phaser_game(rom.crc32, rom.path.name))}


def game_tags(crc32: int, filename: str) -> tuple[str, ...]:
    """Peripheral tags, not genres: ordinary pad-controlled shooters stay untagged."""
    return ("shooting",) if light_phaser_game(crc32, filename) else ()
