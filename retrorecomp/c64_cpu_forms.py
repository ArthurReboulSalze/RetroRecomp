"""The 6510's instructions as straight-line C++ (stage 1d, the native 6510 of the Commodore 64).

Each instruction becomes the code of its cycles, one bus access per cycle, written from OUR tables (addressing mode x operation), not from Peddle's text:
`exec_op(R &r, B &b, uint8_t op)` runs the cycles after the opcode fetch (the dispatcher fetched it) and returns false for an opcode it does not generate
(the twelve JAMs, the unstable ANE / LXA / SHA / SHX / SHY / TAS: those stay Peddle's, counted). `R` is the register block (Peddle's `reg`), `B` the bus.

The bus contract, which the machine gives (native/c64_machine) and the bench gives (tools/c64_cpu_selftest.py):
    b.read(a), b.write(a, v)   one cycle each: the machine's half ticks around the access; a read waits while RDY is low (the waiting cycles make no access), a write never waits
    b.begin(), b.end()         the machine's part of a cycle before and after the access (clock, events, VIC-II | drives, expansion port, end of line)
    b.rdy(), b.rd(a), b.wr(a, v), b.idle()   RDY low, the bare access of a cycle, a cycle with no access
    b.read_poll(a)             a read whose attempts (one more for every waiting cycle) each poll first: Peddle polls before its RDY check in PLP
    b.poll(), b.poll_again(), b.poll_irq(), b.poll_nmi()   Peddle's POLL_INT, POLL_INT_AGAIN, POLL_IRQ, POLL_NMI, placed where Peddle places them

What it is proved against (the five measures stay apart: this is CPU fidelity of the generated code, nothing about the game):
  - the published SingleStepTests 6502 vectors (hardware cycles), `peddle=False`: the cases of the generated opcodes (2,360,000 of the first 236), every bus cycle;
  - chips' m6502 (an independent core), `peddle=False`: 14.16 million random cases;
  - Peddle itself, `peddle=True`: per bus cycle and per instruction end, with random RDY, IRQ and NMI schedules (bench in tools/c64_cpu_selftest.py).

Where Peddle is not the hardware, the machine stays equal to Peddle (every route's frames equal to Peddle's is the gate) and the difference is declared in
PEDDLE_DIFFERENCES: it belongs in the report's hardware fidelity.
"""
from __future__ import annotations


# ---- operations -----------------------------------------------------------------------------------------------------------------
NZ = 'r.sr.n = (d) & 0x80; r.sr.z = ((d) & 0xFF) == 0;'

READ_OPS = {
    'LDA': 'r.a = d; ' + NZ.replace('(d)', 'r.a'),
    'LDX': 'r.x = d; ' + NZ.replace('(d)', 'r.x'),
    'LDY': 'r.y = d; ' + NZ.replace('(d)', 'r.y'),
    'LAX': 'r.a = r.x = d; ' + NZ.replace('(d)', 'r.a'),
    'AND': 'r.a &= d; ' + NZ.replace('(d)', 'r.a'),
    'ORA': 'r.a |= d; ' + NZ.replace('(d)', 'r.a'),
    'EOR': 'r.a ^= d; ' + NZ.replace('(d)', 'r.a'),
    'ADC': 'adc(r, d);',
    'SBC': 'sbc(r, d);',
    'CMP': 'cmp(r, r.a, d);',
    'CPX': 'cmp(r, r.x, d);',
    'CPY': 'cmp(r, r.y, d);',
    'BIT': 'r.sr.z = (r.a & d) == 0; r.sr.n = d & 0x80; r.sr.v = d & 0x40;',
    'NOP': '',
    'ANC': 'r.a &= d; ' + NZ.replace('(d)', 'r.a') + ' r.sr.c = r.sr.n;',
    'ALR': 'r.a &= d; r.sr.c = r.a & 1; r.a >>= 1; ' + NZ.replace('(d)', 'r.a'),
    'ARR': 'arr(r, d);',
    'SBX': '{ unsigned t = (r.a & r.x) - d; r.sr.c = (r.a & r.x) >= d; r.x = (uint8_t)t; ' + NZ.replace('(d)', 'r.x') + ' }',
    'LAS': 'r.a = r.x = r.sp = d & r.sp; ' + NZ.replace('(d)', 'r.a'),
}
# read-modify-write: d is the old value, the code leaves the new one in d
RMW_OPS = {
    'ASL': 'r.sr.c = d & 0x80; d <<= 1; ' + NZ,
    'LSR': 'r.sr.c = d & 1; d >>= 1; ' + NZ,
    'ROL': '{ uint8_t c = r.sr.c; r.sr.c = d & 0x80; d = (uint8_t)(d << 1 | c); } ' + NZ,
    'ROR': '{ uint8_t c = r.sr.c; r.sr.c = d & 1; d = (uint8_t)(d >> 1 | c << 7); } ' + NZ,
    'INC': 'd++; ' + NZ,
    'DEC': 'd--; ' + NZ,
    'SLO': 'r.sr.c = d & 0x80; d <<= 1; r.a |= d; ' + NZ.replace('(d)', 'r.a'),
    'SRE': 'r.sr.c = d & 1; d >>= 1; r.a ^= d; ' + NZ.replace('(d)', 'r.a'),
    'RLA': '{ uint8_t c = r.sr.c; r.sr.c = d & 0x80; d = (uint8_t)(d << 1 | c); } r.a &= d; ' + NZ.replace('(d)', 'r.a'),
    'RRA': '{ uint8_t c = r.sr.c; r.sr.c = d & 1; d = (uint8_t)(d >> 1 | c << 7); } adc(r, d);',
    'DCP': 'd--; cmp(r, r.a, d);',
    'ISC': 'd++; sbc(r, d);',
}
WRITE_VALUE = {'STA': 'r.a', 'STX': 'r.x', 'STY': 'r.y', 'SAX': '(uint8_t)(r.a & r.x)'}

