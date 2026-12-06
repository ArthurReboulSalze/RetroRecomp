/* license:BSD-3-Clause
 * copyright-holders:Steve Ellenoff, Manuel Abadia, Couriersud
 * Adapted to C from MAME's src/devices/cpu/mcs51/i8051.cpp and mcs51ops.cpp at 61a222977fd29f22ce11fbea3f7c290fd7ced091; see mcs51.h. */
#include "mcs51.h"
#include <string.h>

enum { CY = 0x80, AC = 0x40, OV = 0x04 };
enum { IT0 = 0x01, IE0 = 0x02, IT1 = 0x04, IE1 = 0x08, TR0 = 0x10, TF0 = 0x20, TR1 = 0x40, TF1 = 0x80 };        /* TCON */
static const uint8_t machine_cycles[256] = {
    1,2,2,1,1,1,1,1,1,1,1,1,1,1,1,1, 2,2,2,1,1,1,1,1,1,1,1,1,1,1,1,1, 2,2,2,1,1,1,1,1,1,1,1,1,1,1,1,1, 2,2,2,1,1,1,1,1,1,1,1,1,1,1,1,1,
    2,2,1,2,1,1,1,1,1,1,1,1,1,1,1,1, 2,2,1,2,1,1,1,1,1,1,1,1,1,1,1,1, 2,2,1,2,1,1,1,1,1,1,1,1,1,1,1,1, 2,2,2,2,1,2,1,1,1,1,1,1,1,1,1,1,
    2,2,2,2,4,2,2,2,2,2,2,2,2,2,2,2, 2,2,2,2,1,1,1,1,1,1,1,1,1,1,1,1, 2,2,1,2,4,1,2,2,2,2,2,2,2,2,2,2, 2,2,1,1,2,2,2,2,2,2,2,2,2,2,2,2,
    2,2,1,1,1,1,1,1,1,1,1,1,1,1,1,1, 2,2,1,1,1,2,1,1,2,2,2,2,2,2,2,2, 2,2,2,2,1,1,1,1,1,1,1,1,1,1,1,1, 2,2,2,2,1,1,1,1,1,1,1,1,1,1,1,1};

static uint8_t fetch(mcs51 *c) { return c->rom[c->pc++ & 0xfff]; }
static uint8_t *reg(mcs51 *c, unsigned r) { return &c->ram[(c->psw & 0x18) | r]; }
static uint8_t inner(const mcs51 *c, uint8_t at) { return at < 128 ? c->ram[at] : 0xff; }       /* the indirect space: no RAM above 127 on this part */
static void set_inner(mcs51 *c, uint8_t at, uint8_t value) { if (at < 128) c->ram[at] = value; }
static void set_a(mcs51 *c, unsigned value)
{
    unsigned parity = (value ^ value >> 4) & 15;
    parity ^= parity >> 2;
    c->a = (uint8_t)value;
    c->psw = (uint8_t)((c->psw & 0xfe) | ((parity ^ parity >> 1) & 1));
}
static void flag(mcs51 *c, uint8_t mask, int on) { c->psw = (uint8_t)(on ? c->psw | mask : c->psw & ~mask); }

