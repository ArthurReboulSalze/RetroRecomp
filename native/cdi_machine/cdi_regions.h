/* What the translated regions of a CD-i game share (Retro-Recomp's own code, MIT; the regions are written by retrorecomp/cdi_translate.py).
 *
 * A region runs between two events of the machine, on plain RAM and ROM only; every time it cannot go on it is left before the instruction, as if it had never
 * reached it. Its result is the machine's own: registers, flags, clocks with their wait states, bytes written. */
#ifndef RR_CDI_REGIONS_H
#define RR_CDI_REGIONS_H

#include <stdint.h>
#include <string.h>

#include "m68k.h"

typedef struct {
    m68k *c;
    /* Of each 512 KiB of the 32-bit space, where its byte 0 of address 0 would be: the RAM banks and the ROM in the first 16 MiB, 0 elsewhere (devices, the chip's own
     * registers, other names of the same memory), which is the machine's. */
    uintptr_t read[8192], write[8192];
    int read_wait[16];                          /* wait states of one access, of this video line, in RR_CLOCK */
    int fetch_wait, write_wait;
    int budget;                                 /* clocks that may pass before the next event, in RR_CLOCK */
    int spent;                                  /* RR_CLOCK times the clocks, plus the instructions run */
    const uint8_t *code;                        /* the region's own bytes in memory, to leave after a store into them */
} rr_region;
/* The clocks and the instructions are counted in one number: a line has 960 clocks, so fewer than 256 instructions. */
#define RR_CLOCK 256

/* A region: its function, the bytes it stands for, and where it may be entered (every instruction). */
typedef struct {
    void (*run)(rr_region *k, uint32_t base, int entry);
    const uint8_t *bytes;
    uint32_t first;                             /* its first place in rr_region_places */
    uint16_t size, places;
} rr_region_code;
extern const rr_region_code rr_region_codes[];
extern const int rr_region_count;
/* `half`: half the byte offset in the region; `stretch`: the most clocks to the region's next check of the budget, in fours, rounded up. Eight bytes there select it. */
typedef struct { uint8_t half, stretch; } rr_region_place;
extern const rr_region_place rr_region_places[];
extern const int rr_region_place_count;

#define RR static inline __attribute__((always_inline, unused))

/* The bank of an operand, 0 when it is the machine's: the operand is then at the bank plus its address. */
RR uintptr_t rr_read1(const rr_region *k, uint32_t a) { return k->read[a >> 19]; }
RR uintptr_t rr_write1(const rr_region *k, uint32_t a) { return k->write[a >> 19]; }
/* A long word that is even and does not begin in the last word of its 512 KiB, in one comparison: half its place, the odd bit on top. */
RR int rr_long(uint32_t a) { const uint32_t x = a << 13; return (x >> 14 | x << 18) < 0x3ffff; }
RR uintptr_t rr_read2(const rr_region *k, uint32_t a) { return a & 1 ? 0 : k->read[a >> 19]; }
RR uintptr_t rr_read4(const rr_region *k, uint32_t a) { return rr_long(a) ? k->read[a >> 19] : 0; }
RR uintptr_t rr_read_run(const rr_region *k, uint32_t a, uint32_t size) { return a & 1 || (a & 0x7ffff) > 0x80000 - size ? 0 : k->read[a >> 19]; }
RR uintptr_t rr_write2(const rr_region *k, uint32_t a) { return a & 1 ? 0 : k->write[a >> 19]; }
RR uintptr_t rr_write4(const rr_region *k, uint32_t a) { return rr_long(a) ? k->write[a >> 19] : 0; }
RR uintptr_t rr_write_run(const rr_region *k, uint32_t a, uint32_t size) { return a & 1 || (a & 0x7ffff) > 0x80000 - size ? 0 : k->write[a >> 19]; }
#define RR_READ(p, a, at, bank) const uintptr_t b##p = bank; if (!b##p) LEAVE(at); const uint8_t *const p = (const uint8_t *)(b##p + a)
#define RR_WRITE(p, a, at, bank) const uintptr_t b##p = bank; if (!b##p) LEAVE(at); uint8_t *const p = (uint8_t *)(b##p + a)
RR int rr_read_wait(const rr_region *k, uint32_t a) { return k->read_wait[a >> 19]; }        /* after rr_read*: below 16 */

