"""Export of an adventure game as one executable: the ScummVM runtime with the player's game files appended (docs/SCUMMVM.md).

Retro-Recomp's own code (MIT). It never links or includes ScummVM: it starts the separately built GPL runtime
(retrorecomp/scummvm_build.py, native/scummvm) as a program to ask which game a folder holds, and appends the folder's files,
byte for byte and uncompressed, to a copy of that runtime. One generic method for every game:

* ScummVM's own detection (`--detect`) says which game the folder holds: gameid, engine, language, platform, description;
* several candidates are never resolved by code: the player's choice (1-based) is required and stored in the manifest;
* the runtime is the build family of the detected engine (scummvm_build.family_for), never a per-game list;
* the exe is named after the detected title the way the other machines name theirs; its id is a digest of the folder's names
  and sizes; the pack, the launch manifest and datas/ are the same for every game.

Pack layout (read by native/scummvm, backends/fs/packed): [program][file data...][index][trailer], trailer = b'RRADVPK1' +
u64 index offset + u64 index size; index entry = u16 path length, UTF-8 path with '/', u64 offset, u64 size (little endian).
The launch manifest is the pack file '.rr/launch.ini'.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import struct
import subprocess
import tempfile
import zipfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path

from . import scummvm_disc

PACK_MAGIC = b'RRADVPK1'
MANIFEST = '.rr/launch.ini'
CHUNK = 8 * 1024 * 1024
# Files of the player's folder that are not game data: the Batocera launcher stub.
SKIPPED_SUFFIXES = ('.scummvm',)
LANGUAGES = {'English', 'French', 'German', 'Italian', 'Spanish', 'Czech', 'Hebrew', 'Russian', 'Polish', 'Japanese',
             'Korean', 'Chinese', 'Portuguese', 'Swedish', 'Dutch', 'Hungarian', 'Danish', 'Norwegian', 'Finnish', 'Greek',
             'Catalan', 'Basque', 'Croatian', 'Turkish', 'Ukrainian', 'Belarusian', 'Arabic', 'Persian'}
NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
# The path starts with a UNC prefix, a drive letter followed by a separator, or '/': a title such as "Part V: The End"
# must not be read as a drive.
_LINE = re.compile(r'^(\w+):(\S+)\s+(.*?)\s+((?:\\\\|[A-Za-z]:[\\/]|/).*)$')


class ScummvmExportError(RuntimeError):
    pass


@dataclass
class Candidate:
    engine: str
    gameid: str
    description: str
    title: str
    language: str = ''
    platform: str = ''

    def as_dict(self) -> dict:
        return {'engine': self.engine, 'gameid': self.gameid, 'description': self.description, 'title': self.title,
                'language': self.language, 'platform': self.platform}


@dataclass
class Export:
    exe: Path
    candidate: Candidate
    choice: int
    candidates: list = field(default_factory=list)
    game_id: str = ''
    datas_name: str = ''
    family: str = ''
    files: int = 0
    data_bytes: int = 0


# --- detection (ScummVM's own tables, through the detection runtime) ---------------------------------------------------

def parse_detection(output: str, folder: Path) -> list[Candidate]:
    """The candidates ScummVM's `--detect` prints for exactly `folder` (sub-folders of a recursive listing are ignored)."""
    root = os.path.normcase(os.path.normpath(str(folder)))
    found: list[Candidate] = []
    for line in output.splitlines():
        match = _LINE.match(line.strip())
        if not match:
            continue
        engine, gameid, description, path = match.groups()
        if os.path.normcase(os.path.normpath(path.strip())) != root:
            continue
        tail = re.search(r'\(([^()]*)\)\s*$', description)
        tokens = tail.group(1).split('/') if tail else []
        found.append(Candidate(engine, gameid, description.strip(),
                               description[:tail.start()].strip() if tail else description.strip(),
                               next((t for t in tokens if t in LANGUAGES), ''),
                               '/'.join(t for t in tokens if t not in LANGUAGES)))
    return found


def detect(folder: Path, runtime: Path, timeout: int = 900) -> list[Candidate]:
    """Ask ScummVM's own detection (the separate GPL program) which game `folder` holds; nothing is written in `folder`."""
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', RR_NO_DIALOGS='1')
    folder = Path(folder).resolve()      # ScummVM prints absolute paths: a relative folder must match them
    with tempfile.TemporaryDirectory() as scratch:
        config = Path(scratch) / 'detect.ini'
        result = subprocess.run([str(runtime), f'--config={config}', '--detect', f'--path={folder}'], env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding='utf-8', errors='replace',
                                timeout=timeout, creationflags=NO_WINDOW)
    return parse_detection(result.stdout, folder)


# --- names --------------------------------------------------------------------------------------------------------------

