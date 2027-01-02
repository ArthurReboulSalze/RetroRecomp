"""Persistent, private inventory of generated games. Never executes scanned files.

Inventory is presentation metadata, not compilation knowledge or qualification.
Saved feedback remains bounded and every regeneration retains the normal gates.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import time
from threading import Event, Lock

from .bundle_format import is_bundle
from . import data_places, machine_cores
from .machine_cores import no_session
from .paths import data_directory, games_root, preferred_games_root, feedback_search_paths
from .systems import available_profiles, get_profile
PROFILES = available_profiles()
from .library import atomic_json
from . import game_titles
from .scan_progress import ScanProgress
from .report_folders import MAX_REPORT, read_bounded
from .report_schema import OTHER_ROLES
from . import __version__

SHA = re.compile('[0-9a-f]{64}')
MAX_JSON = MAX_REPORT
MAX_GAMES = 50000
MAX_LEFT = 2000
SKIP = {'.git', '.build', '.deps', '__pycache__', 'uninstall', 'datas', 'artwork', 'boxart', 'boxarts', 'cache', 'states', 'media'}
STATUSES = {'no_hints','new_hints','fallback','chip','covered','missing','changed','unreadable','unverified','unknown_core'}


def read_json(path, limit=MAX_JSON):
    raw = read_bounded(path, limit)
    if raw is None:
        raise ValueError('Metadata file is too large.')
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError('Invalid metadata.')
    return value


def linked(path):
    try:
        return path.is_symlink() or bool(getattr(path.lstat(), 'st_file_attributes', 0) & 0x400)
    except OSError:
        return True


@dataclass
class Game:
    executable: str
    system: str
    identity: str
    title: str
    report: str = ''
    version: str = ''
    target: str = ''
    source: str = ''
    status: str = 'no_hints'
    hints: int = 0
    tested_fallback: bool = False
    # Only the cartridge's own chip ran interpreted (CX4, Super FX, SA-1: by design); None: not read from the report yet.
    tested_chip: bool | None = None
    size: int = 0
    modified: int = 0
    digest: str = ''
    feedback_error: bool = False
    receipt_hash: str = ''
    favorite: bool = False
    # Sizes and dates of the files this row depends on (see watch_signature).
    watch: str = ''
    # The deepest scan level a discovery of this export completed (report_level):
    # standard, extended or thorough; '' until its report is read.
    level: str = ''
    # The newest converter version that would leave this export as it is (compatibility.py: its console's role
    # stamps did not move since `version`); '' when none. `version` stays the one it was made with.
    compatible: str = ''
    # « Custom settings » is ticked for this export (game_profiles.py, HOST_KIT.md D36): Retro-Recomp's launches then start it on
    # its profile. Per executable, kept with the favourite; written to the file only when True, so a library without it reads
    # in the release before.
    custom_settings: bool = False
    # Its report was rebuilt by the scan from the executable alone (rebuild_report: the exe had been copied without its
    # `datas/reports` folder): what was not read from the exe stays unknown. Written to the file only when True, like
    # custom_settings.
    rebuilt: bool = False
    # Hardware the report says the game needs and is not emulated (its `missing_hardware`). Written only when it names some.
    missing_hardware: list | None = None
    # Its report says it plays no match though its machine does (no_session). Written only when True.
    no_session: bool = False
    # The core the game was made with, where it is neither the machine's primary one nor its only one (machine_cores.row_core): the list names that one too
    # (Inventory.core_name). Written only when there is something to say, so that a library reads in the release before.
    core: str = ''

    @property
    def key(self):
        return os.path.normcase(os.path.abspath(self.executable))

    @property
    def reportless(self):
        """« Report missing »: an executable listed from the ROM identity it embeds, with no conversion report beside it
        (only the exe was copied or moved, 29 November 2026). Its scan level, interpreter share, version and upgrade are
        unknown and the multiplayer lobby cannot compare it; Delete game proves it from its marker alone. Read from
        `report`, never saved: an inventory with such rows reads in the release before."""
        return not self.report


def base_key(game) -> str:
    """How the shared base names this game: 'system:identity', except Neo Geo,
    named by cartridge and BIOS together, which only its report holds."""
    if game.system == 'ng' and game.report:
        from .knowledge_exchange import report_game_key
        identity = report_game_key(game.report)[0]
        if identity:
            return f'ng:{identity}'
    return f'{game.system}:{game.identity}'


class Inventory:
    path = data_places.Kept()

    def __init__(self, path=None, *, base=None):
        # The folder the paths of the list start from is the data folder's, never what the file or its own folder is a link to.
        data = data_places.data_of(path) if path else data_directory()
        self.directory = data.resolve()
        self.path = self.directory / Path(path).relative_to(data) if path else data_places.file('compiled-games.json', self.directory)
        self.base = (Path(base).resolve() if base is not None else
            self.directory.parent if self.directory.name.casefold() == 'datas' else self.directory)
        self.games = {}
        self.roots = []
        # What the player had set on a game that left the list because its files did (`leave`), by its key: given back if it returns.
        self.left = {}
        # The cores each machine declared when its rows were read (machine_cores.declared_ids): a row read before a machine had this choice names
        # none, whatever its report says, and no file of it changed since. `refresh_changed` reads those reports once more.
        self.cores = {}
        self.lock = Lock()
        self.relocation_pending = False
        try:
            data = read_json(self.path)
            cores = data.get('cores')
            self.cores = {system: ids for system, ids in cores.items() if isinstance(ids, str)} if isinstance(cores, dict) else {}
            if data.get('schema') != 1 or not isinstance(data.get('games'), list):
                return
            previous = data.get('base')
            previous = Path(previous) if isinstance(previous, str) and Path(previous).is_absolute() else None
            # Paths are rebased while loading, so a collection copied or moved with its converter folder opens right;
            # the rebased inventory is saved once by relocate(). An inventory that records no base (written by a
            # release before 1.6.0) is read as it is: its paths are not guessed.
            self.relocation_pending = bool(data['games']) and previous is not None and previous != self.base
            for raw in data['games'][:MAX_GAMES]:
                try:
                    game = Game(**raw)
                    get_profile(game.system)
                    if (SHA.fullmatch(game.identity) and Path(game.executable).is_absolute()
                            and game.status in STATUSES and type(game.hints) is int and game.hints >= 0
                            and type(game.favorite) is bool and type(game.custom_settings) is bool
                            and type(game.rebuilt) is bool and type(game.no_session) is bool
                            and all(isinstance(getattr(game,key),str) for key in
                                    ('title','report','version','target','source','digest','level','compatible','core'))):
                        if previous is not None:
                            for field in ('executable', 'report', 'source'):
                                setattr(game, field, _rebase(getattr(game, field), previous, self.base))
                        old = self.games.get(game.key)
                        if old and (old.system, old.identity) == (game.system, game.identity):
                            game.favorite |= old.favorite
                            game.source = game.source or old.source
                        self.games[game.key] = game
                except (TypeError, ValueError, KeyError):
                    continue
            left = data.get('left')
            self.left = {key: {'system': kept['system'], 'identity': kept['identity'], 'favorite': kept.get('favorite') is True,
                               'custom_settings': kept.get('custom_settings') is True}
                         for key, kept in list(left.items() if isinstance(left, dict) else ())[-MAX_LEFT:]
                         if isinstance(kept, dict) and isinstance(kept.get('system'), str) and isinstance(kept.get('identity'), str)}
            self.roots = [p for p in data.get('roots', []) if isinstance(p, str) and Path(p).is_absolute()][:64]
            if previous is not None:
                self.roots = list(dict.fromkeys(_rebase(p, previous, self.base) for p in self.roots))
        except (OSError, ValueError, TypeError):
            pass
        finally:
            # A machine with no row yet: every row it gets is read by this version.
            there = {game.system for game in self.games.values()}
            self.cores.update({system: machine_cores.declared_ids(system) for system in machine_cores.CORES if system not in there})

    def cores_unread(self) -> set:
        """The machines whose rows were read before this version's cores."""
        return {system for system in machine_cores.CORES if self.cores.get(system) != machine_cores.declared_ids(system)}

    def core_name(self, game) -> str:
        """The « Core » of a game's row: the core it was made with, the one of its machine where there is no choice; `NOT_KNOWN` without a report on
        a machine that has the choice. '' as long as the row's report was not read since the machine has it."""
        if game.core:
            return game.core
        if not machine_cores.cores(game.system):
            return machine_cores.short_name(machine_cores.ONE_CORE.get(game.system))
        if not game.report:
            return machine_cores.NOT_KNOWN
        return '' if game.system in self.cores_unread() else machine_cores.short_name(machine_cores.primary(game.system))

    def save(self):
        with self.lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            atomic_json(self.path.resolve(), {'schema': 1, 'base': str(self.base), 'roots': self.roots,
                'games': [{key: value for key, value in asdict(game).items()
                           if key not in ('custom_settings', 'rebuilt', 'missing_hardware', 'no_session', 'core') or value}
                          for game in self.games.values()], 'cores': self.cores, **({'left': self.left} if self.left else {})})

    def snapshot(self):
        with self.lock:
            return list(self.games.values())

    def remember(self, game):
        with self.lock:
            old = self.games.get(game.key)
            if old and (old.system, old.identity) != (game.system, game.identity):
                old = None
            if old and not game.source:
                game.source = old.source
            kept = self.returned(game) if old is None else None
            if kept:
                game.favorite |= kept['favorite']
                game.custom_settings |= kept['custom_settings']
            game.favorite = game.favorite or (old.favorite if old else any(g.favorite for g in self.games.values()
                if (g.system,g.identity)==(game.system,game.identity)))
            # Per executable: the ticked line follows the file it is for, never another copy of the same ROM.
            game.custom_settings = old.custom_settings if old else game.custom_settings
            self.games[game.key] = game

    def relocate(self):
        """Save the inventory whose paths were rebased while loading (see __init__); never walks folders or
        opens game binaries. Called in the view's worker."""
        if not self.relocation_pending:
            return 0
        self.relocation_pending = False
        self.save()
        return 0

    def forget(self, game):
        """Take a game out of the list (the player deleted it there). Saved by the caller."""
        with self.lock:
            self.games.pop(game.key, None)

    def leave(self, game):
        """Take out of the list a game whose executable is gone. Its favourite and its « Custom settings » line are kept for the
        day it comes back (`remember`); its saves, card, cover and last date played were never the list's. Saved by the caller."""
        with self.lock:
            old = self.games.pop(game.key, None) or game
            self.left.pop(game.key, None)
            if old.favorite or old.custom_settings:
                self.left[game.key] = {'system': old.system, 'identity': old.identity, 'favorite': old.favorite,
                                       'custom_settings': old.custom_settings}
                while len(self.left) > MAX_LEFT:
                    del self.left[next(iter(self.left))]

    def returned(self, game):
        """What `leave` kept for a game that is back (called under the lock): its own line at its own place; elsewhere, for the
        same ROM, the favourite alone (the custom settings follow the file they are for)."""
        own = self.left.get(game.key)
        if own and (own['system'], own['identity']) == (game.system, game.identity):
            return self.left.pop(game.key)
        favourite = any(kept['favorite'] and (kept['system'], kept['identity']) == (game.system, game.identity)
                        for kept in self.left.values())
        return {'favorite': True, 'custom_settings': False} if favourite else None

    def gun_games(self, games) -> set:
        """The keys of the games that read a light gun (special_controls), from their reports. What was read is kept beside
        the list (gun-games.json, keyed by each row's `watch`, which names the report's size and date), so a report is read
        once and the list's own format does not change."""
        from .special_controls import is_gun_game
        path = data_places.file('gun-games.json', self.directory)
        with self.lock:
            try:
                kept = read_json(path)
            except (OSError, ValueError, TypeError):
                kept = {}
            known = kept.get('games') if kept.get('schema') == 1 and isinstance(kept.get('games'), dict) else {}
            found, guns = {}, set()
            for game in games:
                entry = known.get(game.key)
                if game.status == 'missing':                    # its drive is away: nothing is read there
                    if isinstance(entry, list) and len(entry) == 2:
                        found[game.key] = entry
                        if entry[1] is True:
                            guns.add(game.key)
                    continue
                if not (isinstance(entry, list) and len(entry) == 2 and game.watch and entry[0] == game.watch
                        and type(entry[1]) is bool):
                    try:
                        report = read_json(game.report) if game.report else {}
                        entry = [game.watch, is_gun_game(report)]
                    except (OSError, ValueError, TypeError):
                        entry = ['', False]                      # not readable now: read again next time
                found[game.key] = entry
                if entry[1] is True:
                    guns.add(game.key)
            if found != known:
                try:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    atomic_json(path, {'schema': 1, 'games': found})
                except OSError:
                    pass
        return guns

    def set_favorite(self, game, value):
        self.set_favorites([game], value)

    def set_favorites(self, games, value):
        """Mark or unmark several games, then save once: a save is the whole inventory with fsync (about 45 ms for the
        owner's 1,322 games), and the front-end and the collection's menu saved once per game (20 games: about 1 s of
        Tk's thread, 27 November 2026)."""
        wanted = {(game.system, game.identity) for game in games}
        if not wanted:
            return
        with self.lock:
            for entry in self.games.values():
                if (entry.system, entry.identity) in wanted:
                    entry.favorite = bool(value)
            if not value:
                for kept in self.left.values():
                    if (kept['system'], kept['identity']) in wanted:
                        kept['favorite'] = False
        self.save()


    def set_custom_settings(self, game, value):
        """Tick or untick « Custom settings » for this executable, then save."""
        with self.lock:
            entry = self.games.get(game.key)
            if entry is None:
                return
            entry.custom_settings = game.custom_settings = bool(value)
        self.save()