IMPLIED = {  # operations of one dummy read of PC then the register work
    'TAX': 'r.x = r.a; ' + NZ.replace('(d)', 'r.x'), 'TAY': 'r.y = r.a; ' + NZ.replace('(d)', 'r.y'),
    'TXA': 'r.a = r.x; ' + NZ.replace('(d)', 'r.a'), 'TYA': 'r.a = r.y; ' + NZ.replace('(d)', 'r.a'),
    'TSX': 'r.x = r.sp; ' + NZ.replace('(d)', 'r.x'), 'TXS': 'r.sp = r.x;',
    'INX': 'r.x++; ' + NZ.replace('(d)', 'r.x'), 'INY': 'r.y++; ' + NZ.replace('(d)', 'r.y'),
    'DEX': 'r.x--; ' + NZ.replace('(d)', 'r.x'), 'DEY': 'r.y--; ' + NZ.replace('(d)', 'r.y'),
    'CLC': 'r.sr.c = 0;', 'SEC': 'r.sr.c = 1;', 'CLD': 'r.sr.d = 0;', 'SED': 'r.sr.d = 1;', 'CLV': 'r.sr.v = 0;',
    'CLI': 'r.sr.i = 0;', 'SEI': 'r.sr.i = 1;', 'NOP': '',
}
ACCUMULATOR = {
    'ASL': 'r.sr.c = r.a & 0x80; r.a <<= 1; ' + NZ.replace('(d)', 'r.a'),
    'LSR': 'r.sr.c = r.a & 1; r.a >>= 1; ' + NZ.replace('(d)', 'r.a'),
    'ROL': '{ uint8_t c = r.sr.c; r.sr.c = r.a & 0x80; r.a = (uint8_t)(r.a << 1 | c); } ' + NZ.replace('(d)', 'r.a'),
    'ROR': '{ uint8_t c = r.sr.c; r.sr.c = r.a & 1; r.a = (uint8_t)(r.a >> 1 | c << 7); } ' + NZ.replace('(d)', 'r.a'),
}
BRANCH = {'BPL': '!r.sr.n', 'BMI': 'r.sr.n', 'BVC': '!r.sr.v', 'BVS': 'r.sr.v', 'BCC': '!r.sr.c', 'BCS': 'r.sr.c', 'BNE': '!r.sr.z', 'BEQ': 'r.sr.z'}

# ---- the opcode map: opcode -> (operation, mode) --------------------------------------------------------------------------------
MODES = ('imm', 'zp', 'zpx', 'zpy', 'abs', 'abx', 'aby', 'inx', 'iny')
OPCODES: dict[int, tuple[str, str]] = {}


def put(op, name, mode):
    assert op not in OPCODES, hex(op)
    OPCODES[op] = (name, mode)


# group 01 (aaabbbcc, cc = 01): ORA AND EOR ADC STA LDA CMP SBC
G1 = ('ORA', 'AND', 'EOR', 'ADC', 'STA', 'LDA', 'CMP', 'SBC')
G1_MODES = ('inx', 'zp', 'imm', 'abs', 'iny', 'zpx', 'aby', 'abx')
for a, name in enumerate(G1):
    for b, mode in enumerate(G1_MODES):
        if name == 'STA' and mode == 'imm':
            continue
        put(a << 5 | b << 2 | 1, name, mode)
