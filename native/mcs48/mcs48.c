/* license:BSD-3-Clause
 * copyright-holders:Dan Boris, Mirko Buffoni, Aaron Giles, Couriersud
 * Adapted to C from MAME's src/devices/cpu/mcs48/mcs48.cpp and src/devices/machine/i8243.cpp at 61a222977fd29f22ce11fbea3f7c290fd7ced091; see mcs48.h. */
#include "mcs48.h"
#include <string.h>

enum { CY = 0x80, AC = 0x40, F0 = 0x20, BANK = 0x10 };
enum { TIMER = 1, COUNTER = 2 };

static uint8_t program(const mcs48 *c, unsigned at) { return c->rom[at & 0x3ff]; }
static uint8_t fetch(mcs48 *c)
{
    const uint8_t value = program(c, c->pc);
    c->pc = (uint16_t)(((c->pc + 1) & 0x7ff) | (c->pc & 0x800));
    return value;
}
static uint8_t *reg(mcs48 *c, unsigned r) { return &c->ram[(c->psw & BANK ? 24 : 0) + r]; }
static uint8_t inner(const mcs48 *c, uint8_t at) { return at < 64 ? c->ram[at] : 0xff; }
static void set_inner(mcs48 *c, uint8_t at, uint8_t value) { if (at < 64) c->ram[at] = value; }

static void burn(mcs48 *c, unsigned count)
{
    int over = 0;
    if (c->counting & TIMER) {
        c->prescaler = (uint8_t)(c->prescaler + count);
        const uint8_t old = c->timer;
        c->timer = (uint8_t)(c->timer + (c->prescaler >> 5));
        c->prescaler &= 31;
        over = c->timer < old;
    } else if (c->counting & COUNTER) {
        for (unsigned n = 0; n < count; ++n) {
            c->history = (uint8_t)(c->history << 1 | (c->board->test1(c->board->context) & 1));
            if ((c->history & 3) == 2 && !++c->timer) over = 1;
        }
    }
    if (over) { c->timer_flag = 1; if (c->timer_irq) c->overflow = 1; }
    c->cycles += count;
}

static void push(mcs48 *c)
{
    const unsigned sp = c->psw & 7;
    set_inner(c, (uint8_t)(8 + 2 * sp), (uint8_t)c->pc);
    set_inner(c, (uint8_t)(9 + 2 * sp), (uint8_t)((c->pc >> 8 & 15) | (c->psw & 0xf0)));
    c->psw = (uint8_t)((c->psw & 0xf0) | ((sp + 1) & 7));
}
static void pull(mcs48 *c, int with_psw)
{
    const unsigned sp = (c->psw - 1u) & 7, high = inner(c, (uint8_t)(9 + 2 * sp));
    c->pc = (uint16_t)((inner(c, (uint8_t)(8 + 2 * sp)) | high << 8) & (c->serving ? 0x7ff : 0xfff));
    c->psw = (uint8_t)(((with_psw ? high : c->psw) & 0xf0) | sp);
}
static void jump(mcs48 *c, unsigned address) { c->pc = (uint16_t)(address | (c->serving ? 0 : c->bank)); }
static void call(mcs48 *c, unsigned address) { push(c); jump(c, address); }
static void jump_if(mcs48 *c, int condition)
{
    const uint16_t page = c->pc & 0xf00;                /* the page of the byte that holds the address */
    const uint8_t at = fetch(c);
    if (condition) c->pc = page | at;
}
static void add(mcs48 *c, uint8_t value, unsigned carry)
{
    const unsigned sum = c->a + value + carry, half = (c->a & 15u) + (value & 15u) + carry;
    c->psw = (uint8_t)((c->psw & ~(CY | AC)) | (sum > 255 ? CY : 0) | (half > 15 ? AC : 0));
    c->a = (uint8_t)sum;
}

/* The 8243 on the low half of port 2 and the PROG pin: the operation and the port, then the data. */
static void expander(mcs48 *c, unsigned operation, unsigned port)
{
    c->p2 = (uint8_t)((c->p2 & 0xf0) | operation << 2 | port);
    c->expander_operation = c->p2 & 15;
    if (!operation) {                                   /* a read: nothing is wired to the inputs of P4 to P7, the latches answer */
        c->p2 |= 15;
        c->a = c->expander[port] & 15;
        c->expander_answer = 15;
        return;
    }
    const uint8_t data = c->a & 15, old = c->expander[port];
    c->p2 = (uint8_t)((c->p2 & 0xf0) | data);
    c->expander[port] = operation == 1 ? data : operation == 2 ? old | data : old & data;
    c->expander_answer = 15;
    c->board->expander_out(c->board->context, port, c->expander[port]);
}
static void port1(mcs48 *c, uint8_t value) { c->p1 = value; c->board->port1_out(c->board->context, value); }
static uint8_t port2_in(mcs48 *c) { return (uint8_t)((c->board->port2(c->board->context) & 0xf0) | (c->expander_answer & 15)); }

