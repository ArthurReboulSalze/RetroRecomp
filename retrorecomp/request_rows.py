"""What the per-game tables say of one game, in that game's request (stamps after 1.15.0; Arthur, 7 December 2026).

The tables are data in modules no stamp hashes (gun_rows.py, md_rows.py, snes_rows.py, amiga_rows.py, nes_rows.py,
megadrive_cartridges.py). Each machine's `request_identity` puts here what its conversion reads from them for this game,
so a row added, changed or removed converts that game again and no other. A game without a row holds nothing, and no edit
of a table reaches it. It only records: the code that looks a row up and acts on it stays in the stamps.
"""
from __future__ import annotations

import hashlib
import lzma
from pathlib import Path
from zipfile import BadZipFile
import zlib

# What reading a damaged or unreadable game raises; a ZIP's corrupt or truncated compressed stream raises its decoder's own.
UNREADABLE = (OSError, ValueError, KeyError, EOFError, BadZipFile, zlib.error, lzma.LZMAError)


def hold(settings: dict, rows: dict) -> None:
    """Add `rows` ({name: what the conversion uses}) to the request's 'rows'. A name without a row (empty, None, False) is
    left out, and a game with none at all has no 'rows'."""
    held = {name: row for name, row in rows.items() if row}
    if held:
        settings.setdefault('rows', {}).update(held)


def file_identity(path) -> str:
    """The SHA-256 of a file the player chose, or 'refused' when it cannot be read: its conversion says why, and an export made
    without that file does not hide it."""
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except (OSError, ValueError):
        return 'refused'


def hold_standard(settings: dict, options: dict, proposed: str) -> None:
    """PAL or NTSC as the conversion takes it from the file's name, for a machine whose games do not say it themselves: the
    same game renamed may convert otherwise. The player's own choice is in the request already."""
    if options.get('standard_override') not in ('pal', 'ntsc'):
        settings['proposed_standard'] = proposed


def hold_read(settings: dict, read, rows_of) -> None:
    """`hold` for tables looked up from what the machine reads of the game: `rows_of(read())`. A game that cannot be read
    holds nothing; its conversion refuses it."""
    from .core import ConversionError
    try:
        game = read()
    except (ConversionError, *UNREADABLE):
        return
    hold(settings, rows_of(game))
