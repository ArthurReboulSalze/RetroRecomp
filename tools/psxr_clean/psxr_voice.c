/* Test of rr_voice_address.h: exits with 0 when all is right, prints what is wrong. */
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "psxr_voice.h"

#define MEMORY_BYTES (512u * 1024u)
#define BLOCK_BYTES 16u
#define SAMPLE_BLOCKS 3u

static uint8_t memory[MEMORY_BYTES];
static unsigned failures;

static void wrong(const char *what, uint32_t value, uint32_t address)
{
    if (failures++ < 20u)
        printf("WRONG: %s (register %04X, address %05X)\n", what, (unsigned)value, (unsigned)address);
}

static void every_value(void)
{
    uint32_t value;
    for (value = 0; value <= 0xFFFFu; value++) {
        const uint32_t block = rr_voice_block((uint16_t)value);
        const uint32_t named = value * 8u; /* PSX-SPX: units of 8 bytes */
        if (block > MEMORY_BYTES - BLOCK_BYTES)
            wrong("the block leaves the memory", value, block);
        if (block % BLOCK_BYTES != 0u)
            wrong("not the start of a block", value, block);
        if (named < block || named - block >= BLOCK_BYTES)
            wrong("the block does not hold the byte named", value, block);
    }
}

/* An authored sample: headers 11h/12h/13h with flags 04h (start), 00h, 03h (end + repeat);
 * the data bytes, A0h and up, can never be taken for one of these headers. */
static void lay_sample(uint32_t at)
{
    static const uint8_t flags[SAMPLE_BLOCKS] = { 0x04, 0x00, 0x03 };
    uint32_t b, i;
    memset(memory, 0xEE, sizeof memory);
    for (b = 0; b < SAMPLE_BLOCKS; b++) {
        uint8_t *block = memory + at + b * BLOCK_BYTES;
        block[0] = (uint8_t)(0x11u + b);
        block[1] = flags[b];
        for (i = 2; i < BLOCK_BYTES; i++)
            block[i] = (uint8_t)(0xA0u + b * 16u + i);
    }
}

static void sample_at(uint32_t at)
{
    static const uint8_t flags[SAMPLE_BLOCKS] = { 0x04, 0x00, 0x03 };
    uint32_t b, half;
    lay_sample(at);
    for (b = 0; b < SAMPLE_BLOCKS; b++) {
        for (half = 0; half < 2u; half++) { /* even register, then odd */
            const uint32_t value = (at + b * BLOCK_BYTES) / 8u + half;
            const uint32_t block = rr_voice_block((uint16_t)value);
            if (block > MEMORY_BYTES - BLOCK_BYTES)
                wrong("the sample is read outside the memory", value, block);
            else if (memory[block] != 0x11u + b || memory[block + 1u] != flags[b])
                wrong("the header found is not the sample's", value, block);
            /* Control: from the odd address itself, data would stand for the header. */
            if (half == 1u && memory[value * 8u] == 0x11u + b)
                wrong("the authored sample cannot show the fault", value, value * 8u);
        }
    }
}

int main(void)
{
    every_value();
    sample_at(0x01000u); /* first place after the capture buffers, block of even number */
    sample_at(0x01010u); /* block of odd number */
    sample_at(MEMORY_BYTES - SAMPLE_BLOCKS * BLOCK_BYTES); /* the last blocks of the memory */
    if (failures != 0u) {
        printf("%u wrong\n", failures);
        return 1;
    }
    printf("all right: 65536 values, 3 places of the sample, even and odd registers\n");
    return 0;
}
