"""The table of shapes of the Commodore 64 (stage 1d): what « native » counts, and the file that carries it.

The generated 6510 code (c64_cpu_forms.py) can run any instruction, so that it runs one proves nothing about native code. What the report counts as native is
smaller and stated in REPORT section 4 of the study: an instruction is native when the conversion saw **that address with that opcode** (`native_observed`, on
the route that taught it) or reached it from what it saw (`native_swept`, a static walk of the code left in memory at the end of the teaching run). The guard
is the opcode fetched live through the current banking; the operands are always read live.

A 64 KiB program memory is rewritten by every load, so an address and an opcode alone would claim code the conversion never saw (a level loaded where another
ran, which agrees in one byte out of four). Each 256-byte page therefore keeps up to eight *generations*: the opcodes seen together while the page held one
program. The instruction counts as native only when memory still holds one of the generations the opcode belongs to (the same program: up to one place in
eight may differ, since code patches its own opcodes); otherwise it counts as
`native_reused` and stays out of the native share. A write to an address of the table marks its page to be checked again at the next instruction that needs it.

The KERNAL and BASIC are counted apart (`rom_native`, `rom_interpreted`): they run fifty times a second whatever the game is, and would flatter the figure.
The headline is the game's own code.

The 1541's own 6502 (c64_drive_forms.py) has a table of its own, taught by the same run and read by the same rules: its headline is the code a
game sends to the drive's 2 KiB of RAM, its DOS ROM is counted apart as the KERNAL is, and what the table does not hold (`*_unlisted`) or holds for another
program (`reused`) is never in the native count. In the common report that code is fallback, for both processors, though the interpreter ran none of it.

The file the conversion writes from its teaching run and the exported game embeds (`shapes.bin`: the 6510's table, then the drive's, each 8 bytes `RRC64SH2`,
u32 records, u32 dropped, then 5 bytes a record: page, generation, offset, opcode, swept) is read by the machine (RRShapes.h, staged next to the core by retrorecomp/c64_core.py) and by this module for
the report. A table that does not parse is refused and the game counts nothing as native: it is never guessed.
"""
from __future__ import annotations

import struct

from . import c64_cpu_forms as forms

MAGIC = b'RRC64SH2'
RECORD = struct.Struct('<BBBBB')
HEADER = struct.Struct('<8sII')
MAX_GENERATIONS = 8
MAX_OPCODES_PER_ADDRESS = 8
MAX_ENTRIES = 600_000

# What each opcode does to the flow of a walk: 0 falls through, 1 conditional branch, 2 jump, 3 call, 4 ends the walk (return, indirect jump).
FLOW_KIND = {'rel': 1}
LENGTH_OF_MODE = {'imm': 2, 'zp': 2, 'zpx': 2, 'zpy': 2, 'inx': 2, 'iny': 2, 'rel': 2, 'abs': 3, 'abx': 3, 'aby': 3, 'imp': 1, 'acc': 1}
SPECIAL = {'BRK': (2, 4), 'PHA': (1, 0), 'PHP': (1, 0), 'PLA': (1, 0), 'PLP': (1, 0), 'JSR': (3, 3), 'RTS': (1, 4), 'RTI': (1, 4), 'JMPA': (3, 2), 'JMPI': (3, 4)}


# What the figure does not say (REPORT section 4), written in the report's `means` field so that nobody quotes it for more than it is.
MEANS = [
    'The code is generated once for each opcode, not for each address of a game. An instruction counts as native when the route that taught the table ran that '
    'opcode at that address (native_observed), or when a walk through the code left in memory at the end of that route reaches it (native_swept). The opcode is '
    'read live through the current banking, and the operands are always read live.',
    'The generated code runs every instruction of the 6510 except 19 opcodes (the JAMs and the unstable ones), which stay on Peddle, and its interrupt entries (interrupt_entries); '
    'that it ran an instruction proves nothing about the game, so what it ran without the table knowing is counted apart (fast_interpreted_opcodes, native_reused) and is part of the fallback the report gives '
    '(main_interpreted_opcodes), with what Peddle ran.',
    'Each 256-byte page keeps up to eight generations of the opcodes seen together; code that a later load puts where another program ran is native_reused and '
    'is never in the native share.',
    'The KERNAL and BASIC run at fifty hertz whatever the game is; they are counted apart (rom_native, rom_interpreted) and the headline is the game\'s own code.',
    "The disk drive's own 6502 is counted apart, by the same rule on a table of its own. Its figures (sub_native_entries, sub_interpreted_opcodes, drive_native_percent) are "
    'those of the code the game sends to the drive; a game that sends none has no share there. The fallback holds what the table does not know (drive_unlisted) or knew as '
    'another program (drive_native_reused) and what ran on Peddle (drive_interpreted_opcodes). The DOS ROM is apart (drive_rom_native, drive_rom_unlisted), and so are '
    'the interrupt entries, generated too (drive_interrupt_entries).',
    'The main route teaches the table, so its figure is near 100 % by construction; the figure to quote is a route that taught nothing.',
]