# group 10: ASL ROL LSR ROR STX LDX DEC INC
G2 = ('ASL', 'ROL', 'LSR', 'ROR', 'STX', 'LDX', 'DEC', 'INC')
for a, name in enumerate(G2):
    for b, mode in ((1, 'zp'), (3, 'abs'), (5, 'zpx'), (7, 'abx')):
        m = mode
        if name in ('STX', 'LDX') and mode == 'zpx':
            m = 'zpy'
        if name == 'LDX' and mode == 'abx':
            m = 'aby'
        if name == 'STX' and mode == 'abx':
            continue                                     # 9E: SHX, unstable
        put(a << 5 | b << 2 | 2, name, m)
    if name not in ('STX', 'LDX', 'DEC', 'INC'):
        put(a << 5 | 2 << 2 | 2, name, 'acc')
put(0xA2, 'LDX', 'imm')
# group 00: BIT JMP JMP(ind) STY LDY CPY CPX
put(0x24, 'BIT', 'zp'); put(0x2C, 'BIT', 'abs')
put(0x84, 'STY', 'zp'); put(0x94, 'STY', 'zpx'); put(0x8C, 'STY', 'abs')
put(0xA0, 'LDY', 'imm'); put(0xA4, 'LDY', 'zp'); put(0xB4, 'LDY', 'zpx'); put(0xAC, 'LDY', 'abs'); put(0xBC, 'LDY', 'abx')
put(0xC0, 'CPY', 'imm'); put(0xC4, 'CPY', 'zp'); put(0xCC, 'CPY', 'abs')
put(0xE0, 'CPX', 'imm'); put(0xE4, 'CPX', 'zp'); put(0xEC, 'CPX', 'abs')
for op, name in ((0x10, 'BPL'), (0x30, 'BMI'), (0x50, 'BVC'), (0x70, 'BVS'), (0x90, 'BCC'), (0xB0, 'BCS'), (0xD0, 'BNE'), (0xF0, 'BEQ')):
    put(op, name, 'rel')
for op, name in ((0x18, 'CLC'), (0x38, 'SEC'), (0x58, 'CLI'), (0x78, 'SEI'), (0xB8, 'CLV'), (0xD8, 'CLD'), (0xF8, 'SED'), (0xAA, 'TAX'), (0xA8, 'TAY'),
                 (0x8A, 'TXA'), (0x98, 'TYA'), (0xBA, 'TSX'), (0x9A, 'TXS'), (0xE8, 'INX'), (0xC8, 'INY'), (0xCA, 'DEX'), (0x88, 'DEY'), (0xEA, 'NOP')):
    put(op, name, 'imp')
for op, name in ((0x48, 'PHA'), (0x00, 'BRK'), (0x08, 'PHP'), (0x68, 'PLA'), (0x28, 'PLP'), (0x20, 'JSR'), (0x60, 'RTS'), (0x40, 'RTI'), (0x4C, 'JMPA'), (0x6C, 'JMPI')):
    put(op, name, 'special')
# undocumented, the stable ones
for base, name in ((0x00, 'SLO'), (0x20, 'RLA'), (0x40, 'SRE'), (0x60, 'RRA'), (0xC0, 'DCP'), (0xE0, 'ISC')):
    for lo, mode in ((0x03, 'inx'), (0x07, 'zp'), (0x0F, 'abs'), (0x13, 'iny'), (0x17, 'zpx'), (0x1B, 'aby'), (0x1F, 'abx')):
        put(base | lo, name, mode)
for op, mode in ((0xA7, 'zp'), (0xB7, 'zpy'), (0xAF, 'abs'), (0xBF, 'aby'), (0xA3, 'inx'), (0xB3, 'iny')):
    put(op, 'LAX', mode)
for op, mode in ((0x87, 'zp'), (0x97, 'zpy'), (0x8F, 'abs'), (0x83, 'inx')):
    put(op, 'SAX', mode)
put(0x0B, 'ANC', 'imm'); put(0x2B, 'ANC', 'imm'); put(0x4B, 'ALR', 'imm'); put(0x6B, 'ARR', 'imm'); put(0xCB, 'SBX', 'imm'); put(0xEB, 'SBC', 'imm')
put(0xBB, 'LAS', 'aby')
for op in (0x1A, 0x3A, 0x5A, 0x7A, 0xDA, 0xFA):
    put(op, 'NOP', 'imp')
for op in (0x80, 0x82, 0x89, 0xC2, 0xE2):
    put(op, 'NOP', 'imm')
for op in (0x04, 0x44, 0x64):
    put(op, 'NOP', 'zp')
for op in (0x14, 0x34, 0x54, 0x74, 0xD4, 0xF4):
    put(op, 'NOP', 'zpx')
