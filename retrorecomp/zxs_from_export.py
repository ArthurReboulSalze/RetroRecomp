"""A ZX Spectrum snapshot written again from the machine image its exported game holds (rom_from_export).

A game of the Spectrum holds the machine as it starts (zxs_build.zxs_image): the memory whole, the registers, the ports; not the file. A `.z80` or
a `.sna` is that and little else: its compression is a fixed rule, and the few bits a conversion never reads (how a program wrote « interrupts on »,
the emulator's own settings) take a handful of values. So the file is written with each of them, the likeliest first, until its SHA-256 is the
game's identity. Nothing is taken without that proof. A tape leaves nothing of itself in the machine, and a `.szx` holds its maker's compression:
those games keep their original beside the program instead (kept_original), as every Spectrum game converted from 1.15.7 on does.

The values tried were read from the headers of 367 snapshots (formats' descriptions: the World of Spectrum `.z80` reference, the `.sna` layout);
no byte of a game is here. An interface module: no stamp hashes it.
"""
from __future__ import annotations

import hashlib
import itertools
import struct

from .zxs_build import IMAGE_BYTES, IMAGE_HEADER, INT_END, REGISTERS
from .zxs_snapshot import PAGE

MAX_TRIES = 60000                       # whole files hashed for one game: a few seconds
# The last bytes of a version 3 header: the Multiface and the ROM paging, then the keys of the player's own joystick (their places, their codes).
KEYS = tuple(bytes.fromhex('000000ffff' + keys) for keys in (
    '0301030203040308031031003200330034003500000000', '0410040804020404040136003700390038003000010000', '0301030203040308031031003200330034003500010000',
    '0301030203040308031031003200330034003500100000', '0301030203080304031031003200340033003500000000'))
# The sound chip's registers a 48K file carries without a 48K having one.
IDLE_AY = tuple(bytes.fromhex(text) for text in ('00' * 16, '00000000000000ff000000000000ff00', '00000000000000ff0000000000000000'))
MODES = {2: {'48K': 0, '48K + Interface 1': 1, '128K': 3, '128K + Interface 1': 4, '+2': 12, '16K': 0},
         3: {'48K': 0, '48K + Interface 1': 1, '48K + M.G.T.': 3, '128K': 4, '128K + Interface 1': 5, '128K + M.G.T.': 6, '+2': 12, '16K': 0}}


def packed(memory: bytes) -> bytes:
    """The `.z80` compression of `memory`: five equal bytes or more, two for ED, in four; the byte after a lone ED is never packed."""
    out, at, size = bytearray(), 0, len(memory)
    while at < size:
        value, end = memory[at], at + 1
        while end < size and end - at < 255 and memory[end] == value:
            end += 1
        run = end - at
        if run >= (2 if value == 0xED else 5):
            out += bytes((0xED, 0xED, run, value))
            at = end
        elif value == 0xED:
            out += memory[at:at + 2]
            at += 2
        else:
            out += memory[at:end]
            at = end
    return bytes(out)


class _Image:
    def __init__(self, image: bytes):
        if len(image) != IMAGE_BYTES or image[:4] != b'ZXS1':
            raise ValueError('not the machine image of a ZX Spectrum game')
        self.model = '16k' if image[5] else '128k' if image[4] else '48k'
        self.border, self.port, self.ay_select, self.ay = image[7], image[8], image[9], image[10:26]
        self.im, self.iff1, self.iff2, self.i, self.r = image[26:31]
        self.registers = dict(zip(REGISTERS, struct.unpack('<12H', image[32:56])))
        self.tstates, = struct.unpack('<I', image[56:60])
        self.banks = [image[IMAGE_HEADER + PAGE * n:IMAGE_HEADER + PAGE * (n + 1)] for n in range(8)]

    def word(self, *names: str) -> bytes:
        return b''.join(struct.pack('<H', self.registers[name]) for name in names)

    def pair(self, name: str) -> bytes:                     # A then F
        return struct.pack('>H', self.registers[name])


def _flags(value: int) -> tuple:
    return (0,) if not value else (255, 1)


def _z80_header(image: _Image, version: int):
    """(the first 30 bytes, how many values away from the likeliest) for each way a program may have written them."""
    compressed = (0x20, 0x30) if version == 1 else (0, 0x20, 0x10, 0x30, 0xF0)
    choices = [(0, 0x80), compressed if version > 1 else (*compressed, 0, 0x10), _flags(image.iff1), _flags(image.iff2),
               (0x00, 0x20, 0x10, 0x24, 0x04, 0x2C, 0x14, 0x30), (0, 1, 2, 3)]
    start = image.pair('af') + image.word('bc', 'hl') + (image.word('pc') if version == 1 else b'\0\0') + image.word('sp') + bytes((image.i,))
    middle = image.word('de', 'bc_', 'de_', 'hl_') + image.pair('af_') + image.word('iy', 'ix')
    for picked in itertools.product(*(range(len(choice)) for choice in choices)):
        top, high, one, two, info, joystick = (choice[n] for choice, n in zip(choices, picked))
        yield (start + bytes((image.r & 0x7F | top, high | image.border << 1 | image.r >> 7)) + middle
               + bytes((one, two, info | image.im | joystick << 6))), sum(picked)


