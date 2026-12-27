// Random 68000 programs for the check of the whole machine (MIT, ours), assembled here.
#pragma once
#include <cstdint>
#include <vector>
struct Rnd {
    uint64_t s;
    uint32_t operator()() {
        s ^= s << 13;
        s ^= s >> 7;
        s ^= s << 17;
        return (uint32_t)(s >> 16);
    }
    uint32_t operator()(uint32_t n) { return (*this)() % n; }
};
// Set by the Amiga 1200's check: Alice's and Lisa's registers, and the 68020's own instructions and addresses.
static bool amiga_1200;
struct Program {
    std::vector<uint8_t> chip, slow;
};
constexpr uint32_t TICK = 4;
constexpr uint32_t CODE = 0x1000, HANDLERS = 0x800, STACK = 0x7ff0, SCREEN = 0x20000, DATA = 0x40000, LIST = 0xc000, SPRITES = 0xe000, SOUNDS = 0x90000, DISKS = 0x60000;

struct Assembler {
    std::vector<uint8_t> &ram;
    uint32_t at;
    void w(uint32_t word) { ram[at] = (uint8_t)(word >> 8), ram[at + 1] = (uint8_t)word, at += 2; }
    void l(uint32_t value) { w(value >> 16), w(value & 0xffff); }
    // A5 is $DFF000, A4 $BFE001, A3 $BFD000 in every program.
    void custom(uint32_t reg, uint32_t value) { w(0x3b7c), w(value & 0xffff), w(reg); } // MOVE.W #value,reg(A5)
    void custom_long(uint32_t reg, uint32_t value) { w(0x2b7c), l(value), w(reg); }     // MOVE.L #value,reg(A5)
    void custom_read(uint32_t reg, uint32_t d) { w(0x302d | d << 9), w(reg); }          // MOVE.W reg(A5),Dn
    void cia(int second, uint32_t reg, uint32_t value) { w(second ? 0x177c : 0x197c), w(value & 0xff), w(reg << 8); }
    void cia_read(int second, uint32_t reg, uint32_t d) { w((second ? 0x102b : 0x102c) | d << 9), w(reg << 8); }
    void lea(uint32_t a, uint32_t address) { w(0x41f9 | a << 9), l(address); }
};

// Turns the overlay off and goes to the program in chip RAM.
static std::vector<uint8_t> boot_code() {
    std::vector<uint8_t> code(64);
    Assembler a{code, 0};
    a.w(0x13fc), a.w(3), a.l(0xbfe201); // MOVE.B #3,$BFE201
    a.w(0x13fc), a.w(2), a.l(0xbfe001); // MOVE.B #2,$BFE001
    a.w(0x4ef9), a.l(CODE);             // JMP CODE
    code.resize(a.at);
    return code;
}

static bool ecs_programs = false; // the ECS registers and modes too
static uint32_t ecs_mode(Rnd &r) { return ecs_programs ? r(2) | (r(6) == 0 ? 0x40 : 0) : 0; }
static void ecs_registers(Assembler &a, Rnd &r) {
    if (!ecs_programs) return;
    a.custom(0x106, r(2) << 5 | r(2) << 4);
    if (r(2)) a.custom(0x1e4, r(3) ? 0x2100 : r() & 0x2121);
}

