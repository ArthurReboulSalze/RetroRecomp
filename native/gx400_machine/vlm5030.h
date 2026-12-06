/* Sanyo VLM5030: a speech synthesiser, a ten-stage lattice filter fed by frames of six bytes. One sample a call (the chip's clock divided by 440).
 *
 * Adapted from MAME's src/devices/sound/vlm5030.cpp (BSD-3-Clause, copyright-holders: Tatsuyuki Satoh) at the revision of the GX400 catalogue; see
 * licenses/konami-gx400.md. Two things are our own: the noise of the unvoiced frames comes from a shift register of the chip's state, where MAME asks its
 * machine for a random bit, and the filter's words are held below 2^20, a size no speech reaches and the state can promise. */
#ifndef RR_VLM5030_H
#define RR_VLM5030_H
#include <stddef.h>
#include <stdint.h>

#define VLM5030_STATE_BYTES 154u
typedef struct {
    const uint8_t *rom; uint32_t mask;          /* board: the speech memory and its size minus one */
    uint16_t address, vcu_high;
    uint8_t busy, st, vcu, rst, latch, parameter, phase, interpolation, samples, pitch_count;
    uint32_t noise;
    int16_t old_energy, old_pitch, old_k[10], new_energy, new_pitch, new_k[10], target_energy, target_pitch, target_k[10];
    int16_t energy, pitch, k[10];
    int32_t x[10];
} vlm5030;

void vlm5030_init(vlm5030 *chip, const uint8_t *rom, size_t bytes);     /* bytes: a power of two, 0: no chip */
void vlm5030_data_write(vlm5030 *chip, uint8_t value);
void vlm5030_set_rst(vlm5030 *chip, int level);
void vlm5030_set_st(vlm5030 *chip, int level);
static inline int vlm5030_busy(const vlm5030 *chip) { return chip->busy; }
int32_t vlm5030_sample(vlm5030 *chip);                                  /* -512 to 511 */
void vlm5030_state_get(const vlm5030 *chip, uint8_t *out);
int vlm5030_state_set(vlm5030 *chip, const uint8_t *in);                /* 0: not one of ours, nothing changed */
#endif