def exe_title(title: str) -> str:
    """The exe name of a detected title, as the other machines spell theirs ("The X" -> "X, The"; no ':' or forbidden
    characters)."""
    text = title.strip()
    if text.lower().startswith('the '):
        text = text[4:] + ', The'
    text = text.replace(': ', ' - ').replace(':', ' -')
    text = re.sub(r'[<>"/\\|?*\x00-\x1f]', '', text)
    return text.strip().rstrip('.') or 'Game'


def datas_name(title: str) -> str:
    """The folder name part under datas/games, as the other machines spell it (words joined by '_')."""
    return re.sub(r'[^A-Za-z0-9]+', '_', exe_title(title)).strip('_') or 'Game'


def game_files(folder: Path) -> list[tuple[str, Path]]:
    """(relative path with '/', file) of every game file of the folder, in a stable order."""
    files = []
    for root, dirs, names in os.walk(folder):
        dirs.sort()
        for name in sorted(names):
            if name.lower().endswith(SKIPPED_SUFFIXES):
                continue
            full = Path(root) / name
            files.append((full.relative_to(folder).as_posix(), full))
    return files


def recovery_record(folder: Path) -> dict:
    """Each file of the pack with its size and SHA-256, for the report: the identity below is of names and sizes only, and this is
    what lets a later conversion take the game's files back from its export (rom_from_export)."""
    files = []
    for rel, path in game_files(folder):
        with open(path, 'rb') as stream:
            files.append([rel, path.stat().st_size, hashlib.file_digest(stream, 'sha256').hexdigest()])
    return {'files': files}


def folder_id(folder: Path) -> str:
    """First 12 hex digits of SHA-256 over the sorted 'path<TAB>size' lines of the game files (names and sizes only)."""
    lines = sorted(f'{rel}\t{path.stat().st_size}' for rel, path in game_files(folder))
    return hashlib.sha256('\n'.join(lines).encode('utf-8')).hexdigest()[:12]


# --- the pack -----------------------------------------------------------------------------------------------------------

def manifest_text(target: str, name: str, game_id: str, choice: int = 1, candidates: int = 1, data: bool = False) -> str:
    """The launch manifest of the pack. `data`: the pack carries the engine data files and GUI themes as `.rr/data/*`
    (platforms without embedded resources), which the launch adds to ScummVM's search paths."""
    return (f'target={target}\nname={name}\nid={game_id}\nchoice={choice}\ncandidates={candidates}\n'
            + ('data=1\n' if data else ''))


def data_members(runtime: Path) -> tuple:
    """The `.rr/data/<name>` members of a runtime that has its data collected beside it (scummvm_build.collect_data)."""
    folder = Path(runtime).parent / 'data'
    if not folder.is_dir():
        return ()
    return tuple((f'.rr/data/{path.name}', path.read_bytes()) for path in sorted(folder.iterdir()) if path.is_file())


def write_pack(program: Path, folder: Path, out: Path, manifest: str, extra: tuple = ()) -> tuple[int, int]:
    """Copy `program` to `out` and append the folder's files byte for byte, the manifest and the index.
    Returns (files, data bytes). `extra` adds (pack path, bytes) members (authored test data)."""
    entries: list[tuple[str, int, int]] = []
    out.parent.mkdir(parents=True, exist_ok=True)
    temporary = out.with_name(out.name + '.part')
    with open(program, 'rb') as source, open(temporary, 'wb') as target:
        while block := source.read(CHUNK):
            target.write(block)
        for rel, path in game_files(folder):
            start, size = target.tell(), 0
            with open(path, 'rb') as data:
                while block := data.read(CHUNK):
                    target.write(block)
                    size += len(block)
            entries.append((rel, start, size))
        for rel, payload in ((MANIFEST, manifest.encode('utf-8')), *extra):
            entries.append((rel, target.tell(), len(payload)))
            target.write(payload)
        index_offset = target.tell()
        for rel, start, size in entries:
            raw = rel.encode('utf-8')
            target.write(struct.pack('<H', len(raw)) + raw + struct.pack('<QQ', start, size))
        target.write(PACK_MAGIC + struct.pack('<QQ', index_offset, target.tell() - index_offset))
    if os.name != 'nt':
        temporary.chmod(0o755)          # the runtime copy keeps its mode, the part file is made by open(): make it executable
    temporary.replace(out)
    game =[e for e in entries if not e[0].startswith('.rr/')]
    return len(game), sum(e[2] for e in game)


def read_pack_index(exe: Path) -> list[tuple[str, int, int]]:
    """(path, offset, size) of every member of a packed exe; [] when it carries no pack."""
    with open(exe, 'rb') as data:
        data.seek(0, os.SEEK_END)
        total = data.tell()
        if total < 24:
            return []
        data.seek(total - 24)
        trailer = data.read(24)
        if trailer[:8] != PACK_MAGIC:
            return []
        offset, size = struct.unpack('<QQ', trailer[8:])
        if offset + size + 24 > total:
            return []
        data.seek(offset)
        raw = data.read(size)
    entries, position = [], 0
    while position < len(raw):
        (length,) = struct.unpack_from('<H', raw, position)
        name = raw[position + 2:position + 2 + length].decode('utf-8')
        start, length_bytes = struct.unpack_from('<QQ', raw, position + 2 + length)
        entries.append((name, start, length_bytes))
        position += 2 + length + 16
    return entries


