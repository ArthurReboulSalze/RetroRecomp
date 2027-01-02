"""What earlier versions of Retro-Recomp left on the player's disk, removed by itself (1.21).

Once after an update, then every `EVERY` seconds, a packaged installation's window removes, in the background:

    finished    the work folder of a conversion whose game and report are there, and later than it (1.15.6 and before kept the Amiga 1200's)
    failed      the work folder of a failed or stopped conversion, untouched for 30 days
    begun       a removal an earlier session could not end
    engine      the shared engine of a former version, untouched for 30 days
    trace       <machine folder>/datas/reports/<game>/validation/<route>/vdp.csv of the Master System and the Game Gear
    copy        the old copies of the converter's own lists named in `COPIES`, once what replaced them is there

This list is the whole rule: what no line of it names exactly is never looked at, so nothing is ever removed for not being known.
Saves, memory cards, quick states, settings, play records, reports, covers, firmware and the library have no line. The work
folders and the engines are recognised, checked and removed by `build_cleanup`, the rules of Options > Disk space. A link is never
followed, a file with a second name (a hard link) is left, and so is a folder in which the player put his games.

The second copy of the base of paths needs no line: `knowledge_base_archive.settle_local_base` drops it at the next conversion.

`plan` only reads. `remove` checks one piece of it again, and keeps it when anything was written there since. When it runs, and
what it says, is the window's (ui_bridge_options.py). Interface module: in no stamp."""
from __future__ import annotations

from contextlib import nullcontext
from dataclasses import dataclass
from datetime import datetime
import os
from pathlib import Path
import re
import stat
import time

from . import build_cleanup, data_places

DAY = 86400
EVERY = 7 * DAY                 # between two clean-ups of one version
OLD = 30 * DAY                  # a failed conversion, a former engine
# The last file of a finished work folder is older than the game and than its report's own date (0.9 s at least, 175 conversions of a real
# library). A minute for a disk that counts by two seconds or has another clock; a folder written later waits the 30 days.
AFTER_PUBLICATION = 60
STATE = 'clean-up.json'
KINDS = ('finished', 'failed', 'begun', 'engine', 'trace', 'copy')

# (what goes, what replaced it: nothing goes without it), from the data folder.
COPIES = (
    # the list of games as it was before its paths were repaired (1.5.x; written once, read by nothing)
    ('compiled-games.before-path-migration.json', 'settings/compiled-games.json'),
    # the former banks of imported paths, renamed once their games were in the store (imported_store.py, 1.12; kept for one release)
    ('knowledge/imported.json.gz.migrated', 'knowledge/imported/store.json'),
    ('knowledge/imported-observations.json.gz.migrated', 'knowledge/imported/store.json'),
    ('knowledge/shared-cursors.json.migrated', 'knowledge/imported/store.json'),
)
TRACE = 'vdp.csv'
_TRACE_HEAD = b'frame,vram_h,cram_h,reg_h,ram_h,'       # the first line our players write (--vdp-trace)
_SHA = re.compile(r'[0-9a-f]{64}')


@dataclass(frozen=True)
class Piece:
    kind: str
    path: Path
    size: int
    written: float = 0.0
    below: Path | None = None       # a file's: the folder from which no step may be a link
    system: str = ''


# --- what goes ----------------------------------------------------------------------------------------------------------

def _plain_file(path: Path, below: Path):
    """The file's own record when it is a regular file with one name and no step from `below` to it is a link; else None."""
    try:
        steps = path.relative_to(below).parts
        current = below
        for part in ('', *steps[:-1]):
            current = current / part if part else current
            info = os.lstat(build_cleanup._native(current))
            if build_cleanup._link(info) or not stat.S_ISDIR(info.st_mode):
                return None
        info = os.lstat(build_cleanup._native(path))
    except (OSError, ValueError):
        return None
    return info if stat.S_ISREG(info.st_mode) and not build_cleanup._link(info) and info.st_nlink == 1 else None


def _file(kind: str, path: Path, below: Path) -> Piece | None:
    info = _plain_file(path, below)
    return Piece(kind, path, info.st_size, info.st_mtime, below) if info else None


def _trace_written_by_us(path: Path) -> bool:
    try:
        with open(build_cleanup._native(path), 'rb') as file:
            return file.read(len(_TRACE_HEAD)) == _TRACE_HEAD
    except OSError:
        return False


