"""The Mega Drive's cartridge rules: its header, its copier and Realtec formats, the dumps without a header, the regions and
the reader. Inputs are always read-only. Moved from `cartridge16` (which keeps what the 16-bit readers share), so that a
Mega Drive header case moves the Mega Drive's stamps only."""
from __future__ import annotations

import hashlib
from pathlib import Path

from .cartridge16 import Cartridge16, cartridge_bytes
from .megadrive_cartridges import HEADERLESS, PROTOTYPES_WITHOUT_HEADER


def is_megadrive(data: bytes) -> bool:
    """A Mega Drive header at $100: "SEGA", or "SEGA" after one space, which the console's own boot check takes too."""
    return len(data) >= 0x400 and (data[0x100:0x104] == b'SEGA' or data[0x100:0x105] == b' SEGA')


def smd_interleaved(data: bytes) -> bool:
    """The Super Magic Drive copier's file: a 512-byte header whose bytes 8 and 9 are AA BB, then whole 16 KiB
    blocks, each holding the odd bytes of its 16 KiB of cartridge in its first half and the even bytes in its second."""
    return len(data) > 512 and (len(data) - 512) % 0x4000 == 0 and data[8:10] == b'\xaa\xbb'


def smd_linear(data: bytes) -> bytes:
    """The cartridge image an interleaved SMD file holds, in the order of a plain dump."""
    body = memoryview(data)[512:]
    out = bytearray(len(body))
    for block in range(0, len(body), 0x4000):
        out[block + 1:block + 0x4000:2] = body[block:block + 0x2000]
        out[block:block + 0x4000:2] = body[block + 0x2000:block + 0x4000]
    return bytes(out)


def megadrive_realtec(data: bytes) -> bool:
    """A Realtec cartridge: 512 KiB with a boot block of its own at $7E000 (a stack in work RAM, then a second "SEGA"
    mark at $7E100). The header at $100 may be missing or look ordinary."""
    return len(data) == 0x80000 and data[0x7e000:0x7e002] == b'\x00\xff' and data[0x7e100:0x7e104] == b'SEGA'


def megadrive_unsupported(data: bytes) -> str | None:
    """Why a recognised Mega Drive image is not converted, as the sentence the player reads (translated for the window
    by i18n: md_realtec_mapper, md_prototype_no_header); None when nothing is against it."""
    if megadrive_realtec(data):
        return 'Realtec mapper, not supported.'
    if hashlib.sha256(data).hexdigest() in PROTOTYPES_WITHOUT_HEADER:
        return 'Prototype without a Mega Drive header, not supported.'
    return None


def _megadrive_cartridge(data: bytes) -> bool:
    """By its header, by its boot block, or by being a listed dump (megadrive_cartridges)."""
    if is_megadrive(data) or megadrive_realtec(data):
        return True
    digest = hashlib.sha256(data).hexdigest()
    return digest in HEADERLESS or digest in PROTOTYPES_WITHOUT_HEADER


def megadrive_image(data: bytes) -> tuple[bytes, bool] | None:
    """A Mega Drive cartridge in a plain dump or in an interleaved SMD file: the plain image and whether it came from
    an SMD file, or None when the bytes are neither. A plain dump wins, so a linear file named .smd stays as it is."""
    if _megadrive_cartridge(data):
        return data, False
    if smd_interleaved(data):
        linear = smd_linear(data)
        if _megadrive_cartridge(linear):
            return linear, True
    return None


def megadrive_firmware(data: bytes) -> str | None:
    """What a Mega Drive image is when it is firmware, not a cartridge: the Mega-CD's 128 KiB boot ROM carries a Mega Drive header
    whose titles say "BOOT ROM" ("CD2 BOOT ROM", "MEGA-CD BOOT ROM"). None for a game. The reason is the sentence the player reads."""
    if len(data) == 0x20000 and is_megadrive(data) and b'BOOT ROM' in data[0x120:0x180]:
        return 'the Mega-CD boot ROM (its BIOS): firmware, not a game. The Mega-CD asks for it as its BIOS (Options).'
    return None


def megadrive_regions(data: bytes) -> int:
    """Read letter codes or the ASCII hexadecimal region bit mask.

    Only the three region bytes are defined; the rest of $1F0-$1FF is reserved.
    A lone E is ambiguous between the two formats and retains its usual PAL
    meaning. See https://plutiedev.com/rom-header.
    """
    # Some older commercial headers spell out one region. Accept only the
    # complete, padded label seen in cartridge bytes, never a filename guess.
    legacy_region = data[0x1f0:0x200].rstrip(b'\0 ').upper()
    if legacy_region in (b'JAPAN', b'USA', b'EUROPE'):
        return {b'JAPAN': 1, b'USA': 4, b'EUROPE': 8}[legacy_region]
    regions = ''.join(data[0x1f0:0x1f3].decode('ascii', errors='replace')
                      .upper().replace('\0', ' ').split())
    if len(regions) == 1 and regions in '0123456789ABCDF':
        return int(regions, 16)
    if regions and all(letter in 'JUE' for letter in regions):
        return (1 if 'J' in regions else 0) | (4 if 'U' in regions else 0) | (8 if 'E' in regions else 0)
    return 0


def megadrive_standard(data: bytes, mask: int | None = None) -> str:
    mask = megadrive_regions(data) if mask is None else mask
    ntsc, pal = bool(mask & 5), bool(mask & 10)
    return 'multi' if ntsc and pal else 'pal' if pal else 'ntsc' if ntsc else 'unknown'


def read_megadrive_rom(path: Path) -> Cartridge16:
    from .core import ConversionError
    path = path.resolve()
    image = megadrive_image(cartridge_bytes(path, ('.md', '.gen', '.smd', '.bin', '.rom')))
    data, interleaved = image if image else (b'', False)
    refusal = megadrive_unsupported(data)    # before the size test: a refused prototype may have an odd size
    if refusal:
        raise ConversionError(refusal)
    if len(data) < 0x8000 or len(data) > 8 * 1024 * 1024 or len(data) % 2:
        raise ConversionError('Expected a Mega Drive cartridge with a SEGA header (a plain dump, or an interleaved SMD '
                              'file of whole 16 KiB blocks after its 512-byte header).')
    firmware = megadrive_firmware(data)
    if firmware:
        raise ConversionError(f'{path.name} is {firmware}')
    listed = HEADERLESS.get(hashlib.sha256(data).hexdigest())    # a dump whose header cannot say title and region
    standard = megadrive_standard(data, listed['regions'] if listed else None)
    title = (listed['title'] if listed
             else data[0x150:0x180].decode('ascii', errors='replace').strip('\0 ') or path.stem)
    return Cartridge16(path, data, 'md', ' '.join(title.split()), standard, 'linear', interleaved)
