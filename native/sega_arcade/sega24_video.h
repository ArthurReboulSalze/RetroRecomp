/* The picture of the Sega System 24: four tilemaps in two pairs (315-5292), the sprites (315-5293) and the mixer, all of it drawn from RAM. Adapted from MAME's
 * src/mame/sega/segaic24.cpp and the screen of segas24.cpp (license:BSD-3-Clause, copyright-holders: Olivier Galibert; licenses/sega-system24.md).
 *
 * Lines are drawn as palette numbers (the colours, then as many shadows), in ranges the board chooses. MAME draws the lines above the beam when the board's timer
 * interrupt comes in its line mode, and the rest at the end of the vertical blank. One thing differs on purpose: for a part of the screen MAME paints the ordinary tilemaps
 * over the whole picture, the parts already drawn included; here a part is only its own lines. */
#ifndef SEGA24_VIDEO_H
#define SEGA24_VIDEO_H
#include <stdint.h>

#define SEGA24_WIDTH 496
#define SEGA24_HEIGHT 384
#define SEGA24_COLORS 8192
#define SEGA24_BLANK 0xffffu                                  /* the mixer shows nothing */

typedef struct {
    /* Saved by the board with its RAMs: words of the host. */
    uint16_t tiles[0x8000];                                   /* four maps of 1000h, line scrolls from 4000h, the scrolls at 5000h, the two masks at 6000h and 6800h */
    uint16_t chars[0x10000];                                  /* 1000h tiles of 8 x 8, four bits a pixel */
    uint16_t sprites[0x20000];                                /* the list, the colours and the pixels */
    uint16_t mixer[16];                                       /* 0 to 11 the level of each layer, 13 bit 0 the blanking */
    uint16_t pixels[SEGA24_HEIGHT][SEGA24_WIDTH];             /* derived: what was drawn */
} sega24_video;

void sega24_video_init(sega24_video *video);                  /* power-on */
void sega24_draw(sega24_video *video, int first, int last);   /* lines first to last included, cut to the picture */
void sega24_palette(const uint16_t *palette_ram, uint32_t *colors);                 /* SEGA24_COLORS words; the colours (0xRRGGBB), then their shadows or highlights */
#endif
