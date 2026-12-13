"""Assemble the memory regions of a Konami 68000 board and its description for the runtime.

The load operations are `arcade_regions`'; what a chip receives of a region is its family's (`konami_unit.Unit`: `regions`, `wire`). The regions written here are what
the chips see. Nothing is written beside the ROMs.
"""
from __future__ import annotations
import hashlib
from pathlib import Path
from zipfile import ZipFile

from . import arcade_regions, konami_catalogue
from .konami_unit import Unit


def member_bytes(game_set) -> dict:
    """Re-read the identified members; contents must still match the identity."""
    return arcade_regions.members(game_set, 'Konami')


def assemble(game: dict, files: dict) -> dict:
    """{region tag: bytes as MAME's loader lays them out}; the EEPROM region is not one of them."""
    return arcade_regions.assemble({**game, 'regions': [region for region in game['regions'] if region['tag'] != 'eeprom']}, files, 'Konami')


def chip_regions(game: dict, regions: dict, unit: Unit) -> dict:
    """{runtime file: bytes}: the assembled regions as the chips receive them."""
    return {unit.regions[tag]: data for tag, data in unit.wire(game, dict(regions)).items() if tag in unit.regions}


def eeprom_bytes(game_set) -> bytes:
    """The starting contents of the board's EEPROM when the player's archive has them (read again, checked again), or nothing: a blank chip."""
    record = getattr(game_set, 'eeprom', None)
    if record is None:
        return b''
    with ZipFile(record['archive']) as archive:
        data = archive.read(record['archive_path'])
    if hashlib.sha256(data).hexdigest() != record['sha256'] or len(data) != 128:
        raise ValueError('The Konami EEPROM file changed after identification.')
    return data


def descriptor(game: dict) -> str:
    """Plain key/value text read by the C runtime."""
    lines = ['konami-board 1', 'set ' + game['set'], 'board ' + game['board'], f'rotation {game["rotation"]}', f'players {game["players"]}']
    lines += [f'input {port} {game["inputs"][port]["default"]}' for port in sorted(game['inputs']) if port != 'EEPROMOUT']
    return '\n'.join(lines) + '\n'


def write_board(directory: Path, game_set, unit: Unit, game: dict | None = None) -> dict:
    """The board folder of a set: one file a region and `board.txt`."""
    game = game or konami_catalogue.by_set()[game_set.set_name]
    files = chip_regions(game, assemble(game, member_bytes(game_set)), unit)
    if eeprom := eeprom_bytes(game_set):
        files['eeprom'] = eeprom
    directory.mkdir(parents=True, exist_ok=True)
    for path in directory.glob('*.bin'):
        if path.stem not in files:
            path.unlink()               # a region of an earlier board in a reused folder
    written = {}
    for name, data in sorted(files.items()):
        written[name] = directory / (name + '.bin')
        written[name].write_bytes(data)
    written['board'] = directory / 'board.txt'
    written['board'].write_text(descriptor(game), encoding='ascii', newline='\n')
    return written
