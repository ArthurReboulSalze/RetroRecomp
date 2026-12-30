"""The Amiga CD32 and the CDTV on RR-Chips against the same consoles on vAmiga's chips, on random programs: no ROM, no Kickstart, no game.

    python -B tools/amiga_cd32_chips_selftest.py [--machine cdtv] [--programs N] [--first N] [--frames N] [--ntsc] [--work FOLDER]

Each program is authored here from its number, in place of the console's two ROMs, with a disc of a data track and a track of sound. It draws a screen,
blits, reads the board's registers (Akiko, or the CDTV's DMAC and 6525) and writes to them in bytes, words and longs, sends the drive commands and lets
it write its answers and its sectors into the memory, takes the level 2 interrupt, runs code from the extended ROM and executes RESET. Both machines
(native/amiga_cd32: RR_CD_CORE) run it, and every frame is compared: the processor's registers with the clock and the memory of the saves, the chip RAM and
the picture. The first frame, which ends before the first instruction, is compared for its memory and picture only. What the comparison shows is equality with
vAmiga (RR_LIKE_VAMIGA: its known habits are followed), not with the hardware. The sound is not compared: vAmiga leaves out some samples.
"""
import argparse
import os
import random
import struct
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for place in (ROOT, ROOT / 'tools'):
    if str(place) not in sys.path:
        sys.path.insert(0, str(place))

from amiga_display_selftest import Assembler  # noqa: E402

CODE, LOG, SCREEN, DISC_BLOCKS, RINGS, STACK, LIST = 0x10000, 0x8000, 0x20000, 0x60000, 0x70000, 0x100000, 0x9000
CUSTOM, AKIKO, DMAC = 0xDFF000, 0xB80000, 0xE90000
DATA_SECTORS, SOUND_SECTORS = 400, 300
COLUMNS = ('registers and clock', 'chip RAM', 'picture')


class Code(Assembler):
    """A5 is the custom chips', A4 the board's, A3 the log: a ring of 4 KiB the results go to."""

    def custom(self, register: int, value: int) -> None:
        self.w(0x3B7C, value, register)                         # move.w #value,register(a5)

    def custom_long(self, register: int, value: int) -> None:
        self.w(0x2B7C)
        self.l(value)
        self.w(register)

    def board_write(self, offset: int, size: int, value: int) -> None:
        self.w({1: 0x197C, 2: 0x397C, 4: 0x297C}[size])         # move.size #value,offset(a4)
        self.l(value) if size == 4 else self.w(value & (0xFF if size == 1 else 0xFFFF))
        self.w(offset)

    def board_read(self, offset: int, size: int, d: int) -> None:
        self.w({1: 0x102C, 2: 0x302C, 4: 0x202C}[size] | d << 9, offset)

    def keep(self, d: int, at: int) -> None:
        self.w(0x2740 | d, at)                                  # move.l dn,at(a3)


def bcd(value: int) -> int:
    return value // 10 << 4 | value % 10


