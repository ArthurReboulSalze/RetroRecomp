"""The Super Nintendo's cartridge rules: its header, the interleaved and add-on images it refuses, and the reader. Inputs
are always read-only. Moved from `cartridge16` (which keeps what the 16-bit readers share), so that a Super Nintendo header
case moves the Super Nintendo's stamps only."""
from __future__ import annotations

from pathlib import Path

from .cartridge16 import Cartridge16, cartridge_bytes


def snes_title(data: bytes) -> str | None:
    """Validate the header's JIS X 0201 ASCII and single-byte katakana title."""
    raw = data.rstrip(b'\0 \xff')            # $FF: the padding of some home-made headers (the Mega Man 4 port with an MSU-1)
    if not raw or not all(0x20 <= value <= 0x7e or 0xa1 <= value <= 0xdf for value in raw):
        return None
    return raw.decode('shift_jis')


# What the first instruction after a reset can be: SEI, CLC, REP, SEP, JMP, JML; then what games of the library also start with:
# STZ, CLD, NOP, LDA #, BRA, INC, CLI, JML [], LDY #, JSL, LDA.
RESET_OPCODES = (0x18, 0x78, 0xc2, 0xe2, 0x4c, 0x5c)
OTHER_RESET_OPCODES = (0x9c, 0xd8, 0xea, 0xa9, 0x80, 0xe6, 0x58, 0xdc, 0xa0, 0x22, 0xad)


def lorom_with_high_title(data: bytes) -> bool:
    """A chipless LoROM image whose title block sits at $FFC0 (Batman: Revenge of the Joker, prototype): its HiROM reset vector lands on
    no possible first instruction, the place of a LoROM title is blank, and the LoROM reset vector lands on a usual one. Found nowhere
    else in the 1,343 dumps of the owner's library (3 December 2026)."""
    high = int.from_bytes(data[0xfffc:0xfffe], 'little')
    low = int.from_bytes(data[0x7ffc:0x7ffe], 'little')
    return (data[0xffc0 + 22] == 0 and data[0xffc0 + 24] == 0 and not any(data[0x7fc0:0x7fe0])
            and data[high] not in RESET_OPCODES + OTHER_RESET_OPCODES
            and low >= 0x8000 and data[low & 0x7fff] in RESET_OPCODES)


def snes_header(data: bytes) -> tuple[int, str] | None:
    """Require a credible title, ROM map, reset vector and checksum pair."""
    matches = []
    for offset, mapping in ((0x7fc0, 'lorom'), (0xffc0, 'hirom'), (0x40ffc0, 'exhirom')):
        if offset + 64 > len(data):
            continue
        title = snes_title(data[offset:offset + 21])
        mode = data[offset + 21] & 0x2f
        allowed = (0x20, 0x22, 0x23) if mapping == 'lorom' else (0x21,0x2a) if mapping == 'hirom' else (0x25,)
        complement = int.from_bytes(data[offset + 28:offset + 30], 'little')
        checksum = int.from_bytes(data[offset + 30:offset + 32], 'little')
        vector = int.from_bytes(data[offset + 60:offset + 62], 'little')
        regular = mode in allowed
        # Some original boards have a non-map byte here (a title can overrun
        # its 21-byte field). Recovery is bounded to ordinary power-of-two
        # boards, an exact declared size, a FULL matching image checksum and
        # a plausible reset instruction in the candidate mapping. Never
        # reinterpret a declared $2x/$3x special map or a custom circuit.
        reset_offset=(vector&0x7fff) if mapping=='lorom' else vector
        recovered=(mapping in ('lorom','hirom') and data[offset+21]>>4 not in (2,3)
                   and data[offset+22] in (0,1,2) and data[offset+23]<=12
                   and len(data)==1<<(10+data[offset+23])
                   and reset_offset<len(data) and data[reset_offset] in RESET_OPCODES
                   and sum(data)&0xffff==checksum)
        # A header whose checksum was never filled in (the assembler's default $0000, with the complement $FFFF or also $0000:
        # Power Drive, Fireteam Rogue and several prototypes). It cannot be told from damage by its checksum, so it must pass
        # everything else: a regular map byte, a declared size no larger than the image, and a reset vector that points at
        # a plausible first instruction of the image.
        unset = (checksum == 0 and complement in (0, 0xffff) and regular
                 and (1 << (10 + data[offset + 23])) <= len(data) and reset_offset < len(data)
                 and data[reset_offset] in RESET_OPCODES)
        if (title and (regular or recovered)
                and ((checksum ^ complement == 0xffff and checksum != 0) or unset)
                and vector >= 0x8000 and data[offset + 23] <= 13):
            matches.append((offset, mapping))
    if matches == [(0xffc0, 'hirom')] and lorom_with_high_title(data):
        return 0xffc0, 'lorom'
    return matches[0] if len(matches) == 1 else None


