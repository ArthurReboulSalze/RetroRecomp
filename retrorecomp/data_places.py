"""Where each loose file of the converter's own data folder is kept, and the one move that put them there (1.20.0).

Until 1.15.6 about fifty files lay at the root of `datas`: the settings, the account, the queue, the podium's portraits. They now have
three places, `settings`, `online` (with `portraits` and `frames` in it), and the folders that already existed keep theirs. Every module
asks `file` for its path; gui/src/local.rs reads two of them before the converter is there and follows the same rule
(tests/test_data_places.py compares the two).

One rule says which copy lives, with nothing remembered: the new place when the file is there, else the root when it is still there, else
the new place. A file that would not move (held by another program, a read-only folder, a link) is so read and written where it is, and
`settle` tries again at the next start; an interrupted move goes on from where it stopped. Nothing is ever written over: with a file in
both places the new one is used, the old one stays and the log says so.

This is the converter's folder only, never the `datas` beside the games. A module that only locates: in no stamp.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import errno
import os
from pathlib import Path
import re
import time

SETTINGS, ONLINE, PORTRAITS, FRAMES = 'settings', 'online', 'online/portraits', 'online/frames'
ROOT = ''

PLACES = {
    # what the player chose, and what the converter remembers of this PC's games and files
    'Retro-Recomp.json': SETTINGS,
    'compiled-games.json': SETTINGS,
    'credits-player.json': SETTINGS,
    'disc-digests.json': SETTINGS,
    'disc-identities.json': SETTINGS,
    'front-end.json': SETTINGS,
    'front-end-other.json': SETTINGS,
    'game-folders.json': SETTINGS,
    'game-names.json': SETTINGS,
    'gun-games.json': SETTINGS,
    'phones.json': SETTINGS,
    'queue.json': SETTINGS,
    'rom-index.json': SETTINGS,
    'take-back-failed.json': SETTINGS,
    'window-start.json': SETTINGS,
    # the account and what the site gave
    'account.json': ONLINE,
    'account-claims.json': ONLINE,
    'account-converted.json': ONLINE,
    'account-player.json': ONLINE,
    'reports-sent.json': ONLINE,
    'shared-explored.json': ONLINE,
    'shop-catalog.json': ONLINE,
    'account-avatar.webp': PORTRAITS,
    # These two stay at the root: the module that reads and writes each is hashed by its machines' stamps, and moving a file is no
    # reason to convert a game again. The day such a module changes for another reason, its file gets a place here.
    'cover-sources.json': ROOT,         # cover_settings.py: every machine's host stamp
    'cdi-video.json': ROOT,             # cdi.py: the Philips CD-i's game stamp
}
# Files whose names are made: how they begin, how they may end ('': a picture named by the site, its temporary file included), their place.
FAMILIES = (
    ('board-portrait-', ('',), PORTRAITS),
    ('shop-frame-', ('',), FRAMES),
    ('shared-board-', ('.json',), ONLINE),
)
# A damaged file its module put aside, beside the file it was: the player's, moved with it (queue_state.set_aside, game_names._aside,
# other_programs.Programs._put_aside).
_ASIDE = re.compile(r'queue-\d{8}-\d{6}\..+|game-names\.json\.bad\d*|front-end-other\.unreadable-\d{8}-\d{6}(?:-\d+)?\.json')

# How long a file held by another program is asked for again, and for all of them together: a start never waits longer.
RETRIES = (0.05, 0.1, 0.2)
PATIENCE = 1.0


def place(name: str) -> str | None:
    """The folder of a file of the data folder, by its name ('' for the root); None when it is not one of ours."""
    if name in PLACES:
        return PLACES[name]
    for start, ends, folder in FAMILIES:
        if name.startswith(start) and name.endswith(ends):
            return folder
    return SETTINGS if _ASIDE.fullmatch(name) else None


def _there(path) -> bool:
    """The name exists, whatever it is and even when it cannot be read: a file that is there is never taken for a missing one."""
    try:
        os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError:
        return True
    return True


def file(name: str, data=None) -> Path:
    """Where this file is read and written now, in the data folder `data` (the converter's own by default). A name that has no place is
    refused: add it to PLACES."""
    if data is None:
        from .paths import data_directory
        data = data_directory()
    data, folder = Path(data), place(name)
    if folder is None:
        raise KeyError(f'{name}: no place in the data folder (data_places.PLACES)')
    new = data / folder / name
    if not folder or _there(new):
        return new
    old = data / name
    return old if _there(old) else new


def data_of(path) -> Path:
    """The data folder a file of `file` is in, whichever of its two places it has."""
    path = Path(path)
    folder = place(path.name)
    parts = folder.split('/') if folder else []
    if parts and [part.casefold() for part in path.parent.parts[-len(parts):]] == parts:
        return path.parents[len(parts)]
    return path.parent


def beside(path, name: str) -> Path:
    """Another file of the same data folder as `path`."""
    return file(name, data_of(path))


def family(start: str, data=None) -> list[Path]:
    """Every file there whose name begins so (a cache of pictures), in its place and any left at the root, a temporary one included."""
    if data is None:
        from .paths import data_directory
        data = data_directory()
    folder = next(where for begins, _, where in FAMILIES if begins == start)
    return [path for place_ in (Path(data) / folder, Path(data)) for path in place_.glob(start + '*')]


def remove(name: str, data=None) -> None:
    """Delete this file for good (a sign-out), from both places: a copy left at the root would be taken for the living one next."""
    new = file(name, data)
    data = data_of(new)
    for path in {data / (place(name) or '') / name, data / name}:
        path.unlink(missing_ok=True)


# --- the move -----------------------------------------------------------------------------------------------------------

@dataclass
class Report:
    """What `settle` did, by file name."""
    moved: list = field(default_factory=list)
    held: list = field(default_factory=list)            # (name, why): not moved, used where it is
    double: list = field(default_factory=list)          # in both places: the one at the root is not used
    waiting: bool = False                               # another converter of this folder is open: nothing was touched

    def done(self) -> list[str]:
        """What a command says: what this start changed. The rest can last, and is for the log and `doctor`, not for every command."""
        count = len(self.moved)
        return [f'Data folder tidied: {count} file{"s" if count > 1 else ""} moved into settings and online.'] if count else []

    def lines(self) -> list[str]:
        """For the window's log, in English as all of it."""
        found = self.done()
        found += [f'{name} could not be moved to {place(name)} ({why}). It is used where it is; the next start tries again.'
                  for name, why in self.held]
        found += [f'{name} is in the data folder twice. The one in {place(name)} is used; the older one, at the root, is left there unused.'
                  for name in self.double]
        return found


def loose(data) -> list[str]:
    """The files still at the root of `data` that have a place elsewhere."""
    try:
        with os.scandir(data) as entries:
            return sorted(entry.name for entry in entries if place(entry.name) and not entry.is_dir(follow_symlinks=False))
    except OSError:
        return []


def _why(error: OSError) -> str:
    """In words of ours: the system's are in its own language."""
    if getattr(error, 'winerror', None) in (32, 33):
        return 'another program holds it'
    return {errno.EACCES: 'access refused', errno.EPERM: 'access refused', errno.EROFS: 'read-only',
            errno.EXDEV: 'another disk'}.get(error.errno) or errno.errorcode.get(error.errno, type(error).__name__)


def _move(old: Path, new: Path, deadline: float) -> str:
    """'' once `old` is at `new`, 'gone' when another start took it meanwhile, 'double', else why it stays."""
    if old.is_symlink():
        return 'a link'                 # what it points to may be written relative to its folder
    for wait in (*RETRIES, None):
        if _there(new):
            return 'double' if _there(old) else 'gone'
        try:
            new.parent.mkdir(parents=True, exist_ok=True)
            os.rename(old, new)
            return ''
        except FileNotFoundError:
            if not _there(old):
                return 'gone'
            return 'its folder cannot be made'
        except OSError as error:
            if getattr(error, 'winerror', None) not in (5, 32, 33) or wait is None or time.monotonic() + wait > deadline:
                return _why(error)
            time.sleep(wait)
    return ''


def settle(data) -> Report:
    """Move every loose file of `data` to its place, each by one rename on the same disk. Nothing is written over, read or created but the
    folders; a file that does not move is left whole. Two starts at the same moment share the work."""
    data, report = Path(data), Report()
    deadline = time.monotonic() + PATIENCE
    for name in loose(data):
        why = _move(data / name, data / place(name) / name, deadline)
        if not why:
            report.moved.append(name)
        elif why == 'double':
            report.double.append(name)
        elif why != 'gone':
            report.held.append((name, why))
    return report


def at_start() -> Report:
    """`settle` for the converter's data folder, called by each program that starts (the window's services, the command line) before it
    reads or writes anything there. Not while another converter of this installation is open: it may be an older one, which knows the
    root only, and would find its settings gone."""
    from .paths import data_directory, real_data_directory
    data = data_directory()
    if not loose(data):
        return Report()
    if data == real_data_directory():
        from .window import another_open
        if another_open():
            return Report(waiting=True)
    return settle(data)
