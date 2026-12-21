"""The CD-i player ROM, as the player gives it, identified by its hash (Retro-Recomp's own code, MIT; no ROM byte is stored here).

The player ROM holds CD-RTOS, the CD-i's operating system, and the player's own menu: 512 KiB, different on each model. The rule of
every machine applies: the player's own file, checked by its hash, never shipped. No free replacement is known.

The table lists the images the converter knows by hash. A hash is a number about a file, never its content. A file that is not in the table is
refused with its SHA-1, so an entry can be added after it has been run; nothing is inferred from a name or a size alone. The machine is a Mono-I
player (the CDIC and slave chips): the ROM of a player with other chips is recognised and refused with that reason.

A ROM may come as a file, a folder or a ZIP (`cdimono1.zip` as frontends keep it): a ZIP is searched by the hash of its members.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
import zipfile
import zlib

ROM_BYTES = 512 * 1024
MAX_ARCHIVE = 8 * 1024 * 1024      # the known archives are under 1 MiB
MAX_MEMBERS = 64


@dataclass(frozen=True)
class KnownRom:
    sha1: str
    model: str
    checked: str           # 'panel' (it ran every disc of our panel to its first screens), 'disc' (one disc), 'untried' (known by hash only)
    refused: str = ''      # why a known image is not accepted ('' when it is)


OTHER_BOARD = 'a player with other chips (Mono-III or IV); the machine is a Mono-I player, whose ROM is a CD-i 220 F2 or 200'
# SHA-1 as facts from MAME's CD-i driver (src/mame/philips/cdi.cpp at c73201ecb503), and from mstan's HotelMarioRecomp (DISC.md at d2413c3) for
# the last one, which is probably the 490's again with the two bytes of every word exchanged.
KNOWN = (
    KnownRom('53360a1f21ddac952e95306ced64186a3fc0b93e', 'Philips CD-i 220 F2', 'panel'),
    KnownRom('d961de803c89b3d1902d656ceb9ce7c02dccb40a', 'Magnavox CD-i 200', 'disc'),
    KnownRom('5d757ab46b8c8fc36361555d978d7af768342d47', 'Philips CD-i 220', 'untried',
             refused='this image has no player menu and does not start (MAME marks it so)'),
    KnownRom('c9bf3c4c7e4fe5cbec3fe3fc993c77a4522ca547', 'Philips CD-i 490', 'untried', refused=OTHER_BOARD),
    KnownRom('f71be031a5dfa837de225081b2ddc8dcb74a0552', 'Philips CD-i 490', 'untried', refused=OTHER_BOARD),
)
BY_SHA1 = {rom.sha1: rom for rom in KNOWN}


class RomError(ValueError):
    pass


@dataclass(frozen=True)
class PlayerRom:
    path: Path
    member: str            # the member's name when the path is a ZIP, '' for a plain file
    sha256: str            # of the file as given
    known: KnownRom

    def metadata(self) -> dict:
        return {'name': self.member or self.path.name, 'sha256': self.sha256, 'sha1': self.known.sha1, 'model': self.known.model,
                'checked': self.known.checked}

    def data(self) -> bytes:
        blob = _member(self.path, self.member) if self.member else self.path.read_bytes()
        if hashlib.sha256(blob).hexdigest() != self.sha256:
            raise RomError(f'{self.path.name} changed during the conversion.')
        return blob


def _member(path: Path, name: str) -> bytes:
    with zipfile.ZipFile(path) as archive:
        return archive.read(name)


def _identified(path: Path, member: str, blob: bytes) -> PlayerRom:
    label = f'{path.name}: {member}' if member else path.name
    sha1 = hashlib.sha1(blob).hexdigest()
    known = BY_SHA1.get(sha1)
    if known is None:
        raise RomError(f'{label} is not a known CD-i player ROM (SHA-1 {sha1}).')
    if known.refused:
        raise RomError(f'{label} ({known.model}): {known.refused}.')
    return PlayerRom(path, member, hashlib.sha256(blob).hexdigest(), known)


def scan(path: Path) -> list[PlayerRom]:
    """The accepted player ROMs of one file (several for a ZIP), in the table's order. RomError when it holds none, with the reason."""
    path = Path(path)
    size = path.stat().st_size
    if path.suffix.lower() != '.zip':
        if size != ROM_BYTES:
            raise RomError(f'{path.name} is {size} bytes; a CD-i player ROM is {ROM_BYTES} bytes.')
        return [_identified(path, '', path.read_bytes())]
    if size > MAX_ARCHIVE:
        raise RomError(f'{path.name} is too large to be an archive of player ROMs.')
    found, reasons = [], []
    try:
        with zipfile.ZipFile(path) as archive:
            for info in archive.infolist()[:MAX_MEMBERS]:
                if info.is_dir() or info.file_size != ROM_BYTES:
                    continue
                try:
                    found.append(_identified(path, info.filename, archive.read(info)))
                except RomError as error:
                    reasons.append(str(error))
    except (zipfile.BadZipFile, zlib.error, NotImplementedError, RuntimeError) as error:
        raise RomError(f'{path.name}: {error}') from None
    if not found:
        raise RomError(' '.join(reasons) or f'{path.name} holds no CD-i player ROM.')
    return sorted(found, key=lambda rom: KNOWN.index(rom.known))


