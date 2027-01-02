"""The memory card of a PlayStation game when the player changes its core.

Each core keeps the card in a folder of its own beside the game (`datas/saves`, `datas/psxrecomp/saves`), so that neither can spoil the other's. Both files are the raw image of a card,
under the same name. The newest card that holds a save follows the player to the core the game is converted with (title_saves.py, the rule of every machine): the one that core had is
first renamed to a dated name beside it. No card is ever deleted or written over."""
from __future__ import annotations

import os
from pathlib import Path

PLACES = {'beetle': Path('datas') / 'saves', 'psxrecomp': Path('datas') / 'psxrecomp' / 'saves'}


def carry(games: Path, title: str, identity: str, core: str) -> str:
    """`games`: the folder of the finished game, now made with `core`. The sentence for the log, '' when there is nothing to say."""
    from .title_saves import follow
    return ' '.join(follow('psx', games, title, identity, core))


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
