/* The road generator of the Sega X Board (and of the Out Run board), adapted from MAME's src/mame/sega/segaic16_road.cpp (license:BSD-3-Clause,
 * copyright-holders: Aaron Giles; licenses/sega-xboard.md).
 *
 * Two roads a line, from a ROM of two bit planes. The processors write one RAM while the chip shows the other: reading the control register exchanges them.
 * Lines are drawn as palette numbers; the board chooses when. */
#ifndef SEGA_ROAD_H
#define SEGA_ROAD_H
#include <stddef.h>
#include <stdint.h>

#define SEGA_ROAD_WORDS 0x800
#define SEGA_ROAD_WIDTH 320
#define SEGA_ROAD_LINES 256
#define SEGA_ROAD_ROWS 513                                    /* 2 x 256 rows of 512 pixels, and one outside every road */

typedef struct {
    uint16_t color1, color2, color3;                          /* the first palette number of the road, of its sides, of the solid lines */
    int x_offset;
    unsigned control_mask;                                    /* 7 on the X Board, 3 on the Out Run board */
    /* Saved by the board with its RAMs. */
    uint16_t ram[SEGA_ROAD_WORDS], shown[SEGA_ROAD_WORDS];    /* words of the host */
    uint8_t control;
    uint8_t pixels[SEGA_ROAD_ROWS * 512];                     /* derived from the ROM */
} sega_road;

void sega_road_init(sega_road *road, const uint8_t *rom, size_t rom_bytes);      /* power-on; the board's fields above are kept */
uint16_t sega_road_control_read(sega_road *road);             /* exchanges the two RAMs; FFFF */
void sega_road_control_write(sega_road *road, uint8_t data);
/* The line `y` (0 to 255) into `out`: the solid lines behind everything, or the two roads. Pixels the layer does not draw are left as they are. */
void sega_road_background(const sega_road *road, unsigned y, uint16_t *out);
void sega_road_foreground(const sega_road *road, unsigned y, uint16_t *out);
#endif
