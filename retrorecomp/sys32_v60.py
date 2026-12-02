"""The NEC V60's instructions as the staged MAME core decodes them: length, handler, operands and where control goes.

The tables come from the executor's own sources (the handlers' decode calls of op12, op2, op3, op7a...), not from its disassembler: a
length read here is the length the core adds to the PC. The encodings are MAME's src/devices/cpu/v60 (BSD-3-Clause, copyright-holders:
Farfetch'd, R. Belmont; licenses/sys32-mame.md).

An operand is an access letter (r value read, a address, w value written, R and A the same for a bit address) and a dimension
(0 byte, 1 half, 2 word, 3 double, 10 bit string, 11 bit field).
"""
from __future__ import annotations

from dataclasses import dataclass

# opcode -> (handler of the core, format, operands)
OPCODES = {
    0x00: ('HALT', 'f5', ()),
    0x01: ('LDTASK', 'f12', ('a2', 'r2')),
    0x02: ('STPR', 'f12', ('r2', 'w2')),
    0x08: ('RVBIT', 'f12', ('r0', 'w0')),
    0x09: ('MOVB', 'f12', ('r0', 'w0')),
    0x0a: ('MOVSBH', 'f12', ('r0', 'w1')),
    0x0b: ('MOVZBH', 'f12', ('r0', 'w1')),
    0x0c: ('MOVSBW', 'f12', ('r0', 'w2')),
    0x0d: ('MOVZBW', 'f12', ('r0', 'w2')),
    0x10: ('CLRTLBA', 'f5', ()),
    0x12: ('LDPR', 'f12', ('a2', 'r2')),
    0x13: ('UPDPSWW', 'f12', ('r2', 'r2')),
    0x19: ('MOVTHB', 'f12', ('r1', 'w0')),
    0x1b: ('MOVH', 'f12', ('r1', 'w1')),
    0x1c: ('MOVSHW', 'f12', ('r1', 'w2')),
    0x1d: ('MOVZHW', 'f12', ('r1', 'w2')),
    0x20: ('INB', 'f12', ('a0', 'w0')),
    0x21: ('OUTB', 'f12', ('r0', 'a2')),
    0x22: ('INH', 'f12', ('a1', 'w1')),
    0x23: ('OUTH', 'f12', ('r1', 'a2')),
    0x24: ('INW', 'f12', ('a2', 'w2')),
    0x25: ('OUTW', 'f12', ('r2', 'a2')),
    0x29: ('MOVTWB', 'f12', ('r2', 'w0')),
    0x2b: ('MOVTWH', 'f12', ('r2', 'w1')),
    0x2c: ('RVBYT', 'f12', ('r2', 'w2')),
    0x2d: ('MOVW', 'f12', ('r2', 'w2')),
    0x38: ('NOTB', 'f12', ('r0', 'w0')),
    0x39: ('NEGB', 'f12', ('r0', 'w0')),
    0x3a: ('NOTH', 'f12', ('r1', 'w1')),
    0x3b: ('NEGH', 'f12', ('r1', 'w1')),
    0x3c: ('NOTW', 'f12', ('r2', 'w2')),
    0x3d: ('NEGW', 'f12', ('r2', 'w2')),
    0x3f: ('MOVD', 'f12', ('a3', 'a3')),
    0x40: ('MOVEAB', 'f12', ('a0', 'w2')),
    0x41: ('XCHB', 'f12', ('a0', 'a0')),
    0x42: ('MOVEAH', 'f12', ('a1', 'w2')),
    0x43: ('XCHH', 'f12', ('a1', 'a1')),
    0x44: ('MOVEAW', 'f12', ('a2', 'w2')),
    0x45: ('XCHW', 'f12', ('a2', 'a2')),
    0x47: ('SETF', 'f12', ('r0', 'w0')),
    0x48: ('BSR', 'b16', ()),
    0x49: ('CALL', 'f12', ('a0', 'a2')),
    0x4a: ('UPDPSWH', 'f12', ('r2', 'r2')),
    0x4b: ('CHLVL', 'f12', ('r0', 'r0')),
    0x4d: ('CHKAR', 'f12', ('r0', 'r0')),
    0x4e: ('CHKAW', 'f12', ('r0', 'r0')),
    0x4f: ('CHKAE', 'f12', ('r0', 'r0')),
    0x50: ('REMB', 'f12', ('r0', 'a0')),
    0x51: ('REMUB', 'f12', ('r0', 'a0')),
    0x52: ('REMH', 'f12', ('r1', 'a1')),
    0x53: ('REMUH', 'f12', ('r1', 'a1')),
    0x54: ('REMW', 'f12', ('r2', 'a2')),
    0x55: ('REMUW', 'f12', ('r2', 'a2')),
    0x60: ('BV8', 'b8', ()),
    0x61: ('BNV8', 'b8', ()),
    0x62: ('BL8', 'b8', ()),
    0x63: ('BNL8', 'b8', ()),
    0x64: ('BE8', 'b8', ()),
    0x65: ('BNE8', 'b8', ()),
    0x66: ('BNH8', 'b8', ()),
    0x67: ('BH8', 'b8', ()),
    0x68: ('BN8', 'b8', ()),
    0x69: ('BP8', 'b8', ()),
    0x6a: ('BR8', 'b8', ()),
    0x6c: ('BLT8', 'b8', ()),
    0x6d: ('BGE8', 'b8', ()),
    0x6e: ('BLE8', 'b8', ()),
    0x6f: ('BGT8', 'b8', ()),
    0x70: ('BV16', 'b16', ()),
    0x71: ('BNV16', 'b16', ()),
    0x72: ('BL16', 'b16', ()),
    0x73: ('BNL16', 'b16', ()),
    0x74: ('BE16', 'b16', ()),
    0x75: ('BNE16', 'b16', ()),
    0x76: ('BNH16', 'b16', ()),
    0x77: ('BH16', 'b16', ()),
    0x78: ('BN16', 'b16', ()),
    0x79: ('BP16', 'b16', ()),
    0x7a: ('BR16', 'b16', ()),
    0x7c: ('BLT16', 'b16', ()),
    0x7d: ('BGE16', 'b16', ()),
    0x7e: ('BLE16', 'b16', ()),
    0x7f: ('BGT16', 'b16', ()),
    0x80: ('ADDB', 'f12', ('r0', 'a0')),
    0x81: ('MULB', 'f12', ('r0', 'a0')),
    0x82: ('ADDH', 'f12', ('r1', 'a1')),
    0x83: ('MULH', 'f12', ('r1', 'a1')),
    0x84: ('ADDW', 'f12', ('r2', 'a2')),
    0x85: ('MULW', 'f12', ('r2', 'a2')),
    0x86: ('MULX', 'f12', ('r2', 'a3')),
    0x87: ('TEST1', 'f12', ('r2', 'r2')),
    0x88: ('ORB', 'f12', ('r0', 'a0')),
    0x89: ('ROTB', 'f12', ('r0', 'a0')),
    0x8a: ('ORH', 'f12', ('r1', 'a1')),
    0x8b: ('ROTH', 'f12', ('r0', 'a1')),
    0x8c: ('ORW', 'f12', ('r2', 'a2')),
    0x8d: ('ROTW', 'f12', ('r0', 'a2')),
    0x90: ('ADDCB', 'f12', ('r0', 'a0')),
    0x91: ('MULUB', 'f12', ('r0', 'a0')),
    0x92: ('ADDCH', 'f12', ('r1', 'a1')),
    0x93: ('MULUH', 'f12', ('r1', 'a1')),
    0x94: ('ADDCW', 'f12', ('r2', 'a2')),
    0x95: ('MULUW', 'f12', ('r2', 'a2')),
    0x96: ('MULUX', 'f12', ('r2', 'a3')),
    0x97: ('SET1', 'f12', ('r2', 'a2')),
    0x98: ('SUBCB', 'f12', ('r0', 'a0')),
    0x99: ('ROTCB', 'f12', ('r0', 'a0')),
    0x9a: ('SUBCH', 'f12', ('r1', 'a1')),
    0x9b: ('ROTCH', 'f12', ('r0', 'a1')),
    0x9c: ('SUBCW', 'f12', ('r2', 'a2')),
    0x9d: ('ROTCW', 'f12', ('r0', 'a2')),
    0xa0: ('ANDB', 'f12', ('r0', 'a0')),
    0xa1: ('DIVB', 'f12', ('r0', 'a0')),
    0xa2: ('ANDH', 'f12', ('r1', 'a1')),
    0xa3: ('DIVH', 'f12', ('r1', 'a1')),
    0xa4: ('ANDW', 'f12', ('r2', 'a2')),
    0xa5: ('DIVW', 'f12', ('r2', 'a2')),
    0xa6: ('DIVX', 'f12', ('r2', 'a3')),
    0xa7: ('CLR1', 'f12', ('r2', 'a2')),
    0xa8: ('SUBB', 'f12', ('r0', 'a0')),
    0xa9: ('SHLB', 'f12', ('r0', 'a0')),
    0xaa: ('SUBH', 'f12', ('r1', 'a1')),
    0xab: ('SHLH', 'f12', ('r0', 'a1')),
    0xac: ('SUBW', 'f12', ('r2', 'a2')),
    0xad: ('SHLW', 'f12', ('r0', 'a2')),
    0xb0: ('XORB', 'f12', ('r0', 'a0')),
    0xb1: ('DIVUB', 'f12', ('r0', 'a0')),
    0xb2: ('XORH', 'f12', ('r1', 'a1')),
    0xb3: ('DIVUH', 'f12', ('r1', 'a1')),
    0xb4: ('XORW', 'f12', ('r2', 'a2')),
    0xb5: ('DIVUW', 'f12', ('r2', 'a2')),
    0xb6: ('DIVUX', 'f12', ('r2', 'a3')),
    0xb7: ('NOT1', 'f12', ('r2', 'a2')),
    0xb8: ('CMPB', 'f12', ('r0', 'r0')),
    0xb9: ('SHAB', 'f12', ('r0', 'a0')),
    0xba: ('CMPH', 'f12', ('r1', 'r1')),
    0xbb: ('SHAH', 'f12', ('r0', 'a1')),
    0xbc: ('CMPW', 'f12', ('r2', 'r2')),
    0xbd: ('SHAW', 'f12', ('r0', 'a2')),
    0xc8: ('BRK', 'f5', ()),
    0xc9: ('BRKV', 'f5', ()),
    0xca: ('RSR', 'f5', ()),
    0xcb: ('TRAPFL', 'f5', ()),
    0xcc: ('DISPOSE', 'f5', ()),
    0xcd: ('NOP', 'f5', ()),
    0xd0: ('DECB', 'f3', ('a0',)),
    0xd1: ('DECB', 'f3', ('a0',)),
    0xd2: ('DECH', 'f3', ('a1',)),
    0xd3: ('DECH', 'f3', ('a1',)),
    0xd4: ('DECW', 'f3', ('a2',)),
    0xd5: ('DECW', 'f3', ('a2',)),
    0xd6: ('JMP', 'f3', ('a0',)),
    0xd7: ('JMP', 'f3', ('a0',)),
    0xd8: ('INCB', 'f3', ('a0',)),
    0xd9: ('INCB', 'f3', ('a0',)),
    0xda: ('INCH', 'f3', ('a1',)),
    0xdb: ('INCH', 'f3', ('a1',)),
    0xdc: ('INCW', 'f3', ('a2',)),
    0xdd: ('INCW', 'f3', ('a2',)),
    0xde: ('PREPARE', 'f3', ('r2',)),
    0xdf: ('PREPARE', 'f3', ('r2',)),
    0xe0: ('TASI', 'f3', ('a0',)),
    0xe1: ('TASI', 'f3', ('a0',)),
    0xe2: ('RET', 'f3', ('r2',)),
    0xe3: ('RET', 'f3', ('r2',)),
    0xe4: ('POPM', 'f3', ('r2',)),
    0xe5: ('POPM', 'f3', ('r2',)),
    0xe6: ('POP', 'f3', ('w2',)),
    0xe7: ('POP', 'f3', ('w2',)),
    0xe8: ('JSR', 'f3', ('a0',)),
    0xe9: ('JSR', 'f3', ('a0',)),
    0xea: ('RETIU', 'f3', ('r1',)),
    0xeb: ('RETIU', 'f3', ('r1',)),
    0xec: ('PUSHM', 'f3', ('r2',)),
    0xed: ('PUSHM', 'f3', ('r2',)),
    0xee: ('PUSH', 'f3', ('r2',)),
    0xef: ('PUSH', 'f3', ('r2',)),
    0xf0: ('TESTB', 'f3', ('r0',)),
    0xf1: ('TESTB', 'f3', ('r0',)),
    0xf2: ('TESTH', 'f3', ('r1',)),
    0xf3: ('TESTH', 'f3', ('r1',)),
    0xf4: ('TESTW', 'f3', ('r2',)),
    0xf5: ('TESTW', 'f3', ('r2',)),
    0xf6: ('GETPSW', 'f3', ('w2',)),
    0xf7: ('GETPSW', 'f3', ('w2',)),
    0xf8: ('TRAP', 'f3', ('r0',)),
    0xf9: ('TRAP', 'f3', ('r0',)),
    0xfa: ('RETIS', 'f3', ('r1',)),
    0xfb: ('RETIS', 'f3', ('r1',)),
    0xfc: ('STTASK', 'f3', ('r2',)),
    0xfd: ('STTASK', 'f3', ('r2',)),
    0xfe: ('CLRTLB', 'f3', ('r2',)),
    0xff: ('CLRTLB', 'f3', ('r2',)),
}
SUB_OPCODES = {
    (0x58, 0x00): ('CMPCB', 'f7a', ('a0', 'a0')),
    (0x58, 0x01): ('CMPCFB', 'f7a', ('a0', 'a0')),
    (0x58, 0x02): ('CMPCSB', 'f7a', ('a0', 'a0')),
    (0x58, 0x08): ('MOVCUB', 'f7a', ('a0', 'a0')),
    (0x58, 0x09): ('MOVCDB', 'f7a', ('a0', 'a0')),
    (0x58, 0x0a): ('MOVCFUB', 'f7a', ('a0', 'a0')),
    (0x58, 0x0b): ('MOVCFDB', 'f7a', ('a0', 'a0')),
    (0x58, 0x0c): ('MOVCSUB', 'f7a', ('a0', 'a0')),
    (0x58, 0x18): ('SCHCUB', 'f7b', ('a0', 'r0')),
    (0x58, 0x19): ('SCHCDB', 'f7b', ('a0', 'r0')),
    (0x58, 0x1a): ('SKPCUB', 'f7b', ('a0', 'r0')),
    (0x58, 0x1b): ('SKPCDB', 'f7b', ('a0', 'r0')),
    (0x59, 0x00): ('ADDDC', 'f7c', ('r0', 'a0')),
    (0x59, 0x01): ('SUBDC', 'f7c', ('r0', 'a0')),
    (0x59, 0x02): ('SUBRDC', 'f7c', ('r0', 'a0')),
    (0x59, 0x10): ('CVTDPZ', 'f7c', ('r0', 'a1')),
    (0x59, 0x18): ('CVTDZP', 'f7c', ('r1', 'a0')),
    (0x5a, 0x00): ('CMPCH', 'f7a', ('a0', 'a0')),
    (0x5a, 0x01): ('CMPCFH', 'f7a', ('a0', 'a0')),
    (0x5a, 0x02): ('CMPCSH', 'f7a', ('a0', 'a0')),
    (0x5a, 0x08): ('MOVCUH', 'f7a', ('a1', 'a1')),
    (0x5a, 0x09): ('MOVCDH', 'f7a', ('a1', 'a1')),
    (0x5a, 0x0a): ('MOVCFUH', 'f7a', ('a1', 'a1')),
    (0x5a, 0x0b): ('MOVCFDH', 'f7a', ('a1', 'a1')),
    (0x5a, 0x0c): ('MOVCSUH', 'f7a', ('a1', 'a1')),
    (0x5a, 0x18): ('SCHCUH', 'f7b', ('a1', 'r1')),
    (0x5a, 0x19): ('SCHCDH', 'f7b', ('a1', 'r1')),
    (0x5a, 0x1a): ('SKPCUH', 'f7b', ('a1', 'r1')),
    (0x5a, 0x1b): ('SKPCDH', 'f7b', ('a1', 'r1')),
    (0x5b, 0x00): ('SCH0BSU', 'f7b', ('A10', 'w2')),
    (0x5b, 0x02): ('SCH1BSU', 'f7b', ('A10', 'w2')),
    (0x5b, 0x08): ('MOVBSU', 'f7b', ('A10', 'A10')),
    (0x5b, 0x09): ('MOVBSD', 'f7b', ('A10', 'A10')),
    (0x5c, 0x00): ('CMPF', 'f2', ('r2', 'r2')),
    (0x5c, 0x08): ('MOVFS', 'f2', ('r2', 'w2')),
    (0x5c, 0x09): ('NEGFS', 'f2', ('r2', 'a2')),
    (0x5c, 0x0a): ('ABSFS', 'f2', ('r2', 'a2')),
    (0x5c, 0x10): ('SCLFS', 'f2', ('r1', 'a2')),
    (0x5c, 0x18): ('ADDFS', 'f2', ('r2', 'a2')),
    (0x5c, 0x19): ('SUBFS', 'f2', ('r2', 'a2')),
    (0x5c, 0x1a): ('MULFS', 'f2', ('r2', 'a2')),
    (0x5c, 0x1b): ('DIVFS', 'f2', ('r2', 'a2')),
    (0x5d, 0x08): ('EXTBFS', 'f7b', ('R11', 'w2')),
    (0x5d, 0x09): ('EXTBFZ', 'f7b', ('R11', 'w2')),
    (0x5d, 0x0a): ('EXTBFL', 'f7b', ('R11', 'w2')),
    (0x5d, 0x18): ('INSBFR', 'f7c', ('r2', 'A11')),
    (0x5d, 0x19): ('INSBFL', 'f7c', ('r2', 'A11')),
    (0x5f, 0x00): ('CVTWS', 'f2', ('r2', 'w2')),
    (0x5f, 0x01): ('CVTSW', 'f2', ('r2', 'w2')),
}
DECREMENT_BRANCHES = {0xc6: ('DBV', 'DBL', 'DBE', 'DBNH', 'DBN', 'DBR', 'DBLT', 'DBLE'),
                      0xc7: ('DBNV', 'DBNL', 'DBNE', 'DBH', 'DBP', 'TB', 'DBGE', 'DBGT')}

