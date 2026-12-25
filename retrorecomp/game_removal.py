"""Delete a converted game from the player's disk: Compiled Games' « Delete game… » (the owner's request of 27 November 2026)
and the front-end's (his, 14 December 2026: the same plan and the same removal after a question, the saves always kept).

What goes: the game's executable, its conversion report folder (`datas/reports/<game>/`), its Linux launcher and its custom settings
(`datas/profiles/<game>.ini`, game_profiles; the owner, 29 November 2026: « quand on supprime le jeu, on supprime aussi ses
réglages »), and, only when the player ticks it, its saves and quick states (`datas/games/<…>-<ROM identity>`). What never goes: the source ROM, the library's
observations and the shared paths (knowledge, not the game), another game's files.

Only what the converter itself made: the executable must carry the game's ROM identity (the identity every export embeds;
an older Master System, Game Gear or Game Boy export without it is proved by the receipt its own report holds),
the report must name that executable and that identity, and everything must lie inside the configured output folders.
Files go to the Recycle Bin on a fixed Windows drive, to the trash on Linux (`gio trash`, else the freedesktop trash of the
home's file system); where there is none (a network or removable drive, no trash), the dialog says the deletion is final.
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


def inside(path: Path, roots) -> bool:
    """Whether `path` really is under one of `roots` (resolved): a link that leads elsewhere is not. player_copies asks it too."""
    try:
        path = path.resolve()
    except OSError:
        return False
    return any(path == root or path.is_relative_to(root) for root in roots)


def identity_of(executable: Path) -> str | None:
    """The ROM an executable says it was made from, by its own bytes. player_copies asks it too."""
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
    if not inside(executable.parent, roots):
        raise Refused('outside the output folders')
    from .batch import newer_export
    if newer_export(executable.parent, game.identity, [executable]):
        raise Newer('made by a later Retro-Recomp')
    result = Plan(game)
    if executable.exists():
        if executable.is_dir():
            raise Refused('the executable does not carry this game')
        found = identity_of(executable)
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
                    or folder.parent != executable.parent / 'datas' / 'reports' or not inside(folder, roots)):
                raise Refused('the report is not this game\'s')
            result.files.append(folder)
    if not result.files:
        raise Refused('nothing of this game is left')
    from .game_profiles import profile_path
    profile = profile_path(executable)             # its custom settings go with it (never alone: the game must be shown first)
    if profile.is_file() and inside(profile, roots):
        result.files.append(profile)
    from .linux_desktop import launcher_files
    result.files += launcher_files(executable, game.identity)
    result.saves = [entry for entry in save_entries(game, leaving) if inside(entry, roots)]
    result.kept = [entry for entry in kept_saves(game, leaving) if inside(entry, roots)]
    result.trash = trash_available(*result.files, *result.saves)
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


def trash_available(*paths) -> bool:
    """Can all of `paths` go to a Recycle Bin or trash (else their deletion is final)?"""
    if sys.platform == 'win32':
        try:
            return all(_windows_fixed_drive(path) for path in paths)
        except OSError:
            return False
    if shutil.which('gio'):
        try:                # asked of the system: some drives (a tmpfs, a mount of the system) have no trash
            answer = subprocess.run(['gio', 'info', '-a', 'access::can-trash', '--', *map(str, paths)],
                                    capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60)
        except (OSError, subprocess.SubprocessError):
            return False
        return answer.returncode == 0 and answer.stdout.count('access::can-trash: TRUE') == len(paths)
    trash = _xdg_trash()
    try:
        return trash is not None and all(os.stat(path).st_dev == os.stat(Path.home()).st_dev for path in paths)
    except OSError:
        return False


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
        _windows_trash(paths)
        return
    if shutil.which('gio'):
        subprocess.run(['gio', 'trash', '--', *map(str, paths)], check=True, capture_output=True, timeout=60)
        return
    for path in paths:
        _xdg_move(path)


def delete(plan: Plan, with_saves: bool) -> None:
    """Delete what `plan` lists (the saves only `with_saves`): to the trash when it has one, else for good."""
    paths = plan.files + (plan.saves if with_saves else [])
    if plan.trash:
        to_trash(paths)
        return
    for path in paths:
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        elif path.exists() or path.is_symlink():
            path.unlink()
