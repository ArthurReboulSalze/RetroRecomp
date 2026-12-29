/* Test of rr_scanout.h: a table worked out by hand from PSX-SPX, GP1(07h), then
 * every pair Y1, Y2 against a count of scanlines. Exits with 0 when all is right. */
#include <stdio.h>
#include "psxr_scanout.h"

static unsigned long failures;

static void check(const char *what, int pal, uint32_t y1, uint32_t y2, RrScanout want)
{
    RrScanout got = rr_scanout_lines(pal, y1, y2);
    if (got.canvas_height == want.canvas_height && got.canvas_origin_y == want.canvas_origin_y
        && got.source_skip_y == want.source_skip_y && got.source_height == want.source_height
        && got.offset_y == want.offset_y && got.range_set == want.range_set && got.valid == want.valid)
        return;
    if (++failures > 20)
        return;
    printf("%s, %s, Y1=%u Y2=%u\n", what, pal ? "PAL" : "NTSC", (unsigned)y1, (unsigned)y2);
    printf("  got    canvas %u origin %u skip %u height %u offset %d range %d valid %d\n",
           (unsigned)got.canvas_height, (unsigned)got.canvas_origin_y, (unsigned)got.source_skip_y,
           (unsigned)got.source_height, got.offset_y, got.range_set, got.valid);
    printf("  wanted canvas %u origin %u skip %u height %u offset %d range %d valid %d\n",
           (unsigned)want.canvas_height, (unsigned)want.canvas_origin_y, (unsigned)want.source_skip_y,
           (unsigned)want.source_height, want.offset_y, want.range_set, want.valid);
}

typedef struct {
    const char *what;
    int pal;
    uint32_t y1, y2;
    RrScanout want;   /* canvas, origin, skip, height, offset, range_set, valid */
} Row;

/* NTSC: 88h = 136, fullscreen 16 to 256. PAL: A3h = 163, fullscreen 19 to 307. */
static const Row table[] = {
    { "fullscreen",                     0,  16,  256, { 240,   0,  0, 240,    0, 1, 1 } },
    { "224 lines",                      0,  24,  248, { 240,   8,  0, 224,    0, 1, 1 } },
    { "256 lines",                      0,   8,  264, { 240,   0,  8, 240,    0, 1, 1 } },
    { "fullscreen, one line too high",  0,  15,  255, { 240,   0,  1, 239,    0, 1, 1 } },
    { "fullscreen, one line too low",   0,  17,  257, { 240,   1,  0, 239,    0, 1, 1 } },
    { "224 lines, one line too high",   0,  23,  247, { 240,   7,  0, 224,   -1, 1, 1 } },
    { "224 lines, one line too low",    0,  25,  249, { 240,   9,  0, 224,    1, 1, 1 } },
    { "fullscreen, shaken 4 down",      0,  20,  260, { 240,   4,  0, 236,    2, 1, 1 } },
    { "fullscreen, shaken 4 up",        0,  12,  252, { 240,   0,  4, 236,   -2, 1, 1 } },
    { "224 lines, shaken 5 down",       0,  29,  253, { 240,  13,  0, 224,    5, 1, 1 } },
    { "224 lines, shaken 5 up",         0,  19,  243, { 240,   3,  0, 224,   -5, 1, 1 } },
    { "a line and a half above",        0,  16,  253, { 240,   0,  0, 237,   -1, 1, 1 } },
    { "a line and a half below",        0,  19,  256, { 240,   3,  0, 237,    1, 1, 1 } },
    { "far below",                      0, 300,  540, { 240,   0,  0,   0,    0, 1, 0 } },
    { "ends where the canvas starts",   0,   0,   16, { 240,   0,  0,   0,    0, 1, 0 } },
    { "starts where the canvas ends",   0, 256,  496, { 240,   0,  0,   0,    0, 1, 0 } },
    { "first line only",                0,   0,   17, { 240,   0, 16,   1, -119, 1, 1 } },
    { "last line only",                 0, 255,  495, { 240, 239,  0,   1,  119, 1, 1 } },
    { "the widest range",               0,   0, 1023, { 240,   0, 16, 240,    0, 1, 1 } },
    { "no range, zero",                 0,   0,    0, {   0,   0,  0,   0,    0, 0, 0 } },
    { "no range, equal",                0, 100,  100, {   0,   0,  0,   0,    0, 0, 0 } },
    { "no range, reversed",             0, 256,   16, {   0,   0,  0,   0,    0, 0, 0 } },

    { "fullscreen",                     1,  19,  307, { 288,   0,  0, 288,    0, 1, 1 } },
    { "256 lines",                      1,  35,  291, { 288,  16,  0, 256,    0, 1, 1 } },
    { "224 lines",                      1,  51,  275, { 288,  32,  0, 224,    0, 1, 1 } },
    { "fullscreen, one line too high",  1,  18,  306, { 288,   0,  1, 287,    0, 1, 1 } },
    { "fullscreen, one line too low",   1,  20,  308, { 288,   1,  0, 287,    0, 1, 1 } },
    { "256 lines, one line too high",   1,  34,  290, { 288,  15,  0, 256,   -1, 1, 1 } },
    { "256 lines, one line too low",    1,  36,  292, { 288,  17,  0, 256,    1, 1, 1 } },
    { "fullscreen, shaken 6 down",      1,  25,  313, { 288,   6,  0, 282,    3, 1, 1 } },
    { "fullscreen, shaken 6 up",        1,  13,  301, { 288,   0,  6, 282,   -3, 1, 1 } },
    { "256 lines, shaken 3 down",       1,  38,  294, { 288,  19,  0, 256,    3, 1, 1 } },
    { "256 lines, shaken 3 up",         1,  32,  288, { 288,  13,  0, 256,   -3, 1, 1 } },
    { "NTSC numbers on a PAL picture",  1,  16,  256, { 288,   0,  3, 237,  -25, 1, 1 } },
    { "far below",                      1, 400,  656, { 288,   0,  0,   0,    0, 1, 0 } },
    { "ends where the canvas starts",   1,   0,   19, { 288,   0,  0,   0,    0, 1, 0 } },
    { "starts where the canvas ends",   1, 307,  595, { 288,   0,  0,   0,    0, 1, 0 } },
    { "the widest range",               1,   0, 1023, { 288,   0, 19, 288,    0, 1, 1 } },
    { "no range, zero",                 1,   0,    0, {   0,   0,  0,   0,    0, 0, 0 } },
    { "no range, equal",                1, 163,  163, {   0,   0,  0,   0,    0, 0, 0 } },
    { "no range, reversed",             1, 307,   19, {   0,   0,  0,   0,    0, 0, 0 } }
};

