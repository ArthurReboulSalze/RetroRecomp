"""Folder icons: the games folder shows Retro-Recomp's icon and each machine's folder under it shows that machine's cartridge,
in the player's file manager (docs/BOXART.md, « Folder icons »).

Presentation only, like a cover: nothing here reaches a game, a request or a stamp, and no game is converted again. The module is
an interface module (stamp_inputs.INTERFACE_MODULES) that no host, build or game module imports.

* Windows: a `desktop.ini` in the folder (`IconResource=datas\\folder-<8 hex>.ico,0`, hidden and system) and the folder marked
  SYSTEM (read-only would also work, but a read-only folder cannot be removed by a plain `rmtree`). The path is relative, so the
  icon follows a folder that is moved or copied. The `.ico` is drawn here from the machine's PNG (`machine_icons`, the picture the
  covers already use); the file's name carries a digest of its source, because the shell keeps the first picture it saw under
  one name. Verified on Windows 11 (not through a network share by name or address: Explorer may show the default icon there).
* Linux, best effort: KDE's `.directory` (`Icon=` with an absolute path, so that icon does not follow a moved folder) and, where
  `gio` answers, `metadata::custom-icon` (stored in the user's profile, never in the folder). Read in the desktops' trackers and
  never run on a real desktop by the authors. Nothing for Xfce.
* Only the folders Retro-Recomp made: the games folder (the configured one, never a drive's or a share's root itself) and a direct
  child named like a machine's export folder that holds an export of ours (its settings or its reports under `datas`). A link (a junction, a symbolic link) is never followed or written through. A `desktop.ini` or a
  `.directory` that is not ours, a folder that was already SYSTEM, a gio icon that is not ours: left as it is, and that folder gets
  nothing. Switching the option off removes ours (the file, the picture, the mark) and nothing else, folder by folder, whatever
  one of them refuses.
* Linux writes only where the desktop is one we know: `.directory` on KDE, gio's metadata on the GNOME family.
* One pass at a time (a lock) and every pass checks a generation number before each folder: « off » stops a pass in flight.
* Off until the player asks (1.21). 1.20.0 marked folders unasked, and its Options save wrote « on » untouched, so no saved « on »
  is a choice: the option is switched off once (`REVISION`), and the cleaning of the games folder of that day is kept apart
  (`CLEANUP`) until it is done, so that a retry never undoes a later choice. Switching the option on drops it.
* Never an error for the caller: a folder that cannot be written is left, quietly (`Report.stopped` keeps the first), the others
  go on; the machine pictures follow the player's « online covers » choice (a picture not cached is then simply not drawn)."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
from dataclasses import dataclass, field
from io import BytesIO

PREFERENCE = 'folder_icons'
DEFAULT_ON = False              # Arthur, 1 January 2027: off until the player asks (folders must not look different without consent)
REVISION = 'folder_icons_revision'      # 1: the option was switched off once (1.21), and what is saved since is the player's choice
CLEANUP = 'folder_icons_cleanup'        # {'root': the games folder chosen then ('': the default one), 'tries': n}: still to clean
CLEANUP_TRIES = 3                       # a folder that refuses for good is given up after this many starts
VERSION = b'1'                  # raise it when the drawing changes: every folder gets a new picture name
FRAMES = (16, 24, 32, 48, 64, 256)
DATA = 'datas'                  # where the picture is kept: the folder's own `datas`, which is never listed as a game
DEPTH = 3                       # how far above an executable its machine folder can be (a game folder of its own, a core)

_WINDOWS_PICTURE = re.compile(r'folder-[0-9a-f]{8}\.ico')
_LINUX_PICTURE = re.compile(r'folder-[0-9a-f]{8}\.png')
_WINDOWS_LINES = ('[.ShellClassInfo]', 'IconResource=datas\\folder-')
_DIRECTORY_ICON = re.compile(r'Icon=(?:.*[\\/])?datas[\\/]folder-[0-9a-f]{8}\.png')
GIO_DESKTOPS = frozenset({'gnome', 'unity', 'budgie', 'cinnamon', 'x-cinnamon', 'mate', 'pantheon', 'ubuntu', 'zorin', 'pop'})
FILE_ATTRIBUTE_HIDDEN, FILE_ATTRIBUTE_SYSTEM = 0x2, 0x4


@dataclass
class Report:
    """What a pass did, folder by folder."""
    marked: list = field(default_factory=list)       # got its icon now
    current: list = field(default_factory=list)      # already had ours
    foreign: list = field(default_factory=list)      # has a desktop.ini or .directory that is not ours: left as it is
    removed: list = field(default_factory=list)      # ours taken away
    waiting: list = field(default_factory=list)      # no picture yet (offline): a later pass
    stopped: tuple | None = None                     # (folder, the error) of the first folder that refused

    def summary(self) -> dict:
        return {'marked': len(self.marked), 'current': len(self.current), 'foreign': len(self.foreign),
                'removed': len(self.removed), 'waiting': len(self.waiting),
                'stopped': [str(self.stopped[0]), self.stopped[1]] if self.stopped else None}


def enabled(preferences: dict | None = None) -> bool:
    if preferences is None:
        from .paths import load_preferences
        preferences = load_preferences()
    return bool(preferences.get(REVISION)) and preferences.get(PREFERENCE, DEFAULT_ON) is True


def _protected(folder: Path) -> bool:
    """A test run never marks the owner's own Export folder (the rule of paths.data_directory): only scratch folders."""
    from .paths import export_directory, running_tests
    try:
        return running_tests() and Path(folder).resolve().is_relative_to(export_directory().resolve())
    except OSError:
        return True


