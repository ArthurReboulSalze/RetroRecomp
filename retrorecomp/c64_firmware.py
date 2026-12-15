"""The Commodore 64 firmware the player gives: the KERNAL (8 KiB), BASIC (8 KiB), the character ROM (4 KiB) and the 1541 drive ROM
(16 KiB). MIT. None is shipped; the converter accepts the images whose SHA-1 is in the tables below, and the « Find firmware in a
folder » search (retrorecomp/firmware_search.py) asks the same tables. A file is recognised by its size and SHA-1, never by its name.

Rules:
* KERNAL 901227-03, BASIC 901226-01 and character ROM 901225-01 (rank 0) are the machine modelled. The Danish character ROM (V3)
  is named but national: some letters differ from 901225-01, its label says so and it ranks after the standard one.
* The 1541 DOS ROM is one 16 KiB file (355640-01 = 325302-01 + 901229-05, rank 0; the 1541-II 251968-03, rank 1) or its two 8 KiB
  halves (325302-01 for $C000, 901229-05 for $E000). Given one half, the other is found by content among the 8 KiB files of the
  same folder and the two are joined, the $C000 half first. `data` is always the whole 16 KiB.
* The C64C ROM 251913-01 is BASIC then KERNAL in one 16 KiB file: it is recognised when its first half is the BASIC above and its
  second half the KERNAL above, and it answers both 'c64_basic' and 'c64_kernal' (`identify_all`); each answer's `data` is its half.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import hashlib
from pathlib import Path

HALF_BYTES = 0x2000
DRIVE_BYTES = 0x4000
SIZES = (0x2000, 0x1000, 0x4000)
NEIGHBOURS = 64                  # the 8 KiB files of a folder tried as the other half, at most
OPTIONS = ('c64_kernal', 'c64_basic', 'c64_chars', 'c64_drive')

# SHA-1 -> (option, label, rank)
DIGESTS = {
    '1d503e56df85a62fee696e7618dc5b4e781df1bb': ('c64_kernal', 'C64 KERNAL 901227-03', 0),
    '79015323128650c742a3694c9429aa91f355905e': ('c64_basic', 'C64 BASIC 901226-01', 0),
    'adc7c31e18c7c7413d54802ef2f4193da14711aa': ('c64_chars', 'C64 character ROM 901225-01', 0),
    '41b2ee311b022980144cf8abbf74c00494f34265': ('c64_chars', 'C64 character ROM, Danish V3 (national: some letters differ)', 1),
    'ab16f56989b27d89babe5f89c5a8cb3da71a82f0': ('c64_drive', '1541 DOS ROM 355640-01 (325302-01 + 901229-05)', 0),
    'd3b78c3dbac55f5199f33f3fe0036439811f7fb3': ('c64_drive', '1541-II DOS ROM 251968-03', 1),
}
# SHA-1 -> (label, position): the two 8 KiB halves of the 1541 DOS ROM, 0 for $C000 and 1 for $E000
HALVES = {
    '8e0547430135ba462525c224e76356bd3d430f11': ('325302-01 ($C000)', 0),
    'f5d60777440829e46dc91285e662ba072acd2d8b': ('901229-05 ($E000)', 1),
}
NATIONAL = ('c64_chars', 1)      # (option, rank) of the national character ROMs


@dataclass(frozen=True)
class Firmware:
    option: str
    label: str
    rank: int
    sha256: str
    data: bytes

    @property
    def national(self) -> bool:
        return (self.option, self.rank) == NATIONAL


def _firmware(data: bytes, option: str, label: str, rank: int) -> Firmware:
    return Firmware(option, label, rank, hashlib.sha256(data).hexdigest(), data)


@lru_cache(maxsize=8)
def _folder_halves(folder: str, stamp: int) -> tuple:
    """The 8 KiB files of a folder and their bytes (`stamp`: its modification time, so a changed folder is read again)."""
    found = []
    try:
        for entry in sorted(Path(folder).iterdir(), key=lambda p: p.name.lower()):
            try:
                if entry.is_file() and entry.stat().st_size == HALF_BYTES:
                    found.append((entry, entry.read_bytes()))
            except OSError:
                continue
    except OSError:
        return ()
    return tuple(found)


def _neighbours(path: Path) -> list:
    try:
        stamp = path.parent.stat().st_mtime_ns
    except OSError:
        return []
    return [(other, data) for other, data in _folder_halves(str(path.parent), stamp) if other != path][:NEIGHBOURS]


def _joined_halves(path: Path, data: bytes, position: int, label: str) -> Firmware | None:
    """The 1541 DOS ROM whose half is the file `data` and whose other half is an 8 KiB file beside it."""
    for other, second in _neighbours(path):
        found = HALVES.get(hashlib.sha1(second).hexdigest())
        if found is None or found[1] == position:
            continue
        whole = data + second if position == 0 else second + data
        known = DIGESTS.get(hashlib.sha1(whole).hexdigest())
        option, name, rank = known if known is not None and known[0] == 'c64_drive' else ('c64_drive', '1541 DOS ROM', 0)
        return _firmware(whole, option, f'{name}: two files ({path.name}, {other.name})', rank)
    return None


def _c64c(data: bytes) -> list[Firmware]:
    """BASIC then KERNAL in one 16 KiB file (251913-01): the two halves, each answering its own option."""
    basic = DIGESTS.get(hashlib.sha1(data[:HALF_BYTES]).hexdigest())
    kernal = DIGESTS.get(hashlib.sha1(data[HALF_BYTES:]).hexdigest())
    if basic is None or kernal is None or basic[0] != 'c64_basic' or kernal[0] != 'c64_kernal':
        return []
    return [_firmware(data[HALF_BYTES:], kernal[0], f'{kernal[1]} (second half of a 16 KiB C64C ROM 251913-01)', kernal[2]),
            _firmware(data[:HALF_BYTES], basic[0], f'{basic[1]} (first half of a 16 KiB C64C ROM 251913-01)', basic[2])]


def identify_all(path) -> list[Firmware]:
    """What a file is, by its size and SHA-1: one firmware, two for a C64C ROM (KERNAL and BASIC), none for a file that is not in
    the tables (such a file is never used)."""
    path = Path(path)
    try:
        if path.stat().st_size not in SIZES:
            return []
        data = path.read_bytes()
    except OSError:
        return []
    digest = hashlib.sha1(data).hexdigest()
    known = DIGESTS.get(digest)
    if known is not None:
        return [_firmware(data, *known)]
    if len(data) == DRIVE_BYTES:
        return _c64c(data)
    half = HALVES.get(digest)
    if len(data) == HALF_BYTES and half is not None:
        joined = _joined_halves(path, data, half[1], half[0])
        return [joined] if joined is not None else []
    return []


def identify(path) -> Firmware | None:
    """The first firmware a file is (see `identify_all`), or None."""
    found = identify_all(path)
    return found[0] if found else None


WHAT = {
    'c64_kernal': 'the C64 KERNAL ROM (8 KiB, 901227-03, or a C64C 16 KiB ROM holding BASIC and KERNAL)',
    'c64_basic': 'the C64 BASIC ROM (8 KiB, 901226-01, or a C64C 16 KiB ROM holding BASIC and KERNAL)',
    'c64_chars': 'the C64 character ROM (4 KiB, 901225-01)',
    'c64_drive': 'the 1541 drive ROM (16 KiB, or its two 8 KiB halves in one folder)',
}


def own_firmware(option: str, path) -> Firmware:
    """The player's file for `option` ('c64_kernal', 'c64_basic', 'c64_chars' or 'c64_drive'), checked; ValueError otherwise."""
    if option not in WHAT:
        raise ValueError(f'{option} is not a Commodore 64 firmware option.')
    if not path:
        raise ValueError(f'The Commodore 64 needs your own {WHAT[option][4:]} (Options, Commodore 64).')
    found = identify_all(path)
    for firmware in found:
        if firmware.option == option:
            return firmware
    name = Path(path).name
    if found:
        raise ValueError(f'{name} is the {found[0].label}, not {WHAT[option]}.')
    raise ValueError(f'{name} is not {WHAT[option]} this converter knows.')