put(0x0C, 'NOP', 'abs')
for op in (0x1C, 0x3C, 0x5C, 0x7C, 0xDC, 0xFC):
    put(op, 'NOP', 'abx')
# Not generated (kept on Peddle, counted): JAM (02 12 22 32 42 52 62 72 92 B2 D2 F2), ANE 8B, SHA 93 9F, TAS 9B, SHY 9C, SHX 9E, LXA AB.

# Where Peddle is not the hardware: the generator can write the hardware's cycles (checked against the published vectors and chips) or Peddle's own
# (checked against Peddle, which is what the machine has to stay equal to). Each difference is declared here, and in the report's hardware fidelity.
PEDDLE_DIFFERENCES = (
    'PLA (68): the third cycle has no dummy stack read, so it makes no access and does not wait for RDY (the hardware reads the stack there)',
)


NOT_GENERATED = sorted(set(range(256)) - set(OPCODES))


# ---- cycle sequences ------------------------------------------------------------------------------------------------------------
def address(mode: str, kind: str) -> list[str]:
    """Lines that end with `ea` (the effective address) set; kind is 'read', 'write' or 'rmw' (the dummy reads differ)."""
    if mode == 'zp':
        return ['uint16_t ea = b.read(r.pc++);']
    if mode in ('zpx', 'zpy'):
        reg = 'r.x' if mode == 'zpx' else 'r.y'
        return ['uint8_t z = b.read(r.pc++);', 'b.read(z);', f'uint16_t ea = (uint8_t)(z + {reg});']
    if mode == 'abs':
        return ['uint16_t ea = b.read(r.pc++);', 'ea |= (uint16_t)b.read(r.pc++) << 8;']
    if mode in ('abx', 'aby'):
        reg = 'r.x' if mode == 'abx' else 'r.y'
        out = ['uint8_t lo = b.read(r.pc++);', 'uint8_t hi = b.read(r.pc++);', f'uint8_t sum = (uint8_t)(lo + {reg}); bool cross = lo + {reg} > 0xFF;',
               'uint16_t ea = (uint16_t)(hi << 8 | sum);']
        if kind == 'read':
            out += ['if (cross) { b.read(ea); ea += 0x100; }']
        else:                                            # a write or a read-modify-write always spends the cycle of the fix
            out += ['b.read(ea); if (cross) ea += 0x100;']
        return out
    if mode == 'inx':
        return ['uint8_t z = b.read(r.pc++);', 'b.read(z);', 'z += r.x;', 'uint16_t ea = b.read(z);', 'ea |= (uint16_t)b.read((uint8_t)(z + 1)) << 8;']
    if mode == 'iny':
        out = ['uint8_t z = b.read(r.pc++);', 'uint8_t lo = b.read(z);', 'uint8_t hi = b.read((uint8_t)(z + 1));',
               'uint8_t sum = (uint8_t)(lo + r.y); bool cross = lo + r.y > 0xFF;', 'uint16_t ea = (uint16_t)(hi << 8 | sum);']
        if kind == 'read':
            out += ['if (cross) { b.read(ea); ea += 0x100; }']
        else:
            out += ['b.read(ea); if (cross) ea += 0x100;']
        return out
    raise ValueError(mode)


# Bus contract (see harness): b.read(a) / b.write(a, v) are ONE cycle each (read stalls on RDY: stalled cycles make no access; writes never stall);
# b.begin() / b.end() are the machine's before and after of a cycle; b.rdy() tells RDY is low; b.rd / b.wr are the bare accesses of the cycle;
# b.read_poll(a) polls at every attempt of a stalled read (what Peddle does with the lines before its RDY check);
# b.write_hijack(a, v) is a write cycle that also answers whether a positive edge of NMI is seen in it (and clears it), b.clear_nmi() drops the NMI just polled.
# b.poll() = POLL_INT, b.poll_again(), b.poll_irq(), b.poll_nmi(): where Peddle polls the interrupt lines, instruction by instruction.
def body(op: int, peddle: bool) -> list[str]:
    name, mode = OPCODES[op]
    L: list[str] = []
    if mode == 'special':
        return special(name, peddle)
    if mode == 'rel':
        cond = BRANCH[name]
        return ['int8_t off = (int8_t)b.read(r.pc++);', 'b.poll();', f'if ({cond}) {{', '    b.read(r.pc);', '    uint8_t hi = (uint8_t)(r.pc >> 8);',
                '    r.pc = (uint16_t)(r.pc + off);', '    if ((uint8_t)(r.pc >> 8) != hi) { b.read((uint16_t)((r.pc & 0xFF) | hi << 8)); b.poll_again(); }', '}']
    if mode == 'imp':
        if name == 'CLI':
            return ['for (;;) { b.begin(); b.poll(); r.sr.i = 0; if (!b.rdy()) { b.rd(r.pc); b.end(); break; } b.end(); }']
        if name == 'SEI':
            return ['b.begin(); b.poll_irq(); r.sr.i = 1;', 'if (b.rdy()) { b.end(); for (;;) { b.begin(); if (!b.rdy()) break; b.end(); } }',
                    'b.rd(r.pc); b.poll_nmi(); b.end();']
        return ['b.read(r.pc);', IMPLIED[name], 'b.poll();']
    if mode == 'acc':
        return ['b.read(r.pc);', ACCUMULATOR[name], 'b.poll();']
    if mode == 'imm':
        return ['uint8_t d = b.read(r.pc++);', READ_OPS[name], 'b.poll();']
    if name in WRITE_VALUE:
        return address(mode, 'write') + [f'b.write(ea, {WRITE_VALUE[name]});', 'b.poll();']
    if name in RMW_OPS:
        return address(mode, 'rmw') + ['uint8_t d = b.read(ea);', 'b.write(ea, d);', RMW_OPS[name], 'b.write(ea, d);', 'b.poll();']
    return address(mode, 'read') + ['uint8_t d = b.read(ea);', READ_OPS[name], 'b.poll();']


