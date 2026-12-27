"""Which compiled games are still where the list saw them (F-C1, Arthur, 18 December 2026: a deleted game must not stay there).

A game whose folder answers without its executable left; one whose drive or network share does not answer stays, greyed, until it
does. Nothing is opened: each folder is listed once. The questions are asked place by place (a drive, a share, a mounted disk), each
from a thread of its own (`Presence`): a sleeping NAS keeps nobody waiting, neither the window nor the other drives."""
from __future__ import annotations

import os
from pathlib import Path
import threading

THERE, GONE, AWAY = 'there', 'gone', 'away'
# A place silent for this long is away until it answers: longer than the disks of a NAS take to spin up.
ANSWER_WAIT = 12.0
# Under these, a disk's own folder is there only while it is plugged in: at that depth or the next.
REMOVABLE = {'/media': 2, '/run/media': 2, '/mnt': 1}
# What Linux mounts over a network, whose folders are not asked every few seconds (that would keep a NAS awake).
NETWORK_TYPES = ('nfs', 'cifs', 'smb', 'fuse.', '9p', 'afs', 'ceph', 'glusterfs', 'davfs', 'autofs')


def mounts(table='/proc/self/mounts') -> list:
    """The mounted places of this Linux system, the deepest first: (folder, type)."""
    try:
        lines = Path(table).read_text(encoding='utf-8', errors='surrogateescape').splitlines()
    except OSError:
        return []
    found = [(fields[1].replace('\\040', ' '), fields[2]) for fields in map(str.split, lines) if len(fields) > 2]
    return sorted(found, key=lambda entry: -len(entry[0]))


def under(path, folder) -> bool:
    return folder == '/' or path == folder or path.startswith(folder + '/')


def place(path, mounted=()) -> str:
    """What `path` depends on to be read: its drive, its network share, or the mounted folder it is under."""
    path = str(path)
    if os.name == 'nt':
        return os.path.normcase(os.path.splitdrive(path)[0]) + '\\'
    return next((folder for folder, _ in mounted if under(path, folder)), '/')


def local(where, mounted=()) -> bool:
    """Whether `where` is a disk of this PC: only those are asked every few seconds."""
    if os.name == 'nt':
        if where.startswith('\\\\'):
            return False
        import ctypes
        return ctypes.windll.kernel32.GetDriveTypeW(ctypes.c_wchar_p(where)) == 3       # DRIVE_FIXED
    kind = next((kind for folder, kind in mounted if folder == where), '')
    return not kind.startswith(NETWORK_TYPES)


def unmounted(path, removable=None, table='/etc/fstab') -> bool:
    """Linux: whether `path` belongs on a disk or a share that is not mounted now. Its folder is then missing, or empty, and
    reads like that of a deleted game."""
    path = str(path)
    for root, depth in (REMOVABLE if removable is None else removable).items():
        if not under(path, root):
            continue
        parts = Path(path).relative_to(root).parts[:-1]
        if any(os.path.ismount(os.path.join(root, *parts[:count])) for count in range(1, len(parts) + 1)):
            return False
        for count in range(1, min(depth, len(parts)) + 1):
            try:
                with os.scandir(os.path.join(root, *parts[:count])) as listing:
                    if next(listing, None) is None:
                        return True
            except OSError:
                return True
    try:
        lines = Path(table).read_text(encoding='utf-8', errors='surrogateescape').splitlines()
    except OSError:
        return False
    declared = [fields[1].replace('\\040', ' ') for fields in map(str.split, lines) if len(fields) > 2 and not fields[0].startswith('#')]
    return any(folder != '/' and '/' in folder and under(path, folder) and not os.path.ismount(folder) for folder in declared)


def look(paths) -> dict:
    """{path: THERE, GONE or AWAY}. Each folder is listed once; what a listing leaves out is asked by itself (`gone`: the one rule
    of the list)."""
    from .compiled_games import gone
    found, folders = {}, {}
    for path in paths:
        folder, name = os.path.split(path)
        if folder not in folders:
            try:
                with os.scandir(folder) as listing:
                    folders[folder] = {os.path.normcase(entry.name) for entry in listing}
            except FileNotFoundError:
                folders[folder] = set()
            except OSError:
                folders[folder] = None
        names = folders[folder]
        if names is not None and os.path.normcase(name) in names:
            found[path] = THERE
        elif names is None:
            found[path] = AWAY
        elif gone(path):
            found[path] = GONE
        else:
            found[path] = THERE if os.path.exists(path) else AWAY
    return found


class Presence:
    """Asks the places of a list of games, one thread each, never two at once for one place. `tell(games, answers)` gets the games
    of a place with {executable: answer}; a place still silent after `wait` seconds is told AWAY, then again once it answers."""

    def __init__(self, tell, wait=ANSWER_WAIT):
        self.tell, self.wait = tell, wait
        self.asked = set()
        self.lock = threading.Lock()

    def ask(self, games, only_local=False):
        mounted = mounts() if os.name != 'nt' else ()
        places = {}
        for game in games:
            places.setdefault(place(game.executable, mounted), []).append(game)
        for where, there in places.items():
            if only_local and not local(where, mounted):
                continue
            with self.lock:
                if where in self.asked:
                    continue
                self.asked.add(where)
            threading.Thread(target=self.place_asked, args=(where, there), daemon=True, name='retro-recomp-presence').start()

    def place_asked(self, where, games):
        from .game_logs import swallowed
        answered = threading.Event()
        turn = threading.Lock()

        def silent():
            with turn:
                if not answered.is_set():
                    self.tell(games, {game.executable: AWAY for game in games})
        late = threading.Timer(self.wait, silent)
        late.daemon = True
        late.start()
        try:
            answers = look([game.executable for game in games])
            with turn:
                answered.set()
            self.tell(games, answers)
        except Exception as error:
            swallowed('games presence', error)
        finally:
            answered.set()
            late.cancel()
            with self.lock:
                self.asked.discard(where)
