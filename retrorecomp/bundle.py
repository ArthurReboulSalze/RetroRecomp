"""Making a bundle (« Coffret », EN « Bundle ») from games already converted and checked (docs/BUNDLES.md).

Arthur's decisions of 6 December 2026: one file holds a small launcher and the games' own executables, stored byte for byte
(way C); the games are COPIED (each single executable stays where it is); a game's saves are the same in the bundle and alone;
the bundle opens on the last game played; one machine per bundle; its icon is three of its games' covers stacked (the player
may change it later like any game's); when a game cannot go in, the bundle is made with the others and the result says why.
Only the converter's Conversion mode makes one.

Nothing here converts or rebuilds a game, and no stamp moves: each stored executable is the file its own conversion
published, proved by its receipt (`export_receipt.sha256`, the bytes the batch hashed after publishing) and its replay check
(freshness.published_was_replayed). The manifest copies each game's receipt and report figures (bundle_format.report_record), so
the freshness, the interpreter's figures and the lobby's identity stay per game. The launcher (native/bundle/bundle_launcher.c)
is built once per toolchain and source with the converter's own toolchain, kept under `.deps`, like the CHD reader.

An interface module (stamp_inputs.INTERFACE_MODULES): no game, host or build stamp hashes it.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import unicodedata
from typing import Callable

from . import bundle_format
from .bundle_format import BundleError

SOURCE = Path('native') / 'bundle' / 'bundle_launcher.c'
BUILD_TIMEOUT = 600
ICON_EDGE = 256
# The words a refusal is said with (i18n keys); each game that cannot go in gets one.
REFUSALS = ('bundle_refused_report', 'bundle_refused_unproved', 'bundle_refused_old', 'bundle_refused_machine',
            'bundle_refused_other_machine', 'bundle_refused_folder', 'bundle_refused_twice', 'bundle_refused_bundle')
# The words a refusal of the whole bundle is said with (BundleRefused.reason), each an i18n key.
WHOLE_REFUSALS = ('bundle_too_few', 'bundle_name_taken', 'bundle_name_bad', 'bundle_busy', 'bundle_icon_none',
                  'bundle_check_failed', 'bundle_write_failed', 'bundle_format_refused')


class BundleRefused(ValueError):
    """The bundle cannot be made; `reason` is the i18n key that says why."""

    def __init__(self, reason: str, detail: str = ''):
        super().__init__(detail or reason)
        self.reason, self.detail = reason, detail


@dataclass
class Member:
    executable: Path
    report_path: Path | None
    title: str = ''
    report: dict = field(default_factory=dict)
    sha256: str = ''
    refused: str = ''          # an i18n key of REFUSALS, '' when the game goes in


@dataclass
class Assembly:
    bundle: Path
    folder: Path
    manifest: dict
    included: list
    refused: list              # (title, executable name, reason key)
    warnings: list = field(default_factory=list)     # what went less well without stopping it (the icon, bundle.json)


# --- the launcher -----------------------------------------------------------------------------------------------------------

def _cmake_text() -> str:
    return '\n'.join((
        'cmake_minimum_required(VERSION 3.16)', 'project(bundle_launcher C)', 'set(CMAKE_C_STANDARD 11)',
        'add_executable(bundle_launcher WIN32 bundle_launcher.c)',
        'if(WIN32)', '  target_sources(bundle_launcher PRIVATE launcher.rc)', 'endif()',
        'if(MSVC)', '  target_compile_options(bundle_launcher PRIVATE /W3 /O2)',
        'else()', '  target_compile_options(bundle_launcher PRIVATE -O2 -Wall)', '  target_link_options(bundle_launcher PRIVATE -s)',
        'endif()')) + '\n'


def _rc_text() -> str:
    # The icon group the bundle's icon replaces (scummvm_export.apply_icon needs one) and the program's description.
    return ('#include <winver.h>\n1 ICON "launcher.ico"\n'
            'VS_VERSION_INFO VERSIONINFO\nFILEVERSION 1,0,0,0\nPRODUCTVERSION 1,0,0,0\nFILEOS VOS_NT_WINDOWS32\nFILETYPE VFT_APP\n'
            'BEGIN\n BLOCK "StringFileInfo"\n BEGIN\n  BLOCK "040904B0"\n  BEGIN\n'
            '   VALUE "CompanyName", "Retro-Recomp"\n   VALUE "FileDescription", "Retro-Recomp bundle"\n'
            '   VALUE "ProductName", "Retro-Recomp"\n   VALUE "OriginalFilename", "bundle.exe"\n'
            '  END\n END\n BLOCK "VarFileInfo"\n BEGIN\n  VALUE "Translation", 0x409, 1200\n END\nEND\n')


def _icon_source() -> Path:
    from .paths import ASSETS
    return ASSETS / 'assets' / 'Retro-Recomp.ico'


def launcher_stamp() -> str:
    """The launcher's own stamp: its source, its build lines and resources, and the target. A bundle records it; the launcher
    is built again when it changes (a bundle made before keeps the launcher it holds)."""
    from .core import ASSETS
    from .platforms import target_id
    digest = hashlib.sha256()
    for part in ((ASSETS / SOURCE).read_bytes().replace(b'\r\n', b'\n'), _cmake_text().encode(), _rc_text().encode(),
                 _icon_source().read_bytes(), target_id().encode()):
        digest.update(hashlib.sha256(part).digest())
    return digest.hexdigest()


def launcher_folder() -> Path:
    from .core import ROOT
    from .toolchain import suffix
    return ROOT / '.deps' / f'bundle-launcher-{launcher_stamp()[:12]}{suffix()}'


def build_launcher(folder: Path, emit: Callable[[str], None] = print) -> Path:
    """Build the launcher in `folder` (its sources, CMake project and build) with the converter's toolchain."""
    from .core import ASSETS, ConversionError, run, toolchain
    from .platforms import build_executable, cmake_target_args
    folder = Path(folder)
    build = folder / 'build'
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'bundle_launcher.c').write_bytes((ASSETS / SOURCE).read_bytes())
    (folder / 'CMakeLists.txt').write_text(_cmake_text(), encoding='utf-8', newline='\n')
    (folder / 'launcher.rc').write_text(_rc_text(), encoding='utf-8', newline='\n')
    shutil.copyfile(_icon_source(), folder / 'launcher.ico')
    cmake, generator = toolchain()
    log = folder / 'build.log'
    run([cmake, '-S', folder, '-B', build, '-G', generator, *cmake_target_args()], log=log, emit=emit, timeout=BUILD_TIMEOUT)
    run([cmake, '--build', build, '--config', 'Release', '--target', 'bundle_launcher'], log=log, emit=emit, timeout=BUILD_TIMEOUT)
    exe = build_executable(build, 'bundle_launcher')
    if not exe.is_file():
        raise ConversionError(f'The bundle launcher was not built (see {log}).')
    return exe