def choose(candidates) -> PlayerRom | None:
    """The player ROM among the files, ZIPs or folders the player named (None: no accepted ROM), the table's order first, then the
    name."""
    found: list[PlayerRom] = []
    for item in candidates:
        item = Path(item)
        try:
            files = sorted(item.iterdir()) if item.is_dir() else [item]
        except OSError:
            continue
        for file in files:
            try:
                if not file.is_file() or (file.suffix.lower() != '.zip' and file.stat().st_size != ROM_BYTES):
                    continue
                found += scan(file)
            except (RomError, OSError):
                continue
    found.sort(key=lambda rom: (KNOWN.index(rom.known), rom.path.name.lower(), rom.member.lower()))
    return found[0] if found else None


# The Digital Video cartridge's ROM (22ER9141, « VMPEG »): 128 KiB of CD-RTOS modules, its drivers. Told by CRC-32 and size, as facts from the
# pinned engine's main.c (its own loader) and MAME's cdi.cpp: the 128 KiB image, the same twice (vmpega.rom), or MAME's two halves of the even
# and the odd bytes (cdi490a.zip).
CARTRIDGE_BYTES = 128 * 1024
CARTRIDGE_CRC, CARTRIDGE_TWICE_CRC = 0x3685382E, 0xDB264E8B
CARTRIDGE_EVEN_CRC, CARTRIDGE_ODD_CRC = 0x30BA9273, 0x623EDB1F
# Looked for beside the file given, by these names (a folder or a ZIP given is searched whole).
CARTRIDGE_NAMES = ('vmpega.rom', 'cdi490a.zip')


@dataclass(frozen=True)
class CartridgeRom:
    path: Path
    data: bytes            # the 128 KiB image

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.data).hexdigest()


def _cartridge_image(blob: bytes) -> bytes | None:
    if len(blob) == CARTRIDGE_BYTES and zlib.crc32(blob) == CARTRIDGE_CRC:
        return blob
    if len(blob) == 2 * CARTRIDGE_BYTES and zlib.crc32(blob) == CARTRIDGE_TWICE_CRC:
        return blob[:CARTRIDGE_BYTES]
    return None


def cartridge_in(path: Path) -> bytes | None:
    """The cartridge image a file holds (a raw ROM, or a ZIP with it whole or in MAME's two halves)."""
    size = path.stat().st_size
    if path.suffix.lower() != '.zip':
        return _cartridge_image(path.read_bytes()) if size in (CARTRIDGE_BYTES, 2 * CARTRIDGE_BYTES) else None
    if size > MAX_ARCHIVE:
        return None
    halves = {}
    with zipfile.ZipFile(path) as archive:
        for info in archive.infolist()[:MAX_MEMBERS]:
            if info.is_dir() or info.file_size not in (CARTRIDGE_BYTES // 2, CARTRIDGE_BYTES, 2 * CARTRIDGE_BYTES):
                continue
            blob = archive.read(info)
            if (image := _cartridge_image(blob)) is not None:
                return image
            if len(blob) == CARTRIDGE_BYTES // 2 and zlib.crc32(blob) in (CARTRIDGE_EVEN_CRC, CARTRIDGE_ODD_CRC):
                halves[zlib.crc32(blob)] = blob
    if len(halves) == 2:
        image = bytearray(CARTRIDGE_BYTES)
        image[0::2], image[1::2] = halves[CARTRIDGE_EVEN_CRC], halves[CARTRIDGE_ODD_CRC]
        return _cartridge_image(bytes(image))
    return None


def cartridge(*options) -> CartridgeRom | None:
    """The first Digital Video cartridge ROM of these places, in order (the cartridge's own field, then the player ROM's): the file itself
    or its folder's `CARTRIDGE_NAMES`, or any file of a folder given (None: none there)."""
    return next((found for option in options if (found := _cartridge_at(option)) is not None), None)


def _cartridge_at(option) -> CartridgeRom | None:
    if not option:
        return None
    path = Path(option)
    try:
        files = sorted(path.iterdir()) if path.is_dir() else [path, *(path.parent / name for name in CARTRIDGE_NAMES)]
    except OSError:
        return None
    for file in files:
        try:
            if file.is_file() and (image := cartridge_in(file)) is not None:
                return CartridgeRom(file, image)
        except (OSError, zipfile.BadZipFile, zlib.error, NotImplementedError, RuntimeError):
            continue
    return None
