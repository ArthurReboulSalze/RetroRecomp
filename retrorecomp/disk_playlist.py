"""An M3U that lists the disks of one game, read the same way for every computer that takes one (MIT).

The player's own playlist or the one the queue writes for the numbered disks of a folder (rom_sources.disk_sets). What the disks must be stays
each machine's: its suffixes, how many its player holds, and what it reads in them. The Commodore 64, the MSX2+, the X68000 and the Atari ST
read theirs here; the Amiga's lines may also name a ZIP of one disk (amiga_floppy.playlist).
"""
from __future__ import annotations

import os
from pathlib import Path

MAX_PLAYLIST_BYTES = 32 * 1024


def listed_disks(path, suffixes, most: int, machine: str) -> list[Path]:
    """The disks an M3U lists, in its order (beside it, or by their absolute path), each named once and none opened; ValueError with the
    reason otherwise. `machine`: with its article, for the sentence ("an Atari ST")."""
    path = Path(path)
    try:
        if path.stat().st_size > MAX_PLAYLIST_BYTES:
            raise ValueError(f'{path.name}: a disk playlist is at most {MAX_PLAYLIST_BYTES // 1024} KiB.')
        lines = path.read_text(encoding='utf-8-sig').splitlines()
    except (OSError, UnicodeDecodeError) as error:
        raise ValueError(f'{path.name}: cannot be read ({error}).') from None
    disks = []
    for line in lines:
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        if '\x00' in line or '://' in line:
            raise ValueError(f'{path.name}: only local disk paths are accepted in {machine} playlist.')
        value = Path(line)
        disks.append(value if value.is_absolute() else path.parent / value)
    if not 1 <= len(disks) <= most or len({os.path.normcase(os.path.abspath(disk)) for disk in disks}) != len(disks):
        raise ValueError(f'{path.name}: {machine} disk set is one to {most} distinct disks.')
    if any(disk.suffix.casefold() not in suffixes for disk in disks):
        raise ValueError(f'{path.name}: {machine} disk set lists {", ".join(suffixes)} images only.')
    return disks
