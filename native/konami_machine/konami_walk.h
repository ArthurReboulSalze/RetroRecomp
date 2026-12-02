/* One walk that writes and reads the fields of a quick state: a fixed order, little-endian, never a raw structure. What the Konami and the GX400 boards share of
 * it, with the 007232's part. MIT, Retro-Recomp. */
#ifndef RR_KONAMI_WALK_H
#define RR_KONAMI_WALK_H
#include "k007232.h"
#include <stdint.h>
#include <string.h>

typedef struct { uint8_t *at; int loading; } walk;

static inline uint64_t take(walk *w, unsigned bytes) { uint64_t value = 0; for (unsigned n = 0; n < bytes; n++) value |= (uint64_t)*w->at++ << (8 * n); return value; }
static inline void give(walk *w, uint64_t value, unsigned bytes) { for (unsigned n = 0; n < bytes; n++) *w->at++ = (uint8_t)(value >> (8 * n)); }
static inline void block(walk *w, uint8_t *bytes, size_t size)
{
    if (w->loading) memcpy(bytes, w->at, size); else memcpy(w->at, bytes, size);
    w->at += size;
}
#define FIELD(x, bytes) do { if (w->loading) (x) = take(w, bytes); else give(w, (uint64_t)(x), bytes); } while (0)

enum { WALK_K007232_BYTES = 2 * 29 + 16 };
static inline void walk_k007232(walk *w, k007232 *chip)
{
    for (int n = 0; n < 2; n++) {
        k007232_voice *v = &chip->voice[n];
        FIELD(v->volume[0], 4); FIELD(v->volume[1], 4); FIELD(v->address, 4); FIELD(v->start, 4); FIELD(v->step, 4); FIELD(v->bank, 4);
        FIELD(v->counter, 4); FIELD(v->playing, 1);
    }
    block(w, chip->registers, 16);
}

/* What the chip's code relies on; every other value is one the game could have written. `banks`: how many of 128 KiB the board can choose. */
static inline int plausible_k007232(const k007232 *chip, unsigned banks)
{
    for (int n = 0; n < 2; n++) {
        const k007232_voice *v = &chip->voice[n];
        if (v->step > 0xfff || v->start > 0x1ffff || v->address > 0x20000 || v->bank & 0x1ffff || v->bank >> 17 >= banks || v->playing > 1 || v->counter > 0x1000 || v->counter < -32) return 0;
        if (v->volume[0] < 0 || v->volume[0] > 255 || v->volume[1] < 0 || v->volume[1] > 255) return 0;
    }
    return 1;
}
#endif
