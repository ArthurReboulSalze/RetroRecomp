/* Konami 007232: two voices of 7-bit samples, each with a volume on two outputs.
 *
 * Adapted from MAME's src/devices/sound/k007232.cpp (BSD-3-Clause, copyright-holders: Nicola Salmoria, Hiromitsu Shioya) at the revision
 * of the Konami catalogue; see licenses/konami-machine.md. The board gives one call a sample (the chip's clock divided by 128). */
#ifndef RR_KONAMI_K007232_H
#define RR_KONAMI_K007232_H
#include <stddef.h>
#include <stdint.h>

typedef struct { int32_t volume[2]; uint32_t address, start, step, bank; int32_t counter; uint8_t playing; } k007232_voice;
typedef struct {
    k007232_voice voice[2];
    uint8_t registers[16];
    const uint8_t *rom; size_t rom_size;        /* board */
} k007232;

void k007232_init(k007232 *chip, const uint8_t *rom, size_t rom_size);
/* Returns 1 for a write to the external port (register 12): the board decides what it drives. */
int k007232_write(k007232 *chip, unsigned offset, uint8_t value);
uint8_t k007232_read(k007232 *chip, unsigned offset);          /* registers 5 and 11 start a voice */
void k007232_set_volume(k007232 *chip, int voice, int output_a, int output_b);
void k007232_set_bank(k007232 *chip, int bank_a, int bank_b);
void k007232_sample(k007232 *chip, int32_t *output_a, int32_t *output_b);       /* full scale 32768 */
#endif