def ensure_launcher(emit: Callable[[str], None] = print) -> Path:
    """The launcher program, built once per stamp and toolchain under .deps (a few seconds with the portable toolchain)."""
    from .platforms import build_executable
    exe = build_executable(launcher_folder() / 'build', 'bundle_launcher')
    if exe.is_file():
        return exe
    emit('Bundle: building the launcher (first use)...')
    return build_launcher(launcher_folder(), emit)


# --- the icon: three covers stacked ----------------------------------------------------------------------------------------

def stacked_icon(pictures: list) -> bytes:
    """A 256-pixel PNG of up to three pictures (PNG bytes, the games' own icons) stacked from the back left to the front right."""
    from PIL import Image
    canvas = Image.new('RGBA', (ICON_EDGE, ICON_EDGE), (0, 0, 0, 0))
    chosen = [picture for picture in pictures if picture][:3]
    if not chosen:
        raise BundleRefused('bundle_icon_none')
    edge = ICON_EDGE if len(chosen) == 1 else ICON_EDGE * 3 // 4 if len(chosen) == 2 else ICON_EDGE * 5 // 8
    step = 0 if len(chosen) == 1 else (ICON_EDGE - edge) // (len(chosen) - 1)
    for place, data in enumerate(reversed(chosen)):            # the first game is at the front
        with Image.open(BytesIO(data)) as source:
            picture = source.convert('RGBA')
        picture.thumbnail((edge, edge), Image.LANCZOS)
        x = place * step + (edge - picture.width) // 2
        y = place * step + (edge - picture.height) // 2
        canvas.alpha_composite(picture, (x, y))
    out = BytesIO()
    canvas.save(out, format='PNG')
    return out.getvalue()


