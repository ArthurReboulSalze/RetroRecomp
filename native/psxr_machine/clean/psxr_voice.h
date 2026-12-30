/* Where a voice starts to read its sample in the sound memory.
 * Written from CONTRACT.md and PSX-SPX, soundprocessingunitspu.md, "SPU ADPCM Samples". */
#ifndef RR_VOICE_ADDRESS_H
#define RR_VOICE_ADDRESS_H

#include <stdint.h>

/* Byte address of the block named by SSA (sample start) or LSAX (loop start).
 * The register counts units of 8 bytes and a sample is made of 16-byte blocks, header first:
 * bit 0 of the register only says which half of the block, so it is dropped (the odd case is
 * the contract's, PSX-SPX does not describe it).
 * 16 bits of 8-byte units are exactly the 512 KiB of the memory: no wrap is needed. */
static inline uint32_t rr_voice_block(uint16_t value)
{
    return ((uint32_t)value >> 1) * 16u;
}

#endif
