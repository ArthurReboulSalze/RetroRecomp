"""The two ROMs of the player's Amiga CD32, the Kickstart 3.1 (40.60) and the extended ROM (40.60), 512 KiB each, or those of a CDTV, the
Kickstart 1.3 (34.5) and the extended ROM 1.0, 256 KiB each (MIT).

They are the player's own files, read in place, checked and never copied, stored or shared. One is recognised by the SHA-1 of its plain
image, never by its name; what `amiga_kickstart.normalise` undoes is undone here too (a byte-swapped dump, an Amiga Forever file with
its `rom.key`). A single file with the two images one after the other, in either order, is taken as well.

Nothing here carries Commodore code: the numbers below are identifiers.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path

from . import amiga_kickstart
from .amiga_kickstart import CLOANTO_TAG, KickstartError
from .paths import selected_bios_path

SIZE = 512 * 1024
KICKSTART, EXTENDED = 'kickstart', 'extended'
KNOWN = {
    '3525be8887f79b5929e017b42380a79edfee542d': KICKSTART,
    '5bef3d628ce59cc02a66e6e4ae0da48f60e78f7f': EXTENDED,
}
CDTV_SIZE = 256 * 1024
# The extended ROMs 2.x of the CDTV are left out: none has been tried, and the 2.30 is the A570's, which wants a floppy drive.
CDTV_KNOWN = {
    '891e9a547772fe0c6c19b610baf8bc4ea7fcb785': KICKSTART,
    '7ba40ffa17e500ed9fed041f3424bd81d9c907be': EXTENDED,
}
NAMES = {'cd32': ('Amiga CD32', {KICKSTART: 'the Kickstart 3.1 (40.60)', EXTENDED: 'the extended ROM (40.60)'}),
         'cdtv': ('Commodore CDTV', {KICKSTART: 'the Kickstart 1.3 (34.5)', EXTENDED: 'the extended ROM 1.0'})}


def _known(system: str) -> tuple[int, dict[str, str]]:
    return (CDTV_SIZE, CDTV_KNOWN) if system == 'cdtv' else (SIZE, KNOWN)


class RomsMissing(ValueError):
    """`missing`: which of the two (`KICKSTART`, `EXTENDED`) was not found."""

    def __init__(self, missing: tuple[str, ...], system: str = 'cd32'):
        self.missing = missing
        machine, names = NAMES[system]
        super().__init__(f'The {machine} needs ' + ' and '.join(names[name] for name in missing) + ' of the console.')


@dataclass(frozen=True)
class Roms:
    kickstart: bytes
    extended: bytes


def images(data: bytes, key: bytes | None = None, system: str = 'cd32') -> dict[str, bytes]:
    """The console's images a file holds (`KICKSTART` or `EXTENDED` -> its plain bytes): both, one or none."""
    data, (size, known) = bytes(data), _known(system)
    if data.startswith(CLOANTO_TAG) and len(data) == 2 * size + len(CLOANTO_TAG):
        if not key:
            return {}
        data = amiga_kickstart._xor_key(data[len(CLOANTO_TAG):], key)
    parts = (data[:size], data[size:]) if len(data) == 2 * size else (data,)
    found = {}
    for part in parts:
        try:
            image, _ = amiga_kickstart.normalise(part, key)
        except KickstartError:
            continue
        role = known.get(hashlib.sha1(image).hexdigest())
        if role:
            found[role] = image
    return found


def find(paths, system: str = 'cd32') -> Roms:
    """The two ROMs among `paths` (files, or folders whose files are looked at, not their subfolders). Raises `RomsMissing`."""
    found: dict[str, bytes] = {}
    size = _known(system)[0]
    sizes = {count + tag for count in (size, 2 * size) for tag in (0, len(CLOANTO_TAG))}
    for path in map(Path, paths):
        try:
            files = sorted(p for p in path.iterdir() if p.is_file()) if path.is_dir() else [path]
        except OSError:
            continue
        for file in files:
            try:
                if file.stat().st_size not in sizes:
                    continue
                found = {**images(file.read_bytes(), amiga_kickstart._key_beside(file.parent), system), **found}
            except OSError:
                continue
            if len(found) == 2:
                return Roms(found[KICKSTART], found[EXTENDED])
    raise RomsMissing(tuple(role for role in (KICKSTART, EXTENDED) if role not in found), system)


def identify(data: bytes, key: bytes | None = None) -> list[tuple[str, str, str]]:
    """(system, role, SHA-1) of each console ROM a file holds (retrorecomp/firmware_search.py)."""
    return [(system, role, hashlib.sha1(image).hexdigest()) for system in NAMES for role, image in images(data, key, system).items()]


def chosen(option, system: str = 'cd32') -> Roms:
    """The two ROMs of the player's choice in Options or on the command line: a folder, or a file and what lies beside it. The conversion and the identity of an
    export both ask here, so that a choice that converts is the one that is recorded. Raises `RomsMissing`."""
    places = [path for path in map(selected_bios_path, option if isinstance(option, (list, tuple)) else [option]) if path is not None]
    return find([*places, *(path.parent for path in places if path.is_file())], system)


def machine_identity(option, system: str) -> str:
    """What the export depends on besides the disc: the player's two ROMs (their hash), or none."""
    try:
        roms = chosen(option, system)
        tag = hashlib.sha256(roms.kickstart + roms.extended).hexdigest()
    except RomsMissing:
        tag = 'none'
    return hashlib.sha256(f'rr-{system}-machine\0rom:{tag}'.encode()).hexdigest()
