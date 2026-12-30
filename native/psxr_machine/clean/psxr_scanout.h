/* Which lines of the picture a television shows.
 *
 * Written from CONTRACT.md and PSX-SPX, graphicsprocessingunitgpu.md,
 * "GP1(07h) - Vertical Display range (on Screen)". */
#ifndef RR_SCANOUT_H
#define RR_SCANOUT_H

#include <stdint.h>

/* The limits, as the section writes them: Y1 is the middle scanline minus half
 * of a fullscreen picture, Y2 the middle plus that half ("NTSC=88h-(240/2)",
 * "PAL=A3h-(288/2)"). Y2 itself is not shown: the number of lines is Y2-Y1. */
#define RR_SCANOUT_NTSC_MIDDLE 0x88u
#define RR_SCANOUT_NTSC_LINES  240u
#define RR_SCANOUT_PAL_MIDDLE  0xA3u
#define RR_SCANOUT_PAL_LINES   288u

typedef struct {
    uint32_t canvas_height;    /* the lines of a fullscreen picture */
    uint32_t canvas_origin_y;  /* black lines above the first shown line, inside that canvas */
    uint32_t source_skip_y;    /* lines of the game's picture above the canvas, not shown */
    uint32_t source_height;    /* lines of the game's picture that are shown */
    int offset_y;              /* how far the middle of what is shown is below the television's
                                  middle scanline, in whole lines, rounded toward zero */
    int range_set;             /* the game gave a range: Y2 greater than Y1 */
    int valid;                 /* at least one line is shown */
} RrScanout;

/* pal: 0 for NTSC, anything else for PAL. y1, y2: the 10-bit fields of GP1(07h). */
static inline RrScanout rr_scanout_lines(int pal, uint32_t y1, uint32_t y2)
{
    const uint32_t middle = pal ? RR_SCANOUT_PAL_MIDDLE : RR_SCANOUT_NTSC_MIDDLE;
    const uint32_t lines = pal ? RR_SCANOUT_PAL_LINES : RR_SCANOUT_NTSC_LINES;
    const uint32_t top = middle - lines / 2u;
    const uint32_t bottom = middle + lines / 2u;
    RrScanout out = { 0u, 0u, 0u, 0u, 0, 0, 0 };
    uint32_t first, end;

    if (y2 <= y1)
        return out;
    out.range_set = 1;
    out.canvas_height = lines;

    /* The scanlines that are in both ranges: first to end - 1. */
    first = y1 > top ? y1 : top;
    end = y2 < bottom ? y2 : bottom;
    if (end <= first)
        return out;
    out.valid = 1;
    out.canvas_origin_y = first - top;
    out.source_skip_y = first - y1;
    out.source_height = end - first;

    /* The middle of first..end is (first + end) / 2, measured as the document
     * measures 88h and A3h (middle = (Y1 + Y2) / 2). Kept doubled until the one
     * signed division, which rounds toward zero. */
    out.offset_y = ((int)(first + end) - (int)(2u * middle)) / 2;
    return out;
}

#endif /* RR_SCANOUT_H */