# --- the icon (Windows: the resource of the copied runtime, before the pack is appended) --------------------------------

def apply_icon(exe: Path, ico: Path) -> bool:
    """Replace the first icon group of `exe` by the icons of `ico` (UpdateResource). False when not on Windows or when the
    executable has no icon group. Must run before the pack is appended (resource updates rewrite the file)."""
    if os.name != 'nt':
        return False
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    RT_ICON, RT_GROUP_ICON = 3, 14
    data = ico.read_bytes()
    reserved, kind, count = struct.unpack_from('<HHH', data, 0)
    if reserved != 0 or kind != 1 or count == 0:
        raise ScummvmExportError(f'{ico} is not an icon file')
    images = []
    for index in range(count):
        w, h, colours, res, planes, bits, size, offset = struct.unpack_from('<BBBBHHII', data, 6 + 16 * index)
        images.append((w, h, colours, res, planes, bits, data[offset:offset + size]))

    group_name, group_language = _first_icon_group(exe)
    if group_name is None:
        return False
    kernel.BeginUpdateResourceW.restype = wintypes.HANDLE
    kernel.BeginUpdateResourceW.argtypes = [wintypes.LPCWSTR, wintypes.BOOL]
    kernel.UpdateResourceW.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, wintypes.WORD,
                                       ctypes.c_void_p, wintypes.DWORD]
    kernel.EndUpdateResourceW.argtypes = [wintypes.HANDLE, wintypes.BOOL]
    handle = kernel.BeginUpdateResourceW(str(exe), False)
    if not handle:
        raise ScummvmExportError(f'cannot update the resources of {exe} ({ctypes.get_last_error()})')
    first_id = 0x7000
    group = struct.pack('<HHH', 0, 1, len(images))
    ok = True
    for number, (w, h, colours, res, planes, bits, image) in enumerate(images):
        buffer = ctypes.create_string_buffer(image, len(image))
        ok = ok and bool(kernel.UpdateResourceW(handle, RT_ICON, first_id + number, group_language, buffer, len(image)))
        group += struct.pack('<BBBBHHIH', w, h, colours, res, planes, bits, len(image), first_id + number)
    group_buffer = ctypes.create_string_buffer(group, len(group))
    name_argument = group_name if isinstance(group_name, int) else ctypes.c_wchar_p(group_name)
    ok = ok and bool(kernel.UpdateResourceW(handle, RT_GROUP_ICON, name_argument, group_language, group_buffer, len(group)))
    if not kernel.EndUpdateResourceW(handle, not ok):
        raise ScummvmExportError(f'cannot write the icon into {exe} ({ctypes.get_last_error()})')
    return ok


def _first_icon_group(exe: Path):
    """(name or id, language) of the first RT_GROUP_ICON of `exe`, or (None, 0)."""
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    LOAD_LIBRARY_AS_DATAFILE = 0x2
    kernel.LoadLibraryExW.restype = wintypes.HMODULE
    kernel.LoadLibraryExW.argtypes = [wintypes.LPCWSTR, wintypes.HANDLE, wintypes.DWORD]
    kernel.FreeLibrary.argtypes = [wintypes.HMODULE]
    module = kernel.LoadLibraryExW(str(exe), None, LOAD_LIBRARY_AS_DATAFILE)
    if not module:
        return None, 0
    found = {'name': None, 'language': 0}
    NameProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMODULE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)
    LangProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMODULE, ctypes.c_void_p, ctypes.c_void_p, wintypes.WORD,
                                  ctypes.c_void_p)
    kernel.EnumResourceNamesW.argtypes = [wintypes.HMODULE, ctypes.c_void_p, NameProc, ctypes.c_void_p]
    kernel.EnumResourceLanguagesW.argtypes = [wintypes.HMODULE, ctypes.c_void_p, ctypes.c_void_p, LangProc,
                                              ctypes.c_void_p]

    def on_name(_module, _kind, name, _param):
        found['name'] = name if name < 0x10000 else ctypes.wstring_at(name)
        return False

    def on_language(_module, _kind, _name, language, _param):
        found['language'] = language
        return False

    try:
        kernel.EnumResourceNamesW(module, ctypes.c_void_p(14), NameProc(on_name), None)
        name = found['name']
        if name is not None:
            name_argument = ctypes.c_void_p(name) if isinstance(name, int) else ctypes.c_wchar_p(name)
            kernel.EnumResourceLanguagesW(module, ctypes.c_void_p(14), name_argument, LangProc(on_language), None)
    finally:
        kernel.FreeLibrary(module)
    return found['name'], found['language']