RR uint32_t rr_get1(const uint8_t *p) { return *p; }
RR uint32_t rr_get2(const uint8_t *p) { uint16_t v; memcpy(&v, p, 2); return __builtin_bswap16(v); }
RR uint32_t rr_get4(const uint8_t *p) { uint32_t v; memcpy(&v, p, 4); return __builtin_bswap32(v); }

#ifdef RR_CDI_CHECK
void rr_region_note(uint8_t *p, int size);
#else
#define rr_region_note(p, size) ((void)0)
#endif
RR void rr_put1(uint8_t *p, uint32_t v) { rr_region_note(p, 1); *p = (uint8_t)v; }
RR void rr_put2(uint8_t *p, uint32_t v) { const uint16_t b = __builtin_bswap16((uint16_t)v); rr_region_note(p, 2); memcpy(p, &b, 2); }
RR void rr_put4(uint8_t *p, uint32_t v) { const uint32_t b = __builtin_bswap32(v); rr_region_note(p, 4); memcpy(p, &b, 4); }

/* Did a store of `size` bytes touch the region's own code, of `length` bytes? */
RR int rr_own(const rr_region *k, const uint8_t *p, size_t size, size_t length) { return (size_t)(p + size - 1 - k->code) < length + size - 1; }

typedef struct { uint32_t value, over; int carry, extend; } rr_shifted;
/* The machine's own loop: kind 0 arithmetic, 1 logical, 2 rotate with extend, 3 rotate. `over` has its sign set when a left arithmetic shift overflowed. */
static __attribute__((noinline, unused)) rr_shifted rr_shift(int kind, int left, uint32_t v, uint32_t count, int bits, int x) {
    const uint32_t mask = bits == 32 ? 0xffffffffu : (1u << bits) - 1, top = 1u << (bits - 1);
    uint32_t over = 0;
    int carry = 0, extend = x;
    for (uint32_t i = 0; i < count; i++) {
        if (left) {
            carry = (v & top) != 0;
            const uint32_t next = (v << 1 | (kind == 2 ? (uint32_t)extend : kind == 3 ? (uint32_t)carry : 0)) & mask;
            if (!kind && (next ^ v) & top) over = 0x80000000u;
            v = next;
        } else {
            carry = (int)(v & 1);
            v = v >> 1 | (kind == 0 ? v & top : kind == 2 ? (extend ? top : 0) : kind == 3 ? (carry ? top : 0) : 0);
        }
        if (kind != 3) extend = carry;
    }
    const rr_shifted out = {v, over, count ? carry : kind == 2 && x, count && kind != 3 ? extend : x};
    return out;
}

/* The registers stay in the machine's structure: a region is left at so many places that moving them costs more than it saves. The flags are locals: N is the sign
 * of nn, Z is !zz, V the sign of vv, C and X are 0 or 1. `u` is what was spent, less the budget: negative while there is time. `to` is where the code goes on, from `base`. */
#define d0 c->d[0]
#define d1 c->d[1]
#define d2 c->d[2]
#define d3 c->d[3]
#define d4 c->d[4]
#define d5 c->d[5]
#define d6 c->d[6]
#define d7 c->d[7]
#define a0 c->a[0]
#define a1 c->a[1]
#define a2 c->a[2]
#define a3 c->a[3]
#define a4 c->a[4]
#define a5 c->a[5]
#define a6 c->a[6]
#define a7 c->a[7]
#define RR_ENTER \
    m68k *const c = k->c; \
    const int fw = k->fetch_wait, ww = k->write_wait; \
    int u = -k->budget, C = c->sr & 1, X = c->sr >> 4 & 1; \
    uint32_t to, nn = (uint32_t)c->sr << 28, zz = ~(uint32_t)c->sr & 4, vv = (uint32_t)c->sr << 30;
#define RR_OUT \
    c->sr = (uint16_t)((c->sr & 0xff00u) | nn >> 31 << 3 | (uint32_t)!zz << 2 | vv >> 31 << 1 | (uint32_t)C | (uint32_t)X << 4); \
    c->pc = base + to; k->spent = u + k->budget; (void)ww;
#define LEAVE(at) do { to = at; goto out; } while (0)

#endif
