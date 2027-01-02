"""Per-game build projects under the converter's workspace (ROOT/.build).

Every conversion builds its game in a project folder of its own: generated C,
object files, raw executables and validation runs, 25 MB to several hundred MB
per game. Once the game is copied to the games folder nothing reads that
project again: learned paths live in the library under ``datas``, and reports
keep its paths as text only. Retro-Recomp removes it after a successful
publication (``release_build``) and lists and removes, on request, the projects
earlier conversions left (``leftover_projects`` / ``remove_projects``, Options
> Common > Disk space).

Only folders positively identified as one game's project are touched, by an
explicit rule per console (``classify``). Shared caches (``.deps``,
``.build/native-source``, ``nes-compiler``, ``megadrive-compiler``, the step
decoders, ``neogeo-preparation``, ``cps1-reference``, the X68000 SDK bases),
research and test folders never match. Links and junctions are never followed,
nothing outside ``ROOT/.build`` is accepted, and a project touched within the
last hour (``RECENT_SECONDS``) or locked by a running CPS-1, PC Engine or X68000 conversion
is kept, since another Retro-Recomp process may still be using it.
``RETRO_RECOMP_KEEP_BUILD=1`` (or ``--keep-build``) keeps projects for the
developer checks that read them after a conversion.

What earlier versions left goes by itself too (``leftovers``, which decides what and when with the rules of this module), the
shared bases of former engine revisions included (``former_bases``, ``remove_base``): those are no game's project, and no list
of projects shows them.

The last section, "build tools and caches", is the other action of Options >
Common > Disk space: it removes everything a packaged installation downloaded
or built beside itself (``datas/tools``, ``.deps``, ``.build``) and nothing
else, so that Retro-Recomp can be removed cleanly. Games, settings and
discoveries are never in those folders. The next conversion offers to install
the tools again and prepares ``.deps`` on demand.
"""
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import time
import uuid

from .paths import ROOT

KEEP_VARIABLE = 'RETRO_RECOMP_KEEP_BUILD'
# A project touched this recently may belong to a conversion running in
# another Retro-Recomp process sharing this workspace: it is kept.
RECENT_SECONDS = 3600
# A removal first renames the project to this name, so a new conversion of the
# same game starts in a fresh folder; an interrupted removal is finished later.
REMOVING = '.retro-recomp-removing-'

