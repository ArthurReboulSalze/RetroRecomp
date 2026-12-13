"""What one family of Konami 68000 boards declares to `konami_machine`: its boards, the files of its model, the ROM regions its chips receive.

A family is one stamp unit (docs/UPGRADES.md, « Arcade families: stamp units inside a machine »): its declaration is a module of its own, `konami_<unit>.py`, and its
model one file, native/konami_machine/konami_board<n>.c, with the chips it uses. So a new family is new files, named in `stamp_units.py` and `stamp_inputs.py`, and
no game of another family is converted again. Nothing here names a board.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Board:
    program: int                                    # bytes of program
    work: tuple[int, ...]                           # where its work RAMs are
    z80_rom: int                                    # the end of the Z80's ROM
    z80_ram: int                                    # where the Z80's RAM is
    width: int                                      # visible columns
    work_bytes: int = 0x4000                        # of each block of work RAM
    z80_ram_bytes: int = 0x800
    banked: tuple[int, int] | None = None           # the sound ROM's offsets the Z80's bank reaches (the board file's z80_bank, z80_bank_base): they go on after the fixed part
    coin_frame: int = 600                           # the routes' first coin: later on a board whose self-test takes none


@dataclass(frozen=True)
class Unit:
    boards: dict[str, Board]                        # by the catalogue's name
    ports: tuple[str, ...]                          # MAME's names of the input ports of its sets (the player holds 16)
    native: tuple[str, ...]                         # its board file and the chips of it, under native/
    regions: dict[str, str]                         # the catalogue's region: the file the model asks for (konami_rom)
    audio_model: Callable[[dict], dict]             # the report's words on the sound
    wire: Callable[[dict, dict], dict] = lambda game, regions: regions         # (game, regions) -> the regions as the chips see them
    dips: Callable[[dict], list[dict]] = lambda game: game['switches']         # the switches a player can use
    notices: tuple[str, ...] = ()                   # licence pages of its own (the profile's are in every game of the machine)
    include: tuple[str, ...] = ()                   # more folders its files include from