# Addressing modes. The m bit of an operand sits in an earlier byte; its first byte then selects the mode (its three high bits), the rest
# being a register or a second selector. Each entry: (name, bytes of the operand).
_M0 = (('disp8', 2), ('disp16', 3), ('disp32', 5), ('ind', 1), ('disp8_ind', 2), ('disp16_ind', 3), ('disp32_ind', 5))
_M1 = (('dbl8', 3), ('dbl16', 5), ('dbl32', 9), ('reg', 1), ('inc', 1), ('dec', 1))
_G7 = {16: ('pc8', 2), 17: ('pc16', 3), 18: ('pc32', 5), 19: ('direct', 5), 24: ('pc8_ind', 2), 25: ('pc16_ind', 3), 26: ('pc32_ind', 5),
       27: ('direct_ind', 5), 28: ('pc_dbl8', 3), 29: ('pc_dbl16', 5), 30: ('pc_dbl32', 9)}
_G6 = (('disp8_idx', 3), ('disp16_idx', 4), ('disp32_idx', 6), ('ind_idx', 2), ('disp8_ind_idx', 3), ('disp16_ind_idx', 4), ('disp32_ind_idx', 6))
_G7A = {0: ('pc8_idx', 3), 1: ('pc16_idx', 4), 2: ('pc32_idx', 6), 3: ('direct_idx', 6), 8: ('pc8_ind_idx', 3), 9: ('pc16_ind_idx', 4),
        10: ('pc32_ind_idx', 6), 11: ('direct_ind_idx', 6)}
