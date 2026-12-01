"""The generic functions that read the registered machine profiles: identification of a file, ZIP reading, lookups by id and the
filtering of console-specific options. Moved from `systems/__init__.py`, which now declares data only (see `hooks.py`); the
names are still read from `retrorecomp.systems`. Hashed as code, a game input of every machine.
"""
from __future__ import annotations

import importlib
from pathlib import Path
from zipfile import ZipFile, BadZipFile

# The cartridge names a ZIP may hold and the most bytes each may have. Every machine declares its own on its profile
# (`SystemProfile.archived_rom_limits`); the headerless names below belong to no machine. `MAX_ARCHIVED_ROM_BYTES` (read
# on access) is the union, so a new machine adds its limits on its own profile and moves no other machine's stamp.
GENERIC_ARCHIVED_ROM_BYTES = {'.bin': 8 * 1024 * 1024,
                              '.rom': 8 * 1024 * 1024,
                              # Sega Card dumps, and the same name for SC-3000 programs: the header or the player says which.
                              '.sc': 4 * 1024 * 1024 + 512}


def archived_rom_limits() -> dict[str, int]:
    """Extension -> most bytes of a cartridge read from a ZIP: every registered profile's, then the generic names."""
    limits: dict[str, int] = {}
    for profile in _registry().all_profiles():
        for extension, size in profile.archived_rom_limits:
            if extension in limits and limits[extension] != size:
                raise ValueError(f'{extension} has two archive limits')
            limits[extension] = size
    return {**limits, **GENERIC_ARCHIVED_ROM_BYTES}


class UnsupportedConsoleError(ValueError):
    """The source may be a ROM, but no safe console choice was established."""


class ConsoleMismatchError(UnsupportedConsoleError):
    def __init__(self, message: str, detected_system: str):
        super().__init__(message)
        self.detected_system = detected_system


def discover_roms(folder: Path) -> list[Path]:
    """Scan without writing beside source ROMs, including foreign systems."""
    candidates = _registry().ROM_CANDIDATE_EXTENSIONS
    return sorted((path for path in folder.rglob('*')
                   if path.is_file() and path.suffix.casefold() in candidates
                   and (path.suffix.casefold() != '.md' or path.stat().st_size >= 0x8000)),
                  key=lambda path: str(path).casefold())


def archive_rom(path: Path) -> tuple[str, bytes]:
    """Read one cartridge from a ZIP without extracting beside the source."""
    limits = archived_rom_limits()
    try:
        with ZipFile(path) as archive:
            candidates = [entry for entry in archive.infolist()
                          if not entry.is_dir() and Path(entry.filename).suffix.casefold() in limits]
            if not candidates:
                raise UnsupportedConsoleError(
                    'Unknown console in ZIP: no supported cartridge extension found.')
            if len(candidates) != 1:
                raise ValueError('ZIP must contain exactly one supported cartridge.')
            entry = candidates[0]
            suffix = Path(entry.filename).suffix.casefold()
            maximum = limits[suffix]
            if entry.file_size > maximum:
                raise ValueError('Archived ROM exceeds the cartridge size limit.')
            with archive.open(entry) as source:
                data = source.read(maximum + 1)
            if len(data) > maximum:
                raise ValueError('Archived ROM exceeds the cartridge size limit.')
            return suffix, data
    except (BadZipFile, OSError, RuntimeError) as exc:
        raise ValueError(f'Cannot read cartridge ZIP: {exc}') from exc


def _registry():
    # importlib, not ``from . import registry``: that form asks this module for the attribute first.
    return importlib.import_module('.registry', __package__)


def convertible_profiles() -> tuple[SystemProfile, ...]:
    """The profiles this installation can convert: a developer-only machine (X68000) only with its files."""
    return _registry().convertible_profiles()


def available_profiles():
    return convertible_profiles()


def find_profile(system_id: str) -> SystemProfile | None:
    """The profile of one console id, or None for an id nobody registered."""
    return next((profile for profile in _registry().all_profiles() if profile.id == system_id), None)


def system_ids() -> tuple[str, ...]:
    """The ids of every console, in registration order."""
    return tuple(profile.id for profile in _registry().all_profiles())


def get_profile(system_id: str) -> SystemProfile:
    # Metadata, cache and saved-feedback paths remain readable for an existing
    # X68000 export even when this installation cannot compile that prototype.
    # Conversion availability is checked by profile_for_path and convert.
    for profile in _registry().all_profiles():
        if profile.id == system_id:
            return profile
    raise ValueError(f"Unsupported console profile: {system_id}")


def console_option_keys() -> frozenset:
    """Every console-specific option name, whichever console accepts it."""
    return frozenset(name for profile in _registry().all_profiles() for name in profile.option_key_names)


def unsigned_option_keys() -> frozenset:
    """Options that never enter a request signature (they only size the work)."""
    return frozenset(key.name for profile in _registry().all_profiles() for key in profile.option_keys
                     if not key.signature)


def drop_foreign_options(system_id: str, settings: dict) -> None:
    """Remove, in place, the console-specific options another console owns."""
    own = get_profile(system_id).option_key_names
    for name in console_option_keys() - own:
        settings.pop(name, None)


def profile_for_path(path: Path, selected_system: str | None = None) -> SystemProfile:
    """Recognise a file: each registered profile's hooks in their declared order (the file itself, before a ZIP
    is opened), then the extension, then the bytes of a headerless ``.bin`` or ``.rom``. An explicit choice
    settles only a headerless dump."""
    registry = _registry()
    suffix = path.suffix.casefold()
    data = None
    for profile in registry.path_stage():
        found = profile.identify_path(path, suffix, selected_system)
        if found is not None:
            return found
    if suffix == '.zip':
        suffix, data = archive_rom(path)
    matches = [profile for profile in registry.listed_profiles() if suffix in profile.extensions]
    if len(matches) == 1:
        profile = matches[0].refine_match(path, data)
        if selected_system and selected_system != profile.id:
            raise ConsoleMismatchError(
                f'Detected {profile.name}; selected {get_profile(selected_system).name}. '
                'Choose Automatic or the matching console.', profile.id)
        return profile
    if suffix not in ('.bin', '.rom', '.sc'):
        raise UnsupportedConsoleError(f'Unknown console for {path.name} ({suffix or "no extension"}).')
    if data is None:
        with path.open('rb') as source:
            data = source.read(8 * 1024 * 1024 + 513)
    detected = None
    for profile in registry.content_stage():
        detected = profile.identify_content(data)
        if detected is not None:
            break
    if selected_system:
        if detected is not None and detected.id != selected_system:
            raise ConsoleMismatchError(
                f'Detected {detected.name}; selected {get_profile(selected_system).name}. '
                'Choose Automatic or the matching console.', detected.id)
        # Explicit choice resolves a headerless dump; readers still validate
        # cartridge size and reject unsupported formats.
        return get_profile(selected_system)
    if detected is not None:
        return detected
    raise UnsupportedConsoleError(
        f'Unknown console for {path.name}: no recognized cartridge header. '
        'Choose the console manually if this is a headerless ROM.')


def module_getattr(name: str):
    """The lists and the profile constants are read from the registry when asked for."""
    if name.startswith('__') or name == 'registry':
        raise AttributeError(name)
    if name == 'MAX_ARCHIVED_ROM_BYTES':
        return archived_rom_limits()
    try:
        return _registry().exported(name)
    except KeyError:
        raise AttributeError(f'module {__package__!r} has no attribute {name!r}') from None