# --- licence pack and cover ---------------------------------------------------------------------------------------------

def legal_notice() -> str:
    """The licence pack stored in every exe (pack member '.rr/legal.md'): the written offer, the GPL text, FreeType, SDL2 and
    the compiler's runtime, as the profile declares them (notices.py)."""
    from .notices import notice_text
    return notice_text('scummvm')


def folder_cover(title: str, game_folder: Path, *, online: bool = True, emit=print) -> Path:
    """The cover image of a game folder through the converter's cover pipeline (artwork.resolve_cover), by title: images of
    the folder first, then the configured sources, cached in the boxart folder of the 'scummvm' profile. When nothing is
    found, the converter's own artwork (assets/Retro-Recomp-icon-256.png), so a folder always has a cover file."""
    from .artwork import ArtworkError, resolve_cover
    from .cover_settings import load_settings
    from .paths import ASSETS, boxart_cache_directory
    try:
        cover = resolve_cover(Path(title + '.rom'), title, Path(game_folder), online=online,
                              cache_directory=boxart_cache_directory('scummvm'), system_id='scummvm',
                              settings=load_settings(), emit=emit)
        if cover.get('path') and Path(cover['path']).is_file():
            return Path(cover['path'])
    except (ArtworkError, OSError, ValueError) as exc:
        emit(f"ScummVM: no cover found for {title} ({exc}); the converter's own picture is used.")
    return ASSETS / 'assets' / 'Retro-Recomp-icon-256.png'


def prepare_cover(candidate: Candidate, game_folder: Path, work: Path, *, online: bool = True, settings: dict | None = None,
                  explicit: Path | None = None, emit=print) -> tuple[dict, Path | None]:
    """The cover of a detected game through the converter's cover pipeline (artwork.prepare_icon), by title: local images of
    the game folder first, then the configured sources, keyed by the 'scummvm' profile. Returns (artwork report, .ico or None).
    """
    from .artwork import prepare_icon
    from .paths import boxart_cache_directory
    work.mkdir(parents=True, exist_ok=True)
    report = prepare_icon(work, Path(candidate.title + '.rom'), candidate.title, Path(game_folder), explicit=explicit,
                          online=online,
                          cache_directory=boxart_cache_directory('scummvm'), system_id='scummvm', settings=settings,
                          emit=emit)
    icon = work / 'game.ico'
    return report, (icon if report.get('embedded') and icon.is_file() else None)


# --- one game -----------------------------------------------------------------------------------------------------------

def export_game(folder: Path, out_directory: Path, detect_runtime: Path, runtime_for_family, *, choice: int | None = None,
                icon: Path | None = None) -> Export:
    """Detect, name and pack one game folder into `out_directory`. `runtime_for_family(family) -> Path` gives the runtime.
    Raises ScummvmExportError when nothing is detected or when several candidates need the player's choice."""
    from .scummvm_build import family_for
    folder = Path(folder)
    candidates = detect(folder, detect_runtime)
    if not candidates:
        raise ScummvmExportError(f'ScummVM recognises no game in {folder}')
    if len(candidates) > 1 and choice is None:
        raise ScummvmExportError(f'{len(candidates)} candidates in {folder}: the player must choose one')
    index = (choice or 1) - 1
    if not 0 <= index < len(candidates):
        raise ScummvmExportError(f'choice {choice} is not one of the {len(candidates)} candidates')
    picked = candidates[index]
    family = family_for(picked.engine)
    runtime = Path(runtime_for_family(family))
    name, game_id = datas_name(picked.title), folder_id(folder)
    data = data_members(runtime)
    exe = Path(out_directory) / (exe_title(picked.title) + ('.exe' if os.name == 'nt' else ''))     # as core.executable_name
    if icon is not None and os.name == 'nt':
        staged = exe.with_name(exe.name + '.runtime')
        staged.parent.mkdir(parents=True, exist_ok=True)
        staged.write_bytes(runtime.read_bytes())
        apply_icon(staged, icon)
        runtime = staged
    try:
        files, data_bytes = write_pack(runtime, folder, exe, manifest_text(picked.gameid, name, game_id, index + 1,
                                                                          len(candidates), data=bool(data)),
                                       extra=(('.rr/legal.md', legal_notice().encode('utf-8')), *data))
    finally:
        if runtime.name.endswith('.runtime'):
            runtime.unlink(missing_ok=True)
    return Export(exe, picked, index + 1, [c.as_dict() for c in candidates], game_id, name, family, files, data_bytes)


def report_data(export: Export, runtime_identity: dict, artwork: dict | None = None) -> dict:
    """The adventure part of the conversion report (the schema-2 writer and the registry entry are the lead's): what was
    detected and chosen, the runtime it runs on, and the pack. Native share 0: ScummVM interprets the game."""
    return {
        'kind': 'emulated',
        'native_share': 0.0,
        'engine': {'name': 'ScummVM', **runtime_identity},
        'game': {**export.candidate.as_dict(), 'choice': export.choice, 'candidates': export.candidates},
        'pack': {'files': export.files, 'data_bytes': export.data_bytes, 'id': export.game_id,
                 'datas': f'datas/games/{export.datas_name}-{export.game_id}', 'compression': 'none'},
        'executable': export.exe.name,
        'artwork': artwork or {},
    }