def _platform(platform: str | None) -> str:
    return 'windows' if (platform or sys.platform).startswith(('win', 'cygwin')) else 'linux'


def online(preferences: dict | None = None) -> bool:
    """Whether the machines' pictures may be fetched: the player's « online covers » choice, as every cover path reads it."""
    if preferences is None:
        from .paths import load_preferences
        preferences = load_preferences()
    return preferences.get('online_cover', True) is not False


# One pass at a time, and a pass in flight is stopped by `stop_passes()` (the generation it started with is no longer the current
# one): « off » and every change of the option or of the games folder call it first.
_LOCK = threading.Lock()
_GENERATION = [0]
_SAID: set[str] = set()
_SAID_LOCK = threading.Lock()


def generation() -> int:
    return _GENERATION[0]


def stop_passes() -> None:
    _GENERATION[0] += 1


def to_say(report: Report | None) -> tuple[str, str] | None:
    """(folder, error) of the one log line a pass that stopped deserves, once a process and folder (500 games, one line)."""
    if report is None:
        return None
    problem = report.stopped
    if not problem:
        return None
    with _SAID_LOCK:
        if str(problem[0]) in _SAID:
            return None
        _SAID.add(str(problem[0]))
    return str(problem[0]), problem[1]


def taken_away(report: Report) -> str:
    """The log line of the cleaning 1.21 does once (English, as the log is)."""
    number = len(report.removed)
    return (f'Folder icons are off since 1.21: taken away from {number:,} folder{"" if number == 1 else "s"}. '
            'Options → General turns them on again.')


def _is_top(root: Path) -> bool:
    """A drive's root or a share's root (pathlib sees it as its own parent): never marked itself, its machine folders are."""
    return root.parent == root


def _linked(path: Path) -> bool:
    from .compiled_games import linked
    return linked(path)


def _writable_here(folder: Path, own: bool) -> bool:
    """Our files go only into the folder itself: not through a link, and not into a `datas` that is one (`own`: the games folder
    itself may be the player's link, its `datas` may not)."""
    if not own and _linked(folder):
        return False
    return not (os.path.lexists(folder / DATA) and _linked(folder / DATA))


# ---- the option switched off once (1.21) ---------------------------------------------------------------------------------

def settled(preferences: dict) -> dict:
    """The preferences with the one-time change of 1.21 made (the same object when it was made already): the option off, its
    marker, and, where there may be icons of ours, the cleaning still to do."""
    if preferences.get(REVISION):
        return preferences
    from .paths import export_directory, preferred_games_root
    root, custom = preferred_games_root(preferences)
    changed = {**preferences, PREFERENCE: False, REVISION: 1}
    if custom or root.is_dir():     # a new installation has no games folder yet; a chosen one may be on a disk that is away
        chosen = ''
        if custom:
            chosen = str(root.relative_to(export_directory()) if root.is_relative_to(export_directory()) else root)
        changed[CLEANUP] = {'root': chosen, 'tries': 0}
    return changed