static void screen(Assembler &a, Rnd &r, bool copper) {
    const uint32_t planes = r(7);
    const bool hires = r(4) == 0;
    a.custom(0x08e, 0x2c81), a.custom(0x090, 0x2cc1);
    for (uint32_t n = 0; n < 32; n++) a.custom(0x180 + 2 * n, r() & 0xfff);
    const uint32_t start = 0x30 + 8 * r(4);
    a.custom(0x092, start), a.custom(0x094, 0xb0 + 8 * r(5));
    static const uint32_t MODES[4] = {0, 0, 0x400, 0x800}; // dual playfield, hold and modify
    ecs_registers(a, r);
    a.custom(0x100, ecs_mode(r) | (hires ? 0x8000 | r(5) << 12 : planes << 12) | MODES[hires ? r(3) : r(4)] | 0x200);
    a.custom(0x102, r(2) ? r(16) * 0x11 : r(256)), a.custom(0x104, r(5) | r(5) << 3 | r(2) << 6);
    a.custom_long(0x108, r(3) ? 0 : (r(64) * 2) << 16 | r(64) * 2);
    for (uint32_t n = 0; n < 6; n++) a.custom_long(0x0e0 + 4 * n, SCREEN + 0x4000 * n + 2 * r(64));
    for (uint32_t n = 0; n < 8; n++) a.custom_long(0x120 + 4 * n, SPRITES + 0x100 * n);
    if (copper) a.custom_long(0x080, LIST), a.custom(0x088, 0);
}

// What an Amiga 1200 adds to a screen: wide fetches, eight planes, the other banks and the low halves of the colours, sprites of other sizes.
static void screen_1200(Assembler &a, Rnd &r) {
    const uint32_t con3 = (r() & 0xe000) | 0x0c00 | r(4) << 6;
    a.custom(0x106, con3 | 0x200);
    for (uint32_t n = 0; n < 16; n++) a.custom(0x180 + 2 * r(32), r() & 0xfff);
    a.custom(0x106, con3);
    a.custom(0x1fc, r(4) | r(4) << 2);
    a.custom(0x10c, r(3) ? 0x0011 : r());
    if (r(3) == 0) a.custom(0x100, 0x0211 | r(3) << 14 | (r(2) ? 0x0800 : 0)); // eight planes, or less where they do not fit
    a.custom_long(0x0f8, SCREEN + 0x18000), a.custom_long(0x0fc, SCREEN + 0x1c000);
}

// The 68020's own: long words at any address, scaled indexes, long multiplications and divisions, bit fields.
static void work_1200(Assembler &a, Rnd &r) {
    const uint32_t d = r(8), s = r(8), p = r(3);
    switch (r(16)) {
    case 0: a.w(0x2028 | d << 9 | p), a.w(r(0x800)); break;                      // MOVE.L d16(An),Dn, odd too
    case 1: a.w(0x2140 | p << 9 | s), a.w(r(0x800)); break;                      // MOVE.L Dn,d16(An)
    case 2: a.w(0x3028 | d << 9 | p), a.w(r(0x800)); break;
    case 3: a.w(0x7e00 | r(100)), a.w(0x2030 | d << 9 | p), a.w(0x7800 | r(4) << 9 | r(120)); break; // MOVE.L d8(An,D7.L*scale),Dn
    case 4: a.w(0x4c00 | s), a.w(d << 12 | r(2) << 11 | r(2) << 10 | r(8)); break; // MULU.L, MULS.L
    case 5: a.w(0x7e00 | (1 + r(100))), a.w(0x4c47), a.w(d << 12 | r(2) << 11 | d); break; // DIVU.L D7,Dn
    case 6: a.w(0x49c0 | d); break;                                              // EXTB.L
    case 7: a.w(0xe9c0 | s), a.w(d << 12 | r(32) << 6 | r(32)); break;           // BFEXTU Dn{},Dm
    case 8: a.w(0xe9d0 | p), a.w(d << 12 | r(32) << 6 | r(32)); break;           // BFEXTU (An){},Dn
    case 9: a.w(0xefd0 | p), a.w(d << 12 | r(32) << 6 | r(32)); break;           // BFINS Dn,(An){}
    case 10: a.w(0x2018 | p << 9 | 0x0c0 | (p + 1) % 3); break;                   // MOVE.L (An)+,(Am)+
    case 11: a.w(0x4cd8 | p), a.w(r() & 0xff); break;                             // MOVEM.L (An)+,Dn
    case 12: a.w(0x2039 | d << 9), a.l(DATA + r(0x8000)); break;                 // MOVE.L abs.L,Dn
    case 13: {                                                                   // a loop that fits the cache
        const uint32_t loop = a.at + 2;
        a.w(0x7e00 | r(30));
        for (uint32_t n = r(4); n; n--) a.w(0xd080 | r(7) << 9 | r(8));
        a.w(0x20c0 | p << 9 | s), a.w(0x51cf), a.w(loop - a.at);
        break;
    }
    case 14: a.w(0x7000 | r(4)), a.w(0x4e7b), a.w(0x0002); break;                 // MOVEC D0,CACR
    case 15: a.w(0x4e71), a.w(0xe188 | d << 9 | s); break;                        // NOP; LSL.L
    }
}