# --- the machine's hooks (retrorecomp/systems/scummvm.py): folders, identity, conversion -------------------------------

_DETECTED: dict[str, list[Candidate]] = {}


def parse_detection_all(output: str) -> dict[str, list[Candidate]]:
    """{folder path as printed: candidates} of every folder a recursive `--detect` lists."""
    folders: dict[str, list[Candidate]] = {}
    for line in output.splitlines():
        match = _LINE.match(line.strip())
        if match:
            path = os.path.normpath(match.group(4).strip())
            folders.setdefault(path, [])
    for path in folders:
        folders[path] = parse_detection(output, Path(path))
    return folders


def _detect_runtime(started=None, emit=print) -> Path:
    from .scummvm_build import DETECT_FAMILY, build_runtime
    return build_runtime(DETECT_FAMILY, emit, started=started)


# Files that never make a folder an adventure game by themselves: pictures, documents, videos, playlists, saves and
# settings of front-ends and emulators. A folder is offered to ScummVM's detection only when it holds a file that is
# neither one of these nor a ROM or archive of a machine (registry.rom_candidate_extensions); no title is ever listed.
NOT_GAME_DATA = frozenset(('.png', '.jpg', '.jpeg', '.gif', '.bmp', '.webp', '.svg', '.ico', '.xml', '.txt', '.nfo', '.pdf',
                           '.htm', '.html', '.md', '.json', '.mp4', '.mkv', '.avi', '.webm', '.m3u', '.srm', '.sav',
                           '.state', '.cfg', '.ini', '.log', '.db', '.lnk', '.url', '.scummvm', '.diz'))


# Numbered emulator states and temporary or backup copies (.state1, .st0, .tmp, .bak) are not game data either.
_NOT_GAME_DATA_PATTERN = re.compile(r'^\.(?:state\d*|st\d|tmp|bak|auto)$')


def _may_hold_a_game(names: list[str], rom_extensions: frozenset) -> bool:
    for name in names:
        suffix = os.path.splitext(name)[1].casefold()
        if suffix not in rom_extensions and suffix not in NOT_GAME_DATA and not _NOT_GAME_DATA_PATTERN.match(suffix):
            return True
    return False


def find_game_folders(root: Path, started=None) -> list[Path]:
    """The game folders at or below `root`: ScummVM's own detection, run on each folder that may hold a game (a cheap
    look at its file names first), and never below a folder already recognised (its sub-folders are part of that game).
    A folder of console ROMs, archives, pictures and front-end files launches no detection at all. `started` is called when
    the detection runtime has to be built first (minutes, on a first use), so the window can say so."""
    from .systems.registry import rom_candidate_extensions
    rom_extensions = rom_candidate_extensions()
    found = []
    for folder, subfolders, names in os.walk(root):
        subfolders.sort()
        if not _may_hold_a_game(names, rom_extensions):
            continue
        if candidates_of(Path(folder), started):
            found.append(Path(folder))
            subfolders[:] = []
    return found


def candidates_of(folder: Path, started=None, emit=print) -> list[Candidate]:
    """ScummVM's candidates for exactly `folder` (from the discovery run when it saw the folder)."""
    key = os.path.normcase(os.path.normpath(str(folder)))
    if key not in _DETECTED:
        _DETECTED[key] = detect(Path(folder), _detect_runtime(started, emit))
    return _DETECTED[key]


# --- a game folder in a ZIP (the only archive the converter opens), or on a PC CD image (ISO, BIN and CUE) ------------
# The file stays the player's input. ScummVM reads folders, so it is unpacked into a temporary folder to ask what it holds,
# and again into the game's build folder to pack it; both are removed. Nothing is written beside it. A CD's audio tracks become
# WAV files (scummvm_disc) in the second unpacking only: detection reads the data files.

ARCHIVE_BYTES = 8 * 1024 ** 3       # unpacked
ARCHIVE_FILES = 20000
# Extensions only a cartridge uses: a ZIP holding one is that machine's, never an adventure. The extensions adventure data
# also carries (.bin, .rom, .dsk, .img, .md, .col, .st, .iso, .cue...) are deliberately not here.
CARTRIDGE_ONLY = frozenset(('.nes', '.fds', '.sfc', '.smc', '.gb', '.gbc', '.gba', '.sms', '.gg', '.gen', '.smd', '.n64', '.z64',
                            '.v64', '.pce', '.neo', '.a26', '.a78'))
_ARCHIVES: dict[tuple, list] = {}   # (path, size, mtime) -> [(folder prefix in the ZIP, candidates)]


