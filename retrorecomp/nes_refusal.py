"""What a NES refusal says: the engine's own words ("[cyc] unsupported mapper 188") told as a sentence a player can use.

A judge, in no stamp: it reads the text of a failed compile and builds nothing. The engine refuses a cartridge in two ways, by
its mapper number or by a combination of header fields it does not model; this turns each into a reason, and for a refused
combination it adds the header's own numbers (sizes and flags, never a byte of the dump) so that a report alone says what was
refused. Mappers and submappers are named here only for the boards that were studied; any other keeps the engine's words.
"""
from __future__ import annotations

import re

_UNSUPPORTED_MAPPER = re.compile(r'\[cyc\] unsupported mapper (\d+)')
_UNSUPPORTED_METADATA = re.compile(r'\[cyc\] unsupported cartridge metadata for mapper (\d+) submapper (\d+)')

# The boards a player has met and this version does not run, with the reason (docs/NES.md, "Boards not run").
MAPPERS = {
    **{number: f'Mapper {number} is the image format of a Front Fareast Magic Card copier, not a cartridge board: the program is '
               'that of another mapper, changed to run on the copier. Use an image of the game\'s own cartridge.' for number in (6, 8, 17)},
    15: 'Mapper 15 (the K-1029 board, a multicart with four banking modes) is not supported yet.',
    30: 'Mapper 30 (UNROM 512, the homebrew board with CHR RAM banks) is not supported yet.',
    37: 'Mapper 37 (an MMC3 with an outer bank register: Super Mario Bros., Tetris and Nintendo World Cup on one cartridge) '
        'is not supported yet.',
    105: 'Mapper 105 (the Nintendo World Championships 1990 board: an MMC1 with a timer interrupt and an unlock sequence) '
         'is not supported yet.',
    188: 'Mapper 188 (the Bandai Karaoke Studio board, with its microphone and expansion cassettes) is not supported yet.',
    268: 'Mapper 268 (a large MMC3 multicart, one cartridge holding many games) is not supported.',
    547: 'Mapper 547 is a board with no public documentation, so it cannot be run.',
}

# The submappers the engine refuses, by mapper.
SUBMAPPERS = {
    (4, 4): 'Mapper 4 submapper 4 (the MMC3 with the early NEC interrupt counter) is not supported yet.',
    (4, 5): 'Mapper 4 submapper 5 (the T9552 board) is not supported yet.',
    (68, 1): 'Mapper 68 submapper 1 (the Dual Cartridge System of Nantettatte!! Baseball: a second ROM behind a licensing '
             'timer) is not supported yet.',
}


def header_numbers(data: bytes) -> str:
    """The numbers of a NES header, in words: sizes in KiB and the flags that decide which board it is. Header bytes only."""
    if len(data) < 16 or data[:4] != b'NES\x1a':
        return ''
    h = data[:16]
    nes2 = (h[7] & 12) == 8
    if not nes2:
        return (f'iNES header: PRG {h[4] * 16} KiB, CHR {h[5] * 8} KiB, flags {h[6]:02X} {h[7]:02X}, '
                f'four-screen {"yes" if h[6] & 8 else "no"}.')

    def ram(value: int) -> int:
        return 64 << value if value else 0
    return (f'NES 2.0 header: PRG {h[4]} x 16 KiB (high nibble {h[9] & 15}), CHR {h[5]} x 8 KiB (high nibble {h[9] >> 4}), '
            f'PRG RAM {ram(h[10] & 15)} bytes, PRG NVRAM {ram(h[10] >> 4)} bytes, CHR RAM {ram(h[11] & 15)} bytes, '
            f'CHR NVRAM {ram(h[11] >> 4)} bytes, four-screen {"yes" if h[6] & 8 else "no"}, battery {"yes" if h[6] & 2 else "no"}, '
            f'console type {h[7] & 3}, timing {h[12] & 3}, submapper {h[8] >> 4}.')


def explain(output: str, data: bytes = b'') -> str | None:
    """The sentence for an engine refusal found in `output`, or None when it is not one."""
    found = _UNSUPPORTED_MAPPER.search(output)
    if found:
        number = int(found[1])
        return MAPPERS.get(number) or f'Mapper {number} is not supported by this version.'
    found = _UNSUPPORTED_METADATA.search(output)
    if found:
        mapper, submapper = int(found[1]), int(found[2])
        # A mapper number the engine does not know reaches this path too, before the other: the same sentence.
        named = SUBMAPPERS.get((mapper, submapper)) or MAPPERS.get(mapper)
        if named:
            return named
        numbers = header_numbers(data)
        return (f'This cartridge header describes a board that is not run: mapper {mapper}, submapper {submapper}, with the '
                f'sizes and flags below (a CHR RAM beside CHR ROM, four screens, or a size beyond the board\'s own limits '
                f'are the usual causes). {numbers}'.rstrip())
    return None