// A Copper list: moves of colours, of the display's registers, waits, and interrupts.
static void copper_list(std::vector<uint8_t> &ram, Rnd &r, bool interrupts) {
    Assembler a{ram, LIST};
    for (uint32_t n = 0; n < 6; n++) a.w(0x0e0 + 4 * n), a.w((SCREEN + 0x4000 * n) >> 16), a.w(0x0e2 + 4 * n), a.w((SCREEN + 0x4000 * n) & 0xffff);
    uint32_t line = 0x20;
    while (line < 0x100 && a.at < LIST + 0x1800) {
        line += r(12);
        if (line > 0xff) break;
        a.w(line << 8 | r(0x6e) << 1 | 1), a.w(r(6) ? 0xfffe : 0x7ffe);
        for (uint32_t n = r(10); n; n--) {
            if (interrupts && r(12) == 0) a.w(0x09c), a.w(0x8010);
            else a.w(0x180 + 2 * r(32)), a.w(r() & 0xfff);
        }
    }
    a.w(0xffff), a.w(0xfffe);
}

static void blit(Assembler &a, Rnd &r) {
    {
        const uint32_t loop = a.at; // wait for the Blitter: BTST #14-8,DMACONR(A5); BNE
        a.w(0x082d), a.w(6), a.w(0x002);
        a.w(0x6600 | ((loop - a.at - 2) & 0xff));
    }
    const bool line = r(8) == 0, fill = !line && r(3) == 0;
    const uint32_t use = r(fill ? 15 : 16); // four channels and fill: a known difference
    a.custom_long(0x040, (r(16) << 28 | (line ? 0xb : use) << 24 | (r() & 0xff) << 16) | (line ? 1 | (r() & 0x5c) : fill ? (1 + r(2)) << 3 | 2 | r(2) << 2 : r(4) == 0 ? 2 : 0) | r(16) << 12);
    a.custom_long(0x044, r(2) ? 0xffffffff : r());
    for (uint32_t n = 0; n < 4; n++) a.custom_long(0x048 + 4 * n, DATA + 0x8000 + (r(0x8000) & ~1u));
    a.custom_long(0x060, r(32) * 2 << 16 | r(32) * 2), a.custom_long(0x064, r(32) * 2 << 16 | r(32) * 2);
    if (amiga_1200 && r(2)) a.custom_long(0x05c, (1 + r(40)) << 16 | (line ? 2 : 1 + r(24)));
    else a.custom(0x058, (1 + r(40)) << 6 | (line ? 2 : 1 + r(24)));
    if (amiga_1200 && !line && r(2)) {
        // Small ones in a loop that fits in the 68EC020's cache, each asked at once, or a few NOPs later, whether it is busy: with the cache
        // on, the question comes before the blit begins. No lines: one started again by its size alone is a known difference.
        const uint32_t d = r(8), left = (d + 1 + r(7)) & 7, nops = r(3);
        a.w(0x7001 | left << 9);                                             // MOVEQ #1,Dleft
        const uint32_t again = a.at;
        const auto wait = [&] { a.w(0x082d), a.w(6), a.w(0x002), a.w(0x66f8); }; // BTST #14-8,DMACONR(A5); BNE
        wait();
        a.custom(0x058, (1 + r(4)) << 6 | (1 + r(4)));
        for (uint32_t n = 0; n < nops; n++) a.w(0x4e71);
        a.w(0x302d | d << 9), a.w(0x002);                                    // MOVE.W DMACONR(A5),Dn
        a.w(0x51c8 | left), a.w((again - a.at) & 0xffff);                     // DBRA
    }
}

