/* Hitachi FD1094, the encrypted 68000 of Sega's boards: the decryption of its instruction words. Adapted from MAME's src/mame/sega/fd1094.cpp
 * (license:BSD-3-Clause, copyright-holders:Nicola Salmoria, Andreas Naive, Charles MacDonald; licenses/sega-arcade.md).
 *
 * Used at the conversion only, on the key file of the player's own romset: no key is in this project, in a game or in a report. The chip keeps a state of eight
 * bits that chooses how a word reads, so a ROM has one image of instruction words per state; data reads are the ROM as it is. */
#ifndef SEGA_FD1094_H
#define SEGA_FD1094_H
#include <stddef.h>
#include <stdint.h>
#define FD1094_KEY_BYTES 8192u
/* The instruction words of `bytes` bytes of ROM (big-endian words) that start at 68000 address `base`, read in `state`. The first four words of the address space are the
 * reset vectors, which the chip reads by a rule of their own. `rom` and `out` may be the same. */
void fd1094_decrypt(const uint8_t key[FD1094_KEY_BYTES], unsigned state, uint32_t base, const uint8_t *rom, size_t bytes, uint8_t *out);
#endif
