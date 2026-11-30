"""Validated 16-bit cartridge identities. Inputs are always read-only."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
import zlib

from .megadrive_cartridges import HEADERLESS, PROTOTYPES_WITHOUT_HEADER


@dataclass(frozen=True)
class Cartridge16:
    path: Path
    data: bytes
    system_id: str
    title: str
    standard: str
    mapping: str
    copier_header: bool = False

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.data).hexdigest()

    @property
    def crc32(self) -> int:
        return zlib.crc32(self.data)

    def metadata(self) -> dict:
        return {"name": self.path.name, "bytes": len(self.data),
                "system_id": self.system_id, "sha256": self.sha256,
                "crc32": f"{self.crc32:08X}", "title": self.title,
                "standard": self.standard, "mapping": self.mapping,
                "copier_header_removed": self.copier_header}


def cartridge_bytes(path: Path, extensions: tuple[str, ...], copier_only: tuple[str, ...] = ()) -> bytes:
    """The cartridge image of a file or of the one cartridge in a ZIP. An extension in `copier_only` names a
    format that always carries a 512-byte copier header before whole 32 KiB blocks: any other size is refused."""
    from .systems import archive_rom
    from .core import ConversionError
    if path.suffix.casefold() == '.zip':
        suffix, data = archive_rom(path)
        if suffix not in extensions:
            raise ConversionError('The ZIP contains a cartridge for another console.')
    else:
        suffix = path.suffix.casefold()
        if suffix not in extensions:
            raise ConversionError('Unsupported cartridge format.')
        if path.stat().st_size > 8 * 1024 * 1024 + 512:
            raise ConversionError('Cartridge exceeds the 8 MiB input limit.')
        data = path.read_bytes()
    if suffix in copier_only and len(data) % 0x8000 != 512:
        raise ConversionError(f'A {suffix} cartridge must be a whole number of 32 KiB blocks after a 512-byte '
                              'copier header; this file is not (damaged, or another format).')
    return data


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
        return 'the Mega-CD boot ROM (its BIOS): firmware, not a game, and the Mega-CD is not supported.'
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


def snes_title(data: bytes) -> str | None:
    """Validate the header's JIS X 0201 ASCII and single-byte katakana title."""
    raw = data.rstrip(b'\0 ')
    if not raw or not all(0x20 <= value <= 0x7e or 0xa1 <= value <= 0xdf for value in raw):
        return None
    return raw.decode('shift_jis')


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
                   and reset_offset<len(data) and data[reset_offset] in (0x18,0x78,0xc2,0xe2,0x4c,0x5c)
                   and sum(data)&0xffff==checksum)
        # A header whose checksum was never filled in (the assembler's default $0000, with the complement $FFFF or also $0000:
        # Power Drive, Fireteam Rogue and several prototypes). It cannot be told from damage by its checksum, so it must pass
        # everything else: a regular map byte, a declared size no larger than the image, and a reset vector that points at
        # a plausible first instruction of the image.
        unset = (checksum == 0 and complement in (0, 0xffff) and regular
                 and (1 << (10 + data[offset + 23])) <= len(data) and reset_offset < len(data)
                 and data[reset_offset] in (0x18, 0x78, 0xc2, 0xe2, 0x4c, 0x5c))
        if (title and (regular or recovered)
                and ((checksum ^ complement == 0xffff and checksum != 0) or unset)
                and vector >= 0x8000 and data[offset + 23] <= 13):
            matches.append((offset, mapping))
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
    data = cartridge_bytes(path, ('.sfc', '.smc', '.fig', '.bin', '.rom'), ('.fig',))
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