def gone(path) -> bool:
    """The rule for a game whose executable is not where the collection saw it (27 November 2026, one rule for the full
    scan, Rescan and the quiet refresh): True when the file is absent and the place it was in can be read (the file was
    deleted, or its folder was): the game leaves the list. False when the file is there, or when its drive or network
    share cannot be reached now (an unplugged disk, a sleeping NAS): the game stays, greyed (« missing »), and comes back
    with its drive. The window asks it of the whole list at once, drive by drive: game_presence.py."""
    path = Path(path)
    try:
        path.stat()
        return False
    except FileNotFoundError:
        pass
    except OSError:
        return False
    if not path.anchor:
        return False
    if os.name != 'nt':
        from .game_presence import unmounted
        if unmounted(path):
            return False
    try:
        with os.scandir(path.anchor):
            pass
    except OSError:
        return False
    for parent in path.parents:
        try:
            with os.scandir(parent):
                return True
        except FileNotFoundError:
            continue
        except OSError:
            return False
    return False


def _rebase(value, previous, current):
    if not value:
        return value
    try:
        return str(current / Path(value).relative_to(previous))
    except ValueError:
        return value


def default_roots(preferences):
    selected, _ = preferred_games_root(preferences)
    return list(dict.fromkeys([games_root(), selected, *feedback_search_paths(preferences).values()]))


def _folders(roots, cancel, visited, errors):
    """(folder, its files) under `roots`, each once."""
    seen = set()
    for root in roots:
        root = Path(root).resolve()
        if linked(root) or not root.is_dir():
            errors.add(root)
            continue
        def error(exc):
            errors.add(Path(exc.filename).resolve() if exc.filename else root)
        for base, dirs, files in os.walk(root, followlinks=False, onerror=error):
            if cancel.is_set() or len(seen) >= MAX_GAMES:
                errors.add(None)
                return
            folder = Path(base)
            key = os.path.normcase(str(folder))
            if key in seen:
                dirs[:] = []
                continue
            seen.add(key)
            visited.add(folder)
            errors.update(folder / name for name in dirs if linked(folder / name))
            dirs[:] = [name for name in dirs if name.casefold() not in SKIP
                       and not linked(folder / name)] if len(folder.relative_to(root).parts) < 12 else []
            yield folder, files


def folder_files(folder) -> list:
    """The names of a folder's files, as `_folders` gives them."""
    with os.scandir(folder) as entries:
        return [entry.name for entry in entries if not entry.is_dir()]


def _platform(path):
    with path.open('rb') as stream:
        head = stream.read(20)
    if head[:2] == b'MZ':
        return 'windows-x86_64'
    if head[:6] == b'\x7fELF\x02\x01':
        return {62: 'linux-x86_64', 183: 'linux-arm64'}.get(int.from_bytes(head[18:20], 'little'), '')
    return ''


def light_report(data) -> dict:
    """A report as the list needs it, its replays' figures alone: one of the Nintendo 64 is 55 MB, all of it its checks' pictures of the run."""
    def light(checks):
        return [{key: value for key, value in check.items() if key == 'processors' or not isinstance(value, (dict, list))} if isinstance(check, dict) else check
                for check in checks] if isinstance(checks, list) else checks
    kept = {**data, 'final_checks': light(data['final_checks'])} if 'final_checks' in data else dict(data)
    upgrade = data.get('upgrade')
    discovery = upgrade.get('discovery') if isinstance(upgrade, dict) else None
    if isinstance(discovery, dict) and 'final_checks' in discovery:
        kept['upgrade'] = {**upgrade, 'discovery': {**discovery, 'final_checks': light(discovery['final_checks'])}}
    return kept


def game_from_report(path, folder=None, *, source='', keep=None):
    data = read_json(path)
    if data.get('tool') != 'Retro-Recomp':
        raise ValueError('Unrecognized conversion report.')
    system = data['system']['id']
    get_profile(system)
    identity = data['rom']['sha256']
    name = data['executable']
    if (not isinstance(identity, str) or not SHA.fullmatch(identity) or not isinstance(name, str)
            or name in ('', '.', '..') or '/' in name or '\\' in name):
        raise ValueError('Invalid exported identity.')
    if folder is None:
        # Current layout: <console>/datas/reports/<game>/conversion-report.json
        folder = Path(path).parents[3]
    target = Path(folder) / name
    fallback, chip = report_fallbacks(data)
    title = data.get('title') or (Path(name).stem if name.lower().endswith('.exe') else name)
    if keep is not None:
        keep(data)
    known = game_titles.saved(system, identity)      # a title the player typed, or the name a cover search learned (R23)
    if known is not None:
        title = known.text
    return Game(str(target.resolve()), system, identity, str(title), str(Path(path).resolve()),
                str(data.get('version', '')), str(data.get('target') or
                    ('windows-x86_64' if name.lower().endswith('.exe') else '')),
                source or str(data.get('source_rom','')),
                status='fallback' if fallback else 'chip' if chip else 'no_hints', tested_fallback=fallback, tested_chip=chip,
                level='' if data.get('rebuilt') else report_level(data), rebuilt=bool(data.get('rebuilt')),
                missing_hardware=report_missing_hardware(data), no_session=bool(no_session(data)),
                core=machine_cores.row_core(system, data))


DAY = 86_400 * 10**9


