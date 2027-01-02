"""Portable application paths: always relative to the application, never cwd."""
from pathlib import Path
import json
import os
import sys
import tempfile
import threading

from . import data_places

LAUNCHER_VARIABLE = 'RETRO_RECOMP_LAUNCHER'


def program() -> Path:
    """The file the player starts. A packaged converter on Linux is unpacked from the window's one file
    (tools/runtime_payload.py, gui/src/runtime.rs), which names itself in RETRO_RECOMP_LAUNCHER: that file, not the unpacked
    copy, is the installation (its folder holds datas and Games; an update replaces it). Otherwise this executable."""
    if getattr(sys, 'frozen', False):
        named = os.environ.get(LAUNCHER_VARIABLE)
        if named and Path(named).is_file():
            return Path(named)
    return Path(sys.executable)


def workspace_directory() -> Path:
    """Reuse the local project's compiler cache when its app is in Export."""
    if not getattr(sys, 'frozen', False):
        return Path(__file__).resolve().parents[1]
    application = program().resolve().parent
    project = application.parent
    if (application.name.casefold() == 'export' and
            (project / 'RetroRecomp.py').is_file() and
            (project / 'retrorecomp/core.py').is_file()):
        return project
    return application


ROOT = workspace_directory()
ASSETS = Path(getattr(sys, "_MEIPASS", ROOT))
APP_NAME = "Retro-Recomp"


def export_directory() -> Path:
    """Sources export under Export; the packaged app uses its own folder."""
    return program().resolve().parent if getattr(sys, 'frozen', False) else ROOT / 'Export'


def games_directory(saved: str | None = None, *, system_id: str = "sms") -> Path:
    """Resolve portable preferences against the converter, never the launch cwd."""
    from .systems import get_profile
    system = get_profile(system_id)
    if saved:
        path = Path(saved).expanduser()
        return path.resolve() if path.is_absolute() else (export_directory() / path).resolve()
    return export_directory() / 'Games' / system.export_folder


def games_root(saved: str | None = None) -> Path:
    """Root containing one export directory per console, beside the converter."""
    if saved:
        path = Path(saved).expanduser()
        return path.resolve() if path.is_absolute() else (export_directory() / path).resolve()
    return export_directory() / 'Games'


def preferred_games_root(preferences: dict) -> tuple[Path, bool]:
    """Upgrade the old default SMS path without losing an explicit custom path."""
    saved = preferences.get('output')
    chosen = games_root(saved)
    old_default = games_directory()
    if chosen == old_default:
        chosen = games_root()
    custom = preferences.get('custom_output')
    if custom is None:
        custom = bool(saved) and chosen != games_root()
    return (chosen if custom else games_root()), bool(custom)


DATA_DIRECTORY_VARIABLE = 'RETRO_RECOMP_DATA_DIR'
_TEST_FLAG = 'RETRO_RECOMP_TESTING'
_TEST_SCRATCH: list[Path] = []
_OWNER_TESTS = ROOT / 'tests'
_OWNER_DATAS = ROOT / 'Export' / 'datas'      # where this checkout's own data is, whatever a test patches later


def real_data_directory() -> Path:
    """The player's own datas folder, whatever redirect is active (the one a test must never write)."""
    return export_directory() / "datas"


def _launched_as_module(launch: list) -> str:
    """The module named by a `-m` of the command line, also in a bundle of short flags (`-Bm unittest`, `-Im pytest`), else ''."""
    position = 1
    while position < len(launch) - 1:
        argument = launch[position]
        if argument == '-c' or not argument.startswith('-') or argument == '-':
            break                              # the script or the command: what follows are its own arguments
        if argument.startswith('-') and not argument.startswith('--') and argument.endswith('m'):
            return launch[position + 1].split('.')[0]
        # an option whose value is the next argument (-X utf8, -W error), as a whole or at the end of a bundle (-BX utf8)
        position += 2 if argument in ('-X', '-W') or (not argument.startswith('--') and argument[-1] in 'XW') else 1
    return ''


