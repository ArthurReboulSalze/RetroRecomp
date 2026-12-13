/* Konami 053260: four voices of 8-bit PCM or 4-bit « KADPCM » samples with a pan, and two bytes each way between the 68000 and the Z80.
 *
 * Adapted from MAME's src/devices/sound/k053260.cpp (BSD-3-Clause, copyright-holders: Ernesto Corvi, Alex W. Jackson) at the revision of the Konami catalogue; see
 * licenses/konami-machine.md. The board gives one call a sample (the chip's clock divided by 64) and runs the SH1 output itself. */
#ifndef RR_KONAMI_K053260_H
#define RR_KONAMI_K053260_H
#include <stddef.h>
#include <stdint.h>
#include "konami_walk.h"

typedef struct {
    uint32_t position, start;
    uint16_t counter, length, pitch;
    int8_t output;
    uint8_t playing, volume, pan, loop, kadpcm, reverse;
} k053260_voice;
typedef struct {
    k053260_voice voice[4];
    uint8_t port[4], key_on, mode;
    const uint8_t *rom; size_t rom_size;        /* board; a power of two */
} k053260;

void k053260_init(k053260 *chip, const uint8_t *rom, size_t rom_size);
/* As the 68000 sees it: two bytes to read (the Z80's), two to write. */
uint8_t k053260_main_read(const k053260 *chip, unsigned offset);
void k053260_main_write(k053260 *chip, unsigned offset, uint8_t value);
/* As the Z80 sees it; the board makes the samples due before both. */
uint8_t k053260_read(k053260 *chip, unsigned offset);
void k053260_write(k053260 *chip, unsigned offset, uint8_t value);
void k053260_sample(k053260 *chip, int32_t out[2]);             /* left and right, each within 16 bits */

/* Its part of a quick state; `plausible`: what its code relies on, every other value is one the game could have written. */
enum { K053260_STATE_BYTES = 4 * 21 + 6 };
void k053260_walk(k053260 *chip, walk *w);
int k053260_plausible(const k053260 *chip);
#endif