# One rule per console, on the folder names the converters create:
#   sms/gg  core.py            sms_<title>_<CRC32>_<sha12>[_banked]
#   gb      gameboy.py         gb_<title>_<sha12>_<engine8>
#   gba     gba_conversion.py  gba_<title>_<sha12>_<engine8>
#   nes     nes.py             nes_<title>_<sha12>_<engine8>[_ntsc|_pal]
#   md      console16.py       md-rom-<sha64>, md-<exact-ROM catalogue id>
#   snes    supernintendo.py   snes-rom-<sha16|32|64>, snes-<exact-ROM catalogue id>
#   ng      neogeo_build.py    ng-<cart+BIOS identity20>[-native|-<random8>]
#   cps1    cps1_conversion.py cps1/<set>-<sha12>
#   cps2    cps1_conversion.py cps2/<set>-<sha12>
#   sys16   sys16_conversion   sys16/<set>-<sha12>, sys18/<set>-<sha12>  (stage 1 builds nothing yet: the conversion confirms this rule)
#   pce     pce_conversion.py  pce/<sha12>
#   psx     psx_conversion.py  psx/<sha12>; psxr/<sha12> for its second core (psxr_conversion.py), beside the engine's shared `engine-...`
#   msx     msx_conversion.py  msx/<sha12>-<BIOS8>         (MSX and MSX2 alike)
#   sg1000  sg1000_conversion  sg1000/<sha12>             (the reference, the headless check and the game; the machine's conversion)
#   coleco  coleco_conversion  coleco/<sha12>-<BIOS8>      (as the SG-1000's, and the player's BIOS: the MSX's folder name)
#   cpc     cpc_conversion     cpc/<sha12>                (as the SG-1000's: the firmware's code is generated again at each conversion)
#   sys32   arcade_conversion  sys32/<set>-<sha12>         (the CPS-1's layout, by its set)
#   s32x    s32x_conversion    s32x/<sha12>
#   sys24   arcade_conversion  sys24/<set>-<sha12>         (the CPS-1's layout, by its set)
#   xboard  arcade_conversion  xboard/<set>-<sha12>        (the same)
#   yboard  arcade_conversion  yboard/<set>-<sha12>        (the same)
#   gx400   arcade_conversion  gx400/<set>-<sha12>         (the same)
#   mitchell arcade_conversion mitchell/<set>-<sha12>      (the same)
#   cd32    amiga_cd32_conversion  cd32/<sha12>, and cd32/<sha12>-chips for its second core (amiga_cd32_chips); cdtv/ the same
#   scummvm scummvm_export.py  scummvm/<sha12>
#   gnw     gamewatch_conversion  gnw/<sha12>
#   x68     x68000_conversion  x68/<win|win-llvm|linux>/<SDK12>/<machine16>
#   amiga   amiga_conversion   amiga/<win|win-llvm|linux|linux-anvil>/<SDK12>/<sha16>
#   n64     n64_conversion     n64/<win|win-llvm|linux>/<SDK12>/<sha16>
#   atarist atarist_conversion atarist/<win|win-llvm|linux|linux-anvil>/<SDK12>/<sha16>/<TOS16>
#                              (the <SDK12> base is shared: only the game below)
#   c64     c64_conversion     c64/<win|win-llvm|linux>/<SDK12>/<sha16>/<ROMs12>
#                              (the Atari ST's layout, the ROMs' tag being 12 hex; beside the games, the base keeps `reference/`
#                              and the host's `core-<12 hex>/`: shared, never a game's project)
_SEGA = re.compile(r'(sms|gg)_.+_[0-9A-F]{8}_([0-9a-f]{12})(?:_banked)?')
_GB = re.compile(r'gb_.+_([0-9a-f]{12})_[0-9a-f]{8}')
_GBC = re.compile(r'gbc_.+_([0-9a-f]{12})_[0-9a-f]{8}')
_GBA = re.compile(r'gba_.+_([0-9a-f]{12})_[0-9a-f]{8}')
_NES = re.compile(r'nes_.+_([0-9a-f]{12})_[0-9a-f]{8}(?:_(?:ntsc|pal))?')
_MD = re.compile(r'md-rom-([0-9a-f]{64})')
_SNES = re.compile(r'snes-rom-([0-9a-f]{16}|[0-9a-f]{32}|[0-9a-f]{64})')
_NG = re.compile(r'ng-([0-9a-f]{20})(?:-native|-[0-9a-f]{8})?')
_CPS1 = re.compile(r'[0-9a-z_]+-([0-9a-f]{12})')
_PCE = re.compile(r'([0-9a-f]{12})')
_X68_HOST = re.compile(r'win(?:-llvm)?|linux(?:-anvil)?')      # each compiler's own folder (toolchain.suffix)
_X68_SDK = re.compile(r'[0-9a-f]{12}')
_X68_GAME = re.compile(r'[0-9a-f]{16}')
_MSX = re.compile(r'([0-9a-f]{12})-[0-9a-f]{8}')
# The whole name is the key: a disc's project on each of the machine's two cores is another game's (amiga_cd32_chips.Chips.folder).
_AMIGA_CD = re.compile(r'([0-9a-f]{12}(?:-chips)?)')
# Machines whose project is <machine>/<12 hex>[-...]: (folder, pattern).
_FLAT = (('cps1', _CPS1), ('cps2', _CPS1), ('sys16', _CPS1), ('sys18', _CPS1), ('sys32', _CPS1), ('sys24', _CPS1), ('xboard', _CPS1), ('yboard', _CPS1), ('s32x', _PCE), ('pce', _PCE), ('pcecd', _PCE), ('psx', _PCE), ('psxr', _PCE), ('msx', _MSX), ('cpc', _PCE), ('scummvm', _PCE), ('gnw', _PCE),
         ('zxs', _MSX),   # the ZX Spectrum: laid out as the MSX's, on the same Z80 chain
         ('konami', _CPS1), ('gx400', _CPS1),   # the Konami boards: konami/<set>-<sha12>, as the CPS-1's
         ('mitchell', _CPS1),   # Mitchell's Kabuki board: mitchell/<set>-<sha12>
         ('megacd', _PCE),   # the Mega-CD: megacd/<sha12>
         ('sg1000', _PCE),   # the SG-1000: <sha12>, no BIOS
         ('cdi', _PCE),      # the Philips CD-i (in development): cdi/<sha12>
         ('saturn', _PCE),   # the Sega Saturn: saturn/<sha12>
         ('cd32', _AMIGA_CD),   # the Amiga CD32: cd32/<sha12>[-chips]
         ('cdtv', _AMIGA_CD),   # the Commodore CDTV: cdtv/<sha12>[-chips]
         ('coleco', _MSX))   # the ColecoVision (in development): <sha12>-<BIOS8>, laid out as the MSX's
# Machines whose project sits below a shared base <machine>/<host>/<SDK12>/: how many folders the game takes there.
_BASED = {'x68': 1, 'amiga': 1, 'n64': 1, 'atarist': 2, 'c64': 2}
# The shape of the last folder of a project on a shared base, where it is not the game's 16 hex (the Commodore 64's ROMs tag).
_BASED_LAST = {'c64': re.compile(r'[0-9a-f]{12}')}
# A profile that shares another one's build folder (the MSX2 converts with the MSX's converter, the Amiga 1200 with the Amiga's).
_FOLDER_OF = {'msx2': 'msx', 'msx2plus': 'msx', 'a1200': 'amiga'}
# The build folder of a machine's second core, where it is not the machine's own.
_SECOND = {'psxr': 'psx'}
# What a shared base and the engine folders beside it hold, whole names: a folder with anything else in it is left alone.
_BASE_HOLDS = {
    'amiga': re.compile(r'reference|reference-lock|vamiga|vamiga-lock|core-[0-9a-f]{12}'),
    'n64': re.compile(r'reference|reference-lock'),
    'atarist': re.compile(r'reference|reference-lock'),
    'c64': re.compile(r'reference|reference-lock'),
    'x68': re.compile(r'sdk|discovery|discovery-lock|machine-[0-9a-f]{7}|machine-lock'),
}
_ENGINES = {
    'n64': ('core-', re.compile(r'build|core|core-lock|files\.json|ready\.json')),
    'atarist': ('hatari-', re.compile(r'hatari|hatari-lock')),
    'c64': ('core-', re.compile(r'build|core|core-lock|rr-ready\.json')),
}
_REMOVING = re.compile(re.escape(REMOVING) + r'[0-9a-f]{16}')
_SHA = re.compile(r'[0-9a-f]{64}')


