"""The bundles already made (« Coffret », docs/BUNDLES.md), for the window's list: found beside the games, renamed, deleted.
Making one is bundle.py's.

A bundle is a game executable of the player. Only two things ever take its place: a bundle the player makes under its name after
the window said so, and its own renaming; and only « Delete bundle… » removes one, with its folder in `datas/bundles`. The single
games it was made of, their reports, their saves and their settings are never touched here.

Its name is its file's. « Rename » therefore renames the file, and the name its manifest holds (the screen of covers shows it) with
its folder (last game played, stored copies): a name changed in the list alone would leave the old one on the file, where the next
bundle made under that name would replace it.

An interface module (stamp_inputs.INTERFACE_MODULES): no game, host or build stamp hashes it."""
from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import shutil
import tempfile

from . import bundle_format
from .bundle import BundleRefused, file_name, folder_name, launcher_check
from .bundle_format import BundleError


@dataclass
class BundleFile:
    """One bundle as the list shows it. `executable`, `system`, `target`, `status` and `key` read like a compiled game's."""
    executable: str
    system: str
    folder: str                                     # its folder in datas/bundles, as its manifest names it
    version: str = ''                               # the converter that assembled it
    target: str = ''
    games: list = field(default_factory=list)       # (the dump's SHA-256, the title), in the bundle's order
    size: int = 0
    modified: int = 0
    status: str = 'bundle'                          # 'missing': its drive is away

    @property
    def key(self) -> str:
        return os.path.normcase(os.path.abspath(self.executable))

    @property
    def title(self) -> str:
        name = Path(self.executable).name
        return name[:-4] if name.lower().endswith('.exe') else name

    @property
    def data(self) -> Path:
        return Path(self.executable).parent / 'datas' / 'bundles' / self.folder

    def titles(self) -> list:
        return [title for _, title in self.games]


# --- finding them -----------------------------------------------------------------------------------------------------------

def game_folders(games, roots) -> list:
    """Where bundles may be: the folders of the listed games, the games folders and the folders directly under them (a bundle
    whose single games were all deleted is still found there)."""
    found = {}
    for folder in {os.path.dirname(game.executable) for game in games if game.status != 'missing'}:
        found.setdefault(os.path.normcase(folder), Path(folder))
    for root in roots:
        try:
            with os.scandir(root) as entries:
                below = [entry.path for entry in entries if entry.is_dir(follow_symlinks=False)]
        except OSError:
            continue
        for folder in (str(root), *below):
            found.setdefault(os.path.normcase(folder), Path(folder))
    return list(found.values())


class Finder:
    """Finds the bundles of a list of folders. A folder without `datas/bundles` holds none (a bundle makes it, and makes it again
    when it is played); a file already read, unchanged, is not opened again."""

    def __init__(self):
        self.read = {}                              # path -> ((size, date), its BundleFile or None)

    def look(self, folders, known=(), games=()) -> dict:
        """{key: BundleFile}. `games`: the list's rows, whose executables are not opened while they are the files it read. One of `known` that is not there now stays, « missing », while its drive cannot be read
        (compiled_games.gone: the games' own rule)."""
        from .compiled_games import gone
        found = {}
        listed = {game.key: (game.size, game.modified) for game in games if game.modified}
        for folder in folders:
            for bundle in self.folder(Path(folder), listed):
                found.setdefault(bundle.key, bundle)
        for bundle in known:
            if bundle.key not in found and not gone(bundle.executable):
                bundle.status = 'missing'
                found[bundle.key] = bundle
        return found

    def folder(self, folder: Path, listed=None) -> list:
        from .compiled_games import NOT_GAMES
        try:
            if not (folder / 'datas' / 'bundles').is_dir():
                return []
            with os.scandir(folder) as entries:
                files = [(entry.path, entry.stat(follow_symlinks=False)) for entry in entries
                         if entry.is_file(follow_symlinks=False) and not entry.name.lower().endswith(NOT_GAMES)]
        except OSError:
            return []
        found = []
        for path, info in files:
            mark = (info.st_size, info.st_mtime_ns)
            if listed and listed.get(os.path.normcase(os.path.abspath(path))) == mark:
                continue
            kept = self.read.get(path)
            if kept is None or kept[0] != mark:
                kept = self.read[path] = (mark, describe(path, info))
            if kept[1] is not None:
                kept[1].status = 'bundle'
                found.append(kept[1])
        return found


def describe(path, info) -> BundleFile | None:
    """The bundle of one file, from its manifest (two small reads); None for anything else, a damaged one included."""
    if not bundle_format.is_bundle(path):
        return None
    bundle = bundle_format.read(path)
    if bundle is None:
        return None
    return BundleFile(str(path), bundle.system, bundle.folder, bundle.manifest['converter'], bundle.manifest['target'],
                      [(game.id, game.title) for game in bundle.games], info.st_size, info.st_mtime_ns)


# --- its name ---------------------------------------------------------------------------------------------------------------

def name_state(folder, name: str) -> str:
    """What giving `name` to a new bundle of `folder` meets: '' (free), 'bundle_replaces' (a bundle has it), 'bundle_name_taken'
    (another file has it) or 'bundle_name_bad'."""
    try:
        target = Path(folder) / file_name(name)
    except BundleRefused as refusal:
        return refusal.reason
    if not target.exists():
        return ''
    return 'bundle_replaces' if bundle_format.is_bundle(target) else 'bundle_name_taken'