def report_sizes(data) -> set:
    """The sizes a report gives its executable: packed, as it was before, or as an older converter wrote it."""
    found = set()
    for place, key in ((data or {}, 'executable_bytes'), *((((data or {}).get(name) or {}).get(part) or {}, 'bytes')
                                                          for name in ('packing', 'packed') for part in ('published', 'unpacked'))):
        if isinstance(place, dict) and isinstance(place.get(key), int):
            found.add(place[key])
    return found


def report_missing_hardware(data) -> list | None:
    """The hardware a report says the game needs and is not emulated (ids of the `missing_<id>` strings); None: it names none."""
    needed = data.get('missing_hardware')
    return [value for value in needed if isinstance(value, str)] or None if isinstance(needed, list) else None


def report_fallbacks(data) -> tuple[bool, bool]:
    """(fallback, chip) of a report's checks. `fallback`: the main, sound or another processor's instructions were interpreted.
    `chip`: only a cartridge chip's were (coprocessor_instructions, interpreted by design): a calm status, never hidden."""
    # An upgraded export also carries the checks of the discovery it inherits.
    checks = [check for check in (*data.get('final_checks', []),
                                  *data.get('upgrade', {}).get('discovery', {}).get('final_checks', []))
              if isinstance(check, dict)]
    fallback = any(any(float(check.get(key) or 0) > 0 for key in
        ('interpreter_percent', 'interpreter_cycles', 'main_interpreted_opcodes', 'interpreted_opcodes',
         'audio_interpreted_opcodes',
         # Game Boy: WRAM/HRAM instructions run one at a time are counted code, not native code (never hidden).
         'ram_stub_instructions', 'ram_single_step_instructions', 'highmem_stub_instructions'))
        or other_processor_fallback(check) for check in checks)
    chip = not fallback and any(float(check.get('coprocessor_instructions') or 0) > 0 for check in checks)
    return fallback, chip


def other_processor_fallback(check) -> bool:
    """Whether a route interpreted instructions of a processor beside the main and the sound one (an arcade board's second
    68000, the Mega-CD's). A microcontroller emulated on purpose has no native code to fall back from: it is shown apart."""
    if not isinstance(check, dict):
        return False
    if any(float(check.get(f'{role}_interpreted_opcodes') or 0) > 0 for role in OTHER_ROLES):
        return True
    return any(isinstance(entry, dict) and entry.get('role') != 'device' and float(entry.get('interpreted') or 0) > 0
               for entry in check.get('processors') or ())


LEVEL_STARS = {'standard': 1, 'extended': 2, 'thorough': 3}


def report_level(report) -> str:
    """The deepest scan level a conversion report's discovery completed:
    'extended' or 'thorough' when it ran (or an upgraded export inherited it),
    else 'standard'. A quick check from known or shared paths counts as
    standard: it only rechecked paths found before."""
    report = report if isinstance(report, dict) else {}
    # Every writer of 1.6.0 writes scan_level and the schema-2 scan section; the upgrade record carries the level an
    # upgraded export inherited.
    scan = report.get('scan')
    levels = [report.get('scan_level'), scan.get('level') if isinstance(scan, dict) else None,
              ((report.get('upgrade') or {}).get('discovery') or {}).get('scan_level')]
    deepest = max((LEVEL_STARS.get(level, 1) for level in levels if isinstance(level, str)), default=1)
    return {1: 'standard', 2: 'extended', 3: 'thorough'}[deepest]


def watch_signature(game):
    """Stat-only signature of what a row shows: the EXE, its report and the
    gameplay feedback beside it or in the converter bank. No file is read."""
    from .feedback import private_file
    from . import core_records
    executable = Path(game.executable)
    paths = [executable, Path(game.report) if game.report else None,
             executable.parent / 'datas/fallbacks' / f'{game.system}-{game.identity}.rrfb']
    try:
        paths.append(private_file(game.system, game.identity))
    except ValueError:
        pass
    parts = []
    for path in paths:
        try:
            stat = path.stat() if path else None
            parts.append(f'{stat.st_size}:{stat.st_mtime_ns}' if stat else '-')
        except OSError:
            parts.append('-')
    # The records of a core that is not the primary, in the two feedback parts and only when they exist, so that the signature
    # of every other game is unchanged.
    for core in machine_cores.cores(game.system)[1:]:
        try:
            own = (executable.parent / 'datas/fallbacks' / core_records.file_name(game.system, game.identity, core),
                   core_records.bank(game.system, game.identity, core))
        except ValueError:
            continue
        for index, path in zip((2, 3), own):
            if index < len(parts) and path.is_file():
                stat = path.stat()
                parts[index] += f',{stat.st_size}:{stat.st_mtime_ns}'
    return '|'.join(parts)


def refresh_changed(inventory, preferences=None, games=None, *, cancel=None, budget=None, systems=None, told=None):
    """Refresh only the rows whose files changed since they were last read;
    the full scan stays available for new folders and moved games. With a
    `budget` in seconds (closing), stop once it is spent; with `systems`, only
    those machines' rows (the front-end's machine shown). `told`: a ScanProgress."""
    changed = 0
    deadline = time.monotonic() + budget if budget is not None else None
    unread = {system for system in inventory.cores_unread() if systems is None or system in systems}
    whole = games is None
    for game in (inventory.snapshot() if games is None else games):
        if systems is not None and game.system not in systems:
            continue
        if cancel is not None and cancel.is_set() or deadline is not None and time.monotonic() > deadline:
            whole = False
            break
        # It runs in a worker beside Tk's thread: hand the interpreter back after each game, so that the window's callbacks
        # never wait the 5 ms switch interval behind it (the window was slow for 1-2 s after start, 27 November 2026).
        time.sleep(0)
        if told is not None:
            told.checked(game)
        if game.system in unread and game.report:
            game.core = report_core(game)
            if game.core == machine_cores.NOT_KNOWN:
                game.watch = ''                    # on a drive that is away, perhaps: read again once it is back
        # A row saved before scan levels were shown is read once more for its level.
        unsorted_chip = game.system == 'snes' and game.status == 'fallback' and game.tested_chip is None and game.report
        if watch_signature(game) == game.watch and (game.level or not game.report or game.rebuilt) and not unsorted_chip:
            # greyed while its drive was away, and deleted meanwhile: its files say nothing new
            if game.status == 'missing' and gone(game.executable):
                inventory.leave(game)
                changed += 1
            continue
        try:
            fresh = refresh(Game(**asdict(game)), preferences)
            if fresh.status == 'missing' and gone(fresh.executable):
                inventory.leave(fresh)             # deleted: it leaves the list, as a full scan does
            else:
                inventory.remember(fresh)
        except (OSError, ValueError, TypeError, KeyError):
            continue
        changed += 1
    if whole and unread:
        inventory.cores.update({system: machine_cores.declared_ids(system) for system in unread})
        changed += 1
    # The running converter may be newer than the rows (an update): their compatible version, from the stamps only.
    from .compatibility import update
    changed += update(inventory)
    if changed:
        inventory.save()
    return changed


def report_core(game) -> str:
    """What the report of a row says of its core (machine_cores.row_core), the report alone read."""
    try:
        report = read_json(game.report)
        if report.get('rom', {}).get('sha256') != game.identity:
            report = {}
    except (OSError, ValueError, TypeError, AttributeError):
        report = {}
    return machine_cores.row_core(game.system, report)


def refresh(game, preferences=None, *, verify_binary=False, report=None):
    """Check one exact binary and its saved hints; no ROM reads or processes. `report`: what its report says, when the caller just read it."""
    game = _refresh(game, preferences, verify_binary=verify_binary, read=report)
    # After the check: merging feedback may have rewritten the bank file.
    game.watch = watch_signature(game)
    return game


