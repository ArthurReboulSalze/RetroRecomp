/* A digest of a large block (a picture, a RAM, a machine's state) for the comparisons of one run against another: the reference, the
 * native game, the packed copy, the seats of a match. Original Retro-Recomp code, MIT.
 *
 * Four lanes of 64-bit words, each a multiply and an xor-shift, then the lanes and the length folded in; byte by byte it was most of a
 * validation run. The bytes are read as words in the host's byte order, so the value is the same on every little-endian host (all the
 * hosts we build for). It is never stored for another version to compare, and it is not a checksum of a file: those keep their own.
 *
 * The Atari ST's session keeps the same text as a function of its own (atarist_session.c, `wide`): that file is part of its engine identity,
 * so an edit that changes no value would put its qualified paths back to waiting. It moves here with the next change of that file. */
#ifndef RR_WIDE_DIGEST_H
#define RR_WIDE_DIGEST_H

#include <stddef.h>
#include <stdint.h>
#include <string.h>

static inline uint64_t rr_wide_digest(uint64_t h, const void *data, size_t size) {
    const uint8_t *p = (const uint8_t *)data;
    const uint64_t k = 0x9e3779b97f4a7c15ull;
    uint64_t a = h, b = h ^ 0x243f6a8885a308d3ull, c = h ^ 0x13198a2e03707344ull, d = h ^ 0xa4093822299f31d0ull, w[4];
    size_t n = size;
    while (n >= 32) {
        memcpy(w, p, 32);
        a = (a ^ w[0]) * k; a ^= a >> 29;
        b = (b ^ w[1]) * k; b ^= b >> 29;
        c = (c ^ w[2]) * k; c ^= c >> 29;
        d = (d ^ w[3]) * k; d ^= d >> 29;
        p += 32; n -= 32;
    }
    h = a + (b << 1) + (c << 2) + (d << 3);
    while (n >= 8) { uint64_t v; memcpy(&v, p, 8); h = (h ^ v) * k; h ^= h >> 29; p += 8; n -= 8; }
    while (n) { h = (h ^ *p++) * 0x100000001b3ull; n--; }
    h ^= (uint64_t)size * k;
    h ^= h >> 32; h *= k; h ^= h >> 29;
    return h;
}

#endif