_IMMEDIATE_BYTES = {0: 1, 1: 2, 2: 4}
# Control: what follows the instruction in the program. 'stop' is an instruction after which the next bytes need not be code.
_JUMPS = frozenset(('JMP', 'BR8', 'BR16', 'RSR', 'RET', 'RETIU', 'RETIS', 'BRKV'))
_CALLS = frozenset(('JSR', 'BSR', 'CALL', 'TRAP', 'CHLVL'))


class Invalid(ValueError):
    """The core stops on these bytes: an opcode or an addressing mode it does not have."""


@dataclass(frozen=True)
class Operand:
    access: str
    dimension: int
    mode: str               # a name of the tables above, 'imm', 'immq' or 'freg' (the register of the format byte)
    length: int
    offset: int             # of its first byte in the instruction
    registers: tuple = ()


@dataclass(frozen=True)
class Instruction:
    name: str
    kind: str
    length: int
    operands: tuple
    flow: str = 'next'      # next, jump, call, branch
    target: int | None = None       # relative to the instruction, for the relative branches
    extra: tuple = ()       # string and bit-field lengths: 'imm' or 'reg' each

    @property
    def shape(self) -> tuple:
        """What a body is shared by: the handler and the form of each operand; registers, displacements and immediates are data."""
        return (self.name, tuple((operand.mode) for operand in self.operands), self.extra)