// Instructions that use the bus and the clock, with every size and many addressing modes.
static void work(Assembler &a, Rnd &r) {
    const uint32_t d = r(8), s = r(8), p = r(3), size = r(3);
    static const uint32_t MOVE[3] = {0x1000, 0x3000, 0x2000};
    switch (r(26)) {
    case 0: a.w(0x4e71); break;                                          // NOP
    case 1: a.w(MOVE[size] | d << 9 | 0x18 | p); break;                  // MOVE (An)+,Dn
    case 2: a.w(MOVE[size] | p << 9 | 0x0c0 | s); break;                 // MOVE Dn,(An)+
    case 3: a.w(MOVE[size] | p << 9 | 0x0c0 | 0x18 | (p + 1) % 3); break; // MOVE (An)+,(Am)+
    case 4: a.w(0xc0c0 | d << 9 | s); break;                             // MULU
    case 5: a.w(0xc1c0 | d << 9 | s); break;                             // MULS
    case 6: a.w(0xe168 | d << 9 | s); break;                             // LSL.W Dn,Dm
    case 7: a.w(0xe0a8 | d << 9 | s); break;                             // LSR.L Dn,Dm
    case 8: a.w(0xd000 | size << 6 | d << 9 | s); break;                 // ADD Dn,Dm
    case 9: a.w(0xd110 | size << 6 | d << 9 | p); break;                 // ADD Dn,(An)
    case 10: a.w(0x4210 | size << 6 | p); break;                         // CLR (An)
    case 11: a.w(0x48d0 | r(3)), a.w(r() & 0xff); break;                 // MOVEM.L Dn,(An)
    case 12: a.w(0x4c98 | p), a.w(r() & 0xff); break;                    // MOVEM.W (An)+,Dn
    case 13: a.w(0x7000 | d << 9 | (r() & 0xff)); break;                 // MOVEQ
    case 14: a.w(0x4ad0 | p); break;                                     // TAS (An)
    case 15: a.w(0x4840 | d); break;                                     // SWAP
    case 16: a.w(0x0640 | d), a.w(r() & 0xffff); break;                  // ADDI.W
    case 17: a.w(0x3028 | d << 9 | p), a.w((r() & 0xffe)); break;        // MOVE.W d16(An),Dn
    case 18: a.w(0x3140 | p << 9 | s), a.w((r() & 0xffe)); break;        // MOVE.W Dn,d16(An)
    case 19: a.w(0xb0c0 | p << 9 | (8 | (p + 1) % 3)); break;            // CMPA.W Am,An
    case 20: a.w(0x5048 | p | 0x0800); break;                            // ADDQ.W #4,An
    case 21: a.w(0x31c0 | s), a.w(0x7000 | (r() & 0x7fe)); break;        // MOVE.W Dn,abs.W
    case 22: a.w(0xb150 | d << 9 | p); break;                            // EOR.W Dn,(An)
    case 23: a.w(0xe1d0 | p); break;                                     // ASL.W (An)
    case 24: a.w(0x0c50 | p), a.w(r() & 0xffff); break;                  // CMPI.W #,(An)
    case 25: {                                                           // DBRA round one or two of the others
        const uint32_t loop = a.at + 2;
        a.w(0x7e00 | r(12)), a.w(MOVE[1 + r(2)] | p << 9 | 0x0c0 | 0x18 | (p + 1) % 3), a.w(0x51cf), a.w(loop - a.at);
    }
    }
}

static void pointers(Assembler &a, Rnd &r) {
    for (uint32_t n = 0; n < 3; n++) {
        const uint32_t where = r(4);
        a.lea(n, where < 2 ? DATA + (r(0x7000) & ~1u) : where == 2 ? 0xc00000 + (r(0x70000) & ~1u) : 0xfc0000 + (r(0x1000) & ~1u));
    }
}

