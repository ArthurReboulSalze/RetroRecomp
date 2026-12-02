/* Konami 054000: it says whether two rectangles touch.
 *
 * Adapted from MAME's src/mame/konami/k054000.cpp (BSD-3-Clause, copyright-holders: David Haywood, Angelo Salese) at the revision of the Konami catalogue; see
 * licenses/konami-machine.md. */
#ifndef RR_KONAMI_K054000_H
#define RR_KONAMI_K054000_H
#include <stdint.h>
typedef struct { uint8_t regs[32]; } k054000;                   /* the whole state: the written registers */
void k054000_reset(k054000 *chip);
void k054000_write(k054000 *chip, unsigned offset, uint8_t value);
uint8_t k054000_read(const k054000 *chip, unsigned offset);     /* 18: 0 when they touch, 1 when they do not */
#endif
