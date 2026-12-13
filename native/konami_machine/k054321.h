/* Konami 054321: the two latches from the 68000 to the Z80 and the one back, the volume and the two speakers' switches; with the boards' mute line.
 *
 * After src/devices/sound/k054321.cpp (BSD-3-Clause, copyright-holders: Olivier Galibert), at the revision of the Konami catalogue; see licenses/konami-machine.md. */
#ifndef RR_KONAMI_K054321_H
#define RR_KONAMI_K054321_H
#include "konami_walk.h"

typedef struct {
    uint8_t latch[3], volume, speakers; /* to the Z80 twice, from it; 0 to 64; bit 1 the left side, bit 0 the right one */
    uint8_t muted;                      /* the board's line */
} k054321;
enum { K054321_STATE_BYTES = 6 };

void k054321_reset(k054321 *chip);                                  /* muted: the boards' output port starts at 0 */
void k054321_mute(k054321 *chip, uint8_t muted);                    /* the 68000 moves the line */
void k054321_write(k054321 *chip, unsigned reg, uint8_t value);     /* the registers on the 68000's side */
void k054321_master(const k054321 *chip, int64_t mixed[2]);         /* the volume and the mute line, on the mixed sound (16.16) */
void k054321_walk(k054321 *chip, walk *w);
int k054321_plausible(const k054321 *chip);
#endif
