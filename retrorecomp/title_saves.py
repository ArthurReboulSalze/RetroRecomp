"""The newest save follows the player when a game's core or title changes (Arthur, 2 January 2027).

A game that names its save after its title and its dump (`datas/saves/<title>-<the dump's first 12 hex digits>…`) finds none, or an older one,
when the same dump is made again under another title; and the PlayStation's two cores keep their cards apart. At a conversion, with the game
closed (batch._Conversion.carry_saves, once for each core and title: `SAVED_AS`), the newest save this dump has is copied where the new game
looks for it (`follow`):
- only a save that is whole and holds something is taken: PSXRecomp makes an empty card at its first start, and a blank memory is no save;
- one that is there already is first renamed beside itself, `<its name>.<its date>.old`: nothing is deleted or written over, and no game reads
  that name; the one that was copied stays where it is;
- two saves of the same date, or one that says none or cannot be read: nothing moves;
- one line of the log says which save the game goes on with and where the other is.

`NAMED`: for each machine with several cores (machine_cores.CORES), read in its games' native code, the spelling of the title and the files:
- Master System, Game Gear: cart_save.c, RR16_STATE_NAME = the title's slug (sega8_conversion.py);
- PlayStation: psx_main.c and psxr_main.c, the title as a file name without its extension (psx_build.state_config, psxr_window.stage), a folder
  for each core (psxr_cards.PLACES), and the player's choice of ports, a setting: copied where there is none;
- CD32, CDTV: cart_save.c, the same spelling (amiga_cd32_build.state_config), one file for both cores;
- Amiga 500, Amiga 1200: nothing, their folder is named after the dump alone (amiga_player.c); amiga_same_game.carry_saves does as much for
  another archive of the same install, with the whole folder.
Quick states are left: they are their build's, and another core refuses them.

A judge module: it copies the player's own files; it puts nothing into a game (stamp_inputs.JUDGE_MODULES).
"""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import shutil
import time

from .psxr_cards import PLACES

# In the game's report: the core and the title whose saves were looked at last. Another one, or none: they are at the next conversion.
SAVED_AS = 'saves_named'
SLUG, FILE_NAME = 'slug', 'file name'


def _card(data: bytes, identity: str) -> bool:
    from .psx_cards import saves
    return bool(saves(data))


def _memory(data: bytes, identity: str) -> bool:
    """A file of cart_save.c: version, size, the dump and the sum of the memory are right, and the memory is not one byte repeated. The sum is at
    offset 32 for a machine with identity words, 16 without."""
    from .conversion_gates import CART_SAVE_HEADER, fnv64
    header, memory = data[:CART_SAVE_HEADER], data[CART_SAVE_HEADER:]
    if (len(header) != CART_SAVE_HEADER or int.from_bytes(header[8:12], 'little') != 1 or int.from_bytes(header[12:16], 'little') != len(memory)
            or header[40:104] != identity.encode('ascii') or len(set(memory)) < 2):
        return False
    return fnv64(memory).to_bytes(8, 'little') in (header[16:24], header[32:40])


@dataclass(frozen=True)
class Named:
    spelling: str
    places: dict                # the folder of each core; '' : the same for all
    suffix: str
    holds: object               # (bytes, the dump's SHA-256) -> whether it is whole and not empty
    settings: tuple = ()        # (folder, suffix) of what is copied only where there is none


DISC = Named(FILE_NAME, {'': Path('datas/saves')}, '.rrsram', _memory)
SEGA8 = Named(SLUG, {'': Path('datas/saves')}, '.rrsram', _memory)
NAMED = {'sms': SEGA8, 'gg': SEGA8, 'cd32': DISC, 'cdtv': DISC, 'amiga': None, 'a1200': None,
         'psx': Named(FILE_NAME, PLACES, '.mcr', _card, ((Path('datas/ports'), '.cfg'),))}


def stem(system: str, title: str) -> str:
    """The title as this machine's games write it in the name of a save."""
    from .core import executable_name, slug
    if NAMED[system].spelling == SLUG:
        return slug(title)
    name = executable_name(title)
    return Path(name).stem if os.name == 'nt' else name