def _traces(games) -> list[Piece]:
    """The traces in the reports of the listed Master System and Game Gear games. The report folder is where the converter makes it,
    <machine folder>/datas/reports/<name>, and its name holds the game's own digest: one the player arranged otherwise is left."""
    found = {}                      # by path: two rows of the list may share a report (a game and its renamed copy)
    for game in games:
        if game.system not in ('sms', 'gg') or not game.report or not _SHA.fullmatch(game.identity or ''):
            continue
        report = Path(game.report)
        folder = report.parent
        if (report.name != 'conversion-report.json' or game.identity[:12] not in folder.name or folder.parent.name != 'reports'
                or folder.parent.parent.name != 'datas' or not report.is_file()):
            continue
        below = folder.parent.parent.parent
        for route in build_cleanup._subfolders(folder / 'validation'):
            piece = _file('trace', folder / 'validation' / route / TRACE, below)
            if piece and piece.written < time.time() - build_cleanup.RECENT_SECONDS and _trace_written_by_us(piece.path):
                found[piece.path] = piece
    return list(found.values())


def _copies(data: Path) -> list[Piece]:
    return [piece for name, replaced_by in COPIES if (data / replaced_by).is_file() and (piece := _file('copy', data / name, data))]


def _converted(game) -> float:
    """When this game was converted: the earlier of its executable's date and its report's own. The first alone is not that of the
    conversion (a cover changed in place, a game restored from a backup are dated again). 0: one is missing, or says nothing."""
    from .report_folders import read_report
    try:
        written = os.stat(game.executable).st_mtime
        said = datetime.fromisoformat((read_report(game.report) or {})['created_utc']) if game.report else None
        return min(written, said.timestamp()) if said is not None and said.tzinfo is not None else 0.0
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        return 0.0


def _finished(project, root: Path, games) -> bool:
    """This folder made a game that is there: the folder carries its ROM's identity, and none of its files was written since its
    conversion. An install made for the two Amigas has a folder for each: its own machine's game says it. An X68000's folder carries
    the machine's identity, which only its report says: it waits the 30 days of the others."""
    key = build_cleanup.classify(build_cleanup._relative(project.path, build_cleanup.build_root(root)))[1]
    made = lambda game: (key in build_cleanup._amiga_folders(game.identity, game.system) if project.system == 'amiga'
                         else build_cleanup._same_rom(project.system, key, game.identity, project.path))
    return any(build_cleanup._system_folder(game.system) == project.system and _SHA.fullmatch(game.identity or '') and made(game)
               and project.written <= _converted(game) + AFTER_PUBLICATION for game in games)


def _holds_games(games, folders, root: Path):
    """Whether a folder of .build holds an executable or a report of a listed game, or a games folder (by its path, and by the one it
    stands for): the folder then stays, whole."""
    build, inside = str(build_cleanup.build_root(root)), set()
    # the folder of each executable, and the `reports` folder of each report: a few for a whole library
    parents = {os.path.dirname(game.executable) for game in games} | {os.path.dirname(os.path.dirname(game.report)) for game in games if game.report}
    for place in {*parents, *map(str, folders)}:
        for path in (os.path.abspath(place), os.path.realpath(place)):
            for base in (build, os.path.realpath(build)):
                parts = build_cleanup._relative(path, Path(base))
                if parts:
                    inside.add(tuple(map(os.path.normcase, parts)))

    def holds(folder: Path) -> bool:
        parts = tuple(map(os.path.normcase, build_cleanup._relative(folder, Path(build))))
        return any(path[:len(parts)] == parts for path in inside)
    return holds


def plan(games, data: Path, root: Path, *, folders=(), cancel=None) -> list[Piece]:
    """Everything that goes now (`folders`: the player's games folders). Reads only; InterruptedError when `cancel` is set meanwhile."""
    now, holds, pieces = time.time(), _holds_games(games, folders, root), []
    for project in build_cleanup.leftover_projects(root, cancel=cancel):
        if project.in_use or holds(project.path):
            continue
        kind = ('begun' if project.system == 'removing' else 'finished' if _finished(project, root, games)
                else 'failed' if project.written < now - OLD else None)
        if kind:
            pieces.append(Piece(kind, project.path, project.size, project.written, system=project.system))
    # (without the work folders in it, which go first and are counted for themselves)
    pieces += [Piece('engine', base.path, base.size - sum(piece.size for piece in pieces if piece.path.is_relative_to(base.path)),
                     base.written, system=base.system)
               for base in build_cleanup.former_bases(OLD, root, cancel=cancel)
               if not holds(base.path) and not _keeps_a_game(base.path, pieces)]
    return pieces + _traces(games) + _copies(Path(data))


