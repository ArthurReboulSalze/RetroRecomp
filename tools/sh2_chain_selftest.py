"""The SH-2 chain without a ROM: decoder, native runs against the interpreter, waits, two CPUs, states (needs a C compiler).

    python -B tools/sh2_chain_selftest.py              the short level
    python -B tools/sh2_chain_selftest.py --long       thirty seeds never used before (heavy: through the heavy slot)
    python -B tools/sh2_chain_selftest.py --defects    each defect the SH-2 gate found, put back on a copy: the checks must see it

A random program runs side by side in the interpreter, in the native runs, and in both with a device that answers WAIT at random, and once
more with its state saved and loaded at each stop. After every slice registers, states, the cache with its replacement order, memory, the
device accesses with their times and the counts must be the same. The programs rewrite their own code through both views of the cache, run
code from the cache's data array and around the cache, sleep, trap, take interrupts and address errors, and drive the DMA controller, the
timers and the divider. The on-chip modules have directed checks of their own, whose answers come from the hardware manual.

This shows that the native code is the interpreter's, not that either is a real SH-2: both expand the pinned core's operations. What this
shows and what it does not, with the cases still open: docs/CPU_SH2.md, section 6.
"""
from __future__ import annotations

import argparse
import random
import shutil
import struct
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp import sh2_chain, sh2_core, sh2_decode  # noqa: E402
from retrorecomp.core import run, toolchain  # noqa: E402
from retrorecomp.platforms import build_executable, build_jobs, cmake_target_args  # noqa: E402

CODE, HANDLER, ARRAY = 0x06000800, 0x06000400, 0xC0000000
# Cache control: enabled, off, two-way, no data fill, no instruction fill, two-way without data fill.
CACHE_MODES = ('1', '0', '9', '5', '3', 'd')
SHORT_SEEDS = tuple(range(1, 7))
SLICES = 3000
THROUGH = 0x20000000
LEAST_SHARE = .8                        # of a program's words that must run with the cache on: below it the program turns in a corner and proves little
KINDS = 22                              # the kinds of `Program.special`