def settle() -> dict:
    """`settled`, written to the settings file once. Gives the preferences to read from; a file that cannot be read or written is
    left as it is, and the option then reads as off (`enabled` asks for the marker)."""
    from .paths import load_preferences, update_preferences
    preferences = load_preferences()
    if preferences.get(REVISION):
        return preferences
    try:
        return update_preferences(lambda latest: None if latest.get(REVISION) else settled(latest))
    except (OSError, ValueError):
        return preferences


def _keep_cleanup(left: dict | None) -> None:
    """The cleaning still to do, written back: never brought back once « on » has dropped it."""
    from .paths import update_preferences

    def change(latest):
        if CLEANUP not in latest:
            return None
        if left is None:
            del latest[CLEANUP]
        else:
            latest[CLEANUP] = left
        return latest
    try:
        update_preferences(change)
    except (OSError, ValueError):
        pass


def clean_pending(*, platform: str | None = None, generation: int | None = None) -> Report | None:
    """The cleaning still to do, tried at a start (the window's, or a command's). A chosen games folder that is not there is asked
    again next time, without a word; a folder that refuses is tried `CLEANUP_TRIES` times. Gives a report only when there is a line
    to say: what was taken away (`removed`, `taken_away`), and the first refusal (`stopped`, not said again at a later try)."""
    from .paths import games_root, load_preferences
    mine = _GENERATION[0] if generation is None else generation         # before the read: an « on » after it stops the pass
    preferences = load_preferences()
    pending = preferences.get(CLEANUP)
    if not isinstance(pending, dict) or enabled(preferences):
        return None
    chosen = pending.get('root')
    root = games_root(chosen or None)
    try:
        there = root.is_dir()
    except OSError:
        there = False
    if not there:
        if not chosen:              # the default one is beside the program: gone, there is nothing to clean
            _keep_cleanup(None)
        return None
    report = remove(root, platform=platform, generation=mine)
    if _GENERATION[0] != mine:
        return None
    tries = int(pending.get('tries') or 0) + 1
    _keep_cleanup({**pending, 'tries': tries} if report.stopped and tries < CLEANUP_TRIES else None)
    if tries > 1:
        report.stopped = None
    return report if report.removed or report.stopped else None


# ---- which folders ---------------------------------------------------------------------------------------------------------

def _machine_names() -> dict[str, str]:
    """{export folder, folded: the machine that draws its picture}: the first machine of that folder that has an icon."""
    from .machine_icon_pins import ICONS
    from .systems import ALL_PROFILES
    names: dict[str, str] = {}
    for profile in ALL_PROFILES:
        if profile.id in ICONS:
            names.setdefault(profile.export_folder.casefold(), profile.id)
    return names


def _holds_an_export(folder: Path) -> bool:
    """The folder holds an export of ours: its settings or its reports under `datas`. An emulator's folder that happens to carry a
    machine's name is none."""
    return (folder / DATA / 'Retro-Recomp.ini').is_file() or (folder / DATA / 'reports').is_dir()


def machine_folders(root: Path) -> list[tuple[Path, str]]:
    """The machine folders directly under a games folder (links left out), each with the machine whose picture it takes."""
    names, found = _machine_names(), []
    try:
        with os.scandir(root) as entries:
            children = sorted(entries, key=lambda entry: entry.name.casefold())
        for entry in children:
            system = names.get(entry.name.casefold())
            if system and entry.is_dir(follow_symlinks=False) and not _linked(Path(entry.path)) and _holds_an_export(Path(entry.path)):
                found.append((Path(entry.path), system))
    except OSError:
        pass
    return found


def _same_folder(first: Path, second: Path) -> bool:
    return os.path.normcase(os.path.abspath(first)) == os.path.normcase(os.path.abspath(second))


def _configured_root(preferences: dict | None) -> Path:
    from .paths import load_preferences, preferred_games_root
    return preferred_games_root(load_preferences() if preferences is None else preferences)[0]


def machine_folder_of(executable: Path, system: str) -> Path | None:
    """The machine folder an executable sits in (the executable's folder, or one of the few above it)."""
    from .systems import get_profile
    try:
        wanted = get_profile(system).export_folder.casefold()
    except (KeyError, ValueError):
        return None
    folder = Path(executable).parent
    for _ in range(DEPTH):
        if folder.name.casefold() == wanted:
            return folder
        if folder.parent == folder:
            break
        folder = folder.parent
    return None


# ---- the pictures ----------------------------------------------------------------------------------------------------------

