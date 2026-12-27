"""What goes over the network, told to the window's one bar (gui/src/strip.rs): every file fetched and everything sent (Arthur,
18 December 2026: « utiliser la barre qu'on a déjà pour tout ce qui est envoi et téléchargement »).

A transfer has a kind, which gives the bar its words: `covers` (box art), `details` (a game's card), `sources` (an engine's
sources, by git), `file` (one file, under its `name`), `sending` (the discoveries and the counts) and `report`. The transfers of
one kind that overlap are one line for the window: their bytes, or their games, added up. The paths database, the build tools and
the converter's own update already tell the window their steps themselves (`prep`, `tools_progress`, `update_progress`).

Nothing here waits, tries again or refuses: a transfer goes at its own pace, and how long the bar stays is the window's matter.
Without `listen` (the command line, the tests, a helper process) every call does nothing.

The places that download inside a conversion belong to the machines' stamps, so nothing is written there: `follow` stands in
front of the few functions they all go through (WATCHED), in the window's converter alone.

What is a question and moves no file stays out: the account, the leaderboard and the shop, the news, « is there an update? », the
list of rooms and a match in progress. Interface module: no game reads it.
"""
from __future__ import annotations

import importlib
import re
import threading
import urllib.parse
from contextlib import contextmanager
from functools import wraps
from pathlib import Path

from .throttle import Throttle

EVERY = 0.1             # seconds between two events of one kind, its first and its last always told
_COMMIT = re.compile(r'[0-9a-f]{40}')

_lock = threading.Lock()
_tell = None            # tell(kind, name, done, total, on)
_groups: dict = {}
_inside = threading.local()     # the thread already tells a transfer: what it calls is part of it


class Group:
    """The transfers of one kind under way, and what those already over brought."""

    def __init__(self):
        self.live, self.done, self.total = [], 0, 0
        self.throttle = Throttle(EVERY)

    def figures(self) -> tuple:
        """(done, total) of all together; a total of 0 while no size is known."""
        return self.done + sum(one.done for one in self.live if one.total), self.total + sum(one.total for one in self.live)


class Transfer:
    def __init__(self, kind: str, name: str, total: int):
        self.kind, self.name, self.done, self.total = kind, name, 0, total

    def moved(self, done: int, total: int | None = None) -> None:
        with _lock:
            self.done = done
            self.total = self.total if total is None else total
            _say(self)


def _say(transfer: Transfer, on: bool = True, final: bool = False) -> None:
    group = _groups.get(transfer.kind)
    if _tell is None or group is None or not group.throttle.due(transfer.name, final):
        return
    _tell(transfer.kind, transfer.name, *group.figures(), on)


@contextmanager
def transfer(kind: str, name: str = '', total: int = 0):
    """`with transfer('report'):` around what sends or fetches; `moved(done)` on what it gives tells how far it is, when that is
    known. Inside another one of this thread, it is a part of that one and says nothing."""
    one = Transfer(kind, name, total)
    if _tell is None or getattr(_inside, 'on', False):
        yield one
        return
    with _lock:
        _groups.setdefault(kind, Group()).live.append(one)
        _say(one, final=True)
    _inside.on = True
    try:
        yield one
    finally:
        _inside.on = False
        with _lock:
            group = _groups[kind]
            group.live.remove(one)
            if one.total:
                group.done, group.total = group.done + one.done, group.total + one.total
            _say(one, on=bool(group.live), final=not group.live)
            if not group.live:
                del _groups[kind]


def listen(tell) -> None:
    """The window's converter starts to hear: tell(kind, name, done, total, on). None: nobody does any more."""
    global _tell
    with _lock:
        _tell = tell
        _groups.clear()


# --- the functions the machines' own code downloads through -----------------------------------------------------------------
def of_git(args, *_, **__):
    """A git command that brings an engine's sources: a clone from the network, a fetch, the submodules, and the checkout of a pinned
    commit (Retro-Anvil's git and a clone without its files download there). The others are local."""
    words = [str(word) for word in args] if isinstance(args, (list, tuple)) else []
    if not words or Path(words[0]).stem.lower() != 'git':
        return None
    brings = ('fetch' in words or 'submodule' in words and 'update' in words
              or 'clone' in words and any(word.startswith('https://') for word in words)
              or 'checkout' in words and any(_COMMIT.fullmatch(word) for word in words))
    return ('sources',) if brings else None


def of_box_art(*_, **__):
    return ('covers',)


def of_service(url, *_, **__):
    """cover_sources serves the box art, the machines' icons and the DAT that names the dumps: the last two are files."""
    from . import game_titles, machine_icons
    if str(url).startswith((game_titles.DAT_URL, machine_icons.BASE_URL)):
        return 'file', urllib.parse.unquote(str(url).rsplit('/', 1)[-1])
    return ('covers',)


def of_libmad(*_, **__):
    from . import scummvm_build as build
    there = (build.deps_directory() / build.LIBMAD_FOLDER / '.retrorecomp-sha256').is_file()
    return None if there else ('sources',)


# (module, function, what its call is: (kind, name) or None): each called by its module through its own global name
WATCHED = (('core', 'run_process', of_git), ('scummvm_build', '_run_registered', of_git), ('scummvm_build', '_fetch_libmad', of_libmad),
           ('artwork', '_get', of_box_art), ('cover_sources', '_request', of_service))


def _followed(function, what):
    @wraps(function)
    def followed(*args, **kwargs):
        found = what(*args, **kwargs)
        if found is None:
            return function(*args, **kwargs)
        with transfer(*found):
            return function(*args, **kwargs)
    followed.followed = True
    return followed


def follow() -> None:
    """Stand in front of the functions of WATCHED, once."""
    for module, name, what in WATCHED:
        module = importlib.import_module('.' + module, __package__)
        function = getattr(module, name)
        if getattr(function, 'followed', None) is not True:
            setattr(module, name, _followed(function, what))