class Program:
    """A random program in SDRAM. r8 to r11 stay pointers (two in memory, one device, one cache-through), r14 counts loops, r15 is the stack."""

    def __init__(self, seed: int, blocks: int = 60):
        self.r, self.words, self.pc = random.Random(seed), {}, CODE
        self.data: dict[int, int] = {}                                       # words that are no code
        self.rows = [row for row in sh2_decode.ROWS if row[4] in ('plain', 'mem', 'ctlmem', 'ctl')]
        self.kinds = Counter()
        self.arrays = [self._array_routine(0)]
        own, self.r, self.called = self.r, random.Random(seed + 1000), 0          # the others do not shift the program's own choices
        self.arrays += [self._array_routine(1), self._array_routine(2)]
        self.r = own
        self.subroutines = []
        for _ in range(8):
            self.subroutines.append(self.pc)
            if self.r.random() < .5:
                self.pointers()
            self.filler(self.r.randrange(4, 20))
            self.emit(0x000B, self.slot_word())
        self.start = self.pc
        self.starts = [self.pc]                                             # every block: the checks start again from one now and then
        self.pointers()
        for row in self.rows:                                               # every operation that needs no setup, once
            word = self.random_word(row)
            if word is not None:
                self.emit(word)
        self.pointers()
        for word in (0xCC00, 0xCD00, 0xCE00, 0xCF00):
            self.emit(0xE000 | self.r.randrange(64), word | self.r.randrange(256))
        for index in range(blocks):
            self.block(index % KINDS if index < KINDS else None)            # every kind once, then at random
        # back to the start: R0 = its address, built byte by byte
        self.emit(0xE000 | self.start >> 24, 0x4018, 0xCB00 | self.start >> 16 & 255, 0x4018, 0xCB00 | self.start >> 8 & 255, 0x4018,
                  0xCB00 | self.start & 255, 0x402B, 0x0009)
        self._handler()

    def _handler(self) -> None:
        """Every vector: R0 and R1 kept, each on-chip source cleared (its flag read, then written to 0), a device read, RTE."""
        pool = (0xFFFFFE11, 0xFFFFFF8C, 0xFFFFFF9C, 0xFFFFFE80, 0xA518, 0xFFFFFF08)
        text = [0x2F06, 0x2F16,
                (1, 0), 0x6010, 0xE000, 0x2100,                                 # FTCSR
                (1, 1), 0x6012, 0xE000, 0x2102,                                 # CHCR0
                (1, 2), 0x6012, 0xE000, 0x2102,                                 # CHCR1
                (1, 3), 0x6010, (0, 4), 0x2101,                                 # WTCSR
                (1, 5), 0xE000, 0x2102,                                         # DVCR
                0xE040, 0x4018, 0x8401, 0x61F6, 0x60F6, 0x002B, 0x0009]
        text += [0x0009] * (len(text) & 1)
        base = HANDLER + 2 * len(text)
        for index, word in enumerate(text):
            at = HANDLER + 2 * index
            if isinstance(word, tuple):
                word = 0xD000 | word[0] << 8 | (base + 4 * word[1] - (at + 4 & ~3)) // 4
            self.words[at] = word
        self.data.update({base + 4 * index + 2 * half: value >> 16 * (1 - half) & 0xFFFF for index, value in enumerate(pool) for half in (0, 1)})

    def poke(self, *writes: tuple[int, int, int | None]) -> None:
        """(address, size, value) written through R13 and R12, or read when the value is None; the constants stay beside, jumped over."""
        self.align()
        text = 3 * len(writes) + 2
        base = self.pc + 2 * (text + (text & 1))
        values = [value for address, _, value in writes for value in (address, value or 0)]
        for index, (_, size, value) in enumerate(writes):
            width = {1: 0, 2: 1, 4: 2}[size]
            for register, place in ((13, 2 * index), (12, 2 * index + 1)):
                self.emit(0xD000 | register << 8 | (base + 4 * place - (self.pc + 4 & ~3)) // 4)
            self.emit(0x6CD0 | width if value is None else 0x2DC0 | width)
        self.emit(0xA000 | (base + 4 * len(values) - self.pc - 4) // 2 & 0xFFF, 0x0009)
        self.align()
        assert self.pc == base
        for value in values:
            for half in (value >> 16, value & 0xFFFF):
                self.data[self.pc] = half
                self.pc += 2

    def emit(self, *words: int) -> None:
        for word in words:
            self.words[self.pc] = word
            self.pc += 2

    def random_word(self, row=None) -> int | None:
        """An instruction (of this row) that keeps the pointers, or None when it would not."""
        r = self.r
        value, mask, name, form, kind = row or r.choice(self.rows)
        n, m = r.randrange(8), r.randrange(8)
        if name in ('LDC_SR', 'LDC_L_SR', 'LDC_GBR', 'LDC_VBR', 'LDC_L_GBR', 'LDC_L_VBR', 'LDS_PR', 'LDS_L_PR', 'TST_B_IMM', 'AND_B_IMM',
                    'XOR_B_IMM', 'OR_B_IMM') or 'INDEX' in name:
            return None                 # they need a setup: `special` writes them
        word = value | r.randrange(65536) & ~mask & 0xFFFF
        if form in ('nm', 'nmd4'):
            word = word & 0xF00F | n << 8 | m << 4
            if name in ('MAC_L', 'MAC_W'):
                word = word & 0xF00F | r.choice((8, 9)) << 8 | r.choice((8, 9, 8, 10)) << 4
            elif 'STORE' in name or 'PREDEC' in name:
                word = word & 0xF0FF | r.choice((8, 9) if 'PREDEC' in name else (8, 9, 10, 11)) << 8
            elif 'LOAD' in name or 'POSTINC' in name:
                word = word & 0xFF0F | r.choice((8, 9) if 'POSTINC' in name else (8, 9, 10, 11)) << 4
        elif form == 'm':
            word = word & 0xF0FF | (r.choice((8, 9, 10)) if name == 'TAS_B' else 9 if kind == 'ctlmem' else n) << 8
        elif form == 'ni' or form.startswith('npc'):
            word = word & 0xF0FF | n << 8
        elif form.startswith('r0d'):
            word = word & 0xFF0F | r.choice((8, 9, 10, 11)) << 4
        if name == 'MOV_L_PC':
            word = word & 0xFF00 | r.randrange(4, 12)
        if name == 'MOV_W_PC':
            word = word & 0xFF00 | r.randrange(4, 20)
        return word

    def slot_word(self) -> int:
        while True:
            word = self.random_word()
            if word is not None and sh2_decode.decode(word).kind in ('plain', 'mem'):
                return word

    def filler(self, count: int) -> None:
        while count:
            word = self.random_word()
            if word is not None:
                self.emit(word)
                count -= 1

    def pointers(self) -> None:
        for register in (8, 9):
            self.emit(0xE006 | register << 8, 0x4018 | register << 8, 0x7002 | register << 8, 0x4028 | register << 8,
                      0x7000 | register << 8 | self.r.randrange(32) * 4)
        self.emit(0xEB26, 0x4B18, 0x7B02, 0x4B28, 0xEA40, 0x4A18)

    def _array_routine(self, index: int) -> list[int]:
        """Sixteen words that a program copies to the cache's data array and calls: three routines loaded over each other, each with its native runs. The second
        reads a device that may wait and returns from the end of a line, its slot in the next; the third reads memory."""
        words = [[], [0x61A1, 0x62A0, 0x6393], [0x6182, 0x6292]][index]
        while len(words) < (12 if index != 1 else 7):
            word = self.random_word()
            if word is not None and sh2_decode.decode(word).kind == 'plain':
                words.append(word)
        return [*words, 0x000B, 0x7101 + index, *[0x0009] * (14 - len(words))]

    def special(self, kind: int | None = None) -> None:
        """What needs a setup: indexed and GBR forms, control registers, SLEEP, calls, code written while it runs, the data array."""
        r = self.r
        kind = r.randrange(KINDS) if kind is None else kind
        self.kinds[kind] += 1
        n, m = r.randrange(1, 8), r.randrange(1, 8)
        if kind == 0:
            for size in range(3):                                           # R0 may be loaded over: set before each
                self.emit(0xE000 | r.randrange(16) * 4, 0x000C | size | n << 8 | r.choice((8, 9, 10, 11)) << 4)
                self.emit(0xE000 | r.randrange(16) * 4, 0x0004 | size | r.choice((8, 9, 10, 11)) << 8 | m << 4)
        elif kind == 1:
            self.emit(0x0012 | n << 8, 0x401E | n << 8)
        elif kind == 2:
            self.emit(0x4F23, 0x4F27)
        elif kind == 3:
            self.emit(0xE000 | n << 8 | r.randrange(128))
            if r.random() < .5:
                self.emit(0x4008 | n << 8)
            self.emit(0x400E | n << 8)
        elif kind == 4:
            self.emit(0x4F03, 0x4F07)
        elif kind == 5:
            self.emit(0x4F22, 0x4F26)
        elif kind == 6:
            self.emit(0x002A | n << 8, 0x402A | n << 8)
        elif kind == 7:
            self.emit(0xE000 | n << 8, 0x400E | n << 8, 0x001B)             # every interrupt open, SLEEP
        elif kind == 8:
            self._written_word(n, m)
        elif kind == 9:
            self.emit(0x0022 | n << 8, 0x402E | n << 8, 0x4F13, 0x4F17)
        elif kind == 10:
            self.emit(0xA001, self.slot_word(), 0x0009)
        elif kind == 11:
            self.emit(0xE002 | n << 8, 0x0003 | n << 8 | (0x20 if r.random() < .5 else 0), 0x0009, 0x0009)
        elif kind == 12:
            self.align()
            self.emit(0xC702, 0x7000, 0x400B if r.random() < .5 else 0x402B, 0x0009, 0x0009, 0x0009, 0x0009)
        elif kind == 13:
            self._data_array()
        elif kind == 14:
            self._device_stack()
        elif kind == 15:
            self._rewritten_branch(n, ((0x0009, 0xA001), (0x0009, 0x8D01)))     # a plain word becomes a branch: its slot had no entry of its own
        elif kind == 16:
            self._written_word(n, m, 0x2A11)                                    # MOV.W R1,@R10: a device access that may wait
        elif kind == 17:
            self._transfer()
        elif kind == 18:
            self._timers(n)
        elif kind == 19:
            self._divider(n, m)
        elif kind == 21:
            self._count_down(n)
        else:
            self._rewritten_branch(n)

    def align(self) -> None:
        while self.pc & 3:
            self.emit(0x0009)

    def _written_word(self, n: int, m: int, new: int | None = None) -> None:
        """A word just ahead replaced by `new` (ADD #x,R1 when not given), through the cache or around it."""
        at = self.pc
        new = 0x7100 | self.r.randrange(4) if new is None else new
        if n == 1 and new & 0xFF00 == 0x2A00:
            n = 2                                                               # R1 is what the new word stores
        self.emit(0xC700, 0x7000, 0xE000 | n << 8 | new >> 8, 0x4018 | n << 8, 0x7000 | n << 8 | new & 127)
        if self.r.random() < .5:
            self.emit(0x6003 | m << 8, 0xED20, 0x4D18, 0x4D28, 0x2D0B)
        else:
            self.emit(0x6D03)
        place = self.pc + 4 + self.r.randrange(3) * 2
        self.emit(0x7D00 | place - (at + 4 & ~3) & 127, 0x2D01 | n << 4)
        while self.pc <= place:
            self.emit(0x0009)

    def _transfer(self) -> None:
        """A DMA channel set up and started: every size, both modes, from memory or from the device, sometimes off its boundary."""
        r = self.r
        channel, size = r.randrange(2), r.randrange(4)
        base, align = 0xFFFFFF80 + 16 * channel, (1, 2, 4, 16)[size]
        source = r.choice((0x06020000 + r.randrange(0x1000) // align * align, 0x26020000 + r.randrange(0x1000) // align * align, 0x4000, 0x4100))
        target = r.choice((0x06022000 + r.randrange(0x800) // align * align, 0x26022000 + r.randrange(0x800) // align * align, 0x4110))
        if r.random() < .1:
            target += 1
        control = r.randrange(3) << 14 | r.randrange(3) << 12 | size << 10 | (r.random() < .7) << 9 | r.randrange(2) << 6 | r.randrange(2) << 4 | r.randrange(2) << 2 | 1
        self.poke((0xFFFFFEE2, 2, r.randrange(0x10000) & 0xFFF0), (0xFFFFFFA0 + 8 * channel, 4, 64 + r.randrange(16)), (base + 12, 4, None), (base + 12, 4, 0),
                  (base, 4, source), (base + 4, 4, target), (base + 8, 4, r.randrange(1, 12) * (4 if size == 3 else 1)), (base + 12, 4, control),
                  (0xFFFFFFB0, 4, None), (0xFFFFFFB0, 4, r.choice((1, 9))))

    def _timers(self, n: int) -> None:
        """The free-running timer and the interval timer, with their interrupts; the count read into a register."""
        r = self.r
        self.poke((0xFFFFFE60, 2, r.randrange(16) << 8), (0xFFFFFEE2, 2, r.randrange(0x10000) & 0xFFF0), (0xFFFFFE16, 1, r.choice((0, 0, 1, 2))),
                  (0xFFFFFE17, 1, r.choice((0, 0x10))), (0xFFFFFE14, 1, r.randrange(1, 4)), (0xFFFFFE15, 1, r.randrange(256)),
                  (0xFFFFFE10, 1, r.choice((0, 8, 4, 2, 14))), (0xFFFFFE11, 1, r.randrange(2)), (0xFFFFFE80, 2, 0xA520 | r.randrange(4)))
        self.emit(0xED12, 0x7D00, 0xE0FE, 0x4018, 0x7012, 0x8400, 0x6003 | n << 8)      # R0 = 0xFFFFFE12; its byte to a register

    def _count_down(self, n: int) -> None:
        """The loops that only count a register down: their turns are jumped, as far as the next event."""
        form = self.r.randrange(3)
        self.emit(0xE000 | n << 8 | self.r.randrange(1, 128), *([0x4008 | n << 8] * self.r.randrange(3)))      # MOV #x,Rn ; SHLL2 Rn
        top = self.pc
        if form == 0:
            self.emit(*[0x0009] * self.r.randrange(4), 0x4010 | n << 8)                                     # NOP ; DT Rn ; BF top
        else:
            self.emit(0x4010 | n << 8 if form == 1 else 0x2008 | n << 8 | n << 4)                           # DT Rn, or TST Rn,Rn ; BF/S top
        self.emit((0x8F00 if form else 0x8B00) | (top - self.pc - 4) // 2 & 255)
        if form:
            self.emit(0x0009 if form == 1 else 0x70FF | n << 8)                                             # NOP, or ADD #-1,Rn

    def _divider(self, n: int, m: int) -> None:
        """A division, some by zero with the interrupt on, and its result read at once."""
        r = self.r
        self.poke((0xFFFFFF08, 4, r.choice((0, 2))), (0xFFFFFF00, 4, r.choice((0, 1, 7, 0xFFFFFFFD, r.getrandbits(32)))),
                  (0xFFFFFF10, 4, r.choice((0, 0xFFFFFFFF, r.getrandbits(32)))), (0xFFFFFF14, 4, r.getrandbits(32)), (0xFFFFFF14, 4, None))
        self.emit(0x60C3 | n << 8)

    def _device_stack(self) -> None:
        """RTE with its stack on a device that keeps what it is given: a long read twice would be seen."""
        self.align()
        # R12 = R15, R15 = 0x417C, SR then the address after the RTE pushed
        self.emit(0x6CF3, 0xEF41, 0x4F18, 0x7F7C, 0x4F03, 0xC702, 0x2F06, 0x002B, 0x0009, 0x0009, 0x6FC3)

    def _rewritten_branch(self, n: int, pairs=((0xA001, 0xA002), (0xA002, 0xA001), (0x8D01, 0xA002), (0xA001, 0x8D02), (0x8F01, 0x8F02),
                                               (0x8D02, 0x8D01))) -> None:
        """A word replaced by a branch of another displacement or kind, then run with its old slot."""
        self.align()
        old, new = self.r.choice(pairs)
        self.emit(0xC704, 0x6D03, 0xE000 | n << 8 | new >> 8 & 127, 0x4018 | n << 8, 0x7000 | n << 8 | new & 127, 0xEC80, 0x4C18, 0x0009,
                  0x2C0B | n << 4, 0x2DC1, old, self.slot_word(), 0x0009, 0x7101, 0x7201, 0x7301)

    def _data_array(self) -> None:
        """The routine copied to the data array, then called there."""
        self.align()
        # R13 = 0xC0000000, R12 = 8 longs, R0 = the routine below
        self.emit(0xC709, 0xEDC0, 0x4D18, 0x4D28, 0xEC08, 0x6106, 0x2D12, 0x7D04, 0x4C10, 0x8BFA)
        self.emit(0xEDC0, 0x4D18, 0x4D28, 0x4D0B, 0x0009, 0xA013, 0x0009, 0x0009, 0x0009, 0x0009)
        assert self.pc % 4 == 0
        self.emit(*self.arrays[self.called % 3])
        self.called += 1

    def block(self, kind: int | None = None) -> None:
        r = self.r
        self.starts.append(self.pc)
        self.pointers()
        self.emit(0xEE00 | r.randrange(2, 6))
        top = self.pc
        self.filler(r.randrange(5, 30))
        if r.random() < .5:
            self.emit(0x8901 if r.random() < .5 else 0x8B01)
            self.filler(2)
        if r.random() < .5:
            self.emit(0x8D01 if r.random() < .5 else 0x8F01, self.slot_word())
            self.filler(1)
        if r.random() < .4:
            distance = (r.choice(self.subroutines) - self.pc - 4) // 2
            if -2048 <= distance:
                self.emit(0xB000 | distance & 0xFFF, self.slot_word())
        if kind is not None:
            self.special(kind)
        for _ in range(r.randrange(4)):
            self.special()
        if r.random() < .3:
            self.emit(0xC321)                                               # TRAPA 33
        if r.random() < .2:
            self.pointers()
            self.emit(0xE000 | r.randrange(64), r.choice((0xCC00, 0xCD00, 0xCE00, 0xCF00)) | r.randrange(256))
        self.pointers()
        self.emit(0x4E10)
        distance = (top - self.pc - 4) // 2
        if distance >= -128:
            self.emit(0x8B00 | distance & 255)

    def write(self, folder: Path, cases: dict[str, str], chain=sh2_chain) -> None:
        image = bytearray(0x40000)
        for address, word in {**self.words, **self.data}.items():
            struct.pack_into('>H', image, address & 0x3FFFF, word)
        for vector in range(256):
            struct.pack_into('>I', image, vector * 4, HANDLER)
        fill = random.Random(5)
        image[0x20000:0x21000] = bytes(fill.randrange(256) for _ in range(0x1000))
        words = {address | view: word for view in (0, THROUGH) for address, word in self.words.items()}
        images = [{ARRAY + 2 * index: word for index, word in enumerate(routine)} for routine in self.arrays]
        words.update(images[0])

        def entered(words: dict[int, int]) -> set[int]:
            plain, skip = set(), False
            for address in sorted(words):
                if skip and address - 2 in words:
                    skip = False
                    continue
                plain.add(address)
                instruction = sh2_decode.decode(words[address])
                skip = bool(instruction and instruction.delayed)
            return plain
        folder.mkdir(parents=True, exist_ok=True)
        (folder / 'image.bin').write_bytes(image)
        (folder / 'start.txt').write_text(''.join(f'{address:08x}\n' for address in self.starts), encoding='ascii')
        chain.write(folder, words, entered(words), cases, images=[(image, entered(image)) for image in images[1:]])


def _handshake(folder: Path, cases: dict[str, str]) -> None:
    """Two CPUs that only talk through registers: the trace must not depend on how they are interleaved."""
    words: dict[int, int] = {}

    def assemble(pc, lines):
        labels, at = {}, pc
        for line in lines:
            if isinstance(line, str):
                labels[line] = at
            else:
                at += 2
        for line in lines:
            if isinstance(line, str):
                continue
            if isinstance(line, tuple):
                distance = (labels[line[1]] - pc - 4) // 2
                line = {'bra': 0xA000 | distance & 0xFFF, 'bf': 0x8B00 | distance & 255, 'bt': 0x8900 | distance & 255}[line[0]]
            words[pc] = line
            pc += 2
    base = [0xEA40, 0x4A18, 0x7A20]                                         # R10 = 0x4020
    assemble(0x06000800, [*base, 0xE100, 0xE500, 'loop', 0x7101, 0x611D, 0x6013, 0x81A0, 'wait', 0x85A1, 0x600D, 0x3010, ('bf', 'wait'),
                          0x6213, 0xE007, 0x2209, 0x7201, 'delay', 0x4210, ('bf', 'delay'), 0x7501, ('bra', 'loop'), 0x0009])
    assemble(0x06001000, [*base, 0xE200, 0xE500, 'poll', 0x85A0, 0x600D, 0x3020, ('bt', 'out'), 0x6203, 0xE305, 'delay', 0x4310, ('bf', 'delay'),
                          0x6023, 0x81A1, 'out', 0x7501, 0xE307, 'rest', 0x4310, ('bf', 'rest'), ('bra', 'poll'), 0x0009])
    image = bytearray(0x40000)
    for address, word in words.items():
        struct.pack_into('>H', image, address & 0x3FFFF, word)
    plain, skip = set(), False
    for address in sorted(words):
        if skip:
            skip = False
            continue
        plain.add(address)
        skip = sh2_decode.decode(words[address]).delayed
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'image.bin').write_bytes(image)
    sh2_chain.write(folder, words, plain, cases)


def _cmake(project: Path, native: Path, names: list[str]) -> Path:
    """One executable a program, over one library of the staged core and the runtime."""
    core = sorted(path.relative_to(project).as_posix() for path in (project / 'core/src').glob('*.c'))
    lines = ['cmake_minimum_required(VERSION 3.20)', 'project(Sh2ChainChecks C)', 'set(CMAKE_C_STANDARD 11)',
             f'add_library(chain STATIC "{(native / "sh2_runtime.c").as_posix()}" "{(native / "sh2_onchip.c").as_posix()}" ' + ' '.join(core) + ')',
             f'target_include_directories(chain PUBLIC core/include core/src "{native.as_posix()}")']
    for name in names:
        lines += [f'add_executable({name} {name}/runs0.c {name}/install.c "{(native / "sh2_chain_checks.c").as_posix()}")',
                  f'target_link_libraries({name} PRIVATE chain)']
    lines += [f'add_executable(onchip "{(native / "sh2_onchip_checks.c").as_posix()}")', 'target_link_libraries(onchip PRIVATE chain)']
    lines += [f'add_executable(decode "{(native / "sh2_decode_dump.c").as_posix()}")', 'target_link_libraries(decode PRIVATE chain)']
    (project / 'CMakeLists.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
    cmake, generator = toolchain()
    run([cmake, '-S', project, '-B', project / 'build', '-G', generator, '-DCMAKE_BUILD_TYPE=Release', *cmake_target_args()], log=project / 'build.log')
    run([cmake, '--build', project / 'build', '--config', 'Release', '--parallel', build_jobs()], log=project / 'build.log', timeout=1800)
    return project / 'build'


def check_decoder(program: Path) -> list[str]:
    """Our table against the staged core's decoder, over every word."""
    failures = []
    output = subprocess.run([str(program)], capture_output=True, text=True, timeout=120, check=True).stdout.splitlines()
    if len(output) != 65536:
        return [f'decoder: {len(output)} words']
    for word, line in enumerate(output):
        name, *fields = line.split()
        ours = sh2_decode.decode(word)
        wanted = ['UNSUPPORTED'] if ours is None else [ours.name, *map(str, (ours.rn, ours.rm, ours.imm, ours.disp, int(ours.delayed)))]
        if ([name] if name == 'UNSUPPORTED' else [name, *fields]) != wanted:
            failures.append(f'decoder: {word:04x} {line} here {wanted}')
    return failures[:5]


def _game(program: Path, folder: Path, mode: str, *arguments: str) -> tuple[bool, str]:
    result = subprocess.run([str(program), 'play', str(folder), str(SLICES), mode, *arguments], capture_output=True, text=True, timeout=600)
    return result.returncode == 0, result.stdout


def run_checks(project: Path, seeds=SHORT_SEEDS, *, native: Path | None = None, chain=sh2_chain, modes=CACHE_MODES) -> dict:
    """Builds and runs everything; `native` and `chain` may be a copy with a defect put back."""
    native = native or ROOT / 'native' / 'sh2_chain'
    sh2_core.stage(project / 'core')
    cases = sh2_chain.operation_cases((project / 'core/src/operation_cases.inc').read_text(encoding='utf-8'))
    names, kinds, programs, shares, array, through, dma, jumped = [], Counter(), {}, [], [], [], 0, 0
    for seed in seeds:
        program = Program(seed)
        program.write(project / f'p{seed}', cases, chain)
        kinds.update(program.kinds)
        names.append(f'p{seed}')
        programs[f'p{seed}'] = program
    _handshake(project / 'handshake', cases)
    build = _cmake(project, native, [*names, 'handshake'])
    failures = check_decoder(build_executable(build, 'decode'))
    onchip = subprocess.run([str(build_executable(build, 'onchip'))], capture_output=True, text=True, timeout=300)
    failures += [f'on-chip: {line}' for line in onchip.stdout.splitlines()[:-1]] + ([] if onchip.stdout else ['on-chip: no answer'])
    seen: set[str] = set()
    whole = 0
    for name in names:
        for mode in modes:
            good, text = _game(build_executable(build, name), project / name, mode)
            if not good:
                failures.append(f'{name} cache mode {mode}: ' + text.splitlines()[0] if text else f'{name} cache mode {mode}: no answer')
            seen.update(line.split()[1] for line in text.splitlines() if line.startswith('word '))
            whole += 'whole' in text
            covered = next((int(line.split()[1]) for line in text.splitlines() if line.startswith('addresses ')), 0)
            if mode == '9':                     # two-way: the data array is not a cache way there, so nothing but the program changes it
                array += [int(value) for value in next((line.split()[1:] for line in text.splitlines() if line.startswith('array ')), (0, 0))]
            through += [int(value) for value in next((line.split()[1:] for line in text.splitlines() if line.startswith('through ')), (0, 0))]
            dma += next((int(line.split()[1]) for line in text.splitlines() if line.startswith('dma ')), 0)
            jumped += next((int(line.split()[1]) for line in text.splitlines() if line.startswith('jumped ')), 0)
            share = covered / sum(CODE <= address < ARRAY for address in programs[name].words)
            shares.append(share)
            if good and mode == '1' and share < LEAST_SHARE:
                failures.append(f'{name}: only {share:.0%} of the program ran: the check is weak, not the code')
    if good := names and _game(build_executable(build, names[0]), project / names[0], '1', 'corrupt')[0]:
        failures.append(f'a register changed on purpose was not seen ({good})')
    two = subprocess.run([str(build_executable(build, 'handshake')), 'two', str(project / 'handshake')], capture_output=True, text=True, timeout=300)
    if two.returncode:
        failures.append('two CPUs: ' + two.stdout.splitlines()[-1])
    # a word that is no instruction is seen too: it begins, then takes the illegal instruction exception
    run_there, left_there = sum(array[::2]), sum(array[1::2])
    if '9' in modes and (not run_there or left_there > run_there / 100):
        failures.append(f'data array: {left_there} of {run_there} instructions left to the interpreter')
    if not sum(through[::2]) or sum(through[1::2]) > sum(through[::2]) / 5:
        failures.append(f'around the cache: {sum(through[1::2])} of {sum(through[::2])} instructions left to the interpreter')
    if not jumped:
        failures.append('no wait was jumped in any program')
    if not dma:
        failures.append('no DMA unit ran in any program')
    operations = {instruction.name for instruction in (sh2_decode.decode(int(word, 16)) for word in seen) if instruction}
    missing = sorted({row[2] for row in sh2_decode.ROWS} - operations)
    return {'pairs': len(names) * len(modes), 'whole': whole, 'failures': failures, 'operations': len(operations), 'missing': missing,
            'array': (run_there, left_there), 'through': (sum(through[::2]), sum(through[1::2])), 'dma': dma,
            'onchip': onchip.stdout.splitlines()[-1] if onchip.stdout else '', 'kinds': len(kinds), 'shares': shares, 'handshake': two.stdout.splitlines()[-1] if two.stdout else ''}


# The defects the SH-2 gate of 2 December 2026 found in the prototype, then those of the on-chip modules: (what, file, the text that fixes it, the text with the defect).
DEFECTS = (
    ('an interrupt held over a retried instruction is forgotten', 'sh2_runtime.c', 'else hold = c->irq_level', 'else hold = false && c->irq_level'),
    ('a held interrupt survives the jump to the next run', 'sh2_chain.py', "elif 'ctl' in sh2_decode.decode(self.words[pc]).kind:", 'elif False:'),
    ('an instruction the interpreter began is finished by the native code of the old word', 'sh2_runtime.c',
     'if (r == SH2_STEP_WAIT) { c->started = 2; return r; }', 'if (r == SH2_STEP_WAIT) return r;'),
    ('an entry no run knows is taken for a fault', 'sh2_chain.py', 'state->delay_target = dest; c->started = 3; return SH2_STEP_OK; }}',
     'state->delay_target = dest; return SH2_STEP_UNSUPPORTED; }}'),
    ('RTE reads its first long twice', 'sh2_native_ops.h', 'if (CTX->mac_opcode == 0x002b && CTX->mac_pc == OP_PC) to = CTX->mac_first_operand; else SH2_READ',
     'SH2_READ'),
    ('the slot of a rewritten branch leaves to the old target', 'sh2_chain.py', 'if (__builtin_expect(dest != 0x{static:08x}u, 0)) JUMP(dest);', ''),
    ('a divider interrupt that was withdrawn is taken', 'sh2_onchip.c', 'if ((divider | c->divu.control) & 2)', 'if (c->divu.control & 2)'),
    ('TAS.B reads its byte in the cache', 'sh2_native_ops.h', '(set_flag) ? to | 0x20000000u : to', 'to'),
    ('a version of the data array is taken without looking at its words', 'sh2_runtime.c', '&& !(((a ^ g->w0) & g->m0) | ((b ^ g->w1) & g->m1))) return', '&& (g || a || b)) return'),
    ('a version that waited is finished by another', 'sh2_runtime.c', 'if (c->started == 1 && version_at(c, s->pc | s->delay_pending) != UINT16_MAX) c->started = 3;', ''),
    ('a loop that counts down is jumped one turn too far', 'sh2_native_ops.h', 'if (k_ >= state->r[rn]) k_ = state->r[rn] - 1;', 'if (k_ >= state->r[rn]) k_ = state->r[rn];'),
    ('the first turn of a loop is taken for a settled one', 'sh2_native_ops.h', 'if (w_->pc == (head) && cyc - w_->at == (clocks) && c->jump', 'if (c->jump'),
    ('a jump goes past the next event', 'sh2_native_ops.h', 'k_ = (c->deadline - 1 - cyc) / (clocks);', 'k_ = (c->deadline + 40 - cyc) / (clocks);'),
    ('a DMA unit that waited begins again', 'sh2_onchip.c', 'if (r == SH2_STEP_WAIT) return r;', 'if (r == SH2_STEP_WAIT) { c->dma_done = 0; return r; }'),
)


def check_defects(project: Path, seeds=SHORT_SEEDS) -> list[str]:
    """Each defect put back on a copy of the sources: what the checks did not see."""
    import types
    missed = []
    for index, (what, name, good, bad) in enumerate(DEFECTS):
        folder = project / f'defect{index}'
        native = folder / 'native'
        shutil.copytree(ROOT / 'native' / 'sh2_chain', native, dirs_exist_ok=True)
        chain = sh2_chain
        source = (ROOT / 'retrorecomp' / name if name.endswith('.py') else native / name)
        text = source.read_text(encoding='utf-8')
        if text.count(good) != 1:
            raise SystemExit(f'{name}: the text of « {what} » is found {text.count(good)} times')
        if name.endswith('.py'):
            chain = types.ModuleType('retrorecomp.sh2_chain_defect')
            chain.__package__ = 'retrorecomp'
            exec(compile(text.replace(good, bad), name, 'exec'), chain.__dict__)
        else:
            source.write_text(text.replace(good, bad), encoding='utf-8', newline='\n')
        result = run_checks(folder, seeds, native=native, chain=chain)
        print(f'  {what}: {len(result["failures"])} failure(s)', flush=True)
        if not result['failures']:
            missed.append(what)
    return missed


def main() -> int:
    parser = argparse.ArgumentParser(description='The SH-2 chain without a ROM')
    parser.add_argument('--long', action='store_true', help='thirty seeds from --first')
    parser.add_argument('--first', type=int, default=1000)
    parser.add_argument('--defects', action='store_true', help='put each known defect back on a copy: it must be seen')
    parser.add_argument('--keep', type=Path, help='build in this folder and keep it')
    options = parser.parse_args()
    with tempfile.TemporaryDirectory() as temporary:
        project = options.keep or Path(temporary)
        if options.defects:
            missed = check_defects(project)
            print(f'{len(DEFECTS) - len(missed)} of {len(DEFECTS)} defects seen' + (f'; NOT SEEN: {missed}' if missed else ''))
            return 1 if missed else 0
        result = run_checks(project, range(options.first, options.first + 30) if options.long else SHORT_SEEDS)
        print(f"{result['pairs']} program and cache-mode pairs ({result['whole']} ran to the end), {result['operations']} operations run, "
              f"missing {result['missing']}, {result['kinds']} of {KINDS} special kinds; each pair ran {min(result['shares']):.0%} to {max(result['shares']):.0%} of its program; {result['array'][0]} instructions in the data array, {result['array'][1]} of them interpreted beside native runs; {result['through'][0]} around the cache, {result['through'][1]} interpreted; {result['dma']} DMA units; "
              f"{result['onchip']}; {result['handshake']}; {len(result['failures'])} failed")
        for line in result['failures'][:30]:
            print(' ', line)
        return 1 if result['failures'] or result['missing'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