static uint8_t special(mcs51 *c, uint8_t at)
{
    switch (at) {
    case 0x80: case 0x90: case 0xa0: case 0xb0: {
        const unsigned n = at >> 4 & 3;
        if (c->modify) return c->port[n];
        uint8_t pins = c->port[n] & c->board->port_in(c->board->context, n);
        if (n == 3) pins &= (uint8_t)~((c->lines & 1 ? 4 : 0) | (c->lines & 2 ? 8 : 0));
        return pins;
    }
    case 0x81: return c->sp;
    case 0x82: return (uint8_t)c->dptr;
    case 0x83: return (uint8_t)(c->dptr >> 8);
    case 0x87: return c->pcon;
    case 0x88: return c->tcon;
    case 0x89: return c->tmod;
    case 0x8a: case 0x8b: return c->tl[at & 1];
    case 0x8c: case 0x8d: return c->th[at & 1];
    case 0x98: return c->scon;
    case 0x99: return c->sbuf;
    case 0xa8: return c->ie;
    case 0xb8: return c->ip;
    case 0xd0: return c->psw;
    case 0xe0: return c->a;
    case 0xf0: return c->b;
    default: return 0xff;
    }
}
static void set_special(mcs51 *c, uint8_t at, uint8_t value)
{
    switch (at) {
    case 0x80: case 0x90: case 0xa0: case 0xb0: c->port[at >> 4 & 3] = value; c->board->port_out(c->board->context, at >> 4 & 3, value); break;
    case 0x81: c->sp = value; break;
    case 0x82: c->dptr = (uint16_t)((c->dptr & 0xff00) | value); break;
    case 0x83: c->dptr = (uint16_t)((c->dptr & 0xff) | value << 8); break;
    case 0x87: c->pcon = value; break;
    case 0x88: c->tcon = value; break;
    case 0x89: c->tmod = value; break;
    case 0x8a: case 0x8b: c->tl[at & 1] = value; break;
    case 0x8c: case 0x8d: c->th[at & 1] = value; break;
    case 0x98: c->scon = value; break;
    case 0x99: c->sbuf = value; break;
    case 0xa8: c->ie = value; c->delayed = 0xffff; break;
    case 0xb8: c->ip = value; c->delayed = 0xffff; break;
    case 0xd0: c->psw = (uint8_t)((c->psw & 1) | (value & 0xfe)); break;
    case 0xe0: set_a(c, value); break;
    case 0xf0: c->b = value; break;
    default: break;
    }
}
static uint8_t direct(mcs51 *c, uint8_t at) { return at < 128 ? c->ram[at] : special(c, at); }
static void set_direct(mcs51 *c, uint8_t at, unsigned value) { if (at < 128) c->ram[at] = (uint8_t)value; else set_special(c, at, (uint8_t)value); }
static uint8_t bit_byte(uint8_t bit) { return bit < 128 ? (uint8_t)(0x20 | bit >> 3) : (uint8_t)(bit & 0xf8); }
static int bit(mcs51 *c, uint8_t number) { c->last_bit = number; return direct(c, bit_byte(number)) >> (number & 7) & 1; }
static void set_bit(mcs51 *c, uint8_t number, int on)
{
    const uint8_t at = bit_byte(number), mask = (uint8_t)(1u << (number & 7)), old = direct(c, at);
    set_direct(c, at, on ? old | mask : old & ~(unsigned)mask);
}

static void push(mcs51 *c, uint8_t value) { set_inner(c, ++c->sp, value); }
static void push_pc(mcs51 *c) { push(c, (uint8_t)c->pc); push(c, (uint8_t)(c->pc >> 8)); }
static void pop_pc(mcs51 *c)
{
    const uint8_t high = inner(c, c->sp--), low = inner(c, c->sp--);
    c->pc = (uint16_t)(high << 8 | low);
}
static void jump_if(mcs51 *c, int condition) { const int8_t away = (int8_t)fetch(c); if (condition) c->pc = (uint16_t)(c->pc + away); }
static void add(mcs51 *c, uint8_t value, int carry)
{
    const int sum = c->a + value + carry, with_sign = (int8_t)c->a + (int8_t)value + carry;
    flag(c, CY, sum > 255); flag(c, AC, (c->a & 15) + (value & 15) + carry > 15); flag(c, OV, with_sign < -128 || with_sign > 127);
    set_a(c, (uint8_t)sum);
}
static void subtract(mcs51 *c, uint8_t value)
{
    const int carry = c->psw >> 7, less = c->a - value - carry, with_sign = (int8_t)c->a - (int8_t)value - carry;
    flag(c, CY, less < 0); flag(c, AC, (c->a & 15) - (value & 15) - carry < 0); flag(c, OV, with_sign < -128 || with_sign > 127);
    set_a(c, (uint8_t)less);
}
static void compare(mcs51 *c, uint8_t left, uint8_t right) { jump_if(c, left != right); flag(c, CY, left < right); }

/* The operand of an instruction by its low nibble: 4 immediate, 5 direct, 6 and 7 indirect, 8 to f a register. */
static uint8_t operand(mcs51 *c, uint8_t op)
{
    switch (op & 15) {
    case 4: return fetch(c);
    case 5: return direct(c, fetch(c));
    case 6: case 7: return inner(c, *reg(c, op & 1));
    default: return *reg(c, op & 7);
    }
}

