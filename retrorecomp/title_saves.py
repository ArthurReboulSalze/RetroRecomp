"""The newest save follows the player when a game's core or title changes (Arthur, 2 January 2027).

A game that names its save after its title and its dump (`datas/saves/<title>-<the dump's first 12 hex digits>…`) finds none, or an older one,
when the same dump is made again under another title; and the PlayStation's two cores keep their cards apart. At a conversion, with the game
closed (batch._Conversion.carry_saves, once for each core and title: `SAVED_AS`), the newest save this dump has is copied where the new game
looks for it (`follow`):
- only a save that is whole and holds something is taken: PSXRecomp makes an empty card at its first start, and a blank memory is no save;
- it is copied whole under a temporary name first; then the one that is there is renamed beside itself, `<its name>.<its date>.old`, and the copy
  takes its place; if that fails, the first gets its name back. Nothing is deleted or written over, and the one that was copied stays;
- when nothing says which of two is the newest (the same date, none, one to come), the one under the game's name stays as it is and the other
  where it is;
- when one cannot be read now, nothing is done and the work is not ended (`NotNow`): the next conversion looks again;
- one line of the log names both.

**« Resume last session ».** A last session holds the save of its time and writes it back when it is loaded. The kit (rrhk_resume.inc,
resume_save_moved) loads one without a mark, and sets one aside, with its date, when the mark beside it (`<last>.save`) is empty. Only the Master
System and the Game Gear may leave one without a mark: `Named.session` is theirs, and an empty mark is written beside a session older than the
save the game goes on with. The PlayStation has no last session on either core; the Amigas, the CD32 and the CDTV always leave a mark of the saves
they knew (`RrhkMachine.resume_save`), which another save no longer matches.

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

from .psxr_cards import PLACES, _name

# In the game's report: the core and the title whose saves were looked at last. Another one, or none: they are at the next conversion.
SAVED_AS = 'saves_named'
SLUG, FILE_NAME = 'slug', 'file name'
DAY = 86_400 * 10**9            # a date later than now by more is no date


class NotNow(OSError):
    """A save could not be read: nothing was touched, and it is looked at again at the next conversion. Its text is the line for the log."""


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
    session: str = ''           # the last session of a game that may leave it without a mark, by the title and the dump


DISC = Named(FILE_NAME, {'': Path('datas/saves')}, '.rrsram', _memory)
SEGA8 = Named(SLUG, {'': Path('datas/saves')}, '.rrsram', _memory, session='datas/games/{name}-{dump}/{name}-quicksave.state.last')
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
    lines for the log. OSError: what was there is still there, and the next conversion looks again (`NotNow` has the line for it)."""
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
    session = folder / named.session.format(name=name, dump=identity[:12]) if named.session else None
    said = newest({path: _read(path) for path in files}, wanted, folder, lambda data: named.holds(data, identity), _copy,
                  lambda when: _past(session, when))
    return [said] if said else []


def _of_dump(folder: Path, identity: str, suffix: str) -> list[Path]:
    try:
        return sorted(path for path in folder.iterdir() if path.name.endswith(f'-{identity[:12]}{suffix}') and path.is_file()
                      and not path.is_symlink())
    except OSError:
        return []


def date_of(path: Path) -> int | None:
    """When a save was written, None when its date says nothing. OSError when it cannot be asked."""
    when = path.stat().st_mtime_ns
    return when if 0 < when <= time.time_ns() + DAY else None


def _read(path: Path):
    """(its date, its bytes), None when it cannot be read now."""
    try:
        return date_of(path), path.read_bytes()
    except OSError:
        return None


def _past(session: Path | None, when: int | None) -> None:
    """The kit sets this last session aside at the next start when it is older than the save (`when`; None: another save is being brought)."""
    if session is not None and session.is_file() and (when is None or session.stat().st_mtime_ns < when):
        session.with_name(session.name + '.save').write_bytes(b'')


def newest(saves: dict, wanted: Path, folder: Path, holds, copy, past=lambda when: None) -> str:
    """The one rule, for a file or a folder of saves. `saves`: {its path: (its date or None, its content), None when it cannot be read now};
    `wanted`: where the game looks; `holds`: whether a content is whole and not empty; `copy`: (source, temporary name); `past`: told which save the
    game goes on with. The sentence for the log, '' when there is nothing to do nor to say."""
    where = lambda paths: ', '.join(path.relative_to(folder).as_posix() for path in paths)
    held = [path for path, found in saves.items() if found is None]
    if held:
        raise NotNow(f'{where(held)} cannot be read now: no save is moved; the next conversion looks again.')
    here = saves.get(wanted)
    there = here is not None and holds(here[1])
    others = {path: found for path, found in saves.items() if path != wanted and holds(found[1]) and not (there and found[1] == here[1])}
    if not others:
        if there and here[0] is not None:
            past(here[0])
        return ''
    best = max(others, key=lambda path: others[path][0] or 0)
    rivals = [found for found in (*others.values(), *([here] if there else ())) if found[1] != others[best][1]]
    if rivals and (others[best][0] is None or any(found[0] in (None, others[best][0]) for found in rivals)):
        goes_on = f'the game goes on with {where([wanted])}' if here is not None else 'the game starts with no save'
        return f'nothing says which of its saves is the newest (the same date, or one that cannot be right): none is moved; {goes_on}, {where(others)} stays.'
    if there and here[0] > others[best][0]:
        past(here[0])
        return f'the game goes on with {where([wanted])}, its newest save; the other stays in {where(others)}.'
    part, old = wanted.with_name(wanted.name + '.part'), None           # no game reads that name
    wanted.parent.mkdir(parents=True, exist_ok=True)
    try:
        copy(best, part)
        past(None)
        if here is not None:
            old = dated(wanted, here[0])
            os.rename(wanted, old)
        try:
            _name(part, wanted)
        except OSError:
            if old is not None and not os.path.lexists(wanted):
                os.rename(old, wanted)
            raise
    finally:
        _discard(part)
    aside = f'; the one that was there is now {where([old])}' if old is not None else ''
    return f'the game goes on with its newest save, {where([wanted])}, a copy of {where([best])}, which stays{aside}.'


def _discard(part: Path) -> None:
    if part.is_dir():
        shutil.rmtree(part, ignore_errors=True)
    else:
        part.unlink(missing_ok=True)


def dated(path: Path, when: int | None) -> Path:
    """`<name>.<date>.old` beside it, a name nothing has; the present date for one that has none."""
    date, number = time.strftime('%Y-%m-%d_%H-%M-%S', time.localtime(when / 1e9 if when else None)), 1
    while os.path.lexists(aside := path.with_name(f'{path.name}.{date}{f"-{number}" if number > 1 else ""}.old')):
        number += 1
    return aside


def _copy(source: Path, part: Path) -> None:
    part.write_bytes(source.read_bytes())
    shutil.copystat(source, part)


def copy_new(source: Path, wanted: Path) -> bool:
    """`source` copied whole, with its date, under the name `wanted`, never over a file: False when one is there."""
    wanted.parent.mkdir(parents=True, exist_ok=True)
    part = wanted.with_name(wanted.name + '.part')
    try:
        _copy(source, part)
        _name(part, wanted)
        return True
    except FileExistsError:
        return False
    finally:
        part.unlink(missing_ok=True)
