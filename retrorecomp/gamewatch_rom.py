"""A .mgw file: recognising and reading the simulation of an LCD handheld. MIT, Retro-Recomp.

A .mgw (docs/GAME_AND_WATCH.md) is a tar archive packed with bzip2. It holds a start script and the game's script (`main.bs`, `unit1.bs`: Lua text
as a stream of word numbers), the console's pictures (`.rle`) and its sounds (`.pcm`). There is no program of the console in it: its author wrote a
simulation by watching the real one. So nothing here is a ROM dump and nothing is recompiled.

Most of these archives carry wrong tar checksums (the tool that packed them cleared fields), which Python's `tarfile` refuses: the few fields needed
are read here, each within the bounds of the file. The file comes from a stranger: a name with a folder, a size past the end or an archive larger
than `MAX_UNPACKED` is refused with a sentence, as the player refuses it again when it starts (native/gamewatch_player/gw_archive.c).
"""
from __future__ import annotations

import bz2
import hashlib
from dataclasses import dataclass, field
from pathlib import Path

MAX_FILE = 16 * 1024 * 1024         # the largest of the 54 looked at is under 3 MB
MAX_UNPACKED = 64 * 1024 * 1024     # gw_archive.c: the same bound
MAX_ENTRIES = 4096
REQUIRED = ('main.bs', 'unit1.bs')


@dataclass(frozen=True)
class Simulation:
    """A .mgw as the converter reads it. `sha256`: the file's own; `script_sha256`: its game script's, which names the game (the same game packed
    again by another tool keeps it)."""
    path: Path
    data: bytes
    sha256: str
    script_sha256: str
    pictures: int
    sounds: int
    unpacked: int
    entries: tuple = field(default=(), repr=False)

    @property
    def size(self) -> int:
        return len(self.data)

    def metadata(self) -> dict:
        return {'name': self.path.name, 'bytes': self.size, 'sha256': self.sha256, 'script_sha256': self.script_sha256,
                'pictures': self.pictures, 'sounds': self.sounds, 'unpacked_bytes': self.unpacked, 'system_id': 'gamewatch'}


def unpack(data: bytes) -> bytes:
    """The tar archive inside, at most MAX_UNPACKED bytes of it."""
    if data[:3] != b'BZh':
        raise ValueError('not a .mgw file (it does not begin as a bzip2 archive).')
    reader = bz2.BZ2Decompressor()
    try:
        archive = reader.decompress(data, MAX_UNPACKED + 1)
    except OSError:
        raise ValueError('a damaged .mgw file (its bzip2 archive cannot be read).') from None
    if len(archive) > MAX_UNPACKED:
        raise ValueError('larger than any .mgw file once unpacked (64 MB).')
    if not reader.eof:
        raise ValueError('a cut .mgw file (its bzip2 archive has no end).')
    return archive


def entries_of(archive: bytes) -> dict[str, tuple[int, int]]:
    """{name: (place, size)} of the files of the tar archive."""
    found: dict[str, tuple[int, int]] = {}
    at = 0
    while at + 512 <= len(archive) and archive[at]:
        header = archive[at:at + 512]
        name = header[:100].split(b'\0')[0].decode('latin-1')
        text = header[124:136].split(b'\0')[0].strip()
        at += 512
        if not text or any(byte not in b'01234567' for byte in text) or int(text, 8) > len(archive) - at:
            raise ValueError('a damaged .mgw file (a file in it has a wrong size).')
        if any(sign in name for sign in '/\\:') or any(ord(sign) < 32 for sign in name) or len(found) == MAX_ENTRIES:
            raise ValueError('not a .mgw file (it holds folders or unreadable names).')
        size = int(text, 8)
        found.setdefault(name, (at, size))
        at += (size + 511) & ~511
    return found


def read_simulation(path) -> Simulation:
    """The .mgw at `path`, or the one a ZIP holds alone; a ValueError with a sentence when it is none."""
    path = Path(path)
    if path.suffix.lower() == '.zip':
        from .systems import archive_rom
        suffix, data = archive_rom(path)
        if suffix != '.mgw':
            raise ValueError(f'{path.name}: the ZIP holds no .mgw file.')
    else:
        if path.stat().st_size > MAX_FILE:
            raise ValueError(f'{path.name}: larger than any .mgw file (16 MB).')
        data = path.read_bytes()
    try:
        archive = unpack(data)
        entries = entries_of(archive)
    except ValueError as error:
        raise ValueError(f'{path.name}: {error}') from None
    missing = [name for name in REQUIRED if name not in entries]
    pictures = sum(name.lower().endswith('.rle') for name in entries)
    if missing or not pictures:
        raise ValueError(f'{path.name}: not a .mgw game ({", ".join(missing) or "its pictures"} missing).')
    place, size = entries['unit1.bs']
    return Simulation(path, data, hashlib.sha256(data).hexdigest(), hashlib.sha256(archive[place:place + size]).hexdigest(), pictures,
                      sum(name.lower().endswith('.pcm') for name in entries), len(archive), tuple(sorted(entries)))