def is_disc_image(path) -> bool:
    path = Path(path)
    return path.suffix.casefold() in scummvm_disc.EXTENSIONS and path.is_file()


def is_archive(path) -> bool:
    """A file that holds a game folder: a ZIP, or a CD image."""
    path = Path(path)
    return path.suffix.casefold() == '.zip' and path.is_file() or is_disc_image(path)


def _skipped(name: str) -> bool:
    return name.lower().endswith(SKIPPED_SUFFIXES) or name.startswith('__MACOSX/')


def _zip_members(path) -> list | None:
    try:
        with zipfile.ZipFile(path) as package:
            infos = package.infolist()
    except (OSError, zipfile.BadZipFile, ValueError, NotImplementedError):
        return None
    members = []
    for info in infos:
        name = info.filename.replace('\\', '/')
        if info.is_dir() or name.endswith('/') or _skipped(name):
            continue
        parts = name.split('/')
        if info.flag_bits & 1 or any(part in ('', '.', '..') or ':' in part for part in parts):
            return None
        members.append((name, info))
    return members


def archive_members(path) -> list | None:
    """[(relative path with '/', an entry with `file_size`)] of a ZIP or CD image that may hold a game folder, from its
    directory alone (nothing is unpacked); None when it cannot be one: unreadable, encrypted, unsafe names, too big, fewer
    than two files that are not notes or pictures, only ROMs, or holding a cartridge. (A single large file with a game's
    other file is a game: Beneath a Steel Sky is sky.dnr and sky.dsk.)"""
    from .systems.registry import rom_candidate_extensions
    disc = is_disc_image(path)
    if disc:
        try:
            members = [(item.name, item) for item in scummvm_disc.listing(path)[0] if not _skipped(item.name)]
        except scummvm_disc.DiscError:
            return None
    else:
        members = _zip_members(path)
    if members is None:
        return None
    total = sum(info.file_size for _, info in members)
    if not members or total > ARCHIVE_BYTES or len(members) > ARCHIVE_FILES:
        return None
    names = [name.rsplit('/', 1)[-1] for name, _ in members]
    data = [name for name in names if os.path.splitext(name)[1].casefold() not in NOT_GAME_DATA]
    if len(data) < 2 or not _may_hold_a_game(names, rom_candidate_extensions()):
        return None
    if any(os.path.splitext(name)[1].casefold() in CARTRIDGE_ONLY for name in names):
        return None
    if disc:        # the rest is about ZIP files that are romsets
        return members
    # Chip dumps (an arcade or computer romset) are sized in powers of two, game files are not: on 8 November 2026's library
    # no adventure folder had more than 8 % of such files, and 99 % of the arcade sets had 75 % or more.
    chips = sum(1 for _, info in members if info.file_size >= 32 and not info.file_size & (info.file_size - 1))
    if chips * 2 >= len(members) and (len(members) >= 4 or chips == len(members)):
        return None
    return members


def mostly_one_dump(path) -> bool:
    """Whether one file with a cartridge or disk extension is most of the ZIP: without the detection runtime, such a ZIP is
    left to the machines rather than refused for the missing tools."""
    from .systems import archived_rom_limits
    members = archive_members(path) or []
    limits = archived_rom_limits()
    dumps = [info.file_size for name, info in members if os.path.splitext(name)[1].casefold() in limits]
    return len(dumps) == 1 and dumps[0] * 2 > sum(info.file_size for _, info in members)


def _unpack(path, members: list, target: Path, prefix: str = '') -> None:
    """The members below `prefix`, written under `target` (their names were checked by archive_members)."""
    wanted = [(name[len(prefix):], info) for name, info in members if name.startswith(prefix)]
    target.mkdir(parents=True, exist_ok=True)
    if sum(info.file_size for _, info in wanted) > shutil.disk_usage(target).free:
        raise ScummvmExportError(f'Not enough free disk space to unpack {Path(path).name}')
    if is_disc_image(path):
        try:
            scummvm_disc.extract(path, wanted, target)
        except (OSError, ValueError) as exc:
            raise ScummvmExportError(f'{Path(path).name} could not be read: {exc}') from exc
        return
    try:
        with zipfile.ZipFile(path) as package:
            for relative, info in wanted:
                out = target / relative
                out.parent.mkdir(parents=True, exist_ok=True)
                left = info.file_size
                with package.open(info) as source, open(out, 'wb') as written:
                    while True:
                        block = source.read(1 << 20)
                        if not block:
                            break
                        left -= len(block)
                        if left < 0:
                            raise ScummvmExportError(f'{Path(path).name} is damaged: {relative} is longer than it says')
                        written.write(block)
    except NotImplementedError as exc:
        raise ScummvmExportError(f'{Path(path).name} uses a compression the converter cannot read: unpack it and add the '
                                 'folder') from exc
    except (OSError, zipfile.BadZipFile, zlib.error, RuntimeError) as exc:
        if isinstance(exc, ScummvmExportError):
            raise
        raise ScummvmExportError(f'{Path(path).name} could not be unpacked: {exc}') from exc