def follow(system: str, folder: Path, title: str, identity: str, core: str) -> list[str]:
    """Give the game now made under `title` with `core`, in the games folder `folder`, the newest save of its dump (see the module's text). The
    lines for the log. OSError: what was there is still there, under its name or its dated one, and the next conversion looks again."""
    named, folder = NAMED.get(system), Path(folder)
    if not named:
        return []
    name = stem(system, title)
    for place, suffix in named.settings:
        wanted = folder / place / f'{name}-{identity[:12]}{suffix}'
        found = [path for path in _of_dump(wanted.parent, identity, suffix) if path != wanted]
        if found and not wanted.exists():
            copy_new(max(found, key=lambda path: path.stat().st_mtime_ns), wanted)
    wanted = folder / named.places.get(core, named.places.get('')) / f'{name}-{identity[:12]}{named.suffix}'
    files = [path for place in dict.fromkeys(named.places.values()) for path in _of_dump(folder / place, identity, named.suffix)]
    said = newest({path: _read(path) for path in files}, wanted, folder, lambda data: named.holds(data, identity), copy_new)
    return [said] if said else []


def _of_dump(folder: Path, identity: str, suffix: str) -> list[Path]:
    try:
        return sorted(path for path in folder.iterdir() if path.name.endswith(f'-{identity[:12]}{suffix}') and path.is_file()
                      and not path.is_symlink())
    except OSError:
        return []


def _read(path: Path):
    """(its date, its bytes), None when it says neither."""
    try:
        when = path.stat().st_mtime_ns
        return (when, path.read_bytes()) if when > 0 else None
    except OSError:
        return None


def newest(saves: dict, wanted: Path, folder: Path, holds, copy) -> str:
    """The one rule, for a file or a folder of saves: `saves`: {its path: (its date, its content), None when unreadable}, `wanted`: where the game
    looks. The sentence for the log, '' when there is nothing to do nor to say."""
    where = lambda path: path.relative_to(folder).as_posix()
    here = saves.get(wanted)
    others = {path: found for path, found in saves.items() if path != wanted and (found is None or holds(found[1]))}
    there = here is not None and holds(here[1])
    others = {path: found for path, found in others.items() if found is None or not there or found[1] != here[1]}
    if not others:
        return ''
    stays = 'the game goes on with ' + where(wanted) if os.path.lexists(wanted) else 'the game starts with no save'
    if None in others.values() or os.path.lexists(wanted) and here is None:
        return f'its saves do not all say their date: none is moved; {stays}, the others stay in {", ".join(map(where, others))}.'
    best = max(others, key=lambda path: others[path][0])
    rivals = [found for path, found in (*others.items(), *([(wanted, here)] if there else ())) if found[0] == others[best][0]]
    if any(found[1] != others[best][1] for found in rivals):
        return f'two of its saves have the same date: none is moved; {stays}, the others stay in {", ".join(map(where, others))}.'
    if there and here[0] > others[best][0]:
        return f'{stays}, its newest save; the other stays in {", ".join(map(where, others))}.'
    aside = ''
    if here is not None:
        old = dated(wanted, here[0])
        os.rename(wanted, old)
        aside = f'; the one that was there is now {where(old)}'
    if not copy(best, wanted):
        raise FileExistsError(wanted)
    return f'the game goes on with its newest save, {where(wanted)}, a copy of {where(best)}, which stays{aside}.'


def dated(path: Path, when: int) -> Path:
    """`<name>.<date>.old` beside it, a name nothing has."""
    date, number = time.strftime('%Y-%m-%d_%H-%M-%S', time.localtime(when / 1e9)), 1
    while os.path.lexists(aside := path.with_name(f'{path.name}.{date}{f"-{number}" if number > 1 else ""}.old')):
        number += 1
    return aside


def copy_new(source: Path, wanted: Path) -> bool:
    """`source` copied whole, with its date, under the name `wanted`, never over a file: False when one is there."""
    from .psxr_cards import _name
    wanted.parent.mkdir(parents=True, exist_ok=True)
    part = wanted.with_name(wanted.name + '.part')          # no game reads that name: a copy that stops half way is no save
    try:
        part.write_bytes(source.read_bytes())
        shutil.copystat(source, part)
        _name(part, wanted)
        return True
    except FileExistsError:
        return False
    finally:
        part.unlink(missing_ok=True)
