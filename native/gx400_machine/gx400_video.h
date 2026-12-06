/* The picture of Konami's GX400 family of boards: two tilemaps and zoomed sprites whose shapes are in RAM.
 *
 * Adapted from MAME's src/mame/konami/nemesis_v.cpp (BSD-3-Clause, copyright-holders: Bryan McPhail) at the revision of the GX400 catalogue; a zoomed shape is drawn
 * as src/emu/drawgfxt.ipp does (BSD-3-Clause, Nicola Salmoria, Aaron Giles), the scrolling is src/emu/tilemap.cpp's (BSD-3-Clause, Aaron Giles); see
 * licenses/konami-gx400.md. */
#ifndef RR_GX400_VIDEO_H
#define RR_GX400_VIDEO_H
#include <stdint.h>

enum { GX400_WIDTH = 256, GX400_HEIGHT = 224, GX400_TOP = 16 };

/* The RAMs as the 68000 sees them, the high byte of a word first. */
typedef struct {
    const uint8_t *code[2], *color[2];          /* 4 KiB each: 64 x 32 tiles */
    const uint8_t *scroll_x[2], *scroll_y[2];   /* a line's word and its ninth bit 256 words later; a column's word */
    const uint8_t *shapes;                      /* 64 KiB, two pixels a byte */
    const uint8_t *sprites;                     /* 4 KiB, 16 bytes a sprite */
    int flip_x, flip_y;
} gx400_video;

/* The whole picture, GX400_WIDTH x GX400_HEIGHT numbers of the palette. */
void gx400_draw(const gx400_video *video, uint16_t *picture);
#endif
