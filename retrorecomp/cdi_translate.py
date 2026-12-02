"""The code of a CD-i game and of CD-RTOS translated to C by regions (Retro-Recomp's own code, MIT), written from the semantics of the pinned machine
(cdiPC, MIT) and the clock table it holds. It proves nothing about the hardware: a region does what the machine's own handlers do, and is tested against them.

A **region** is a run of instructions, at most `REGION` words. Registers and flags are C locals, a direct branch inside the region is a goto, and the compiler drops
the flags nothing reads. It is found by content and never by address: the first words select it, then all its bytes are compared with the memory, so code
loaded elsewhere, loaded later or changed runs its own region or none. PC-relative operands use the live address.

When a region runs (native/cdi_machine/cdi_regions.inc): only between two events of the machine (a video line, the timer, the end of the slice). It is left, before the instruction, when the
next stretch might not fit before the event, when an operand is not plain RAM or ROM, and when the machine would fault; after the instruction, when a store changed its
own bytes. What it leaves goes to the native steps (cdi_codegen.py), then to the interpreter. The three are counted apart.

Not translated, always the machine's: what changes the status register's high byte, TRAP, RTE, STOP, RESET, CHK, MOVE USP, MOVEP and the decimal instructions.
"""
from __future__ import annotations

import re
import struct
from typing import Iterable

from .cdi_codegen import words_of
from .cdi_static import walk

REGION = 48                         # words; a region is compared whole each time it is entered
PLACE = 216                         # bytes of a place (RR_PLACE)
KEY = 16                            # bytes that tell two places apart
KEEP = 12                           # a place inside a region is its own only when the region goes on for less than this
CLOCK = 256                         # RR_CLOCK
STRETCH = 110                       # clocks: the budget is checked again when a straight run may take more
FETCH_WAIT, READ_WAIT, WRITE_WAIT = 7, 7, 4                  # the largest wait states of the machine (cdi.c), for the bound of a stretch
MASK = {1: '0xffu', 2: '0xffffu', 4: '0xffffffffu'}
BITS = {1: 8, 2: 16, 4: 32}
# The conditions, from the flags' locals: N is the sign of nn, Z is !zz, V the sign of vv, C is 0 or 1.
COND = ('1', '0', '!C && zz', 'C || !zz', '!C', 'C', 'zz != 0', '!zz', '(int32_t)vv >= 0', '(int32_t)vv < 0', '(int32_t)nn >= 0', '(int32_t)nn < 0',
        '(int32_t)(nn ^ vv) >= 0', '(int32_t)(nn ^ vv) < 0', '(int32_t)(nn ^ vv) >= 0 && zz', '(int32_t)(nn ^ vv) < 0 || !zz')
CCR = '(nn >> 31 << 3 | (uint32_t)!zz << 2 | vv >> 31 << 1 | (uint32_t)C | (uint32_t)X << 4)'


class Leave(Exception):
    """The instruction is not translated: the region ends before it."""


def operand_clocks(mode: int, reg: int, long: bool) -> int:
    """The effective address times of the machine's table (cdiPC's ea70)."""
    table = ((0, 0), (0, 0), (4, 8), (4, 8), (7, 11), (11, 15), (14, 18), (8, 12), (12, 16), (11, 15), (14, 18), (4, 8))
    return table[mode if mode < 7 else 7 + min(reg, 4)][int(long)]


def control_column(mode: int, reg: int) -> int:
    return mode - 2 if mode < 7 else 5 + min(reg, 3)


def signed(value: int, bits: int) -> int:
    top = 1 << bits - 1
    return ((value & 2 * top - 1) ^ top) - top