def special(name: str, peddle: bool) -> list[str]:
    if name == 'JMPA':
        return ['uint8_t lo = b.read(r.pc++);', 'uint8_t hi = b.read(r.pc);', 'r.pc = (uint16_t)(hi << 8 | lo);', 'b.poll();']
    if name == 'JMPI':
        return ['uint16_t p = b.read(r.pc++);', 'p |= (uint16_t)b.read(r.pc++) << 8;', 'uint8_t lo = b.read(p);',
                'uint8_t hi = b.read((uint16_t)((p & 0xFF00) | ((p + 1) & 0xFF)));', 'r.pc = (uint16_t)(hi << 8 | lo);', 'b.poll();']
    if name == 'JSR':
        return ['uint8_t lo = b.read(r.pc++);', 'b.read((uint16_t)(0x100 | r.sp));', 'b.write((uint16_t)(0x100 | r.sp--), (uint8_t)(r.pc >> 8));',
                'b.write((uint16_t)(0x100 | r.sp--), (uint8_t)r.pc);', 'uint8_t hi = b.read(r.pc);', 'r.pc = (uint16_t)(hi << 8 | lo);', 'b.poll();']
    if name == 'RTS':
        return ['b.read(r.pc);', 'b.read((uint16_t)(0x100 | r.sp++));', 'uint8_t lo = b.read((uint16_t)(0x100 | r.sp++));',
                'uint8_t hi = b.read((uint16_t)(0x100 | r.sp));', 'r.pc = (uint16_t)(hi << 8 | lo);', 'b.read(r.pc++);', 'b.poll();']
    if name == 'RTI':
        return ['b.read(r.pc);', 'b.read((uint16_t)(0x100 | r.sp++));', 'set_p(r, b.read((uint16_t)(0x100 | r.sp++)));',
                'uint8_t lo = b.read((uint16_t)(0x100 | r.sp++));', 'uint8_t hi = b.read((uint16_t)(0x100 | r.sp));', 'r.pc = (uint16_t)(hi << 8 | lo);', 'b.poll();']
    if name == 'BRK':
        # Peddle's BRK_2..BRK_6. A positive edge on NMI seen in the cycle that pushes the low byte of PC takes the NMI vector instead (b.write_hijack: the check
        # sits inside that cycle, where Peddle makes it); only the IRQ vector's last cycle clears the NMI Peddle has just polled.
        return ['b.read(r.pc++);', 'b.write((uint16_t)(0x100 | r.sp--), (uint8_t)(r.pc >> 8));',
                'bool nmi = b.write_hijack((uint16_t)(0x100 | r.sp--), (uint8_t)r.pc);',
                'b.write((uint16_t)(0x100 | r.sp--), (uint8_t)(get_p(r) | 0x30));',
                'uint16_t vec = nmi ? 0xFFFA : 0xFFFE;', 'uint8_t lo = b.read(vec); r.sr.i = 1;', 'uint8_t hi = b.read((uint16_t)(vec + 1));',
                'r.pc = (uint16_t)(hi << 8 | lo);', 'b.poll();', 'if (!nmi) b.clear_nmi();']
    if name == 'PHA':
        return ['b.read(r.pc);', 'b.write((uint16_t)(0x100 | r.sp--), r.a);', 'b.poll();']
    if name == 'PHP':
        return ['b.read(r.pc);', 'b.write((uint16_t)(0x100 | r.sp--), (uint8_t)(get_p(r) | 0x30));', 'b.poll();']
    if name == 'PLA':
        if peddle:                                       # Peddle's PLA has no dummy stack read in its third cycle: the cycle is there, with no access and no RDY wait
            return ['b.read(r.pc);', 'b.idle();', 'r.sp++;', 'r.a = b.read((uint16_t)(0x100 | r.sp));', NZ.replace('(d)', 'r.a'), 'b.poll();']
        return ['b.read(r.pc);', 'b.read((uint16_t)(0x100 | r.sp++));', 'r.a = b.read((uint16_t)(0x100 | r.sp));', NZ.replace('(d)', 'r.a'), 'b.poll();']
    if name == 'PLP':
        return ['b.read(r.pc);', 'b.read((uint16_t)(0x100 | r.sp++));', 'set_p(r, b.read_poll((uint16_t)(0x100 | r.sp)));']
    raise ValueError(name)


