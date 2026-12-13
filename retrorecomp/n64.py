"""Nintendo 64 input: a cartridge image as the player dumped it, read without changing it (MIT).

The three byte orders of the dumps in circulation are told apart by the first word of the image, never by the extension (a file
named `.n64` is often byte-swapped `.v64` content): big-endian (`.z64`, 80 37 12 40), byte-swapped in 16-bit pairs (`.v64`,
37 80 40 12) and word-swapped (`.n64`, 40 12 37 80). The image is put back in big-endian order in memory; the game's identity is the
SHA-256 of that big-endian image, so the same cartridge dumped in two orders is one game in the library. The header gives the
internal name, the game code, the country (and so PAL or NTSC) and the revision. Nothing in the image is run here.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
from pathlib import Path

from .core import ConversionError
from .paths import ASSETS

EXTENSIONS = ('.z64', '.v64', '.n64')
# A shared extension: claimed only when the content is an N64 image (`Zelda64.rom`, for one, is Ocarina of Time USA).
CONTENT_EXTENSIONS = ('.rom',)
MIN_BYTES = 0x101000          # the header, the boot code and the first megabyte the boot copies
MAX_BYTES = 64 * 1024 * 1024  # the largest cartridge (512 Mbit)
ORDERS = {bytes.fromhex('80371240'): 'z64', bytes.fromhex('37804012'): 'v64', bytes.fromhex('40123780'): 'n64'}
# Country codes of PAL cartridges (the rest are NTSC: A all, B Brazil, C China, E USA, G Gateway NTSC, J Japan, K Korea, N Canada).
PAL_COUNTRIES = frozenset('DFHILPSUWXYZ')


def converter_available() -> bool:
    """True when this installation carries the Nintendo 64 converter's own native files (the profile is offered only then)."""
    return all((ASSETS / name).is_file() for name in (
        'native/n64_machine/CMakeLists.txt', 'native/n64_machine/n64_session.cpp', 'native/n64_machine/glue/parallel_glue.cpp',
        'native/hostkit/adapters/rrhk_n64.inc'))


def byte_order(head: bytes) -> str | None:
    """'z64', 'v64' or 'n64' from the first word of an image; None when it is not an N64 cartridge image."""
    return ORDERS.get(bytes(head[:4]))


def to_big_endian(data: bytes, order: str) -> bytes:
    """The image in the console's own byte order."""
    if order == 'z64':
        return bytes(data)
    out = bytearray(data)
    if order == 'v64':
        out[0::2], out[1::2] = data[1::2], data[0::2]
    else:
        out[0::4], out[1::4], out[2::4], out[3::4] = data[3::4], data[2::4], data[1::4], data[0::4]
    return bytes(out)


@dataclass(frozen=True)
class N64Header:
    name: str
    game_code: str        # category + two letters + country, e.g. 'NSMP'
    country: str
    revision: int
    entry_point: int
    crc1: int
    crc2: int

    @property
    def pal(self) -> bool:
        return self.country in PAL_COUNTRIES


def parse_header(big: bytes) -> N64Header:
    def word(offset):
        return int.from_bytes(big[offset:offset + 4], 'big')
    name = big[0x20:0x34].decode('ascii', 'replace').rstrip(' \0').strip()
    code = big[0x3B:0x3F].decode('ascii', 'replace')
    return N64Header(name=name, game_code=code, country=code[3:4], revision=big[0x3F], entry_point=word(0x08),
                     crc1=word(0x10), crc2=word(0x14))


def _plausible(head: bytes, size: int) -> bool:
    order = byte_order(head)
    if order is None or not MIN_BYTES <= size <= MAX_BYTES or size % 4:
        return False
    header = parse_header(to_big_endian(head, order))
    return (header.entry_point >> 24) in (0x80, 0xA0)


def recognise(path: Path) -> bool:
    """True when `path` holds an N64 cartridge image (any byte order, a plausible size and boot entry point), or is a ZIP that
    holds exactly one such image (read from the ZIP's directory and the first bytes of the member: nothing is unpacked)."""
    if Path(path).suffix.casefold() == '.zip':
        return zipped_image(path) is not None
    try:
        size = Path(path).stat().st_size
        with open(path, 'rb') as stream:
            head = stream.read(0x40)
    except OSError:
        return False
    return _plausible(head, size)


# A cartridge the player keeps zipped (the No-Intro and Redump sets are): one ZIP holding one image. It is recognised and hashed from the
# ZIP in memory (a cartridge is 64 MiB at most): the same bytes, the same identity, so a zipped cartridge and the same one unzipped are
# one game, and dropping a whole zipped set writes nothing. Only a conversion needs a file (the reference player opens one): it is written
# into the data folder for that conversion (never beside the player's file) and removed when it ends, whatever the result
# (`cartridge_file`); what a killed run left goes at the next start (`clean_leftovers`).
CACHE_FOLDER = 'unzipped-cartridges'


def zipped_image(path):
    """The member of a ZIP that is the one N64 image it holds, or None: not a ZIP, a damaged or encrypted one, no image or several."""
    from zipfile import BadZipFile, ZipFile
    try:
        with ZipFile(path) as archive:
            members = [entry for entry in archive.infolist()
                       if not entry.is_dir() and Path(entry.filename).suffix.casefold() in EXTENSIONS]
            if len(members) != 1 or members[0].flag_bits & 1 or members[0].file_size > MAX_BYTES:
                return None
            with archive.open(members[0]) as source:
                head = source.read(0x40)
            return members[0].filename if _plausible(head, members[0].file_size) else None
    except (BadZipFile, OSError, RuntimeError, ValueError, NotImplementedError):
        return None