def _keeps_a_game(base: Path, pieces) -> bool:
    """A folder of a game stays in this base after the work folders of the plan are gone (a conversion that failed this week)."""
    going = {piece.path for piece in pieces}
    depth = build_cleanup._BASED[base.parent.parent.name]
    levels = [base]
    for _ in range(depth):
        levels = [folder / name for folder in levels for name in build_cleanup._subfolders(folder)]
    build = base.parents[2]
    return any(build_cleanup.classify(build_cleanup._relative(folder, build)) and folder not in going for folder in levels)


def remove(piece: Piece, root: Path, *, gate=nullcontext) -> int | None:
    """The bytes freed, or None when the piece stays: gone already, in use, written since the plan, no longer what it was.
    `gate` is held while a folder leaves its name, and may refuse by raising what is not an OSError."""
    try:
        if piece.kind in ('trace', 'copy'):
            info = _plain_file(piece.path, piece.below)
            if info is None or (info.st_size, info.st_mtime) != (piece.size, piece.written):
                return None
            build_cleanup._unlink(build_cleanup._native(piece.path))
            return piece.size
        if piece.kind == 'engine':
            outcome, size = build_cleanup.remove_base(build_cleanup.Project(piece.path, piece.system, piece.size, False, piece.written), root, gate=gate)
        else:
            outcome, size = build_cleanup._remove(piece.path, build_cleanup.build_root(root), keep_recent=True, written_known=piece.written, gate=gate)
    except (OSError, ValueError):
        return None                 # a folder that stopped part way has its new name: the next clean-up ends it (`begun`)
    return size if outcome == 'removed' else None


# --- when, and what was done --------------------------------------------------------------------------------------------

def may_be_there(root: Path) -> bool:
    """A quick look by the names alone, before the long one that measures: a work folder, or an engine of another version."""
    build = build_cleanup.build_root(root)
    return (any(build_cleanup.classify(parts) for parts in build_cleanup._candidates(build))
            or any(build_cleanup.former_base_names(build)))

def _state(data) -> dict:
    from .compiled_games import read_json
    try:
        return read_json(data_places.file(STATE, data))
    except (OSError, ValueError, RecursionError):
        return {}


def due(version: str, data=None, now: float | None = None) -> bool:
    """Another version than the last clean-up's, or a week since (or a clock that went back)."""
    now, state = time.time() if now is None else now, _state(data)
    at = state.get('at')
    return state.get('version') != version or type(at) not in (int, float) or not 0 <= now - at < EVERY


def first_look(version: str, data=None) -> bool:
    """True once for each version: the window then says that it begins to look."""
    from .library import atomic_json
    state = _state(data)
    if version in (state.get('version'), state.get('looked')):
        return False
    path = data_places.file(STATE, data)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_json(path, {**state, 'schema': 1, 'looked': version})
    except OSError:
        pass                    # said again at the next start
    return True


def remember(version: str, done: dict | None, data=None) -> None:
    """This clean-up is over. `done` (`freed` and the count of each kind) is kept for Options > Disk space until a later one frees
    something."""
    from .library import atomic_json
    path, now, state = data_places.file(STATE, data), time.time(), _state(data)
    last, looked = {**done, 'at': now} if done else state.get('last'), state.get('looked')
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_json(path, {'schema': 1, 'version': version, 'at': now, **({'last': last} if isinstance(last, dict) else {}),
                       **({'looked': looked} if isinstance(looked, str) else {})})


def last(data=None) -> dict | None:
    """The last clean-up that freed something: {'at', 'freed', and a count for each of `KINDS`}; None when there was none."""
    found = _state(data).get('last')
    if not isinstance(found, dict) or any(type(found.get(name, 0)) not in (int, float) for name in ('at', 'freed', *KINDS)):
        return None
    return found


def size_text(size: int, tr) -> str:
    return tr('size_gigabytes', value=f'{size / 1e9:.1f}') if size >= 1e9 else tr('size_megabytes', value=f'{size / 1e6:.1f}')


def words(done: dict, tr) -> str:
    """« 55.4 GB freed: work folders of finished conversions (184), former engines (4). », in the language of `tr`: the same
    sentence for the log and for the page."""
    return tr('leftovers_done', size=size_text(done['freed'], tr), what=', '.join(tr('leftovers_' + kind, count=done[kind]) for kind in KINDS if done.get(kind)))