def generate(peddle: bool = True) -> str:
    """The text of exec_op. peddle=True is what the machine runs; peddle=False is the hardware's cycles, for the published vectors."""
    lines = ['// Retro-Recomp: generated by retrorecomp/c64_cpu_forms.py, do not edit', '']
    lines.append('template <class R, class B> inline bool exec_op(R &r, B &b, uint8_t op)\n{\n    switch (op) {')
    for op in sorted(OPCODES):
        name, mode = OPCODES[op]
        lines.append(f'    case 0x{op:02X}: {{ // {name} {mode}')
        lines += ['        ' + x for x in body(op, peddle)]
        lines.append('        return true; }')
    lines.append('    default: return false;\n    }\n}')
    return '\n'.join(lines) + '\n' + ENTRY


# An interrupt's entry, cycles 2 to 7 (the first, an idle fetch, is the caller's): Peddle's irq_2..irq_7 and nmi_2..nmi_7. A positive edge on NMI in the cycle that
# pushes the low byte of PC turns an IRQ into an NMI, as in a BRK. Neither polls the lines at its end.
ENTRY = r'''
template <class R, class B> inline void exec_entry(R &r, B &b, bool nmi)
{
    b.read(r.pc);
    b.write((uint16_t)(0x100 | r.sp--), (uint8_t)(r.pc >> 8));
    if (nmi) b.write((uint16_t)(0x100 | r.sp--), (uint8_t)r.pc);
    else nmi = b.write_hijack((uint16_t)(0x100 | r.sp--), (uint8_t)r.pc);
    b.write((uint16_t)(0x100 | r.sp--), get_p(r));
    uint16_t vec = nmi ? 0xFFFA : 0xFFFE;
    uint8_t lo = b.read(vec); r.sr.i = 1;
    uint8_t hi = b.read((uint16_t)(vec + 1));
    r.pc = (uint16_t)(hi << 8 | lo);
}
'''