static void execute(mcs48 *c, uint8_t op)
{
    const unsigned high = op >> 4, low = op & 15;
    uint8_t value, *const r = reg(c, op & 7), at = *reg(c, op & 1);
    if (low == 4) {                                     /* JMP, CALL */
        burn(c, 2);
        value = fetch(c);
        if (op & 0x10) call(c, (op >> 5) * 0x100u | value); else jump(c, (op >> 5) * 0x100u | value);
        return;
    }
    if ((op & 0x1f) == 0x12) { burn(c, 2); jump_if(c, c->a >> (op >> 5) & 1); return; }                          /* JBb */
    /* The operations on a register or on the RAM it names share their rows. */
    const int through = low < 2;
    if ((low >= 8 || through) && !((1u << high) & (1u << 0x0 | 1u << 0x3 | 1u << 0x8 | 1u << 0x9 | 1u << 0xc | (through ? 1u << 0xe : 0)))) {
        burn(c, high == 0xb || high == 0xe ? 2 : 1);
        const uint8_t operand = through ? inner(c, at) : *r;
        switch (high) {
        case 0x1: value = (uint8_t)(operand + 1); break;                                                        /* INC */
        case 0x2: value = c->a; c->a = operand; break;                                                          /* XCH */
        case 0x4: c->a |= operand; return;
        case 0x5: c->a &= operand; return;
        case 0x6: add(c, operand, 0); return;
        case 0x7: add(c, operand, c->psw >> 7); return;
        case 0xa: value = c->a; break;
        case 0xb: value = fetch(c); break;
        case 0xd: c->a ^= operand; return;
        case 0xe: --*r; jump_if(c, *r != 0); return;                                                            /* DJNZ */
        default: c->a = operand; return;                                                                        /* f */
        }
        if (through) set_inner(c, at, value); else *r = value;
        return;
    }
    switch (op) {
    case 0xc8: case 0xc9: case 0xca: case 0xcb: case 0xcc: case 0xcd: case 0xce: case 0xcf: burn(c, 1); --*r; break;             /* DEC Rr */
    case 0x30: case 0x31:                                                                                       /* XCHD */
        burn(c, 1);
        value = inner(c, at);
        set_inner(c, at, (uint8_t)((value & 0xf0) | (c->a & 15)));
        c->a = (uint8_t)((c->a & 0xf0) | (value & 15));
        break;
    case 0x02: case 0x80: case 0x81: case 0x90: case 0x91: burn(c, 2); if (op == 0x80 || op == 0x81) c->a = 0xff; break;         /* OUTL BUS, MOVX: nothing is there */
    case 0x03: burn(c, 2); add(c, fetch(c), 0); break;
    case 0x13: burn(c, 2); add(c, fetch(c), c->psw >> 7); break;
    case 0x23: burn(c, 2); c->a = fetch(c); break;
    case 0x43: burn(c, 2); c->a |= fetch(c); break;
    case 0x53: burn(c, 2); c->a &= fetch(c); break;
    case 0xd3: burn(c, 2); c->a ^= fetch(c); break;
    case 0x05: burn(c, 1); c->external_irq = 1; break;
    case 0x15: burn(c, 1); c->external_irq = 0; break;
    case 0x25: burn(c, 1); c->timer_irq = 1; break;
    case 0x35: burn(c, 1); c->timer_irq = c->overflow = 0; break;
    case 0x45: burn(c, 1); if (!(c->counting & COUNTER)) c->history = c->board->test1(c->board->context); c->counting = COUNTER; break;
    case 0x55: burn(c, 1); c->counting = TIMER; c->prescaler = 0; break;
    case 0x65: burn(c, 1); c->counting = 0; break;
    case 0x07: burn(c, 1); --c->a; break;
    case 0x17: burn(c, 1); ++c->a; break;
    case 0x27: burn(c, 1); c->a = 0; break;
    case 0x37: burn(c, 1); c->a = (uint8_t)~c->a; break;
    case 0x47: burn(c, 1); c->a = (uint8_t)(c->a << 4 | c->a >> 4); break;
    case 0x57:                                                                                                  /* DA A */
        burn(c, 1);
        if ((c->a & 15) > 9 || c->psw & AC) { if (c->a > 0xf9) c->psw |= CY; c->a = (uint8_t)(c->a + 6); }
        if ((c->a & 0xf0) > 0x90 || c->psw & CY) { c->a = (uint8_t)(c->a + 0x60); c->psw |= CY; }
        break;
    case 0x67: burn(c, 1); value = c->a & 1; c->a = (uint8_t)(c->a >> 1 | (c->psw & CY)); c->psw = (uint8_t)((c->psw & ~CY) | value << 7); break;
    case 0x77: burn(c, 1); c->a = (uint8_t)(c->a >> 1 | c->a << 7); break;
    case 0xe7: burn(c, 1); c->a = (uint8_t)(c->a << 1 | c->a >> 7); break;
    case 0xf7: burn(c, 1); value = c->a & 0x80; c->a = (uint8_t)(c->a << 1 | c->psw >> 7); c->psw = (uint8_t)((c->psw & ~CY) | value); break;
    case 0x08: burn(c, 2); c->a = c->board->bus(c->board->context); break;
    case 0x09: burn(c, 2); c->a = c->p1; break;                                                                 /* the pins of port 1 drive a converter: they read as written */
    case 0x0a: burn(c, 2); c->a = port2_in(c) & c->p2; break;
    case 0x0c: case 0x0d: case 0x0e: case 0x0f: burn(c, 2); expander(c, 0, op & 3); break;
    case 0x3c: case 0x3d: case 0x3e: case 0x3f: burn(c, 2); expander(c, 1, op & 3); break;
    case 0x8c: case 0x8d: case 0x8e: case 0x8f: burn(c, 2); expander(c, 2, op & 3); break;
    case 0x9c: case 0x9d: case 0x9e: case 0x9f: burn(c, 2); expander(c, 3, op & 3); break;
    case 0x39: burn(c, 2); port1(c, c->a); break;
    case 0x3a: burn(c, 2); c->p2 = c->a; break;
    case 0x88: case 0x98: burn(c, 2); fetch(c); break;                                                          /* ORL and ANL BUS */
    case 0x89: burn(c, 2); port1(c, c->p1 | fetch(c)); break;
    case 0x8a: burn(c, 2); c->p2 |= fetch(c); break;
    case 0x99: burn(c, 2); port1(c, c->p1 & fetch(c)); break;
    case 0x9a: burn(c, 2); c->p2 &= fetch(c); break;
    case 0x16: burn(c, 2); jump_if(c, c->timer_flag); c->timer_flag = 0; break;
    case 0x26: burn(c, 2); jump_if(c, 1); break;                                                                /* JNT0: T0 is not connected, MAME reads 0 */
    case 0x36: burn(c, 2); jump_if(c, 0); break;
    case 0x46: burn(c, 2); jump_if(c, !c->board->test1(c->board->context)); break;
    case 0x56: burn(c, 2); jump_if(c, c->board->test1(c->board->context)); break;
    case 0x76: burn(c, 2); jump_if(c, c->f1); break;
    case 0x86: burn(c, 2); c->polled = !c->irq; jump_if(c, c->irq); break;
    case 0x96: burn(c, 2); jump_if(c, c->a); break;
    case 0xb6: burn(c, 2); jump_if(c, c->psw & F0); break;
    case 0xc6: burn(c, 2); jump_if(c, !c->a); break;
    case 0xe6: burn(c, 2); jump_if(c, !(c->psw & CY)); break;
    case 0xf6: burn(c, 2); jump_if(c, c->psw & CY); break;
    case 0x42: burn(c, 1); c->a = c->timer; break;
    case 0x62: burn(c, 1); c->timer = c->a; break;
    case 0x83: burn(c, 2); pull(c, 0); break;
    case 0x93: burn(c, 2); c->serving = 0; pull(c, 1); break;
    case 0x85: burn(c, 1); c->psw &= (uint8_t)~F0; break;
    case 0x95: burn(c, 1); c->psw ^= F0; break;
    case 0x97: burn(c, 1); c->psw &= (uint8_t)~CY; break;
    case 0xa7: burn(c, 1); c->psw ^= CY; break;
    case 0xa5: burn(c, 1); c->f1 = 0; break;
    case 0xb5: burn(c, 1); c->f1 = !c->f1; break;
    case 0xa3: burn(c, 2); c->a = program(c, (c->pc & 0xf00u) | c->a); break;
    case 0xe3: burn(c, 2); c->a = program(c, 0x300u | c->a); break;
    case 0xb3: burn(c, 2); c->pc = (uint16_t)((c->pc & 0xf00) | program(c, (c->pc & 0xf00u) | c->a)); break;
    case 0xc5: burn(c, 1); c->psw &= (uint8_t)~BANK; break;
    case 0xd5: burn(c, 1); c->psw |= BANK; break;
    case 0xe5: burn(c, 1); c->bank = 0; break;
    case 0xf5: burn(c, 1); c->bank = 0x800; break;
    case 0xc7: burn(c, 1); c->a = c->psw | 8; break;
    case 0xd7: burn(c, 1); c->psw = c->a & (uint8_t)~8; break;
    default: burn(c, 1); break;                                                                                 /* NOP, ENT0 CLK, and what is no instruction */
    }
}