def _digest(source: bytes) -> str:
    return hashlib.sha256(VERSION + source).hexdigest()[:8]


def _ico(png: bytes) -> bytes:
    """The folder's icon, from a machine's PNG: the same fit as the games' own icons (artwork.icon_image)."""
    from PIL import Image
    from .artwork import icon_image
    picture = Image.open(BytesIO(png)).convert('RGBA')
    frames = [icon_image(picture, size) for size in FRAMES]
    buffer = BytesIO()
    frames[-1].save(buffer, format='ICO', sizes=[(size, size) for size in FRAMES], append_images=frames[:-1])
    return buffer.getvalue()


def _asset(name: str) -> bytes | None:
    from .paths import ASSETS
    try:
        return (ASSETS / 'assets' / name).read_bytes()
    except OSError:
        return None


def _machine_picture(system: str, online: bool) -> bytes | None:
    from . import machine_icons
    return machine_icons.icon(system, online)


# ---- Windows ---------------------------------------------------------------------------------------------------------------

def _attributes(path: Path, add: int = 0, remove: int = 0) -> None:
    """Change a file's or folder's attribute bits (Windows only; elsewhere nothing: the tests of the other systems)."""
    if sys.platform != 'win32':
        return
    import ctypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.GetFileAttributesW.restype = ctypes.c_uint32
    current = kernel.GetFileAttributesW(str(path))
    if current == 0xFFFFFFFF:
        raise OSError(f'attributes of {path}')
    if not kernel.SetFileAttributesW(str(path), (current | add) & ~remove):
        raise OSError(f'attributes of {path}')


def _is_system(path: Path) -> bool:
    """The SYSTEM attribute is set (Windows only: False elsewhere)."""
    if sys.platform != 'win32':
        return False
    import ctypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.GetFileAttributesW.restype = ctypes.c_uint32
    value = kernel.GetFileAttributesW(str(path))
    return value != 0xFFFFFFFF and bool(value & FILE_ATTRIBUTE_SYSTEM)


def _has_system_mark(path: Path) -> bool:
    return _is_system(path) or sys.platform != 'win32'


def _tell_the_shell(folder: Path) -> None:
    """Best effort: the shell is told the folder changed (SHCNE_UPDATEDIR, SHCNE_UPDATEITEM). An Explorer window already open may
    still need F5."""
    if sys.platform != 'win32':
        return
    try:
        import ctypes
        notify = ctypes.WinDLL('shell32').SHChangeNotify
        for event in (0x1000, 0x2000):
            notify(event, 0x5, ctypes.c_wchar_p(str(folder)), None)
    except Exception:  # noqa: BLE001 - a nudge, never a failure
        pass


def _windows_ini(name: str) -> bytes:
    return f'[.ShellClassInfo]\r\nIconResource={DATA}\\{name},0\r\n'.encode('utf-16')


def _read_text(path: Path) -> str | None:
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if data[:2] in (b'\xff\xfe', b'\xfe\xff'):
        return data.decode('utf-16', 'replace')
    return data.decode('utf-8-sig', 'replace')


def _windows_state(folder: Path) -> tuple[str, str | None]:
    """('none' | 'ours' | 'foreign', the picture's name when it is ours): ours is exactly the two lines this module writes."""
    ini = folder / 'desktop.ini'
    if not ini.exists():
        return 'none', None
    text = _read_text(ini)
    lines = [line.strip() for line in (text or '').splitlines() if line.strip()]
    if (len(lines) == 2 and lines[0] == _WINDOWS_LINES[0] and lines[1].endswith(',0')
            and lines[1].startswith(_WINDOWS_LINES[1])
            and _WINDOWS_PICTURE.fullmatch(lines[1][len(f'IconResource={DATA}\\'):-2])):
        return 'ours', lines[1][len(f'IconResource={DATA}\\'):-2]
    return 'foreign', None


def _write(path: Path, data: bytes) -> None:
    """Atomic, under a unique temporary name beside the target (the writer of gamelist.xml: a player's own `<name>.tmp` is never ours)."""
    from .gamelist_xml import atomic_write
    atomic_write(path, data)