def archive_games(path, started=None) -> list:
    """[(folder prefix inside the ZIP, '' for its root, candidates)] of the games ScummVM recognises in a ZIP."""
    path = Path(path).resolve()
    members = archive_members(path)
    if members is None:
        return []
    info = path.stat()
    key = (os.path.normcase(str(path)), info.st_size, info.st_mtime_ns)
    if key not in _ARCHIVES:
        from .paths import ROOT
        _detect_runtime(started)                   # a missing tool is said before anything is unpacked
        scratch = ROOT / '.build' / 'scummvm-input'
        scratch.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch, ignore_cleanup_errors=True) as unpacked:
            unpacked = Path(unpacked).resolve()
            _unpack(path, members, unpacked)
            found = []
            for folder in find_game_folders(unpacked):
                relative = folder.relative_to(unpacked).as_posix()
                # ScummVM's interactive-fiction engine names a story by its extension alone, so it claims any archive
                # holding, say, a .z5 or .d5 file: never taken from a ZIP (a story's folder can still be added).
                candidates = [c for c in candidates_of(folder) if c.engine != 'glk']
                if candidates:
                    found.append(('' if relative == '.' else relative + '/', candidates))
        _ARCHIVES[key] = found
    return _ARCHIVES[key]


def _one_game(path) -> tuple:
    found = archive_games(path)
    if not found:
        raise ScummvmExportError(f'ScummVM recognises no game in {Path(path).name}')
    if len(found) > 1:
        names = ', '.join(candidates[0].title for _, candidates in found)
        raise ScummvmExportError(f'{Path(path).name} holds {len(found)} games ({names}): unpack it and add the folder')
    return found[0]


def disc_refusal(path) -> str:
    """Why a CD image that no machine claims is not an adventure either."""
    name = Path(path).name
    try:
        scummvm_disc.listing(path)
    except scummvm_disc.DiscError as exc:
        return f'{name} cannot be read as a CD image ({str(exc).removeprefix(name + ": ")}).'
    return (f'{name} is not a disc of a supported machine: no PlayStation or PC Engine CD, and ScummVM recognises no '
            'adventure game on it. A game on several CDs is added as one folder holding the files of all of them.')


def cd_audio(path, prefix: str) -> list:
    """The audio tracks of a CD image to write into its game folder (`prefix`): none for a ZIP, none the folder holds."""
    if not is_disc_image(path):
        return []
    names = [name[len(prefix):] for name, _ in archive_members(path) or [] if name.startswith(prefix)]
    try:
        return scummvm_disc.missing_audio(scummvm_disc.listing(path)[1], names)
    except scummvm_disc.DiscError as exc:
        raise ScummvmExportError(str(exc)) from exc


def unpack_game(path, target: Path) -> Path:
    """The game folder of a ZIP or CD image, unpacked into `target` (emptied first)."""
    prefix, _candidates = _one_game(path)
    shutil.rmtree(target, ignore_errors=True)
    _unpack(path, archive_members(path) or [], target, prefix)
    audio = cd_audio(path, prefix)
    if audio:
        if sum(track.file_size for track in audio) > shutil.disk_usage(target).free:
            raise ScummvmExportError(f'Not enough free disk space for the CD music of {Path(path).name}')
        try:
            scummvm_disc.write_audio(path, audio, target)
        except (OSError, ValueError) as exc:
            raise ScummvmExportError(f'The CD music of {Path(path).name} could not be read: {exc}') from exc
    return target


def cartridges_inside(folder: Path) -> list[str]:
    """The files of a game folder that only a cartridge would be: they are taken as the game's data, and the window says so."""
    return sorted(path.name for path in Path(folder).rglob('*')
                  if path.suffix.casefold() in CARTRIDGE_ONLY and path.is_file())


def looks_like_game_data(folder: Path) -> bool:
    """Whether ScummVM's detection had something to look at below `folder` (not only ROMs, pictures and notes)."""
    from .systems.registry import rom_candidate_extensions
    extensions = rom_candidate_extensions()
    return any(_may_hold_a_game(names, extensions) for _folder, _subfolders, names in os.walk(folder))


@dataclass
class FolderGame:
    """What the batch reads of one game folder (`SystemProfile.read_rom`)."""
    path: Path
    title: str
    sha256: str
    size: int
    candidates: list

    def metadata(self) -> dict:
        return {'path': str(self.path), 'title': self.title, 'sha256': self.sha256, 'size': self.size,
                'identity': 'SHA-256 of the sorted "path<TAB>size" lines of the game files (names and sizes only)',
                'candidates': [c.as_dict() for c in self.candidates]}


