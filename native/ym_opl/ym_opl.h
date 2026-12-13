/* YM3812 (OPL2) over ymfm (BSD-3-Clause, Aaron Giles), pinned in retrorecomp/ym_opl.py. MIT, Retro-Recomp.
 *
 * The chip knows nothing of the machine. The board keeps the time, in clocks of the chip (`now`); one sample is 72 clocks and the two timers run on the clock itself, so the
 * board takes the samples up to the clock of an access before the access. The interrupt is a status bit alone: no board that uses this module wires it. */
#ifndef YM_OPL_H
#define YM_OPL_H
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
#define YM_OPL_CLOCKS_PER_SAMPLE 72
typedef struct ym_opl ym_opl;
ym_opl *ym_opl_create(void);                                            /* NULL without memory */
void ym_opl_destroy(ym_opl *chip);
void ym_opl_reset(ym_opl *chip);
uint8_t ym_opl_read(ym_opl *chip, unsigned offset, uint64_t now);       /* 0: the status */
void ym_opl_write(ym_opl *chip, unsigned offset, uint8_t data, uint64_t now);      /* 0 address, 1 data */
int32_t ym_opl_generate(ym_opl *chip);                                  /* one sample, about -32768 to 32767 */
/* The same bytes on every system; a constant size; nothing is allocated after the first save. */
size_t ym_opl_state_bytes(ym_opl *chip);
void ym_opl_state_get(ym_opl *chip, uint8_t *block);
int ym_opl_state_set(ym_opl *chip, const uint8_t *block, size_t bytes); /* 0: refused, nothing changed */
#ifdef __cplusplus
}
#endif
#endif
