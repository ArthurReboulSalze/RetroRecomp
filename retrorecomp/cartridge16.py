"""What the 16-bit cartridge readers share: the identity record and the reading of a file or of the one cartridge in a
ZIP. Inputs are always read-only.

Each machine reads its own header in its own module (`megadrive_rom`, `snes_rom`), so a change to one machine's
cartridge rules moves that machine's stamps only (docs/UPGRADES.md, "Roles").
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
import zlib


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
