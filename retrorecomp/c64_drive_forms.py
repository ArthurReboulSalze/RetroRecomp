"""The 1541's own 6502 as generated C++ (the drive of the Commodore 64): the second CPU of the machine, on the same tables as the 6510 (c64_cpu_forms.py).

The drive has its own clock (1 MHz against the C64's 0.985 or 1.023), so its instructions never end where the C64's do, and each side may look at the serial
bus in the middle of the other's instruction. The code of an instruction is therefore straight-line C++, one bus access per cycle, that can STOP before any
cycle and go on from there later: `run(m, r, next)` runs the drive until `m.open()` says that its time is over. What a stopped instruction needs is kept where
Peddle keeps it (`next`, adl, adh, idl, d, ovl), so that the drive's state is Peddle's at every cycle: a state saved on one side loads on the other, and the
bench of tools/c64_cpu_selftest.py compares the whole of it after every single cycle, not only at the end of the instructions.

What `m`, the machine's side, gives (the drive in the staged core, the bench in tools/c64_cpu):
    m.open()                   the start of a cycle; false when the time given to the drive is over (nothing has happened then)
    m.close()                  the end of a cycle: the two VIAs, the byte-ready line
    m.rd(a), m.wr(a, v)        the one access of the cycle
    m.poll(), m.poll_again(), m.poll_irq(), m.poll_nmi()   where Peddle polls the interrupt lines
    m.nmi(), m.irq()           what was polled; m.taken_nmi(), m.taken_irq() when the entry starts; m.hijack() a positive edge of NMI, cleared; m.drop_nmi()
    m.p()                      the flags as they are pushed
    m.count(op, pc), m.entry() the counters: an instruction (whose opcode is generated or not: GENERATED), an interrupt's entry
    m.peddle()                 one cycle of Peddle, for the opcodes nobody generates (the JAMs and the unstable ones), counted as interpreted
RDY does not exist here: nothing in the drive pulls it.
"""
from __future__ import annotations

from .c64_cpu_forms import ACCUMULATOR, BRANCH, HELPERS, IMPLIED, NOT_GENERATED, NZ, OPCODES, READ_OPS, WRITE_VALUE

NZA = NZ.replace('(d)', 'r.a')
SUFFIX = {'zp': '_zpg', 'zpx': '_zpg_x', 'zpy': '_zpg_y', 'abs': '_abs', 'abx': '_abs_x', 'aby': '_abs_y', 'inx': '_ind_x', 'iny': '_ind_y',
          'imm': '_imm', 'acc': '_acc', 'rel': '_rel', 'imp': '', 'special': ''}
RENAMED = {'SBX': 'AXS', 'JMPA': 'JMP_abs', 'JMPI': 'JMP_abs_ind'}      # our name -> the name of Peddle's steps

# A read-modify-write spends two cycles writing: the old value (then the change), the new one (then the flags or the accumulator).
CHANGE = {
    'ASL': 'r.sr.c = d & 0x80; d <<= 1;', 'LSR': 'r.sr.c = d & 1; d >>= 1;',
    'ROL': '{ uint8_t c = r.sr.c; r.sr.c = d & 0x80; d = (uint8_t)(d << 1 | c); }', 'ROR': '{ uint8_t c = r.sr.c; r.sr.c = d & 1; d = (uint8_t)(d >> 1 | c << 7); }',
    'INC': 'd++;', 'DEC': 'd--;',
}
RMW = {name: (name, NZ) for name in CHANGE} | {
    'SLO': ('ASL', 'r.a |= d; ' + NZA), 'SRE': ('LSR', 'r.a ^= d; ' + NZA), 'RLA': ('ROL', 'r.a &= d; ' + NZA), 'RRA': ('ROR', 'adc(r, d);'),
    'DCP': ('DEC', 'cmp(r, r.a, d);'), 'ISC': ('INC', 'sbc(r, d);'),
}

EA = '(uint16_t)(r.adh << 8 | r.adl)'
STACK = '(uint16_t)(0x100 | r.sp)'
PUSH = '(uint16_t)(0x100 | r.sp--)'
PCL, PCH = 'r.pc = (uint16_t)((r.pc & 0xFF00) | r.d);', 'r.pc = (uint16_t)((r.pc & 0xFF) | r.d << 8);'
DONE = 'done'                                            # a cycle that ends with it ends the instruction