def place(sector: int) -> bytes:
    sector += 150
    return bytes((bcd(sector // 4500), bcd(sector // 75 % 60), bcd(sector % 75)))


def command(body: bytes) -> bytes:
    return body + bytes([0xFF - sum(body) & 0xFF])


def akiko_ring(r: random.Random) -> bytes:
    """256 bytes of whole commands for Akiko's drive, and what is left over at the end. In half the programs only the first moves the head: it arrives."""
    out = b''
    if r.random() < 0.5:
        first, last = r.randrange(DATA_SECTORS - 200), DATA_SECTORS + r.randrange(SOUND_SECTORS // 2)
        out = r.choice((command(b'\x14' + place(first) + place(first + 190) + bytes([0x80, r.choice((0, 0x40)), 0, 0, 0])),
                        command(b'\x14' + place(last) + place(last + r.choice((20, 140))) + bytes(5))))
        while len(out) < 256:
            out += command(bytes([r.randrange(16) << 4 | r.choice((0, 3, 6, 7))]))
        return out[:256]
    while len(out) < 256:
        tag = r.randrange(16) << 4
        first, last = r.randrange(DATA_SECTORS - 40), DATA_SECTORS + r.randrange(SOUND_SECTORS // 2)
        out += r.choice((lambda: command(bytes([tag | 0])), lambda: command(bytes([tag | 1])), lambda: command(bytes([tag | 2])), lambda: command(bytes([tag | 3])),
                         lambda: command(bytes([tag | 4]) + place(first) + place(first + 30) + bytes([0x80, r.choice((0, 0x40)), 0, 0, 0])),
                         lambda: command(bytes([tag | 4]) + place(first) + place(first + 30) + bytes([0x80, 0x40, 0, 0, 0])),
                         lambda: command(bytes([tag | 4]) + place(last) + place(last + 60) + bytes([0, 0, 0, 0, 0])),
                         lambda: command(bytes([tag | 4]) + bytes(3) + place(0) + bytes(5)),
                         lambda: command(bytes([tag | 5, r.choice((0, 1, 0x80, 0x81))])), lambda: command(bytes([tag | 6])), lambda: command(bytes([tag | 7]))))()
    return out[:256]


def screen(code: Code, r: random.Random, aga: bool) -> None:
    code.custom(0x08E, 0x2C81), code.custom(0x090, 0x2CC1)
    code.custom(0x092, 0x38), code.custom(0x094, 0xD0)
    planes = r.randrange(1, 7)
    code.custom(0x100, 0x200 | planes << 12 | r.choice((0, 0, 0x400)))         # one playfield or two
    code.custom(0x102, r.randrange(256)), code.custom(0x104, 0x24), code.custom_long(0x108, 0)
    if aga:
        code.custom(0x106, 0x0C00), code.custom(0x1FC, r.choice((0, 0, 1, 3)))
    for n in range(6):
        code.custom_long(0x0E0 + 4 * n, SCREEN + 0x2000 * n)
    for n in range(16):
        code.custom(0x180 + 2 * r.randrange(32), r.randrange(0x1000))


def step(code: Code, r: random.Random, machine: str, base: int, resets: bool) -> None:
    """One random thing a program does. D0 to D5 are its values, D7 its loop's, A0 to A2 its places in the RAM."""
    d, s = r.randrange(6), r.randrange(6)
    size = r.choice((1, 2, 4))
    log = 4 * r.randrange(0x3F0)
    kind = r.randrange(23)
    if kind == 0:
        code.w(0xD080 | d << 9 | s)                             # add.l ds,dd
    elif kind == 1:
        code.w(0xC0C0 | d << 9 | s)                             # mulu ds,dd
    elif kind == 2:
        code.w(0x2028 | d << 9 | r.randrange(3), 4 * r.randrange(0x400))        # move.l d16(an),dd
    elif kind == 3:
        code.w(0x2140 | r.randrange(3) << 9 | s, 4 * r.randrange(0x400))        # move.l ds,d16(an)
    elif kind == 4:
        code.w(0x7000 | 6 << 9 | r.randrange(1, 60), 0x51CE, 0xFFFE)            # moveq #n,d6 ; dbra d6,*
    elif kind == 5:
        code.w(0x302D | d << 9, r.choice((0x002, 0x006, 0x01E, 0x01C, 0x016, 0x00A)))
        code.keep(d, log)
    elif kind == 6:                                             # a copy by the Blitter, after the one before
        code.wait_blitter()
        code.custom_long(0x040, r.choice((0x09F00000, 0x0FCA0000, 0x01000000, 0x0D3C0000)))
        code.custom_long(0x044, 0xFFFFFFFF), code.custom_long(0x064, r.randrange(32) << 1)
        code.custom_long(0x050, SCREEN + 2 * r.randrange(0x4000)), code.custom_long(0x054, SCREEN + 2 * r.randrange(0x4000))
        code.custom_long(0x04C, SCREEN + 2 * r.randrange(0x4000)), code.custom_long(0x048, SCREEN + 2 * r.randrange(0x4000))
        code.custom(0x058, r.randrange(1, 80) << 6 | r.randrange(1, 32))
    elif kind == 7:
        code.w(0x1039 | d << 9)                                 # move.b a CIA's register,dd
        # Not the event counter: how soon vAmiga shows a new count there depends on whether its CIA is asleep.
        code.l(r.choice((0xBFE001, 0xBFE401, 0xBFE501, 0xBFD400)))
        code.keep(d, log)
    elif kind == 8:                                             # CIA A's pin 0: the ROM's overlay, or the mute of the disc's sound
        code.w(0x13FC, 2 | (machine == 'cd32' and r.random() < 0.7))
        code.l(0xBFE001)
    elif kind == 9:                                             # code and data in the extended ROM
        code.w(0x4EB9)
        code.l(base + 0x100)
        code.w(0x2039 | d << 9)
        code.l(base + 4 * r.randrange(0x4000))
        code.keep(d, log)
    elif kind == 10 and resets and r.random() < 0.15:           # RESET, from the Kickstart: the overlay may come back
        code.w(0x4EB9)
        code.l(0xF80010 if machine == 'cd32' else 0xFC0010)
    elif kind == 11:
        code.w(0x46FC, 0x2000 | r.choice((0, 0, 0, 0x100, 0x200, 0x300)))      # move #n,sr
    elif kind == 20:                                            # among the CIAs' addresses, where one answers or none: a Kickstart looks there too
        wide = r.random() < 0.7
        code.w((0x3039 if wide else 0x1039) | d << 9)           # move.w or move.b,dd
        code.l(r.choice((0xA00000, 0xA80000, 0xBF0000)) | r.choice((0xD200, 0xE200, 0xF200, 0xF300)) | (0 if wide else r.randrange(2)))
        code.keep(d, log)
    elif kind == 21:                                            # a write where an Amiga 2000 has its clock, or VPOSW: at 60 Hz a long line becomes a short one
        if r.random() < 0.5:
            code.w(0x4239)                                      # clr.b
            code.l(0xDC0000 + r.randrange(64))
        else:
            code.custom(0x02A, 0x8000)
    elif kind == 22:                                            # where the second playfield's colours begin, in the middle of a line
        code.custom(0x106, r.randrange(8) << 10)
    elif machine == 'cd32':
        akiko_step(code, r, kind, d, size, log)
    else:
        dmac_step(code, r, kind, d, size, log)


def akiko_step(code: Code, r: random.Random, kind: int, d: int, size: int, log: int) -> None:
    if kind == 12:                                              # any register read
        offset = r.randrange(0, 0x40 - size + 1) & -min(size, 2)
        code.board_read(offset, size, d)
        code.keep(d, log)
    elif kind == 13:                                            # the converter
        for n in range(r.choice((3, 8))):
            code.board_write(0x38, 4, r.getrandbits(32))
        for n in range(r.choice((2, 8))):
            code.board_read(0x38, 4, d)
            code.keep(d, log + 4 * n)
    elif kind == 14:                                            # the lines of the saves' memory
        for n in range(r.randrange(1, 12)):
            code.board_write(0x30, 4, r.randrange(4) << 14 | (r.randrange(4) << 30))
        code.board_read(0x30, 1, d)
        code.keep(d, log)
    elif kind == 15:                                            # more commands, or room for more answers
        code.board_write(r.choice((0x1D, 0x1F)), 1, r.randrange(256))
    elif kind == 16:
        code.board_write(0x20, 2, r.getrandbits(16))
    elif kind == 17:
        code.board_write(0x08, 4, r.getrandbits(8) << 24)
    elif kind == 18:
        code.board_write(0x24, 4, r.choice((0x6D800000, 0xED800000, 0x69800000, 0x68000000, r.getrandbits(32))))
    else:                                                       # a byte for the drive by the processor, and one back
        code.board_write(0x28, 1, r.randrange(256))
        code.board_read(0x28, 1, d)
        code.keep(d, log)


def dmac_step(code: Code, r: random.Random, kind: int, d: int, size: int, log: int) -> None:
    if kind == 12:
        offset = r.randrange(0, 0x100 - size + 1) & -min(size, 2)
        code.board_read(offset, size, d)
        code.keep(d, log)
    elif kind == 13:                                            # the 6525
        code.board_write(0xB1 + 2 * r.randrange(8), 1, r.randrange(256))
    elif kind == 14:                                            # the memory a battery keeps
        code.w(0x23C0 | d)
        code.l(0xDC8000 + 4 * r.randrange(512))
        code.w(0x2039 | d << 9)
        code.l(0xDC8000 + 4 * r.randrange(512))
        code.keep(d, log)
    elif kind == 15:                                            # a command, byte by byte, with the drive selected
        code.board_write(0xB3, 1, 0x00)
        first = r.randrange(DATA_SECTORS - 40)
        sent = r.choice((bytes([0x81] + [0] * 6), bytes([0x83] + [0] * 6), bytes([0x87] + [0] * 6), bytes([0x82] + [0] * 6),
                         b'\x02' + first.to_bytes(3, 'big') + b'\0\x08\0', b'\x09' + (DATA_SECTORS + 5).to_bytes(3, 'big') + (DATA_SECTORS + 90).to_bytes(3, 'big')))
        for byte in sent:
            code.board_write(0xA1, 1, byte)
        code.board_write(0xB3, 1, 0x03)
    elif kind == 16:                                            # a transfer: how much, to where, on
        code.board_write(0x80, 4, r.choice((1024, 1170, 2048)))
        code.board_write(0x84, 4, DISC_BLOCKS + 2 * r.randrange(0x4000))
        code.board_write(0x42, 2, r.choice((0x90, 0x80, 0x10)))
        code.board_write(0xE0, 2, 0)
    elif kind == 17:
        code.board_write(r.choice((0xE2, 0xE4, 0xE8)), 2, 0)
    elif kind == 18:
        code.board_write(0x42, 2, r.choice((0, 0x90, 0x10)))
    else:
        code.board_read(0xA1, 1, d)
        code.keep(d, log)


def roms(number: int, machine: str) -> tuple[bytes, bytes]:
    """The two ROMs of a program: the start and RESET's own code in the first, some code and noise in the second."""
    r = random.Random(f'{machine}-{number}')
    aga = machine == 'cd32'
    size, base = (0x80000, 0xE00000) if aga else (0x40000, 0xF00000)
    kick = 0x1000000 - size

    # The program, in chip RAM.
    main = Code(CODE)
    screen(main, r, aga)
    top = main.here
    resets = r.random() < 0.5
    for _ in range(260):
        step(main, r, machine, base, resets)
    if r.random() < 0.3:
        main.w(0x4E72, 0x2000)                                  # stop #$2000: until an interrupt
    main.jmp_abs(top)
    # The level 2 interrupt: who asked, noted; the CIA's and the board's put out. Then the level 3's.
    level2 = Code(0x2000)
    level2.w(0x48E7, 0xC018)                                    # movem.l d0-d1/a3-a4,-(sp)
    level2.w(0x47F9), level2.l(LOG)
    level2.w(0x49F9), level2.l(AKIKO if aga else DMAC)
    level2.w(0x1039), level2.l(0xBFED01)
    level2.keep(0, 0xFC4)
    if aga:
        level2.board_read(0x04, 4, 1)
        level2.keep(1, 0xFC8)
        level2.board_write(0x08, 4, 0)
    else:
        level2.board_read(0x40, 2, 1)
        level2.keep(1, 0xFC8)
        level2.board_write(0xE4, 2, 0)
        level2.board_read(0xBF, 1, 1)
        level2.board_write(0xBF, 1, 0)
    level2.w(0x52AB, 0xFC0)                                     # addq.l #1,$fc0(a3)
    level2.move_w_imm_abs(0x0008, CUSTOM + 0x09C)
    level2.w(0x4CDF, 0x1803, 0x4E73)                            # movem.l (sp)+,d0-d1/a3-a4 ; rte
    level3 = Code(0x2100)
    level3.w(0x52B9), level3.l(LOG + 0xFD0)
    for n in range(6):
        level3.move_l_imm_abs(SCREEN + 0x2000 * n, CUSTOM + 0x0E0 + 4 * n)
    level3.move_w_imm_abs(0x0070, CUSTOM + 0x09C)
    level3.w(0x4E73)

    # The start, in the ROM: stack and first address, then at +$10 the way every RESET takes, and the first time after it all the rest.
    start = Code(kick + 16)
    # move sr,-(sp) ; move #$2700,sr ; no interrupt waits when RESET comes: vAmiga's processor goes on seeing its level for ever ; reset
    start.w(0x40E7, 0x46FC, 0x2700, 0x33FC, 0x4000), start.l(CUSTOM + 0x09A), start.w(*[0x4E71] * 8, 0x4E70)
    start.w(0x13FC, 3), start.l(0xBFE201)
    start.w(0x13FC, 2), start.l(0xBFE001)
    start.w(0x4BF9), start.l(CUSTOM)
    start.w(0x49F9), start.l(AKIKO if aga else DMAC)
    start.w(0x47F9), start.l(LOG)
    if aga:
        start.board_write(0x10, 4, DISC_BLOCKS), start.board_write(0x14, 4, RINGS)
        start.board_write(0x24, 4, 0x6D800000), start.board_write(0x20, 2, 0xFFFF)
        start.board_write(0x1F, 1, 200), start.board_write(0x1D, 1, r.randrange(256)), start.board_write(0x08, 4, 0x3E000000)
    else:
        start.w(0x13FC, 0xE9), start.l(0xE80048)                # the board's place
        start.board_write(0xBD, 1, r.choice((0xF1, 0x91))), start.board_write(0xBB, 1, 0x1F)   # the 6525 as the ROM's driver sets it, or nearly
        start.board_write(0xB9, 1, 0xE3), start.board_write(0xB3, 1, 0x03), start.board_write(0x42, 2, 0x90)
    start.w(0x13FC, 0x82), start.l(0xBFED01)                    # CIA A's timer B may interrupt, and runs
    start.w(0x13FC, r.randrange(256)), start.l(0xBFE601)
    start.w(0x13FC, r.randrange(8, 64)), start.l(0xBFE701)
    start.w(0x13FC, 0x11), start.l(0xBFEF01)
    start.custom(0x096, 0x8000 | r.choice((0x0240, 0x0340, 0x0341, 0x0740))), start.custom(0x09A, 0xC028)
    start.w(0x46DF, 0x4E75)                                     # move (sp)+,sr ; rts
    after = Code(start.here)
    after.w(0x46FC, 0x2700)
    after.w(0x13FC, 3), after.l(0xBFE201)
    after.w(0x13FC, 2), after.l(0xBFE001)
    copied, tables = [(CODE, main), (0x2000, level2), (0x2100, level3)], []
    for value, vector in ((0x2000, 26), (0x2100, 27)):
        after.move_l_imm_abs(value, 4 * vector)
    for n in range(2, 12):
        after.move_l_imm_abs(CODE, 4 * n)                       # a fault starts the program again
    data = [(at, struct.pack(f'>{len(code.words)}H', *code.words)) for at, code in copied]
    if aga:
        data.append((RINGS + 0x200, akiko_ring(r)))
    data.append((SCREEN, bytes(r.randrange(256) for _ in range(0x1000))))
    data.append((SCREEN + 0x5000, bytes(r.randrange(256) for _ in range(0x1000))))
    at = 0x4000
    for to, some in data:
        some += bytes(-len(some) % 4)
        tables.append((at, some))
        after.w(0x41F9), after.l(kick + at)                     # lea from,a0 ; lea to,a1 ; move.w #n,d0
        after.w(0x43F9), after.l(to)
        after.w(0x303C, len(some) // 4 - 1)
        after.w(0x22D8, 0x51C8, 0xFFFC)                         # move.l (a0)+,(a1)+ ; dbra
        at += len(some)
    for n, value in enumerate((SCREEN, SCREEN + 0x3000, 0x30000)):
        after.w(0x41F9 | n << 9), after.l(value)
    after.w(0x4EB9), after.l(kick + 16)                         # the same way
    after.w(0x46FC, 0x2000)
    after.jmp_abs(CODE)
    image = bytearray(size)
    struct.pack_into('>II', image, 0, STACK, after.origin)
    for origin, code in ((start.origin, start), (after.origin, after)):
        struct.pack_into(f'>{len(code.words)}H', image, origin - kick, *code.words)
    assert after.here < kick + 0x4000 and at < size
    for at, some in tables:
        image[at:at + len(some)] = some
    more = bytearray(r.randbytes(0x20000)) + bytes(size - 0x20000)
    inside = Code(base + 0x100)                                 # a loop the processor reads from the extended ROM
    inside.w(0x7C00 | r.randrange(4, 40), 0x5283, 0x2743, 0xFE0, 0x51CE, 0xFFF8, 0x4E75)      # moveq ; addq.l #1,d3 ; move.l d3,$fe0(a3) ; dbra ; rts
    struct.pack_into(f'>{len(inside.words)}H', more, 0x100, *inside.words)
    return bytes(image), bytes(more)


def disc_pack_of(folder: Path) -> Path:
    from retrorecomp import amiga_cd32_disc, disc_pack
    noise = random.Random('disc')
    (folder / 'disc.bin').write_bytes(noise.randbytes(2048 * DATA_SECTORS))
    wave = b''.join(struct.pack('<hh', (n * 97 % 20000) - 10000, (n * 61 % 16000) - 8000) for n in range(588 * SOUND_SECTORS))
    (folder / 'sound.bin').write_bytes(wave)
    cue = folder / 'disc.cue'
    cue.write_text('FILE "disc.bin" BINARY\n  TRACK 01 MODE1/2048\n    INDEX 01 00:00:00\nFILE "sound.bin" BINARY\n  TRACK 02 AUDIO\n    INDEX 01 00:00:00\n', encoding='ascii')
    disc = amiga_cd32_disc.open_disc(cue)
    try:
        disc_pack.write([disc], folder / 'disc.pack')
    finally:
        disc.close()
    return folder / 'disc.pack'


def differences(ours: str, reference: str) -> list[str]:
    """What differs, by column: how many frames, and the first.

    vAmiga has no picture of a frame a RESET cuts short, and shows a pattern of its own. Every program's first RESET is in the second frame."""
    rows = [[line.split() for line in text.splitlines()] for text in (ours, reference)]
    if len(rows[0]) != len(rows[1]) or not rows[0]:
        return [f'{len(rows[0])} frames, and {len(rows[1])} of the reference']
    out, undrawn = [], rows[1][min(1, len(rows[1]) - 1)][2]
    for column, name in enumerate(COLUMNS):
        bad = [n + 1 for n, (one, other) in enumerate(zip(*rows)) if one[column] != other[column] and (n or column) and not (name == 'picture' and other[column] == undrawn)]
        if bad:
            out.append(f'{name}: {len(bad)} frames, the first is {bad[0]}')
    return out


def play(program: Path, folder: Path, name: str, words: list, **more) -> str:
    out = folder / f'{name}.txt'
    env = {key: value for key, value in os.environ.items() if key != 'RR_LIKE_VAMIGA'}
    subprocess.run([str(word) for word in (program, *words, '--hashes', out)], check=True, stdout=subprocess.DEVNULL, env={**env, **more}, timeout=900,
                   creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0)
    return out.read_text(encoding='ascii')


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--machine', choices=('cd32', 'cdtv'), default='cd32')
    parser.add_argument('--programs', type=int, default=40)
    parser.add_argument('--first', type=int, default=0, help='the number of the first program: another number, other programs')
    parser.add_argument('--frames', type=int, default=150)
    parser.add_argument('--ntsc', action='store_true')
    parser.add_argument('--jobs', type=int, default=max(1, (os.cpu_count() or 2) // 2))
    parser.add_argument('--work', type=Path, default=ROOT / '.build' / 'amiga-cd32')
    parser.add_argument('--keep', type=Path, help='a folder for the ROMs and the numbers of the programs that differ')
    args = parser.parse_args()
    from amiga_cd32_reference import build
    reference, ours = (build(args.work.resolve(), machine=args.machine, core=core) for core in ('vamiga', 'chips'))
    bad = 0
    with tempfile.TemporaryDirectory() as shared:
        pack = disc_pack_of(Path(shared))

        def one(number: int) -> tuple[int, list[str], dict[str, bytes]]:
            with tempfile.TemporaryDirectory() as name:
                folder = Path(name)
                files = dict(zip(('kickstart.rom', 'extended.rom'), roms(number, args.machine)))
                for file, data in files.items():
                    (folder / file).write_bytes(data)
                words = ['--kickstart', folder / 'kickstart.rom', '--extended', folder / 'extended.rom', '--disc', pack, '--frames', args.frames, *(['--ntsc'] if args.ntsc else [])]
                texts = [play(reference, folder, 'reference', words), play(ours, folder, 'ours', words, RR_LIKE_VAMIGA='1')]
                return number, differences(texts[1], texts[0]), {**files, 'reference.txt': texts[0].encode(), 'ours.txt': texts[1].encode()}

        with ThreadPoolExecutor(args.jobs) as pool:
            for number, found, files in pool.map(one, range(args.first, args.first + args.programs)):
                if not found:
                    continue
                bad += 1
                print(f'program {number}: ' + '; '.join(found), flush=True)
                if args.keep:
                    (args.keep / str(number)).mkdir(parents=True, exist_ok=True)
                    for file, data in files.items():
                        (args.keep / str(number) / file).write_bytes(data)
    print(f'{args.machine}{", 60 Hz" if args.ntsc else ""}: {args.programs - bad} of {args.programs} programs equal to vAmiga, {args.frames} frames each')
    return int(bad > 0)


if __name__ == '__main__':
    sys.exit(main())