def operand(data: bytes, at: int, m: int, spec: str) -> Operand:
    access, dimension = spec[0], int(spec[1:])
    first = data[at]
    high, low = first >> 5, first & 31
    registers: tuple = (low,)
    if not m and high < 7:
        mode, length = _M0[high]
    elif m and high < 6:
        mode, length = _M1[high]
    elif not m:
        registers = ()
        if low < 16:
            mode, length = 'immq', 1
        elif low == 20:
            if dimension not in _IMMEDIATE_BYTES:
                raise Invalid('immediate of this size')
            mode, length = 'imm', 1 + _IMMEDIATE_BYTES[dimension]
        elif low in _G7:
            mode, length = _G7[low]
        else:
            raise Invalid('addressing mode')
    elif high == 6:
        second = data[at + 1]
        if second >> 5 < 7:
            mode, length = _G6[second >> 5]
            registers = (low, second & 31)
        elif second & 0x10 and second & 15 in _G7A:
            mode, length = _G7A[second & 15]
        else:
            raise Invalid('indexed addressing mode')
    elif access == 'a':
        # MAME logs this one and goes on with what the operand before it left (F1 Super Lap does it): never a native step.
        raise Invalid('left to the core')
    else:
        raise Invalid('addressing mode')
    if mode in ('imm', 'immq') and access in 'wRA':
        raise Invalid('immediate where the core refuses it')
    if mode == 'reg' and access in 'RA':
        raise Invalid('register as a bit address')
    return Operand(access, dimension, mode, length, at, registers)


