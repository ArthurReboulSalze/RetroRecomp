"""The boot of the Sega 32X adapter, written for this project: what a conversion puts where the machine has its three boot ROMs.

The adapter holds a ROM for each SH-2 and 256 bytes of vectors for the 68000. Ours are small programs written here, from what the cartridge's own
module header says and from the description of the start in ChaotixRecompiled (MIT): no byte of Sega's is in them. The master clears SDRAM, copies the
SH-2 program there, adds up the cartridge, puts the sum and "M_OK" in the communication ports and starts; the slave waits for the master, writes "S_OK" and starts.
The sum is really computed there: it takes about a second, and a game may count on that. Motocross Championship's 68000 is still preparing the adapter meanwhile; with an
answer given at once it took the frame buffer back from a SH-2 that had already started, and the picture stopped for good (13 December 2026).

What they leave was compared with what a player's own files leave on the same board (2 December 2026, the files run from outside the project, only their
effects looked at): the stacks, GBR, R14, the cache, the bus registers, SDRAM and the ports are the same. The security check is
not here (docs/SEGA_32X.md). The player's own files are not needed.
"""
from __future__ import annotations

# The sources the board (native/s32x_machine/) and this boot follow: licenses/s32x-machine.md.
ARES_REVISION = '1875ec6ec4942e162b1ac84ed482dc8d960ed69f'
CHAOTIX_REVISION = 'cddc8737e91f2bca2ea76b9940ae44f344b72dc9'
MAME_REVISION = 'c73201ecb503da24faa6b3492e4353b9765da9d6'          # of src/mame/shared/mega32x.cpp

MASTER_BYTES, SLAVE_BYTES, VECTOR_BYTES = 2048, 1024, 256
START = 0x140, 0x240                    # where each program begins, behind the 80 vectors that can be taken before a game sets its own; no address has two codes
HEADER = 0x220003D4                     # in the module header: source, destination, length, entries, vector bases (cache-through)
CARTRIDGE, SDRAM, ADAPTER, PORTS = 0x22000000, 0x26000000, 0x20004000, 0x20004020
M_OK, S_OK = int.from_bytes(b'M_OK', 'big'), int.from_bytes(b'S_OK', 'big')
STACKS = 0x06040000, 0x0603F800         # the start leaves these, whatever the vector tables say
BUS = 0xFFFFFFE0, ((0, 0x0001), (1, 0x00A8), (2, 0x0055), (3, 0x0AB8), (4, 0x0008), (6, 0x0059))       # BCR1, BCR2, WCR, MCR, RTCSR, RTCOR
CACHE = 0xFFFFFE92


def _assemble(origin: int, lines: list) -> bytes:
    """Words, labels (str), ('bt', 'bf', 'bra', label) branches and ('lit', register, value) loads; the constants follow the code."""
    labels, at = {}, origin
    for line in lines:
        if isinstance(line, str):
            labels[line] = at
        else:
            at += 2
    at += at & 2
    pool: dict[int, int] = {}
    for line in lines:
        if isinstance(line, tuple) and line[0] == 'lit':
            pool.setdefault(line[2], at + 4 * len(pool))
    out, pc = bytearray(), origin
    for line in lines:
        if isinstance(line, str):
            continue
        if isinstance(line, tuple):
            if line[0] == 'lit':
                word = 0xD000 | line[1] << 8 | (pool[line[2]] - (pc + 4 & ~3)) // 4
            else:
                distance = (labels[line[1]] - pc - 4) // 2
                word = {'bra': 0xA000 | distance & 0xFFF, 'bf': 0x8B00 | distance & 0xFF, 'bt': 0x8900 | distance & 0xFF}[line[0]]
        else:
            word = line
        out += word.to_bytes(2, 'big')
        pc += 2
    if len(out) & 2:
        out += b'\0\x09'
    return bytes(out) + b''.join(value.to_bytes(4, 'big') for value in pool)


