/* The picture of the Sega 16-bit arcade boards: the tilemaps of the System 16B, its zoomed sprites, those of the System 16A and the palette's resistor network. Adapted from MAME's
 * src/mame/sega/segaic16.cpp, sega16sp.cpp and segas16b_v.cpp (license:BSD-3-Clause, copyright-holders: Aaron Giles; licenses/sega-arcade.md).
 *
 * Lines are drawn as palette numbers, in ranges the board chooses. MAME draws what is above the beam before a change of the display enable, of
 * the flip, of a tile bank or of the text RAM from byte E80, and the rest at the vertical blank: the board calls sega16_draw at the same
 * moments. Drawing sprites WRITES the sprite RAM (the zoom counter and the current address), as on the real board, so the ranges are part of the result.
 * The colours are those of the palette RAM when the frame ends, as MAME shows it. */
#ifndef SEGA16_VIDEO_H
#define SEGA16_VIDEO_H
#include <stddef.h>
#include <stdint.h>

#define SEGA16_WIDTH 320
#define SEGA16_HEIGHT 224
#define SEGA16_COLORS 2048                             /* palette RAM words; a number from 2048 is the shadow or highlight of the colour below it */
#define SEGA16_VIDEO_STATE_BYTES 64u

typedef struct {
    /* The board's, set before sega16_video_init and never saved here. The RAMs are words of the host. */
    const uint8_t *tiles, *sprites;                    /* three bit planes one after the other; big-endian words */
    size_t tile_bytes, sprite_bytes;
    uint16_t *tile_ram, *text_ram, *sprite_ram;        /* 8000, 800 and `sprite_words` words */
    unsigned sprite_words;
    int alternate;                                     /* the older tile format of two boards (dunkshot) */
    unsigned banks;                                    /* 2 on the 16B, 8 on the System 18 */
    int system_a;                                      /* the System 16A: its tilemaps read their scrolls as they draw, its sprites have no zoom */
    unsigned sprite_colors;                            /* the first colour of the sprites: 400h */
    /* Another picture between the layers (the System 18's VDP), or NULL: after the background's opaque drawing (0: its transparent pixels are those whose low three
     * bits are 0), the background (1), the foreground (2) and the text (3). */
    void (*mix)(void *context, int place, int y, uint16_t *pixels, uint8_t *marks);
    void *mix_context;
    /* Saved. */
    uint16_t bank[8], page[4], yscroll[4], xscroll[4];
    uint8_t sprite_bank[16], flip, enable;             /* a sprite bank of 255 draws nothing */
    uint8_t row_scroll, column_scroll;                 /* the 16A's two control lines */
    uint16_t pixels[SEGA16_HEIGHT][SEGA16_WIDTH];      /* derived: the frame in progress */
    uint16_t sprite_pixels[SEGA16_HEIGHT][SEGA16_WIDTH];
} sega16_video;

void sega16_video_init(sega16_video *video);            /* the board's fields kept, the rest at its power-on value */
void sega16_latch(sega16_video *video);                 /* line 261: scrolls and page numbers are taken for the next frame */
void sega16_draw(sega16_video *video, int first, int last);              /* lines first to last included, cut to the picture */
/* One line of one layer, for a board that mixes them itself (the X Board puts its road between them). `layer`: 0 foreground, 1 background. A pixel that
 * shows is written as tile colour x 8 + pixel, and ORs mark0 or mark1 (by the tile's priority bit) into `marks`. `opaque`: pixel 0 is written too, without
 * a mark. The text layer marks 4 or 8. `pixels` and `marks` have SEGA16_WIDTH entries. */
void sega16_layer_line(const sega16_video *video, int layer, int y, uint16_t *pixels, uint8_t *marks, uint8_t mark0, uint8_t mark1, int opaque);
void sega16_text_line(const sega16_video *video, int y, uint16_t *pixels, uint8_t *marks);
/* The sprites alone, lines first to last included of `sprite_pixels` (FFFF where there is none): bits 15-12 priority, 11-4 palette, 3-0 the pen. For the Y Board,
 * which mixes them itself. */
void sega16_sprites(sega16_video *video, int first, int last);
/* 32-bit colours (0xRRGGBB) from a palette RAM of `entries` words: the colours, then as many shadows and highlights. */
void sega16_palette(const uint16_t *palette_ram, unsigned entries, uint32_t *colors);
void sega16_video_state_get(const sega16_video *video, uint8_t *block);
int sega16_video_state_set(sega16_video *video, const uint8_t *block);   /* 0: refused, nothing changed. At a frame's end: the pixels are not saved. */
#endif
