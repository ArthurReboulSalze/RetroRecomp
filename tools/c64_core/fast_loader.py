"""An authored Commodore 64 program that sends code of its own to the 1541 and talks to it without the KERNAL, as a game's fast loader does.

    python -B tools/c64_core/fast_loader.py OUTPUT.prg

The C64 writes 6502 code into the drive's RAM (M-W), starts it (M-E), then the two exchange bytes for ever, 256 with a handshake on every bit (whatever the
timing), then 256 by the clock alone, two bits every 20 cycles on CLK and DATA with the screen off: one drive cycle too early or too late in the wrong place
gives a wrong byte. Both sides compute the same sequence; the border is green while every byte was right and red after the first wrong one, and the first line
of the screen holds the number of wrong bytes and of blocks. Nothing here comes from a game or from a ROM.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from retrorecomp.c64_cpu_forms import OPCODES          # noqa: E402

SPECIAL = {'BRK': 'imp', 'PHA': 'imp', 'PHP': 'imp', 'PLA': 'imp', 'PLP': 'imp', 'RTS': 'imp', 'RTI': 'imp', 'JSR': 'abs', 'JMPA': 'abs', 'JMPI': 'abs'}
CODES = {}
for _op, (_name, _mode) in sorted(OPCODES.items(), reverse=True):      # the lowest opcode wins where an undocumented one has the same name
    CODES[_name, SPECIAL[_name] if _mode == 'special' else _mode] = _op
SIZE = {'imp': 1, 'acc': 1, 'abs': 3, 'abx': 3, 'aby': 3}


def assemble(origin: int, lines) -> bytes:
    """`lines`: a string is a label; (name, mode, operand) an instruction, whose operand is a number, a label or (label, 'lo' | 'hi'); bytes are data."""
    labels, at = {}, origin
    for line in lines:
        if isinstance(line, str):
            labels[line] = at
        else:
            at += len(line) if isinstance(line, bytes) else SIZE.get(line[1], 2)
    out = bytearray()
    for line in lines:
        if isinstance(line, str):
            continue
        if isinstance(line, bytes):
            out += line
            continue
        name, mode, operand = (*line, None)[:3]
        if isinstance(operand, tuple):
            operand = labels[operand[0]] >> 8 if operand[1] == 'hi' else labels[operand[0]] & 255
        elif isinstance(operand, str):
            operand = labels[operand]
            if mode == 'rel':
                operand -= origin + len(out) + 2
                assert -128 <= operand < 128, line
                operand &= 255
        out.append(CODES[name, mode])
        out += b'' if operand is None else operand.to_bytes(SIZE.get(mode, 2) - 1, 'little')
    return bytes(out)


def nops(count: int) -> list:
    return [('NOP', 'imp')] * count


def next_value(zp: int, label: str) -> list:
    """The sequence both sides compute: a shift register."""
    return [('LDA', 'zp', zp), ('ASL', 'acc'), ('BCC', 'rel', label), ('EOR', 'imm', 0x1D), label, ('STA', 'zp', zp)]


BUS, SEED, PAIR = 0x1800, 0x10, 0x12


def drive_code() -> bytes:
    """At $0500 of the drive: never returns."""
    code = [('SEI', 'imp'), ('LDA', 'imm', 0), ('STA', 'abs', BUS), ('LDA', 'imm', 1), ('STA', 'zp', SEED),
            'block', ('LDY', 'imm', 0),
            # 256 bytes with a handshake: a 1 pulls DATA and waits for CLK, a 0 pulls CLK and waits for DATA.
            'slow', *next_value(SEED, 'slow_next'), ('STA', 'zp', SEED + 1), ('LDX', 'imm', 8),
            'bit', ('LSR', 'zp', SEED + 1), ('BCC', 'rel', 'zero'),
            ('LDA', 'imm', 2), ('STA', 'abs', BUS), ('LDA', 'imm', 4), 'one_low', ('BIT', 'abs', BUS), ('BEQ', 'rel', 'one_low'),
            ('LDA', 'imm', 0), ('STA', 'abs', BUS), ('LDA', 'imm', 4), 'one_high', ('BIT', 'abs', BUS), ('BNE', 'rel', 'one_high'), ('BEQ', 'rel', 'bit_done'),
            'zero', ('LDA', 'imm', 8), ('STA', 'abs', BUS), ('LDA', 'imm', 1), 'zero_low', ('BIT', 'abs', BUS), ('BEQ', 'rel', 'zero_low'),
            ('LDA', 'imm', 0), ('STA', 'abs', BUS), ('LDA', 'imm', 1), 'zero_high', ('BIT', 'abs', BUS), ('BNE', 'rel', 'zero_high'),
            'bit_done', ('DEX', 'imp'), ('BNE', 'rel', 'bit'), ('INY', 'imp'), ('BNE', 'rel', 'slow'),
            # 256 bytes by the clock: four pairs, prepared first; CLK low says ready, the C64 lets DATA go to start.
            'fast', *next_value(SEED, 'fast_next'), ('STA', 'zp', SEED + 1), ('LDX', 'imm', 3),
            'pair', ('LDA', 'imm', 0), ('LSR', 'zp', SEED + 1), ('BCC', 'rel', 'no_clock'), ('ORA', 'imm', 8), 'no_clock',
            ('LSR', 'zp', SEED + 1), ('BCC', 'rel', 'no_data'), ('ORA', 'imm', 2), 'no_data', ('STA', 'zpx', PAIR), ('DEX', 'imp'), ('BPL', 'rel', 'pair'),
            'busy', ('LDA', 'abs', BUS), ('LSR', 'acc'), ('BCC', 'rel', 'busy'),
            ('LDA', 'imm', 8), ('STA', 'abs', BUS),
            'go', ('LDA', 'abs', BUS), ('LSR', 'acc'), ('BCS', 'rel', 'go')]
    for n in range(4):
        code += [('LDA', 'zp', PAIR + 3 - n), ('STA', 'abs', BUS), *nops(5), ('BIT', 'zp', PAIR)]
    code += [('LDA', 'imm', 0), ('STA', 'abs', BUS), ('INY', 'imp'), ('BNE', 'rel', 'fast_again'),
             # The C64 holds DATA while it works on the last byte: no handshake before it lets go.
             'held', ('LDA', 'abs', BUS), ('LSR', 'acc'), ('BCC', 'rel', 'held'), 'let_go', ('LDA', 'abs', BUS), ('LSR', 'acc'), ('BCS', 'rel', 'let_go'),
             ('JMPA', 'abs', 'block'), 'fast_again', ('JMPA', 'abs', 'fast')]
    return assemble(0x0500, code)


PORT, FREE, HOLD_CLOCK, HOLD_DATA = 0xDD00, 0x07, 0x17, 0x27          # the VIC's bank stays 0 (bits 0 and 1)
VALUE, SAMPLE, WRONG, MINE, SOURCE = 0x02, 0xF7, 0xFB, 0xFD, 0x04


def program() -> bytes:
    drive = drive_code()
    drive += bytes(-len(drive) % 32)
    chunks = len(drive) // 32
    compare = [*next_value(VALUE, 'next_@'), ('CMP', 'zp', MINE), ('BEQ', 'rel', 'right_@'), ('INC', 'zp', WRONG), ('LDA', 'imm', 2), ('STA', 'abs', 0xD020),
               'right_@', ('LDA', 'zp', MINE), ('STA', 'aby', 0x4000)]

    def compared(tag):
        return [tuple(x.replace('@', tag) if isinstance(x, str) else x for x in line) if isinstance(line, tuple) else line.replace('@', tag) for line in compare]
    code = [('LDA', 'imm', 5), ('STA', 'abs', 0xD020), ('LDA', 'imm', 0), ('STA', 'zp', WRONG), ('STA', 'zp', SOURCE), ('LDA', 'imm', 1), ('STA', 'zp', VALUE),
            # The drive's code, 32 bytes a command.
            'send', ('JSR', 'abs', 'listen'), ('LDX', 'imm', 0), 'head', ('LDA', 'abx', 'write'), ('JSR', 'abs', 0xFFA8), ('INX', 'imp'), ('CPX', 'imm', 6),
            ('BNE', 'rel', 'head'), ('LDX', 'zp', SOURCE), 'body', ('LDA', 'abx', 'drive'), ('JSR', 'abs', 0xFFA8), ('INX', 'imp'), ('TXA', 'imp'),
            ('AND', 'imm', 31), ('BNE', 'rel', 'body'), ('STX', 'zp', SOURCE), ('JSR', 'abs', 0xFFAE),
            ('LDA', 'abs', 'write_low'), ('CLC', 'imp'), ('ADC', 'imm', 32), ('STA', 'abs', 'write_low'), ('CMP', 'imm', chunks * 32 & 255), ('BNE', 'rel', 'send'),
            ('JSR', 'abs', 'listen'), ('LDX', 'imm', 0), 'start', ('LDA', 'abx', 'run'), ('JSR', 'abs', 0xFFA8), ('INX', 'imp'), ('CPX', 'imm', 5),
            ('BNE', 'rel', 'start'), ('JSR', 'abs', 0xFFAE), ('SEI', 'imp'), ('LDA', 'imm', FREE), ('STA', 'abs', PORT),
            # The KERNAL's last step and the drive's first ones: longer than either.
            ('LDX', 'imm', 0), ('LDY', 'imm', 0), 'wait', ('DEX', 'imp'), ('BNE', 'rel', 'wait'), ('DEY', 'imp'), ('BNE', 'rel', 'wait'),
            'block', ('CLI', 'imp'), ('LDA', 'imm', 0x1B), ('STA', 'abs', 0xD011), ('LDY', 'imm', 0),
            'slow', ('LDX', 'imm', 8),
            'bit', ('LDA', 'abs', PORT), ('AND', 'imm', 0xC0), ('CMP', 'imm', 0xC0), ('BEQ', 'rel', 'bit'), ('ASL', 'acc'), ('BCC', 'rel', 'one'),
            ('LDA', 'imm', HOLD_DATA), ('STA', 'abs', PORT), 'zero_wait', ('BIT', 'abs', PORT), ('BVC', 'rel', 'zero_wait'), ('CLC', 'imp'), ('BCC', 'rel', 'got'),
            'one', ('LDA', 'imm', HOLD_CLOCK), ('STA', 'abs', PORT), 'one_wait', ('BIT', 'abs', PORT), ('BPL', 'rel', 'one_wait'), ('SEC', 'imp'),
            'got', ('LDA', 'imm', FREE), ('STA', 'abs', PORT), ('ROR', 'zp', MINE), ('DEX', 'imp'), ('BNE', 'rel', 'bit'),
            *compared('slow'), ('INY', 'imp'), ('BNE', 'rel', 'slow'),
            # The screen off below its last line, then on past the place of its first ones: no cycle taken by the VIC-II from there on.
            ('SEI', 'imp'), 'line', ('LDA', 'abs', 0xD012), ('CMP', 'imm', 0xFE), ('BNE', 'rel', 'line'), ('LDA', 'imm', 0x0B), ('STA', 'abs', 0xD011),
            'below', ('LDA', 'abs', 0xD012), ('CMP', 'imm', 0x60), ('BNE', 'rel', 'below'),
            ('LDA', 'imm', HOLD_DATA), ('STA', 'abs', PORT),
            'fast', ('BIT', 'abs', PORT), ('BVS', 'rel', 'fast'), ('LDA', 'imm', FREE), ('STA', 'abs', PORT), *nops(9), ('BIT', 'zp', SAMPLE)]
    for n in range(4):
        code += [('LDA', 'abs', PORT), ('STA', 'zp', SAMPLE + n), *nops(5), ('BIT', 'zp', SAMPLE)]
    code += [('LDA', 'imm', HOLD_DATA), ('STA', 'abs', PORT), ('LDX', 'imm', 0),
             'join', ('LDA', 'zpx', SAMPLE), ('EOR', 'imm', 0xC0), ('ASL', 'acc'), ('PHP', 'imp'), ('ASL', 'acc'), ('ROR', 'zp', MINE), ('PLP', 'imp'),
             ('ROR', 'zp', MINE), ('INX', 'imp'), ('CPX', 'imm', 4), ('BNE', 'rel', 'join'),
             *compared('fast'), ('INY', 'imp'), ('BNE', 'rel', 'fast'),
             ('LDA', 'imm', FREE), ('STA', 'abs', PORT), ('LDA', 'zp', WRONG), ('STA', 'abs', 0x0400), ('INC', 'abs', 0x0402), ('JMPA', 'abs', 'block'),
             'listen', ('LDA', 'imm', 8), ('JSR', 'abs', 0xFFB1), ('LDA', 'imm', 0x6F), ('JMPA', 'abs', 0xFF93),
             'write', b'M-W', 'write_low', bytes([0x00, 0x05, 32]), 'run', b'M-E' + bytes([0x00, 0x05]), 'drive', drive]
    basic = bytes([0x0B, 0x08, 0x0A, 0x00, 0x9E]) + b'2064' + bytes(6)          # 10 SYS 2064
    return (0x0801).to_bytes(2, 'little') + basic + assemble(0x0810, code)


if __name__ == '__main__':
    Path(sys.argv[1]).write_bytes(program())