def length_and_flow(op: int) -> tuple[int, int]:
    """(bytes, flow) of an opcode the generator writes; (0, 0) for one it leaves to Peddle."""
    entry = forms.OPCODES.get(op)
    if entry is None:
        return 0, 0
    name, mode = entry
    if mode == 'special':
        return SPECIAL[name]
    return LENGTH_OF_MODE[mode], FLOW_KIND.get(mode, 0)


def _table(values) -> str:
    rows = [', '.join(str(v) for v in values[i:i + 32]) for i in range(0, 256, 32)]
    return '{\n    ' + ',\n    '.join(rows) + '}'


def tables_text() -> str:
    pairs = [length_and_flow(op) for op in range(256)]
    return (f'static const uint8_t GENERATED[256] = {_table([int(op in forms.OPCODES) for op in range(256)])};\n'
            f'static const uint8_t LENGTH[256] = {_table([p[0] for p in pairs])};\n'
            f'static const uint8_t FLOW[256] = {_table([p[1] for p in pairs])};\n')


HEADER_TEXT = r'''// Retro-Recomp (MIT): the table of shapes of the Commodore 64's native 6510. Written by retrorecomp/c64_shapes.py; see that file for what it counts and why.
#pragma once
#include <algorithm>
#include <cstdint>
#include <cstring>
#include <vector>

namespace rrshapes {

@TABLES@
enum Class { UNKNOWN = 0, OBSERVED = 1, SWEPT = 2, REUSED = 3 };

// `M` is the machine's memory as the CPU sees it now: M::peek(addr) (no side effect) and M::source(addr) (what the banking maps there: RAM, a ROM, I/O).
class Table {
public:
    static const unsigned MAXGEN = @MAXGEN@, MAXOPS = @MAXOPS@, MAXENTRIES = @MAXENTRIES@;
    struct Entry { uint8_t off, op, swept; };
    struct Slot { uint8_t op, gens, swept; };

    std::vector<uint8_t> opAt;                 // 1 where the table has an entry: the machine's pokes mark the page
    std::vector<uint8_t> dirty;                // by page: written since it was last checked
    uint64_t dropped = 0, entries = 0, swept = 0;

    Table() : opAt(65536), dirty(256, 1), nops(65536), slots(65536 * MAXOPS), valid(256), mask(256), src(256), ngen(256), gens(256) {}

    void dirtyAll() { std::fill(dirty.begin(), dirty.end(), (uint8_t)1); }

    // The table's answer for the instruction about to run at pc with this opcode.
    template <class M> int classify(uint16_t pc, uint8_t op, M &mem) {
        unsigned n = nops[pc];
        if (!n) return UNKNOWN;
        const Slot *s = slots.data() + (size_t)pc * MAXOPS;
        for (unsigned i = 0; i < n; i++) {
            if (s[i].op != op) continue;
            unsigned page = pc >> 8;
            check(page, mem.source(pc), mem);
            uint8_t m = mask[page];
            if (!(s[i].gens & m)) return REUSED;
            return (s[i].gens & m & ~s[i].swept) ? OBSERVED : SWEPT;
        }
        return UNKNOWN;
    }

    // The teaching run: every instruction the machine is about to run goes through here.
    template <class M> void record(uint16_t pc, uint8_t op, M &mem) {
        if (!GENERATED[op]) return;
        unsigned page = pc >> 8, off = pc & 255;
        check(page, mem.source(pc), mem);
        const Slot *found = find(pc, op);
        uint8_t m = mask[page];
        if (found && m && (found->gens & m) == m) return;
        if (!m) {
            if (ngen[page] >= MAXGEN) { dropped++; return; }
            unsigned g = ngen[page]++;
            gens[page].emplace_back();
            bool seen[256] = {};
            for (unsigned h = 0; h < g; h++)
                for (const Entry &e : gens[page][h])
                    if (!seen[e.off] && mem.peek((uint16_t)(page << 8 | e.off)) == e.op) { seen[e.off] = true; add(page, g, e.off, e.op, e.swept); }
            m = (uint8_t)(1u << g);
            mask[page] = m;
        }
        for (unsigned g = 0; g < ngen[page]; g++) {
            if (!(m >> g & 1)) continue;
            found = find(pc, op);
            if (!found || !(found->gens >> g & 1)) add(page, g, (uint8_t)off, op, 0);
        }
    }

    // What the code left in memory leads to, followed from the entries that still match it; every address reached is added as swept.
    template <class M> void sweep(M &mem) {
        std::vector<uint16_t> todo;
        for (unsigned page = 0; page < 256; page++) {
            check(page, mem.source((uint16_t)(page << 8)), mem);
            for (unsigned g = 0; g < ngen[page]; g++)
                if (mask[page] >> g & 1) for (const Entry &e : gens[page][g]) todo.push_back((uint16_t)(page << 8 | e.off));
        }
        while (!todo.empty() && entries < MAXENTRIES) {
            uint16_t pc = todo.back(); todo.pop_back();
            uint8_t op = mem.peek(pc);
            if (!GENERATED[op]) continue;
            if (op == 0x00) continue;
            uint16_t next = (uint16_t)(pc + LENGTH[op]);
            switch (FLOW[op]) {
                case 0: visit(next, mem, todo); break;
                case 1: visit(next, mem, todo); visit((uint16_t)(next + (int8_t)mem.peek((uint16_t)(pc + 1))), mem, todo); break;
                case 2: visit((uint16_t)(mem.peek((uint16_t)(pc + 1)) | mem.peek((uint16_t)(pc + 2)) << 8), mem, todo); break;
                case 3: visit(next, mem, todo); visit((uint16_t)(mem.peek((uint16_t)(pc + 1)) | mem.peek((uint16_t)(pc + 2)) << 8), mem, todo); break;
                default: break;
            }
        }
    }

    std::vector<uint8_t> save() const {
        std::vector<uint8_t> out(16);
        memcpy(out.data(), "RRC64SH2", 8);
        uint32_t count = 0;
        for (unsigned page = 0; page < 256; page++)
            for (unsigned g = 0; g < ngen[page]; g++)
                for (const Entry &e : gens[page][g]) {
                    out.push_back((uint8_t)page); out.push_back((uint8_t)g); out.push_back(e.off); out.push_back(e.op); out.push_back(e.swept); count++;
                }
        uint32_t lost = (uint32_t)dropped;
        memcpy(out.data() + 8, &count, 4);
        memcpy(out.data() + 12, &lost, 4);
        return out;
    }

    // The bytes of the table that `data` starts with; 0 when there is none, or when it would run past the end.
    static size_t sizeOf(const uint8_t *data, size_t size) {
        if (size < 16 || memcmp(data, "RRC64SH2", 8)) return 0;
        uint32_t count; memcpy(&count, data + 8, 4);
        return (uint64_t)count * 5 <= size - 16 ? 16 + (size_t)count * 5 : 0;
    }

    bool load(const uint8_t *data, size_t size) {
        if (size < 16 || memcmp(data, "RRC64SH2", 8)) return false;
        uint32_t count; memcpy(&count, data + 8, 4);
        if ((size_t)count * 5 != size - 16) return false;
        for (uint32_t i = 0; i < count; i++) {
            const uint8_t *r = data + 16 + (size_t)i * 5;
            unsigned page = r[0], g = r[1];
            if (g >= MAXGEN || !GENERATED[r[3]]) return false;
            while (ngen[page] <= g) { ngen[page]++; gens[page].emplace_back(); }
            add(page, g, r[2], r[3], r[4]);
        }
        dirtyAll();
        return true;
    }

private:
    std::vector<uint8_t> nops;
    std::vector<Slot> slots;
    std::vector<uint8_t> valid, mask, src, ngen;
    std::vector<std::vector<std::vector<Entry>>> gens;

    const Slot *find(uint16_t pc, uint8_t op) const {
        const Slot *s = slots.data() + (size_t)pc * MAXOPS;
        for (unsigned i = 0; i < nops[pc]; i++) if (s[i].op == op) return s + i;
        return nullptr;
    }

    void add(unsigned page, unsigned g, uint8_t off, uint8_t op, uint8_t swept_) {
        uint16_t pc = (uint16_t)(page << 8 | off);
        Slot *s = slots.data() + (size_t)pc * MAXOPS;
        unsigned i = 0;
        while (i < nops[pc] && s[i].op != op) i++;
        if (i == nops[pc]) {
            if (i >= MAXOPS) { dropped++; return; }
            s[i] = Slot{op, 0, 0};
            nops[pc]++;
        }
        s[i].gens |= (uint8_t)(1u << g);
        if (swept_) s[i].swept |= (uint8_t)(1u << g);
        gens[page][g].push_back(Entry{off, op, swept_});
        opAt[pc] = 1;
        entries++;
        if (swept_) swept++;
    }

    template <class M> void check(unsigned page, uint8_t source, M &mem) {
        if (!dirty[page] && valid[page] && src[page] == source) return;
        uint8_t m = 0;
        for (unsigned g = 0; g < ngen[page]; g++) {
            // The same program, not the same bytes: code patches a few of its own opcodes (an INC made a DEC, a branch flipped), so a generation still holds
            // while at most one place in eight differs; an address that holds several opcodes in it holds if memory has any of them.
            uint8_t state[256] = {};                    // 0 not in the generation, 1 differs, 2 holds
            unsigned places = 0, differ = 0;
            for (const Entry &e : gens[page][g]) {
                if (!state[e.off]) { state[e.off] = 1; places++; differ++; }
                if (state[e.off] == 1 && mem.peek((uint16_t)(page << 8 | e.off)) == e.op) { state[e.off] = 2; differ--; }
            }
            if (differ * 8 <= places) m |= (uint8_t)(1u << g);
        }
        mask[page] = m; valid[page] = 1; dirty[page] = 0; src[page] = source;
    }

    template <class M> void visit(uint16_t t, M &mem, std::vector<uint16_t> &todo) {
        unsigned page = t >> 8;
        check(page, mem.source(t), mem);
        uint8_t m = mask[page];
        if (!m) return;
        uint8_t op = mem.peek(t);
        if (!GENERATED[op] || op == 0x00) return;          // a walk never reaches a BRK by itself: zeroed memory is full of them, only a run teaches one
        const Slot *found = find(t, op);
        if (found && (found->gens & m) == m) return;
        bool added = false;
        for (unsigned g = 0; g < ngen[page]; g++) {
            if (!(m >> g & 1)) continue;
            found = find(t, op);
            if (!found || !(found->gens >> g & 1)) { add(page, g, (uint8_t)(t & 255), op, 1); added = true; }
        }
        if (added && entries < MAXENTRIES) todo.push_back(t);
    }
};

}
'''


