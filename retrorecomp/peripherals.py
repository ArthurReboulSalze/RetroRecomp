"""Explicit Master System peripheral catalogue; no instruction-pattern probing.

The cartridges are data in gun_rows.py, which no stamp hashes: a game's own row is in its request (`request_row`).
See docs/LIGHT_PHASER.md for sources and scope.
"""
from dataclasses import asdict, dataclass
from pathlib import Path
import re
import unicodedata
from zipfile import BadZipFile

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
        return next(g for g in LIGHT_PHASER_GAMES if g.title == other)
    return next((game for game in LIGHT_PHASER_GAMES if _name(game.title) == title), None)


def request_row(settings: dict, game) -> None:
    """A game's own gun row in its request (the tables are in no stamp: gun_rows.py). A game without a gun has none, so no edit
    of the tables reaches it. The dumps a row lists are not part of it: one more dump of a title converts that dump alone."""
    if game:
        settings['gun'] = {key: value for key, value in asdict(game).items() if key != 'crcs'}


def request_light_phaser(settings: dict, read_rom, path: Path) -> None:
    """The Light Phaser row of the cartridge at `path`, in its request: found as its conversion finds it, from what `read_rom`
    reads (the CRC, the file's name). A file that cannot be read has none; its conversion refuses it."""
    from .core import ConversionError
    try:
        rom = read_rom(path)
    except (ConversionError, OSError, ValueError, KeyError, BadZipFile):
        return
    request_row(settings, light_phaser_game(rom.crc32, rom.path.name))


def game_tags(crc32: int, filename: str) -> tuple[str, ...]:
    """Peripheral tags, not genres: ordinary pad-controlled shooters stay untagged."""
    return ("shooting",) if light_phaser_game(crc32, filename) else ()