def _refresh(game, preferences=None, *, verify_binary=False, read=None):
    from .feedback import _load, encode, limit
    from . import core_records
    from .freshness import feedback, digest
    path = Path(game.executable)
    try:
        stat = path.stat()
        platform = _platform(path) if verify_binary or not game.target else game.target
        if linked(path) or not path.is_file() or not platform:
            game.status = 'unverified'
            return game
    except OSError:
        game.status = 'missing'
        return game
    report = {}
    if game.report:
        try:
            # (a report the scan just gave back to a renamed executable is not what was read any more)
            candidate = read if read is not None and read.get('executable') == path.name else read_json(game.report)
            if candidate.get('rom', {}).get('sha256') == game.identity and candidate.get('executable') == path.name:
                report = candidate
        except (OSError, ValueError, TypeError):
            pass
    if report:
        # A rebuilt report measured nothing: its level stays unknown, never « standard ».
        game.level = '' if report.get('rebuilt') else report_level(report)
        game.missing_hardware, game.no_session = report_missing_hardware(report), bool(no_session(report))
        game.core = machine_cores.row_core(game.system, report)
        if not report.get('rebuilt'):
            game.tested_fallback, game.tested_chip = report_fallbacks(report)
    receipt = report.get('export_receipt', {})
    expected = receipt.get('sha256', '')
    different = (game.size, game.modified) != (stat.st_size, stat.st_mtime_ns)
    changed = bool(game.modified and different or game.status=='changed') and game.receipt_hash == expected
    # The collection's routine scan reads metadata and bounded feedback. Hashing
    # every large game is unnecessary here; explicit row rescans can verify it.
    # Reconvert independently checks ownership and hashes before replacement.
    if verify_binary:
        if different or not game.digest:game.digest = digest(path)
        changed = bool(expected and expected != game.digest)
    elif different:
        game.digest = ''
    # A bundle put by hand in this game's place is another thing under its name: the row keeps the figures of the file it knew, so that the scan and the
    # search for bundles, which open no file the list knows as it is, look at this one.
    if not (game.modified and different and is_bundle(path)):
        game.size, game.modified = stat.st_size, stat.st_mtime_ns
    game.receipt_hash = expected
    game.target = platform
    old = feedback(report)
    if not isinstance(old, dict):old = {}
    identities = [old.get('identity', game.identity)]
    if isinstance(old.get('aes'), dict) and old['aes'].get('identity'):
        identities.append(old['aes']['identity'])
    game.hints, game.feedback_error = 0, False
    new = False
    # Known exact paths only: a row rescan never walks the full library.
    directories = [path.parent, *(Path(game.report).parents if game.report else [])]
    for root in default_roots(preferences or {}):
        directories += [root, root / get_profile(game.system).export_folder]
    # Built with a core this version no longer has: its records are no core's here, so none is read or written.
    removed = bool(report) and machine_cores.unknown_core(game.system, report)
    for identity in [] if removed else identities:
        if not isinstance(identity, str) or not SHA.fullmatch(identity):
            game.feedback_error = True
            continue
        records = {}
        dropped = 0
        # The records of the core this export was made with, and no other's (core_records).
        own = machine_cores.core_of_report(game.system, report)
        files = [core_records.bank(game.system, identity, own)]
        files += [root / 'datas/fallbacks' / core_records.file_name(game.system, identity, own) for root in directories]
        for file in dict.fromkeys(files):
            if not file.is_file():
                continue
            try:
                rows, overflow = _load(file, game.system, identity)
                stamp = file.stat().st_mtime_ns
                for row in rows:records[row] = max(stamp,records.get(row,0))
                dropped = max(dropped,overflow,len(records)-limit(game.system))
            except (OSError, ValueError):
                game.feedback_error = True
        if records:
            rows, overflow, _ = core_records.retain(game.system, identity, own,
                sorted(records,key=lambda row:(-records[row],row)),dropped)
            game.hints += len(rows)
            previous = old if identity == identities[0] else old.get('aes', {})
            new |= hashlib.sha256(encode(sorted(rows), game.system, identity)).hexdigest() != previous.get('fingerprint')
    # A removed core is said as such, never judged as the primary core's export.
    game.status = ('changed' if changed else 'unknown_core' if removed else 'new_hints' if new else 'unreadable' if game.feedback_error
                   else 'fallback' if game.tested_fallback else 'chip' if game.tested_chip
                   else 'covered' if game.hints else 'no_hints')
    return game


BRAND = b'RetroRecomp'
# The record a rebuilt report says it is (its `rebuilt` key): its own schema, optional in the conversion report (report_schema
# reads a report without it as before; a release that does not know the key ignores it).
REBUILT_SCHEMA = 1
# The plain build label of the in-game menu (native/retro_menu.c rr_menu_build_label). Packed executables keep it compressed,
# so it is read only when it lies in plain bytes, and only when the file names one version.
LABEL = re.compile(rb'Retro-Recomp v([0-9]+\.[0-9]+\.[0-9]+(?:[.+-][0-9A-Za-z.+-]*)?)\x00')
# What an identity record embedded in the executable may give a rebuilt report (_trailer_fields): the lobby's fields.
# Never what the scan proves itself (tool, rebuilt, rom, executable, system, export_receipt).
TRAILER_FIELDS = ('version', 'simulation_identity', 'bios', 'firmware', 'bios_source', 'kickstart', 'tos', 'light_guns',
                  'zapper', 'peripheral', 'qualification_scope', 'input_players')


def _exe_facts(path):
    """(sha256 of the file as it is, its plain build label's version or ''), in one read."""
    digest, versions, carry = hashlib.sha256(), set(), b''
    with Path(path).open('rb') as stream:
        while data := stream.read(1 << 20):
            digest.update(data)
            window = carry + data
            versions.update(match[1] for match in LABEL.finditer(window))
            carry = window[-64:]
    return digest.hexdigest(), versions.pop().decode('ascii') if len(versions) == 1 else ''


class Stopped(Exception):
    """The player stopped the scan in the middle of a large file."""


class ExeRead:
    """What one read of an executable gives besides its marker (batch._embedded_export_identity, `seen`): its SHA-256, its build label and whether it
    carries our notice. A game put aside and copied back was read whole twice (2 January 2027)."""

    def __init__(self, cancel=None):
        self.cancel, self.sha, self.versions, self.carry, self.size, self.brand = cancel, hashlib.sha256(), set(), b'', 0, False
        self.markers = 0
        self.hashing, self.hasher = None, ThreadPoolExecutor(1)        # the hash of a piece beside the search in it: hashlib frees the interpreter

    def __call__(self, data):
        self.go_on()
        if self.hashing is not None:
            self.hashing.result()
        self.hashing = self.hasher.submit(self.sha.update, data)
        edge = self.carry + data[:64]                   # what two pieces share
        if any(b'Retro-Recomp' in part for part in (edge, data)):
            self.versions.update(match[1] for match in LABEL.finditer(self.carry + data))
            self.brand = self.brand or b'[Retro-Recomp]' in edge or b'[Retro-Recomp]' in data
        self.brand = self.brand or BRAND in edge or BRAND in data
        self.carry, self.size = (self.carry + data)[-64:] if len(data) < 64 else data[-64:], self.size + len(data)

    def go_on(self):
        if self.cancel is not None and self.cancel.is_set():
            raise Stopped

    @property
    def several(self) -> bool:
        """Two games' markers were met, and the read ended there: that is an answer."""
        return self.markers > 1

    def facts(self):
        """As `_exe_facts`."""
        if self.hashing is not None:
            self.hashing.result()
        return self.sha.hexdigest(), self.versions.pop().decode('ascii') if len(self.versions) == 1 else ''


def trailer_record(path):
    """The identity record the executable embeds at its very end (from 1.11.0: `[Retro-Recomp-identity]`, the multiplayer
    specialist's reader export_identity.read, which reads the last 64 KiB and never raises), or None: no record, a damaged
    one, or a release without the reader."""
    try:
        from .export_identity import read
    except ImportError:
        return None
    try:
        record = read(path)
    except (OSError, ValueError):
        return None
    return record if isinstance(record, dict) else None


def trailer_identity(record):
    """(machine, dump SHA-256) an identity record names, or None: an exe that has one is identified even without the
    older marker."""
    if not isinstance(record, dict):
        return None
    system, rom = record.get('system'), record.get('rom')
    machine = system.get('id') if isinstance(system, dict) else None
    identity = rom.get('sha256') if isinstance(rom, dict) else None
    if not isinstance(identity, str) or not SHA.fullmatch(identity) or not isinstance(machine, str):
        return None
    try:
        get_profile(machine)
    except (KeyError, ValueError):
        return None
    return machine, identity


def _trailer_fields(path, system, identity, record=None) -> dict:
    """The lobby's fields (TRAILER_FIELDS) from the executable's identity record; {} without one, or when it names another
    dump or another machine than the scan found: then it is dropped whole."""
    record = trailer_record(path) if record is None else record
    named = trailer_identity(record)
    if named is None or named != (system, identity):
        return {}
    return {key: record[key] for key in TRAILER_FIELDS if key in record}


class IndexWrong(Exception):
    """The executable is another game than the index beside it said (ExeIndex.disproved): nothing was written."""


def rebuild_report(path, system, identity, title, *, root=None, record=None, disproved=lambda: False, facts=None):
    """Write the missing conversion report of the executable `path` (it embeds `identity`) beside it, from what the file
    says, and return its path; None when it cannot be written (read-only folder, a linked folder, outside `root`, or a
    report already there under that name: never overwritten).

    The exe may come from another PC, another folder or another converter version: nothing is taken from this converter.
    It holds the dump's identity (the marker), the machine (`system`: an earlier row of that dump, else the console folder),
    the title, the file name, the platform of its header, its own SHA-256 as its receipt (only this file's: builds at
    another folder path are other bytes), and the version only when the exe carries its build label in plain bytes. What a
    conversion measured (coverage, interpreter share, final checks, scan level, the five measures) is not there, so it
    reads as unknown, never as zero. The receipt has no schema and no request, game or host stamps, so freshness never
    takes the game as current or upgradable, and Delete game proves the exe by its marker, never by this receipt.
    `facts`: what `_exe_facts` would say, when this scan read the file already (ExeIndex.whole).
    `disproved`: asked just before the write; true, the identity given is not the file's and IndexWrong is raised."""
    from .report_folders import name_for, reports_folder
    path = Path(path)
    # The game's identity names the folder, never its title (F-V11); a second copy of the game beside the first (its folder
    # taken) gets the next number. A folder that exists is never written into.
    names = [name_for(identity)] + [f'{name_for(identity)}-{number}' for number in range(2, 10)]
    folder = next((reports_folder(path.parent) / name for name in names
                   if not os.path.lexists(reports_folder(path.parent) / name)), None)
    if folder is None:
        return None
    target = folder / 'conversion-report.json'
    try:
        if root is not None and not path.resolve().is_relative_to(Path(root).resolve()):
            return None
        for part in (path.parent / 'datas', path.parent / 'datas' / 'reports', folder):
            if part.exists() and (linked(part) or not part.is_dir()):
                return None
        if target.exists():
            return None
        if disproved():
            raise IndexWrong(path.name)
        receipt, version = (facts() if facts else None) or _exe_facts(path)
        trailer = _trailer_fields(path, system, identity, record)
        report = {'tool': 'Retro-Recomp',
                  'rebuilt': {'schema': REBUILT_SCHEMA, 'from': 'executable+trailer' if trailer else 'executable',
                              'date': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'by': __version__},
                  'system': {'id': system}, 'title': title, 'executable': path.name, 'target': _platform(path),
                  'rom': {'sha256': identity}, 'export_receipt': {'sha256': receipt}}
        if version:
            report['version'] = version
        report.update(trailer)
        folder.mkdir(parents=True, exist_ok=True)
        if target.exists():
            return None
        atomic_json(target, report)
        return target
    except OSError:
        return None