def summed_words(rom: bytes) -> int:
    """How many words of the cartridge the start adds up for the 68000: from $200 to the end its header gives, and none when the header's own sum is 0."""
    if rom[0x18E:0x190] == bytes(2):
        return 0
    return max(0, (min(int.from_bytes(rom[0x1A4:0x1A8], 'big') + 1 & ~1, len(rom) & ~1) - 0x200) // 2)


def _rom(size: int, lines: list, cpu: int) -> bytes:
    """A boot ROM: every vector to a BRA to itself but the reset's, then the program."""
    start = START[cpu]
    code = _assemble(start, lines)
    stop = start + len(code)
    image = bytearray(start.to_bytes(4, 'big') + STACKS[cpu].to_bytes(4, 'big') + stop.to_bytes(4, 'big') * (start // 4 - 2) + code + bytes((0xAF, 0xFE, 0x00, 0x09)))
    assert len(image) <= size
    return bytes(image.ljust(size, b'\0'))


def _start(entry: int, vbr: int, word: int, port: int) -> list:
    """R8 = the header: the program's vector base, GBR = R14 = the adapter, the cache emptied and on, the answer in a port, then the entry."""
    return [('lit', 8, HEADER),
            0x5680 | vbr,               # MOV.L @(vbr,R8),R6
            0x5480 | entry,             # MOV.L @(entry,R8),R4
            0x462E,                     # LDC R6,VBR
            ('lit', 14, ADAPTER), 0x4E1E,                               # LDC R14,GBR
            ('lit', 1, CACHE), 0xE011, 0x2100,                          # MOV #$11,R0 ; MOV.B R0,@R1
            ('lit', 9, PORTS), ('lit', 0, word), 0x1900 | port,         # MOV.L R0,@(port,R9)
            0x442B, 0x0009]             # JMP @R4 ; NOP


def _bus() -> list:
    """The bus state controller: each register takes its word behind the key $A55A."""
    base, rows = BUS
    return [('lit', 1, base), *(line for index, value in rows for line in (('lit', 0, 0xA55A0000 | value), 0x1100 | index))]   # MOV.L R0,@(index,R1)


def master(rom: bytes) -> bytes:
    words = summed_words(rom)
    return _rom(MASTER_BYTES, [
        ('lit', 9, PORTS), 0xE000, 0x2902,                              # the first port cleared: an answer of an earlier start says nothing
        *_bus(),
        ('lit', 2, SDRAM), ('lit', 3, 0x10000), 0xE000,
        'clear', 0x2202, 0x4310, 0x7204, ('bf', 'clear'),               # MOV.L R0,@R2 ; DT R3 ; ADD #4,R2
        ('lit', 8, HEADER), 0x6186, 0x6286, 0x6386,                     # R1, R2, R3 = source, destination, length
        ('lit', 0, CARTRIDGE), 0x210B, ('lit', 0, SDRAM), 0x220B,       # in the cartridge (OR: one cartridge names SDRAM), in SDRAM
        0x4301, 0x2338, ('bt', 'done'),                                 # SHLR R3 ; TST R3,R3
        'copy', 0x6015, 0x2201, 0x4310, 0x7202, ('bf', 'copy'),         # MOV.W @R1+,R0 ; MOV.W R0,@R2 ; DT R3 ; ADD #2,R2
        'done', 0xE200, ('lit', 1, CARTRIDGE + 0x200), ('lit', 3, words), 0x2338, ('bt', 'summed'),        # R2 = the sum ; TST R3,R3
        'sum', 0x6015, 0x320C, 0x4310, ('bf', 'sum'),                   # MOV.W @R1+,R0 ; ADD R0,R2 ; DT R3
        'summed', ('lit', 9, PORTS), 0x6023, 0x8194,                    # MOV R2,R0 ; MOV.W R0,@(8,R9): the sum in the fifth port, before the answer
        *_start(3, 5, M_OK, 0)], 0)


def slave() -> bytes:
    return _rom(SLAVE_BYTES, [
        *_bus(),
        0xE240, 'late', 0x4210, ('bf', 'late'),                         # the master clears the port meanwhile
        ('lit', 9, PORTS), ('lit', 1, M_OK),
        'wait', 0x6092, 0x3010, ('bf', 'wait'),                         # MOV.L @R9,R0 ; CMP/EQ R1,R0
        *_start(4, 6, S_OK, 1)], 1)


def vectors() -> bytes:
    """The 68000's: the stack 0, then each vector, the reset's first, goes to the cartridge's jump table at $880200."""
    table = [0] + [0x880200 + 6 * (index - 1) for index in range(1, 48)]
    return b''.join(value.to_bytes(4, 'big') for value in table) + b'\x4E\x75' * 32       # $C0, which the start code calls: RTS wherever it enters