/* The instructions whose low nibble is an operand. 0 when `op` is not one of them. */
static int execute_usual(mcs51 *c, uint8_t op)
{
    uint8_t at, value;
    const int column = op & 15, indirect = column == 6 || column == 7;
    uint8_t *const r = reg(c, op & 7);
    if (column < 4) return 0;
    switch (op >> 4) {
    case 0x0: case 0x1: {                                                                       /* INC, DEC: no flag but the parity */
        const uint8_t step = op >> 4 ? 0xff : 1;
        if (column == 4) set_a(c, (uint8_t)(c->a + step));
        else if (column == 5) { at = fetch(c); c->modify = 1; set_direct(c, at, (uint8_t)(direct(c, at) + step)); c->modify = 0; }
        else if (indirect) { at = *reg(c, op & 1); set_inner(c, at, (uint8_t)(inner(c, at) + step)); }
        else *r = (uint8_t)(*r + step);
        return 1;
    }
    case 0x2: add(c, operand(c, op), 0); return 1;
    case 0x3: add(c, operand(c, op), c->psw >> 7); return 1;
    case 0x4: value = operand(c, op); set_a(c, c->a | value); return 1;
    case 0x5: value = operand(c, op); set_a(c, c->a & value); return 1;
    case 0x6: value = operand(c, op); set_a(c, c->a ^ value); return 1;
    case 0x7:                                                                                   /* MOV x,#data */
        if (column == 4) set_a(c, fetch(c));
        else if (column == 5) { at = fetch(c); set_direct(c, at, fetch(c)); }
        else if (indirect) { value = fetch(c); set_inner(c, *reg(c, op & 1), value); }
        else *r = fetch(c);
        return 1;
    case 0x8:
        if (column == 4) {                                                                      /* DIV AB: nothing but the flags when B is 0 */
            flag(c, OV, !c->b);
            if (c->b) { value = c->a % c->b; set_a(c, c->a / c->b); c->b = value; }
            flag(c, CY, 0);
        } else if (column == 5) { value = direct(c, fetch(c)); set_direct(c, fetch(c), value); }
        else { at = fetch(c); set_direct(c, at, indirect ? inner(c, *reg(c, op & 1)) : *r); }
        return 1;
    case 0x9: subtract(c, operand(c, op)); return 1;
    case 0xa:
        if (column == 4) {                                                                      /* MUL AB */
            const unsigned product = (unsigned)c->a * c->b;
            c->b = (uint8_t)(product >> 8); set_a(c, (uint8_t)product); flag(c, OV, product > 255); flag(c, CY, 0);
        } else if (column > 5) {                                                                /* MOV x,direct; a5 is no instruction */
            value = direct(c, fetch(c));
            if (indirect) set_inner(c, *reg(c, op & 1), value); else *r = value;
        }
        return 1;
    case 0xb:                                                                                   /* CJNE */
        if (column == 4) { value = fetch(c); compare(c, c->a, value); }
        else if (column == 5) {
            at = fetch(c);
            const int8_t away = (int8_t)fetch(c);
            value = direct(c, at);
            if (c->a != value) c->pc = (uint16_t)(c->pc + away);
            flag(c, CY, c->a < value);
        } else { value = fetch(c); compare(c, indirect ? inner(c, *reg(c, op & 1)) : *r, value); }
        return 1;
    case 0xc:                                                                                   /* SWAP, XCH */
        if (column == 4) set_a(c, (uint8_t)(c->a << 4 | c->a >> 4));
        else if (column == 5) { const uint8_t old = c->a; at = fetch(c); set_a(c, direct(c, at)); set_direct(c, at, old); }
        else if (indirect) { at = *reg(c, op & 1); value = inner(c, at); set_inner(c, at, c->a); set_a(c, value); }
        else { value = *r; *r = c->a; set_a(c, value); }
        return 1;
    case 0xd:
        if (column == 4) {                                                                      /* DA A */
            unsigned sum = c->a;
            if (c->psw & AC || (sum & 15) > 9) sum += 6;
            if (c->psw & CY || (sum & 0xf0) > 0x90 || sum > 255) sum += 0x60;
            set_a(c, sum);
            if (sum > 255) c->psw |= CY;
        } else if (column == 5) {                                                               /* DJNZ */
            at = fetch(c);
            const int8_t away = (int8_t)fetch(c);
            c->modify = 1; value = (uint8_t)(direct(c, at) - 1); set_direct(c, at, value); c->modify = 0;
            if (value) c->pc = (uint16_t)(c->pc + away);
        } else if (indirect) {                                                                  /* XCHD */
            at = *reg(c, op & 1); value = inner(c, at);
            set_inner(c, at, (uint8_t)((value & 0xf0) | (c->a & 15)));
            set_a(c, (c->a & 0xf0u) | (value & 15u));
        } else { --*r; jump_if(c, *r != 0); }
        return 1;
    case 0xe: set_a(c, column == 4 ? 0 : operand(c, op)); return 1;                             /* CLR A, MOV A,x */
    default:                                                                                    /* CPL A, MOV x,A */
        if (column == 4) set_a(c, (uint8_t)~c->a);
        else if (column == 5) set_direct(c, fetch(c), c->a);
        else if (indirect) set_inner(c, *reg(c, op & 1), c->a);
        else *r = c->a;
        return 1;
    }
}