def folder_system(folder):
    """The machine a folder is the export folder of (its name, any case), when exactly one profile names it; else None."""
    name = Path(folder).name.casefold()
    found = [profile.id for profile in PROFILES if profile.export_folder.casefold() == name]
    return found[0] if len(found) == 1 else None


def branded(path, chunk=1 << 20):
    """The executable carries Retro-Recomp's embedded notice (every export embeds the licence page that names the project),
    read until the first one. Says « probably ours », never which game: for the status line only, never a row or a
    deletion."""
    carry = b''
    with Path(path).open('rb') as stream:
        while data := stream.read(chunk):
            if BRAND in carry + data or b'[Retro-Recomp]' in carry + data:
                return True
            carry = data[-(len(b'[Retro-Recomp]') - 1):]
    return False


PLATFORMS = ('windows-x86_64', 'linux-x86_64', 'linux-arm64')      # what _platform answers, '' for a file that is no program
INDEX_NAME = 'games-index.json'
INDEX_SCHEMA = 1
INDEX_REVISION = 1         # raised when what the scan reads from an executable (ExeIndex.read) changes


class ExeIndex:
    """The small index that travels with a machine's games: `<games folder>/datas/games-index.json` lists each executable
    of that folder by its file name (relative, so a moved or copied folder with its datas keeps it), with its size, date and file id (a copy that replaces a file with the same size and date is read again) and
    what the scan read from it: its platform, the ROM identity of its marker, the identity record at its end, whether it
    carries our notice. At a new place the list is rebuilt from it without opening any exe while size and date match; only a
    new or changed file is read (the way disc_digests.py remembers a disc), so 5,000 exes copied without their reports are
    not read whole, twice, at every scan. Every exe of such a folder is taken as ours: a file that carries nothing usable is
    simply remembered as such. A damaged, older or foreign index reads as empty (one rescan, never a crash); it is written
    atomically (temp file, then rename), once per folder, only when it changed and only by a scan that may write (`rebuild`), and a folder that cannot be written is not an
    error. It holds no title the player chose and no report data: a report, when present, still gives the row its details."""

    def __init__(self, folder, cancel=None):
        self.cancel, self.seen = cancel, {}        # the files read whole by this object: {name: (what they were, `_exe_facts` of them)}
        self.path, self.dirty, self.entries = Path(folder) / 'datas' / INDEX_NAME, False, {}
        self.proved = set()             # the files read by this object, not taken from the index
        try:
            data = read_json(self.path)
        except (OSError, ValueError, TypeError):
            return
        if (data.get('schema') == INDEX_SCHEMA and data.get('revision') == INDEX_REVISION
                and isinstance(data.get('exes'), dict)):
            self.entries = {key: value for key, value in data['exes'].items()
                            if isinstance(value, dict) and isinstance(value.get('stat'), list)}

    def known(self, path, stat):
        """The facts of `path` the index holds for this very file; None: it has to be read."""
        entry = self.entries.get(Path(path).name)
        return entry if entry is not None and entry.get('stat') == [stat.st_size, stat.st_mtime_ns, stat.st_ino] and self._sound(entry) else None

    def read(self, path, stat):
        """The facts of `path` (a dict: platform, identity, record, bundle, branded: None until asked), from the index or one read."""
        return self.known(path, stat) or self._from_file(path, [stat.st_size, stat.st_mtime_ns, stat.st_ino])

    @staticmethod
    def _sound(entry) -> bool:
        """The entry holds what `_from_file` writes, in its shape: a damaged one is read from its file again."""
        platform, identity = entry.get('platform'), entry.get('identity')
        return platform == '' or (platform in PLATFORMS and isinstance(identity, str)
                                  and (not identity or bool(SHA.fullmatch(identity)))
                                  and ('record' not in entry or trailer_identity(entry['record']) is not None)
                                  and entry.get('branded') in (None, True, False)
                                  # « no game inside » counts once the file was read to its end: a read that failed was kept as that answer up to 1.20.0
                                  and bool(identity or 'record' in entry or entry.get('bundle') or entry.get('whole')))

    def disproved(self, path, entry) -> bool:
        """The file itself says otherwise than `entry` did (it is read again unless this object already read it; `read` then
        gives what it says). Asked before a report is written: what the index says never goes into a report unproved."""
        if Path(path).name in self.proved:
            return False
        fresh = self._from_file(path, entry['stat'])
        return any(fresh.get(key) != entry.get(key) for key in ('platform', 'identity', 'record'))

    def whole(self, path):
        """`_exe_facts` of a file this object read to its end, if it is still that file; else None."""
        mark, facts = self.seen.get(Path(path).name, (None, None))
        try:
            stat = Path(path).stat()
        except OSError:
            return None
        return facts if mark == [stat.st_size, stat.st_mtime_ns, stat.st_ino] else None

    def _from_file(self, path, mark):
        from .batch import _embedded_export_identity
        key, seen = Path(path).name, ExeRead(self.cancel)
        entry = {'stat': mark, 'platform': _platform(path)}
        if entry['platform'] and is_bundle(path):
            entry.update(identity='', bundle=True)      # several games (docs/BUNDLES.md): no identity of its own to look for
        elif entry['platform']:
            try:
                entry['identity'] = _embedded_export_identity(path, seen) or ''
            finally:
                seen.hasher.shutdown()
            if seen.size == mark[0]:
                self.seen[key] = (mark, seen.facts())
                if not entry['identity']:
                    entry['branded'], entry['whole'] = seen.brand, True
            elif not entry['identity'] and not seen.several:
                raise OSError(f'{path} was not read to its end')
            record = None if entry['identity'] else trailer_record(path)
            if record is not None and trailer_identity(record) is not None:
                entry['record'] = record
        self.proved.add(key)
        known = {name: value for name, value in self.entries.get(key, {}).items() if name != 'branded' or 'branded' in entry}
        if entry != known:
            self.entries[key], self.dirty = entry, True
        return self.entries[key]

    def branded(self, path, entry):
        if entry.get('branded') is None:
            entry['branded'], self.dirty = branded(path), True
        return entry['branded']

    def save(self, names):
        """Write the index when it changed; entries of files that left the folder are dropped. A folder that holds no
        executable (by its header) gets none."""
        if not self.dirty:
            return
        self.dirty = False
        kept = {key: value for key, value in self.entries.items() if key in names}
        if not any(value.get('platform') for value in kept.values()):
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if linked(self.path.parent):
                return
            atomic_json(self.path, {'schema': INDEX_SCHEMA, 'revision': INDEX_REVISION, 'exes': kept})
        except OSError:
            pass


FOLDERS_FILE = 'game-folders.json'
FOLDERS_SCHEMA = 1
# Raised when the scan of a folder does more than before (1: its duplicate report folders merged, F-V11): a folder the last
# scan recorded under an older layout is read once more. An entry without it (1.15.3) reads the same in the release before.
# 2: each game's machine, identity and report are kept too (`rows`), so a list that no longer agrees is read from the folder.
FOLDERS_LAYOUT = 2


def folder_signature(folder) -> str:
    """What can change in a folder of exports, as one digest: each file's name, size and date (a game added, removed or
    replaced; an executable alone, without its report, included), and the names of its folders and of its report folders (a
    game's report added or removed). A folder's date is left out: the services write beside the games (their saves, their
    feedback), which dates it. A report rewritten in place is seen by its row's check (refresh_changed). Read from the
    folders' listings only: no file is opened."""
    digest = hashlib.sha256()
    for part, place in (('folder', Path(folder)), ('reports', Path(folder) / 'datas' / 'reports')):
        try:
            with os.scandir(place) as entries:
                listed = sorted((entry.name, entry.is_dir(follow_symlinks=False), entry.stat(follow_symlinks=False))
                                for entry in entries)
        except OSError:
            listed = []
        digest.update(part.encode())
        for name, is_dir, info in listed:
            digest.update((f'{name}\0dir\n' if is_dir else f'{name}\0{info.st_size}\0{info.st_mtime_ns}\n').encode())
    return digest.hexdigest()