@dataclass(frozen=True)
class Project:
    """One per-game project: its console, apparent size and whether it is kept
    (recently used, or locked by a conversion in progress)."""
    path: Path
    system: str
    size: int
    in_use: bool = False
    written: float = 0.0    # the date of its newest file (`_dates`)


def build_root(root: Path | None = None) -> Path:
    return Path(os.path.abspath(root or ROOT)) / '.build'


# --- a conversion of another process ------------------------------------------------------------------------------------

RUNS = 'conversions.lock'       # in .build: a byte of it for each process that converts, the whole of it to take a folder away
RUN_SLOTS, RUN_WAIT = 64, 10.0


class ConversionRuns(Exception):
    """Another process converts in this workspace, or it cannot be told (never an OSError: no folder is in cause)."""


def _take(file, shared: bool):
    """One lock on RUNS, asked once: what gives it back, or None. The system gives it back too, however the process ends."""
    try:
        if os.name != 'nt':
            import fcntl
            fcntl.flock(file, (fcntl.LOCK_SH if shared else fcntl.LOCK_EX) | fcntl.LOCK_NB)
            return lambda: fcntl.flock(file, fcntl.LOCK_UN)
        import msvcrt               # which has no shared lock: a byte each
        count = 1 if shared else RUN_SLOTS

        def ask(slot, mode):
            file.seek(slot)
            msvcrt.locking(file.fileno(), mode, count)
        for slot in range(RUN_SLOTS) if shared else (0,):
            try:
                ask(slot, msvcrt.LK_NBLCK)
                return lambda: ask(slot, msvcrt.LK_UNLCK)
            except OSError:
                continue
    except OSError:
        pass
    return None


@contextmanager
def hold_work_folders(root: Path | None = None):
    """Held by a process for as long as it converts: the automatic clean-up of a window then takes no folder away. Ten machines hold no
    lock in theirs. Only in a packaged installation, the one that is cleaned (or `root`). It waits for a folder that is being renamed,
    a moment, and never stops a conversion: without the lock, it converts all the same."""
    root, file, give_back = root or managed_root(), None, None
    try:
        if root is not None:
            build_root(root).mkdir(parents=True, exist_ok=True)
            file = open(build_root(root) / RUNS, 'a+b')
            until = time.monotonic() + RUN_WAIT
            while (give_back := _take(file, True)) is None and time.monotonic() < until:
                time.sleep(.05)
    except OSError:
        pass
    try:
        yield
    finally:
        if file is not None:
            with file:
                if give_back is not None:
                    give_back()


@contextmanager
def no_run_begins(root: Path):
    """Held while a folder leaves its name: no other process converts, and one that starts waits. Else ConversionRuns."""
    try:
        file = open(build_root(root) / RUNS, 'a+b')
    except OSError as error:
        raise ConversionRuns from error
    with file:
        give_back = _take(file, False)
        if give_back is None:
            raise ConversionRuns
        try:
            yield
        finally:
            give_back()


@lru_cache(maxsize=2)
def _catalogue(system: str) -> dict[str, str]:
    """Exact-ROM catalogue folders of a 16-bit console: {id: ROM SHA-256}."""
    try:
        if system == 'md':
            from .megadrive import PROFILES
        else:
            from .supernintendo import PROFILES
    except ImportError:
        return {}
    return {profile['id']: sha for sha, profile in PROFILES.items() if isinstance(profile.get('id'), str)}


def classify(parts) -> tuple[str, str] | None:
    """(console, ROM key) when a path under .build, given as its parts, is one
    game's project by name; None for anything else. The key is the SHA-256
    prefix the folder carries (the Neo Geo cartridge+BIOS identity, the X68000
    machine identity)."""
    parts = tuple(parts)
    if len(parts) == 1:
        name = parts[0]
        for pattern, system in ((_GB, 'gb'), (_GBC, 'gbc'), (_GBA, 'gba'), (_NES, 'nes'), (_MD, 'md'), (_SNES, 'snes'), (_NG, 'ng')):
            if match := pattern.fullmatch(name):
                return system, match[1]
        if match := _SEGA.fullmatch(name):
            return match[1], match[2]
        if _REMOVING.fullmatch(name):
            return 'removing', ''
        for system in ('md', 'snes'):
            if name.startswith(system + '-'):
                sha = _catalogue(system).get(name[len(system) + 1:])
                if sha:
                    return system, sha
        return None
    if len(parts) == 2:
        for folder, pattern in _FLAT:
            if parts[0] == folder and (match := pattern.fullmatch(parts[1])):
                return _SECOND.get(folder, folder), match[1]
        return None
    depth = _BASED.get(parts[0])
    if (depth and len(parts) == 3 + depth and _X68_HOST.fullmatch(parts[1]) and _X68_SDK.fullmatch(parts[2])
            and all(_X68_GAME.fullmatch(part) for part in parts[3:-1])
            and (_BASED_LAST.get(parts[0]) or _X68_GAME).fullmatch(parts[-1])):
        return parts[0], parts[3]
    return None


