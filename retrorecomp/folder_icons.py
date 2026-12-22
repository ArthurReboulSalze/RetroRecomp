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
* Only the folders Retro-Recomp made: the games folder, when it holds a machine's folder, and a direct child named like a machine's
  export folder that holds an export. A `desktop.ini` or a `.directory` that is not exactly ours is left as it is, and that folder
  gets nothing. Switching the option off removes ours (the file, the picture, the mark) and nothing else.
* Never an error for the caller: a folder that cannot be written stops the pass, quietly (`Report.stopped`)."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from io import BytesIO

PREFERENCE = 'folder_icons'
DEFAULT_ON = True               # Arthur confirms the default: on, the existing folders marked at the first start after the update
VERSION = b'1'                  # raise it when the drawing changes: every folder gets a new picture name
FRAMES = (16, 24, 32, 48, 64, 256)
DATA = 'datas'                  # where the picture is kept: the folder's own `datas`, which is never listed as a game
DEPTH = 3                       # how far above an executable its machine folder can be (a game folder of its own, a core)

_WINDOWS_PICTURE = re.compile(r'folder-[0-9a-f]{8}\.ico')
_LINUX_PICTURE = re.compile(r'folder-[0-9a-f]{8}\.png')
_WINDOWS_LINES = ('[.ShellClassInfo]', 'IconResource=datas\\folder-')
_DIRECTORY_MARK = '# Retro-Recomp folder icon'
FILE_ATTRIBUTE_HIDDEN, FILE_ATTRIBUTE_SYSTEM = 0x2, 0x4


@dataclass
class Report:
    """What a pass did, folder by folder."""
    marked: list = field(default_factory=list)       # got its icon now
    current: list = field(default_factory=list)      # already had ours
    foreign: list = field(default_factory=list)      # has a desktop.ini or .directory that is not ours: left as it is
    removed: list = field(default_factory=list)      # ours taken away
    waiting: list = field(default_factory=list)      # no picture yet (offline): a later pass
    stopped: tuple | None = None                     # (folder, the error) of the folder that stopped the pass

    def summary(self) -> dict:
        return {'marked': len(self.marked), 'current': len(self.current), 'foreign': len(self.foreign),
                'removed': len(self.removed), 'waiting': len(self.waiting),
                'stopped': [str(self.stopped[0]), self.stopped[1]] if self.stopped else None}


def enabled(preferences: dict | None = None) -> bool:
    if preferences is None:
        from .paths import load_preferences
        preferences = load_preferences()
    value = preferences.get(PREFERENCE, DEFAULT_ON)
    return value is not False if DEFAULT_ON else value is True


def _protected(folder: Path) -> bool:
    """A test run never marks the owner's own Export folder (the rule of paths.data_directory): only scratch folders."""
    from .paths import export_directory, running_tests
    try:
        return running_tests() and Path(folder).resolve().is_relative_to(export_directory().resolve())
    except OSError:
        return True


def _platform(platform: str | None) -> str:
    return 'windows' if (platform or sys.platform).startswith(('win', 'cygwin')) else 'linux'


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
    """The folder holds something Retro-Recomp made: its settings or reports under `datas`, or an executable."""
    if (folder / DATA / 'Retro-Recomp.ini').is_file() or (folder / DATA / 'reports').is_dir():
        return True
    try:
        with os.scandir(folder) as entries:
            return any(entry.is_file() and entry.name.casefold().endswith('.exe') for entry in entries)
    except OSError:
        return False


def machine_folders(root: Path) -> list[tuple[Path, str]]:
    """The machine folders directly under a games folder, each with the machine whose picture it takes."""
    names, found = _machine_names(), []
    try:
        with os.scandir(root) as entries:
            children = sorted(entries, key=lambda entry: entry.name.casefold())
        for entry in children:
            system = names.get(entry.name.casefold())
            if system and entry.is_dir(follow_symlinks=False) and _holds_an_export(Path(entry.path)):
                found.append((Path(entry.path), system))
    except OSError:
        pass
    return found


def is_games_folder(root: Path) -> bool:
    """The games folder: not a drive's root, and it holds at least one machine's folder."""
    return root.parent != root and root.is_dir() and bool(machine_folders(root))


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


def _has_system_mark(path: Path) -> bool:
    if sys.platform != 'win32':
        return True
    import ctypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.GetFileAttributesW.restype = ctypes.c_uint32
    value = kernel.GetFileAttributesW(str(path))
    return value != 0xFFFFFFFF and bool(value & FILE_ATTRIBUTE_SYSTEM)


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
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_bytes(data)
    os.replace(temporary, path)


def _drop_old_pictures(folder: Path, pattern: re.Pattern, keep: str | None) -> None:
    try:
        for entry in os.scandir(folder / DATA):
            if pattern.fullmatch(entry.name) and entry.name != keep:
                Path(entry.path).unlink(missing_ok=True)
    except OSError:
        pass


def _mark_windows(folder: Path, picture: bytes, kind: str) -> str:
    ico = _ico(picture) if kind == 'png' else picture
    name = f'folder-{_digest(picture)}.ico'
    state, current = _windows_state(folder)
    if state == 'foreign':
        return 'foreign'
    icon = folder / DATA / name
    if state == 'ours' and current == name and icon.is_file() and _has_system_mark(folder):
        return 'current'
    (folder / DATA).mkdir(exist_ok=True)
    if not icon.is_file() or icon.stat().st_size != len(ico):
        _write(icon, ico)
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
    state, _ = _windows_state(folder)
    if state != 'ours':
        return False
    ini = folder / 'desktop.ini'
    _attributes(ini, remove=FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_SYSTEM)
    ini.unlink(missing_ok=True)
    _drop_old_pictures(folder, _WINDOWS_PICTURE, None)
    _attributes(folder, remove=FILE_ATTRIBUTE_SYSTEM)
    _tell_the_shell(folder)
    return True