class FolderCache:
    """What the last scan found in each folder of exports (datas/settings/game-folders.json, versioned): its signature, the games it
    listed and the executables it could not name. A folder whose signature did not change is not read again (the games are
    in the inventory already). Safe to delete; unreadable or of another schema, it is empty: every folder is read once."""

    path = data_places.Kept()

    def __init__(self, path=None):
        self.path = path or data_places.file(FOLDERS_FILE, data_directory())
        self.folders = {}
        try:
            data = read_json(self.path)
            if data.get('schema') == FOLDERS_SCHEMA and isinstance(data.get('folders'), dict):
                self.folders = {key: entry for key, entry in data['folders'].items() if isinstance(key, str)
                                and isinstance(entry, dict) and isinstance(entry.get('signature'), str)
                                and isinstance(entry.get('games'), list) and isinstance(entry.get('unidentified', []), list)}
        except (OSError, ValueError, TypeError, AttributeError):
            pass

    def unchanged(self, folder, signature, inventory_rows) -> dict | None:
        """The folder's entry when it is as the last scan left it and the inventory (`inventory_rows`: its rows by key) still
        says of every game it listed what that scan found. When the two disagree, neither is believed: the folder is read."""
        entry = self.folders.get(os.path.normcase(str(folder)))
        if (entry and entry['signature'] == signature and entry.get('layout') == FOLDERS_LAYOUT
                and all(self.agrees(entry, inventory_rows.get(key)) for key in entry['games'])):
            return entry
        return None

    def why(self, folder, signature, inventory_rows) -> str:
        """Why `unchanged` says no (scan_progress.WHY)."""
        entry = self.folders.get(os.path.normcase(str(folder)))
        if entry is None:
            return 'never'
        if entry.get('layout') != FOLDERS_LAYOUT:
            return 'earlier'
        return 'waiting' if entry.get('waiting') else 'changed' if entry['signature'] != signature else 'list'

    @staticmethod
    def said(row) -> list:
        return [row.system, row.identity, os.path.normcase(row.report)]

    def agrees(self, entry, row) -> bool:
        rows = entry.get('rows')
        return row is not None and isinstance(rows, dict) and rows.get(row.key) == self.said(row)

    def trusts(self, folder, row) -> bool:
        """The inventory's row still says what the last scan of its folder found (an entry of an older layout: it does)."""
        entry = self.folders.get(os.path.normcase(str(folder))) or {}
        return entry.get('layout') != FOLDERS_LAYOUT or self.agrees(entry, row)

    def reports(self, folder) -> dict:
        """The reports the last scan of this folder listed a game from: {report: [size, date, game's key]}."""
        reports = (self.folders.get(os.path.normcase(str(folder))) or {}).get('reports')
        return reports if isinstance(reports, dict) else {}

    def keep(self, folder, signature, rows, unidentified, reports=None, *, unknown=None, waiting=False):
        """`unknown`: {file: why it is no game of the list}. `waiting`: games are there without a report, and this scan could not write one (a
        conversion ran): the next one that can reads the folder again."""
        self.folders[os.path.normcase(str(folder))] = {'signature': signature, 'games': sorted(row.key for row in rows),
                                                       'rows': {row.key: self.said(row) for row in rows},
                                                       'unidentified': [str(path) for path in unidentified],
                                                       'reports': reports or {}, 'layout': FOLDERS_LAYOUT,
                                                       **({'unknown': unknown} if unknown else {}), **({'waiting': True} if waiting else {})}

    def save(self):
        from .library import atomic_json
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            atomic_json(self.path, {'schema': FOLDERS_SCHEMA, 'folders': self.folders})
        except OSError:
            pass


def folders_changed(inventory, systems, folders=None) -> bool:
    """Whether a folder of these machines' exports changed since the last scan (a game added, removed or replaced there):
    their folders known to the last scan and those of their rows, each read as a listing, no file opened. The front-end asks
    it as the player switches machines, so that a machine whose folder did not change is not scanned again. A folder of its
    games no scan recorded yet (the first switch to it in this version) counts as changed: scanned once, in the background,
    then recorded (Arthur, 17 Dec 2026)."""
    folders = folders if folders is not None else FolderCache(data_places.file(FOLDERS_FILE, inventory.directory))
    places = {key for key in folders.folders if folder_system(key) in systems}
    places.update(os.path.normcase(str(Path(game.executable).parent)) for game in inventory.snapshot() if game.system in systems)
    for place in places:
        entry = folders.folders.get(place)
        if entry is None or entry.get('waiting') or entry['signature'] != folder_signature(place) or entry.get('layout') != FOLDERS_LAYOUT:
            return True
    return False


def modified(path) -> int:
    try:
        return Path(path).stat().st_mtime_ns
    except OSError:
        return 0


def merge_reports(folder, read, names, foreign=frozenset()) -> set:
    """Merge the duplicate report folders of the games of one folder of exports (report_folders.retire_duplicates), from the
    reports the scan just read (`read`: (report, its stat, its name, its Game)); the normalised paths of the reports moved.
    Nothing is moved in a linked folder, nor for a game a later converter's report names there (`foreign`: their identities,
    from the same listing)."""
    from . import report_folders
    reports = report_folders.reports_folder(folder)
    if linked(reports) or linked(reports.parent):
        return set()
    entries = [report_folders.Entry(Path(report), game.identity, Path(game.executable).name, game.rebuilt, info.st_mtime_ns)
               for report, info, _, game in read]
    counted = {}
    for found in entries:
        counted[found.identity] = counted.get(found.identity, 0) + 1
    entries = [found for found in entries if counted[found.identity] > 1]
    if not entries:
        return set()
    moved = report_folders.retire_duplicates(folder, [found for found in entries if found.identity not in foreign], names)
    return {os.path.normcase(str(found.report)) for found in moved}


def later_report(report) -> str:
    """The identity a report of a machine this converter does not know names (a later converter's), else ''."""
    try:
        data = read_json(report)
        machine = (data.get('system') or {}).get('id')
        identity = (data.get('rom') or {}).get('sha256')
    except (OSError, ValueError, TypeError, AttributeError):
        return ''
    if not (isinstance(machine, str) and isinstance(identity, str) and SHA.fullmatch(identity)):
        return ''
    try:
        get_profile(machine)
    except (KeyError, ValueError):
        return identity
    return ''


def claim_rebuilt(folder, read, names, foreign=frozenset()) -> list:
    """`read` (the scan's reports of a folder) after the real reports whose executable is gone have taken back their game's
    executable that only a rebuilt report names (claim_orphan): their entries are read again."""
    present = {Path(game.executable).name for _, _, _, game in read if Path(game.executable).name in names}
    real = {Path(game.executable).name for _, _, _, game in read if not game.rebuilt and Path(game.executable).name in present}
    orphans = {}
    for report, _, _, game in read:
        if not game.rebuilt and Path(game.executable).name not in names and game.identity not in foreign:
            orphans.setdefault(game.identity, []).append(report)
    if not orphans:
        return read
    claimed = {}
    for _, _, _, game in read:
        name = Path(game.executable).name
        if game.rebuilt and name in present and name not in real and orphans.get(game.identity):
            report = claim_orphan(Path(game.executable), orphans[game.identity], identified=True)
            if report is not None:
                orphans[game.identity].remove(report)
                claimed[os.path.normcase(str(report))] = report
                real.add(name)
    result = []
    for entry in read:
        report = claimed.get(os.path.normcase(str(entry[0])))
        if report is None:
            result.append(entry)
            continue
        try:
            result.append((report, report.stat(), entry[2], game_from_report(report, folder)))
        except (OSError, ValueError, TypeError, KeyError):
            result.append(entry)
    return result


def claim_orphan(path, reports, *, identified=False, actual=None):
    """The real report (of `reports`, whose executable is gone, all of `path`'s game) of the conversion that built `path`, now
    named again after `path` (an executable the player renamed); None when none is. The one whose receipt is this very file
    first; with `identified` (the file embeds the game's identity: it is an export of this ROM whose bytes may have changed
    since, a cover applied to it), else the newest. `actual`: the file's SHA-256, when it is known."""
    if not reports:
        return None
    from .library import file_sha256
    try:
        actual = actual or file_sha256(Path(path))
    except OSError:
        return None
    candidates = []
    for report in sorted(reports, key=modified, reverse=True):
        try:
            data = read_json(report)
            if data.get('rebuilt') or (Path(report).parents[3] / str(data.get('executable', ''))).is_file():
                continue                    # rebuilt, or its executable came back meanwhile
            receipt = data.get('export_receipt')
            candidates.append((isinstance(receipt, dict) and receipt.get('sha256') == actual, Path(report), data))
        except (OSError, ValueError, TypeError, AttributeError, IndexError):
            continue
    for matched, report, data in sorted(candidates, key=lambda candidate: not candidate[0]):
        if not (matched or identified):
            continue
        try:
            data['executable'] = Path(path).name
            atomic_json(report, data)
            return report
        except OSError:
            continue
    return None


# Files beside the games that are never a game; `.cover-backup`: the executable a cover apply replaced (cover_apply.py), kept for
# its undo.
NOT_GAMES = ('.json', '.png', '.jpg', '.desktop', '.ini', '.rrfb', '.cover-backup', '.xml')


def scan(inventory, roots, preferences=None, *, cancel=None, progress=lambda n: None, unidentified=None, rebuilt=None,
         rebuild=True, systems=None, folders=None, within=False, told=None, unknown=None, away=None):
    """Find the exports under `roots` and refresh the inventory; returns how many were listed. `unidentified`, a list, receives
    the executables that look like ours but could not be listed (no ROM identity, or no console folder for it); `rebuilt`
    those whose missing report this scan rebuilt (`rebuild`: False lists them « Report missing » and writes nothing).
    `systems`: only those machines (the front-end's machine shown; None: every one). A folder unchanged since the last scan
    (`folders`, a FolderCache; by default the data folder's) is not read again; in one read again, ExeIndex answers for its
    executables and a report the last scan read, unchanged, gives its row as it is. `within`: the roots are all there is to look at (a folder the
    player adds): no row outside them is checked. `told`, a ScanProgress, hears how far it is; `unknown`, a dictionary, receives {file: why} for what
    is there and is no game of the list (gui/src/scan.rs, REASONS); `away`, a set, the folders that could not be read."""
    return Scan(inventory, roots, preferences, cancel or Event(), progress, unidentified, rebuilt, rebuild, systems,
                folders if folders is not None else FolderCache(data_places.file(FOLDERS_FILE, inventory.directory)), within, told, unknown, away).run()


