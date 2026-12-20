"""The firmware a game needs, taken back from its own exported game when the player's file is not on the PC (1.15.7, « comme pour les ROM »).

A converted game carries the firmware it was converted with, whole and as it was (the PlayStation, Mega-CD, PC Engine CD and CD-i BIOS, the Game Boy
Advance, ColecoVision, MSX and X68000 ROMs, the Commodore 64's four ROMs, the Amiga Kickstart, a player's TOS, the Neo Geo BIOS members; the QSound DSP's
whole dump is kept beside a game from 1.15.7 on, kept_original). At a reconversion, a firmware option that is empty, or names a file that is gone, is
given those bytes, written in the reconversion's scratch folder and used for that conversion only; nothing is written into the player's BIOS folder.

Each blob of the export is proved before it is used: the converter's own recogniser of the option (firmware_search.RECOGNISERS: the SHA-1 tables, the
Neo Geo members, the Kickstart's CRC-32...) must say it is that firmware, or, for a firmware nothing recognises by its digest (the MSX2+ kanji ROM, a
player's TOS), the game's report must have recorded its SHA-256. An option the player emptied on purpose (the free replacement, `bios_free`) is left
empty. A firmware the export holds but that cannot be proved is said: the game is then converted with the free replacement, and the queue says so.
No byte of a firmware is printed or logged. The Saturn keeps its BIOS beside the game, not in it: not here. An interface module: no stamp hashes it.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
from pathlib import Path

# The machines whose firmware the converter fetches by itself (pinned images): nothing to take back. The Saturn's BIOS is not in its exe.
SKIPPED = frozenset(('zxs', 'cpc', 'saturn'))
# Options whose recogniser cannot tell the firmware by its digest: taken back only when the report recorded the SHA-256 of those very bytes.
WEAK = frozenset(('msx2plus_kanji', 'atarist_tos'))
# Options that name a folder (the machine picks its image there).
FOLDERS = frozenset(('psx_bios', 'megacd_bios', 'amiga_kickstart', 'a1200_kickstart', 'atarist_tos'))
MSX = frozenset(('msx', 'msx2', 'msx2plus'))
QSOUND_KEPT = 'dl-1425.bin'


@dataclass
class Outcome:
    options: dict
    taken: list = field(default_factory=list)          # the options given a firmware of the export
    unproved: list = field(default_factory=list)       # the options left empty although the export holds something that may be their firmware


def _report_digests(value, found=None) -> set:
    """Every SHA-256 the report records (its firmware records among them)."""
    found = set() if found is None else found
    if isinstance(value, dict):
        for key, item in value.items():
            if key == 'sha256' and isinstance(item, str) and len(item) == 64:
                found.add(item)
            else:
                _report_digests(item, found)
    elif isinstance(value, list):
        for item in value:
            _report_digests(item, found)
    return found


def _blobs(game, scratch: Path) -> list[bytes]:
    """The resources of the game's program and what it keeps of its original. A game that holds a disc after its program is read up to it."""
    from . import cover_apply, kept_original, rom_from_export
    executable = Path(game.executable)
    held = None
    try:
        held = cover_apply.held_disc(executable)
    except (ValueError, OSError):
        held = None
    if held is not None:
        program = scratch / 'program.exe'
        program.write_bytes(held.program)
        executable = program
    _, resources = rom_from_export._program(executable)
    found = list(resources.values())
    try:
        found += list(kept_original.read(game.executable).values())
    except OSError:
        pass
    return found


def _candidates(system: str, blobs: list[bytes]):
    for data in blobs:
        yield data
        if system in MSX and len(data) > 0x8000:                # the MSX's ROMs one after the other: the main ROM, then 16 KiB ROMs
            yield data[:0x8000]
            for start in range(0x8000, len(data) - 0x3FFF, 0x4000):
                yield data[start:start + 0x4000]


def _recognised(option: str, path: Path) -> bool:
    from .firmware_search import RECOGNISERS
    check = RECOGNISERS[option].check
    if not check.accepts(path.stat().st_size, path.suffix.casefold()):
        return False
    try:
        return any(hit[0] == option for hit in check.identify(path))
    except Exception:                                           # a recogniser refuses a file by raising: not this firmware
        return False


def complete(game, options: dict, scratch, free=(), report: dict | None = None) -> Outcome:
    """`options` with each empty or missing firmware option of the game's machine given the firmware its export holds, proved (see above)."""
    from .systems import get_profile
    outcome = Outcome(dict(options))
    if game.system in SKIPPED:
        return outcome
    profile = get_profile(game.system)
    wanted = [key.name for key in profile.option_keys if key.kind == 'path' and key.name not in set(free or ())]
    wanted = [name for name in wanted if not (str(options.get(name) or '').strip() and Path(str(options[name])).expanduser().exists())]
    if not wanted:
        return outcome
    scratch = Path(scratch)
    scratch.mkdir(parents=True, exist_ok=True)
    try:
        blobs = _blobs(game, scratch)
    except Exception:
        return outcome
    recorded = _report_digests(report or {})
    used = set()
    for name in wanted:
        folder = scratch / name
        folder.mkdir(exist_ok=True)
        seen = False
        for data in _candidates(game.system, blobs):
            digest = hashlib.sha256(data).hexdigest()
            if digest in used:
                continue
            path = folder / (name + ('.zip' if data[:2] == b'PK' else '.bin'))
            path.write_bytes(data)
            known = _recognised(name, path)
            seen = seen or known
            if (known and name not in WEAK) or (digest in recorded and (known or name in WEAK)):
                outcome.options[name] = str(folder if name in FOLDERS else path)
                outcome.taken.append(name)
                used.add(digest)
                break
            path.unlink()
        else:
            if seen:
                outcome.unproved.append(name)
    return outcome