# ---- Linux -----------------------------------------------------------------------------------------------------------------

def _gio(*arguments: str) -> subprocess.CompletedProcess | None:
    program = shutil.which('gio')
    if not program:
        return None
    try:
        return subprocess.run([program, *arguments], capture_output=True, text=True, timeout=5, check=False)
    except (OSError, subprocess.SubprocessError):
        return None


def _gio_value(folder: Path) -> str | None:
    answer = _gio('info', '-a', 'metadata::custom-icon', '--', str(folder))
    if answer is None or answer.returncode != 0:
        return None
    for line in answer.stdout.splitlines():
        if line.strip().startswith('metadata::custom-icon:'):
            return line.split(':', 2)[2].strip()
    return None


def _our_uri(value: str | None, folder: Path) -> bool:
    if not value:
        return False
    prefix = (folder / DATA).as_uri() + '/'
    return value.startswith(prefix) and bool(_LINUX_PICTURE.fullmatch(value[len(prefix):]))


def _directory_text(folder: Path, name: str) -> str:
    return f'{_DIRECTORY_MARK}\n[Desktop Entry]\nIcon={folder / DATA / name}\n'


def _directory_state(folder: Path) -> str:
    path = folder / '.directory'
    if not path.exists():
        return 'none'
    text = _read_text(path)
    return 'ours' if text is not None and text.startswith(_DIRECTORY_MARK + '\n') else 'foreign'


def _mark_linux(folder: Path, picture: bytes) -> str:
    name = f'folder-{_digest(picture)}.png'
    directory = _directory_state(folder)
    target = folder / DATA / name
    value = _gio_value(folder)
    gio_free = value is None or _our_uri(value, folder)
    if directory == 'foreign' and not gio_free:
        return 'foreign'
    if (directory == 'ours' and (folder / '.directory').read_text(encoding='utf-8') == _directory_text(folder, name)
            and target.is_file() and (value is None or value == target.as_uri())):
        return 'current'
    (folder / DATA).mkdir(exist_ok=True)
    if not target.is_file():
        _write(target, picture)
    if directory != 'foreign':
        _write(folder / '.directory', _directory_text(folder, name).encode('utf-8'))
    if gio_free:
        _gio('set', '-t', 'string', '--', str(folder), 'metadata::custom-icon', target.as_uri())
    _drop_old_pictures(folder, _LINUX_PICTURE, name)
    return 'marked'


def _unmark_linux(folder: Path) -> bool:
    removed = False
    if _directory_state(folder) == 'ours':
        (folder / '.directory').unlink(missing_ok=True)
        removed = True
    if _our_uri(_gio_value(folder), folder):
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


def mark_folder(folder: Path, system: str | None = None, *, online: bool = True, platform: str | None = None,
                report: Report | None = None) -> str:
    """Give one folder its icon (`system`: the machine whose picture it takes; None: the games folder, Retro-Recomp's). Returns
    'marked', 'current', 'foreign' or 'waiting' (no picture yet); an OSError is the caller's to stop on."""
    kind = _platform(platform)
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


def apply(root: Path, *, online: bool = True, platform: str | None = None) -> Report:
    """Mark the games folder and every machine folder under it; the pass stops at the first folder that raises."""
    report = Report()
    root = Path(root)
    try:
        if _protected(root) or not is_games_folder(root):
            return report
        targets = [(root, None), *machine_folders(root)]
        for folder, system in targets:
            try:
                mark_folder(folder, system, online=online, platform=platform, report=report)
            except Exception as error:  # noqa: BLE001 - the first folder that cannot be written ends the pass
                report.stopped = (folder, f'{type(error).__name__}: {error}')
                break
    except Exception as error:  # noqa: BLE001
        report.stopped = (root, f'{type(error).__name__}: {error}')
    return report


def remove(root: Path, *, platform: str | None = None) -> Report:
    """Take ours away from the games folder and its machine folders, and nothing else."""
    report = Report()
    root = Path(root)
    kind = _platform(platform)
    try:
        if _protected(root) or not root.is_dir() or root.parent == root:
            return report
        names = _machine_names()
        folders = [root]
        with os.scandir(root) as entries:
            folders += [Path(entry.path) for entry in sorted(entries, key=lambda e: e.name.casefold())
                        if entry.is_dir(follow_symlinks=False) and entry.name.casefold() in names]
        for folder in folders:
            try:
                if (_unmark_windows(folder) if kind == 'windows' else _unmark_linux(folder)):
                    report.removed.append(folder)
            except Exception as error:  # noqa: BLE001
                report.stopped = (folder, f'{type(error).__name__}: {error}')
                break
    except Exception as error:  # noqa: BLE001
        report.stopped = (root, f'{type(error).__name__}: {error}')
    return report


def after_conversion(executable, system: str, *, online: bool = True, preferences: dict | None = None,
                     platform: str | None = None) -> Report | None:
    """After a game was made: its machine folder and the games folder above it take their icons (when the option is on). Never an
    error for the conversion."""
    report = Report()
    try:
        if not enabled(preferences):
            return None
        folder = machine_folder_of(Path(executable), system)
        if folder is None or _protected(folder):
            return None
        for target, machine in ((folder.parent, None), (folder, system)):
            if machine is None and not is_games_folder(target):
                continue
            mark_folder(target, machine, online=online, platform=platform, report=report)
    except Exception as error:  # noqa: BLE001 - a folder icon is never worth a conversion
        report.stopped = (Path(str(executable)), f'{type(error).__name__}: {error}')
    return report