def _icon_file(png: bytes, folder: Path) -> Path:
    from PIL import Image
    path = folder / 'bundle.ico'
    with Image.open(BytesIO(png)) as picture:
        picture.save(path, format='ICO', sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    return path


def game_icon(executable: Path) -> bytes | None:
    from .game_details import pe_icon
    try:
        icon = pe_icon(executable)
    except (OSError, ValueError):
        return None
    return icon if icon and icon.startswith(b'\x89PNG') else None


def cover_picture(member) -> bytes | None:
    """The small cover a bundle stores for a game (bundle_format: a BMP at most COVER_WIDTH x COVER_HEIGHT): the box art its
    conversion embedded (its report's `artwork.image`, when the file is still there), else the game's own icon (a cover the
    player applied since, cover_apply, is in the icon only), else None: the screen shows a plain label. Never raises."""
    from PIL import Image
    report = member.report if isinstance(member.report, dict) else {}
    art = report.get('artwork') if isinstance(report.get('artwork'), dict) else {}
    source = None
    try:
        image = art.get('image')
        if image and not report.get('cover_applied') and Path(image).is_file():
            source = Image.open(image)
        else:
            icon = game_icon(member.executable)
            source = Image.open(BytesIO(icon)) if icon else None
        if source is None:
            return None
        with source:
            picture = source.convert('RGBA')
        back = Image.new('RGBA', picture.size, (30, 27, 20, 255))       # a transparent margin on the label card's colour
        picture = Image.alpha_composite(back, picture).convert('RGB')
        picture.thumbnail((bundle_format.COVER_WIDTH, bundle_format.COVER_HEIGHT), Image.LANCZOS)
        out = BytesIO()
        picture.save(out, format='BMP')
        data = out.getvalue()
        return data if len(data) <= bundle_format.MAX_COVER else None
    except Exception:          # a damaged or odd picture: the label instead
        return None


# --- the games ---------------------------------------------------------------------------------------------------------------

def find_report(executable: Path) -> Path | None:
    """The conversion report of a published executable: datas/reports/*/conversion-report.json beside it that names it."""
    reports = executable.parent / 'datas' / 'reports'
    try:
        candidates = sorted(reports.glob('*/conversion-report.json'))
    except OSError:
        return None
    for path in candidates:
        try:
            report = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        if isinstance(report, dict) and report.get('executable') == executable.name:
            return path
    return None


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, 'rb') as stream:
        while chunk := stream.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def check_member(member: Member, system: str | None) -> Member:
    """Fill `member` from its report and executable; `refused` says why a game cannot go in ('' when it can)."""
    from .systems import get_profile
    member.title = member.title or member.executable.stem
    try:
        report = json.loads(Path(member.report_path).read_text(encoding='utf-8')) if member.report_path else None
    except (OSError, ValueError):
        report = None
    if not isinstance(report, dict):
        member.refused = 'bundle_refused_report'
        return member
    member.report = report
    rom = report.get('rom') if isinstance(report.get('rom'), dict) else {}
    machine = (report.get('system') or {}).get('id') if isinstance(report.get('system'), dict) else None
    if not bundle_format.SHA.fullmatch(str(rom.get('sha256', ''))) or report.get('executable') != member.executable.name:
        member.refused = 'bundle_refused_report'
        return member
    if bundle_format.is_bundle(member.executable):
        member.refused = 'bundle_refused_bundle'
        return member
    try:
        profile = get_profile(machine)
    except (KeyError, ValueError, TypeError):
        member.refused = 'bundle_refused_report'
        return member
    if system is not None and machine != system:
        member.refused = 'bundle_refused_other_machine'
        return member
    if not profile.bundle_home:
        member.refused = 'bundle_refused_machine'
        return member
    try:
        member.sha256 = _sha256(member.executable)
    except OSError:
        member.refused = 'bundle_refused_report'
        return member
    member.refused = '' if proved(report, member.sha256) else 'bundle_refused_unproved'
    if member.refused:
        return member
    if report.get('bundle_home') != bundle_format.HOME_CONTRACT:
        member.refused = 'bundle_refused_old'
        return member
    return member


def proved(report: dict, sha256: str) -> bool:
    """Whether the file of SHA-256 `sha256` is the one its conversion checked: the receipt names it, when the batch wrote one
    (it does when the game's run recorded feedback); else the replay chain names it, the replayed program
    (`packed_candidate_sha256`) with its identity trailer or a cover applied since (freshness.published_was_replayed). A report
    that makes neither claim proves nothing, and a validation that failed never stands."""
    from .freshness import published_was_replayed
    receipt = report.get('export_receipt') if isinstance(report.get('export_receipt'), dict) else None
    validation = report.get('native_validation') if isinstance(report.get('native_validation'), dict) else {}
    if validation.get('passed') is False:
        return False
    if receipt is not None:
        return receipt.get('schema') == 3 and receipt.get('sha256') == sha256 and published_was_replayed(report, sha256)
    candidate = report.get('packed_candidate_sha256')
    return bool(bundle_format.SHA.fullmatch(str(candidate or ''))) and published_was_replayed(report, sha256)


