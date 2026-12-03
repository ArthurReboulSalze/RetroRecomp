"""The player's own MSU-1 pack of a Super Nintendo game, placed beside the exported game.

A ROM the player has patched for the MSU-1 comes with `<ROM name>.msu` and `<ROM name>-<number>.pcm` files beside it (or beside its ZIP).
They go to `datas/msu1/<game>-<first 12 digits of the ROM's SHA-256>/` next to the executable, where the game looks for them
(native/snes_backend.c): a hard link when the folder is on the same volume, which takes no space, else a copy. The game reads
whatever pack it finds there, so a player can also put one there by hand, without converting again. Nothing is downloaded,
patched, shared or embedded, and a pack that cannot be placed never stops a conversion.

`placed.json` in that folder lists what this module put there: only those files are ever replaced or taken away.
"""
from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path

RECORD = 'placed.json'
SPARE = 64 * 1024 * 1024               # left free on the disk after a copy


def pack_files(rom: Path) -> list[Path]:
    """The files of the pack that goes with `rom`, the same name without its extension; empty without a pack."""
    wanted = re.compile(re.escape(rom.stem) + r'(?:\.msu|-[0-9]+\.pcm)', re.IGNORECASE)
    return sorted(path for path in rom.parent.iterdir() if wanted.fullmatch(path.name) and path.is_file())


def pack_folder(executable: Path, title: str, sha256: str) -> Path:
    """Where the game looks: rr_game_data_file("msu1", RR16_STATE_NAME, RR16_STATE_ROM)."""
    from .core import slug
    return executable.parent / 'datas' / 'msu1' / f'{slug(title)}-{sha256[:12]}'


def _same(source: Path, target: Path) -> bool:
    try:
        first, second = source.stat(), target.stat()
    except OSError:
        return False
    return os.path.samestat(first, second) or (first.st_size, int(first.st_mtime)) == (second.st_size, int(second.st_mtime))


def _placed(folder: Path) -> list[str]:
    try:
        names = json.loads((folder / RECORD).read_text(encoding='utf-8'))['files']
        return [name for name in names if isinstance(name, str) and name == Path(name).name]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def place(rom: Path, executable: Path, title: str, sha256: str, emit=print) -> str | None:
    """'linked', 'copied' or 'present' when the pack of `rom` is beside the game, None when it has no pack or could not be placed."""
    try:
        sources = pack_files(Path(rom))
        if not sources:
            return None
        folder = pack_folder(Path(executable), title, sha256)
        missing = [path for path in sources if not _same(path, folder / path.name)]
        before = _placed(folder)
        stale = [name for name in before if name not in {path.name for path in sources}]
        if not missing and not stale:
            return 'present'
        # A file the player put there under the same name is the player's: it is left as it is.
        missing = [path for path in missing if path.name in before or not (folder / path.name).exists()]
        folder.mkdir(parents=True, exist_ok=True)
        linked = True
        for path in missing:
            target = folder / path.name
            staged = folder / (path.name + '.tmp')
            staged.unlink(missing_ok=True)
            try:
                os.link(path, staged)
            except OSError:
                linked = False
                if shutil.disk_usage(folder).free < path.stat().st_size + SPARE:
                    emit(f'{title}: not enough free space for its MSU-1 pack; the game plays its original music.')
                    _record(folder, [name for name in before if (folder / name).is_file()])
                    return None
                try:
                    shutil.copy2(path, staged)
                except OSError:
                    staged.unlink(missing_ok=True)
                    raise
            os.replace(staged, target)
            before = [*before, path.name]
            _record(folder, before)
        for name in stale:
            (folder / name).unlink(missing_ok=True)
        _record(folder, [name for name in before if name not in stale])
        tracks = sum(path.suffix.casefold() == '.pcm' for path in sources)
        emit(f'{title}: MSU-1 pack {"linked" if linked else "copied"} beside the game (music files: {tracks}).')
        return 'linked' if linked else 'copied'
    except OSError as error:
        emit(f'{title}: its MSU-1 pack could not be placed beside the game ({error}); the game plays its original music.')
        return None


def _record(folder: Path, names: list[str]) -> None:
    staged = folder / (RECORD + '.tmp')
    staged.write_text(json.dumps({'files': sorted(set(names))}, indent=1) + '\n', encoding='utf-8')
    os.replace(staged, folder / RECORD)


# The machines whose games read files beside them, by profile id (the batch calls it after a publication and for a game up to date).
PLACE = {'snes': place}


def place_for(system_id: str, rom: Path, executable: Path, title: str, sha256: str, emit=print) -> str | None:
    step = PLACE.get(system_id)
    return step(rom, executable, title, sha256, emit) if step else None
