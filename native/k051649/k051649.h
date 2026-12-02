/* Konami K051649, the « SCC »: five voices that read their waveforms in a RAM of 32 signed bytes, the last two in the same one. Knows no machine.
 *
 * Adapted from MAME's src/devices/sound/k051649.cpp (BSD-3-Clause, copyright-holders: Bryan McPhail) at the revision of the GX400 catalogue; see
 * licenses/konami-gx400.md. The MSX has its own model, part of its cartridges, which stays as it is. */
#ifndef RR_K051649_H
#define RR_K051649_H
#include <stdint.h>

#define K051649_STATE_BYTES 206u
typedef struct { uint16_t frequency, clock; uint8_t counter, volume, key; int16_t sample; int8_t wave[32]; } k051649_voice;
typedef struct { k051649_voice voice[5]; uint8_t test; } k051649;

void k051649_reset(k051649 *chip);                                      /* power-on: the waveforms too */
uint8_t k051649_read(k051649 *chip, uint8_t offset);                    /* its 256 bytes, as a cartridge or a board sees them */
void k051649_write(k051649 *chip, uint8_t offset, uint8_t value);
int32_t k051649_run(k051649 *chip, int clocks);                         /* the sum of its output over so many clocks, 1,024 the full scale of one */
void k051649_state_get(const k051649 *chip, uint8_t *out);
int k051649_state_set(k051649 *chip, const uint8_t *in);                /* 0: not one of ours, nothing changed */
#endif
