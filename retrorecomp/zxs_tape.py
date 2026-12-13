"""ZX Spectrum tapes: a `.tap` or `.tzx` loaded on the reference machine, then snapshotted (docs/ZX_SPECTRUM.md, section 8). MIT,
our own.

A converted game starts from a machine image taken after its program loaded (retrorecomp/zxs_snapshot.py), so a tape is not run
in the game: the converter boots the reference interpreter on the player's ROM, types `LOAD ""` (the 128K: ENTER on « Tape
Loader »), lets the tape load (native/zxs_machine/zxs_tape.inc: the ROM's loader read block by block, other loaders played as
signals), and takes the machine's image once the last block is read. From there the conversion is a snapshot's.

A `.tzx` is read by zxs_tzx: of standard blocks only, it is loaded exactly as its `.tap`; with turbo or other timings, the
runner plays its segments. Not covered, and refused or stated: the blocks zxs_tzx refuses, tapes that load more levels later (the
load is refused when a block is never read), a loader that waits for a key before the last block.

The `.tap` layout: blocks of a 16-bit little-endian length and that many bytes (a flag byte, the data, a parity byte). A header
block (flag 00h, 19 bytes) carries the type (0 a program) and the ten-character name.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

from . import zxs_tzx
from .zxs_snapshot import PAGE, Snapshot

EXTENSIONS = ('.tap', '.tzx')
# A 128K tape loads at most a few hundred KiB; every program tape is far below.
MAX_BYTES = 0x100000
# The frames of the load run before it gives up: a long tape plays for several minutes of the machine's time (15,000 frames are five
# minutes; the flash load takes none of it, only a loader that listens to the signal does).
LOAD_FRAMES = 60000
SETTLE_FRAMES = 50


@dataclass(frozen=True)
class Tape:
    """One tape: the file's bytes and their SHA-256 (the game's identity), the model it is loaded on and its blocks."""
    path: Path
    data: bytes
    sha256: str
    model: str                  # '48k' or '128k': a .tap does not say, the file's name does (« 128K »)
    blocks: tuple               # the data blocks' bytes, flag and parity included
    member: str = ''
    format: str = 'tap'         # the file's: 'tap' or 'tzx'
    segments: tuple | None = None   # a .tzx that is not of standard blocks only (zxs_tzx.parse); else the blocks are a .tap

    @property
    def size(self) -> int:
        return len(self.data)

    @property
    def name(self) -> str:
        """The first header's name (what `LOAD ""` finds), '' when the tape starts with a headerless block."""
        first = self.blocks[0]
        if len(first) == 19 and first[0] == 0:
            return first[2:12].decode('ascii', 'replace').rstrip()
        return ''


def is_tape(path) -> bool:
    return Path(path).suffix.casefold() in EXTENSIONS


def tap_bytes(blocks: tuple) -> bytes:
    return b''.join(len(block).to_bytes(2, 'little') + block for block in blocks)


def blocks_of(data: bytes, name: str = 'tape') -> tuple:
    """The `.tap`'s blocks, or ValueError with a sentence."""
    blocks, at = [], 0
    while at < len(data):
        if at + 2 > len(data):
            raise ValueError(f'{name}: the tape ends inside a block length.')
        length = data[at] | data[at + 1] << 8
        if not length or at + 2 + length > len(data):
            raise ValueError(f'{name}: a damaged block at byte {at} of the tape.')
        blocks.append(data[at + 2:at + 2 + length])
        at += 2 + length
    if not blocks:
        raise ValueError(f'{name}: an empty tape.')
    return tuple(blocks)


def model_of(name: str) -> str:
    return '128k' if re.search(r'128\s*k?\b', name, re.IGNORECASE) else '48k'