def label(name: str, step: int) -> str:
    return name if step == 1 else f'{name}_{step}'


def address(mode: str) -> tuple[list[str], str, bool]:
    """The cycles that make the address, the address, and whether an index may still have crossed a page (then one more cycle mends the high byte)."""
    index = 'r.ovl = r.adl + {0} > 0xFF; r.adl += {0};'
    if mode == 'zp':
        return ['r.adl = m.rd(r.pc++);'], 'r.adl', False
    if mode in ('zpx', 'zpy'):
        return ['r.adl = m.rd(r.pc++);', 'r.d = m.rd(r.adl); ' + index.format('r.x' if mode == 'zpx' else 'r.y')], 'r.adl', False
    if mode == 'abs':
        return ['r.adl = m.rd(r.pc++);', 'r.adh = m.rd(r.pc++);'], EA, False
    if mode in ('abx', 'aby'):
        return ['r.adl = m.rd(r.pc++);', 'r.adh = m.rd(r.pc++); ' + index.format('r.x' if mode == 'abx' else 'r.y')], EA, True
    if mode == 'inx':
        return ['r.idl = m.rd(r.pc++);', 'm.rd(r.idl); r.idl += r.x;', 'r.adl = m.rd(r.idl++);', 'r.adh = m.rd(r.idl++);'], EA, False
    if mode == 'iny':
        return ['r.idl = m.rd(r.pc++);', 'r.adl = m.rd(r.idl++);', 'r.adh = m.rd(r.idl++); ' + index.format('r.y')], EA, True
    raise ValueError(mode)


def cycles(name: str, mode: str) -> list[list[str]]:
    """The cycles after the opcode's, each a list of lines; a line `done` ends the instruction (inside braces when only one of two ways ends it)."""
    if mode == 'special':
        return SPECIAL[name]
    if mode == 'rel':
        return [[f'r.d = m.rd(r.pc++); m.poll();', f'if (!({BRANCH[name]})) {{ {DONE} }}'],
                ['m.rd(r.pc);', 'uint8_t hi = (uint8_t)(r.pc >> 8); r.pc = (uint16_t)(r.pc + (int8_t)r.d);',
                 'if (hi != (uint8_t)(r.pc >> 8)) { m.close(); if (r.d & 0x80) goto at_branch_3_underflow; else goto at_branch_3_overflow; }', DONE]]
    if name == 'CLI':
        return [['m.poll(); r.sr.i = 0; m.rd(r.pc);', DONE]]
    if name == 'SEI':
        return [['m.poll_irq(); r.sr.i = 1; m.rd(r.pc); m.poll_nmi();', DONE]]
    if mode in ('imp', 'acc'):
        return [['m.rd(r.pc);', (IMPLIED if mode == 'imp' else ACCUMULATOR)[name], 'm.poll();', DONE]]
    if name == 'NOP':                                    # its reads are idle ones: Peddle does not latch what they give
        work = ['m.poll();', DONE]
        get = 'm.rd({});'
    else:
        work = ['uint8_t d = r.d;', READ_OPS.get(name, ''), *(['r.d = r.a;'] if name == 'LAS' else []), 'm.poll();', DONE]
        get = 'r.d = m.rd({});'
    if mode == 'imm':
        return [[get.format('r.pc++'), *work]]
    out, ea, crossing = address(mode)
    out = [[line] for line in out]
    if name in WRITE_VALUE or name in RMW:
        if crossing:
            out.append([f'r.d = m.rd({ea}); if (r.ovl) r.adh++;'])
        if name in WRITE_VALUE:
            return out + [[f'r.d = {WRITE_VALUE[name]}; m.wr({ea}, r.d); m.poll();', DONE]]
        change, last = RMW[name]
        return out + [[f'r.d = m.rd({ea});'], [f'm.wr({ea}, r.d); uint8_t d = r.d; {CHANGE[change]} r.d = d;'],
                      [f'm.wr({ea}, r.d); uint8_t d = r.d; {last} m.poll();', DONE]]
    if crossing:
        out.append([get.format(ea), 'if (r.ovl) r.adh++; else { ' + ' '.join(work) + ' }'])
    return out + [[get.format(ea), *work]]


