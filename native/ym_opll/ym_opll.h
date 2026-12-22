/* YM2413 (OPLL) over ymfm (BSD-3-Clause, Aaron Giles), pinned in retrorecomp/ym_opll.py. MIT, Retro-Recomp.
 *
 * The chip has no status, no timer and no interrupt, and knows nothing of the machine: the board takes its samples, one every 72 clocks of the chip, up to the clock
 * of an access before the access. The MSX plays its FM-PAC on emu2413, another model of the same chip, which stays as it is. */
#ifndef YM_OPLL_H
#define YM_OPLL_H
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
#define YM_OPLL_CLOCKS_PER_SAMPLE 72
typedef struct ym_opll ym_opll;
ym_opll *ym_opll_create(void);                                          /* NULL without memory */
void ym_opll_destroy(ym_opll *chip);
void ym_opll_reset(ym_opll *chip);                                      /* to the very state ym_opll_create gives */
void ym_opll_write(ym_opll *chip, unsigned offset, uint8_t data);       /* 0 address, 1 data */
void ym_opll_generate(ym_opll *chip, int32_t *melody, int32_t *rhythm); /* one sample of its two outputs, about -32768 to 32767 each */
/* The same bytes on every system; a constant size; nothing is allocated after the first save. */
size_t ym_opll_state_bytes(ym_opll *chip);
void ym_opll_state_get(ym_opll *chip, uint8_t *block);
int ym_opll_state_set(ym_opll *chip, const uint8_t *block, size_t bytes);          /* 0: refused, nothing changed */
#ifdef __cplusplus
}
#endif
#endif