def _system_folder(system: str) -> str:
    return _FOLDER_OF.get(system, system)


def _link(info) -> bool:
    # FILE_ATTRIBUTE_REPARSE_POINT also covers Windows junctions.
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, 'st_file_attributes', 0) & 0x400)


def _native(path) -> str:
    """Absolute path; on Windows in its long form, as MSBuild trees exceed 260."""
    text = os.path.abspath(path)
    if os.name != 'nt' or text.startswith('\\\\?\\'):
        return text
    if text.startswith('\\\\'):
        return '\\\\?\\UNC\\' + text[2:]
    return '\\\\?\\' + text


def _relative(path, build: Path) -> tuple[str, ...] | None:
    """Parts of ``path`` below ``build``, compared without following links."""
    text, base = os.path.abspath(path), os.path.abspath(build)
    prefix = os.path.normcase(base).rstrip(os.sep) + os.sep
    if not os.path.normcase(text).startswith(prefix):
        return None
    return tuple(part for part in text[len(prefix):].split(os.sep) if part)


def _checked(path, build: Path, rule=classify) -> tuple[str, ...] | None:
    """The project's parts below .build after every safety check; None when it
    no longer exists. Refuses (ValueError) anything outside .build, anything
    that is not a per-game project (``rule``), and links or junctions on the way."""
    parts = _relative(path, build)
    if not parts:
        raise ValueError(f'Not inside the build folder: {path}')
    if rule(parts) is None:
        raise ValueError(f'Not a per-game build project: {path}')
    current = build
    for part in ('', *parts):
        current = current / part if part else current
        try:
            info = os.lstat(_native(current))
        except FileNotFoundError:
            return None
        if _link(info):
            raise ValueError(f'Link or junction, not followed: {current}')
        if not stat.S_ISDIR(info.st_mode):
            raise ValueError(f'Not a folder: {current}')
    return parts


def _measure(path, cancel=None) -> tuple[int, float]:
    """Apparent size and newest modification time; links count for nothing."""
    return _dates(path, cancel)[:2]


def _dates(path, cancel=None) -> tuple[int, float, float]:
    """`_measure`, then the newest date of its files alone (the folder's where it holds none). A folder is dated again when something
    leaves it, and when it is copied with its installation; a file keeps the date it was written."""
    top = _native(path)
    total, newest, written = 0, os.lstat(top).st_mtime, 0.0
    stack = [top]
    while stack:
        if cancel is not None and cancel.is_set():
            raise InterruptedError('Measurement cancelled.')
        try:
            with os.scandir(stack.pop()) as entries:
                for entry in entries:
                    try:
                        info = entry.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    newest = max(newest, info.st_mtime)
                    if _link(info):
                        continue
                    if stat.S_ISDIR(info.st_mode):
                        stack.append(entry.path)
                    else:
                        total += info.st_size
                        written = max(written, info.st_mtime)
        except OSError:
            continue
    return total, newest, written or newest


def _locked(path: Path, system: str) -> bool:
    """A conversion in progress holds an entry lock on its project: in the project itself (the flat machines) or in its
    ``lock`` folder (the machines on a shared base)."""
    lock = path / 'lock' / 'entry.lock' if system in _BASED else path / 'entry.lock'
    if not lock.is_file():
        return False
    from .library import entry_lock
    try:
        with entry_lock(lock.parent, timeout=0):
            return False
    except (TimeoutError, OSError):
        return True


def _unlink(path: str) -> None:
    try:
        os.unlink(path)
    except PermissionError:
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
        os.unlink(path)


def _rmdir(path: str) -> None:
    try:
        os.rmdir(path)
    except PermissionError:
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD | stat.S_IEXEC)
        os.rmdir(path)


def _delete_tree(top: str) -> None:
    """Remove a folder; a link or junction inside is removed itself, never
    followed. Read-only files (Git checkouts) are made writable first."""
    with os.scandir(top) as entries:
        children = list(entries)
    for entry in children:
        info = entry.stat(follow_symlinks=False)
        if _link(info):
            try:
                os.unlink(entry.path)
            except OSError:
                os.rmdir(entry.path)    # a directory link or junction
        elif stat.S_ISDIR(info.st_mode):
            _delete_tree(entry.path)
        else:
            _unlink(entry.path)
    _rmdir(top)


def _remove(path, build: Path, *, keep_recent: bool, cancel=None, written_known: float | None = None, gate=nullcontext) -> tuple[str, int]:
    """('removed' | 'in_use' | 'missing', bytes). ValueError when refused;
    OSError when the removal stopped part way (finished by a later removal).
    ``written_known``: the date it was decided on, a folder written since is kept. ``gate``: see `_discard`."""
    parts = _checked(path, build)
    if parts is None:
        return 'missing', 0
    path = build.joinpath(*parts)
    system = classify(parts)[0]
    size, newest, written = _dates(path, cancel)
    if (keep_recent and system != 'removing' and newest > time.time() - RECENT_SECONDS) or (written_known is not None and written > written_known) or _locked(path, system):
        return 'in_use', size
    outcome = _discard(path, build, size, renamed=system == 'removing', gate=gate)
    if outcome[0] == 'removed' and _BASED.get(system, 1) > 1:
        try:
            os.rmdir(_native(path.parent))    # the game's folder once its last TOS (Atari ST) is gone
        except OSError:
            pass
    return outcome