def file_name(name: str) -> str:
    """The bundle's file name from the name the player gave: the characters Windows refuses become '-'."""
    cleaned = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', '-', ' '.join(str(name).split())).strip(' .-')[:120]
    if not cleaned or not bundle_format.title_ok(cleaned):
        raise BundleRefused('bundle_name_bad')
    executable = cleaned + ('.exe' if os.name == 'nt' else '')
    if not bundle_format.executable_name_ok(executable):
        raise BundleRefused('bundle_name_bad')
    return executable


def folder_name(executable: str) -> str:
    """The bundle's folder in datas/bundles: its name in plain ASCII, and a short digest of its file name (two names that read
    the same in ASCII stay apart)."""
    stem = executable[:-4] if executable.lower().endswith('.exe') else executable
    ascii_name = unicodedata.normalize('NFKD', stem).encode('ascii', 'ignore').decode('ascii')
    slug = re.sub(r'[^A-Za-z0-9._-]+', '_', ascii_name).strip('._-')[:40] or 'bundle'
    return f'{slug}-{hashlib.sha256(stem.casefold().encode("utf-8")).hexdigest()[:8]}'


def plan(executables: list, reports: list | None = None, titles: list | None = None) -> tuple[str | None, list]:
    """The machine of a bundle and its members, each checked (`refused` set for those that cannot go in). The machine is the
    first readable game's; a game of another machine, of another folder or twice the same dump is refused."""
    members, system, folder, seen = [], None, None, set()
    for index, executable in enumerate(executables):
        # Its path as the list has it, never the one behind a link, a network drive's letter or a short name: the bundle is
        # written beside it, and the window finds its row by that path.
        executable = Path(os.path.abspath(executable))
        report = Path(reports[index]) if reports and reports[index] else find_report(executable)
        member = check_member(Member(executable, report, (titles[index] if titles else '') or ''), system)
        if not member.refused:
            identity = member.report['rom']['sha256']
            if identity in seen:
                member.refused = 'bundle_refused_twice'
            elif folder is not None and os.path.normcase(executable.parent.resolve()) != os.path.normcase(folder.resolve()):
                member.refused = 'bundle_refused_folder'
            else:
                seen.add(identity)
                system = system or member.report['system']['id']
                folder = folder or executable.parent
        members.append(member)
    return system, members