def entry(vector: int, push: str, end: list[str]) -> list[list[str]]:
    """The last three cycles of an interrupt's sequence: the flags, then the vector."""
    return [[f'm.wr({PUSH}, {push});'], [f'r.d = m.rd(0x{vector:04X}); {PCL} r.sr.i = 1;'], [f'r.d = m.rd(0x{vector + 1:04X}); {PCH}', *end, DONE]]


PUSH_PC = [[f'm.wr({PUSH}, (uint8_t)(r.pc >> 8));'], [f'm.wr({PUSH}, (uint8_t)r.pc);']]
SPECIAL = {
    'JMPA': [['r.adl = m.rd(r.pc++);'], [f'r.adh = m.rd(r.pc++); r.pc = {EA}; m.poll();', DONE]],
    'JMPI': [['r.adl = m.rd(r.pc++);'], ['r.adh = m.rd(r.pc++);'], [f'r.d = m.rd({EA}); {PCL} r.adl++;'], [f'r.d = m.rd({EA}); {PCH} m.poll();', DONE]],
    'JSR': [['r.adl = m.rd(r.pc++);'], [f'm.rd({STACK});'], *PUSH_PC, [f'r.adh = m.rd(r.pc++); r.pc = {EA}; m.poll();', DONE]],
    'RTS': [['m.rd(r.pc++);'], [f'm.rd({STACK}); r.sp++;'], [f'r.pc = (uint16_t)((r.pc & 0xFF00) | m.rd({STACK})); r.sp++;'],
            [f'r.pc = (uint16_t)((r.pc & 0xFF) | m.rd({STACK}) << 8);'], ['m.rd(r.pc++); m.poll();', DONE]],
    'RTI': [['m.rd(r.pc++);'], [f'm.rd({STACK}); r.sp++;'], [f'set_p(r, m.rd({STACK})); r.sp++;'],
            [f'r.pc = (uint16_t)((r.pc & 0xFF00) | m.rd({STACK})); r.sp++;'], [f'r.pc = (uint16_t)((r.pc & 0xFF) | m.rd({STACK}) << 8); m.poll();', DONE]],
    'PHA': [['m.rd(r.pc);'], [f'm.wr({PUSH}, r.a); m.poll();', DONE]],
    'PHP': [['m.rd(r.pc);'], [f'm.wr({PUSH}, m.p()); m.poll();', DONE]],
    'PLA': [['m.rd(r.pc);'], ['r.sp++;'], [f'r.a = m.rd({STACK}); {NZA} m.poll();', DONE]],      # the second cycle makes no access: Peddle's difference (PEDDLE_DIFFERENCES)
    'PLP': [['m.rd(r.pc);'], [f'm.rd({STACK}); r.sp++;'], [f'm.poll(); set_p(r, m.rd({STACK}));', DONE]],
    'BRK': [['m.rd(r.pc++);'], ['r.sr.b = 1;', *PUSH_PC[0]], [*PUSH_PC[1], 'if (m.hijack()) { m.close(); goto at_BRK_nmi_4; }'],
            *entry(0xFFFE, 'm.p()', ['m.poll(); m.drop_nmi();'])],
}
# The sequences that no opcode starts, by the name and the number of their first step.
SEQUENCES = (
    ('irq', 2, [['m.rd(r.pc);'], PUSH_PC[0], [*PUSH_PC[1], 'if (m.hijack()) { m.close(); goto at_nmi_5; }'], *entry(0xFFFE, '(uint8_t)(m.p() & 0xEF)', [])]),
    ('nmi', 2, [['m.rd(r.pc);'], *PUSH_PC, *entry(0xFFFA, '(uint8_t)(m.p() & 0xEF)', [])]),
    ('BRK_nmi', 4, entry(0xFFFA, 'm.p()', ['m.poll();'])),
    ('branch_3_underflow', 1, [['m.rd((uint16_t)(r.pc + 0x100)); m.poll_again();', DONE]]),
    ('branch_3_overflow', 1, [['m.rd((uint16_t)(r.pc - 0x100)); m.poll_again();', DONE]]),
)
JUMPED_TO = ('BRK_nmi_4', 'nmi_5', 'branch_3_underflow', 'branch_3_overflow')


def forms() -> list[tuple[str, int, list[list[str]]]]:
    """Every straight line of code once: opcodes that do the same thing the same way (the many NOPs, the two SBC #) share theirs, as they share Peddle's steps."""
    out = {}
    for op in sorted(OPCODES):
        name, mode = OPCODES[op]
        out.setdefault(RENAMED.get(name, name) + SUFFIX[mode], (1, cycles(name, mode)))
    return [(name, *rest) for name, rest in out.items()] + [(name, first, steps) for name, first, steps in SEQUENCES]


