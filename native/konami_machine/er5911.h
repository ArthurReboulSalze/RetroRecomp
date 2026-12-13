/* ER5911 serial EEPROM, 128 bytes, as the Konami boards wire it: DO and the ready line are read apart, and the lines are written together.
 *
 * Adapted from MAME's src/devices/machine/eepromser.cpp and eeprom.cpp (BSD-3-Clause, copyright-holders: Aaron Giles) at the revision of the Konami catalogue; see
 * licenses/konami-machine.md. The times of its write cycles are MAME's, counted on the clock the caller passes. */
#ifndef RR_KONAMI_ER5911_H
#define RR_KONAMI_ER5911_H
#include <stddef.h>
#include <stdint.h>
#include "konami_walk.h"
#define ER5911_BYTES 128
typedef struct {
    uint8_t data[ER5911_BYTES];
    uint8_t state, command, locked, cs, clk, di, bits, address;
    uint16_t accumulator;
    uint32_t shift;
    uint64_t cs_rise, ready_at;
    uint32_t khz;                           /* board: the caller's clock */
} er5911;

void er5911_reset(er5911 *chip, uint32_t khz);                  /* the contents stay */
/* Bits 0 to 2: DI, CS, CLK, taken in that order. */
void er5911_write(er5911 *chip, unsigned lines, uint64_t now);
unsigned er5911_read(const er5911 *chip, uint64_t now);         /* bit 0: DO; bit 1: ready */

/* Its part of a quick state, its contents included; `load`: a blank chip, or the starting contents of the romset. */
enum { ER5911_STATE_BYTES = ER5911_BYTES + 8 + 2 + 4 + 16 };
void er5911_load(er5911 *chip, const uint8_t *contents, size_t size);
void er5911_walk(er5911 *chip, walk *w);
int er5911_plausible(const er5911 *chip);
#endif