def _tests_are_loaded() -> bool:
    """True when a module of this checkout's tests/ folder is imported: a test module, a helper of tests/ or a test script.

    Whatever started the run (a runner script, `python -c`, a debugger, a combined flag the command line check misses), the
    code under test then never reaches the owner's folder. The application itself never imports tests/."""
    folder = _OWNER_TESTS
    for name, module in list(sys.modules.items()):
        if name == 'tests' or name.startswith(('tests.', 'test_')):
            file = getattr(module, '__file__', None)
            if file and Path(file).resolve().parent == folder:
                return True
    return False


def running_tests() -> bool:
    """True for a unittest or pytest run, for the self-tests that say so (RETRO_RECOMP_TESTING=1), for a script of tests/ and the
    self-tests of tools/, and whenever a module of tests/ is loaded (any runner).

    Never for a packaged application. The check reads how the process was started, so importing unittest
    (the converter's own tools do) is not enough to count as a test run."""
    if getattr(sys, 'frozen', False):
        return False
    if os.environ.get(_TEST_FLAG) == '1':
        return True
    launch = getattr(sys, 'orig_argv', sys.argv)
    if _launched_as_module(launch) in ('unittest', 'pytest'):
        return True
    script = getattr(sys.modules.get('__main__'), '__file__', None)
    if script:
        script = Path(script).resolve()
        if script.parent == _OWNER_TESTS or (script.parent == ROOT / 'tools' and script.name.endswith('_selftest.py')):
            return True
    return _tests_are_loaded()


def _test_scratch_directory() -> Path:
    """One scratch datas folder per test process, removed at exit; children inherit it through the environment."""
    if not _TEST_SCRATCH:
        import atexit
        import shutil
        folder = Path(tempfile.mkdtemp(prefix='retro-recomp-test-datas-')) / 'datas'
        folder.mkdir()
        atexit.register(shutil.rmtree, folder.parent, True)
        _TEST_SCRATCH.append(folder)
        os.environ[DATA_DIRECTORY_VARIABLE] = str(folder)
    return _TEST_SCRATCH[0]


def data_directory(root: Path | None = None) -> Path:
    """The datas folder: `root`/datas when a root is given, else RETRO_RECOMP_DATA_DIR (a scratch folder for a
    tool or a test), else - in a test run - a scratch folder of its own, else Export/datas.

    A test run therefore never reaches the player's real folder through this resolver: the preferences, the
    account and shop caches, the cover caches and the library all land in the scratch one."""
    if root:
        return root / "datas"
    chosen = os.environ.get(DATA_DIRECTORY_VARIABLE)
    # The scratch folder this very process made is exported for its children only: here the question is asked
    # again each time, so a test that plays a packaged application (sys.frozen) still gets that application's folder.
    if chosen and not (_TEST_SCRATCH and Path(chosen) == _TEST_SCRATCH[0]):
        return Path(chosen)
    real = real_data_directory()
    # Only the owner's own folder needs the guard: a test that moved the application elsewhere (a patched ROOT, a
    # played packaged application) reads and writes the folder it set up.
    if real == _OWNER_DATAS and running_tests():
        return _test_scratch_directory()
    return real


def artwork_directory() -> Path:
    """The pictures written for front-ends, Artwork/<machine folder>/<kind> (kinds named as ES-DE names them; gamelist_xml.py):
    beside the default Games, whatever games folder the player chose (1.21). A data folder moved elsewhere (a test, a tool, RETRO_RECOMP_DATA_DIR) takes them inside it, so that a trial run
    never writes in the installation."""
    data = data_directory()
    return export_directory() / 'Artwork' if data == real_data_directory() else data / 'Artwork'


def selected_bios_path(value: str | Path | None) -> Path | None:
    """Portable BIOS preference; merely resolving it never writes a file."""
    if not isinstance(value,(str,Path)) or not str(value).strip():
        return None
    path = Path(value).expanduser()
    return path.resolve() if path.is_absolute() else (export_directory() / path).resolve()


def console_options(*kinds: str) -> tuple:
    """The (profile, OptionKey) pairs of the options of these kinds, read from the registered profiles.

    Registration order; an option two machines share (the Mega Drive / Super Nintendo advanced scan) is
    listed once, with the first machine that declares it. The command line, the window, the preferences and
    the batch keywords all read the machines' options from here, so a new machine's firmware paths and
    switches need no list of consoles anywhere else (docs/NEW_MACHINE.md). A machine of several cores adds its « Core » choice
    (machine_cores.option_keys), built from its declared cores and never written in its profile."""
    from .machine_cores import option_keys
    from .systems import ALL_PROFILES
    seen, found = set(), []
    for profile in ALL_PROFILES:
        for key in option_keys(profile):
            if key.kind in kinds and key.name not in seen:
                seen.add(key.name)
                found.append((profile, key))
    return tuple(found)


