/* What a raw Mode 1 sector holds beside its 2,048 bytes of data, made again from them and from its place on the disc (ECMA-130): the sync, the address, the
 * mode, the EDC, eight zeros and the P and Q parity. The disc pack leaves these 304 bytes out of a compressed block when they are exactly this (native/disc_pack.c
 * writes them back, the converter's encoder checks them first). Retro-Recomp's own code, MIT. */
#include "disc_pack.h"

#include <string.h>

static uint8_t forward[256], backward[256];
static uint32_t edc[256];

static void tables(void)
{
    for (uint32_t i = 256; i--;) {                  /* edc[1], which says the tables are made, comes last but one */
        uint32_t v = i;
        const uint32_t twice = i << 1 ^ (i & 0x80 ? 0x11d : 0);
        for (int bit = 0; bit < 8; bit++) v = v >> 1 ^ (v & 1 ? 0xd8018001u : 0);
        forward[i] = (uint8_t)twice;
        backward[i ^ (twice & 255)] = (uint8_t)i;
        edc[i] = v;
    }
}

/* `majors` codewords of `minors` bytes over the bytes from 12, as pairs of interleaved bytes: the Reed-Solomon code of GF(2^8) with 0x11d, two parity bytes each. */
static void parity(uint8_t *raw, uint32_t majors, uint32_t minors, uint32_t step, uint32_t next, uint8_t *out)
{
    const uint32_t size = majors * minors;
    for (uint32_t major = 0; major < majors; major++) {
        uint32_t at = (major >> 1) * step + (major & 1);
        uint8_t a = 0, b = 0;
        for (uint32_t minor = 0; minor < minors; minor++) {
            const uint8_t value = raw[12 + at];
            at += next;
            if (at >= size) at -= size;
            a = forward[a ^ value];
            b ^= value;
        }
        a = backward[forward[a] ^ b];
        out[major] = a;
        out[major + majors] = a ^ b;
    }
}

void rr_disc_pack_mode1(uint8_t raw[2352], int32_t sector)
{
    if (!edc[1]) tables();
    const uint32_t at = (uint32_t)(sector + 150), part[3] = {at / 4500, at / 75 % 60, at % 75};
    raw[0] = raw[11] = 0;
    memset(raw + 1, 0xff, 10);
    for (int i = 0; i < 3; i++) raw[12 + i] = (uint8_t)(part[i] / 10 << 4 | part[i] % 10);
    raw[15] = 1;
    uint32_t v = 0;
    for (int i = 0; i < 2064; i++) v = v >> 8 ^ edc[(v ^ raw[i]) & 255];
    for (int i = 0; i < 4; i++) raw[2064 + i] = (uint8_t)(v >> 8 * i);
    memset(raw + 2068, 0, 8);
    parity(raw, 86, 24, 2, 86, raw + 2076);
    parity(raw, 52, 43, 86, 88, raw + 2248);
}