def _drop_old_pictures(folder: Path, pattern: re.Pattern, keep: str | None) -> None:
    if os.path.lexists(folder / DATA) and _linked(folder / DATA):      # a `datas` the player moved elsewhere: never cleaned through
        return
    try:
        for entry in os.scandir(folder / DATA):
            if pattern.fullmatch(entry.name) and entry.name != keep:
                Path(entry.path).unlink(missing_ok=True)
        if keep is None:
            os.rmdir(folder / DATA)         # the `datas` we made, once nothing else is in it (a `datas` with files stays)
    except OSError:
        pass


def _mark_windows(folder: Path, picture: bytes, kind: str) -> str:
    name = f'folder-{_digest(picture)}.ico'
    state, current = _windows_state(folder)
    if state == 'foreign' or (state == 'none' and _is_system(folder)):      # not ours: another desktop.ini, or SYSTEM before us
        return 'foreign'
    icon = folder / DATA / name
    if state == 'ours' and current == name and icon.is_file() and _has_system_mark(folder):
        return 'current'
    (folder / DATA).mkdir(exist_ok=True)
    if not icon.is_file():
        _write(icon, _ico(picture) if kind == 'png' else picture)
    ini = folder / 'desktop.ini'
    if ini.exists():
        _attributes(ini, remove=FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_SYSTEM)
    _write(ini, _windows_ini(name))
    _attributes(ini, add=FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_SYSTEM)
    _attributes(folder, add=FILE_ATTRIBUTE_SYSTEM)
    _drop_old_pictures(folder, _WINDOWS_PICTURE, name)
    _tell_the_shell(folder)
    return 'marked'


def _unmark_windows(folder: Path) -> bool:
    """Ours away; the order matters: the mark first and our desktop.ini last, so that a step that fails leaves a folder the next
    « off » still recognises as ours."""
    state, _ = _windows_state(folder)
    if state != 'ours':
        return False
    ini = folder / 'desktop.ini'
    _attributes(folder, remove=FILE_ATTRIBUTE_SYSTEM)
    _drop_old_pictures(folder, _WINDOWS_PICTURE, None)
    _attributes(ini, remove=FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_SYSTEM)
    ini.unlink(missing_ok=True)
    _tell_the_shell(folder)
    return True


# ---- Linux -----------------------------------------------------------------------------------------------------------------

def _gio(*arguments: str) -> subprocess.CompletedProcess | None:
    program = shutil.which('gio')
    if not program:
        return None
    try:
        return subprocess.run([program, *arguments], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=5, check=False)
    except (OSError, subprocess.SubprocessError):
        return None


def _gio_value(folder: Path) -> str | None:
    answer = _gio('info', '-a', 'metadata::custom-icon', '--', str(folder))
    if answer is None or answer.returncode != 0:
        return None
    for line in answer.stdout.splitlines():
        if line.strip().startswith('metadata::custom-icon:'):
            return line.split(': ', 1)[1].strip() if ': ' in line else None
    return None


def _our_uri(value: str | None, folder: Path) -> bool:
    if not value:
        return False
    prefix = (folder / DATA).as_uri() + '/'
    return value.startswith(prefix) and bool(_LINUX_PICTURE.fullmatch(value[len(prefix):]))


def _desktops() -> set[str]:
    return {token.strip().casefold() for token in os.environ.get('XDG_CURRENT_DESKTOP', '').split(':') if token.strip()}


def _writes_directory() -> bool:
    return 'kde' in _desktops()


def _writes_gio() -> bool:
    return bool(_desktops() & GIO_DESKTOPS)


def _directory_lines(folder: Path) -> list[str] | None:
    text = _read_text(folder / '.directory')
    return None if text is None else text.replace('\r\n', '\n').split('\n')


def _directory_ours(lines: list[str] | None) -> tuple[int, int] | None:
    """(the `[Desktop Entry]` line, our `Icon=` line) when the file is ours: an `Icon=` of the shape we write (a picture of ours under
    a `datas`) in that section. What the player added around it is theirs."""
    if lines is None:
        return None
    stripped = [line.strip() for line in lines]
    if '[Desktop Entry]' not in stripped:
        return None
    header = stripped.index('[Desktop Entry]')
    for index in range(header + 1, len(stripped)):
        if stripped[index].startswith('['):
            break
        if _DIRECTORY_ICON.fullmatch(stripped[index]):
            return header, index
    return None


def _directory_state(folder: Path) -> str:
    if not (folder / '.directory').exists():
        return 'none'
    return 'ours' if _directory_ours(_directory_lines(folder)) else 'foreign'