def path_option_names() -> tuple[str, ...]:
    """The preferences that name a file the player supplies (a console's firmware), saved relative to the export folder."""
    return tuple(key.name for _, key in console_options('path'))


def boxart_cache_directory(system_id: str) -> Path:
    """Keep downloaded covers beside the converter, separate for each console."""
    from .systems import get_profile
    return data_directory() / 'BoxArt' / get_profile(system_id).id


def preferences_file() -> Path:
    """Retro-Recomp.json, where it is read and written (data_places.py)."""
    return data_places.file("Retro-Recomp.json", data_directory())


class PreferencesUnreadable(OSError):
    """Retro-Recomp.json is there but cannot be read now (locked by an antivirus, half written, not JSON, not an object): nothing
    may be written over it, or the player's settings would be lost (Arthur, 16 December 2026). `path` names the file."""

    def __init__(self, path: Path, reason):
        super().__init__(f"{path}: {reason}")
        self.path = path


def read_preferences() -> dict:
    """The preferences as a writer must start from: {} when there is no file yet, PreferencesUnreadable when the file is there
    but cannot be read. Readers use load_preferences, which gives {} (the defaults) then."""
    path = preferences_file()
    try:
        try:
            text = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            moved = preferences_file()
            if moved == path:
                return {}
            path = moved                    # another start tidied the folder between the two (data_places.settle)
            text = path.read_text(encoding="utf-8")
    except (OSError, ValueError) as error:          # locked, a folder, not UTF-8
        raise PreferencesUnreadable(path, error) from error
    try:
        value = json.loads(text)
    except ValueError as error:
        raise PreferencesUnreadable(path, error) from error
    if not isinstance(value, dict):
        raise PreferencesUnreadable(path, "not an object")
    return value


def load_preferences() -> dict:
    try:
        return read_preferences()
    except (OSError, ValueError):
        return {}


# One writer at a time in this process (not between two processes: a second converter of this installation is refused, the
# single instance): the bridge's background workers (the update check, the ROM lookup, the ROM folders, the account) write the
# preferences while the Options save reads, changes and writes them (coherence pass of 1.15.2). Only the file's read and write
# happen under it; the paths are made relative (normalised_preferences, which may touch the disk) before it is taken.
_PREFERENCES_LOCK = threading.RLock()


def update_preferences(change) -> dict:
    """Read, change and write the preferences under one lock, so that a change is made to the latest file and no other write of
    this process lands between its read and its write. `change(latest)` gets the file as it is (its paths as the file keeps them)
    and gives the whole preferences to write in the same form, or None to write nothing: preferences_set and preferences_change
    make such changes, their paths normalised beforehand. PreferencesUnreadable (the file kept as it is) or an OSError of the
    write as save_preferences. Gives what the file holds."""
    with _PREFERENCES_LOCK:
        latest = read_preferences()
        value = change(dict(latest))
        if value is None:
            return latest
        _write_preferences(value)
        return value


def preferences_set(values: dict):
    """A change for update_preferences that sets `values` (their paths normalised now, outside the lock)."""
    normalised = normalised_preferences(values)
    return lambda latest: {**latest, **normalised}


def preferences_change(before: dict, after: dict):
    """The change that took `before` to `after`, as a change for update_preferences: applied to the latest preferences, it keeps
    what another writer changed meanwhile wherever it did not write. Both are compared as the file keeps them (normalised), so a
    path given absolute but unchanged is no change; a dict value (the ROM folders, the feedback folders, the scan levels, the
    games at once per machine) is changed entry by entry, so a folder another writer added for another machine stays."""
    before, after = normalised_preferences(before), normalised_preferences(after)
    missing = object()
    changed, entries = {}, {}
    for key, value in after.items():
        old = before.get(key, missing)
        if isinstance(value, dict) and (old is missing or isinstance(old, dict)):
            old = {} if old is missing else old         # a dict the file did not have yet: its entries are all new
            put = {entry: item for entry, item in value.items() if old.get(entry, missing) != item}
            gone = [entry for entry in old if entry not in value]
            if put or gone:
                entries[key] = (put, gone)
        elif old != value:
            changed[key] = value
    removed = [key for key in before if key not in after]

    def apply(latest: dict) -> dict:
        merged = {**latest, **changed}
        for key, (put, gone) in entries.items():
            inside = dict(latest[key]) if isinstance(latest.get(key), dict) else {}
            inside.update(put)
            for entry in gone:
                inside.pop(entry, None)
            merged[key] = inside
        for key in removed:
            merged.pop(key, None)
        return merged
    return apply


