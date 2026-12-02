"""The boot of the Sega 32X adapter, written for this project: what a conversion puts where the machine has its three boot ROMs.

The adapter holds a ROM for each SH-2 and 256 bytes of vectors for the 68000. Ours are small programs written here, from what the cartridge's own
module header says and from the description of the start in ChaotixRecompiled (MIT): no byte of Sega's is in them. The master copies the SH-2
program from the cartridge to SDRAM, takes its vector base and its stack from the header, writes "M_OK" and the cartridge's checksum word to the
communication ports and starts; the slave waits for the master, writes "S_OK" and starts.

Not known to be as on the real machine (docs/SEGA_32X.md): how long it takes, what the registers on the chip and the frame buffer hold afterwards,
and what the security check of the real one does. The player's own files are not needed.
"""
from __future__ import annotations

# The sources the board (native/s32x_machine/) and this boot follow: licenses/s32x-machine.md.
ARES_REVISION = '1875ec6ec4942e162b1ac84ed482dc8d960ed69f'
CHAOTIX_REVISION = 'cddc8737e91f2bca2ea76b9940ae44f344b72dc9'
MAME_REVISION = 'c73201ecb503da24faa6b3492e4353b9765da9d6'          # of src/mame/shared/mega32x.cpp

MASTER_BYTES, SLAVE_BYTES, VECTOR_BYTES = 2048, 1024, 256
START = 0x140                           # where each program begins, behind the 80 vectors of the SH-2 that can be taken before a game sets its own
HEADER = 0x220003D4                     # in the module header: source, destination, length, entries, vector bases (cache-through)
CARTRIDGE, SDRAM, PORTS, CHECKSUM = 0x22000000, 0x26000000, 0x20004020, 0x2200018E
M_OK, S_OK = int.from_bytes(b'M_OK', 'big'), int.from_bytes(b'S_OK', 'big')
STACK = 0x06040000                      # for the start only: the header's vector base gives the program's own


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


def _rom(size: int, lines: list) -> bytes:
    """A boot ROM: every vector to a BRA to itself but the reset's, then the program."""
    code = _assemble(START, lines)
    stop = START + len(code)
    image = bytearray(START.to_bytes(4, 'big') + STACK.to_bytes(4, 'big') + stop.to_bytes(4, 'big') * (START // 4 - 2) + code + bytes((0xAF, 0xFE, 0x00, 0x09)))
    assert len(image) <= size
    return bytes(image.ljust(size, b'\0'))


def _start(entry: int, vbr: int, word: int, port: int, extra: list) -> list:
    """R8 = the header: the program's vector base and stack, the answer in a port, then its entry."""
    return [('lit', 8, HEADER),
            0x5680 | vbr,               # MOV.L @(vbr,R8),R6
            0x5480 | entry,             # MOV.L @(entry,R8),R4
            0x462E,                     # LDC R6,VBR
            0x5F61,                     # MOV.L @(4,R6),R15
            ('lit', 9, PORTS), ('lit', 0, word), 0x1900 | port,         # MOV.L R0,@(port,R9)
            *extra, 0x442B, 0x0009]     # JMP @R4 ; NOP


def master() -> bytes:
    return _rom(MASTER_BYTES, [
        ('lit', 9, PORTS), 0xE000, 0x2902,                              # the first port cleared: an answer of an earlier start says nothing
        ('lit', 8, HEADER), 0x6186, 0x6286, 0x6386,                     # R1, R2, R3 = source, destination, length
        ('lit', 0, CARTRIDGE), 0x210B, ('lit', 0, SDRAM), 0x220B,       # in the cartridge (OR: one cartridge names SDRAM), in SDRAM
        0x4301, 0x2338, ('bt', 'done'),                                 # SHLR R3 ; TST R3,R3
        'copy', 0x6015, 0x2201, 0x4310, 0x7202, ('bf', 'copy'),         # MOV.W @R1+,R0 ; MOV.W R0,@R2 ; DT R3 ; ADD #2,R2
        'done', *_start(3, 5, M_OK, 0, [('lit', 1, CHECKSUM), 0x6011, 0x8194])])        # the checksum word in the fifth port


def slave() -> bytes:
    return _rom(SLAVE_BYTES, [
        0xE240, 'late', 0x4210, ('bf', 'late'),                         # the master clears it meanwhile
        ('lit', 9, PORTS), ('lit', 1, M_OK),
        'wait', 0x6092, 0x3010, ('bf', 'wait'),                         # MOV.L @R9,R0 ; CMP/EQ R1,R0
        *_start(4, 6, S_OK, 1, [])])


def vectors() -> bytes:
    """The 68000's: a reset goes to the cartridge's start behind its header, each other vector to the cartridge's jump table at $880200."""
    table = [0x01000000, 0x000003F0] + [0x880200 + 6 * (index - 1) for index in range(2, 48)]
    return b''.join(value.to_bytes(4, 'big') for value in table) + b'\x4E\x71' * 31 + b'\x4E\x75'         # $C0: NOPs and RTS, which the start code calls