def _directory_write(folder: Path, name: str) -> bool:
    """Our `.directory`: written fresh, or only our `Icon=` line changed in a file that is ours. True when something was written."""
    wanted = f'Icon={folder / DATA / name}'
    lines = _directory_lines(folder)
    found = _directory_ours(lines)
    if found is None:
        _write(folder / '.directory', f'[Desktop Entry]\n{wanted}\n'.encode('utf-8'))
        return True
    if lines[found[1]].strip() == wanted:
        return False
    lines[found[1]] = wanted
    _write(folder / '.directory', '\n'.join(lines).encode('utf-8'))
    return True


def _directory_remove(folder: Path) -> bool:
    """Our `Icon=` line away (and the section's header when nothing else is in it); the file goes only when nothing else is left."""
    lines = _directory_lines(folder)
    found = _directory_ours(lines)
    if found is None:
        return False
    header, icon = found
    keep = lines[:icon] + lines[icon + 1:]
    end = next((i for i in range(header + 1, len(keep)) if keep[i].strip().startswith('[')), len(keep))
    if not any(line.strip() for line in keep[header + 1:end]):
        del keep[header:end]
    if any(line.strip() for line in keep):
        _write(folder / '.directory', '\n'.join(keep).encode('utf-8'))
    else:
        (folder / '.directory').unlink(missing_ok=True)
    return True


def _mark_linux(folder: Path, picture: bytes) -> str:
    name = f'folder-{_digest(picture)}.png'
    target = folder / DATA / name
    use_directory, use_gio = _writes_directory(), _writes_gio()
    directory = _directory_state(folder) if use_directory else 'foreign'
    value = _gio_value(folder) if use_gio else None
    by_directory = use_directory and directory != 'foreign'
    by_gio = use_gio and (value is None or _our_uri(value, folder))
    if not by_directory and not by_gio:
        return 'foreign'
    lines = _directory_lines(folder) if directory == 'ours' else None
    found = _directory_ours(lines)
    directory_current = (not by_directory) or (found is not None and lines[found[1]].strip() == f'Icon={target}')
    gio_current = (not by_gio) or value == target.as_uri() or shutil.which('gio') is None
    if target.is_file() and directory_current and gio_current:
        return 'current'
    (folder / DATA).mkdir(exist_ok=True)
    if not target.is_file():
        _write(target, picture)
    if by_directory:
        _directory_write(folder, name)
    if by_gio:
        _gio('set', '-t', 'string', '--', str(folder), 'metadata::custom-icon', target.as_uri())
    _drop_old_pictures(folder, _LINUX_PICTURE, name)
    return 'marked'


def _unmark_linux(folder: Path) -> bool:
    removed = _directory_remove(folder)
    if _writes_gio() and _our_uri(_gio_value(folder), folder):
        _gio('set', '-t', 'unset', '--', str(folder), 'metadata::custom-icon')
        removed = True
    if removed:
        _drop_old_pictures(folder, _LINUX_PICTURE, None)
    return removed


# ---- the passes ------------------------------------------------------------------------------------------------------------

def _folder_picture(folder: Path, system: str | None, system_kind: str, online: bool) -> tuple[bytes | None, str]:
    """(the source picture, its kind: 'png' to draw an .ico from, 'ico' ready) for a folder: the root has Retro-Recomp's, a machine
    folder its machine's."""
    if system is None:
        return (_asset('Retro-Recomp.ico'), 'ico') if system_kind == 'windows' else (_asset('Retro-Recomp-icon-256.png'), 'png')
    return _machine_picture(system, online), 'png'


def mark_folder(folder: Path, system: str | None = None, *, online: bool, platform: str | None = None,
                report: Report | None = None) -> str:
    """Give one folder its icon (`system`: the machine whose picture it takes; None: the games folder, Retro-Recomp's). Returns
    'marked', 'current', 'foreign' (not ours to touch, or a link) or 'waiting' (no picture yet); an OSError is the caller's to stop on."""
    kind = _platform(platform)
    if not _writable_here(folder, own=system is None):
        outcome = 'foreign'
    else:
        picture, form = _folder_picture(folder, system, kind, online)
        if picture is None:
            outcome = 'waiting'
        elif kind == 'windows':
            outcome = _mark_windows(folder, picture, form)
        else:
            outcome = _mark_linux(folder, picture)
    if report is not None:
        {'marked': report.marked, 'current': report.current, 'foreign': report.foreign,
         'waiting': report.waiting}[outcome].append(folder)
    return outcome