def launcher_check(staged: Path, timeout: int = 120) -> None:
    """Run the staged bundle with --bundle-check, as a player's start reads it: its own launcher must accept the manifest, the
    launcher and every stored game (review S8: the Python writer and the C reader check what each can; this proves they agree,
    and that the launcher starts on this PC). No window: the option shows none. Raises BundleRefused."""
    import subprocess
    try:
        run = subprocess.run([str(staged), bundle_format.OPTION_CHECK], capture_output=True, timeout=timeout,
                             creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except (OSError, subprocess.SubprocessError) as error:
        raise BundleRefused('bundle_check_failed', str(error)) from error
    if run.returncode != 0:
        said = (run.stdout + run.stderr).decode('utf-8', 'replace').strip()[-400:]
        raise BundleRefused('bundle_check_failed', f'exit {run.returncode}: {said}')


def assemble(name: str, executables: list, *, reports: list | None = None, titles: list | None = None,
             emit: Callable[[str], None] = print, launcher: Path | None = None, now: datetime | None = None,
             check: bool | None = None) -> Assembly:
    """Make the bundle `name` of `executables` (published games of one machine, in one folder) beside them, atomically.
    A game that cannot go in is left out and listed in `refused`; fewer than two games left, or a bundle its own launcher does
    not accept: BundleRefused. An existing file of that name is replaced only when it is a bundle. Also writes
    datas/bundles/<folder>/bundle.json and the games' reports. `check` runs the staged bundle with --bundle-check before it is
    put in place (default: when the launcher is the one built here; a test's stand-in launcher is no program)."""
    from . import __version__
    from .platforms import target_id
    system, members = plan(executables, reports, titles)
    kept = [member for member in members if not member.refused]
    refused = [(member.title, member.executable.name, member.refused) for member in members if member.refused]
    if len(kept) < bundle_format.MIN_GAMES:
        raise BundleRefused('bundle_too_few', '; '.join(f'{title}: {reason}' for title, _, reason in refused))
    home = kept[0].executable.parent
    executable = file_name(name)
    target = home / executable
    if target.exists() and not bundle_format.is_bundle(target):
        raise BundleRefused('bundle_name_taken', str(target))
    folder = folder_name(executable)
    program = launcher or ensure_launcher(emit)
    check = launcher is None if check is None else check
    warnings = []
    staging = home / 'datas' / 'bundles'
    try:
        staging.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(prefix='.staging-', dir=staging))     # on the target's volume, in a folder no list reads
    except OSError as error:
        raise BundleRefused('bundle_write_failed', str(error)) from error
    try:
        staged_launcher = work / ('launcher' + program.suffix)
        shutil.copyfile(program, staged_launcher)
        if os.name == 'nt':
            # The icon is a nicety (decision 6): any trouble with it keeps the launcher's own icon and is said (review S6).
            try:
                pictures = [game_icon(member.executable) for member in kept]
                if any(pictures):
                    from .scummvm_export import apply_icon
                    if not apply_icon(staged_launcher, _icon_file(stacked_icon(pictures), work)):
                        warnings.append('icon: the launcher has no icon group; its own icon is kept')
            except Exception as error:        # PIL, struct, the resource update: never the bundle's failure
                shutil.copyfile(program, staged_launcher)
                warnings.append(f'icon: {error}; the launcher\'s own icon is kept')
        header = {'name': executable[:-4] if executable.lower().endswith('.exe') else executable, 'folder': folder,
                  'system': system, 'target': target_id(), 'converter': __version__,
                  'created_utc': (now or datetime.now(timezone.utc)).strftime('%Y-%m-%dT%H:%M:%SZ'),
                  'launcher_stamp': launcher_stamp() if launcher is None else _sha256(program)}
        games = [{'path': member.executable, 'id': member.report['rom']['sha256'], 'title': member.title,
                  'executable': member.executable.name, 'report': member.report, 'cover': cover_picture(member)}
                 for member in kept]
        without = [member.title for member, game in zip(kept, games) if not game['cover']]
        if without:
            warnings.append('no cover: ' + ', '.join(without) + ' (the screen of covers shows a plain label for them)')
        staged = work / ('bundle-staged' + ('.exe' if os.name == 'nt' else ''))
        try:
            made = bundle_format.write(staged, staged_launcher, games, header)
        except BundleError as error:
            raise BundleRefused('bundle_format_refused', str(error)) from error
        except OSError as error:
            raise BundleRefused('bundle_write_failed', str(error)) from error
        # The bytes stored are the ones each receipt names (the file did not change while it was copied).
        for member, stored in zip(kept, made.games):
            if stored.sha256 != member.sha256:
                raise BundleRefused('bundle_refused_unproved', member.title)
        if os.name != 'nt':
            os.chmod(staged, 0o755)
        if check:
            launcher_check(staged)
        data = home / 'datas' / 'bundles' / folder
        reports_folder = data / 'reports'
        try:          # the games' reports first: a failure here leaves the bundle before as it was (review S6)
            reports_folder.mkdir(parents=True, exist_ok=True)
            for member in kept:
                if member.report_path and Path(member.report_path).parent.is_dir():
                    shutil.copytree(Path(member.report_path).parent, reports_folder / Path(member.report_path).parent.name,
                                    dirs_exist_ok=True)
        except OSError as error:
            raise BundleRefused('bundle_write_failed', str(error)) from error
        try:
            os.replace(staged, target)
        except PermissionError as error:
            raise BundleRefused('bundle_busy', str(target)) from error
        except OSError as error:
            raise BundleRefused('bundle_write_failed', str(error)) from error
        from .library import atomic_json
        try:
            atomic_json(data / 'bundle.json', {'schema': 1, 'bundle': executable, 'manifest': made.manifest,
                                               'refused': [{'title': t, 'executable': e, 'reason': r} for t, e, r in refused]})
        except OSError as error:      # the bundle is in place and complete: its manifest is inside it, read again by the lists
            warnings.append(f'bundle.json not written: {error}')
        return Assembly(target, data, made.manifest, [member.title for member in kept], refused, warnings)
    finally:
        shutil.rmtree(work, ignore_errors=True)
