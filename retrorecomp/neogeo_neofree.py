"""NeoFree BIOS, the free system ROM of the Neo Geo: which archive it is. Neo Geo only.

One release is accepted at a time, and this file alone names it: to take another, replace `VERSION` and `IDENTITY`. It is a judge
module, in no stamp: the identity of the archive a game is converted with is part of that game's request, so another release moves
nothing of a game made with a player's own BIOS. What a game does with NeoFree BIOS (the name of its save) is in `neogeo_home`, hashed.

`OFFERED` is the one switch of the choice of BIOS: with False, NeoFree BIOS is refused as any unknown system ROM is.
Original work: MIT."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

OFFERED = True
FAMILY = 'neofree'
LABEL = 'NeoFree BIOS'
VERSION = '992261b'
ARCHIVE = 'assets/neofree-bios/neofree-neogeo.zip'
# SHA-256 of the four members as `neogeo.archive_members` lists them (name, size, CRC-32, SHA-256): `identity`.
IDENTITY = 'd28bd14ccbd4f5bcc59bdd457553b32acb4e1ccb05e65000198bc436a7c8915f'


def archive() -> Path | None:
    """The archive that comes with Retro-Recomp, or None: not offered, or not in this version."""
    from .paths import ASSETS
    path = ASSETS / ARCHIVE
    return path if OFFERED and path.is_file() else None


def identity(members: list) -> str:
    return hashlib.sha256(json.dumps(members, sort_keys=True).encode()).hexdigest()


def recognised(members: list) -> bool:
    """`members`: the records of the four system files, in the order of `neogeo.BIOS_MEMBERS` (None for a missing one)."""
    return OFFERED and identity(members) == IDENTITY