def _file_bytes(path: Path, member: str | None) -> bytes:
    """The cartridge's bytes as dumped: the file's, or those of the ZIP's member, read in memory."""
    from zipfile import BadZipFile, ZipFile
    import zlib
    try:
        if member is None:
            return path.read_bytes()
        with ZipFile(path) as archive:
            return archive.read(member)
    except OSError as exc:
        raise ConversionError(f'Cannot read the Nintendo 64 image: {exc.strerror or exc}') from None
    except (BadZipFile, zlib.error, EOFError, RuntimeError, NotImplementedError) as exc:
        raise ConversionError(f'Cannot unzip the cartridge of {path.name}: {exc}') from None


def _cache_root() -> Path:
    from .paths import data_directory
    return data_directory() / CACHE_FOLDER


def _sweep(root: Path) -> None:
    """Removes the folders no running conversion holds (the caller holds the root's lock)."""
    import shutil
    from .library import entry_lock
    for entry in [entry for entry in root.iterdir() if entry.is_dir()]:
        try:
            with entry_lock(entry, timeout=0):
                pass
        except (TimeoutError, OSError):
            continue                        # in use: a conversion of this converter or of another one
        shutil.rmtree(entry, ignore_errors=True)


def clean_leftovers() -> None:
    """Removes the cartridges a killed conversion left unpacked. Never fails: it runs at a start."""
    from .library import entry_lock
    try:
        root = _cache_root()
        if root.is_dir():
            with entry_lock(root, timeout=10):
                _sweep(root)
    except (TimeoutError, OSError):
        pass


@contextmanager
def cartridge_file(rom: 'N64Rom'):
    """The file a conversion reads: the player's own, or for a zipped cartridge its image written for this conversion only, under the
    member's name, and removed on the way out."""
    if rom.member is None:
        yield rom.path
        return
    import shutil
    import uuid
    from .library import entry_lock
    root = _cache_root()
    folder = root / uuid.uuid4().hex[:16]
    with entry_lock(root, timeout=60):       # a sweep never sees a folder before its owner holds it
        _sweep(root)
        held = entry_lock(folder, timeout=10)
        held.__enter__()
    try:
        target = folder / Path(rom.member).name
        try:
            target.write_bytes(rom.file_bytes())
        except OSError as exc:
            raise ConversionError(f'Cannot unpack the cartridge of {rom.path.name}: {exc.strerror or exc}') from None
        yield target
    finally:
        held.__exit__(None, None, None)
        shutil.rmtree(folder, ignore_errors=True)


@dataclass(frozen=True)
class N64Rom:
    path: Path
    order: str
    file_sha256: str
    sha256: str           # of the big-endian image: the game's identity
    size: int
    header: N64Header
    member: str | None = None      # the image's name inside `path` when the player keeps it zipped

    @property
    def game_key(self) -> str:
        return self.sha256

    @property
    def title(self) -> str:
        stem = (Path(self.member) if self.member else self.path).stem.strip()
        return stem or self.header.name or 'Nintendo 64 game'

    def file_bytes(self) -> bytes:
        """The image as dumped (read again from the player's file)."""
        return _file_bytes(Path(self.path), self.member)

    def data(self) -> bytes:
        """The big-endian image (read again from the file, checked against the identity)."""
        big = to_big_endian(self.file_bytes(), self.order)
        if hashlib.sha256(big).hexdigest() != self.sha256:
            raise ConversionError('The Nintendo 64 image changed while it was being converted.')
        return big

    def metadata(self) -> dict:
        h = self.header
        return {'path': str(self.path), 'size': self.size, 'sha256': self.sha256, 'file_sha256': self.file_sha256,
                'byte_order': self.order, 'internal_name': h.name, 'game_code': h.game_code, 'country': h.country,
                'region': 'PAL' if h.pal else 'NTSC', 'revision': h.revision, 'entry_point': f'0x{h.entry_point:08x}',
                'crc1': f'0x{h.crc1:08x}', 'crc2': f'0x{h.crc2:08x}'}


def read_input(path) -> N64Rom:
    path = Path(path)
    member = None
    if path.suffix.casefold() == '.zip':
        member = zipped_image(path)
        if member is None:
            raise ConversionError(f'{path.name} does not hold exactly one Nintendo 64 cartridge image.')
    raw = _file_bytes(path, member)
    order = byte_order(raw)
    if order is None:
        raise ConversionError('This file is not a Nintendo 64 cartridge image (unknown first word).')
    if not MIN_BYTES <= len(raw) <= MAX_BYTES or len(raw) % 4:
        raise ConversionError('A Nintendo 64 image is 1 to 64 MiB, a multiple of four bytes.')
    big = to_big_endian(raw, order)
    header = parse_header(big)
    if (header.entry_point >> 24) not in (0x80, 0xA0):
        raise ConversionError('The Nintendo 64 header has no valid boot entry point.')
    return N64Rom(path=path, order=order, file_sha256=hashlib.sha256(raw).hexdigest(), sha256=hashlib.sha256(big).hexdigest(),
                  size=len(raw), header=header, member=member)


def video_mode(path) -> str:
    try:
        return 'pal' if read_input(path).header.pal else 'ntsc'
    except ConversionError:
        return 'ntsc'