static void interrupts(mcs48 *c)
{
    if (c->serving) return;
    if (c->irq && c->external_irq) {
        burn(c, 2);
        c->serving = 1;
        if (c->polled) {                                /* MAME: the JNI that was polling is taken */
            c->pc = (uint16_t)(((c->last_pc + 1) & 0x7ff) | (c->last_pc & 0x800));
            jump_if(c, 1);
        }
        call(c, 3);
    } else if (c->overflow && c->timer_irq) {
        burn(c, 2);
        c->serving = 1;
        call(c, 7);
        c->overflow = 0;
    }
}

void mcs48_step(mcs48 *c)
{
    if (c->held) return;
    interrupts(c);
    c->polled = 0;
    c->last_pc = c->pc;
    execute(c, fetch(c));
    ++c->instructions;
}

static void reset(mcs48 *c)
{
    c->pc = c->bank = 0;
    c->psw &= CY | AC;
    c->f1 = c->timer_irq = c->external_irq = c->counting = c->timer_flag = c->serving = c->overflow = c->polled = 0;
    c->p2 = 0xff;
    port1(c, 0xff);
}
void mcs48_init(mcs48 *c, const mcs48_board *board, const uint8_t *rom)
{
    memset(c, 0, sizeof *c);
    c->board = board; c->rom = rom;
    reset(c);
}
void mcs48_set_reset(mcs48 *c, int held)
{
    if (held && !c->held) reset(c);
    c->held = held != 0;
}
void mcs48_set_irq(mcs48 *c, int asserted) { c->irq = asserted != 0; }

