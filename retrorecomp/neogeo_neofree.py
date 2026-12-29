"""NeoFree BIOS, the free system ROM of the Neo Geo: which archive it is. Neo Geo only.

One release is accepted at a time, and this file alone names it: to take another, replace `VERSION`, `ARCHIVE_SHA256` and `IDENTITY` (the old one joins `FORMER`). It is a judge
module, in no stamp: the identity of the archive a game is converted with is part of that game's request, so another release moves
nothing of a game made with a player's own BIOS. What a game does with NeoFree BIOS (the name of its save) is in `neogeo_home`, hashed.

`OFFERED` is the one switch of the choice of BIOS: with False, NeoFree BIOS is refused as any unknown system ROM is.
Original work: MIT."""
from __future__ import annotations

from functools import lru_cache
import hashlib
import json
from pathlib import Path

OFFERED = True
FAMILY = 'neofree'
LABEL = 'NeoFree BIOS'
VERSION = '0.3.2'
# The one ROM in the repository: ours, MIT. tools/prepare_publication.py refuses any other, and this one with another content.
ARCHIVE = f'assets/neofree-bios/neofree-bios-{VERSION}.zip'
ARCHIVE_SHA256 = '4cb2e19c35240faa13f503f10586ea1a9ff65972a108ed5c401ec596dc452c24'
# SHA-256 of the four members as `neogeo.archive_members` lists them (name, size, CRC-32, SHA-256): `identity`. The release holds the same
# system ROM under the names other emulators ask for too: no part of the identity, and never copied into a game.
IDENTITY = '695d6bc908ede0d406c726e6f31b76b3f0ba040307ed50154e33c987ed629a98'
# The identities of the releases that came with an earlier Retro-Recomp: a report rebuilt from a game names its BIOS by it alone.
# 0.3 and 0.3.1 came with builds of 1.20.0 before its release only.
FORMER: tuple = ('9842b8ac9f80801bf0a9e9a8de1700d50bfd19a685c647ae085987dffc0cae8c',
                 '8a286beb6989d3add43942a089b8581705e7a76440169cf18020f72e8c54b959')


def identities() -> tuple:
    return (IDENTITY, *FORMER)


def archive() -> Path | None:
    """The archive that comes with Retro-Recomp, or None: not offered, not in this version, or damaged."""
    from .paths import ASSETS
    path = ASSETS / ARCHIVE
    try:
        found = path.stat() if OFFERED else None
    except OSError:
        found = None
    return path if found is not None and _whole(str(path), found.st_size, found.st_mtime_ns) else None


@lru_cache(maxsize=4)
def _whole(path: str, size: int, written: int) -> bool:
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest() == ARCHIVE_SHA256
    except OSError:
        return False


def identity(members: list) -> str:
    return hashlib.sha256(json.dumps(members, sort_keys=True).encode()).hexdigest()


def recognised(members: list) -> bool:
    """`members`: the records of the four system files, in the order of `neogeo.BIOS_MEMBERS` (None for a missing one)."""
    return OFFERED and identity(members) == IDENTITY
