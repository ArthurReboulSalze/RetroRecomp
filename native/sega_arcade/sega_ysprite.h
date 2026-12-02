/* The zoomed sprites of the Sega Y Board and the rotation of the picture they make, adapted from MAME's src/mame/sega/sega16sp.cpp and segaic16.cpp
 * (license:BSD-3-Clause, copyright-holders: Aaron Giles; licenses/sega-yboard.md).
 *
 * The sprites are drawn in a plane of 512 x 512 pixels, in the order of a linked list, each line cut by two limits of the rotation RAM. The plane is then
 * read along a slanted line for each line of the screen. The processor writes one rotation RAM while the chips use the other: a READ of the control
 * address exchanges them. */
#ifndef SEGA_YSPRITE_H
#define SEGA_YSPRITE_H
#include <stddef.h>
#include <stdint.h>

#define SEGA_YSPRITE_WORDS 0x8000
#define SEGA_YSPRITE_PLANE 512
#define SEGA_YSPRITE_NONE 0xffffu                             /* no sprite on this pixel of the plane */
#define SEGA_ROTATE_WORDS 0x400

typedef struct {
    const uint8_t *rom;                                       /* the board's: big-endian 64-bit words, sixteen pixels each */
    size_t rom_bytes;                                         /* banks of 80000h bytes */
    /* Saved by the board with its RAMs. */
    uint16_t ram[SEGA_YSPRITE_WORDS], rotate[SEGA_ROTATE_WORDS], shown[SEGA_ROTATE_WORDS];
    uint16_t plane[SEGA_YSPRITE_PLANE][SEGA_YSPRITE_PLANE];   /* derived: what the last drawing left */
} sega_ysprite;

void sega_ysprite_init(sega_ysprite *sprites);                /* power-on; the board's fields are kept */
void sega_ysprite_exchange(sega_ysprite *sprites);            /* a read of the rotation control */
/* The whole plane. A pixel: bits 15-13 colour, 12-9 priority, 8-0 the colour the sprite's table gives. */
void sega_ysprite_draw(sega_ysprite *sprites);
/* One line of the screen, `width` pixels from the left edge: the palette number (1000h and up for a sprite, the line of the plane elsewhere) and the
 * priority the other sprites are compared with (bit 0 set, bits 4-1 the sprite's priority, bits 7-5 its colour; FF elsewhere). */
void sega_ysprite_rotated_line(const sega_ysprite *sprites, int y, int width, uint16_t *numbers, uint8_t *priority);
#endif