# The helpers the generated code calls (get_p, set_p, adc, sbc, cmp, arr), written for any register block with Peddle's names.
HELPERS = r"""template <class R> static inline uint8_t get_p(const R &r) { return (uint8_t)(r.sr.n << 7 | r.sr.v << 6 | 0x20 | r.sr.d << 3 | r.sr.i << 2 | r.sr.z << 1 | r.sr.c); }
template <class R> static inline void set_p(R &r, uint8_t p) { r.sr.n = p & 0x80; r.sr.v = p & 0x40; r.sr.d = p & 8; r.sr.i = p & 4; r.sr.z = p & 2; r.sr.c = p & 1; }
template <class R> static inline void adc(R &r, uint8_t v)
{
    if (r.sr.d) {
        int lo = (r.a & 0x0F) + (v & 0x0F) + r.sr.c;
        if (lo > 9) lo += 6;
        int hi = (r.a >> 4) + (v >> 4) + (lo > 0x0F);
        r.sr.z = ((r.a + v + r.sr.c) & 0xFF) == 0;
        r.sr.n = hi & 8;
        r.sr.v = (~(r.a ^ v) & (r.a ^ (hi << 4)) & 0x80) != 0;
        if (hi > 9) hi += 6;
        r.sr.c = hi > 15;
        r.a = (uint8_t)(hi << 4 | (lo & 0x0F));
    } else {
        unsigned sum = r.a + v + r.sr.c;
        r.sr.v = (~(r.a ^ v) & (r.a ^ sum) & 0x80) != 0;
        r.sr.c = sum > 0xFF;
        r.a = (uint8_t)sum;
        r.sr.n = r.a & 0x80; r.sr.z = r.a == 0;
    }
}
template <class R> static inline void sbc(R &r, uint8_t v)
{
    unsigned sum = r.a + (uint8_t)~v + r.sr.c;
    bool borrowed = !r.sr.c;
    r.sr.v = ((r.a ^ v) & (r.a ^ sum) & 0x80) != 0;
    bool carry = sum > 0xFF;
    if (r.sr.d) {
        int lo = (r.a & 0x0F) - (v & 0x0F) - borrowed, hi = (r.a >> 4) - (v >> 4);
        if (lo & 0x10) { lo -= 6; hi--; }
        if (hi & 0x10) hi -= 6;
        r.a = (uint8_t)(hi << 4 | (lo & 0x0F));
        r.sr.n = sum & 0x80; r.sr.z = (sum & 0xFF) == 0; r.sr.c = carry;
    } else {
        r.a = (uint8_t)sum;
        r.sr.n = r.a & 0x80; r.sr.z = r.a == 0; r.sr.c = carry;
    }
}
template <class R> static inline void cmp(R &r, uint8_t reg, uint8_t v)
{
    unsigned t = reg - v;
    r.sr.c = reg >= v; r.sr.n = t & 0x80; r.sr.z = (t & 0xFF) == 0;
}
template <class R> static inline void arr(R &r, uint8_t v)
{
    uint8_t t = r.a & v;
    r.a = (uint8_t)(t >> 1 | r.sr.c << 7);
    r.sr.n = r.a & 0x80; r.sr.z = r.a == 0;
    if (!r.sr.d) {
        r.sr.c = r.a & 0x40; r.sr.v = ((r.a >> 6) ^ (r.a >> 5)) & 1;
    } else {
        r.sr.v = ((t ^ r.a) & 0x40) != 0;
        if ((t & 0x0F) + (t & 1) > 5) r.a = (uint8_t)((r.a & 0xF0) | ((r.a + 6) & 0x0F));
        if ((t & 0xF0) + (t & 0x10) > 0x50) { r.a = (uint8_t)(r.a + 0x60); r.sr.c = 1; } else r.sr.c = 0;
    }
}

"""