def _discard(path: Path, parent: Path, size: int, *, renamed: bool = False, gate=nullcontext) -> tuple[str, int]:
    """Remove a folder in two steps: rename it to a unique name beside the
    others (so nothing ever sees a half-deleted folder under its real name),
    then delete it. ('removed' | 'in_use' | 'missing', bytes).
    ``gate`` gives what the rename is made in: held, no conversion of this converter begins; it may refuse by raising."""
    target = path
    if not renamed:
        target = parent / (REMOVING + uuid.uuid4().hex[:16])
        # Windows refuses to rename a folder while a process has a file open
        # in it: that project is in use. The retries cover antivirus scans.
        for attempt in range(3):
            try:
                with gate():
                    os.rename(_native(path), _native(target))
                break
            except FileNotFoundError:
                return 'missing', 0
            except OSError:
                if attempt == 2:
                    return 'in_use', size
                time.sleep(.25)
    else:
        with gate():                # another process may be removing it: not beside it
            pass
    _delete_tree(_native(target))
    return 'removed', size


def _megabytes(count: int) -> str:
    return f'{count / 1048576:.1f} MB' if count >= 104858 else f'{count / 1024:.0f} KB'


# ------------------------------------------------------- after a publication

def _owner(path: Path, system: str) -> str | None:
    """The full ROM SHA-256 a Neo Geo or SNES project records, if any."""
    try:
        if system == 'ng':
            value = json.loads((path / 'input.json').read_text(encoding='utf-8'))['source']['sha256']
        else:
            value = json.loads((path / 'generation-identity.json').read_text(encoding='utf-8'))['rom']
        return value if isinstance(value, str) and _SHA.fullmatch(value) else None
    except (OSError, ValueError, KeyError, TypeError):
        pass
    cartridge = path / 'cartridge.sfc'
    if system == 'snes' and cartridge.is_file():
        try:
            with cartridge.open('rb') as file:
                return hashlib.file_digest(file, 'sha256').hexdigest()
        except OSError:
            return None
    return None


def _amiga_folders(sha256: str, system: str = '') -> tuple[str, ...]:
    """The names one install's project has below an Amiga base: one archive may be converted for two machines and on two cores, each in a folder of
    its own, which the machine of the conversion names (amiga_conversion.VAmiga.work). ``system``: those of this machine alone."""
    from types import SimpleNamespace
    from .amiga_chips_game import MACHINES, Chips
    from .amiga_conversion import MODELS, VAMIGA
    source = SimpleNamespace(sha256=sha256)
    return tuple(machine.work(Path(), source, model).name for model in MODELS.values() if system in ('', model.system)
                 for machine in (VAMIGA, *([Chips(model.system)] if model.system in MACHINES else [])))


def _same_rom(system: str, key: str, sha256: str, path: Path, machine: str = '') -> bool:
    if system == 'x68':
        return bool(machine) and key == machine[:16]
    if system in ('cd32', 'cdtv'):
        return key[:12] == sha256[:12]
    # what the layouts above say of each machine, so that a machine with a layout is never forgotten here
    if system in ('sms', 'gg', 'gb', 'gbc', 'gba', 'nes') or system in dict(_FLAT):
        return key == sha256[:12]
    if system == 'amiga':
        return key in _amiga_folders(sha256)
    if system in _BASED:
        return key == sha256[:16]
    if system == 'md':
        return key == sha256
    if system == 'snes':
        return key == sha256 or (len(key) < 64 and sha256.startswith(key) and
                                 _owner(path, 'snes') in (sha256, None))
    if system == 'ng':
        return _owner(path, 'ng') == sha256
    return False


def report_project(system: str, report: dict, root: Path | None = None) -> Path | None:
    """The per-game project a conversion report names (build_directory, else
    build_executable at any depth: Visual Studio and Ninja builds differ)."""
    build = build_root(root)
    system = _system_folder(system)
    for key in ('build_directory', 'build_executable'):
        value = report.get(key)
        if not isinstance(value, str) or not value:
            continue
        parts = _relative(value, build)
        for depth in range(1, len(parts or ()) + 1):
            found = classify(parts[:depth])
            if found:
                return build.joinpath(*parts[:depth]) if found[0] == system else None
    return None


def _subfolders(path: Path):
    """Real subfolders; nothing below a link or junction."""
    try:
        if _link(os.lstat(_native(path))):
            return []
        with os.scandir(_native(path)) as entries:
            return sorted(entry.name for entry in entries
                          if entry.is_dir(follow_symlinks=False) and not _link(entry.stat(follow_symlinks=False)))
    except OSError:
        return []