def generate() -> str:
    lines = ['// Retro-Recomp: generated by retrorecomp/c64_drive_forms.py, do not edit', '',
             'static constexpr bool GENERATED[256] = {']
    lines += ['    ' + ' '.join(f'{int(op not in NOT_GENERATED)},' for op in range(row, row + 32)) for row in range(0, 256, 32)]
    lines += ['};', '', 'template <class M, class R> void run(M &m, R &r, MicroInstruction &next)', '{', '    MicroInstruction at = next;', '    for (;;) switch (at) {', '',
              '    case fetch: at_fetch: {',
              '        if (!m.open()) { next = fetch; return; }',
              '        if (m.nmi()) { m.rd(r.pc); m.taken_nmi(); m.entry(); m.close(); at = nmi_2; continue; }',
              '        if (m.irq()) { m.rd(r.pc); m.taken_irq(); m.entry(); m.close(); at = irq_2; continue; }',
              '        r.ir = m.rd(r.pc++); m.count(r.ir, (uint16_t)(r.pc - 1)); m.close();',
              '        at = Peddle::actionFunc[r.ir]; continue; }']
    for name, first, steps in forms():
        lines.append('')
        for number, body in enumerate(steps, first):
            here = label(name, number)
            jump = f' at_{here}:' if here in JUMPED_TO else ''
            lines.append(f'    case {here}:{jump} {{ if (!m.open()) {{ next = {here}; return; }}')
            ended = body[-1] == DONE
            text = ' '.join(line for line in (body[:-1] if ended else body) if line)
            text = text.replace(f'{DONE} }}', 'm.close(); goto at_done; }')
            lines.append(f'        {text} m.close();' + (' goto at_done; }' if ended else ' } [[fallthrough]];'))
    lines += ['', '    // What nobody generates: Peddle, cycle by cycle, to the end of the instruction.',
              '    default:', '        next = at;', '        do {', '            if (!m.open()) return;', '            m.peddle(); m.close();',
              '        } while (next != fetch);', '        at = fetch; continue;', '',
              '    at_done: r.pc0 = r.pc; goto at_fetch;', '    }', '}']
    return '\n'.join(lines) + '\n'


