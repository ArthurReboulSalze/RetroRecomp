"""The scores and the memory card of a Neo Geo game made with the player's own BIOS, for the same game made again with NeoFree BIOS.

Each BIOS sets the backup memory up its own way, so the old memory as it is would be set up again and its scores lost. Kept from it: the
game's own block and the card, put in a memory that NeoFree BIOS set up by itself in a hidden run of the new game. A second hidden run
must accept that memory and leave the card as it was, or nothing is delivered. The block is not compared: some games write in it, or make
their default scores again, at every start, with either BIOS. The settings of the BIOS menu (difficulty, coins) are not taken.

The old save is only read, and a NeoFree save that exists is never replaced: this happens once per game. It is in no stamp (the player's
files, not the game's). Original work: MIT."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile

# neogeo_persistence.c: a header of 128 bytes, the backup RAM of the board, the memory card.
MAGIC, HEADER, NVRAM, CARD = b'RRNVS001', 128, 65536, 2048
BLOCK = slice(0x320, 0x1320)            # the block of the one cartridge of our board
# What a save of the player's own BIOS is named after: `neogeo.validate_bios` accepts one content only (sizes and CRCs), whose identity this is.
OWN_BIOS = 'cd215066ed98c9c7877eaab617dec2af118ef8478659f98790d033d105aaad42'
# A button of player 1 with no credit, near the end: the game writes its memory only once somebody played.
FRAMES, PRESS = 2400, '0 00 00 0 0\n2300 80 00 0 0\n2308 00 00 0 0\n'
LIMIT = 240


def checksum(memory: bytes) -> int:
    value = 14695981039346656037
    for byte in memory:
        value = ((value ^ byte) * 1099511628211) & 0xFFFFFFFFFFFFFFFF
    return value


def packed(identity: str, memory: bytes) -> bytes:
    word = lambda value: value.to_bytes(4, 'little')
    head = MAGIC + word(1) + word(3) + word(len(memory)) + word(0) + checksum(memory).to_bytes(8, 'little') + identity.encode('ascii')
    return (head + word(NVRAM) + word(CARD)).ljust(HEADER, b'\0') + memory


def memory_of(path: Path, identity: str) -> bytes | None:
    """The memory of a save file, None when it is missing, damaged or another game's."""
    try:
        data = path.read_bytes()
    except OSError:
        return None
    return data[HEADER:] if len(data) == HEADER + NVRAM + CARD and data == packed(identity, data[HEADER:]) else None


def own_identity(cart: str) -> str:
    """The name of the arcade save of a game made with the player's own BIOS (neogeo_build.state_config)."""
    return hashlib.sha256(json.dumps({'cart': cart, 'bios': OWN_BIOS, 'system': 'mvs', 'region': 'eu'}, sort_keys=True).encode()).hexdigest()


def save_path(folder: Path, identity: str) -> Path:
    return folder / 'datas' / 'saves' / f'NeoGeo-{identity}.rrsave'


def _run(executable: Path, folder: Path, identity: str, memory: bytes) -> bytes | None:
    """The memory a hidden run of the game leaves, started from `memory`."""
    from .conversion_common import spawn
    save = save_path(folder, identity)
    save.parent.mkdir(parents=True, exist_ok=True)
    save.write_bytes(packed(identity, memory))
    script = folder / 'press.inputs'
    script.write_text(PRESS, encoding='ascii', newline='\n')
    done = spawn([executable, '--headless', '--mvs', '--frames', FRAMES, '--persistent-memory', '--script', script,
                  '--report', folder / 'run.json'], cwd=folder, timeout=LIMIT, capture_output=True)
    return memory_of(save, identity) if done.returncode == 0 else None


def merged(old: bytes, new: bytes) -> bytes:
    memory = bytearray(new)
    memory[BLOCK] = old[BLOCK]
    memory[NVRAM:] = old[NVRAM:]
    return bytes(memory)


def take_over(folder: Path, executable: Path, report: dict) -> tuple[bool, str] | None:
    """After the delivery of `executable`, the game of `report`, in `folder`: whether its scores were carried over, and the line for the
    log. None when there was nothing to do. A save that cannot be shown safe is left out: the game starts fresh."""
    from .neogeo_home import family_identity
    from .neogeo_neofree import FAMILY
    cart = (report.get('prepared_cartridge') or {}).get('sha256')
    if (report.get('bios') or {}).get('family') != FAMILY or not cart:
        return None
    identity = family_identity(cart, FAMILY)
    target = save_path(folder, identity)
    old = memory_of(save_path(folder, own_identity(cart)), own_identity(cart))
    if old is None or target.exists():
        return None
    refused = False, 'the scores made with your own BIOS could not be carried over: the game starts fresh, and their save stays as it was.'
    with tempfile.TemporaryDirectory(prefix='neofree-save-') as scratch:
        room = Path(scratch)
        binary = room / ('game.exe' if os.name == 'nt' else 'game')
        shutil.copy2(executable, binary)
        fresh = _run(binary, room, identity, bytes(NVRAM + CARD))
        if fresh is None or not any(fresh[:NVRAM]):
            return refused
        memory = merged(old, fresh)
        after = _run(binary, room, identity, memory)
        if after is None or after[NVRAM:] != old[NVRAM:]:
            return refused
    target.parent.mkdir(parents=True, exist_ok=True)
    staged = target.with_name(target.name + '.new')
    staged.write_bytes(packed(identity, memory))
    try:
        os.link(staged, target)                 # never over a save written meanwhile
    except FileExistsError:
        return None
    except OSError:                             # a drive without hard links
        if target.exists():
            return None
        os.replace(staged, target)
    finally:
        staged.unlink(missing_ok=True)
    return True, 'the scores and the memory card made with your own BIOS were carried over (the settings of its menu were not).'
