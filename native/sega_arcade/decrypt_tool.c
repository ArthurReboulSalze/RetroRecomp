/* The decryption command of a conversion (retrorecomp/sega_decrypt.py), never part of a game. MIT, Retro-Recomp.
 *
 *   sega_decrypt fd1094 <rom bytes>     stdout: one byte, the number of images; for each, one byte that says whether the program can ask for its state and one byte with that
 *                                       state (0 otherwise); then the images, in that order.
 *   sega_decrypt fd1089a|fd1089b|mc8123 <rom bytes> [address]     stdout: the image the processor executes, then the one it reads as data. `address`: where an FD1089 reads it (0).
 * stdin: the key file (8,192 bytes), then the ROM. The key comes by the pipe and nothing is written: no key file is ever made in a build folder.
 *
 * The first image of an FD1094 is the state after a reset, the second the interrupts'. The others are closed by search: the program changes the state with
 * CMPI.L #xxyyFFFF,D0, so each image, and the ROM itself (code a game copies to its RAM), is read for 0C80 00yy FFFF until no new state appears. */
#include "fd1089.h"
#include "fd1094.h"
#include "mc8123.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

enum { MOST = 64 };
typedef struct { uint8_t state, asked; uint8_t *image; } Image;
static Image images[MOST];
static int count;

static int find(uint8_t state) { for (int n = 0; n < count; ++n) if (images[n].state == state) return n; return -1; }
static int add(uint8_t state, uint8_t asked, const uint8_t *key, const uint8_t *rom, size_t bytes)
{
    if (count == MOST || !(images[count].image = malloc(bytes))) return 0;
    images[count].state = state; images[count].asked = asked;
    fd1094_decrypt(key, state, 0, rom, bytes, images[count].image);
    ++count;
    return 1;
}

static int fd1094(const uint8_t *key, const uint8_t *rom, size_t bytes)
{
    /* The interrupt state is its own image even when its number is also 0: the runtime names images by their place. */
    if (!add(0, 1, key, rom, bytes) || !add(key[0], 0, key, rom, bytes)) return 3;
    for (int n = -1; n < count; ++n)
        for (size_t at = 0; at + 6 <= bytes; at += 2) {
            const uint8_t *p = (n < 0 ? rom : images[n].image) + at;
            if (p[0] != 0x0c || p[1] != 0x80 || p[2] > 1 || p[4] != 0xff || p[5] != 0xff) continue;       /* 00yy and 01yy choose state yy; 02 and 03 only the interrupt mode */
            const int known = find(p[3]);
            if (known >= 0) images[known].asked = 1;
            else if (!add(p[3], 1, key, rom, bytes)) return 3;
        }
    putchar(count);
    for (int n = 0; n < count; ++n) { putchar(images[n].asked); putchar(images[n].asked ? images[n].state : 0); }
    for (int n = 0; n < count; ++n) if (fwrite(images[n].image, 1, bytes, stdout) != bytes) return 4;
    return fflush(stdout) ? 4 : 0;
}

enum { KEY = 8192 };
static int two_images(const char *kind, const uint8_t *key, uint32_t address, const uint8_t *rom, size_t bytes)
{
    uint8_t *opcodes = malloc(bytes), *data = malloc(bytes);
    if (!opcodes || !data) return 3;
    if (!strcmp(kind, "fd1089a") || !strcmp(kind, "fd1089b")) fd1089_decrypt(key, kind[6] == 'b', address, rom, bytes, opcodes, data);
    else if (!strcmp(kind, "mc8123") && bytes <= 0xc000) mc8123_decrypt(key, rom, bytes, opcodes, data);
    else return 2;
    return fwrite(opcodes, 1, bytes, stdout) != bytes || fwrite(data, 1, bytes, stdout) != bytes || fflush(stdout) ? 4 : 0;
}

int main(int argc, char **argv)
{
#ifdef _WIN32
    _setmode(_fileno(stdin), _O_BINARY);
    _setmode(_fileno(stdout), _O_BINARY);
#endif
    const unsigned long bytes = argc == 3 || argc == 4 ? strtoul(argv[2], NULL, 10) : 0;
    if (!bytes || bytes > 0x200000 || bytes & 1) return 2;
    uint8_t *given = malloc(KEY + bytes);
    if (!given || fread(given, 1, KEY + bytes, stdin) != KEY + bytes || fgetc(stdin) != EOF) return 2;
    return !strcmp(argv[1], "fd1094") ? fd1094(given, given + KEY, bytes) : two_images(argv[1], given, argc == 4 ? (uint32_t)strtoul(argv[3], NULL, 10) : 0, given + KEY, bytes);
}
