"""The memory card of a PlayStation game when the player changes its core.

Each core keeps the card in a folder of its own beside the game (`datas/saves`, `datas/psxrecomp/saves`), so that neither can spoil the other's. Both files are the raw image of a card,
under the same name. When the game is converted with a core that has no card for it yet, the other core's is copied there; when both have one, nothing is touched. A card is never
written over."""
from __future__ import annotations

import os
import shutil
from pathlib import Path

PLACES = {'beetle': Path('datas') / 'saves', 'psxrecomp': Path('datas') / 'psxrecomp' / 'saves'}


def carry(games: Path, title: str, identity: str, core: str) -> str:
    """`games`: the folder of the finished game, now made with `core`. The sentence for the log, '' when there is nothing to say."""
    from .psx_cards import CARD_BYTES, card_file, valid
    name = card_file(Path(), title, identity).name
    wanted = games / PLACES[core] / name
    other = next(games / place / name for held, place in PLACES.items() if held != core)
    if not other.is_file():
        return ''
    if wanted.exists():
        return f'each core keeps its own memory card for this game; this one goes on with {wanted.relative_to(games).as_posix()}, the other stays in {other.relative_to(games).as_posix()}.'
    data = other.read_bytes()
    if len(data) != CARD_BYTES or not valid(data):
        return f'the memory card of the other core is not a whole card: it stays in {other.relative_to(games).as_posix()} and this core starts with a new one.'
    wanted.parent.mkdir(parents=True, exist_ok=True)
    part = wanted.with_name(wanted.name + '.part')          # no core reads that name: a copy that stops half way is no card
    try:
        part.write_bytes(data)
        shutil.copystat(other, part)
        _name(part, wanted)
    except FileExistsError:                                 # a card that appeared meanwhile is the one to keep
        return ''
    finally:
        part.unlink(missing_ok=True)
    return f"the other core's memory card was copied for this one ({wanted.relative_to(games).as_posix()}); the first stays where it was."


def _name(part: Path, wanted: Path) -> None:
    """The whole copy takes the card's name, in one step and never over a file: FileExistsError."""
    if os.name == 'nt':
        os.rename(part, wanted)
        return
    try:
        os.link(part, wanted)                               # os.rename would write over it there
    except FileExistsError:
        raise
    except OSError:                                         # a disk without links
        if os.path.lexists(wanted):
            raise FileExistsError(wanted) from None
        os.rename(part, wanted)