def firmware_set(source) -> dict[str, Firmware]:
    """The four firmware of one machine: {option: Firmware} in the order of OPTIONS. `source` is a dict {option: path} (the
    player's fields; a national character ROM is accepted when given) or a folder (the best-ranked file of each option, no
    national one). ValueError naming every one that is missing or wrong."""
    if isinstance(source, dict):
        paths = {option: source.get(option) for option in OPTIONS}
        found = {}
        problems = []
        for option, path in paths.items():
            try:
                found[option] = own_firmware(option, path)
            except ValueError as error:
                problems.append(str(error))
        if problems:
            raise ValueError(' '.join(problems))
        return found
    folder = Path(source)
    best: dict[str, Firmware] = {}
    try:
        files = sorted((entry for entry in folder.iterdir() if entry.is_file()), key=lambda p: p.name.lower())[:512]
    except OSError as error:
        raise ValueError(f'{folder.name}: cannot be read ({error.strerror or error}).') from None
    for entry in files:
        for firmware in identify_all(entry):
            if not firmware.national and (firmware.option not in best or firmware.rank < best[firmware.option].rank):
                best[firmware.option] = firmware
    missing = [WHAT[option] for option in OPTIONS if option not in best]
    if missing:
        raise ValueError(f'{folder.name} lacks ' + '; '.join(f'{what}' for what in missing) + '.')
    return {option: best[option] for option in OPTIONS}