/* The plain definition. For one Y1, each step of Y2 adds one scanline to the
 * game's range; each scanline is looked at on its own and counted. The limits are
 * written here as numbers, apart from those of the header. */
static unsigned long every_pair(int pal)
{
    const uint32_t top = pal ? 19 : 16, bottom = pal ? 307 : 256;
    const int twice_middle = pal ? 326 : 272;
    unsigned long pairs = 0;
    uint32_t y1, y2, line;

    for (y1 = 0; y1 < 1024; y1++) {
        uint32_t shown = 0, above = 0, black = 0;
        long sum = 0;

        for (y2 = 0; y2 <= y1; y2++, pairs++) {
            RrScanout none = { 0, 0, 0, 0, 0, 0, 0 };
            check("every pair, no range", pal, y1, y2, none);
        }
        for (line = top; line < bottom; line++)
            if (line < y1)
                black++;    /* a line of the canvas above the game's picture */
        for (y2 = y1 + 1; y2 < 1024; y2++, pairs++) {
            RrScanout want = { 0, 0, 0, 0, 0, 1, 0 };
            line = y2 - 1;  /* the scanline this step adds */
            if (line < top)
                above++;
            else if (line < bottom) {
                shown++;
                sum += (long)line;
            }
            want.canvas_height = bottom - top;
            if (shown) {
                /* Mean scanline number, plus the half line from the top of a line
                 * to its middle; all doubled, so that it stays whole. */
                int twice = (int)(2 * sum / (long)shown) + 1 - twice_middle;
                want.canvas_origin_y = black;
                want.source_skip_y = above;
                want.source_height = shown;
                want.offset_y = twice < 0 ? -(-twice / 2) : twice / 2;
                want.valid = 1;
            }
            check("every pair", pal, y1, y2, want);
        }
    }
    return pairs;
}

int main(void)
{
    const unsigned rows = (unsigned)(sizeof table / sizeof table[0]);
    unsigned long pairs;
    unsigned i;

    for (i = 0; i < rows; i++)
        check(table[i].what, table[i].pal, table[i].y1, table[i].y2, table[i].want);
    pairs = every_pair(0) + every_pair(1);
    if (failures) {
        printf("FAILED: %lu wrong\n", failures);
        return 1;
    }
    printf("OK: %u rows by hand, %lu pairs\n", rows, pairs);
    return 0;
}