static void execute(mcs51 *c, uint8_t op)
{
    uint8_t at, value;
    c->last_op = op;
    if (execute_usual(c, op)) return;
    if ((op & 15) == 1) {                                                                       /* AJMP, ACALL */
        at = fetch(c);
        if (op & 16) push_pc(c);
        c->pc = (uint16_t)((c->pc & 0xf800) | (op & 0xe0) << 3 | at);
        return;
    }
    switch (op) {
    case 0x02: at = fetch(c); value = fetch(c); c->pc = (uint16_t)(at << 8 | value); break;                     /* LJMP, LCALL, RET, RETI */
    case 0x12: at = fetch(c); value = fetch(c); push_pc(c); c->pc = (uint16_t)(at << 8 | value); break;
    case 0x22: pop_pc(c); break;
    case 0x32: pop_pc(c); c->active &= (uint8_t)(c->active & 2 ? ~2 : ~1); c->delayed = 0xffff; break;
    case 0x03: set_a(c, (uint8_t)(c->a >> 1 | c->a << 7)); break;                                               /* RR, RRC, RL, RLC */
    case 0x13: value = c->psw & CY; flag(c, CY, c->a & 1); set_a(c, c->a >> 1 | value); break;
    case 0x23: set_a(c, (uint8_t)(c->a << 1 | c->a >> 7)); break;
    case 0x33: value = c->psw >> 7; flag(c, CY, c->a & 0x80); set_a(c, (uint8_t)(c->a << 1 | value)); break;
    case 0x10: case 0x20: case 0x30: {                                                                          /* JBC, JB, JNB */
        at = fetch(c);
        const int8_t away = (int8_t)fetch(c);
        c->modify = op == 0x10;
        if (bit(c, at) == (op != 0x30)) { c->pc = (uint16_t)(c->pc + away); if (op == 0x10) set_bit(c, at, 0); }
        c->modify = 0;
        break;
    }
    case 0x40: jump_if(c, c->psw & CY); break;
    case 0x50: jump_if(c, !(c->psw & CY)); break;
    case 0x60: jump_if(c, !c->a); break;
    case 0x70: jump_if(c, c->a); break;
    case 0x80: jump_if(c, 1); break;
    case 0x42: case 0x43: case 0x52: case 0x53: case 0x62: case 0x63:                                           /* ORL, ANL, XRL direct,A or #data */
        at = fetch(c);
        value = op & 1 ? fetch(c) : c->a;
        c->modify = 1;
        { const uint8_t old = direct(c, at); set_direct(c, at, op >> 4 == 4 ? old | value : op >> 4 == 5 ? old & value : old ^ value); }
        c->modify = 0;
        break;
    case 0x72: if (bit(c, fetch(c))) c->psw |= CY; break;                                                       /* C with a bit */
    case 0xa0: if (!bit(c, fetch(c))) c->psw |= CY; break;
    case 0x82: if (!bit(c, fetch(c))) flag(c, CY, 0); break;
    case 0xb0: if (bit(c, fetch(c))) flag(c, CY, 0); break;
    case 0xa2: { const int set = bit(c, fetch(c)); flag(c, CY, set); break; }
    case 0x92: c->modify = 1; set_bit(c, fetch(c), c->psw & CY); c->modify = 0; break;
    case 0xb2: at = fetch(c); c->modify = 1; set_bit(c, at, !bit(c, at)); c->modify = 0; break;
    case 0xc2: case 0xd2: c->modify = 1; set_bit(c, fetch(c), op == 0xd2); c->modify = 0; break;
    case 0xb3: c->psw ^= CY; break;
    case 0xc3: flag(c, CY, 0); break;
    case 0xd3: c->psw |= CY; break;
    case 0x73: c->pc = (uint16_t)(c->a + c->dptr); break;
    case 0x83: set_a(c, c->rom[(c->a + c->pc) & 0xfff]); break;
    case 0x93: set_a(c, c->rom[(c->a + c->dptr) & 0xfff]); break;
    case 0x90: at = fetch(c); value = fetch(c); c->dptr = (uint16_t)(at << 8 | value); break;
    case 0xa3: ++c->dptr; break;
    case 0xc0: at = fetch(c); ++c->sp; set_inner(c, c->sp, direct(c, at)); break;                               /* PUSH, POP */
    case 0xd0: at = fetch(c); set_direct(c, at, inner(c, c->sp)); --c->sp; break;
    case 0xe0: set_a(c, c->board->read(c->board->context, c->dptr)); break;                                     /* MOVX */
    case 0xe2: case 0xe3: set_a(c, c->board->read(c->board->context, (uint16_t)(c->port[2] << 8 | *reg(c, op & 1)))); break;
    case 0xf0: c->board->write(c->board->context, c->dptr, c->a); break;
    case 0xf2: case 0xf3: c->board->write(c->board->context, (uint16_t)(c->port[2] << 8 | *reg(c, op & 1)), c->a); break;
    default: break;                                                                                             /* 00: NOP */
    }
}