class Scan:
    """One scan (`scan`), in its steps: each folder's reports are read and claim their executables (`claim_folder`), then the
    executables no report claimed are named from what they embed (`recover_folder`), then the rows whose executable is gone
    leave (`drop_gone`)."""

    def __init__(self, inventory, roots, preferences, cancel, progress, unidentified, rebuilt, rebuild, systems, folders, within=False, told=None,
                 unknown=None, away=None):
        self.inventory, self.preferences, self.cancel, self.progress = inventory, preferences, cancel, progress
        self.unidentified = unidentified if unidentified is not None else []
        self.rebuilt = rebuilt if rebuilt is not None else []
        self.rebuild, self.systems, self.folders = rebuild, systems, folders
        self.within, self.told = within, told if told is not None else ScanProgress()
        self.unknown = unknown if unknown is not None else {}
        self.away = away if away is not None else set()
        self.roots = list(dict.fromkeys(Path(p).resolve() for p in roots))
        self.sources = {}                       # (machine, identity) -> the source ROM the last batch of a root names
        # Indexes made once: the scan asked the whole list, copied, for every file (5,000 games: 25 million steps).
        self.by_identity, self.by_key, self.by_path = {}, {}, {}
        self.count, self.found, self.visited, self.errors = 0, set(), set(), set()
        self.deferred = []                      # the folders read: (folder, its files, its signature, its reports)
        self.locked = set()                     # those that hold a later converter's exports: nothing of ours is written there
        # the real reports whose executable is gone, by (folder, identity): a renamed executable of that game takes its report
        # back; and one of them by identity: an executable the player moved into a folder of his own is named by it (its
        # machine, title)
        self.orphans, self.strays = {}, {}
        # the folders where another machine's games were left out (a folder no machine names: a player's own, a subfolder), or
        # where a file could not be read: their signature is not kept, or a later scan would take the folder as already read and
        # miss them
        self.partial = set()
        self.parsed = {}                        # the reports read by this scan, {path: light_report}: each is read once

    def run(self) -> int:
        if not self.cancel.is_set():
            self.inventory.relocate()
        for row in self.inventory.snapshot():
            self.track(row)
        self.read_sources()
        # The folders first, listings only, so that the player is told how far it is out of a real total. Another machine's folder is left as the last
        # scan found it; one inside it may be this machine's (MSX/MSX2, Mega Drive/Mega-CD).
        places = []
        for folder, names in _folders(self.roots, self.cancel, self.visited, self.errors):
            if self.looked_at(folder):
                places.append((folder, names))
                self.told.counting(len(places), folder)
        self.told.counted(len(places), sum(len(names) for _, names in places))
        for folder, names in places:
            if self.cancel.is_set():
                break
            self.told.reading(folder, folder_system(folder) or '')
            try:
                signature, listed = self.look(folder)
            except OSError:
                if not gone(folder):            # (deleted since it was counted: its games leave like any other)
                    self.errors.add(folder)
                self.told.folder_done(len(names))
                continue
            self.told.more(len(listed) - len(names))
            names = listed
            if self.keep_unchanged(folder, signature):
                self.told.folder_done(len(names))
            else:
                self.told.read_again(self.folders.why(folder, signature, self.by_path), len(names))
                self.claim_folder(folder, names, signature)
        # Second pass, over the folders already walked (no second walk): every report is known first, so a copy without its
        # report is named by the row of the original whichever folder is walked first.
        for entry in self.deferred:
            if self.cancel.is_set():
                break
            self.finish_folder(*entry)
        self.told.after('the files of the games listed')
        self.drop_gone()
        self.away.update(str(folder) for folder in self.errors if folder is not None and not (os.path.lexists(folder) and linked(folder)))
        from .compatibility import update
        self.told.after('what this version of Retro-Recomp changed for each machine')
        update(self.inventory)
        self.inventory.save()
        self.folders.save()
        return self.count

    # --- what every step uses ---------------------------------------------------------------------------------------------
    def wanted(self, system) -> bool:
        return self.systems is None or system in self.systems

    def looked_at(self, folder) -> bool:
        console = folder_system(folder)
        return console is None or self.wanted(console)

    @staticmethod
    def look(folder) -> tuple:
        """(a folder's signature, its files), in that order: a file that comes between the two is in the names and not in the signature, so the next scan
        reads the folder once more. The names taken first, at the count, missed for good a game copied in while the other folders were read."""
        return folder_signature(folder), folder_files(folder)

    def root_of(self, folder):
        """The scanned root that holds `folder`, None outside them."""
        return next((root for root in self.roots if folder == root or folder.is_relative_to(root)), None)

    def track(self, row):
        """Put a row just remembered into the indexes (a game found by its report, or a report-less one), in the place of the
        row it replaced for the same file."""
        prior = self.by_path.get(row.key)
        if prior is not None and self.by_identity.get(prior.identity) is prior:
            del self.by_identity[prior.identity]
        self.by_path[row.key] = row
        self.by_key[(row.key, row.identity)] = row
        self.by_identity.setdefault(row.identity, row)

    def listed(self, key):
        self.found.add(key)
        self.count += 1
        self.progress(self.count)
        self.told.listed(key)

    def skip(self, folder):
        """What was left out of this folder is looked at again by the next scan."""
        self.partial.add(os.path.normcase(str(folder)))

    def read_sources(self):
        for root in self.roots:
            try:
                for item in read_json(root / 'datas/Retro-Recomp-batch.json').get('games', []):
                    self.sources[(item.get('system'), item.get('sha256'))] = item.get('rom', '')
            except (OSError, ValueError, TypeError, AttributeError):
                pass                            # no batch ran there, or its record is damaged: the reports name their ROM

    # --- first pass: the reports ------------------------------------------------------------------------------------------
    def keep_unchanged(self, folder, signature) -> bool:
        """A folder as the last scan left it: its games are in the inventory already, nothing of it is read."""
        kept = self.folders.unchanged(folder, signature, self.by_path)
        if kept is None or kept.get('waiting') and self.rebuild:
            return False
        said = kept.get('unknown')
        self.unknown.update(said if isinstance(said, dict) else {})
        self.told.kept(key for key in kept['games'] if self.wanted(self.by_path[key].system))         # (a folder no machine names holds several)
        self.found.update(kept['games'])
        self.count += len(kept['games'])
        self.unidentified.extend(Path(path) for path in kept['unidentified'])
        self.progress(self.count)
        return True

    def claim_folder(self, folder, names, signature):
        """Read this folder's reports, set its duplicates aside, and list the games whose executable is there."""
        read, reused, foreign = self.read_reports(folder)
        if self.rebuild and not self.cancel.is_set() and self.root_of(folder) is not None:
            # A real report whose executable is gone takes back that game's executable a rebuilt report names (renamed by
            # the player, or a cover applied to it): before any merge, so it is never set aside for the rebuilt one.
            read = claim_rebuilt(folder, read, names, foreign)
            # One folder per game (F-V11): the duplicates of a game's report folder, left by a converter that named them
            # after the row's title, are moved out of the listing (report_folders.retire_duplicates), nothing deleted.
            moved = merge_reports(folder, read, names, foreign)
            if moved:
                reused -= {entry[3].key for entry in read if os.path.normcase(str(entry[0])) in moved}
                read = [entry for entry in read if os.path.normcase(str(entry[0])) not in moved]
                signature, names = self.look(folder)
        claims, reports = {}, {}
        bundles = (folder / 'datas' / 'bundles').is_dir()
        for report, info, name, game in read:
            if Path(game.executable).name not in names:
                if not game.rebuilt:
                    self.orphans.setdefault((os.path.normcase(str(folder)), game.identity), []).append(report)
                    self.strays.setdefault(game.identity, game)
                continue
            if self.may_be_bundle(game, info, bundles) and self.bundle(game.executable):       # a stale report naming a bundle's file never makes it that game (S4)
                continue
            reports[name] = [info.st_size, info.st_mtime_ns, game.key]
            claims.setdefault(game.key, []).append(game)
        for games in claims.values():
            if self.cancel.is_set():
                break
            self.list_claimed(folder, games, reused)
        self.parsed.clear()                     # nothing reads them after their folder: 66 KB each
        self.deferred.append((folder, names, signature, reports))

    def bundle(self, path) -> bool:
        self.told.opening(path)
        return is_bundle(Path(path))

    def may_be_bundle(self, game, report, bundles) -> bool:
        """Whether the executable a report names has to be opened to know that it is no bundle. The first opening of each file costs about a second on a
        hard disk (an antivirus reads it whole): from 24 December 2026 every executable of a folder read again was opened for this, 47 s for 50 games.
        So: not one listed already as it is, and else only where a bundle can be: beside `bundles` (datas/bundles: a bundle makes it, and makes it again
        when it is played, bundle_files.Finder), a file put there after the report that names it, or one far older than it whose size the report does
        not say (a bundle restored from a backup)."""
        try:
            stat = os.stat(game.executable)
        except OSError:
            return False
        row = self.by_path.get(game.key)
        if row is not None and row.modified and (row.size, row.modified) == (stat.st_size, stat.st_mtime_ns):
            return False
        if bundles or stat.st_mtime_ns > report.st_mtime_ns:
            return True
        return report.st_mtime_ns - stat.st_mtime_ns > DAY and stat.st_size not in report_sizes(self.parsed.get(os.path.normcase(game.report)))

    def read_reports(self, folder):
        """(the folder's reports: (report, its stat, its name, its Game); the keys of the rows taken as they are; the games a
        later converter's report names there). A report as the last scan read it (same size and date) gives its row as it is:
        in a folder where one game was added, the others are not read again (refresh_changed, run after a scan, checks their
        files as the automatic refresh does)."""
        from .report_folders import report_files
        known, read, reused, foreign = self.folders.reports(folder), [], set(), set()
        for report in report_files(folder):
            if linked(report):
                continue
            try:
                info = report.stat()
                name = f'{report.parent.name}/{report.name}'
                row = self.row_of(folder, report, info, known.get(name))
                if row is not None:
                    reused.add(row.key)
                read.append((report, info, name, row if row is not None else self.read_report(report, folder)))
            except (OSError, ValueError, TypeError, KeyError) as exc:
                if isinstance(exc, OSError):
                    self.skip(folder)           # not readable now
                later = later_report(report)
                if later:
                    foreign.add(later)          # a later converter's report: nothing of that game is moved
                    self.later_game(folder, report)
        return read, reused, foreign

    def read_report(self, report, folder, source=''):
        return game_from_report(report, folder, source=source, keep=lambda data: self.parsed.update({os.path.normcase(str(report)): light_report(data)}))

    def later_game(self, folder, report):
        try:
            name = read_json(report).get('executable')
            if isinstance(name, str) and name and Path(name).name == name and (folder / name).is_file():
                self.unknown[str(folder / name)] = 'later'
        except (OSError, ValueError, TypeError, AttributeError):
            pass

    def row_of(self, folder, report, info, last):
        """The inventory's row of a report unchanged since the last scan read it (`last`: size, date, key); None otherwise."""
        row = self.by_path.get(last[2]) if isinstance(last, list) and len(last) == 3 else None
        same = (row is not None and last[:2] == [info.st_size, info.st_mtime_ns] and row.report
                and os.path.normcase(row.report) == os.path.normcase(str(report)) and self.folders.trusts(folder, row))
        return row if same else None

    def list_claimed(self, folder, games, reused):
        """List the game of one executable from the reports that name it."""
        if not self.wanted(games[0].system):
            self.skip(folder)
            return
        if len(games) == 1 and games[0].key in reused:
            self.listed(games[0].key)
            return
        # Several reports name this executable. Its embedded identity settles which game it is when they disagree; else,
        # and among reports of one game, the one the conversion wrote wins over one the scan rebuilt, then the newest:
        # the game is always listed, never dropped for the disagreement (F-V11).
        from .batch import _embedded_export_identity
        actual = _embedded_export_identity(Path(games[0].executable)) if len({g.identity for g in games}) > 1 else None
        game = max([g for g in games if g.identity == actual] or games,
                   key=lambda g: (not g.rebuilt, modified(g.report), os.path.normcase(g.report)))
        game.source = game.source or self.sources.get((game.system, game.identity), '')
        cached = self.by_key.get((game.key, game.identity))
        if cached:
            for field in ('size', 'modified', 'digest', 'receipt_hash', 'status'):
                setattr(game, field, getattr(cached, field))
        self.inventory.remember(game)
        self.track(game)
        try:
            refresh(game, self.preferences, report=self.parsed.get(os.path.normcase(game.report)))
        except (OSError, ValueError, TypeError, KeyError):
            game.status = 'unreadable'
        self.listed(game.key)

    # --- second pass: the executables no report claimed -------------------------------------------------------------------
    def finish_folder(self, folder, names, signature, reports):
        before = len(self.rebuilt)
        self.told.reading(folder, folder_system(folder) or '')
        unnamed = self.recover_folder(folder, names)
        self.told.folder_done(0)
        for path in [path for path in self.unknown if os.path.normcase(path) in self.found]:
            del self.unknown[path]              # listed all the same, without its report
        # kept for the next scan, unless it was cut short or wrote reports here (read once more, as written)
        here = os.path.normcase(str(folder))
        if (not self.cancel.is_set() and len(self.found) < MAX_GAMES and len(self.rebuilt) == before
                and here not in self.partial):
            rows = [self.by_path[key] for key in self.found if os.path.dirname(key) == here]
            self.folders.keep(folder, signature, rows, unnamed, reports, waiting=not self.rebuild and any(row.reportless for row in rows),
                              unknown={path: why for path, why in self.unknown.items() if os.path.normcase(os.path.dirname(path)) == here})

    def recover_folder(self, folder, names) -> list:
        """List the folder's report-less executables; those that look like ours but cannot be named, returned.

        Moved or copied executables whose reports did not come with them (29 November 2026: six games copied to a second PC
        without `datas/reports` were listed nowhere). From the ROM identity they embed, the scan rebuilds their report beside
        them (rebuild_report, Arthur: « il faut les recréer à la volée »); where it cannot be written the row is listed
        « Report missing » (Game.reportless). Without that identity nothing can name a game: an exe of a console folder that
        carries our notice is only counted, for the status line (`unidentified`)."""
        unnamed, console = [], folder_system(folder)
        memo = ExeIndex(folder, self.cancel) if not self.cancel.is_set() else None
        waiting = list(reversed(names))
        while waiting:
            name = waiting.pop()
            if self.cancel.is_set() or len(self.found) >= MAX_GAMES:
                break
            path = folder / name
            if os.path.normcase(str(path)) in self.found:
                continue
            self.told.file(path)
            if linked(path) or path.suffix.lower() in NOT_GAMES:
                continue
            try:
                if not self.recover(path, memo, console):
                    unnamed.append(path)
            except IndexWrong:
                waiting.append(name)            # once more, with what the file itself says
            except Stopped:
                self.skip(folder)
                break
            except OSError:
                self.unknown[str(path)] = 'unreadable'
                self.skip(folder)               # not readable now (in use, a NAS): looked at again next time
            except (ValueError, TypeError):
                continue
        # The index is written only where the scan may write a report: not while a conversion runs (`rebuild` False), not in a
        # folder that holds exports of a later converter, not outside the scanned roots. The in-memory index serves the scan.
        if memo is not None and self.rebuild and folder not in self.locked and self.root_of(folder) is not None:
            memo.save(set(names))
        self.unidentified.extend(unnamed)
        return unnamed

    def recover(self, path, memo, console) -> bool:
        """List the game of one report-less executable; False when it looks like ours but nothing names its game."""
        facts = memo.read(path, path.stat())
        if not facts['platform'] or facts.get('bundle'):
            return True                         # no program, or a bundle (docs/BUNDLES.md): known, never « unidentified »
        identity, record = facts['identity'], None
        if not identity and 'record' in facts:
            record = facts['record']
            named = trailer_identity(record)
            if named is not None and (console is None or named[0] == console):
                identity = named[1]
        if not identity:
            # (out of a machine's folder, only what this read said: no file is read again for it)
            ours = memo.branded(path, facts) if console else facts.get('branded')
            if ours is not None and (console or self.within):
                self.unknown.setdefault(str(path), 'no_identity' if ours else 'not_ours')
            return not (console and ours)
        old = self.by_identity.get(identity) or self.strays.get(identity)
        system = old.system if old is not None else console or (trailer_identity(record) or (None,))[0]
        if not system:
            self.unknown[str(path)] = 'no_system'
            return False                        # ours (its marker), but no console folder names its machine
        if not self.wanted(system):
            self.skip(path.parent)
            return True
        # Only what the file itself proves: a report of another copy (the folder it was moved from) describes
        # that copy, so the level, version and interpreter share it gave are not carried over.
        title = old.title if old is not None else path.stem if path.suffix.lower() == '.exe' else path.name
        known = game_titles.saved(system, identity)        # a title the player typed, or a cover search learned
        title = known.text if known is not None else title
        source = (old.source if old is not None else '') or self.sources.get((system, identity), '')
        report = self.report_for(path, memo, facts, system, identity, title, record)
        game = (game_from_report(report, path.parent, source=source) if report is not None
                else Game(str(path), system, identity, title, source=source))
        self.inventory.remember(refresh(game, self.preferences))
        self.track(game)
        self.listed(game.key)
        return True

    def report_for(self, path, memo, facts, system, identity, title, record):
        """The report a report-less executable gets: the real one of its conversion, else one rebuilt from what it embeds;
        None when nothing may be written (`rebuild` False, a later converter's game) or can be."""
        from .batch import newer_export
        folder = path.parent
        if not self.rebuild:
            return None
        if newer_export(folder, identity, [path]):
            # No report is written over what a later converter made: it would name a machine of this one.
            self.locked.add(folder)
            return None
        # An executable the player renamed: the real report of its conversion, whose executable is gone, names it
        # again when its receipt is this very file (F-V11), so the row keeps every figure that report holds.
        lost = self.orphans.get((os.path.normcase(str(folder)), identity), ())
        if lost:
            if memo.disproved(path, facts):
                raise IndexWrong(path.name)
            report = claim_orphan(path, lost, identified=True, actual=(memo.whole(path) or (None,))[0])
            if report is not None:
                return report
        report = rebuild_report(path, system, identity, title, record=record, root=self.root_of(folder),
                                disproved=lambda: memo.disproved(path, facts), facts=lambda: memo.whole(path))
        if report is not None:
            self.rebuilt.append(path)
        return report

    # --- last: the rows whose executable is gone --------------------------------------------------------------------------
    def drop_gone(self):
        """Reconcile all saved paths, including stale aliases outside the new scan roots. Nothing is pruned by an interrupted
        scan, nor under an unavailable drive or subtree."""
        if self.cancel.is_set() or None in self.errors or len(self.found) >= MAX_GAMES:
            return
        for game in self.inventory.snapshot():
            path = Path(game.executable)
            if not self.wanted(game.system) or self.within and self.root_of(path.parent) is None:
                continue
            try:
                path.stat()
                continue
            except FileNotFoundError:
                game.status = 'missing'
            except OSError:
                game.status = 'missing'
                continue
            # (asked of the disk now: that its folder was walked at the count says nothing of a drive unplugged since)
            if not any(path.is_relative_to(root) for root in self.errors if root is not None) and gone(path):
                self.inventory.leave(game)