def save_preferences(value: dict) -> None:
    """Write the preferences, in place of the file. Refused (PreferencesUnreadable, the file kept byte for byte) when the file is
    there but cannot be read: every writer goes through here, and a writer that merged its values into load_preferences' {}
    would otherwise write over every other setting. A writer that merges into the file uses update_preferences."""
    value = normalised_preferences(value)
    with _PREFERENCES_LOCK:
        _write_preferences(value)


def normalised_preferences(value: dict) -> dict:
    """The preferences as the file keeps them: the games folder, the ROM root, the firmware, feedback and ROM folders relative
    to the export folder when they are inside it. It may touch the disk (a ROM folder is resolved): never under the lock."""
    value = dict(value)
    if value.get('output'):
        output = games_root(value['output'])
        try:
            value['output'] = str(output.relative_to(export_directory()))
        except ValueError:
            value['output'] = str(output)
    if value.get('rom_root'):
        root = Path(value['rom_root']).expanduser()
        try:
            value['rom_root'] = str(root.relative_to(export_directory()))
        except ValueError:
            value['rom_root'] = str(root)
    for field in path_option_names():
        if value.get(field):
            bios = selected_bios_path(value[field])
            try:
                value[field] = str(bios.relative_to(export_directory()))
            except ValueError:
                value[field] = str(bios)
    if 'feedback_paths' in value:
        folders = {}
        for system, path in feedback_search_paths(value).items():
            try:
                folders[system] = str(path.relative_to(export_directory()))
            except ValueError:
                folders[system] = str(path)
        value['feedback_paths'] = folders
    if 'rom_paths' in value:
        from .rom_sources import rom_folders
        folders={}
        for system,path in rom_folders(value).items():
            try:folders[system]=str(path.resolve().relative_to(export_directory()))
            except ValueError:folders[system]=str(path.resolve())
        value['rom_paths']=folders
    return value


def _write_preferences(value: dict) -> None:
    """The file written as `value` holds it (already normalised), refused over a file that cannot be read. Under the lock."""
    read_preferences()
    path = preferences_file()
    directory = path.parent
    directory.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix="Retro-Recomp.", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(value, file, ensure_ascii=False, indent=2)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def feedback_search_paths(preferences: dict) -> dict[str, Path]:
    """Optional read-only gameplay-feedback search root for each console."""
    # Every known console, experimental ones included: a folder saved for
    # the X68000 must survive preference saves even before it graduates.
    from .systems import ALL_PROFILES, PROFILES
    saved = preferences.get('feedback_paths', {})
    if not isinstance(saved, dict):
        return {}
    result = {}
    for profile in (*PROFILES, *(p for p in ALL_PROFILES if p.developer_only)):
        raw = saved.get(profile.id)
        if not isinstance(raw, str) or not raw.strip():
            continue
        try:
            path = Path(raw.strip()).expanduser()
            result[profile.id] = path.resolve() if path.is_absolute() else (export_directory()/path).resolve()
        except (OSError, ValueError):
            continue
    return result


def save_game_language(output: Path, language: str) -> None:
    """Update only the language entry in the shared Windows INI."""
    from .languages import GAME_LANGUAGES, LANGUAGES
    if language not in LANGUAGES:
        raise ValueError('Unknown language')
    if language not in GAME_LANGUAGES:
        language = 'en'  # the converter keeps it; games fall back to English
    directory = data_directory(output.resolve())
    directory.mkdir(parents=True, exist_ok=True)
    write_ini_entries(directory / 'Retro-Recomp.ini', {'Interface': {'language': language}})