/* --- state ------------------------------------------------------------------------------------------------------------------------ */
static uint8_t *put(uint8_t *at, uint64_t value, unsigned bytes) { for (unsigned n = 0; n < bytes; ++n) *at++ = (uint8_t)(value >> (8 * n)); return at; }
static uint64_t take(const uint8_t **at, unsigned bytes) { uint64_t value = 0; for (unsigned n = 0; n < bytes; ++n) value |= (uint64_t)*(*at)++ << (8 * n); return value; }
#define FIELDS(c) {&(c)->a, &(c)->psw, &(c)->f1, &(c)->p1, &(c)->p2, &(c)->timer, &(c)->prescaler, &(c)->history, &(c)->irq, &(c)->polled, &(c)->serving, &(c)->overflow, \
                   &(c)->timer_flag, &(c)->timer_irq, &(c)->external_irq, &(c)->counting, &(c)->latch, &(c)->expander[0], &(c)->expander[1], &(c)->expander[2], &(c)->expander[3], \
                   &(c)->expander_operation, &(c)->expander_answer, &(c)->held}
void mcs48_state_get(const mcs48 *c, uint8_t *block)
{
    const uint8_t *const fields[] = FIELDS(c);
    memset(block, 0, MCS48_STATE_BYTES);
    uint8_t *p = put(put(block, c->cycles, 8), c->instructions, 8);
    p = put(put(put(p, c->pc, 2), c->last_pc, 2), c->bank, 2);
    memcpy(p, c->ram, 64); p += 64;
    for (unsigned n = 0; n < sizeof fields / sizeof *fields; ++n) *p++ = *fields[n];
}
int mcs48_state_set(mcs48 *c, const uint8_t *block)
{
    uint8_t *const fields[] = FIELDS(c);
    const uint8_t *p = block;
    if (block[16 + 6 + 64 + 15] > 2 || block[16 + 6 + 64 + 23] > 1 || (block[20] | block[21] << 8) & ~0x800) return 0;
    c->cycles = take(&p, 8); c->instructions = take(&p, 8);
    c->pc = (uint16_t)take(&p, 2); c->last_pc = (uint16_t)take(&p, 2); c->bank = (uint16_t)take(&p, 2);
    memcpy(c->ram, p, 64); p += 64;
    for (unsigned n = 0; n < sizeof fields / sizeof *fields; ++n) *fields[n] = *p++;
    return 1;
}
