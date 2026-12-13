"""Reads a Sega 32X cartridge: the Mega Drive header, and the module header that tells the adapter's boot what to do. Read-only.

A 32X cartridge is a Mega Drive one plus a module header at $3C0: a name, then where the boot takes the SH-2 program in the
cartridge, where it puts it in SDRAM and its length, then the entry point and the vector base of the master and of the slave SH-2.
The header is checked by what it says, never by its name: Star Wars Arcade writes its own title where the others write
"MARS CHECK MODE", and FIFA Soccer '96 says "SEGA MEGA DRIVE" in its console field.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .cartridge16 import Cartridge16, cartridge_bytes
from .megadrive_rom import is_megadrive, megadrive_regions
from .megadrive_sram import layout

EXTENSIONS = ('.32x',)
MAX_BYTES = 4 * 1024 * 1024             # the two windows of the adapter show 4 MiB
HEADER = 0x3C0
SDRAM_BYTES = 0x40000
ROM_BASE, SDRAM_BASE = 0x02000000, 0x06000000
# What a header does not say, by product number (facts read in ares, ISC, mia/medium/mega-32x.cpp at s32x_board.ARES_REVISION).
# The serial memory of two cartridges: both declare one and not which; the clock is bit 8 and the data bit 0 of the word at $200000.
EEPROMS = {'T-8102B': ('X24C02', 256), 'T-8104B': ('24C04', 512)}
# Shadow Squadron (Stellar Assault in Japan) is one cartridge for two regions: its lone E is the hexadecimal mask, America and Europe, not the letter of Europe.
REGIONS = {'MK-84509': 0xE}


@dataclass(frozen=True)
class ModuleHeader:
    """What the boot of the adapter reads at $3C0. Addresses are the SH-2's own."""
    name: str
    version: int
    source: int                 # in the cartridge
    destination: int            # in SDRAM, from its start
    length: int
    master_entry: int
    slave_entry: int
    master_vbr: int
    slave_vbr: int

    def image_in_cartridge(self, size: int) -> bool:
        """False when the boot copies nothing a cartridge holds: Motocross Championship names an address outside it for four bytes."""
        return 0 < self.length <= size and self.source <= size - self.length

    def entries(self) -> tuple[int, int]:
        return self.master_entry, self.slave_entry


def _executable(address: int, size: int) -> bool:
    """An SH-2 address in the cartridge or in SDRAM where an instruction can be."""
    address &= 0x1FFFFFFF
    return not address & 1 and (ROM_BASE <= address < ROM_BASE + size or SDRAM_BASE <= address < SDRAM_BASE + SDRAM_BYTES)


def module_header(data: bytes) -> ModuleHeader | None:
    """The module header of an image, or None when the bytes at $3C0 are not one."""
    if len(data) < 0x800:
        return None
    words = [int.from_bytes(data[HEADER + 0x10 + 4 * i:HEADER + 0x14 + 4 * i], 'big') for i in range(8)]
    version, source, destination, length, master, slave, master_vbr, slave_vbr = words
    if destination > SDRAM_BYTES or length > SDRAM_BYTES or destination + length > SDRAM_BYTES:
        return None
    if not all(_executable(address, len(data)) for address in (master, slave)):
        return None
    if any(address & 3 or not _executable(address, len(data)) for address in (master_vbr, slave_vbr)):
        return None
    name = ' '.join(data[HEADER:HEADER + 0x10].decode('ascii', errors='replace').split())
    return ModuleHeader(name, version, source, destination, length, master, slave, master_vbr, slave_vbr)


def is_32x(data: bytes) -> bool:
    return is_megadrive(data) and module_header(data) is not None


def _product(data: bytes) -> str:
    match = re.fullmatch(r'(?:GM\s+)?([A-Z]{1,2}-\d+[A-Z]?)(?:[\s-].*)?', data[0x180:0x18e].decode('ascii', errors='replace').strip('\0 '))
    return match[1] if match else ''


def regions(data: bytes) -> int:
    """The regions of the header, bits 1 (Japan), 4 (America) and 8 (Europe); 0 when it names none."""
    return REGIONS.get(_product(data)) or megadrive_regions(data)


def save_memory(rom: Cartridge16) -> dict:
    """The memory of the cartridge as the Mega Drive's reader gives it, with the serial chip of the two cartridges that have one."""
    memory, chip = layout(rom), EEPROMS.get(_product(rom.data))
    if memory['kind'] != 'eeprom' or not chip:
        return memory
    return {**memory, 'bytes': chip[1], 'chip': chip[0], 'wiring': 'acclaim_32m', 'implemented': True}


def read_32x_rom(path: Path) -> Cartridge16:
    from .core import ConversionError
    path = Path(path)
    data = cartridge_bytes(path, EXTENSIONS)
    if not is_32x(data):
        raise ConversionError('This file has no Sega 32X module header (a Mega Drive header at $100 and a module header at $3C0).')
    if len(data) > MAX_BYTES or len(data) & 1:
        raise ConversionError('A Sega 32X cartridge image has an even size of at most 4 MiB.')
    places = regions(data)
    standard = 'unknown' if not places else 'ntsc' if places & 5 else 'pal'
    title = ' '.join((data[0x150:0x180].strip(b' \0') or data[0x120:0x150].strip(b' \0')).decode('ascii', errors='replace').split())
    return Cartridge16(path, data, 's32x', title or path.stem, standard, 'linear')