class Instruction:
    """One instruction: its C statements, its clocks without wait states, and where it goes. `at` is its byte offset in the region."""

    def __init__(self, words, at: int, handler: str):
        self.op, self.at, self.words = words[0], at, words
        self.next = at + 2 * len(words)
        self.cursor, self.lines, self.pending, self.temporaries = 1, [], {}, 0
        self.reads, self.writes = [], 0         # addresses read (their wait states depend on where they are), words written
        self.clocks, self.more = 0, 0           # fixed; the most a count known when it runs can add
        self.targets, self.jump, self.ends = [], '', False
        self.mode, self.reg, self.r9, self.sz = self.op >> 3 & 7, self.op & 7, self.op >> 9 & 7, self.op >> 6 & 3
        getattr(self, handler, self.leave)()
        self.commit()
        if any(to & 1 for to in self.targets):
            raise Leave('an odd target: the machine faults there')

    def leave(self):
        raise Leave('this instruction is the machine\'s')

    # ---- text ----
    def name(self, prefix='t') -> str:
        self.temporaries += 1
        return f'{prefix}{self.temporaries}'

    def emit(self, text: str) -> None:
        self.lines.append(text)

    def hold(self, value: str) -> str:
        """A value taken now, before a register it reads changes."""
        if re.fullmatch(r'[th]\d+|\d+u', value):
            return value
        name = self.name('h')
        self.emit(f'const uint32_t {name} = {value};')
        return name

    def require(self, condition: str) -> None:
        self.emit(f'if (!({condition})) LEAVE({self.at});')

    def commit(self) -> None:
        """The address registers an operand moves: written once nothing can leave any more."""
        for n, value in self.pending.items():
            self.emit(f'a{n} = {value};')
        self.pending = {}

    def address_register(self, n: int) -> str:
        return self.pending.get(n, f'a{n}')

    def fetch(self) -> int:
        self.cursor += 1
        return self.words[self.cursor - 1]

    def fetch32(self) -> int:
        return self.fetch() << 16 | self.fetch()

    @property
    def size(self) -> int:
        return (1, 2, 4, 0)[self.sz]

    # ---- operands ----
    def address(self, mode: int, reg: int, size: int) -> str:
        if mode == 2:
            return self.address_register(reg)
        step = 2 if reg == 7 and size == 1 else size
        if mode == 3:
            value = self.hold(self.address_register(reg))
            self.pending[reg] = self.hold(f'{value} + {step}u')
            return value
        if mode == 4:
            self.pending[reg] = self.hold(f'{self.address_register(reg)} - {step}u')
            return self.pending[reg]
        if mode == 5:
            return f'({self.address_register(reg)} + {signed(self.fetch(), 16) & 0xffffffff}u)'
        if mode == 6:
            return self.index(self.address_register(reg))
        if reg == 0:
            return f'{signed(self.fetch(), 16) & 0xffffffff}u'
        if reg == 1:
            return f'{self.fetch32()}u'
        base = self.at + 2 * self.cursor
        if reg == 2:
            return f'(base + {base + signed(self.fetch(), 16) & 0xffffffff}u)'
        if reg == 3:
            return self.index(f'(base + {base & 0xffffffff}u)')
        raise Leave('not an address')

    def index(self, base: str) -> str:
        extension = self.fetch()
        n = extension >> 12 & 7
        value = self.address_register(n) if extension & 0x8000 else f'd{n}'
        if not extension & 0x800:
            value = f'(uint32_t)(int32_t)(int16_t){value}'
        return f'({base} + {signed(extension, 8) & 0xffffffff}u + {value})'

    def memory(self, address: str, size: int) -> tuple[str, str]:
        """(pointer, address) of an operand that will be read: the region is left when it is not plain RAM or ROM."""
        address, pointer = self.hold(address), self.name('p')
        self.emit(f'RR_READ({pointer}, {address}, {self.at}, rr_read{size}(k, {address}));')
        self.reads.append((address, max(1, size // 2)))
        return pointer, address

    def store(self, address: str, size: int) -> str:
        """The pointer of an operand that will be written."""
        pointer = self.name('p')
        address = self.hold(address)
        self.emit(f'RR_WRITE({pointer}, {address}, {self.at}, rr_write{size}(k, {address}));')
        self.writes += max(1, size // 2)
        self.stored = (pointer, size)
        return pointer

    stored, call = None, False

    def operand(self, size: int, mode: int | None = None, reg: int | None = None) -> tuple[str, str | None]:
        """(the value, held; the address of an operand in memory)."""
        mode, reg = self.mode if mode is None else mode, self.reg if reg is None else reg
        if mode < 2:
            register = f'd{reg}' if mode == 0 else self.address_register(reg)
            return self.hold(f'{register} & {MASK[size]}' if size < 4 else register), None
        if mode == 7 and reg == 4:
            return f'{self.fetch32() if size == 4 else self.fetch() & (0xff if size == 1 else 0xffff)}u', None
        pointer, address = self.memory(self.address(mode, reg, size), size)
        return self.hold(f'rr_get{size}({pointer})'), address

    def set_data(self, n: int, size: int, value: str) -> None:
        self.emit(f'd{n} = {value};' if size == 4 else f'd{n} = (d{n} & ~{MASK[size]}) | (({value}) & {MASK[size]});')

    def result(self, size: int, address: str | None, compute) -> None:
        """Compute a value and write it to the operand of the instruction."""
        pointer = self.store(address, size) if address else None
        self.commit()
        value = compute()
        if pointer:
            self.emit(f'rr_put{size}({pointer}, {value});')
        else:
            self.set_data(self.reg, size, value)

    # ---- flags ----
    @staticmethod
    def extended(value: str, size: int) -> str:
        return value if size == 4 else f'(uint32_t)(int32_t)(int{BITS[size]}_t)({value})'

    def logic(self, value: str, size: int) -> str:
        self.emit(f'nn = zz = {self.extended(value, size)}; vv = 0; C = 0;')
        return value

    def add(self, left: str, right: str, size: int, extend: str = '', keep_zero: bool = False) -> str:
        whole, value = self.name('f'), self.name('h')
        self.emit(f'const uint64_t {whole} = (uint64_t){left} + {right}{" + (uint32_t)X" if extend else ""}; const uint32_t {value} = (uint32_t){whole} & {MASK[size]};')
        self.emit(f'C = X = (int)({whole} >> {BITS[size]}) & 1; nn = {self.extended(value, size)}; {"zz |=" if keep_zero else "zz ="} {value}; '
                  f'vv = (~({left} ^ {right}) & ({left} ^ {value})) << {32 - BITS[size]};')
        return value

    def subtract(self, left: str, right: str, size: int, extend: str = '', keep_zero: bool = False, compare: bool = False) -> str:
        value = self.name('h')
        self.emit(f'const uint32_t {value} = ({left} - {right}{" - (uint32_t)X" if extend else ""}) & {MASK[size]};')
        borrow = f'(uint64_t){right} + (uint32_t)X > {left}' if extend else f'{right} > {left}'
        self.emit(f'{"C =" if compare else "C = X ="} {borrow}; nn = {self.extended(value, size)}; {"zz |=" if keep_zero else "zz ="} {value}; '
                  f'vv = (({left} ^ {right}) & ({left} ^ {value})) << {32 - BITS[size]};')
        return value

    def flags_from(self, value: str) -> None:
        self.emit(f'X = {value} >> 4 & 1; nn = {value} << 28; zz = ~{value} & 4u; vv = {value} << 30; C = {value} & 1;')

    # ---- the instructions, by the names of the machine's handlers ----
    def op_nop(self):
        self.clocks = 7

    def op_imm(self):
        size, kind, long = self.size, self.r9, self.sz == 2
        immediate = f'{self.fetch32() if size == 4 else self.fetch() & (0xff if size == 1 else 0xffff)}u'
        value, address = self.operand(size)
        if self.mode < 2:
            self.clocks = 18 if long else 14
        else:
            self.clocks = (24 if kind == 1 and long else (18 if long else 14) if kind == 6 else 26 if long else 18) + operand_clocks(self.mode, self.reg, long)
        if kind == 6:
            self.commit()
            self.subtract(value, immediate, size, compare=True)
            return
        self.result(size, address, lambda: self.subtract(value, immediate, size) if kind == 2 else self.add(value, immediate, size) if kind == 3 else
                    self.logic(self.hold(f'{value} {"|&   ^"[kind]} {immediate}'), size))

    def op_bit(self):
        kind, size = self.sz, 1 if self.mode else 4
        dynamic, operand = self.op & 0x100, operand_clocks(self.mode, self.reg, False)
        bit = self.hold(f'd{self.r9} & {31 if size == 4 else 7}u') if dynamic else f'{self.fetch() & (31 if size == 4 else 7)}u'
        value, address = self.operand(size)
        self.clocks = ((14 if kind else 7) + operand if self.mode >= 2 else 10 if kind else 7) if dynamic else (21 if kind else 14) + operand if self.mode >= 2 else 17 if kind else 14
        if not kind:
            self.commit()
            self.emit(f'zz = {value} & 1u << {bit};')
            return

        def compute():
            self.emit(f'zz = {value} & 1u << {bit};')
            return {1: f'{value} ^ 1u << {bit}', 2: f'{value} & ~(1u << {bit})', 3: f'{value} | 1u << {bit}'}[kind]
        self.result(size, address, compute)

    def op_move(self):
        size = {1: 1, 3: 2, 2: 4}[self.op >> 12]
        long, to_mode = size == 4, self.op >> 6 & 7
        value, _ = self.operand(size)
        self.clocks = 7 + operand_clocks(self.mode, self.reg, long) + operand_clocks(to_mode, self.r9, long)
        if to_mode == 1:
            self.commit()
            self.emit(f'a{self.r9} = {self.extended(value, size)};')
        elif to_mode == 0:
            self.commit()
            self.set_data(self.r9, size, self.logic(value, size))
        else:
            pointer = self.store(self.address(to_mode, self.r9, size), size)
            self.commit()
            self.emit(f'rr_put{size}({pointer}, {self.logic(value, size)});')

    def op_moveq(self):
        self.clocks = 7
        self.set_data(self.r9, 4, self.logic(f'{signed(self.op, 8) & 0xffffffff}u', 4))

    def op_negx_neg_clr_not(self):
        size, kind, long = self.size, self.r9, self.sz == 2
        value, address = self.operand(size)
        operand = operand_clocks(self.mode, self.reg, long)
        self.clocks = 7 if self.mode < 2 else (15 + operand - 8 if long else 11 + operand - 4) if kind == 1 else (15 if long else 11) + operand
        if kind == 1:
            self.result(size, address, lambda: self.logic('0u', size))
        elif kind == 3:
            self.result(size, address, lambda: self.logic(self.hold(f'~{value} & {MASK[size]}'), size))
        else:
            self.result(size, address, lambda: self.subtract('0u', value, size, extend='x' if kind == 0 else '', keep_zero=kind == 0))

    def op_lea(self):
        self.clocks = (7, 0, 0, 14, 17, 14, 18, 14, 17)[control_column(self.mode, self.reg)]
        self.emit(f'a{self.r9} = {self.address(self.mode, self.reg, 4)};')

    def push(self, value: str) -> None:
        value = self.hold(value)
        address = self.hold('a7 - 4u')
        pointer = self.store(address, 4)
        self.emit(f'a7 = {address}; rr_put4({pointer}, {value});')

    def op_pea(self):
        self.clocks = (18, 0, 0, 25, 28, 25, 29, 25, 28)[control_column(self.mode, self.reg)]
        self.push(self.address(self.mode, self.reg, 4))

    def op_imm_ccr_sr(self):
        if self.op & 0x40:
            raise Leave('the status register')
        self.clocks = 14
        self.flags_from(self.hold(f'{CCR} {"|&   ^"[self.r9]} {self.fetch() & 0xff}u'))

    def op_move_to_ccr_sr(self):
        if self.op & 0x200:
            raise Leave('the status register')
        value, _ = self.operand(2)
        self.clocks = 10 + operand_clocks(self.mode, self.reg, False)
        self.commit()
        self.flags_from(value)

    def op_move_from_sr(self):
        self.clocks = 11 + operand_clocks(self.mode, self.reg, False) if self.mode >= 2 else 7
        _, address = self.operand(2)
        self.result(2, address, lambda: self.hold(f'(c->sr & 0xff00u) | {CCR}'))

    def op_swap(self):
        self.clocks = 7
        self.set_data(self.reg, 4, self.logic(self.hold(f'd{self.reg} >> 16 | d{self.reg} << 16'), 4))

    def op_ext(self):
        self.clocks = 7
        size = 4 if self.op & 0x40 else 2
        self.set_data(self.reg, size, self.logic(self.hold(f'(uint32_t)(int32_t)(int{BITS[size] // 2}_t)d{self.reg}'), size))

    def op_movem(self):
        size, listed = 4 if self.op & 0x40 else 2, self.fetch()
        rows = [i for i in range(16) if listed >> i & 1]
        if not rows:
            raise Leave('an empty list')
        column, total = control_column(self.mode, self.reg), size * len(rows)
        self.clocks = (11 if size == 4 else 7) * len(rows)

        def register(i):
            return f'{"d" if i < 8 else "a"}{i & 7}'
        if self.op & 0x400:
            self.clocks += (26, 26, 0, 30, 33, 30, 34, 30, 33)[column]
            address = self.hold(f'a{self.reg}' if self.mode == 3 else self.address(self.mode, self.reg, size))
            self.emit(f'RR_READ(p, {address}, {self.at}, rr_read_run(k, {address}, {total + 2}u));')          # the 68000 reads one word more
            self.reads.append((address, total // 2 + 1))
            for n, i in enumerate(rows):
                self.emit(f'{register(i)} = {self.extended(f"rr_get{size}(p + {n * size})", size)};')
            if self.mode == 3:
                self.emit(f'a{self.reg} = {address} + {total}u;')
            return
        self.clocks += (23, 0, 23, 27, 30, 27, 31, 0, 0)[column]
        if self.mode == 4:
            address, rows = self.hold(f'a{self.reg} - {total}u'), [15 - i for i in reversed(rows)]          # from the lowest address: the last one stored first
        else:
            address = self.hold(self.address(self.mode, self.reg, size))
        self.emit(f'RR_WRITE(p, {address}, {self.at}, rr_write_run(k, {address}, {total}u));')
        self.writes, self.stored = total // 2, ('p', total)
        for n, i in enumerate(rows):
            self.emit(f'rr_put{size}(p + {n * size}, {register(i)});')
        if self.mode == 4:
            self.emit(f'a{self.reg} = {address};')

    def op_tst(self):
        value, _ = self.operand(self.size)
        self.clocks = 7 + operand_clocks(self.mode, self.reg, self.sz == 2)
        self.commit()
        self.logic(value, self.size)

    def op_tas(self):
        value, address = self.operand(1)
        self.clocks = 11 + operand_clocks(self.mode, self.reg, False) if self.mode >= 2 else 10
        self.result(1, address, lambda: f'{self.logic(value, 1)} | 0x80u')

    def op_link(self):
        if self.reg == 7:
            raise Leave('LINK A7')
        self.clocks = 25
        self.push(f'a{self.reg}')
        self.emit(f'a{self.reg} = a7; a7 += {signed(self.fetch(), 16) & 0xffffffff}u;')

    def op_unlk(self):
        if self.reg == 7:
            raise Leave('UNLK A7')
        self.clocks = 15
        pointer, address = self.memory(f'a{self.reg}', 4)
        self.emit(f'a7 = {address} + 4u; a{self.reg} = rr_get4({pointer});')

    def op_rts(self):
        self.clocks, self.ends = 15, True
        pointer, address = self.memory('a7', 4)
        self.emit(f'const uint32_t back = rr_get4({pointer}); if (back & 1) LEAVE({self.at});')          # an odd address: the machine faults in this instruction
        self.emit(f'a7 = {address} + 4u; to = back - base;')

    def op_jsr_jmp(self):
        call, column = not self.op & 0x40, control_column(self.mode, self.reg)
        self.clocks = ((18, 0, 0, 25, 28, 25, 29, 25, 28) if call else (7, 0, 0, 14, 17, 14, 18, 14, 17))[column]
        self.ends = True
        if self.mode == 7 and self.reg == 2 and not call:
            self.targets, self.jump = [self.at + 2 + signed(self.fetch(), 16)], 'always'
            return
        to = self.hold(self.address(self.mode, self.reg, 4))
        self.require(f'!({to} & 1)')
        self.call = call
        if call:
            self.push(f'base + {self.next}u')
        self.emit(f'to = {to} - base;')

    def op_addq_subq(self):
        amount, minus, size, long = self.r9 or 8, self.op & 0x100, self.size, self.sz == 2
        if self.mode == 1:
            self.clocks = 7
            self.emit(f'a{self.reg} {"-" if minus else "+"}= {amount}u;')
            return
        self.clocks = (15 if long else 11) + operand_clocks(self.mode, self.reg, long) if self.mode >= 2 else 7
        value, address = self.operand(size)
        self.result(size, address, lambda: (self.subtract if minus else self.add)(value, f'{amount}u', size))

    def op_scc(self):
        self.clocks = 17 + operand_clocks(self.mode, self.reg, False) if self.mode else 13
        _, address = self.operand(1)
        self.result(1, address, lambda: self.hold(f'{COND[self.op >> 8 & 15]} ? 0xffu : 0u'))

    def op_dbcc(self):
        self.targets, self.jump, self.more = [self.at + 2 + signed(self.fetch(), 16)], 'when', 17
        self.emit(f'int go = 0; if ({COND[self.op >> 8 & 15]}) u += {14 * CLOCK}; else {{ u += {17 * CLOCK}; const uint32_t left = (d{self.reg} - 1) & 0xffffu; '
                  f'd{self.reg} = (d{self.reg} & 0xffff0000u) | left; go = left != 0xffffu; }}')

    def op_bcc(self):
        short, condition = self.op & 0xff, self.op >> 8 & 15
        self.targets = [self.at + 2 + (signed(short, 8) if short else signed(self.fetch(), 16))]
        if condition == 1:
            self.clocks, self.ends, self.jump, self.call = 21 if short else 25, True, 'always', True
            self.push(f'base + {self.next}u')
            return
        self.clocks = 13 if short else 14
        self.ends, self.jump = condition == 0, 'when' if condition else 'always'
        if condition:
            self.emit(f'const int go = {COND[condition]};')

    def op_logic_arith(self):
        line, size, n, long = self.op >> 12, self.size, self.r9, self.sz == 2
        value, address = self.operand(size)
        operand = operand_clocks(self.mode, self.reg, long)
        register = self.hold(f'd{n} & {MASK[size]}' if size < 4 else f'd{n}')
        if self.op & 0x100:
            self.clocks = (15 if long else 11) + operand if self.mode >= 2 else 7 + operand
            self.result(size, address, lambda: self.subtract(value, register, size) if line == 9 else self.add(value, register, size) if line == 0xd else
                        self.logic(self.hold(f'{value} {"|" if line == 8 else "^" if line == 0xb else "&"} {register}'), size))
            return
        self.clocks = 7 + operand
        self.commit()
        if line == 0xb:
            self.subtract(register, value, size, compare=True)
            return
        self.set_data(n, size, self.subtract(register, value, size) if line == 9 else self.add(register, value, size) if line == 0xd else
                      self.logic(self.hold(f'{register} {"|" if line == 8 else "&"} {value}'), size))

    def op_addr_arith(self):
        size, line = 4 if self.op & 0x100 else 2, self.op >> 12
        value, _ = self.operand(size)
        value = self.hold(self.extended(value, size))
        self.clocks = 7 + operand_clocks(self.mode, self.reg, size == 4)
        self.commit()
        if line == 0xb:
            self.subtract(self.hold(f'a{self.r9}'), value, 4, compare=True)
        else:
            self.emit(f'a{self.r9} {"-" if line == 9 else "+"}= {value};')

    def op_addx_subx(self):
        size, plus, long = self.size, self.op >> 12 == 0xd, self.sz == 2
        operation = self.add if plus else self.subtract
        if not self.op & 8:
            self.clocks = 7
            right, left = (self.hold(f'd{n} & {MASK[size]}') for n in (self.reg, self.r9))
            self.set_data(self.r9, size, operation(left, right, size, extend='x', keep_zero=True))
            return
        self.clocks = 40 if long else 28
        right, _ = self.operand(size, 4, self.reg)
        left, address = self.operand(size, 4, self.r9)
        self.result(size, address, lambda: operation(left, right, size, extend='x', keep_zero=True))

    def op_cmpm(self):
        size = self.size
        self.clocks = 26 if size == 4 else 18
        right, _ = self.operand(size, 3, self.reg)
        left, _ = self.operand(size, 3, self.r9)
        self.commit()
        self.subtract(left, right, size, compare=True)

    def op_exg(self):
        self.clocks, mode = 13, self.op >> 3 & 31
        x, y = f'{"a" if mode == 9 else "d"}{self.r9}', f'{"d" if mode == 8 else "a"}{self.reg}'
        held = self.hold(x)
        self.emit(f'{x} = {y}; {y} = {held};')

    def op_mul(self):
        value, _ = self.operand(2)
        self.clocks = 76 + operand_clocks(self.mode, self.reg, False)
        self.commit()
        self.set_data(self.r9, 4, self.logic(self.hold(
            f'(uint32_t)((int32_t)(int16_t){value} * (int32_t)(int16_t)d{self.r9})' if self.op & 0x100 else f'{value} * (d{self.r9} & 0xffffu)'), 4))

    def op_div(self):
        value, _ = self.operand(2)
        n, with_sign = self.r9, self.op & 0x100
        self.clocks = (169 if with_sign else 130) + operand_clocks(self.mode, self.reg, False)
        self.require(f'{value} != 0')           # the exception is the machine's
        self.commit()
        if with_sign:
            self.emit(f'const int32_t by = (int16_t){value}; const int64_t q = (int64_t)(int32_t)d{n} / by; const int32_t r = (int32_t)((int64_t)(int32_t)d{n} % by);')
            overflow = 'q < -32768 || q > 32767'
        else:
            self.emit(f'const uint32_t q = d{n} / {value}, r = d{n} % {value};')
            overflow = 'q > 0xffffu'
        self.emit(f'if ({overflow}) {{ nn = vv = 0x80000000u; zz = 1; C = 0; }}')
        self.emit(f'else {{ d{n} = (uint32_t)r << 16 | ((uint32_t)q & 0xffffu); nn = zz = (uint32_t)(int32_t)(int16_t)q; vv = 0; C = 0; }}')

    def op_shift_mem(self):
        self.clocks = 14 + operand_clocks(self.mode, self.reg, False)
        value, address = self.operand(2)
        self.result(2, address, lambda: self.shift(self.op >> 9 & 3, value, '1u', 2))

    def shift(self, kind: int, value: str, count: str, size: int) -> str:
        """A shift or rotate whose count is not small and constant, and every rotate: the machine's own loop."""
        self.emit(f'const rr_shifted s = rr_shift({kind}, {int(bool(self.op & 0x100))}, {value}, {count}, {BITS[size]}, X); '
                  f'nn = {self.extended("s.value", size)}; zz = s.value; vv = s.over; C = s.carry; X = s.extend;')
        return 's.value'

    def op_shift_reg(self):
        size, kind, left, n = self.size, self.op >> 3 & 3, self.op & 0x100, self.reg
        value, bits = self.hold(f'd{n} & {MASK[size]}'), BITS[size]
        if self.op & 0x20:
            count = self.hold(f'd{self.r9} & 63u')
            self.clocks, self.more = 13, 189
            self.emit(f'u += {3 * CLOCK} * (int){count};')
            self.set_data(n, size, self.shift(kind, value, count, size))
            return
        count = self.r9 or 8
        self.clocks = 13 + 3 * count
        if kind > 1:
            self.set_data(n, size, self.shift(kind, value, f'{count}u', size))
            return
        overflow = '0'
        if left:
            result = self.hold(f'{value} << {count} & {MASK[size]}' if count < bits else '0u')
            self.emit(f'C = X = {value} >> {bits - count} & 1;')
            if kind == 0:               # V: a bit of the sign changed on the way
                top = (1 << bits) - (1 << bits - count - 1) if count < bits else 0xff
                overflow = f'({value} & {top}u) != 0 && ({value} & {top}u) != {top}u' if count < bits else f'{value} != 0'
        else:
            result = self.hold(f'(uint32_t)((int32_t)(int{bits}_t){value} >> {count}) & {MASK[size]}' if kind == 0 else f'{value} >> {count}')
            self.emit(f'C = X = {value} >> {count - 1} & 1;')
        self.emit(f'nn = {self.extended(result, size)}; zz = {result}; vv = (uint32_t)({overflow}) << 31;')
        self.set_data(n, size, result)

    # ---- what the region needs to know ----
    def bound(self) -> int:
        """The most clocks this instruction can take, wait states included."""
        return self.clocks + self.more + len(self.words) * FETCH_WAIT + sum(n for _, n in self.reads) * READ_WAIT + self.writes * WRITE_WAIT


class Region:
    """Instructions in a row from a byte offset of some code, while they translate and while something reaches them: the start, the places of `entered` (byte offsets in
    the code), what follows an instruction or a call, the direct branches inside the region."""

    def __init__(self, code: bytes, start: int, handlers: list[str], entered: Iterable[int] = (), limit: int = REGION):
        words = struct.unpack(f'>{len(code) // 2}H', code[:len(code) & ~1])
        first = at = start >> 1
        self.resumes = None             # where the code goes on after this region, in the code: after its length, or after the instruction that is the machine's
        found: dict[int, Instruction] = {}
        while at < len(words):
            handler = handlers[words[at]]
            count = words_of(words[at], handler)
            if handler == 'op_illegal' or at + count > len(words):
                break
            if at + count - first > limit:
                self.resumes = 2 * at
                break
            try:
                found[2 * (at - first)] = Instruction(words[at:at + count], 2 * (at - first), handler)
            except Leave:
                self.resumes = None if handler in ('op_rte', 'op_rtr') else 2 * (at + count + (words[at] & 0xFFF0 == 0x4E40))
                break
            at += count
        wanted = {0, *(e - start for e in entered)} & set(found)
        todo, reached = list(wanted), set()
        while todo:
            place = todo.pop()
            while place in found and place not in reached:
                reached.add(place)
                i = found[place]
                todo += i.targets
                if i.ends and not i.call:
                    break
                if i.call:
                    wanted.add(i.next)
                place = i.next
        self.instructions = [i for at, i in found.items() if at in reached]
        if found and max(found) not in reached:
            self.resumes = None
        self.start, self.size = start, self.instructions[-1].next if self.instructions else 0
        self.labels = {to for i in self.instructions for to in i.targets} & reached
        # The most that runs from an instruction to the next check of the budget.
        self.stretch, total = {}, 0
        for i in reversed(self.instructions):
            total = i.bound() + (0 if i.ends else total)
            self.stretch[i.at] = total
            if total > STRETCH:
                self.labels.add(i.at)
            if i.at in self.labels:
                total = 0
        self.entries = sorted(reached)          # all: the machine may come back anywhere after an event, a device or an exception
        self.keys = {at: code[start + at:start + at + KEY] for at in self.entries}
        # The bytes compared: the instructions, and enough after a short end for the search to read eight bytes at each entry.
        self.raw = code[start:start + max(self.size, KEY, self.entries[-1] + 8 if self.entries else 0)]

    def text(self, name: str) -> str:
        """The C function; its `entry` is the place of `entries` the machine comes in by."""
        here, entries = {i.at for i in self.instructions}, self.entries
        body, exits = [], set()

        def go(to: int) -> str:
            if to in here:
                return f'goto i{to};'
            exits.add(to)
            return f'goto o{to & 0xffffffff:x};'
        for i in self.instructions:
            if i.at in self.labels or i.at in entries:
                body.append(f'i{i.at}:;')
            if i.at in self.labels:
                body.append(f'    if (u > {-self.stretch[i.at] * CLOCK}) LEAVE({i.at});')
            body.append('    {')
            body += ['        ' + line for line in i.lines]
            waits = ''.join(f' + {n} * rr_read_wait(k, {address})' for address, n in i.reads) + (f' + {i.writes} * ww' if i.writes else '')
            body.append(f'        u += {i.clocks * CLOCK + 1} + {len(i.words)} * fw{waits};')
            if i.stored:
                after = '' if i.ends and not i.targets else f'to = {(i.targets[0] if i.ends else i.next) & 0xffffffff}u; '
                body.append(f'        if (rr_own(k, {i.stored[0]}, {i.stored[1]}, {len(self.raw)})) {{ {after}goto out; }}')
            if i.jump == 'always':
                body.append('        ' + go(i.targets[0]))
            elif i.jump == 'when':
                body.append(f'        if (go) {go(i.targets[0])}')
            elif i.ends:
                body.append('        goto out;')
            body.append('    }')
        last = self.instructions[-1]
        if not last.ends:
            body.append(f'    to = {self.size}u; goto out;')
        body += [f'o{to & 0xffffffff:x}: to = {to & 0xffffffff}u; goto out;' for to in sorted(exits)]
        return '\n'.join([f'void {name}(rr_region *k, uint32_t base, int entry) {{', '    RR_ENTER', '    switch (entry) {',
                          *[f'    case {n}: goto i{e};' for n, e in enumerate(entries[1:], 1)], f'    default: goto i{entries[0]};', '    }', *body, 'out:', '    RR_OUT', '}'])


def read_places(path) -> list[bytes]:
    """The code a reference run came to, `PLACE` bytes each (native/cdi_machine/cdi_steps.c)."""
    from pathlib import Path
    data = Path(path).read_bytes()
    return [data[at:at + PLACE] for at in range(0, len(data) - PLACE + 1, PLACE)]


def regions_of(code: bytes, entered: Iterable[int], handlers: list[str]) -> list[Region]:
    """The regions that hold the entries of some code, in the order of their starts."""
    entered = {e for e in entered if not e & 1 and 0 <= e < len(code) - 8}
    waiting, regions, done = sorted(entered, reverse=True), [], set()
    while waiting:
        start = waiting.pop()
        if start in done:
            continue
        region = Region(code, start, handlers, entered)
        if region.instructions:
            regions.append(region)
            done |= {start + i.at for i in region.instructions}
        if region.resumes is not None and region.resumes not in done and region.resumes < len(code) - 8:
            waiting.append(region.resumes)
            waiting.sort(reverse=True)
        done.add(start)
    return [region for region in regions if len(region.instructions) > 1]


def plan(modules: Iterable[bytes], places: Iterable[bytes], handlers: list[str]) -> tuple[list[Region], dict]:
    """The regions of a game: the code its routes came to, in the modules, then outside them. The rest of the modules stays with the native steps: a route
    the regions were not made from runs as much of them as the routes did (docs/CDI.md), and the program stays smaller."""
    places = list(places)
    arrived = {place[:KEY] for place in places}
    regions, covered, others = [], {}, 0

    def cover(region: Region, whole: bool) -> None:
        for at, key in region.keys.items():
            covered[key] = max(covered.get(key, 0), KEEP if whole else region.size - at)
    for module in modules:
        for region in regions_of(module, walk(module, handlers)[1], handlers):
            if arrived.isdisjoint(region.keys.values()):
                others += 1
                continue
            cover(region, True)
            regions.append(region)
    inside = len(regions)
    for place in places:
        for region in regions_of(place, (0,), handlers):
            if len(region.raw) >= KEY and covered.get(region.raw[:KEY], 0) < min(region.size, KEEP):
                cover(region, False)
                regions.append(region)
    return regions, {'regions_in_modules': inside, 'regions_outside_modules': len(regions) - inside, 'module_regions_left_to_steps': others}


def write_regions(target, regions: Iterable[Region]) -> dict:
    """Write `target`/rr_cdi_regions*.c for these regions (the same bytes once) and their tables. Files an earlier, larger set left are emptied."""
    from pathlib import Path
    from .conversion_common import write_if_changed
    target, seen, kept = Path(target), {}, []
    for region in regions:
        known = seen.get(region.raw)
        if known is None:
            seen[region.raw] = region
            kept.append(region)
    files, per = [], 250
    for number, first in enumerate(range(0, len(kept), per)):
        text = '\n\n'.join(region.text(f'rr_region{first + n}') for n, region in enumerate(kept[first:first + per]))
        name = f'rr_cdi_regions{number}.c'
        write_if_changed(target / name, f'/* Generated: regions of CD-i code translated to C (retrorecomp/cdi_translate.py). */\n#include "cdi_regions.h"\n\n{text}\n'.encode('ascii'))
        files.append(name)
    starts, total = [], 0
    for region in kept:
        starts.append(total)
        total += len(region.entries)
    lines = ['/* Generated: the regions of this game and where they are entered. */', '#include "cdi_regions.h"', '']
    lines += [f'void rr_region{n}(rr_region *, uint32_t, int);\nstatic const uint8_t b{n}[] = {{{",".join(map(str, region.raw))}}};' for n, region in enumerate(kept)]
    lines += ['const rr_region_code rr_region_codes[] = {', *[f'{{rr_region{n}, b{n}, {first}, {len(region.raw)}, {len(region.entries)}}},' for n, (region, first) in enumerate(zip(kept, starts))], '{0}};', f'const int rr_region_count = {len(kept)};']
    lines += ['const rr_region_place rr_region_places[] = {', *[' '.join(f'{{{at >> 1},{min(255, region.stretch[at] + 3 >> 2)}}},' for at in region.entries) for region in kept], '{0, 0}};',
              f'const int rr_region_place_count = {total};', '']
    write_if_changed(target / 'rr_cdi_region_index.c', '\n'.join(lines).encode('ascii'))
    for old in target.glob('rr_cdi_regions*.c'):
        if old.name not in files:
            write_if_changed(old, b'/* Generated: empty. */\n')
    return {'regions': len(kept), 'entries': total, 'bytes': sum(region.size for region in kept), 'instructions': sum(len(region.instructions) for region in kept), 'files': files}
