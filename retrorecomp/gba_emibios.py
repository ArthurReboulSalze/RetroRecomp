"""emibios, the free BIOS of the Game Boy Advance that comes with Retro-Recomp: which file it is. Game Boy Advance only.

By coolbho3k and contributors, LGPL-3.0-or-later (licenses/emibios.md). One release at a time, named by this file alone. It is a judge module, in no
stamp: the BIOS a game is converted with is part of that game's request, so another release moves nothing of a game made with a player's own.
What the converter knows of its code is in `gba_bios`, hashed.

`OFFERED` is the one switch: with False, the file is refused as any unknown one is. Original work: MIT."""
from __future__ import annotations

from pathlib import Path

OFFERED = True
FAMILY = 'emibios'
LABEL = 'emibios'
VERSION = '0.2.2'
# The author's release file `gba_bios.bin`, unchanged. tools/prepare_publication.py refuses another content under this name.
ARCHIVE = f'assets/emibios/emibios-{VERSION}.bin'
SHA256 = '95e6c8a6c236ed8e2629bdb60bc75791434c4f08ca69ad2305e30ca3f3c29d1b'
# The author's source of that version without assets/gba_logo.bin (a cartridge logo its test ROM alone reads), carried by each game that holds it.
SOURCE = f'assets/emibios/emibios-{VERSION}-src.tar.xz'
SOURCE_SHA256 = 'b5cfda0085abddd32db97c428b703b3a2030d4924163e25ec964e0d2b762c960'
FORMER: tuple = ()          # the files of earlier releases of Retro-Recomp


def identities() -> tuple:
    return (SHA256, *FORMER)


def archive() -> Path | None:
    """The file that comes with Retro-Recomp, or None: not offered, not in this version, or damaged."""
    from .bundled_file import whole
    return whole(ARCHIVE, SHA256) if OFFERED else None
