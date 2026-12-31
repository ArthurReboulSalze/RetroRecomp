"""Sega Saturn BIOS: the player's own file, read in place and checked by its SHA-256.

MPR-17933 (North America, BIOS 1.01) starts the North American discs: the engine's direct boot knows that image's layout. The Japanese
BIOS 1.00 and 1.01 start the Japanese discs, through the firmware's own boot with the console's area code set to Japan (patches 24 and
26). Any other file is refused with a sentence that names the BIOS that work (`i18n` key `saturn_bios_needed`, translated at display time);
a Japanese disc without a Japanese BIOS is refused with `saturn_bios_japan`.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

BIOS_BYTES = 512 * 1024
MPR_17933 = '96e106f740ab448cf89f0dd49dfbac7fe5391cb6bd6e14ad5e3061c13330266f'
JAPAN_100 = 'ae4058627bb5db9be6d8d83c6be95a4aa981acc8a89042e517e73317886c8bc2'      # header JBTR_1.00D1940921
JAPAN_101 = 'dcfef4b99605f872b6c3b6d05c045385cdea3d1b702906a0ed930df7bcb7deac'      # header JBTR_1.0191941228
SUPPORTED = {MPR_17933: 'MPR-17933 (North America, BIOS 1.01)', JAPAN_101: 'Japan, BIOS 1.01', JAPAN_100: 'Japan, BIOS 1.00'}
# The zone each BIOS starts discs of: the area symbol of a disc's header (saturn_disc.AREAS).
ZONES = {MPR_17933: 'U', JAPAN_101: 'J', JAPAN_100: 'J'}
# The refusals, word for word the English of `saturn_bios_needed` and `saturn_bios_japan` in retrorecomp/interface_strings/strings_machines.py (translated from these texts).
NEEDED = ('This BIOS cannot start Saturn games yet. Use MPR-17933, the North American BIOS 1.01, or the Japanese BIOS 1.00 or 1.01 '
          '(a 512 KiB file).')
JAPAN = 'This Japanese disc needs a Japanese Saturn BIOS, 1.00 or 1.01 (a 512 KiB file).'


class SaturnBiosError(ValueError):
    """A file that is not a BIOS the Saturn conversion can use."""


def identify(path) -> tuple[str, str] | None:
    """(name, SHA-256) of a supported BIOS, else None. Reads only a file of the BIOS's size."""
    path = Path(path)
    try:
        if not path.is_file() or path.stat().st_size != BIOS_BYTES:
            return None
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None
    name = SUPPORTED.get(digest)
    return (name, digest) if name else None


def find(value, areas: str | None = None) -> tuple[Path, str, str]:
    """The supported BIOS of a file or a folder: (path, name, SHA-256). With a disc's area symbols, the BIOS of one of its zones, in the
    order of `ZONES` (North America first: its direct boot is the engine's default). A refusal names the BIOS that works."""
    path = Path(value)
    candidates = sorted(p for p in path.iterdir() if p.is_file()) if path.is_dir() else [path]
    found = [(candidate, *match) for candidate in candidates for match in [identify(candidate)] if match]
    order = list(SUPPORTED)                 # the newer BIOS of a zone first (Japan 1.01 before 1.00)
    found.sort(key=lambda item: order.index(item[2]) if item[2] in order else len(order))
    for zone in dict.fromkeys(ZONES.values()):
        for candidate, name, digest in found:
            if ZONES.get(digest, 'U') == zone and (areas is None or zone in areas):
                return candidate, name, digest
    if found and areas is not None and 'J' in areas:
        raise SaturnBiosError(f'{path.name}: {JAPAN}')
    raise SaturnBiosError(f'{path.name}: {NEEDED}')


def bios_identity(value, areas: str | None = None) -> str:
    """What a game's identity holds of the BIOS: its SHA-256 when it is supported, never the path it was read from. `areas`: the disc's, so
    that a folder with a BIOS of each zone names the one its conversion takes (`find`)."""
    if not value:
        return ''
    try:
        return find(value, areas)[2]
    except (SaturnBiosError, OSError):
        return 'unsupported'