/* Bits 0 to 4: /INT0, timer 0, /INT1, timer 1, serial. */
static unsigned pending(const mcs51 *c)
{
    return (c->tcon & IE0 ? 1u : 0) | (c->tcon & TF0 ? 2u : 0) | (c->tcon & IE1 ? 4u : 0) | (c->tcon & TF1 ? 8u : 0) | (c->scon & 3 ? 16u : 0);
}
static int take_interrupt(mcs51 *c)
{
    const unsigned wanted = (c->ie & 0x80 ? pending(c) & c->ie : 0) & ~(unsigned)c->delayed;
    c->delayed = 0;
    if (!wanted) return 0;
    const int high = (wanted & c->ip) != 0;
    unsigned source = 0;
    while (!((high ? wanted & c->ip : wanted) >> source & 1)) ++source;
    if (c->active & 2 || (c->active & 1 && !high)) return 0;
    /* MAME's correction for the polling of JB INT0 and JB INT1. */
    if ((source == 0 && c->last_op == 0x20 && c->last_bit == 0xb2) || (source == 2 && c->last_op == 0x20 && c->last_bit == 0xb3)) c->pc = (uint16_t)(c->last_pc + 3);
    push_pc(c);
    c->pc = (uint16_t)(source * 8 + 3);
    c->active |= (uint8_t)(high ? 2 : 1);
    if (source == 0 && c->tcon & IT0) c->tcon &= (uint8_t)~IE0;
    if (source == 1) c->tcon &= (uint8_t)~TF0;
    if (source == 2 && c->tcon & IT1) c->tcon &= (uint8_t)~IE1;
    if (source == 3) c->tcon &= (uint8_t)~TF1;
    if (c->board->taken && (source == 0 || source == 2)) c->board->taken(c->board->context, source >> 1);
    return 1;
}

/* One count of a timer; whether it overflowed. Nothing is wired to the T0 and T1 pins: a counter never counts. */
static int count(mcs51 *c, unsigned t, unsigned mode)
{
    if (mode == 0) {
        const unsigned value = (unsigned)(c->th[t] << 5 | (c->tl[t] & 31)) + 1;
        c->th[t] = (uint8_t)(value >> 5); c->tl[t] = value & 31;
        return value > 0x1fff;
    }
    if (++c->tl[t]) return 0;
    if (mode == 2) c->tl[t] = c->th[t];
    return mode != 1 || ++c->th[t] == 0;
}
static void timers(mcs51 *c)
{
    const unsigned mode0 = c->tmod & 3, mode1 = c->tmod >> 4 & 3;
    if (c->tcon & TR0 && !(c->tmod & 4) && !(c->tmod & 8 && c->lines & 1) && count(c, 0, mode0)) c->tcon |= TF0;
    if (mode0 == 3) {                           /* the halves of timer 0 are two timers; timer 1 runs alone, without its flag */
        if (c->tcon & TR1 && !++c->th[0]) c->tcon |= TF1;
        if (mode1 != 3) count(c, 1, mode1);
    } else if (c->tcon & TR1 && mode1 != 3 && !(c->tmod & 0x40) && !(c->tmod & 0x80 && c->lines & 2) && count(c, 1, mode1)) c->tcon |= TF1;
}