# « Pad light » (docs/HOST_KIT.md D61): the light of a DualShock 4 or a DualSense, in the order of the kit's RR_PAD_LIGHT_*
# (native/hostkit/shell/rrhk_light.inc). The converter's choice lights the pads of its front-end and is copied into the games'
# shared settings file ([Manettes] pad_light), the key F2 › Options writes too.
PAD_LIGHTS = ('orange', 'off', 'leave')


def pad_light_choice(preferences: dict | None = None) -> str:
    value = (load_preferences() if preferences is None else preferences).get('pad_light')
    return value if value in PAD_LIGHTS else 'orange'


def _ini_has(path: Path, section: str, key: str) -> bool:
    try:
        data = path.read_bytes()
    except OSError:
        return False
    text = data.decode('utf-16') if data[:2] in (b'\xff\xfe', b'\xfe\xff') else data.decode('utf-8-sig', 'replace')
    current = None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith('[') and line.endswith(']'):
            current = line[1:-1].strip().lower()
        elif current == section.lower() and '=' in line and line.split('=', 1)[0].strip().lower() == key.lower():
            return True
    return False


def save_game_pad_light(output: Path, choice: str | None = None, *, keep: bool = False) -> None:
    """The converter's « Pad light » in the shared settings file of the games in `output`. keep: only where that file has no
    choice yet (after a conversion: one made in a game's F2 stays)."""
    choice = choice if choice in PAD_LIGHTS else pad_light_choice()
    target = data_directory(output.resolve()) / 'Retro-Recomp.ini'
    if keep and _ini_has(target, 'Manettes', 'pad_light'):
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    write_ini_entries(target, {'Manettes': {'pad_light': choice}})


def _with_ini_entry(text: str, section: str, key: str, value: str) -> str:
    """`text` with this entry set and every other line as it was, as the games' own rr_ini_set does."""
    newline = '\r\n' if '\r\n' in text else '\n'
    lines, entry = text.splitlines(keepends=True), f'{key}={value}{newline}'
    if lines and not lines[-1].endswith('\n'):
        lines[-1] += newline
    active, end = False, None
    for index, line in enumerate(map(str.strip, lines)):
        if line.startswith('['):
            active = line[1:].split(']')[0].strip().lower() == section.lower()
        elif active and '=' in line and line.split('=', 1)[0].strip().lower() == key.lower():
            lines[index] = entry
            return ''.join(lines)
        if active and line:
            end = index + 1
    if end is None:
        lines += [newline] * bool(lines) + [f'[{section}]{newline}']
        end = len(lines)
    lines.insert(end, entry)
    return ''.join(lines)


def write_ini_entries(destination: Path, sections: dict[str, dict[str, str]]) -> None:
    """Set these entries of a console's settings file and nothing else, the way a game writes it (Windows' own functions there;
    elsewhere under the lock the games take, a whole new file moved over the old one)."""
    if os.name != 'nt':
        import fcntl
        from .game_profiles import _decode
        with destination.with_suffix('.ini.lock').open('a+b') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            text, encoding = _decode(destination.read_bytes()) if destination.is_file() else ('', 'utf-8')
            for section, entries in sections.items():
                for key, value in entries.items():
                    text = _with_ini_entry(text, section, key, value)
            data = text.encode(encoding, 'strict' if encoding == 'utf-16' else 'surrogateescape')
            fd, temporary = tempfile.mkstemp(prefix='Retro-Recomp.', suffix='.tmp', dir=destination.parent)
            try:
                with os.fdopen(fd, 'wb') as stream:
                    stream.write(data)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temporary, destination)
            finally:
                if os.path.exists(temporary):
                    os.unlink(temporary)
        return
    import ctypes
    write = ctypes.WinDLL('kernel32', use_last_error=True).WritePrivateProfileStringW
    write.argtypes = [ctypes.c_wchar_p] * 4
    write.restype = ctypes.c_int
    for section, entries in sections.items():
        for key, value in entries.items():
            if not write(section, key, value, str(destination)):
                raise ctypes.WinError(ctypes.get_last_error())


# A test process exports its scratch folder at once, not at its first question: a child it starts before any
# data_directory() call (the command line, the bridge, a tool) then inherits it and is never taken for the player's own.
if not os.environ.get(DATA_DIRECTORY_VARIABLE) and running_tests():
    _test_scratch_directory()
