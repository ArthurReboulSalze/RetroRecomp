"""Where each loose file of the converter's own data folder is kept, and the one move that put them there (1.20.0).

Until 1.15.6 about fifty files lay at the root of `datas`: the settings, the account, the queue, the podium's portraits. They now have
three places, `settings`, `online` (with `portraits` and `frames` in it), and the folders that already existed keep theirs. Every module
asks `file` for its path; gui/src/local.rs reads two of them before the converter is there and follows the same rule
(tests/test_data_places.py compares the two).

One rule says which copy lives, with nothing remembered: the new place when the file is there, else the root when it is still there, else
the new place. A file that would not move (held by another program, a read-only folder, a link) is so read and written where it is, and
`settle` tries again at the next start; an interrupted move goes on from where it stopped. Nothing is ever written over: with a file in
both places the new one is used, the one at the root stays and the log says so.

This is the converter's folder only, never the `datas` beside the games. A module that only locates: in no stamp.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import errno
import json
import os
from pathlib import Path
import re
import sys
import time

SETTINGS, ONLINE, PORTRAITS, FRAMES = 'settings', 'online', 'online/portraits', 'online/frames'
ROOT = ''
SAID = 'data-folder.json'           # what the log last said of files that do not move (Report.news)

PLACES = {
    # what the player chose, and what the converter remembers of this PC's games and files
    'Retro-Recomp.json': SETTINGS,
    'clean-up.json': SETTINGS,
    'compiled-games.json': SETTINGS,
    'credits-player.json': SETTINGS,
    SAID: SETTINGS,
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
    """The data folder of a list given by its path (a test's, a tool's), whichever of its two places it has. Never for the converter's own
    folder, which is known: this goes by the names alone."""
    path = Path(path)
    folder = place(path.name)
    parts = folder.split('/') if folder else []
    if parts and [part.casefold() for part in path.parent.parts[-len(parts):]] == parts:
        return path.parents[len(parts)]
    return path.parent


def now(path) -> Path:
    """Where a file is whose path was asked for a while ago: another start may have moved it since."""
    path = Path(path)
    moved = path.parent / (place(path.name) or '') / path.name
    return moved if _there(moved) else path


class Kept:
    """The path an object keeps of its file, asked again at each use (`now`): what a long session writes is never left where the next
    start no longer reads."""

    def __set_name__(self, owner, name):
        self.slot = '_' + name

    def __get__(self, holder, owner=None):
        return self if holder is None else now(holder.__dict__[self.slot])

    def __set__(self, holder, path):
        holder.__dict__[self.slot] = Path(path)


def family(start: str, data=None) -> list[Path]:
    """Every file there whose name begins so (a cache of pictures), in its place and any left at the root, a temporary one included."""
    if data is None:
        from .paths import data_directory
        data = data_directory()
    folder = next(where for begins, _, where in FAMILIES if begins == start)
    return [path for place_ in (Path(data) / folder, Path(data)) for path in place_.glob(start + '*')]


def remove(name: str, data=None) -> None:
    """Delete this file for good (a sign-out), from both places: a copy left at the root would be taken for the living one next."""
    if data is None:
        from .paths import data_directory
        data = data_directory()
    for path in dict.fromkeys((Path(data) / place(name) / name, Path(data) / name)):
        path.unlink(missing_ok=True)


# --- the move -----------------------------------------------------------------------------------------------------------

@dataclass
class Report:
    """What `settle` did, by file name."""
    moved: list = field(default_factory=list)
    held: list = field(default_factory=list)            # (name, why): not moved, used where it is
    double: dict = field(default_factory=dict)          # in both places, the one at the root not used: {name: its size and date}
    newer: list = field(default_factory=list)           # of these, the ones whose copy at the root is the more recent
    waiting: int = 0                                    # another converter seems open: nothing was touched; the port it answers on

    def done(self) -> list[str]:
        """What a command says: what this start changed. The rest can last, and is for the log and `doctor`, not for every command."""
        count = len(self.moved)
        return [f'Data folder tidied: {count} file{"s" if count > 1 else ""} moved into settings and online.'] if count else []

    def lines(self) -> list[str]:
        """For the window's log, in English as all of it: one line for each thing to know, whatever the number of files."""
        found = self.done()
        reasons = {}
        for name, why in self.held:
            reasons.setdefault(why, []).append(name)
        found += [f'Not moved yet in the data folder ({why}): {", ".join(names)}. Used where they are; the next start tries again.'
                  for why, names in reasons.items()]
        if self.double:
            newer = f' More recent at the root: {", ".join(self.newer)} (an older Retro-Recomp wrote there since).' if self.newer else ''
            found.append(f'Twice in the data folder: {", ".join(self.double)}. The copies in settings and online are used. Those at the root '
                         f'are not: they stay, and can be deleted.{newer}')
        if self.waiting:
            found.append('The data folder was not tidied this time; its files are used where they are. Another Retro-Recomp of this folder '
                         f'seems open, or another program uses its port ({self.waiting}). The next start tries again.')
        return found

    def news(self, data) -> list[str]:
        """`lines`, without what the log said at an earlier start and that has not changed since: a copy left at the root may stay for ever."""
        from .library import atomic_json
        path, lasting = file(SAID, data), {'held': sorted(map(list, self.held)), 'double': self.double, 'waiting': self.waiting}
        try:
            said = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError, RecursionError):
            said = None
        if said == lasting:
            return self.done()
        try:
            if any(lasting.values()):
                path.parent.mkdir(parents=True, exist_ok=True)
                atomic_json(path, lasting)
            elif said is not None:
                path.unlink(missing_ok=True)
        except OSError:
            pass                    # said again next time
        return self.lines()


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
    code = error.errno
    return {errno.EACCES: 'access refused', errno.EPERM: 'access refused', errno.EROFS: 'read-only', errno.EXDEV: 'another disk',
            errno.ENOSPC: 'the disk is full', errno.EEXIST: 'its folder cannot be made', errno.ENOTDIR: 'its folder cannot be made',
            }.get(code) or f'the system refused it, {errno.errorcode.get(code, code)}'


