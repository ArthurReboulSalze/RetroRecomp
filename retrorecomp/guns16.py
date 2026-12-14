"""Explicit 16-bit peripheral catalogue, separate from CPU qualification.

Hardware references and validation scope are in docs/GUNS_16BIT.md.
Names identify a peripheral, never authorize another cartridge's native code.
The games are data in gun_rows.py, which no stamp hashes: a game's own row is in its request.
"""
from dataclasses import dataclass
import re
from pathlib import Path
from zipfile import BadZipFile
from . import gun_rows
from .peripherals import _name, request_row


DEVICES = {'menacer': 1, 'justifier': 2, 'super_scope': 3}
LABELS = {'menacer': 'Menacer', 'justifier': 'Konami Justifier',
          'super_scope': 'Super Scope'}


@dataclass(frozen=True)
class GunGame:
    system: str
    title: str
    device: str
    crcs: tuple[int, ...] = ()
    x_offset: int = 0
    y_offset: int = 0
    # The guns the game reads: 2 for a second Justifier chained to the first. The one source of the count on both consoles:
    # RR16_GUNS for the adapters (rrhk_md.c, rrhk_snes.c), the report's `peripheral.guns` for the lobby (gun_modes).
    guns: int = 1
    # A game that plays on the pad, the gun being an option (RR16_GUN_OPTIONAL: the Interface's G1, pad aiming off by default).
    optional: bool = False
    # The Mega-CD only: the dots of the sensor's scale for 320 of the picture's, measured for each disc (0: not given, the Mega Drive's own rule in gun16.h).
    x_scale: int = 0


# The tables, as this module's classes (gun_rows.py says where each row and number comes from).
SNES_JUSTIFIER = {sha: GunGame(**row) for sha, row in gun_rows.SNES_JUSTIFIER.items()}
SNES_SCOPE = {sha: GunGame(**row) for sha, row in gun_rows.SNES_SCOPE.items()}
MEGACD = {number: GunGame(**row) for number, row in gun_rows.MEGACD.items()}
MEGACD_HELD = gun_rows.MEGACD_HELD
MEGACD_READ = frozenset(gun_rows.MEGACD_READ)
GAMES = tuple(GunGame(**row) for row in gun_rows.CARTRIDGES)


def gun_game(system: str, crc32: int, filename: str, sha256: str = '') -> GunGame | None:
    if system == 'snes':
        by_dump = SNES_JUSTIFIER.get(sha256) or SNES_SCOPE.get(sha256)
        if by_dump:
            return by_dump
    games = [game for game in GAMES if game.system == system]
    for game in games:
        if crc32 in game.crcs:
            return game
    name = _name(Path(filename).stem)
    title = gun_rows.CARTRIDGE_NAMES.get(system, {}).get(name)
    return next((game for game in games if game.title == title or (title is None and _name(game.title) == name)), None)


def request_gun(settings: dict, read_rom, path: Path, system: str) -> None:
    """The gun row of the cartridge at `path`, in its request: found as its conversion finds it, from what `read_rom` reads
    (the dump, its CRC, the file's name). A file that cannot be read has none; its conversion refuses it."""
    from .core import ConversionError
    try:
        rom = read_rom(path)
    except (ConversionError, OSError, ValueError, KeyError, BadZipFile):
        return
    request_row(settings, gun_game(system, rom.crc32, rom.path.name, rom.sha256))


def disc_number(serial: str) -> str:
    found = re.search(r'\b(T-\d+)', serial)
    return found[1] if found else ''


def disc_gun(serial: str) -> GunGame | None:
    """The gun port 2 of a Mega-CD disc holds, from the number in its header ("GM T-95035 -00"); None without one, or when the gun is held back (MEGACD_HELD)."""
    number = disc_number(serial)
    return None if number in MEGACD_HELD else MEGACD.get(number)


def disc_gun_notice(serial: str, named: bool) -> str:
    """What to say of a disc converted without a gun though it reads one, '' when there is nothing to say. `named`: the header's own list has a gun."""
    number = disc_number(serial)
    if number in MEGACD_HELD:
        return f'{MEGACD[number].title} reads a light gun, left out: {MEGACD_HELD[number]}.'
    if named and number not in MEGACD:
        return f'the header of {serial} names a light gun, and the disc is not in the reviewed list: two pads, no gun.'
    return ''


def header_text(game: GunGame | None) -> str:
    return ('/* Generated cartridge peripheral, selected before compilation. */\n'
        f'#define RR16_GUN {DEVICES[game.device] if game else 0}\n'
        f'#define RR16_GUNS {game.guns if game else 1}\n'
        f'#define RR16_GUN_OPTIONAL {int(game.optional) if game else 0}\n'
        f'#define RR16_GUN_X_OFFSET {game.x_offset if game else 0}\n'
        f'#define RR16_GUN_Y_OFFSET {game.y_offset if game else 0}\n'
        + (f'#define RR16_GUN_X_SCALE {game.x_scale}\n' if game and game.x_scale else ''))


def write_header(project: Path, rom) -> GunGame | None:
    game = gun_game(rom.system_id, rom.crc32, rom.path.name, getattr(rom, 'sha256', ''))
    # Qualification is performed before this; never select by ROM name alone.
    (project / 'retro_gun_game.h').write_text(header_text(game), encoding='ascii')
    return game