def interleaved_hirom(data: bytes) -> bool:
    """A HiROM image in the interleaved order some copiers write shows its HiROM header at the LoROM position.

    Only the header is looked at: a credible title and checksum pair at $7FC0 whose map mode says HiROM ($21,
    $25, $2A and their FastROM forms). The converter does not de-interleave images.
    """
    offset = 0x7fc0
    if offset + 64 > len(data):
        return False
    complement = int.from_bytes(data[offset + 28:offset + 30], 'little')
    checksum = int.from_bytes(data[offset + 30:offset + 32], 'little')
    return (snes_title(data[offset:offset + 21]) is not None and data[offset + 21] & 0x2f in (0x21, 0x25, 0x2a)
            and checksum ^ complement == 0xffff and checksum != 0
            and int.from_bytes(data[offset + 60:offset + 62], 'little') >= 0x8000)


# The titles (21 bytes of the internal header, at 7FC0h or FFC0h) of the Super Nintendo's firmware and add-on cartridges, and what
# the Sufami Turbo mini-cartridges (the games) start with. All checked by content on the owner's library, 27 November 2026.
SNES_ADD_ON_TITLES = (
    (b'satellaview bs-x', 'the BS-X (Satellaview) BIOS: firmware, not a game.'),
    (b'super gameboy', 'the Super Game Boy cartridge (the adapter that runs Game Boy games): firmware, not a game.'),
    (b'add-on base cassete', 'the Sufami Turbo base cartridge (its BIOS): firmware, not a game.'),
)
SUFAMI_TURBO_MAGIC = b'BANDAI SFC-ADX'


def snes_add_on(data: bytes) -> str | None:
    """What a Super Nintendo image is when it is not a game cartridge: firmware (BS-X, Super Game Boy, the Sufami Turbo base) or a
    Sufami Turbo game, which needs the base cartridge in the console and is not supported. None for an ordinary game."""
    for offset in (0x7fc0, 0xffc0):
        title = data[offset:offset + 21].rstrip(b' \0').lower()
        for marker, reason in SNES_ADD_ON_TITLES:
            if title.startswith(marker):
                return reason                  # the base cartridge carries the Sufami magic too: its title is asked first
    if data[:len(SUFAMI_TURBO_MAGIC)] == SUFAMI_TURBO_MAGIC:
        return 'a Sufami Turbo game cartridge: it needs the Sufami Turbo base cartridge, which is not supported.'
    return None


def read_snes_rom(path: Path) -> Cartridge16:
    from .core import ConversionError
    path = path.resolve()
    data = cartridge_bytes(path, ('.sfc', '.smc', '.fig', '.swc', '.bin', '.rom'), ('.fig',))
    copier = len(data) % 0x8000 == 512
    if copier:
        data = data[512:]
    add_on = snes_add_on(data)
    if add_on:
        raise ConversionError(f'{path.name} is {add_on}')
    header = snes_header(data)
    if not header and interleaved_hirom(data):
        raise ConversionError('This SNES image is stored in the interleaved order some copiers write (its HiROM '
                              'header sits at the LoROM position); interleaved dumps are not supported. '
                              'Use a plain dump.')
    if not header or len(data) % 0x8000 or len(data) > 8 * 1024 * 1024:
        raise ConversionError('SNES cartridge header could not be validated.')
    offset, mapping = header
    region = data[offset + 25]
    standard = 'ntsc' if region in (0, 1, 13, 15, 16) else 'pal'
    title = snes_title(data[offset:offset + 21])
    assert title is not None  # The same title was validated in snes_header.
    return Cartridge16(path, data, 'snes', title, standard, mapping, copier)