def _from_zip(path: Path) -> tuple[bytes, str]:
    import zipfile
    import zlib
    try:
        with zipfile.ZipFile(path) as bundle:
            names = [n for n in bundle.namelist() if not n.endswith('/') and Path(n).suffix.casefold() in EXTENSIONS]
            if len(names) != 1:
                raise ValueError(f'{path.name}: the ZIP must hold exactly one ZX Spectrum tape (.tap or .tzx).')
            if bundle.getinfo(names[0]).file_size > MAX_BYTES:
                raise ValueError(f'{path.name}: larger than any ZX Spectrum tape the converter reads.')
            return bundle.read(names[0]), names[0]
    except (zipfile.BadZipFile, RuntimeError, zlib.error, EOFError) as error:
        raise ValueError(f'{path.name}: not a readable ZIP ({error}).') from None


def zip_holds_tape(path: Path) -> bool:
    """True when a ZIP holds exactly one .tap or .tzx (its names only)."""
    import zipfile
    try:
        with zipfile.ZipFile(path) as bundle:
            return sum(Path(n).suffix.casefold() in EXTENSIONS for n in bundle.namelist() if not n.endswith('/')) == 1
    except (OSError, zipfile.BadZipFile):
        return False


def read_tape(path) -> Tape:
    """The tape at `path` (.tap, .tzx, or a ZIP holding one)."""
    path = Path(path)
    if path.suffix.casefold() == '.zip':
        data, member = _from_zip(path)
    else:
        if path.stat().st_size > MAX_BYTES:
            raise ValueError(f'{path.name}: larger than any ZX Spectrum tape the converter reads.')
        data, member = path.read_bytes(), ''
    model = model_of(member or path.name)
    segments = None
    if Path(member or path.name).suffix.casefold() == '.tzx':
        segments = zxs_tzx.parse(data, model, path.name)
        blocks = zxs_tzx.data_blocks(segments)
        if zxs_tzx.standard_tap(segments) is not None:
            segments = None
        form = 'tzx'
    else:
        blocks, form = blocks_of(data, path.name), 'tap'
    return Tape(path=path, data=data, sha256=hashlib.sha256(data).hexdigest(), model=model, blocks=blocks, member=member,
                format=form, segments=segments)


def boot_image(model: str) -> bytes:
    """The machine image of a Spectrum just switched on: every register as the Z80 leaves reset, the RAM clear, the ROM at 0000h."""
    from .zxs_build import zxs_image
    registers = {name: 0 for name in ('af', 'bc', 'de', 'hl', 'af_', 'bc_', 'de_', 'hl_', 'ix', 'iy', 'pc')}
    registers.update(sp=0xFFFF, af=0xFFFF, i=0, r=0, iff1=0, iff2=0, im=0)
    return zxs_image(Snapshot(path=Path('boot'), data=b'', sha256='0' * 64, format='tap', version=0, model=model,
                              hardware=model.upper(), registers=registers, border=7, port_7ffd=0 if model == '128k' else None,
                              ay_select=None, ay_registers=None, joystick=None, tstates=0, banks={}))


def load_script(model: str) -> str:
    """The keys that start the load from the machine's switch-on: `LOAD ""` on the 48K (J, symbol shift P twice, ENTER), ENTER on
    the 128K's « Tape Loader » (rows and bits as zxs_routes.KEYS)."""
    from .zxs_routes import KEYS

    def press(frame, key, up):
        row, bit = KEYS[key]
        return [(frame, row, bit, 1), (frame + up, row, bit, 0)]
    if model == '128k':
        events = press(250, 'ENTER', 8)
    else:
        events = press(150, 'J', 5)
        for start in (170, 200):                    # the two quotes: symbol shift held around P
            events += [(start, *KEYS['SYMBOL'], 1)] + press(start + 3, 'P', 5) + [(start + 11, *KEYS['SYMBOL'], 0)]
        events += press(230, 'ENTER', 5)
    return ''.join(f'{frame} key {row} {bit} {down}\n' for frame, row, bit, down in sorted(events))


