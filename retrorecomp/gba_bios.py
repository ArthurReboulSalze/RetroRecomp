"""The system ROM (BIOS) of a Game Boy Advance game: which file it is, and what the engine's recompiler is told of its code.

Three kinds of file are accepted: the original (`KNOWN_SHA1`), emibios as it comes with Retro-Recomp (`gba_emibios`), and a changed emibios. The last
one is what the LGPL asks: whoever has a game made with emibios can make it again with their own version of it. It is told by its layout, not by a
list: see `layout`. Any other file is refused.

A game's report names its BIOS under `bios` (`record`): the multiplayer lobby compares it (export_identity.FIRMWARE_KEYS), and bios_choice reads it.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
import struct

from .gba import BIOS_BYTES, KNOWN_BIOS_SHA1

ORIGINAL, FREE, CHANGED, UNKNOWN, MISSING = 'original', 'free', 'changed', 'unknown', 'missing'
# emibios finds a BIOS call's routine in a table of 43 halfwords (calls 0x00 to 0x2A; bit 0: Thumb), at this distance from its call dispatcher
# (its link script asserts it). The return of an interrupt handler is the fifth instruction of its interrupt routine.
REFUSED = 'this file is neither the original 16 KiB BIOS nor emibios'
CALLS, TABLE_FROM_DISPATCHER, INTERRUPT_RETURN = 43, 0x78, 0x10
# Addresses of emibios 0.2.2 that nothing in it names as a target: its start-up's own interrupt handler, and places its code is resumed at. Found by
# running it; one that is not given is bridged by the interpreter and counted, so a changed emibios works without them. By the file's SHA-256.
RESUMED = {'95e6c8a6c236ed8e2629bdb60bc75791434c4f08ca69ad2305e30ca3f3c29d1b': (0x460, 0x1320, 0x132C, 0x1330, 0x1334, 0x133C, 0x3EE4, 0x3F9C)}


def _branch(data: bytes, at: int) -> int | None:
    """Where the ARM instruction `b` at `at` goes; None when it is not one, or leaves the BIOS."""
    word = struct.unpack_from('<I', data, at)[0]
    if word >> 24 != 0xEA:
        return None
    target = at + 8 + ((word & 0xFFFFFF ^ 0x800000) - 0x800000) * 4
    return target if 0x20 <= target <= BIOS_BYTES - 4 else None


def layout(data: bytes) -> dict | None:
    """{address: 'arm' or 'thumb'} of the code entries of a BIOS laid out as emibios is; None for another file.

    Its eight vectors are branches into it, and its table holds 43 routines inside it, each aligned for its state."""
    if len(data) != BIOS_BYTES:
        return None
    vectors = [_branch(data, at) for at in range(0, 0x20, 4)]
    if None in vectors:
        return None
    table = vectors[2] + TABLE_FROM_DISPATCHER
    if table % 4 or table + 2 * CALLS > BIOS_BYTES:
        return None
    calls = struct.unpack_from(f'<{CALLS}H', data, table)
    if any(call < 0x20 or call >= BIOS_BYTES or call & 3 == 2 for call in calls) or len(set(calls)) < CALLS // 2:
        return None
    entries = dict.fromkeys((*range(0, 0x20, 4), *vectors, vectors[6] + INTERRUPT_RETURN), 'arm')
    entries.update({call & ~1: 'thumb' if call & 1 else 'arm' for call in calls})
    return entries


def kind(data: bytes) -> str:
    from . import gba_emibios
    if len(data) == BIOS_BYTES and hashlib.sha1(data).hexdigest() == KNOWN_BIOS_SHA1:
        return ORIGINAL
    if hashlib.sha256(data).hexdigest() == gba_emibios.SHA256:
        return FREE if gba_emibios.OFFERED else UNKNOWN
    return CHANGED if layout(data) else UNKNOWN


def read(value) -> bytes | None:
    """The file an option names, None when there is none."""
    from .paths import selected_bios_path
    chosen = selected_bios_path(value)
    return chosen.read_bytes() if chosen and chosen.is_file() else None


def status(value) -> str:
    data = read(value)
    return MISSING if data is None else kind(data)


def record(data: bytes) -> dict:
    """The report's `bios`. `family` is emibios's as it comes with Retro-Recomp only: it is what tells the free choice from the player's own file."""
    from . import gba_emibios
    what = kind(data)
    if what == UNKNOWN:
        raise ValueError(REFUSED)
    found = {'sha256': hashlib.sha256(data).hexdigest(), 'kind': what}
    if what == FREE:
        found.update(family=gba_emibios.FAMILY, name=f'{gba_emibios.LABEL} {gba_emibios.VERSION}')
    elif what == CHANGED:
        found['name'] = 'a changed emibios: neither the original nor the one that comes with Retro-Recomp'
    return found


def validate(path) -> dict:
    data = read(path)
    if data is None:
        raise ValueError('no such file')
    return record(data)


def holds_emibios(found: dict) -> bool:
    """Whether a game made with the BIOS of this record carries emibios, and so its notice and its source."""
    return found['kind'] in (FREE, CHANGED)


def state_number(found: dict) -> int:
    """What a quick state says of its BIOS (the envelope's machine): 0 for the original, as every state made before there was a choice."""
    return 0 if found['kind'] == ORIGINAL else int(found['sha256'][:8], 16) or 1


def config_text(data: bytes) -> str:
    """The recompiler's configuration for emibios, the player's changed one included. The original has the engine's own (bios/gba_bios.toml)."""
    entries = layout(data)
    if entries is None:
        raise ValueError('not laid out as emibios is')
    entries.update(dict.fromkeys(RESUMED.get(hashlib.sha256(data).hexdigest(), ()), 'arm'))
    head = ('[program]\nname = "emibios"\nid = "gba_bios"\nload_address = 0x00000000\nsize = 0x00004000\nentry_pc = 0x00000000\n'
            f'static_resume_all = true\n\n[identity]\nsha1 = "{hashlib.sha1(data).hexdigest()}"\n')
    return head + ''.join(f'\n[[extra_func]]\naddr = 0x{at:08X}\nmode = "{mode}"\nname = "emibios_{at:04X}"\n' for at, mode in sorted(entries.items()))


def file_sha1(path: Path) -> str:
    return hashlib.sha1(Path(path).read_bytes()).hexdigest()
