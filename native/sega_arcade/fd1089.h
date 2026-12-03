/* Hitachi FD1089A and FD1089B, the encrypted 68000 of Sega's older boards: the decryption of its instruction words and of its data. Adapted from MAME's
 * src/mame/sega/fd1089.cpp (license:BSD-3-Clause, copyright-holders:Nicola Salmoria, Andreas Naive, Charles MacDonald; licenses/sega-arcade.md).
 *
 * Used at the conversion only, on the key file of the player's own romset: no key is in this project, in a game or in a report. Both what the processor
 * executes and what it reads as data are encrypted, by two related rules: a ROM becomes one image of each. */
#ifndef SEGA_FD1089_H
#define SEGA_FD1089_H
#include <stddef.h>
#include <stdint.h>
#define FD1089_KEY_BYTES 8192u
/* `bytes` bytes of ROM (big-endian words) that the 68000 reads from `address`: its bits 16 to 23 choose the rule too, so a ROM that a mapper puts elsewhere reads otherwise. `variant_b`: the FD1089B. `rom` may be `data`, never `opcodes`. */
void fd1089_decrypt(const uint8_t key[FD1089_KEY_BYTES], int variant_b, uint32_t address, const uint8_t *rom, size_t bytes, uint8_t *opcodes, uint8_t *data);
#endif