static void display_read(Assembler &a, Rnd &r, bool pots = false) {
    static const uint16_t STARTS[] = {0x0001, 0xff01, 0x0301, 0x5501, 0xff00, 0x0000, 0xf001, 0x0c00};
    if (pots && r(8) == 0) a.custom(0x034, STARTS[r(8)]);
    static const uint16_t REGISTERS[] = {0x002, 0x004, 0x006, 0x00a, 0x00c, 0x010, 0x016, 0x01c, 0x01e, 0x01e, 0x006, 0x006, 0x002, 0x07c, 0x012, 0x014};
    a.custom_read(REGISTERS[r(pots ? 16 : 14)], r(8));
}

static void cia_work(Assembler &a, Rnd &r) {
    const int second = (int)r(2);
    switch (r(8)) {
    case 0: a.cia(second, 4 + 2 * r(2), r() & 0xff); break;
    case 1: a.cia(second, 5 + 2 * r(2), r(3) ? r(3) : r() & 0xff); break;
    case 2: a.cia(second, 14, (r() & 0x1b) | (r(4) ? 1 : 0)); break;
    case 3: a.cia(second, 15, (r() & 0x5b) | (r(4) ? 1 : 0)); break;
    case 4: a.cia(second, 8 + r(3), r(3)); break;
    case 5: a.cia_read(second, 13, r(8)); break;
    default: a.cia_read(second, 4 + r(12), r(8)); break;
    }
}

static void sound(Assembler &a, Rnd &r) {
    const uint32_t n = r(4), base = 0x0a0 + 0x10 * n;
    a.custom_long(base, SOUNDS + (r(0x4000) & ~1u)), a.custom(base + 4, 1 + r(40)), a.custom(base + 6, 124 + r(500)), a.custom(base + 8, r(65));
    a.custom(0x096, 0x8200 | 1u << n);
}

// Anything a game may do to the chips at any moment.
static void anything(Assembler &a, Rnd &r) {
    switch (r(16)) {
    case 0: a.custom(0x096, (r(2) ? 0x8000 : 0) | (r() & 0x05af)); break;   // DMACON, the Blitter's channel left on
    case 1: a.custom(0x096, 0x8240 | (r() & 0x01a0)); break;
    case 2: a.custom(0x096, r(2) ? 0x8400 : 0x0400); break;                 // the greedy Blitter
    case 3: a.custom(0x09a, (r(3) ? 0x8000 : 0) | (r() & 0x3fff)); break;    // INTENA, its master left alone
    case 4: a.custom(0x088, 0); break;                                      // COPJMP1
    case 5: ecs_registers(a, r), a.custom(0x100, ecs_mode(r) | (r(7) << 12) | 0x200); break;
    case 6: a.custom(0x092 + 2 * r(2), 0x30 + 4 * r(40)); break;
    case 7: a.custom(0x08e + 2 * r(2), r(2) ? 0x2c81 : 0xf4c1); break;
    case 8: a.custom_long(0x0e0 + 4 * r(6), SCREEN + (r(0x1f000) & ~1u)); break;
    case 9: a.w(0x4e72), a.w(0x2000 | r(3) << 8); break;                      // STOP: the next interrupt goes on
    case 10: a.w(0x1b7c), a.w(r() & 0xff), a.w(0x180 + r(64)); break;       // MOVE.B #,colour
    case 11: {                                                              // MOVEM.L reg(A5),Dn; not DSKBYTR, not CLXDAT (vAmiga finds collisions once a line), and not the registers for writes, which vAmiga writes
        const bool low = r(2);
        a.w(0x4ced), a.w(1 + (low ? r() & 2 : 0)), a.w(low ? 0x006 : 0x01c);
        break;
    }
    case 12: a.w(0x102d | r(8) << 9), a.w(r(2) ? 0x006 : 0x007); break;     // MOVE.B VHPOSR(A5),Dn: the line, or the clock
    case 13: a.w(0x202d | r(8) << 9), a.w(0x004); break;                    // MOVE.L VPOSR(A5),Dn
    case 14: a.w(0x426d), a.w(0x180 + 2 * r(32)); break;                    // CLR.W colour(A5): a 68000 reads first
    case 15: a.custom_long(0x120 + 4 * r(8), SPRITES + 0x100 * r(8)); break;
    }
}

