/* Ricoh RF5C68 PCM chip (and the clones of the Sega arcade boards), adapted from MAME's src/devices/sound/rf5c68.cpp (license:BSD-3-Clause,
 * copyright-holders: Olivier Galibert, Aaron Giles; licenses/sega-arcade.md). Shared by the machines that have it.
 *
 * Eight channels of samples in 64 KiB of RAM the object holds. One output sample is 384 clocks of the chip. The chip knows nothing of the machine: the board takes
 * the samples up to the clock of a write before the write (rf5c68_generate), registers and RAM alike. A plain structure without pointers:
 * a saved state is its bytes through rf5c68_state_get, the same on every system, and nothing is allocated. */
#ifndef RF5C68_H
#define RF5C68_H
#include <stddef.h>
#include <stdint.h>

#define RF5C68_CLOCKS_PER_SAMPLE 384
#define RF5C68_RAM_BYTES 0x10000u
#define RF5C68_STATE_BYTES (4u + 8u * 14u + 4u + RF5C68_RAM_BYTES)

typedef struct {
    uint32_t address;                       /* sample address x 2048 */
    uint16_t step, loop;
    uint8_t enable, envelope, pan, start;
} rf5c68_channel;
typedef struct {
    rf5c68_channel channel[8];
    uint16_t memory_bank;                   /* the 4 KiB the window shows, as an address */
    uint8_t channel_bank, enable;
    uint8_t ram[RF5C68_RAM_BYTES];
} rf5c68;

void rf5c68_init(rf5c68 *chip);                                      /* power-on: everything zero, the RAM included */
void rf5c68_write(rf5c68 *chip, unsigned reg, uint8_t data);         /* 0 to 8; the mirrors are the board's */
uint8_t rf5c68_memory_read(const rf5c68 *chip, unsigned offset);     /* the 4 KiB window */
void rf5c68_memory_write(rf5c68 *chip, unsigned offset, uint8_t data);
/* One stereo sample, -32768 to 32767 (ten bits, the six low ones are 0). */
void rf5c68_generate(rf5c68 *chip, int32_t *left, int32_t *right);
void rf5c68_state_get(const rf5c68 *chip, uint8_t *block);           /* RF5C68_STATE_BYTES */
int rf5c68_state_set(rf5c68 *chip, const uint8_t *block);            /* 0: refused, nothing changed */
#endif