def read_folder(folder: Path, emit=print) -> FolderGame:
    """A game folder, or the ZIP or CD image that holds one: the same identity (names and sizes of the game's files)."""
    if is_archive(folder):
        prefix, candidates = _one_game(folder)
        lines = sorted([f'{name[len(prefix):]}\t{info.file_size}' for name, info in archive_members(folder) or []
                        if name.startswith(prefix)] + [f'{t.name}\t{t.file_size}' for t in cd_audio(folder, prefix)])
    else:
        candidates = candidates_of(folder, emit=emit)
        if not candidates:
            raise ScummvmExportError(f'ScummVM recognises no game in {folder}')
        lines = sorted(f'{rel}\t{path.stat().st_size}' for rel, path in game_files(Path(folder)))
    digest = hashlib.sha256('\n'.join(lines).encode('utf-8')).hexdigest()
    size = sum(int(line.rsplit('\t', 1)[1]) for line in lines)
    return FolderGame(Path(folder), exe_title(candidates[0].title), digest, size, candidates)


def convert(path: Path, *, title=None, output=None, cover=None, use_cover=True, online_cover=True, emit=print,
            scummvm_choice=None, **unused) -> Path:
    """Build the adventure executable of one game folder and write its report beside it (`output`).
    Returns the built executable; the batch publishes it (as built: a packed game is never compressed)."""
    from datetime import datetime, timezone
    from . import __version__
    from .packing import file_identity, refuse_compression
    from .report_schema import write_report
    from .scummvm_build import build_runtime, runtime_identity
    folder = Path(path)
    game = read_folder(folder, emit)     # a detection to fetch and build first says so in the log of this game
    candidates = game.candidates
    choice = int(scummvm_choice) if scummvm_choice not in (None, '', 0, '0') else None
    if len(candidates) > 1 and choice is None:
        listing = '; '.join(f'{n}: {c.description}' for n, c in enumerate(candidates, 1))
        raise ScummvmExportError(f'{len(candidates)} editions match this folder ({listing}). Choose one in the '
                                 'Adventure (ScummVM) options (candidate number), then convert again.')
    if output is None:
        from .paths import games_directory
        output = games_directory(system_id='scummvm') / 'datas/reports' / game.sha256[:12]
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    # The build folder of the game, as for the other machines (.build/<machine>/<identity>): the batch removes it once the
    # executable is published (build_cleanup), so no second copy of the game stays beside the report.
    from .paths import ROOT
    work = ROOT / '.build' / 'scummvm' / game.sha256[:12]
    work.mkdir(parents=True, exist_ok=True)
    if is_archive(folder):
        emit(f'ScummVM: unpacking {folder.name}')
        folder = unpack_game(folder, work / 'game')     # inside the build folder, removed with it once published
    artwork, icon = {}, None
    picked = candidates[(choice or 1) - 1]
    if use_cover:
        try:
            artwork, icon = prepare_cover(picked, folder, work / 'cover', online=online_cover,
                                          explicit=Path(cover) if cover else None, emit=emit)
        except Exception as exc:     # a missing cover never stops a conversion
            artwork = {'embedded': False, 'source': 'missing', 'error': str(exc)}
    emit(f'ScummVM: {picked.description} ({picked.engine}), runtime {picked.engine} family.')
    export = export_game(folder, work, _detect_runtime(emit=emit), lambda family: build_runtime(family, emit),
                         choice=choice, icon=icon)
    identity = file_identity(export.exe)
    refuse_compression(identity['sha256'], 'An adventure executable carries its game after the program: it is published '
                                           'as built, uncompressed (UPX would move the data the program reads).')
    report = {'tool': 'Retro-Recomp', 'version': __version__, 'created_utc': datetime.now(timezone.utc).isoformat(),
              'system': {'id': 'scummvm', 'name': 'Adventure (ScummVM)'}, 'rom': game.metadata(), 'converted': True,
              'final_checks': [],
              'scummvm': report_data(export, runtime_identity(export.family), artwork),
              'recovery': recovery_record(folder),
              'engine': {'name': 'ScummVM', **runtime_identity(export.family), 'gameid': picked.gameid,
                         'engine': picked.engine, 'language': picked.language, 'platform': picked.platform,
                         'description': picked.description, 'choice': export.choice,
                         'candidates': len(candidates)},
              'native_coverage': 'emulated: the game runs in ScummVM (0 % native code)',
              'physical_latency_measured': False, 'latency_ms': None,
              'hardware_accuracy_validated': False, 'full_game_validated': False,
              'game_states': {'supported': False, 'note': "ScummVM's own saves (its menu, Ctrl+F5) in datas/games"},
              'artwork': artwork, 'executable': export.exe.name, 'build_executable': str(export.exe),
              'build_directory': str(work)}
    write_report(output / 'conversion-report.json', report)
    emit(f'ScummVM: {export.exe.name} ready (emulated, 0 % native; {export.files} files, '
         f'{export.data_bytes // 1048576} MB of game data inside).')
    return export.exe