def header_text() -> str:
    return (HEADER_TEXT.replace('@TABLES@', tables_text()).replace('@MAXGEN@', str(MAX_GENERATIONS)).replace('@MAXOPS@', str(MAX_OPCODES_PER_ADDRESS))
            .replace('@MAXENTRIES@', str(MAX_ENTRIES)))


def split(data: bytes) -> tuple[bytes, bytes]:
    """The two tables of the file: the 6510's and the drive's."""
    size = HEADER.size + HEADER.unpack_from(data)[1] * RECORD.size if len(data) >= HEADER.size else 0
    if not HEADER.size <= size <= len(data):
        raise ValueError('the table of shapes is too short')
    return data[:size], data[size:]


def summary(data: bytes) -> dict:
    """What one table holds, for the report: entries, how many were swept, the pages and generations in use, the entries dropped for lack of room."""
    if len(data) < HEADER.size:
        raise ValueError('the table of shapes is too short')
    magic, count, dropped = HEADER.unpack_from(data)
    if magic != MAGIC or len(data) != HEADER.size + count * RECORD.size:
        raise ValueError('the table of shapes does not parse')
    swept = 0
    pages = set()
    generations = set()
    for i in range(count):
        page, generation, _, _, was_swept = RECORD.unpack_from(data, HEADER.size + i * RECORD.size)
        swept += bool(was_swept)
        pages.add(page)
        generations.add((page, generation))
    return {'entries': count, 'observed': count - swept, 'swept': swept, 'pages': len(pages), 'generations': len(generations), 'dropped': dropped}
