/* NEC MC-8123, the encrypted Z80 of some Sega sound boards: the decryption of its program. Adapted from MAME's src/devices/cpu/z80/mc8123.cpp
 * (license:BSD-3-Clause, copyright-holders:Nicola Salmoria, David Widel; licenses/sega-arcade.md).
 *
 * Used at the conversion only, on the key file of the player's own romset: no key is in this project, in a game or in a report. The opcodes (M1 fetches) and the
 * other reads are encrypted by two related rules: a program becomes one image of each. */
#ifndef SEGA_MC8123_H
#define SEGA_MC8123_H
#include <stddef.h>
#include <stdint.h>
#define MC8123_KEY_BYTES 8192u
/* `bytes` bytes from Z80 address 0, at most 49152: the banks above hold no program on these boards. `rom` may be `data`, never `opcodes`. */
void mc8123_decrypt(const uint8_t key[MC8123_KEY_BYTES], const uint8_t *rom, size_t bytes, uint8_t *opcodes, uint8_t *data);
#endif