// The drive and the disk controller: transfers both ways, steps, both sides, the motor.
static void disk_work(Assembler &a, Rnd &r, uint8_t &lines) {
    const auto drive = [&](uint8_t now) { a.cia(1, 1, lines = now); };
    switch (r(14)) {
    case 0: case 1: case 2: case 3: {
        const uint32_t length = r(6) ? 1 + r(60) : r(3) ? 1 + r(1500) : 0, on = 0x8000 | (r(4) ? 0 : 0x4000) | length;
        a.custom_long(0x020, DISKS + (r(0x4000) & ~1u));
        // First off, as the hardware manual has it: what a write does to a transfer that runs, vAmiga has its own idea of.
        a.custom(0x024, 0x4000), a.custom(0x024, on);
        if (r(12)) a.custom(0x024, on);
        break;
    }
    case 4: a.custom(0x024, 0x4000); break;
    case 5: a.custom(0x024, 0x4000), a.custom(0x07e, 0x4489), a.custom(0x09e, 0x8400); break;
    case 6: a.custom(0x024, 0x4000), a.custom(0x09e, 0x0400), a.custom(0x07e, r(3) ? 0x4489 : 0xaaaa); break;   // a word found at any bit: vAmiga then aligns bytes, Paula words
    case 7: drive(lines ^ 0x04); break;
    case 8: {                                                               // a step
        const uint8_t base = (uint8_t)((lines & ~2) | (r(3) ? 0 : 2));
        drive(base & ~1), drive(base | 1);
        break;
    }
    case 9: if (r(4) == 0) drive(lines ^ 0x08); break;
    case 10: if (r(6) == 0) drive(lines | 0x08), drive((r(4) ? 0x77 : 0xf7) & (lines | 0x08)); break;
    case 11: a.custom_read(0x01a, r(8)); break;
    case 12: a.cia_read(0, 0, r(8)); break;
    case 13: a.custom(0x096, r(4) ? 0x8010 : 0x0010); break;
    }
}