# What the staged core compiles (rr_native/RRNative.inc, included inside C64.cpp's namespace): the helpers, exec_op, and the machine's side: the bus the
# generated code runs on (the three parts of the inverted loop around every access, RDY, the port at $00/$01, Peddle's own interrupt lines) and the step
# that runs one instruction at an instruction boundary. A local class has the access of the member that holds it, which is how it reaches Peddle's lines.
MACHINE = r'''
// The memory as the CPU sees it now, for the table of shapes: no side effect, and what the banking maps at an address.
struct RRMem {
    Memory &m;
    uint8_t peek(uint16_t a) { return m.spypeek(a); }
    uint8_t source(uint16_t a) { return (uint8_t)(long)m.getPeekSource(a); }
};

void
C64::rrShapesAttach()
{
    if (!rrShapes) rrShapes = std::make_unique<rrshapes::Table>();
    mem.rrOpAt = rrShapes->opAt.data();
    mem.rrDirty = rrShapes->dirty.data();
    rrShapes->dirtyAll();
    drive8.rrShapesAttach();
}

bool
C64::rrShapesLoad(const u8 *data, size_t size)
{
    // Two tables, one after the other: the 6510's, then the drive's.
    size_t first = rrshapes::Table::sizeOf(data, size);
    rrShapesAttach();
    if (first && rrShapes->load(data, first) && drive8.rrShapes->load(data + first, size - first)) return true;
    rrShapes.reset();                       // a table that does not parse counts nothing: it is never guessed
    mem.rrOpAt = nullptr;
    mem.rrDirty = nullptr;
    drive8.rrShapesDrop();
    return false;
}

// The teaching run's two tables, each after the walk through what its code left in memory.
std::vector<u8>
C64::rrShapesSave()
{
    if (!rrShapes) return { };
    RRMem view{mem};
    rrShapes->sweep(view);
    std::vector<u8> tables = rrShapes->save(), drive = drive8.rrShapesSave();
    tables.insert(tables.end(), drive.begin(), drive.end());
    return tables;
}

bool
C64::rrNativeInstruction()
{
    // Peddle keeps the rest: any flag of the run loop, a breakpoint or a watchpoint.
    if (cpu.flags || flags) return false;

    struct Bus {

        C64 &m;
        CPU &c;
        bool held = false;      // a StateChangeException of the end of a cycle, kept back until the instruction is over

        void begin() { m.rrBefore(); }
        void end() { m.rrDrives(); try { m.rrRest(); } catch (StateChangeException &) { held = true; } }
        bool rdy() const { return c.rdyLine != 0; }
        void idle() { begin(); end(); }
        uint8_t rd(uint16_t a) { return a < 2 ? (a ? c.readPort() : c.readPortDir()) : c.read(a); }
        void wr(uint16_t a, uint8_t v) { if (a < 2) { if (a) c.writePort(v); else c.writePortDir(v); } else c.write(a, v); }
        uint8_t read(uint16_t a) { for (;;) { begin(); if (!rdy()) { uint8_t v = rd(a); end(); return v; } end(); } }
        uint8_t read_poll(uint16_t a) { for (;;) { begin(); poll(); if (!rdy()) { uint8_t v = rd(a); end(); return v; } end(); } }
        void write(uint16_t a, uint8_t v) { begin(); wr(a, v); end(); }
        void poll() { c.doIrq = (c.levelDetector.delayed() && !c.reg.sr.i); c.doNmi = c.edgeDetector.delayed(); }
        void poll_again() { c.doIrq |= (c.levelDetector.delayed() != 0 && !c.reg.sr.i); c.doNmi |= (c.edgeDetector.delayed() != 0); }
        void poll_irq() { c.doIrq = (c.levelDetector.delayed() && !c.reg.sr.i); }
        void poll_nmi() { c.doNmi = c.edgeDetector.delayed(); }
        bool write_hijack(uint16_t a, uint8_t v) { begin(); wr(a, v); bool edge = c.edgeDetector.current(); if (edge) c.edgeDetector.clear(); end(); return edge; }
        void clear_nmi() { c.doNmi = false; }

    } b{*this, cpu};

    // The opcode fetch, waiting while RDY is low. The loop looks at the frame at every cycle of the wait (a fetch that waits is a place where a frame ends:
    // the position of the frame's end must be Peddle's, or the registers a frame reports differ). With an interrupt pending the fetch is an idle one.
    const bool entry = cpu.doNmi || cpu.doIrq, nmi = cpu.doNmi;
    uint8_t op;
    for (;;) {
        b.begin();
        if (!b.rdy()) {
            op = b.rd(cpu.reg.pc);
            if (nmi) { cpu.edgeDetector.clear(); cpu.doNmi = false; }
            if (entry) cpu.doIrq = false;
            b.end();
            break;
        }
        b.end();
        if (b.held) throw StateChangeException((long)ExecState::PAUSED);
        if (frame >= rrFrameTarget) return true;
    }
    if (entry) {
        rrnative::exec_entry(cpu.reg, b, nmi);
        cpu.reg.pc0 = cpu.reg.pc;
        cpu.next = fetch;
        rrNativeEntries++;
        if (b.held) throw StateChangeException((long)ExecState::PAUSED);
        return true;
    }
    // What the table of shapes says of this address and opcode, before the instruction can change the memory. The KERNAL and BASIC are counted apart.
    uint16_t pc0 = cpu.reg.pc;
    int shape = rrshapes::UNKNOWN;
    MemType where = mem.getPeekSource(pc0);
    bool rom = where == MemType::KERNAL || where == MemType::BASIC || where == MemType::CHAR;
    if (rrShapes) { RRMem view{mem}; shape = rrShapes->classify(pc0, op, view); }

    cpu.reg.ir = op;
    cpu.reg.pc++;

    if (rrnative::exec_op(cpu.reg, b, op)) {

        rrNativeInstructions++;
        if (shape == rrshapes::UNKNOWN) { if (rom) rrRomInterpreted++; else rrFastGame++; }
        else if (rom) rrRomNative++;
        else if (shape == rrshapes::OBSERVED) rrNativeObserved++;
        else if (shape == rrshapes::SWEPT) rrNativeSwept++;
        else rrNativeReused++;
        cpu.reg.pc0 = cpu.reg.pc;
        cpu.next = fetch;

    } else {

        // An opcode the generator does not write (the JAMs, the unstable ones): Peddle takes it from the second cycle, the same steps as the loop.
        cpu.next = Peddle::actionFunc[op];
        rrPeddleOps[op]++;
        rrInstructions++;           // here: a JAM raises a flag that leaves this loop before its end
        do {
            rrBefore();
            cpu.execute<CPURevision::MOS_6510>();
            rrDrives();
            rrRest();
        } while (!cpu.inFetchPhase());
    }

    if (b.held) throw StateChangeException((long)ExecState::PAUSED);
    return true;
}
'''


def source(peddle: bool = True) -> str:
    """rr_native/RRNative.inc as the staged core gets it."""
    return ('// Retro-Recomp: stage 1d, the native 6510. Generated by retrorecomp/c64_cpu_forms.py; included inside the namespace of C64.cpp. Do not edit.\n\n'
            'namespace rrnative {\n\n' + HELPERS + '\n' + generate(peddle) + '\n}\n' + MACHINE)
