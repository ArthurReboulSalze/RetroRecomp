"""Keep a copy of the firmware the folder search found, in the converter's own folder (interface code, MIT).

After « Find firmware in a folder » the player may keep copies (box ticked in advance): the Options fields then name the
copies in `datas/bios`, so the folder that was searched can move or go away. Rules:

* The originals are only read, never moved, changed or deleted.
* Identity is the content (SHA-256). A copy that already holds the same bytes is reused; a file of the same name with other
  bytes is kept and the new one gets a name ending in a piece of its digest. Nothing is ever overwritten.
* An option that names a folder (Kickstarts, TOS images, PlayStation, Mega-CD BIOS) gets `datas/bios/<option>/` holding the
  files the option's own check recognises in the chosen folder (and an Amiga Forever `rom.key` beside them).
* Images that lie in several folders (one per zone) are gathered in `datas/bios/<option>/`, whatever the box says: an option names
  one folder. The review says so before the player ticks the line.
* A copy that fails leaves the option on the original file; images that could not be gathered leave it as it was.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import shutil

from .firmware_search import DAMAGED_FILE, MAX_FILE_BYTES, RECOGNISERS
from .game_logs import swallowed
from .paths import data_directory

FOLDER_NAME = 'bios'
MAX_FOLDER_FILES = 200
# Files a folder option needs beside the recognised images.
COMPANIONS = ('rom.key',)


def store_directory(directory: Path | None = None) -> Path:
    """Retro-Recomp's own BIOS folder."""
    return Path(directory) if directory else data_directory() / FOLDER_NAME


def _digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def _inside(path: Path, folder: Path) -> bool:
    try:
        return path.resolve().is_relative_to(folder.resolve())
    except OSError:
        return False


def copy_file(source: Path, folder: Path, name: str | None = None) -> Path:
    """The path of a copy of `source` in `folder`: an identical file already there is reused; nothing is overwritten."""
    source = Path(source)
    wanted = name or source.name
    wanted_digest = _digest(source)
    stem, suffix = Path(wanted).stem, Path(wanted).suffix
    for candidate in (wanted, f'{stem} ({wanted_digest[:8]}){suffix}'):
        target = folder / candidate
        if target.exists():
            if target.is_file() and _digest(target) == wanted_digest:
                return target
            continue
        folder.mkdir(parents=True, exist_ok=True)
        temporary = folder / (candidate + '.tmp')
        try:
            shutil.copyfile(source, temporary)
            if _digest(temporary) != wanted_digest:
                raise OSError(f'The copy of {source} does not match it.')
            os.replace(temporary, target)
        finally:
            if temporary.exists():
                temporary.unlink()
        return target
    raise OSError(f'Both names for {wanted} are taken in {folder}.')


def _recognised(option: str, folder: Path) -> list:
    """The files of `folder` (not its subfolders) the option's own check recognises, plus the companions."""
    check = RECOGNISERS[option].check
    found = []
    for count, path in enumerate(sorted(folder.iterdir())):
        if count >= MAX_FOLDER_FILES * 20 or len(found) >= MAX_FOLDER_FILES:
            break
        if not path.is_file() or path.is_symlink():
            continue
        if path.name.casefold() in COMPANIONS:
            found.append(path)
            continue
        size = path.stat().st_size
        if size > MAX_FILE_BYTES or not check.accepts(size, path.suffix.casefold()):
            continue
        try:
            if any(hit[0] == option for hit in check.identify(path)):
                found.append(path)
        except Exception as error:  # a damaged or foreign file is left out, as in the search
            swallowed('firmware reader', error, *DAMAGED_FILE)
            continue
    return found


def gather_into(values: dict, gather: dict, directory: Path | None = None) -> tuple[dict, list]:
    """(`values` without the options whose images could not be gathered, those options and why): each option of `gather` has its files
    copied into the store's folder of that option, which is what its value names."""
    store, values, failed = store_directory(directory), dict(values), []
    for option, files in gather.items():
        try:
            for path in files:
                copy_file(path, store / option)
            values[option] = str(store / option)
        except OSError as error:
            failed.append((option, str(error)))
            values.pop(option, None)
    return values, failed


def copy_into(values: dict, directory: Path | None = None) -> tuple[dict, list]:
    """(`values` with each option pointing at its copy, the options that could not be copied and why).

    `values` is what `firmware_search.to_apply` returns: {option: file or folder}. An option whose path is already inside the
    store keeps it."""
    store = store_directory(directory)
    copied, failed = {}, []
    for option, value in values.items():
        copied[option] = value
        source = Path(value)
        recogniser = RECOGNISERS.get(option)
        if recogniser is None or _inside(source, store):
            continue
        try:
            if recogniser.target == 'folder':
                files = _recognised(option, source)
                if not files:
                    raise OSError('No recognised file in the folder.')
                target = store / option
                for path in files:
                    copy_file(path, target)
                copied[option] = str(target)
            else:
                copied[option] = str(copy_file(source, store))
        except OSError as error:
            failed.append((option, str(error)))
    return copied, failed