static Program make_program(int kind, Rnd &r, size_t chip_size, size_t slow_size) {
    Program program{std::vector<uint8_t>(chip_size), std::vector<uint8_t>(slow_size)};
    for (size_t n = SPRITES; n < SOUNDS + 0x8000; n++) program.chip[n] = (uint8_t)r();
    for (size_t n = 0; n < slow_size; n++) program.slow[n] = (uint8_t)(n * 7 ^ n >> 8);
    std::vector<uint8_t> &ram = program.chip;
    // A few sprites with real control words, each ending in zeros.
    for (uint32_t n = 0; n < 8; n++) {
        Assembler a{ram, SPRITES + 0x100 * n};
        const uint32_t from = 0x2c + r(100), lines = 1 + r(50);
        a.w(from << 8 | r(256)), a.w((from + lines) << 8), a.at += 4 * lines, a.w(0), a.w(0);
    }
    const bool interrupts = kind == 3 || kind >= 5;
    copper_list(ram, r, interrupts);
    // Exceptions stop here; interrupts count in memory, answer the chip, and go back.
    for (uint32_t vector = 2; vector < 64; vector++) {
        Assembler a{ram, 4 * vector};
        a.l(HANDLERS);
    }
    Assembler{ram, HANDLERS}.w(0x60fe);
    static const uint16_t REQUESTS[7] = {0, 0x0007, 0x0008, 0x0070, 0x0780, 0x1800, 0x2000};
    for (uint32_t level = 1; level < 7; level++) {
        const uint32_t handler = HANDLERS + 0x40 * level;
        Assembler vector{ram, 0x60 + 4 * level};
        vector.l(handler);
        Assembler a{ram, handler};
        a.w(0x48e7), a.w(0xc000);                                           // MOVEM.L D0-D1,-(A7)
        if (level == 2) a.w(0x1039), a.l(0xbfed01);                         // MOVE.B $BFED01,D0
        if (level == 6) a.w(0x1039), a.l(0xbfdd00);
        a.w(0x3239), a.l(0xdff01e);                                         // MOVE.W INTREQR,D1
        a.w(0x33fc), a.w(REQUESTS[level]), a.l(0xdff09c);                   // MOVE.W #,INTREQ
        a.w(0x5279), a.l(0x7e0 + 2 * level);                                // ADDQ.W #1,count
        a.w(0x4cdf), a.w(0x0003), a.w(0x4e73);                              // MOVEM.L (A7)+,D0-D1; RTE
    }
    Assembler a{ram, CODE};
    a.lea(7, STACK), a.lea(5, 0xdff000), a.lea(4, 0xbfe001), a.lea(3, 0xbfd000);
    for (uint32_t d = 0; d < 8; d++) a.w(0x203c | d << 9), a.l(r());
    a.custom(0x034, 0xff00);
    if (amiga_1200) a.w(0x7000 | r(4)), a.w(0x4e7b), a.w(0x0002); // MOVEC D0,CACR
    if (kind) screen(a, r, r(2));
    if (kind && amiga_1200) screen_1200(a, r);
    uint32_t dma = 0x8200 | (kind ? r() & 0x1a0 : 0);
    if (kind >= 4) dma |= 0x40 | (r(4) == 0 ? 0x400 : 0);
    a.custom(0x096, dma);
    if (interrupts) {
        a.custom(0x09a, 0xc000 | (r() & 0x3fff));
        a.cia(0, 13, 0x80 | r(4)), a.cia(1, 13, 0x80 | r(8));
        a.w(0x46fc), a.w(0x2000); // MOVE #$2000,SR
    }
    uint8_t lines = 0x77;
    if (kind == 7) {
        a.cia(1, 3, 0xff), a.cia(1, 1, 0xff), a.cia(1, 1, 0x7f), a.cia(1, 1, lines);
        a.custom(0x096, 0x8210), a.custom(0x07e, 0x4489);
        // vAmiga hears zeros, and finds them where DSKSYNC is 0, before the program begins; and it does not know that the disk has just come in.
        a.custom(0x09c, 0x1000), a.cia(1, 1, 0x74), a.cia(1, 1, lines);
    }
    const uint32_t top = a.at;
    for (uint32_t n = 0; a.at < 0x6800; n++) {
        if (n % 24 == 0) pointers(a, r);
        const uint32_t what = r(10);
        if (kind == 7 && what > 6) disk_work(a, r, lines);
        if (amiga_1200 && what < 3) work_1200(a, r);
        else if (what < 6 || kind < 1) work(a, r);
        else if (kind == 1) display_read(a, r);
        else if (kind == 2) cia_work(a, r);
        else if (kind == 3) r(3) ? cia_work(a, r) : r(3) ? display_read(a, r) : (r(4) ? a.custom(0x09c, 0x8000 | (r() & 0x3fff)) : sound(a, r));
        else if (kind == 4) blit(a, r);
        else if (kind == 6 && r(2)) anything(a, r);
        else r(3) == 0 ? blit(a, r) : r(2) ? cia_work(a, r) : r(2) ? display_read(a, r, kind == 7) : r(3) ? a.custom(0x180 + 2 * r(32), r()) : sound(a, r);
    }
    if (kind == 7) a.cia(1, 1, lines ^ 0x08), a.cia(1, 1, 0x77);
    a.w(0x4ef9), a.l(top);
    return program;
}