def _nothing_to_do(kind: str) -> bool:
    """Linux where the desktop is none we know (Xfce, a server): nothing is written."""
    return kind == 'linux' and not (_writes_directory() or _writes_gio())


def _mark_all(targets, *, online: bool, platform: str | None, report: Report, mine: int) -> None:
    with _LOCK:
        for folder, system in targets:
            if _GENERATION[0] != mine:
                break
            try:
                mark_folder(folder, system, online=online, platform=platform, report=report)
            except Exception as error:  # noqa: BLE001 - a folder that cannot be written is left; the others go on
                report.stopped = report.stopped or (folder, f'{type(error).__name__}: {error}')
                continue


def apply(root: Path, *, online: bool, platform: str | None = None, generation: int | None = None) -> Report:
    """Mark the machine folders under the games folder, then the games folder itself (a folder that refuses denies
    nothing to the others); the pass stops when `stop_passes()` was called since `generation`."""
    report = Report()
    root = Path(root)
    mine = _GENERATION[0] if generation is None else generation
    try:
        if _protected(root) or _nothing_to_do(_platform(platform)):
            return report
        targets = machine_folders(root)
        if not targets:                                                 # not a games folder
            return report
        if not _is_top(root):
            targets.append((root, None))
        _mark_all(targets, online=online, platform=platform, report=report, mine=mine)
    except Exception as error:  # noqa: BLE001
        report.stopped = (root, f'{type(error).__name__}: {error}')
    return report


def remove(root: Path, *, platform: str | None = None, generation: int | None = None) -> Report:
    """Take ours away from the games folder and its machine folders, and nothing else. A folder that refuses is reported
    (`stopped`) and the others are still cleaned; the next « off » tries it again."""
    report = Report()
    root = Path(root)
    kind = _platform(platform)
    mine = _GENERATION[0] if generation is None else generation
    try:
        if _protected(root) or not root.is_dir():
            return report
        names = _machine_names()
        with os.scandir(root) as entries:
            folders = [Path(entry.path) for entry in sorted(entries, key=lambda e: e.name.casefold())
                       if entry.is_dir(follow_symlinks=False) and entry.name.casefold() in names and not _linked(Path(entry.path))]
        if not _is_top(root):
            folders.append(root)
        with _LOCK:
            for folder in folders:
                if _GENERATION[0] != mine:
                    break
                try:
                    if (_unmark_windows(folder) if kind == 'windows' else _unmark_linux(folder)):
                        report.removed.append(folder)
                except Exception as error:  # noqa: BLE001 - the next « off » tries it again
                    report.stopped = report.stopped or (folder, f'{type(error).__name__}: {error}')
    except Exception as error:  # noqa: BLE001
        report.stopped = (root, f'{type(error).__name__}: {error}')
    return report


def after_conversions(games, *, online: bool, preferences: dict | None = None, platform: str | None = None,
                      generation: int | None = None) -> Report | None:
    """After games were made (`games`: (executable, system) pairs): each distinct machine folder, and the games folder above
    them, once, take their icons (when the option is on). Only inside the configured games folder: a one-off `--output` is left
    alone. Never an error for the conversion."""
    report = Report()
    mine = _GENERATION[0] if generation is None else generation
    root = Path('.')
    try:
        if not enabled(preferences) or _nothing_to_do(_platform(platform)):
            return None
        root = _configured_root(preferences)
        targets, seen = [], set()
        for executable, system in games:
            folder = machine_folder_of(Path(executable), system)
            if folder is None or _protected(folder) or not _same_folder(folder.parent, root):
                continue
            if os.path.normcase(str(folder)) not in seen:
                seen.add(os.path.normcase(str(folder)))
                targets.append((folder, system))
        if targets and not _is_top(root):
            targets.append((root, None))
        _mark_all(targets, online=online, platform=platform, report=report, mine=mine)
    except Exception as error:  # noqa: BLE001 - a folder icon is never worth a conversion
        report.stopped = (root, f'{type(error).__name__}: {error}')
    return report


def after_conversion(executable, system: str, *, online: bool, preferences: dict | None = None,
                     platform: str | None = None, generation: int | None = None) -> Report | None:
    return after_conversions([(executable, system)], online=online, preferences=preferences, platform=platform,
                             generation=generation)