def _rename(old: Path, new: Path) -> None:
    """Rename and never replace: FileExistsError when `new` is there. Windows' own does that; Linux has a call for it, which a few file
    systems do not know. There, and on macOS, `_move` has just looked."""
    if sys.platform.startswith('linux'):
        import ctypes
        call = getattr(ctypes.CDLL(None, use_errno=True), 'renameat2', None)
        if call is not None:
            call.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
            here, no_replace = -100, 1              # AT_FDCWD, RENAME_NOREPLACE
            if call(here, os.fsencode(old), here, os.fsencode(new), no_replace) == 0:
                return
            code = ctypes.get_errno()
            if code not in (errno.EINVAL, errno.ENOSYS, errno.EOPNOTSUPP, errno.EPERM):        # EPERM: a sandbox that refuses the call
                raise OSError(code, os.strerror(code), str(old))
    os.rename(old, new)


def _move(old: Path, new: Path, deadline: float) -> str:
    """'' once `old` is at `new`, 'gone' when another start took it meanwhile, 'double', else why it stays. On Windows two starts that
    move one file at the same moment may both have '': it was moved once."""
    if _there(new):
        return 'double' if _there(old) else 'gone'
    if old.is_symlink():
        return 'a link'                 # what it points to may be written relative to its folder
    try:
        new.parent.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        return _why(error)
    for wait in (*RETRIES, None):
        try:
            _rename(old, new)
            break
        except (FileExistsError, FileNotFoundError):
            return 'gone' if not _there(old) else 'double' if _there(new) else 'its folder cannot be made'
        except OSError as error:
            if getattr(error, 'winerror', None) not in (5, 32, 33) or wait is None or time.monotonic() + wait > deadline:
                return _why(error)
            time.sleep(wait)
    return ''


def settle(data) -> Report:
    """Move every loose file of `data` to its place, each by one rename on the same disk. Nothing is written over, read or created but the
    folders; a file that does not move is left whole. Starts at the same moment share the work."""
    data, report = Path(data), Report()
    deadline = time.monotonic() + PATIENCE
    for name in loose(data):
        old, new = data / name, data / place(name) / name
        why = _move(old, new, deadline)
        if not why:
            report.moved.append(name)
        elif why == 'double':
            try:
                left, used = old.stat(), new.stat()
            except OSError:
                continue
            report.double[name] = [left.st_size, left.st_mtime_ns]
            if left.st_mtime_ns > used.st_mtime_ns:
                report.newer.append(name)
        elif why != 'gone':
            report.held.append((name, why))
    return report


def at_start() -> Report:
    """`settle` for the converter's data folder, called by each program that starts (the window's services, the command line) before it
    reads or writes anything there. Not while another converter of this installation is open, nor when that is in doubt, whatever folder
    RETRO_RECOMP_DATA_DIR names: it may be an older one, which knows the root only and would find its settings gone. Two installations, or
    two computers, that share one data folder do not see each other."""
    from .paths import data_directory, running_tests
    data = data_directory()
    names = loose(data)
    if not names:
        return Report()
    # a copy left at the root for ever asks nobody: on a computer whose port is reserved the answer takes two seconds
    if not running_tests() and any(not _there(data / place(name) / name) and not (data / name).is_symlink() for name in names):
        from .window import another_open, instance_token
        if another_open():
            return Report(waiting=instance_token()[1])
    return settle(data)
