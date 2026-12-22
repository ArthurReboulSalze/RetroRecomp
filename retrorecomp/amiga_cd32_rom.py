"""The two ROMs of the player's Amiga CD32: the Kickstart 3.1 (40.60) and the extended ROM (40.60), 512 KiB each (MIT).

They are the player's own files, read in place, checked and never copied, stored or shared. One is recognised by the SHA-1 of its plain
image, never by its name; what `amiga_kickstart.normalise` undoes is undone here too (a byte-swapped dump, an Amiga Forever file with
its `rom.key`). A single 1 MiB file with the two images one after the other, in either order, is taken as well.

Nothing here carries Commodore code: the numbers below are identifiers.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path

from . import amiga_kickstart
from .amiga_kickstart import CLOANTO_TAG, KickstartError

SIZE = 512 * 1024
KICKSTART, EXTENDED = 'kickstart', 'extended'
KNOWN = {
    '3525be8887f79b5929e017b42380a79edfee542d': KICKSTART,
    '5bef3d628ce59cc02a66e6e4ae0da48f60e78f7f': EXTENDED,
}
CANDIDATE_SIZES = frozenset(size + tag for size in (SIZE, 2 * SIZE) for tag in (0, len(CLOANTO_TAG)))


class RomsMissing(ValueError):
    """`missing`: which of the two (`KICKSTART`, `EXTENDED`) was not found."""

    def __init__(self, missing: tuple[str, ...]):
        self.missing = missing
        names = {KICKSTART: 'the Kickstart 3.1 (40.60)', EXTENDED: 'the extended ROM (40.60)'}
        super().__init__('The Amiga CD32 needs ' + ' and '.join(names[name] for name in missing) + ' of the console.')


@dataclass(frozen=True)
class Roms:
    kickstart: bytes
    extended: bytes


def images(data: bytes, key: bytes | None = None) -> dict[str, bytes]:
    """The CD32 images a file holds (`KICKSTART` or `EXTENDED` -> its plain 512 KiB): both, one or none."""
    data = bytes(data)
    if data.startswith(CLOANTO_TAG) and len(data) == 2 * SIZE + len(CLOANTO_TAG):
        if not key:
            return {}
        data = amiga_kickstart._xor_key(data[len(CLOANTO_TAG):], key)
    parts = (data[:SIZE], data[SIZE:]) if len(data) == 2 * SIZE else (data,)
    found = {}
    for part in parts:
        try:
            image, _ = amiga_kickstart.normalise(part, key)
        except KickstartError:
            continue
        role = KNOWN.get(hashlib.sha1(image).hexdigest())
        if role:
            found[role] = image
    return found


def find(paths) -> Roms:
    """The two ROMs among `paths` (files, or folders whose files are looked at, not their subfolders). Raises `RomsMissing`."""
    found: dict[str, bytes] = {}
    for path in map(Path, paths):
        try:
            files = sorted(p for p in path.iterdir() if p.is_file()) if path.is_dir() else [path]
        except OSError:
            continue
        for file in files:
            try:
                if file.stat().st_size not in CANDIDATE_SIZES:
                    continue
                found = {**images(file.read_bytes(), amiga_kickstart._key_beside(file.parent)), **found}
            except OSError:
                continue
            if len(found) == 2:
                return Roms(found[KICKSTART], found[EXTENDED])
    raise RomsMissing(tuple(role for role in (KICKSTART, EXTENDED) if role not in found))