# The machine's side (rr_native/RRDrive.inc, included at the end of Drive.cpp, inside its namespace). A local class has the access of the member that holds it.
MACHINE = r'''
// The memory as the drive's 6502 sees it, for its table of shapes (RRShapes.h): no side effect. Its 2 KiB of RAM show at several addresses: one place each.
struct RRDriveMem {
    DriveMemory &m;
    u16 place(u16 a) const { return m.usage[a >> 10] == DrvMemType::RAM ? a & 0x07FF : a; }
    u8 peek(u16 a) const { return m.spypeek(a); }
    u8 source(u16 a) const { return u8(m.usage[a >> 10]); }
};

void
Drive::rrShapesAttach()
{
    if (!rrShapes) rrShapes = std::make_unique<rrshapes::Table>();
    mem.rrOpAt = rrShapes->opAt.data();
    mem.rrDirty = rrShapes->dirty.data();
    rrShapes->dirtyAll();
}

void
Drive::rrShapesDrop()
{
    mem.rrOpAt = mem.rrDirty = nullptr;
    rrShapes.reset();
}

void
Drive::rrRecord(u16 pc, u8 op)
{
    if (RRDriveMem view{mem}; rrShapes) rrShapes->record(view.place(pc), op, view);
}

std::vector<u8>
Drive::rrShapesSave()
{
    if (!rrShapes) return { };
    RRDriveMem view{mem};
    rrShapes->sweep(view);
    return rrShapes->save();
}

void
Drive::rrBusChanged()
{
    // The bus sees a line that the drive changes at the start of the next cycle of the C64, before both CPUs: the drive's run stops there. An update asks for
    // another one while it runs (it reads CIA 2's port): the core's own cancels that at its end, so nothing is due after it here either.
    if (rrUpdate || rrAtEdge) return;
    rrUpdate = true;
    rrEdge = rrStart + ((nextClock - rrStart) / rrSlice + 1) * rrSlice;
    if (rrEdge < rrLimit) rrLimit = rrEdge;
}

bool
Drive::rrRun(u64 slices, u64 slice)
{
    struct Side {

        Drive &d;
        CPU &c;

        bool open()
        {
            if (d.nextClock >= d.rrLimit) {
                while (d.nextCarry < d.rrLimit) carry();
                return false;
            }
            while (d.nextCarry < d.nextClock) carry();
            ++c.clock;
            return true;
        }
        void carry() { if (d.spinning) d.executeUF4(); d.nextCarry += d.delayBetweenTwoCarryPulses[d.zone]; }
        void close()
        {
            if (c.clock >= d.via1.wakeUpCycle) d.via1.execute(); else d.via1.idleCounter++;
            if (c.clock >= d.via2.wakeUpCycle) d.via2.execute(); else d.via2.idleCounter++;
            d.updateByteReady();
            d.nextClock += 10000;
        }
        u8 rd(u16 a)
        {
            switch (d.mem.usage[a >> 10]) {
                case DrvMemType::ROM: return d.mem.rom[a & 0x7FFF];
                case DrvMemType::RAM: return d.mem.ram[a & 0x07FF];
                default: return d.mem.peek(a);
            }
        }
        void wr(u16 a, u8 v) { d.mem.poke(a, v); }
        void poll() { c.doIrq = (c.levelDetector.delayed() && !c.reg.sr.i); c.doNmi = c.edgeDetector.delayed(); }
        void poll_again() { c.doIrq |= (c.levelDetector.delayed() != 0 && !c.reg.sr.i); c.doNmi |= (c.edgeDetector.delayed() != 0); }
        void poll_irq() { c.doIrq = (c.levelDetector.delayed() && !c.reg.sr.i); }
        void poll_nmi() { c.doNmi = c.edgeDetector.delayed(); }
        bool nmi() const { return c.doNmi; }
        bool irq() const { return c.doIrq; }
        void taken_nmi() { c.edgeDetector.clear(); c.doNmi = false; c.doIrq = false; }
        void taken_irq() { c.doIrq = false; }
        bool hijack() { bool edge = c.edgeDetector.current(); if (edge) c.edgeDetector.clear(); return edge; }
        void drop_nmi() { c.doNmi = false; }
        u8 p() const { return c.getP(); }
        void count(u8 op, u16 pc)
        {
            if (!rrdrive::GENERATED[op]) { d.rrInstructions++; return; }
            if (d.rrTeach) d.rrRecord(pc, op);
            bool rom = d.mem.usage[pc >> 10] == DrvMemType::ROM;
            RRDriveMem view{d.mem};
            int shape = d.rrShapes ? d.rrShapes->classify(view.place(pc), op, view) : rrshapes::UNKNOWN;
            if (shape == rrshapes::UNKNOWN) { if (rom) d.rrRomUnlisted++; else d.rrRamUnlisted++; }
            else if (rom) d.rrRomNative++;
            else if (shape == rrshapes::OBSERVED) d.rrNativeObserved++;
            else if (shape == rrshapes::SWEPT) d.rrNativeSwept++;
            else d.rrNativeReused++;
        }
        void entry() { d.rrNativeEntries++; }
        void peddle() { c.execute<CPURevision::MOS_6502>(); }

    } side{*this, cpu};

    rrStart = i64(elapsedTime);
    rrSlice = i64(slice);
    const i64 end = rrStart + i64(slices * slice);
    rrUpdate = false;
    rrRunning = true;
    for (;;) {
        rrLimit = rrUpdate ? std::min(rrEdge, end) : end;
        rrdrive::run(side, cpu.reg, cpu.next);
        if (!rrUpdate || rrEdge >= end) break;
        // A line of the bus changed on the way: what the C64's event would have done at that cycle. Nothing of the C64 looked at the bus since.
        rrUpdate = false;
        rrAtEdge = true;
        serialPort.update();
        rrAtEdge = false;
    }
    rrRunning = false;
    elapsedTime = u64(end);
    return rrUpdate;
}
'''


def source() -> str:
    """rr_native/RRDrive.inc as the staged core gets it."""
    return ('// Retro-Recomp: the native 6502 of the disk drive. Generated by retrorecomp/c64_drive_forms.py; included inside the namespace of Drive.cpp. Do not edit.\n\n'
            'namespace rrdrive {\n\n' + HELPERS + '\n' + generate() + '\n}\n' + MACHINE)