def game_projects(system: str, sha256: str, report: dict, root: Path | None = None) -> list[Path]:
    """The project this conversion's report names, then the same cartridge's
    projects left by earlier versions (another engine revision, title, video
    standard or back end). Empty unless the report names its project and that
    project carries this ROM's identity."""
    build = build_root(root)
    system = _system_folder(system)
    if not _SHA.fullmatch(sha256 or ''):
        return []
    machine = report.get('source_identity', '') if system == 'x68' else ''
    machine = machine if isinstance(machine, str) and _SHA.fullmatch(machine) else ''
    project = report_project(system, report, root)
    if project is None:
        return []
    key = classify(_relative(project, build))[1]
    # The report itself names this project: a Neo Geo project that does not
    # record its source yet still belongs to this conversion.
    if not (_same_rom(system, key, sha256, project, machine) or
            system == 'ng' and _owner(project, 'ng') is None):
        return []
    found = [project]
    if any(system == folder for folder, _ in _FLAT) or system in _BASED:
        candidates = [build.joinpath(*parts) for parts in _below(build, system)]
    else:
        candidates = [build / name for name in _subfolders(build)]
    for path in candidates:
        found_key = classify(_relative(path, build))
        # An Amiga archive's or disc's other projects are other games, the other machine's or the other core's: one of them may be converting now.
        if (path != project and found_key and found_key[0] == system and (system not in ('amiga', 'cd32', 'cdtv') or found_key[1] == key) and
                _same_rom(system, found_key[1], sha256, path, machine)):
            found.append(path)
    return found


def keep_requested() -> bool:
    return os.environ.get(KEEP_VARIABLE, '').strip().casefold() not in ('', '0', 'false', 'no')


def release_build(item, report: dict, emit=print, root: Path | None = None) -> int:
    """After a successful publication: remove the game's build project and the
    same cartridge's older ones. Never raises; returns the bytes freed.

    The batch converts one cartridge at a time (two queue rows with the same
    ROM never run together), so no other conversion of this batch uses these
    folders. Older projects of the same ROM are kept if touched within the
    hour, for another Retro-Recomp process sharing this workspace.
    """
    title = getattr(item, 'title', '') or 'Game'
    if keep_requested():
        emit(f'{title}: build folder kept ({KEEP_VARIABLE}).')
        return 0
    build = build_root(root)
    freed, kept = 0, []
    try:
        projects = game_projects(item.system, item.sha256, report, root)
    except Exception as exc:
        emit(f'{title}: build folder kept: {exc}')
        return 0
    for number, path in enumerate(projects):
        try:
            outcome, size = _remove(path, build, keep_recent=number > 0)
        except Exception as exc:
            kept.append(f'{path.name} ({exc})')
            continue
        if outcome == 'removed':
            freed += size
        elif outcome == 'in_use':
            kept.append(f'{path.name} (in use)')
    if freed:
        emit(f'{title}: build files removed after publication, {_megabytes(freed)} freed.')
    if kept:
        emit(f'{title}: build folder kept: ' + '; '.join(kept))
    return freed


# ------------------------------------------------------------- free space

def _candidates(build: Path) -> list[tuple[str, ...]]:
    """Where per-game projects can be, as parts below .build (not yet checked
    by ``classify``)."""
    candidates = [(name,) for name in _subfolders(build)]
    for folder in (*dict(_FLAT), *_BASED):
        candidates += _below(build, folder)
    return candidates


def _below(build: Path, folder: str) -> list[tuple[str, ...]]:
    """Folders at a project's depth under a machine's own folder, as parts below .build."""
    levels = [(folder,)]
    for _ in range(1 if folder not in _BASED else 3 + _BASED[folder] - 1):
        levels = [(*parts, name) for parts in levels for name in _subfolders(build.joinpath(*parts))]
    return levels


def leftover_projects(root: Path | None = None, *, cancel=None) -> list[Project]:
    """Every per-game project under .build with its size, including removals
    an earlier session could not finish. Read only; may take a while."""
    build = build_root(root)
    try:
        if _link(os.lstat(_native(build))):
            return []
    except OSError:
        return []
    found = []
    now = time.time()
    for parts in _candidates(build):
        kind = classify(parts)
        if kind is None:
            continue
        path = build.joinpath(*parts)
        try:
            size, newest, written = _dates(path, cancel)
        except InterruptedError:
            raise
        except OSError:
            continue
        # nothing ever works in a folder that was being removed: it needs no hour of quiet
        in_use = kind[0] != 'removing' and (newest > now - RECENT_SECONDS or _locked(path, kind[0]))
        found.append(Project(path, kind[0], size, in_use, written))
    return found


def remove_projects(projects, root: Path | None = None, *, cancel=None, emit=None) -> dict:
    """Remove listed projects that are still per-game projects and not in use.
    Each one is checked again (rules, links, recent use, locks) first."""
    build = build_root(root)
    summary = {'removed': 0, 'freed': 0, 'kept': 0, 'kept_bytes': 0, 'errors': []}
    for project in projects:
        if cancel is not None and cancel.is_set():
            break
        try:
            outcome, size = _remove(project.path, build, keep_recent=True, cancel=cancel)
        except InterruptedError:
            break
        except (OSError, ValueError) as exc:
            summary['errors'].append(f'{project.path.name}: {exc}')
            continue
        if outcome == 'removed':
            summary['removed'] += 1
            summary['freed'] += size
        elif outcome == 'in_use':
            summary['kept'] += 1
            summary['kept_bytes'] += size
    if emit:
        emit(f"Disk space: {summary['removed']} build folders removed, {_megabytes(summary['freed'])} freed; "
             f"{summary['kept']} kept in use." + ''.join('\n  ' + error for error in summary['errors']))
    return summary