def _z80_old(image: _Image):
    memory = image.banks[5] + image.banks[2] + image.banks[0]
    short = packed(memory) + b'\0\xED\xED\0'
    for header, distance in _z80_header(image, 1):
        yield distance, header, short if header[12] & 0x20 else memory


def _z80_new(image: _Image, version: int, hardware: str):
    mode = MODES[version].get(hardware)
    if mode is None:
        return
    large = image.model == '128k'
    modified = 0x80 if image.model == '16k' or (hardware == '+2' and mode != 12) else 0
    pages = range(3, 11) if large else (4, 5, 8)
    body = b''
    for page in pages:
        memory = image.banks[page - 3 if large else {4: 2, 5: 0, 8: 5}[page]]
        block = packed(memory)
        body += struct.pack('<HB', len(block), page) + block
    ports = (image.port,) if large else (0, 7, 16, 48, 23)
    selects = tuple(image.ay_select | high << 4 for high in (0, 13)) if large else (0, 14)
    sounds = (bytes(image.ay),) if large or any(image.ay) else IDLE_AY
    tail = b''
    if version == 3:
        quarter = 17727 if large else 17472
        # zxs_snapshot: tstates = ((high + 1) % 4 + 1) * quarter - (low + 1)
        turn, rest = divmod(image.tstates, quarter)
        tail = struct.pack('<HB', quarter - 1 - rest, (turn - 1) % 4)
    choices = [ports, (0, 2, 3, 1), selects, sounds, KEYS if version == 3 else (b'',)]
    seconds = []
    for picked in itertools.product(*(range(len(choice)) for choice in choices)):
        port, flags, select, sound, keys = (choice[n] for choice, n in zip(choices, picked))
        text = image.word('pc') + bytes((mode, port, 0, flags | modified, select)) + sound + tail + keys
        seconds.append((sum(picked), struct.pack('<H', len(text)) + text))
    for header, distance in _z80_header(image, version):
        for more, second in seconds:
            yield distance + more, header + second, body


def _sna(image: _Image):
    large = image.model == '128k'
    banks, sp = list(image.banks), image.registers['sp']
    if not large:
        # The program counter is on the stack of the file, below where the game's stack starts: the memory there is the file's own.
        sp = (sp - 2) & 0xFFFF
        registers = {**image.registers, 'sp': sp}
    else:
        registers = image.registers
    word = lambda *names: b''.join(struct.pack('<H', registers[name]) for name in names)
    page = banks[image.port & 7 if large else 0]
    tail = b''
    if large:
        rest = [bank for n, bank in enumerate(banks) if n not in (5, 2, image.port & 7)]
        tail = word('pc') + bytes((image.port, 0)) + b''.join(rest)
    for number, (other, high) in enumerate(itertools.product(range(4), (0, 0xF8))):
        interrupts = (4 if image.iff2 else 0) | other | high
        yield number, bytes((image.i,)) + word('hl_', 'de_', 'bc_', 'af_', 'hl', 'de', 'bc', 'iy', 'ix') + bytes((interrupts, image.r)) \
            + word('af', 'sp') + bytes((image.im, image.border)), banks[5] + banks[2] + page + tail


def rebuild(image: bytes, rom: dict, identity: str) -> bytes | None:
    """The snapshot whose SHA-256 is `identity`, from its game's machine image and what the report says of the file (`rom`); None when it cannot
    be written again."""
    machine, form, size = _Image(image), rom.get('format'), rom.get('bytes')
    if form == 'sna':
        ways = _sna(machine)
    elif form == 'z80' and rom.get('version') == 1:
        ways = _z80_old(machine)
    elif form == 'z80' and rom.get('version') in (2, 3):
        if rom['version'] == 3 and machine.tstates == INT_END[machine.model]:
            return None                                     # the file's own counter was out of range, and is not in the game
        ways = _z80_new(machine, rom['version'], str(rom.get('hardware')))
    else:
        return None
    # The likeliest first; a file of another length is not the one.
    tried = sorted((way for way in ways if size in (None, len(way[1]) + len(way[2]))), key=lambda way: way[0])
    for _, header, body in tried[:MAX_TRIES]:
        data = header + body
        if hashlib.sha256(data).hexdigest() == identity:
            return data
    return None