void mcs51_step(mcs51 *c)
{
    unsigned cycles = take_interrupt(c) ? 2 : 0;
    c->last_pc = c->pc;
    const uint8_t op = fetch(c);
    cycles += machine_cycles[op];
    execute(c, op);
    ++c->instructions;
    for (c->cycles += cycles; cycles; --cycles) {
        const unsigned before = pending(c);
        timers(c);
        if (cycles == 1) c->delayed |= (uint16_t)(pending(c) & ~before);        /* a flag of the last cycle is polled one instruction later */
    }
}

void mcs51_set_int(mcs51 *c, unsigned line, int asserted)
{
    const uint8_t mask = line ? 2 : 1, edge = line ? IT1 : IT0, request = line ? IE1 : IE0;
    if (asserted) { if (!(c->tcon & edge) || !(c->lines & mask)) c->tcon |= request; }
    else if (!(c->tcon & edge)) c->tcon &= (uint8_t)~request;
    c->lines = (uint8_t)(asserted ? c->lines | mask : c->lines & ~mask);
}

void mcs51_reset(mcs51 *c)
{
    const mcs51 old = *c;
    memset(c, 0, sizeof *c);
    c->board = old.board; c->rom = old.rom; c->cycles = old.cycles; c->instructions = old.instructions; c->sp = 7;
    memcpy(c->ram, old.ram, sizeof c->ram);
    for (unsigned n = 4; n-- > 0;) { c->port[n] = 0xff; c->board->port_out(c->board->context, n, 0xff); }
}
void mcs51_init(mcs51 *c, const mcs51_board *board, const uint8_t *rom)
{
    memset(c, 0, sizeof *c);
    c->board = board; c->rom = rom;
}

/* --- state ------------------------------------------------------------------------------------------------------------------------ */
static uint8_t *put(uint8_t *at, uint64_t value, unsigned bytes) { for (unsigned n = 0; n < bytes; ++n) *at++ = (uint8_t)(value >> (8 * n)); return at; }
static uint64_t take(const uint8_t **at, unsigned bytes) { uint64_t value = 0; for (unsigned n = 0; n < bytes; ++n) value |= (uint64_t)*(*at)++ << (8 * n); return value; }
void mcs51_state_get(const mcs51 *c, uint8_t *block)
{
    const uint8_t rest[] = {c->a, c->b, c->psw, c->sp, c->port[0], c->port[1], c->port[2], c->port[3], c->pcon, c->tcon, c->tmod, c->tl[0], c->tl[1], c->th[0], c->th[1],
                            c->scon, c->sbuf, c->ie, c->ip, c->last_op, c->last_bit, c->lines, c->active};
    memset(block, 0, MCS51_STATE_BYTES);
    uint8_t *p = put(put(block, c->cycles, 8), c->instructions, 8);
    p = put(put(put(put(p, c->pc, 2), c->last_pc, 2), c->dptr, 2), c->delayed, 2);
    memcpy(p, c->ram, 128);
    memcpy(p + 128, rest, sizeof rest);
}
int mcs51_state_set(mcs51 *c, const uint8_t *block)
{
    uint8_t *const fields[] = {&c->a, &c->b, &c->psw, &c->sp, &c->port[0], &c->port[1], &c->port[2], &c->port[3], &c->pcon, &c->tcon, &c->tmod, &c->tl[0], &c->tl[1],
                               &c->th[0], &c->th[1], &c->scon, &c->sbuf, &c->ie, &c->ip, &c->last_op, &c->last_bit, &c->lines, &c->active};
    const uint8_t *p = block, *rest = block + 24 + 128;
    if (rest[21] > 3 || rest[22] > 3) return 0;
    c->cycles = take(&p, 8); c->instructions = take(&p, 8);
    c->pc = (uint16_t)take(&p, 2); c->last_pc = (uint16_t)take(&p, 2); c->dptr = (uint16_t)take(&p, 2); c->delayed = (uint16_t)take(&p, 2);
    memcpy(c->ram, p, 128);
    for (unsigned n = 0; n < sizeof fields / sizeof *fields; ++n) *fields[n] = rest[n];
    c->modify = 0;
    return 1;
}