def _length_byte(data: bytes, at: int) -> str:
    return 'reg' if data[at] & 0x80 else 'imm'


def decode(data: bytes, at: int = 0) -> Instruction:
    """The instruction whose bytes start at data[at]; 24 readable bytes after it are enough. Raises Invalid."""
    opcode = data[at]
    if opcode in DECREMENT_BRANCHES:
        name = DECREMENT_BRANCHES[opcode][data[at + 1] >> 5]
        if 'UNHANDLED' in name:
            raise Invalid('opcode')
        target = int.from_bytes(data[at + 2:at + 4], 'little', signed=True)
        return Instruction(name, 'f6', 4, (), 'branch', target)
    entry = OPCODES.get(opcode) or SUB_OPCODES.get((opcode, data[at + 1] & 31))
    if entry is None:
        raise Invalid('opcode')
    name, kind, specs = entry
    flow = 'jump' if name in _JUMPS else 'call' if name in _CALLS else 'next'
    if kind == 'f5':
        return Instruction(name, kind, 1, (), flow)
    if kind == 'b8':
        return Instruction(name, kind, 2, (), 'jump' if name == 'BR8' else 'branch', int.from_bytes(data[at + 1:at + 2], 'little', signed=True))
    if kind == 'b16':
        flow = 'call' if name == 'BSR' else 'jump' if name == 'BR16' else 'branch'
        return Instruction(name, kind, 3, (), flow, int.from_bytes(data[at + 1:at + 3], 'little', signed=True))
    if kind == 'f3':
        one = operand(data, at + 1, opcode & 1, specs[0])
        return Instruction(name, kind, 1 + one.length, (one,), flow)
    form = data[at + 1]
    if kind == 'f12' and not form & 0x80:
        register = form & 31
        if form & 0x20:             # the second operand is the format byte's register
            one = operand(data, at + 2, form >> 6 & 1, specs[0])
            two = Operand(specs[1][0], int(specs[1][1:]), 'freg', 0, at + 1, (register,))
        else:
            one = Operand(specs[0][0], int(specs[0][1:]), 'freg', 0, at + 1, (register,))
            two = operand(data, at + 2, form >> 6 & 1, specs[1])
        return Instruction(name, kind, 2 + one.length + two.length, (one, two), flow)
    one = operand(data, at + 2, form >> 6 & 1, specs[0])
    if kind in ('f12', 'f2'):
        two = operand(data, at + 2 + one.length, form >> 5 & 1, specs[1])
        return Instruction(name, kind, 2 + one.length + two.length, (one, two), flow)
    if kind == 'f7c':
        two = operand(data, at + 2 + one.length, form >> 5 & 1, specs[1])
        end = 2 + one.length + two.length
        return Instruction(name, kind, end + 1, (one, two), flow, None, (_length_byte(data, at + end),))
    two = operand(data, at + 3 + one.length, form >> 5 & 1, specs[1])
    end = 3 + one.length + two.length
    extra = (_length_byte(data, at + 2 + one.length),)
    if kind == 'f7a':
        return Instruction(name, kind, end + 1, (one, two), flow, None, extra + (_length_byte(data, at + end),))
    return Instruction(name, kind, end, (one, two), flow, None, extra)
