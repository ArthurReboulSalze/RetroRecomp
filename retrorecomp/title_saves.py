"""The saves of a game whose title changed (2 January 2027): a game that names its save after its title and its dump (`datas/saves/<title>-<the
dump's first 12 hex digits>…`) finds none when the same dump is made again under another title (a file renamed, then converted with another
core in the place of the first: one_version.py). The newest one its dump has is copied under the new name, never over a file; the first stays.

`NAMED`: for each machine with several cores (machine_cores.CORES), read in its games' native code, the spelling of the title and the files:
- Master System, Game Gear: cart_save.c, RR16_STATE_NAME = the title's slug (sega8_conversion.py);
- PlayStation: psx_main.c and psxr_main.c, the title as a file name without its extension (psx_build.state_config, psxr_window.stage), each
  core with a folder of its own (psxr_cards.py copies from one to the other, once this is done), and the player's choice of ports;
- CD32, CDTV: cart_save.c, the same spelling (amiga_cd32_build.state_config), one file for both cores;
- Amiga 500, Amiga 1200: nothing, their folder is named after the dump alone (amiga_player.c).
Quick states are left: they are their build's, and another core refuses them.

A judge module: it copies the player's own files; it puts nothing into a game (stamp_inputs.JUDGE_MODULES).
"""
from __future__ import annotations

import os
from pathlib import Path
import shutil

SLUG, FILE_NAME = 'slug', 'file name'
DISC = (FILE_NAME, (('datas/saves', '.rrsram'),))
SEGA8 = (SLUG, (('datas/saves', '.rrsram'),))
NAMED = {'sms': SEGA8, 'gg': SEGA8, 'cd32': DISC, 'cdtv': DISC, 'amiga': None, 'a1200': None,
         'psx': (FILE_NAME, (('datas/saves', '.mcr'), ('datas/psxrecomp/saves', '.mcr'), ('datas/ports', '.cfg')))}


def stem(system: str, title: str) -> str:
    """The title as this machine's games write it in the name of a save."""
    from .core import executable_name, slug
    if NAMED[system][0] == SLUG:
        return slug(title)
    name = executable_name(title)
    return Path(name).stem if os.name == 'nt' else name


def follow(system: str, folder: Path, title: str, identity: str) -> list[str]:
    """Copy the saves this dump has under another title for the game now made under `title`, in the games folder `folder`, where it has none.
    The lines for the log. OSError: nothing was written under the new name."""
    if not NAMED.get(system):
        return []
    said, folder = [], Path(folder)
    for place, suffix in NAMED[system][1]:
        tail = f'-{identity[:12]}{suffix}'
        wanted = folder / place / (stem(system, title) + tail)
        if wanted.exists() or not wanted.parent.is_dir():
            continue
        found = [path for path in wanted.parent.iterdir() if path.name.endswith(tail) and path.is_file()]
        if found:
            newest = max(found, key=lambda path: path.stat().st_mtime_ns)
            if copy_new(newest, wanted):
                said.append(f'its save was named after its former title: {newest.relative_to(folder).as_posix()} was copied as {wanted.name}; '
                            'the first stays.')
    return said


def copy_new(source: Path, wanted: Path) -> bool:
    """`source` copied whole under the name `wanted`, never over a file: False when one is there."""
    from .psxr_cards import _name
    part = wanted.with_name(wanted.name + '.part')          # no game reads that name
    try:
        shutil.copy2(source, part)
        _name(part, wanted)
        return True
    except FileExistsError:
        return False
    finally:
        part.unlink(missing_ok=True)
