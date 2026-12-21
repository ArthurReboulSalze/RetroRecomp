"""A romset without its key file, for a game rebuilt from its own export: what its encrypted processor executes, taken from that export (1.15.7).

An exported game of an encrypted board holds the images its processor executes, decrypted at its conversion with the key file of the player's
romset: the CPS-2's opcode view, the FD1094's image of each state and their table, the FD1089's and the MC-8123's two views. It never holds the
key. So a reconversion from the export alone (rom_from_export) gives the converter those images instead of the key:

* the romset it rebuilds holds every file the game gives back, proved by the catalogue's checksums, and a stand-in for each file it cannot give
  back: the key (a few bytes that say « no key here », never a key), and on the FD1089 and MC-8123 boards the encrypted program, whose bytes the
  processor never reads but through its images;
* `claimed` gives the machine's reader that romset with the stand-ins' checksums, under the identity the game recorded (the identity of the
  original covers the key's own checksum, which nothing outside the player's file knows);
* `answer` gives the decryption, asked with a stand-in key, the images the game holds, exactly the bytes it gave the first conversion: the
  export they come from is proved to be the very file that conversion published (its receipt, or the program it replayed).

Everything lives in this process only, for the time of one conversion, and goes with its scratch folder (`forget`). A romset with its key file is
read and decrypted as before: no stand-in key, no answer.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import hashlib
import json
import os
import threading
import zlib

MARK = b'Retro-Recomp: this is no key, the export gives what the processor executes\0'


@dataclass(frozen=True)
class Taken:
    identity: str                           # the game's recorded identity
    stand_ins: dict                         # {file name: bytes} put in the romset in place of what the game cannot give back
    answers: dict                           # {(kind, address, bytes of the program): what the decryption answers}
    keys: tuple = ()                        # the names of the stand-ins of key files


_LOCK = threading.Lock()
_TAKEN: dict[str, Taken] = {}               # by the rebuilt romset's path
_ANSWERS: dict[bytes, dict] = {}            # by stand-in key


def _key(path) -> str:
    return os.path.normcase(os.path.realpath(path))


def stand_in_key(identity: str, size: int) -> bytes:
    """The bytes put in place of a key file of `size` bytes: no key (a CPS-2 key's constant words are wrong in it), the same for one game."""
    digest = hashlib.sha256(MARK + identity.encode('ascii')).digest()
    return (digest + MARK + digest)[:size].ljust(size, b'\0') if size > 32 else digest[:size]


def register(path, taken: Taken) -> None:
    with _LOCK:
        _TAKEN[_key(path)] = taken
        for name in taken.keys:
            _ANSWERS[taken.stand_ins[name]] = taken.answers


def forget(folder) -> None:
    """Drop what was registered for the romsets under a scratch folder that is being removed."""
    prefix = _key(folder) + os.sep
    with _LOCK:
        for path in [path for path in _TAKEN if path.startswith(prefix)]:
            taken = _TAKEN.pop(path)
            for name in taken.keys:
                if _ANSWERS.get(taken.stand_ins[name]) is taken.answers:
                    del _ANSWERS[taken.stand_ins[name]]


def claimed(path) -> Taken | None:
    """What was registered for this romset, when its bytes are still the ones claimed (recovered.py); None for every other file."""
    from . import recovered
    with _LOCK:
        taken = _TAKEN.get(_key(path))
    if taken is None or not recovered.has(path):
        return None
    with open(path, 'rb') as stream:
        claim = recovered.claimed(path, hashlib.file_digest(stream, 'sha256').hexdigest())
    return taken if claim is not None and claim.identity == taken.identity else None


def answer(key: bytes, kind: str, address: int, size: int) -> bytes | None:
    """What the decryption of `kind` answers for a program of `size` bytes read at `address`, when `key` is a stand-in; None for a real key."""
    with _LOCK:
        answers = _ANSWERS.get(bytes(key))
    if answers is None:
        return None
    found = answers.get((kind, address, size))
    if found is None:                   # a stand-in is no key: decrypting with it would give garbage under the game's identity
        raise ValueError(f'The game holds no {kind} image for a program of {size} bytes at {address:#x}: its original is needed.')
    return found


def games(taken: Taken, row: dict) -> list[dict]:
    """The catalogue's row of the set with the stand-ins' checksums, for the reader: the other files are checked as always."""
    row = json.loads(json.dumps(row))
    for region in row['regions']:
        for load in region['loads']:
            data = taken.stand_ins.get(load.get('name'))
            if data is not None:
                load.update(crc32=zlib.crc32(data), sha1=hashlib.sha1(data).hexdigest())
    return [row]


def read(path, games_given, set_name, by_set, read_set):
    """A machine reader's set: `read_set(games, set_name)` as always, or, for a claimed romset, with the stand-ins and under the recorded identity."""
    taken = claimed(path)
    if taken is None:
        return read_set(games_given, set_name)
    name = set_name or os.path.splitext(os.path.basename(path))[0]
    found = read_set(games(taken, by_set()[name]), name)
    return replace(found, sha256=taken.identity)
