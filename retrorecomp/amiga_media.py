"""The files of an Amiga WHDLoad install, from an LHA archive or from a hard-disk image (MIT).

One place chooses the reader from the bytes, never from the file's name: an AmigaDOS volume (`amiga_hdf`) or an LHA archive
(`amiga_lha`). Both list the install the same way, `<install folder>/<path>`, so what follows (the slave's choice, its icon,
the data folder, the Kickstart, the paths) is the same code for both.

A hard-disk image names its main slave `game.slave` (the launcher it was made for starts that name), while the install's icon
still says `SLAVE=<original name>`. The listing gives such a slave back the name an icon of its folder gives and the volume
does not hold, when exactly one such name exists: the slave's icon, its ToolTypes and the choice among several slaves then
follow the same rules as the install's archive (`amiga_whdload.slave_icon`, `slave_choice`). Its bytes are read under its
stored name; only the listed name changes.
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import posixpath
import re

from . import amiga_hdf, amiga_lha

LAUNCHER_SLAVE = 'game.slave'
_SLAVE_TOOLTYPE = re.compile(r'(?i)^SLAVE\s*=\s*(.+?)\s*$')

Member = amiga_lha.Member | amiga_hdf.Member


def _blob(source: bytes | str | Path) -> bytes:
    return source if isinstance(source, bytes) else Path(source).read_bytes()


def kind(source: bytes | str | Path) -> str:
    """'hdf' for an AmigaDOS volume, 'lha' for anything else (which the LHA reader then accepts or refuses)."""
    return 'hdf' if amiga_hdf.is_volume(_blob(source)) else 'lha'


def members(source: bytes | str | Path) -> list:
    """The install's files, from either reader; a volume's launcher slave carries its original name (see the module)."""
    blob = _blob(source)
    if not amiga_hdf.is_volume(blob):
        return amiga_lha.members(blob)
    return _original_slave_names(blob, amiga_hdf.members(blob))


def extract(source: bytes | str | Path, member) -> bytes:
    """The bytes of one listed file, from the reader that listed it."""
    if isinstance(member, amiga_hdf.Member):
        return amiga_hdf.extract(_blob(source), member)
    return amiga_lha.extract(source, member)


def _original_slave_names(blob: bytes, listed: list) -> list:
    from . import amiga_whdload
    names = {m.name.lower() for m in listed}
    out = list(listed)
    for index, member in enumerate(listed):
        folder, base = posixpath.split(member.name)
        if base.lower() != LAUNCHER_SLAVE:
            continue
        missing = set()
        for icon in listed:
            if posixpath.dirname(icon.name) != folder or not icon.name.lower().endswith('.info'):
                continue
            for text in amiga_whdload.icon_strings(amiga_hdf.extract(blob, icon)):
                match = _SLAVE_TOOLTYPE.match(text.strip())
                if match and '/' not in match.group(1) and ':' not in match.group(1):
                    name = posixpath.join(folder, match.group(1))
                    if name.lower() not in names:
                        missing.add(name)
        if len({name.lower() for name in missing}) == 1:
            # Two icons may write the one name in two cases (« .slave », « .Slave »): the first in sorted order, the same at every read.
            out[index] = replace(member, name=sorted(missing)[0])
    return out
