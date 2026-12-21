"""Delete a converted game from the player's disk: Compiled Games' « Delete game… » (the owner's request of 27 November 2026)
and the front-end's (his, 14 December 2026: the same plan and the same removal after a question, the saves always kept).

What goes: the game's executable, its conversion report folder (`datas/reports/<game>/`) and its custom settings
(`datas/profiles/<game>.ini`, game_profiles; the owner, 29 November 2026: « quand on supprime le jeu, on supprime aussi ses
réglages »), and, only when the player ticks it, its saves and quick states (`datas/games/<…>-<ROM identity>`). What never goes: the source ROM, the library's
observations and the shared paths (knowledge, not the game), another game's files.

Only what the converter itself made: the executable must carry the game's ROM identity (the identity every export embeds;
an older Master System, Game Gear or Game Boy export without it is proved by the receipt its own report holds),
the report must name that executable and that identity, and everything must lie inside the configured output folders.
Files go to the Recycle Bin on a fixed Windows drive, to the trash on Linux (`gio trash`, else the freedesktop trash of the
home's file system); where there is none (a network or removable drive, no trash), the dialog says the deletion is final.
A fixed drive's Recycle Bin that would not really take the files (Windows deletes for good, without a word, what is bigger than
the bin, or everything when the bin is set to delete at once or turned off by a policy) refuses the removal: nothing is deleted,
and the reason is said in English (Arthur, 21 December 2026: a game's exe goes to the Recycle Bin or nothing happens).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path


class Refused(Exception):
    """This game's files cannot be shown to be the converter's own (or lie outside the output folders): nothing is deleted."""


class Newer(Refused):
    """This game was made by a later Retro-Recomp, for a machine this one does not know (batch.newer_export): it is never
    deleted here."""


@dataclass
class Plan:
    game: object
    files: list = field(default_factory=list)      # the executable, the report folder and the custom settings
    saves: list = field(default_factory=list)      # saves and quick states, deleted only when asked
    kept: list = field(default_factory=list)       # saves shared with another game of the same file, kept (said in the dialog)
    trash: bool = True                             # False: no Recycle Bin or trash for these files, the deletion is final
    refusal: str | None = None                     # why the Recycle Bin would not really take them (English): nothing goes


def _inside(path: Path, roots) -> bool:
    try:
        path = path.resolve()
    except OSError:
        return False
    return any(path == root or path.is_relative_to(root) for root in roots)


def _identity_of(executable: Path) -> str | None:
    from .batch import _embedded_export_identity
    from .compiled_games import trailer_identity, trailer_record
    try:
        found = _embedded_export_identity(executable)
    except (OSError, ValueError):
        return None
    if found is None:
        # The identity record at the end of the file (from 1.11.0) names the dump too, like the marker.
        named = trailer_identity(trailer_record(executable))
        found = named[1] if named else None
    return found


def _receipt_proves(game, executable: Path) -> bool:
    """An executable that embeds no ROM identity (the Master System, Game Gear, Game Boy and Game Boy Color exports before
    1.11.0) is ours when the conversion's report beside it names it and this ROM, and the file's SHA-256 is the receipt that
    conversion wrote (`export_receipt.sha256`): the converter hashed the file it had just built, so the same bytes are its
    export. A report the scan rebuilt never proves anything this way: its receipt was taken from the file itself."""
    import hashlib
    if not game.report:
        return False
    report = Path(game.report)
    try:
        data = json.loads(report.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return False
    receipt = data.get('export_receipt') if isinstance(data, dict) else None
    if (not isinstance(receipt, dict) or not isinstance(receipt.get('sha256'), str) or data.get('rebuilt')
            or not isinstance(data.get('rom'), dict) or data['rom'].get('sha256') != game.identity
            or data.get('executable') != executable.name
            or report.parent.parent != executable.parent / 'datas' / 'reports'):
        return False
    digest = hashlib.sha256()
    try:
        with executable.open('rb') as stream:
            while chunk := stream.read(1 << 20):
                digest.update(chunk)
    except OSError:
        return False
    return digest.hexdigest() == receipt['sha256']


def _shared_saves(game, leaving=()) -> tuple[str, bool]:
    """(the identity of the file `game` is one game of, whether the files its install saves go with this game). One game of a file
    that holds several (its report's `rom.archive_sha256`: docs/ARCHITECTURE.md, « Variants ») shares those files with the other
    games of the file: they go with the last of them only. `leaving`: the identities deleted in the same selection, which do not
    count. When in doubt (a report beside it that cannot be read, or one rebuilt by the scan, which does not say its file), they
    stay. ('', False) for a game of one file."""
    try:
        rom = json.loads(Path(game.report).read_text(encoding='utf-8')).get('rom') if game.report else None
    except (OSError, ValueError):
        return '', False
    archive = rom.get('archive_sha256') if isinstance(rom, dict) else None
    if not isinstance(archive, str) or not archive:
        return '', False
    executable = Path(game.executable)
    from .report_folders import report_files
    for report in report_files(executable.parent):
        if report == Path(game.report):
            continue
        try:
            other = json.loads(report.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return archive, False                   # a report that cannot be read may be another game of the same file
        if not isinstance(other, dict) or other.get('rebuilt'):
            return archive, False                   # a rebuilt report does not say which file its game came from
        sibling = other.get('rom') if isinstance(other.get('rom'), dict) else {}
        if sibling.get('archive_sha256') == archive and sibling.get('sha256') not in leaving:
            return archive, False                   # another game of the same file still has its report (exe renamed or not)
    return archive, True


def _entries(game, names) -> list:
    """The entries of `datas/games` beside the executable named after one of `names` (`<name>-<first 12 hex>` or
    `<console>-<full identity>`, a folder or a `.sav`)."""
    folder = Path(game.executable).parent / 'datas' / 'games'
    try:
        entries = list(folder.iterdir())
    except OSError:
        return []
    return sorted(entry for entry in entries
                  if any((entry.name if entry.is_dir() else entry.stem).endswith(('-' + name[:12], '-' + name)) for name in names))


def save_entries(game, leaving=()) -> list:
    """The saves and quick states of `game` beside its executable: entries of `datas/games` named after its ROM identity; for one
    game of a file that holds several, also the files its install saves, shared by the file's games, when they go with this one
    (`_shared_saves`)."""
    archive, goes = _shared_saves(game, leaving)
    return _entries(game, [game.identity] + ([archive] if goes else []))


def kept_saves(game, leaving=()) -> list:
    """The shared saves of a file of several games that stay when `game` is deleted with its saves (another game of the file, or
    a doubt): the dialog says so."""
    archive, goes = _shared_saves(game, leaving)
    return _entries(game, [archive]) if archive and not goes else []


def share_out(plans) -> list:
    """Plans of one selection: an entry two games of one file would both delete (their shared saves) is deleted once."""
    seen = set()
    for item in plans:
        item.saves = [entry for entry in item.saves if not (entry in seen or seen.add(entry))]
    return plans


def plan(game, roots, leaving=()) -> Plan:
    """What deleting `game` removes, or Refused when its files cannot be shown to be the converter's own. `leaving`: the
    identities of the other games deleted in the same selection (`_shared_saves`)."""
    roots = [Path(root).resolve() for root in roots if root]
    executable = Path(game.executable)
    if not _inside(executable.parent, roots):
        raise Refused('outside the output folders')
    from .batch import newer_export
    if newer_export(executable.parent, game.identity, [executable]):
        raise Newer('made by a later Retro-Recomp')
    result = Plan(game)
    if executable.exists():
        if executable.is_dir():
            raise Refused('the executable does not carry this game')
        found = _identity_of(executable)
        if found != game.identity and (found is not None or not _receipt_proves(game, executable)):
            raise Refused('the executable does not carry this game')
        result.files.append(executable)
    if game.report:
        report = Path(game.report)
        if report.exists():
            try:
                data = json.loads(report.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                raise Refused('the report cannot be read')
            folder = report.parent
            if (data.get('rom', {}).get('sha256') != game.identity or data.get('executable') != executable.name
                    or folder.parent != executable.parent / 'datas' / 'reports' or not _inside(folder, roots)):
                raise Refused('the report is not this game\'s')
            result.files.append(folder)
    if not result.files:
        raise Refused('nothing of this game is left')
    from .game_profiles import profile_path
    profile = profile_path(executable)             # its custom settings go with it (never alone: the game must be shown first)
    if profile.is_file() and _inside(profile, roots):
        result.files.append(profile)
    result.saves = [entry for entry in save_entries(game, leaving) if _inside(entry, roots)]
    result.kept = [entry for entry in kept_saves(game, leaving) if _inside(entry, roots)]
    result.trash = all(trash_available(path) for path in result.files + result.saves)
    # the saves are not counted here (they stay unless asked, always in the front-end); delete_selection counts what goes
    result.refusal = trash_refusal(result.files) if result.trash else None
    if result.refusal:
        result.trash = False
    return result


# ---- the Recycle Bin / trash --------------------------------------------------------------------------------------------

def _windows_fixed_drive(path: Path) -> bool:
    import ctypes
    anchor = Path(path).resolve().anchor
    if not anchor or anchor.startswith('\\\\'):
        return False                                    # a network share: no Recycle Bin
    return ctypes.windll.kernel32.GetDriveTypeW(ctypes.c_wchar_p(anchor)) == 3    # DRIVE_FIXED


def _xdg_trash() -> Path | None:
    data = os.environ.get('XDG_DATA_HOME') or str(Path.home() / '.local' / 'share')
    return Path(data) / 'Trash'


def trash_available(path) -> bool:
    """Can `path` go to a Recycle Bin or trash (else its deletion is final)?"""
    path = Path(path)
    if sys.platform == 'win32':
        try:
            return _windows_fixed_drive(path)
        except OSError:
            return False
    if shutil.which('gio'):
        return True
    trash = _xdg_trash()
    try:
        return trash is not None and os.stat(path).st_dev == os.stat(Path.home()).st_dev
    except OSError:
        return False


@dataclass(frozen=True)
class RecycleBin:
    """What one volume's Recycle Bin takes (read from Windows by `_windows_bins`, written by hand in the tests)."""
    present: bool = True                           # False: none (a network or removable drive)
    nuke: bool = False                             # deleted files skip it (NukeOnDelete, or the policy NoRecycleFiles)
    capacity: int | None = None                    # the bytes it may hold; None: unknown, nothing is risked


def recycle_refusal(files, bins) -> str | None:
    """None when every file would really go to its volume's Recycle Bin, else why not, in English. `files`: (volume, name, bytes)
    for each file, `bins`: volume -> RecycleBin. Windows deletes for good, without a word, a file its bin cannot take; it makes
    room by emptying the bin's oldest items, so what the bin already holds does not count, but the files of one removal count
    together: past the bin's size, the first of them would be emptied for the last."""
    needed = {}
    for volume, name, size in files:
        found = bins.get(volume)
        if found is None or not found.present:
            return f'{name}: its drive has no Recycle Bin'
        if found.nuke:
            return f'{name}: its drive\'s Recycle Bin is set to delete files at once'
        needed[volume] = needed.get(volume, 0) + size
    for volume, size in needed.items():
        capacity = bins[volume].capacity
        if capacity is None:
            return 'the size of the Recycle Bin could not be read'
        if size > capacity:
            mb = 1 << 20
            return (f'{-(-size // mb):,} MB would not fit in the Recycle Bin of its drive ({capacity // mb:,} MB): '
                    f'Windows would delete it for good')
    return None


_EXPLORER = r'Software\Microsoft\Windows\CurrentVersion'


def _registry_value(root, key: str, name: str):
    import winreg
    try:
        with winreg.OpenKey(root, key) as opened:
            return winreg.QueryValueEx(opened, name)[0]
    except OSError:
        return None


def _windows_bin(mount: str) -> RecycleBin:
    """The Recycle Bin of the volume mounted at `mount` (`C:\\`): the shell's settings of that volume
    (HKCU\\...\\Explorer\\BitBucket\\Volume\\{GUID}: MaxCapacity in MB, NukeOnDelete), under the policies (NoRecycleFiles,
    RecycleBinSize in percent of the volume). A volume whose name or settings cannot be read is given no known size, so its
    files are refused: the shell may give such a volume (a fixed-disk mount of a cloud drive, say) no bin at all."""
    import ctypes
    import winreg
    kernel32 = ctypes.windll.kernel32
    if mount.startswith('\\\\') and not mount.startswith('\\\\?\\') or kernel32.GetDriveTypeW(ctypes.c_wchar_p(mount)) != 3:
        return RecycleBin(present=False)
    total = ctypes.c_ulonglong(0)
    if not kernel32.GetDiskFreeSpaceExW(ctypes.c_wchar_p(mount), None, ctypes.byref(total), None):
        return RecycleBin(capacity=None)
    policies = [_registry_value(root, _EXPLORER + r'\Policies\Explorer', name)
                for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE) for name in ('NoRecycleFiles', 'RecycleBinSize')]
    name = ctypes.create_unicode_buffer(64)
    guid = name.value[name.value.find('{'):name.value.find('}') + 1] if kernel32.GetVolumeNameForVolumeMountPointW(
        ctypes.c_wchar_p(mount), name, 64) else ''
    if not guid:
        return RecycleBin(capacity=None)
    settings = _EXPLORER + '\\Explorer\\BitBucket\\Volume\\' + guid
    nuke = bool(policies[0] or policies[2]) or bool(_registry_value(winreg.HKEY_CURRENT_USER, settings, 'NukeOnDelete'))
    most = _registry_value(winreg.HKEY_CURRENT_USER, settings, 'MaxCapacity')
    if not isinstance(most, int):
        return RecycleBin(nuke=nuke, capacity=None)
    capacity = most << 20
    for percent in (policies[1], policies[3]):
        if isinstance(percent, int):
            capacity = min(capacity, total.value * percent // 100)
    return RecycleBin(nuke=nuke, capacity=capacity)


def _windows_bins(paths):
    """(files, bins) for `recycle_refusal`: each file under `paths` (a folder counts with all it holds) with its volume and its
    size rounded up to the volume's cluster, and the Recycle Bin of each volume."""
    import ctypes
    kernel32 = ctypes.windll.kernel32
    files, bins, clusters = [], {}, {}
    for path in paths:
        path = Path(path).resolve()
        buffer = ctypes.create_unicode_buffer(1024)
        if not kernel32.GetVolumePathNameW(ctypes.c_wchar_p(str(path)), buffer, 1024):
            raise OSError(f'no drive found for {path.name}')
        mount = buffer.value
        if mount not in bins:
            bins[mount] = _windows_bin(mount)
            sectors, size = ctypes.c_ulong(0), ctypes.c_ulong(0)
            ok = kernel32.GetDiskFreeSpaceW(ctypes.c_wchar_p(mount), ctypes.byref(sectors), ctypes.byref(size), None, None)
            clusters[mount] = max(sectors.value * size.value, 4096) if ok else 1 << 16
        cluster = clusters[mount]
        inside = [path] if not path.is_dir() else [Path(top) / name for top, _, names in os.walk(path) for name in names]
        size = sum(-(-item.lstat().st_size // cluster) * cluster for item in inside if item.exists() or item.is_symlink())
        files.append((mount, path.name, size))
    return files, bins


def trash_refusal(paths) -> str | None:
    """Why `paths` would not all really go to the Recycle Bin (None: they would). Windows only: the trash of Linux (gio, the
    freedesktop folder) fails rather than delete."""
    if sys.platform != 'win32':
        return None
    try:
        return recycle_refusal(*_windows_bins([path for path in map(Path, paths) if path.exists()]))
    except OSError as error:
        return f'the Recycle Bin could not be checked ({error})'


def _windows_trash(paths) -> None:
    import ctypes
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [('hwnd', wintypes.HWND), ('wFunc', wintypes.UINT), ('pFrom', wintypes.LPCWSTR), ('pTo', wintypes.LPCWSTR),
                    ('fFlags', ctypes.c_ushort), ('fAnyOperationsAborted', wintypes.BOOL), ('hNameMappings', ctypes.c_void_p),
                    ('lpszProgressTitle', wintypes.LPCWSTR)]
    FO_DELETE, FOF_SILENT, FOF_NOCONFIRMATION, FOF_ALLOWUNDO, FOF_NOERRORUI = 3, 0x4, 0x10, 0x40, 0x400
    names = ''.join(str(Path(path).resolve()) + '\0' for path in paths) + '\0'
    operation = SHFILEOPSTRUCTW(None, FO_DELETE, names, None, FOF_SILENT | FOF_NOCONFIRMATION | FOF_ALLOWUNDO | FOF_NOERRORUI,
                                False, None, None)
    code = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(operation))
    if code or operation.fAnyOperationsAborted:
        raise OSError(f'the Recycle Bin refused the files (code {code})')


def _xdg_move(path: Path) -> None:
    from datetime import datetime
    from urllib.parse import quote
    trash = _xdg_trash()
    (trash / 'files').mkdir(parents=True, exist_ok=True)
    (trash / 'info').mkdir(parents=True, exist_ok=True)
    name, number = path.name, 1
    while (trash / 'files' / name).exists() or (trash / 'info' / (name + '.trashinfo')).exists():
        number += 1
        name = f'{path.stem}.{number}{path.suffix}' if path.is_file() else f'{path.name}.{number}'
    (trash / 'info' / (name + '.trashinfo')).write_text(
        f'[Trash Info]\nPath={quote(str(path.resolve()))}\nDeletionDate={datetime.now().strftime("%Y-%m-%dT%H:%M:%S")}\n',
        encoding='utf-8')
    shutil.move(str(path), str(trash / 'files' / name))


def to_trash(paths) -> None:
    paths = [Path(path) for path in paths if Path(path).exists()]
    if not paths:
        return
    if sys.platform == 'win32':
        refusal = trash_refusal(paths)             # checked again at the last moment: nothing is ever deleted for good here
        if refusal:
            raise OSError(f'not moved to the Recycle Bin, nothing deleted: {refusal}')
        _windows_trash(paths)
        return
    if shutil.which('gio'):
        subprocess.run(['gio', 'trash', '--', *map(str, paths)], check=True, capture_output=True, timeout=60)
        return
    for path in paths:
        _xdg_move(path)


def selection_refusal(plans) -> str | None:
    """Why the files of a whole selection would not all really go to the Recycle Bin (None: they would): one game's refusal, or
    their files counted together, which one game alone does not see (two exports of 900 MB on a bin of 1,535 MB: the second
    would empty the first). The saves are counted by delete_selection, once the player has said whether they go."""
    return next((item.refusal for item in plans if item.refusal), None) or trash_refusal(
        [path for item in plans if item.trash for path in item.files])


def delete_selection(plans, with_saves: bool) -> list:
    """Delete a selection as one removal: on Windows everything that goes to the Recycle Bin in a single call (its files counted
    together and checked at the last moment), then what has no bin. When the bin refuses or fails, nothing at all is deleted.
    The Linux trash has no size that would empty one game for the next, and fails rather than delete: there each game goes to
    it on its own, so a failure names only the games that stayed. Nothing has its final deletion after a failure. The plans
    that failed, with their error."""
    def going(item):
        return item.files + (item.saves if with_saves else [])
    try:
        refusal = next((item.refusal for item in plans if item.refusal), None)
        if refusal:
            raise OSError(f'not moved to the Recycle Bin, nothing deleted: {refusal}')
        if sys.platform == 'win32':
            to_trash([path for item in plans if item.trash for path in going(item)])
    except (OSError, subprocess.SubprocessError) as error:
        return [(item, error) for item in plans]
    failed = []
    if sys.platform != 'win32':
        for item in plans:
            if item.trash:
                try:
                    to_trash(going(item))
                except (OSError, subprocess.SubprocessError) as error:
                    failed.append((item, error))
        if failed:
            return failed + [(item, OSError('kept: another game could not go to the trash')) for item in plans if not item.trash]
    for item in plans:
        if not item.trash:
            try:
                delete(item, with_saves)
            except OSError as error:
                failed.append((item, error))
    return failed


def delete(plan: Plan, with_saves: bool) -> None:
    """Delete what `plan` lists (the saves only `with_saves`): to the trash when it has one, else for good."""
    paths = plan.files + (plan.saves if with_saves else [])
    if plan.refusal:
        raise OSError(f'not moved to the Recycle Bin, nothing deleted: {plan.refusal}')
    if plan.trash:
        to_trash(paths)
        return
    for path in paths:
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        elif path.exists() or path.is_symlink():
            path.unlink()
