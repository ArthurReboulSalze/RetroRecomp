/* Sega 315-5218 PCM chip (« SegaPCM »), adapted from MAME's src/devices/sound/segapcm.cpp (license:BSD-3-Clause, copyright-holders: Hiromitsu Shioya,
 * Olivier Galibert; licenses/sega-xboard.md). Shared by the machines that have it (X Board, Y Board).
 *
 * Sixteen voices of 8-bit samples in a ROM the board holds. One stereo sample is 128 clocks of the chip. The chip knows nothing of the machine: the board
 * takes the samples up to the clock of an access before the access (reads too: the current address moves). Nothing is allocated; a saved state is the
 * same bytes on every system. */
#ifndef SEGAPCM_H
#define SEGAPCM_H
#include <stddef.h>
#include <stdint.h>

#define SEGAPCM_CLOCKS_PER_SAMPLE 128
#define SEGAPCM_VOICES 16
#define SEGAPCM_STATE_BYTES (4u + 16u * 12u + 256u)
/* How a voice's control bits become ROM address lines. */
enum { SEGAPCM_BANK_256 = 11, SEGAPCM_BANK_512 = 12, SEGAPCM_BANK_12M = 13 };
enum { SEGAPCM_MASK_7 = 0x70, SEGAPCM_MASK_F = 0xf0, SEGAPCM_MASK_F8 = 0xf8 };

typedef struct {
    uint32_t address;                       /* 16.8 bits */
    uint16_t loop;
    uint8_t end, step, left, right, control;
} segapcm_voice;
typedef struct {
    /* The board's, never saved here. */
    const uint8_t *rom;
    size_t rom_bytes;                       /* a power of two: higher address lines are ignored */
    unsigned bank_shift, bank_mask;
    segapcm_voice voice[SEGAPCM_VOICES];
    uint8_t ram[256];                       /* the registers nothing uses keep what is written */
} segapcm;

void segapcm_init(segapcm *chip, const uint8_t *rom, size_t rom_bytes, unsigned bank_shift, unsigned bank_mask);        /* power-on: every register FF */
uint8_t segapcm_read(const segapcm *chip, uint8_t reg);
void segapcm_write(segapcm *chip, uint8_t reg, uint8_t data);
/* One stereo sample: the sum of the voices, -16 x 128 x 127 to 16 x 127 x 127. Full scale of one output is 32768 in MAME's mixer, so a sum can be over it. */
void segapcm_generate(segapcm *chip, int32_t *left, int32_t *right);
void segapcm_state_get(const segapcm *chip, uint8_t *block);          /* SEGAPCM_STATE_BYTES */
int segapcm_state_set(segapcm *chip, const uint8_t *block);           /* 0: refused, nothing changed */
#endif