# --------------------------------------- shared bases of former revisions

def base_rule(parts) -> tuple[str, str] | None:
    """(machine, 'base' | 'engine') when a path under .build is, by name, the shared base of an engine revision
    (<machine>/<host>/<12 hex>) or the engine built beside it (<machine>/<host>/core-<12 hex>, hatari-<12 hex>); else None."""
    parts = tuple(parts)
    if len(parts) != 3 or parts[0] not in _BASED or not _X68_HOST.fullmatch(parts[1]):
        return None
    if _X68_SDK.fullmatch(parts[2]):
        return parts[0], 'base'
    start = _ENGINES.get(parts[0], ('',))[0]
    return (parts[0], 'engine') if start and parts[2].startswith(start) and _X68_SDK.fullmatch(parts[2][len(start):]) else None


def current_bases(system: str) -> frozenset[str]:
    """The names this converter's own base and engine of a machine have. Raises when they cannot be told: nothing is then former."""
    if system == 'amiga':
        from .amiga_conversion import sdk_stamp
        return frozenset((sdk_stamp()[:12],))
    if system == 'x68':
        from .x68000_conversion import sdk_stamp
        return frozenset((sdk_stamp()[:12],))
    if system == 'n64':
        from .n64_conversion import sdk_stamp
        from .n64_core import adaptation_digest
    elif system == 'atarist':
        from .atarist_conversion import sdk_stamp
        from .atarist_hatari import adaptation_digest
    elif system == 'c64':
        from .c64_build import sdk_stamp
        from .c64_core import adaptation_digest
    else:
        raise ValueError(f'No shared base is known for {system}')
    return frozenset((sdk_stamp()[:12], _ENGINES[system][0] + adaptation_digest()[:12]))


def _base_unused(path: Path, system: str, kind: str, *, games: bool = False) -> bool:
    """A base holds only what its machine puts there, no lock of it is held, and no game's project is left in it (``games``: one may be)."""
    known = _BASE_HOLDS[system] if kind == 'base' else _ENGINES[system][1]
    try:
        with os.scandir(_native(path)) as entries:
            held = [(entry.name, entry.stat(follow_symlinks=False)) for entry in entries]
    except OSError:
        return False
    for name, info in held:
        if _link(info):
            return False
        if known.fullmatch(name):
            if name.endswith('-lock') and _locked(path / name, ''):
                return False
        elif not (kind == 'base' and _X68_GAME.fullmatch(name) and (games or not _scan(path / name))):     # empty: its last project left it
            return False
    return True


def former_bases(age: float, root: Path | None = None, *, cancel=None) -> list[Project]:
    """The bases and engines of other revisions than this converter's, where nothing was written for ``age`` seconds (the files'
    dates). Those that still hold a game's project are among them, and `remove_base` keeps them. Read only."""
    found = []
    for system, path in former_base_names(build_root(root)):
        try:
            size, _, written = _dates(path, cancel)
        except InterruptedError:
            raise
        except OSError:
            continue
        if written < time.time() - age:
            found.append(Project(path, system, size, False, written))
    return found


def former_base_names(build: Path):
    """(machine, folder) of the unused bases and engines of other revisions than this converter's, by their names: nothing is
    measured."""
    if not _subfolders(build):          # none, or a link in its place
        return
    for system in _BASED:
        names = [(system, host, name) for host in _subfolders(build / system) for name in _subfolders(build / system / host)
                 if base_rule((system, host, name))]
        try:
            current = current_bases(system) if names else frozenset()
        except Exception:           # a file of the converter that cannot be read: this machine keeps everything
            continue
        for parts in names:
            path = build.joinpath(*parts)
            if parts[2] not in current and _base_unused(path, *base_rule(parts), games=True):
                yield system, path


def remove_base(base: Project, root: Path | None = None, *, cancel=None, gate=nullcontext) -> tuple[str, int]:
    """`_remove` for one of `former_bases`, checked again: its name, the links, that it is still former, unused and not written since."""
    build = build_root(root)
    parts = _checked(base.path, build, base_rule)
    if parts is None:
        return 'missing', 0
    path, (system, kind) = build.joinpath(*parts), base_rule(parts)
    if parts[2] in current_bases(system):
        raise ValueError(f'In use by this version: {path}')
    size, _, written = _dates(path, cancel)
    if written > base.written or not _base_unused(path, system, kind):
        return 'in_use', size
    return _discard(path, build, size, gate=gate)


# ------------------------------------------------- build tools and caches

# What a packaged installation creates beside itself, as parts below its folder:
# the portable compiler, CMake, Ninja and Git; the engine sources, SDL2 and the
# translators; the shared caches and any per-game project left over.
TOOL_FOLDERS = (('datas', 'tools'), ('.deps',), ('.build',))


@dataclass(frozen=True)
class ToolFolder:
    path: Path
    size: int


def managed_root() -> Path | None:
    """The folder of a packaged installation, when this process runs from one;
    None for sources, for a converter run from a project's Export folder or for
    a development tree, where these folders belong to the developer."""
    if not getattr(sys, 'frozen', False):
        return None
    from .paths import export_directory
    root = Path(os.path.abspath(ROOT))
    if os.path.normcase(root) != os.path.normcase(os.path.abspath(export_directory())):
        return None
    return None if (root / 'RetroRecomp.py').exists() else root


