/* Konami 054539: eight voices of 8-bit, 16-bit or 4-bit DPCM samples with a pan and a reverb, 48,000 samples a second from 18.432 MHz.
 *
 * Adapted from MAME's src/devices/sound/k054539.cpp (BSD-3-Clause, copyright-holders: Olivier Galibert) at the revision of the Konami catalogue; see
 * licenses/konami-machine.md. Its timer output is left out: no board here wires it. */
#ifndef RR_KONAMI_K054539_H
#define RR_KONAMI_K054539_H
#include <stddef.h>
#include <stdint.h>
#include "konami_walk.h"

typedef struct { uint32_t pos; int32_t pfrac, val, pval; } k054539_voice;
typedef struct {
    uint8_t regs[0x230], latch[8][3];
    k054539_voice voice[8];
    int16_t reverb[0x4000];                     /* the chip's RAM */
    uint32_t reverb_at, pointer;
    uint8_t bank;
    const uint8_t *rom; size_t rom_size;        /* board; a power of two */
} k054539;

void k054539_init(k054539 *chip, const uint8_t *rom, size_t rom_size);
uint8_t k054539_read(k054539 *chip, unsigned offset);
void k054539_write(k054539 *chip, unsigned offset, uint8_t value);     /* the board makes the samples due before */
void k054539_sample(k054539 *chip, int32_t out[2]);                     /* full scale 32768, not cut */

/* Its part of a quick state, and its RAM with the memories; `plausible`: what its code relies on. */
enum { K054539_STATE_BYTES = 0x230 + 24 + 8 * 16 + 9, K054539_MEMORY_BYTES = 0x8000 };
void k054539_walk(k054539 *chip, walk *w);
void k054539_walk_memories(k054539 *chip, walk *w);
int k054539_plausible(const k054539 *chip);
#endif