def load(tape: Tape, reference_exe: Path, rom_path: Path, folder: Path, emit=print) -> tuple[bytes, dict]:
    """The tape loaded on the reference: the machine's image once it loaded, and what the load did (the report's record). Raises
    ValueError with a sentence when a block is never read."""
    from . import zxs_build
    folder.mkdir(parents=True, exist_ok=True)
    start = boot_image(tape.model)
    program = tape.segments is not None
    tape_file = folder / ('tape.segments' if program else 'tape.tap')
    image_file, script = folder / 'loaded.image', folder / 'load.inputs'
    tape_file.write_bytes(zxs_tzx.program(tape.segments) if program else tap_bytes(tape.blocks))
    image_file.unlink(missing_ok=True)
    script.write_text(load_script(tape.model), encoding='ascii', newline='\n')
    emit(f'ZX Spectrum: loading the tape on the reference machine ({len(tape.blocks)} block(s), {tape.model.upper()}).')
    report = zxs_build.run(reference_exe, rom_path, start,
                           ['--frames', str(LOAD_FRAMES), '--script', str(script),
                            '--tape-program' if program else '--tape', str(tape_file),
                            '--image-out', str(image_file), '--tape-settle', str(SETTLE_FRAMES)])
    record = report.get('tape') or {}
    if record.get('stop') == 'more blocks asked':
        raise ValueError(f'{tape.path.name}: the game asks for more than the tape holds (a part is missing, or it loads from '
                         'another tape).')
    if record.get('stop') in ('reset', 'load error'):
        raise ValueError(f'{tape.path.name}: the load failed ({"the program reset the machine" if record["stop"] == "reset" else "tape loading error"} '
                         'after a block): a loader this machine cannot follow, or a damaged tape.')
    if record.get('stop') != 'loaded' or not image_file.is_file():
        raise ValueError(f'{tape.path.name}: the tape did not load: {record.get("read", 0)} of {record.get("blocks", "?")} block(s) '
                         f'read on a {tape.model.upper()} (a game that loads more later, a loader that waits for a key, or one '
                         'this machine cannot follow).')
    image = image_file.read_bytes()
    tape_file.unlink(missing_ok=True)
    return image, {'format': tape.format, 'timing': 'custom' if program else 'standard', 'blocks': record['blocks'], 'flash_loaded': record['flash_loaded'], 'played': record['played'],
                   'image_frame': record['image_frame'], 'name': tape.name}


def snapshot_of(tape: Tape, image: bytes) -> Snapshot:
    """The loaded image as a Snapshot (the one zxs_build.zxs_image writes back byte for byte), the tape's SHA-256 its identity. A
    tape says nothing of a joystick: the routes and pads take the cursor keys, unless reviewed data says otherwise."""
    from .zxs_build import IMAGE_BYTES, IMAGE_HEADER, REGISTERS
    from .zxs_snapshot import JOYSTICKS
    if len(image) != IMAGE_BYTES or image[:4] != b'ZXS1':
        raise ValueError(f'{tape.path.name}: the loaded image is not a Spectrum image.')
    regs = {name: image[32 + 2 * i] | image[33 + 2 * i] << 8 for i, name in enumerate(REGISTERS)}
    regs.update(im=image[26], iff1=image[27], iff2=image[28], i=image[29], r=image[30])
    banks = {bank: image[IMAGE_HEADER + bank * PAGE:IMAGE_HEADER + (bank + 1) * PAGE] for bank in range(8)}
    if tape.model != '128k':
        banks = {bank: banks[bank] for bank in (5, 2, 0)}
    return Snapshot(path=tape.path, data=tape.data, sha256=tape.sha256, format=tape.format, version=0, model=tape.model,
                    hardware=tape.model.upper(), registers=regs, border=image[7] & 7,
                    port_7ffd=image[8] if tape.model == '128k' else None,
                    ay_select=image[9] if tape.model == '128k' else None,
                    ay_registers=tuple(image[10:26]) if tape.model == '128k' else None,
                    joystick=JOYSTICKS[image[6]] if image[6] < len(JOYSTICKS) else None,
                    tstates=int.from_bytes(image[56:60], 'little'), banks=banks, member=tape.member)