def _folder_below(base: Path, parts) -> Path | None:
    """The folder ``parts`` below ``base`` when every step is a real folder
    (no link or junction on the way); None when absent or not safe."""
    current = base
    for part in parts:
        current = current / part
        try:
            info = os.lstat(_native(current))
        except OSError:
            return None
        if _link(info) or not stat.S_ISDIR(info.st_mode):
            return None
    return current


def tool_folders(root: Path | None = None, *, cancel=None) -> list[ToolFolder]:
    """The tool and cache folders present, with their apparent sizes. Read
    only; may take a while on a well-used installation."""
    base = Path(os.path.abspath(root or ROOT))
    found = []
    for parts in TOOL_FOLDERS:
        path = _folder_below(base, parts)
        if path is not None:
            found.append(ToolFolder(path, _measure(path, cancel)[0]))
    return found


def _locked_entries(build: Path) -> set[str]:
    """Top-level names under .build holding a project that a CPS-1 or X68000
    conversion is working in right now."""
    names = set()
    for parts in _candidates(build):
        kind = classify(parts)
        if kind and _locked(build.joinpath(*parts), kind[0]):
            names.add(parts[0])
    return names


def _setup_in_use(deps: Path) -> bool:
    """True while a converter process prepares the shared pieces in .deps."""
    lock = deps / 'shared-setup' / 'entry.lock'
    if not lock.is_file():
        return False
    from .library import entry_lock
    try:
        with entry_lock(lock.parent, timeout=0):
            return False
    except (TimeoutError, OSError):
        return True


def _scan(parent: Path) -> list[str]:
    try:
        with os.scandir(_native(parent)) as found:
            return sorted(entry.name for entry in found)
    except OSError:
        return []


def remove_tool_folders(root: Path | None = None, *, cancel=None, emit=None) -> dict:
    """Remove ``datas/tools``, ``.deps`` and ``.build`` under ``root`` (the
    installation folder) and nothing else. Links and junctions are never
    followed (one met inside is removed itself; one standing in place of a
    folder is left alone), a folder holding a running conversion's lock is
    kept, and a folder a process has open stays and is reported.
    Raises ValueError when ``root`` looks like a source tree."""
    base = Path(os.path.abspath(root or ROOT))
    if (base / 'RetroRecomp.py').exists():
        raise ValueError(f'A source tree, not an installation: {base}')
    summary = {'removed': 0, 'freed': 0, 'kept': 0, 'kept_bytes': 0, 'errors': []}

    def discard(path: Path, parent: Path, size: int, *, renamed=False):
        outcome, freed = _discard(path, parent, size, renamed=renamed)
        if outcome == 'removed':
            summary['removed'] += 1
            summary['freed'] += freed
        elif outcome == 'in_use':
            summary['kept'] += 1
            summary['kept_bytes'] += freed

    def attempt(label, action):
        try:
            action()
        except InterruptedError:
            raise
        except (OSError, ValueError) as exc:
            summary['errors'].append(f'{label}: {exc}')

    def remove_entry(path: Path, build: Path):
        info = os.lstat(_native(path))
        if _link(info):
            try:
                os.unlink(_native(path))
            except OSError:
                os.rmdir(_native(path))
        elif stat.S_ISDIR(info.st_mode):
            discard(path, build, _measure(path, cancel)[0], renamed=bool(_REMOVING.fullmatch(path.name)))
        else:
            _unlink(_native(path))
            summary['freed'] += info.st_size

    try:
        for parts in TOOL_FOLDERS:
            if cancel is not None and cancel.is_set():
                break
            parent = base if len(parts) == 1 else _folder_below(base, parts[:-1])
            if parent is None:
                continue
            path = parent / parts[-1]
            # An unfinished removal of an earlier session.
            if parts != ('.build',):
                for name in _scan(parent):
                    if _REMOVING.fullmatch(name) and _folder_below(parent, (name,)) is not None:
                        attempt(name, lambda name=name: discard(parent / name, parent, 0, renamed=True))
            try:
                info = os.lstat(_native(path))
            except FileNotFoundError:
                continue
            except OSError as exc:
                summary['errors'].append(f'{"/".join(parts)}: {exc}')
                continue
            if _link(info) or not stat.S_ISDIR(info.st_mode):
                summary['errors'].append(f'{"/".join(parts)}: link or not a folder, left alone')
                continue
            if parts == ('.deps',) and _setup_in_use(path):
                summary['kept'] += 1
                continue
            if parts != ('.build',):
                attempt('/'.join(parts), lambda: discard(path, parent, _measure(path, cancel)[0]))
                continue
            # .build: entry by entry, so a running conversion's project stays.
            busy = _locked_entries(path)
            for name in _scan(path):
                if cancel is not None and cancel.is_set():
                    break
                if name in busy:
                    summary['kept'] += 1
                    continue
                attempt('.build/' + name, lambda name=name: remove_entry(path / name, path))
            try:
                os.rmdir(_native(path))
            except OSError:
                pass
    except InterruptedError:
        pass
    if emit:
        emit(f"Build tools and caches: {summary['removed']} folders removed, {_megabytes(summary['freed'])} freed; "
             f"{summary['kept']} kept in use." + ''.join('\n  ' + error for error in summary['errors']))
    return summary