def free_name(folder, wanted: str) -> str:
    """`wanted`, or `wanted` 2, 3… : the first name no file of `folder` has. A bundle is never replaced by a name nobody typed."""
    number, name = 1, wanted
    while name_state(folder, name):
        number += 1
        if number > 999:
            return wanted
        name = f'{wanted} {number}'
    return name


def is_open(data: Path) -> bool:
    """Whether a launcher plays the bundle whose folder is `data`: it holds `launcher.lock` until it ends (bundle_launcher.c)."""
    lock = Path(data) / 'launcher.lock'
    if not lock.is_file():
        return False
    try:
        with open(lock, 'r+b') as stream:
            if os.name != 'nt':
                import fcntl
                fcntl.lockf(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return False
    except OSError:
        return True


def rename(bundle: BundleFile, name: str, others=(), check: bool | None = None) -> Path:
    """Give `bundle` the name `name`: its file, the name in its manifest and its folder in `datas/bundles`. Its games, their
    covers and its icon stay byte for byte. Refused (BundleRefused) while it is open and when any file has that name. `others`:
    the bundles listed beside it (a copy made by hand shares its folder, which then stays for it). `check` runs the staged file
    with --bundle-check first (default: when this system can run it). The file's new path."""
    from .platforms import target_id
    source = Path(bundle.executable)
    suffix = source.suffix if source.suffix.lower() == '.exe' else ''
    wanted = file_name(name)
    stem = wanted[:-4] if wanted.lower().endswith('.exe') else wanted
    target = source.with_name(stem + suffix)
    if target.name == source.name:
        return source
    same = os.path.normcase(target.name) == os.path.normcase(source.name)       # only its capitals change
    if not same and target.exists():
        raise BundleRefused('bundle_name_used', str(target))
    if is_open(bundle.data):
        raise BundleRefused('bundle_busy', str(source))
    folder = folder_name(stem)
    place = source.parent / 'datas' / 'bundles'
    try:
        place.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(prefix='.staging-', dir=place))
    except OSError as error:
        raise BundleRefused('bundle_write_failed', str(error)) from error
    try:
        staged = work / ('bundle-staged' + suffix)
        try:
            bundle_format.renamed(source, staged, stem, folder)
            shutil.copymode(source, staged)
        except BundleError as error:
            raise BundleRefused('bundle_check_failed', str(error)) from error
        except OSError as error:
            raise BundleRefused('bundle_write_failed', str(error)) from error
        if bundle.target == target_id() if check is None else check:
            launcher_check(staged)
        if is_open(bundle.data):                    # started while the copy was written and checked, the long part
            raise BundleRefused('bundle_busy', str(source))
        try:
            os.replace(staged, source if same else target)
            if same:
                os.rename(source, target)
            else:
                try:
                    source.unlink()
                except OSError:
                    target.unlink()                 # the old file is held: it stays, under its name
                    raise
        except PermissionError as error:
            raise BundleRefused('bundle_busy', str(source)) from error
        except OSError as error:
            raise BundleRefused('bundle_write_failed', str(error)) from error
        move_data(bundle, place / folder, target.name, others)
        return target
    finally:
        shutil.rmtree(work, ignore_errors=True)


def move_data(bundle: BundleFile, to: Path, executable: str, others) -> None:
    """The folder of a bundle just renamed follows it, `bundle.json` with the new name. Nothing there is a save, and the launcher
    writes again what it misses: a trouble costs the last game played, never the rename."""
    from .game_logs import swallowed
    from .library import atomic_json
    data = bundle.data
    try:
        if data.is_dir() and os.path.normcase(data) != os.path.normcase(to):
            shared = any(other.key != bundle.key and os.path.normcase(other.data) == os.path.normcase(data) for other in others)
            if shared or to.exists():
                shutil.copytree(data, to, dirs_exist_ok=True)
                if not shared:
                    shutil.rmtree(data)
            else:
                os.rename(data, to)
        record = to / 'bundle.json'
        if record.is_file():
            kept = json.loads(record.read_text(encoding='utf-8'))
            made = bundle_format.read(to.parents[2] / executable)
            if isinstance(kept, dict) and made is not None:
                atomic_json(record, {**kept, 'bundle': executable, 'manifest': made.manifest})
    except (OSError, ValueError) as error:
        swallowed('bundle folder', error)


# --- deleting one -----------------------------------------------------------------------------------------------------------

def removal(bundle: BundleFile, roots, others=()):
    """What deleting `bundle` removes (game_removal.Plan): its file and its folder in `datas/bundles`, which a copy of it made by
    hand keeps. Refused when the file is not a bundle or lies outside the output folders."""
    from .game_removal import Plan, Refused, inside, trash_available
    roots = [Path(root).resolve() for root in roots if root]
    executable = Path(bundle.executable)
    if not inside(executable, roots):
        raise Refused('outside the output folders')
    if not bundle_format.is_bundle(executable):
        raise Refused('not a bundle')
    plan = Plan(bundle, files=[executable])
    data = bundle.data
    shared = any(other.key != bundle.key and os.path.normcase(other.data) == os.path.normcase(data) for other in others)
    if data.is_dir() and not data.is_symlink() and inside(data, roots) and not shared:
        plan.files.append(data)
    plan.trash = trash_available(*plan.files)
    return plan


def holding(bundles, game) -> list:
    """The names of the bundles beside `game` that hold it: they use its saves."""
    folder = os.path.normcase(os.path.dirname(os.path.abspath(game.executable)))
    return [bundle.title for bundle in bundles
            if os.path.dirname(bundle.key) == folder and any(identity == game.identity for identity, _ in bundle.games)]
