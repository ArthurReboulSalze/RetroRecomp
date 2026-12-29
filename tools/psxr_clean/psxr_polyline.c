/* Test of rr_polyline.h: exits with 0 when all is right, prints what is wrong. */
#include <stdint.h>
#include <stdio.h>

#include "psxr_polyline.h"

#define MOST 64
#define SHADED UINT32_C(0x10000000) /* bit 28 of the command word */
#define POLY UINT32_C(0x48000000)   /* a line (bits 29-31 = 2) with bit 27, poly-line */

typedef struct { uint32_t colour, place; } vertex;

static int wrong;

static void check(int right, const char *what, uint32_t a, uint32_t b)
{
    if (right)
        return;
    if (wrong++ < 20)
        printf("WRONG: %s (%08lX, %08lX)\n", what, (unsigned long)a, (unsigned long)b);
}

/* Any numbers do, as long as they are the same at each run. */
static uint32_t seed = 1;
static uint32_t any(void)
{
    uint32_t high;
    seed = seed * UINT32_C(1664525) + UINT32_C(1013904223);
    high = seed >> 16;
    seed = seed * UINT32_C(1664525) + UINT32_C(1013904223);
    return (high << 16) | (seed >> 16);
}

/* The word's 8 bits that count (28-31, then 12-15) set to `bits`. */
static uint32_t with_bits(uint32_t word, uint32_t bits)
{
    return (word & UINT32_C(0x0FFF0FFF)) | ((bits >> 4) << 28) | ((bits & 15u) << 12);
}

/* The reader: the command word, then its list. Gives the vertices, their number, and the index of the word that
 * follows the list; -1 when the words run out before the end. */
static int read_list(const uint32_t *words, int count, vertex *out, uint32_t *vertices)
{
    int shaded = (words[0] & SHADED) != 0;
    int at = 1;
    uint32_t have = 0;

    if (count < 2)
        return -1;
    out[have].colour = words[0] & UINT32_C(0xFFFFFF);
    out[have++].place = words[at++];
    while (at < count) {
        uint32_t word = words[at++];
        if (rr_polyline_ends(have, word)) {
            *vertices = have;
            return at;
        }
        if (have == MOST)
            return -1;
        if (shaded) {
            if (at == count)
                return -1;
            out[have].colour = word;
            out[have].place = words[at++];
        } else {
            out[have].colour = out[0].colour;
            out[have].place = word;
        }
        have++;
    }
    return -1;
}

/* Writes the list of `in`, its end mark and two words of a next command, reads it back and compares. */
static void round_trip(const char *what, int shaded, const vertex *in, uint32_t number, uint32_t mark)
{
    uint32_t words[2 * MOST + 8];
    vertex out[MOST];
    uint32_t i, got = 0;
    int count = 0, after, end;

    words[count++] = POLY | (shaded ? SHADED : 0u) | in[0].colour;
    words[count++] = in[0].place;
    for (i = 1; i < number; i++) {
        if (shaded)
            words[count++] = in[i].colour;
        words[count++] = in[i].place;
    }
    words[count++] = mark;
    end = count;
    /* The next command: looks like an end mark too, so a reader that goes on or stops late is seen. */
    words[count++] = UINT32_C(0x55555555);
    words[count++] = UINT32_C(0x50005000);

    after = read_list(words, count, out, &got);
    check(after == end, what, (uint32_t)after, (uint32_t)end);
    check(got == number, what, got, number);
    if (after != end || got != number)
        return;
    check(words[after] == UINT32_C(0x55555555), "the next command's first word", words[after], 0);
    for (i = 0; i < number; i++) {
        check(out[i].place == in[i].place, what, out[i].place, in[i].place);
        check(out[i].colour == (shaded ? in[i].colour : in[0].colour), what, out[i].colour, in[i].colour);
    }
    /* Without its mark, the same list is not over. */
    check(read_list(words, end - 1, out, &got) == -1, "a list without its mark", number, (uint32_t)shaded);
}

static void lists(void)
{
    static const uint32_t numbers[3] = {2, 3, 50};
    static const uint32_t marks[4] = {UINT32_C(0x50005000), UINT32_C(0x55555555), UINT32_C(0x5FFF5FFF),
                                      UINT32_C(0x5ABC5123)};
    /* Near the mark, or holding its bits, and none of them the mark. */
    static const uint32_t near_mark[8] = {UINT32_C(0xFFFFFFFF), UINT32_C(0xFFFE5000), UINT32_C(0x5000FFFE),
                                          UINT32_C(0x50000000), UINT32_C(0x00005000), UINT32_C(0xD0005000),
                                          UINT32_C(0x50007000), UINT32_C(0x05550555)};
    vertex in[MOST];
    uint32_t i;
    int n, m, shaded;

    for (n = 0; n < 3; n++)
        for (m = 0; m < 4; m++)
            for (shaded = 0; shaded < 2; shaded++) {
                /* Words that never have the mark's bits. */
                for (i = 0; i < MOST; i++) {
                    in[i].colour = any() & UINT32_C(0xFFFFFF);
                    in[i].place = any() & UINT32_C(0x03FF03FF);
                }
                round_trip("ordinary words", shaded, in, numbers[n], marks[m]);

                /* Near the mark on every word, the colour's unused byte included. */
                for (i = 0; i < MOST; i++) {
                    if (i)
                        in[i].colour = near_mark[i % 8u];
                    in[i].place = near_mark[(i + 3u) % 8u];
                }
                round_trip("words near the mark", shaded, in, numbers[n], marks[m]);

                /* The mark itself, everywhere it is not looked for: the first two vertices of both kinds, and
                 * every place of a shaded line. */
                in[0].colour = UINT32_C(0x555555);
                in[1].colour = marks[m];
                for (i = 0; i < MOST; i++)
                    if (shaded || i < 2)
                        in[i].place = marks[(m + (int)i) % 4];
                round_trip("the mark where it does not count", shaded, in, numbers[n], marks[m]);
            }
}

static void every_value(void)
{
    static const uint32_t counts[6] = {2, 3, 4, 50, 65536, UINT32_C(0xFFFFFFFF)};
    uint32_t bits;
    int turn, c;

    for (bits = 0; bits < 256; bits++)
        for (turn = 0; turn < 1000; turn++) {
            uint32_t word = with_bits(turn == 0 ? 0u : turn == 1 ? UINT32_C(0xFFFFFFFF) : any(), bits);
            for (c = 0; c < 6; c++)
                check(rr_polyline_ends(counts[c], word) == (bits == 0x55u), "the 8 bits that count", counts[c], word);
            check(rr_polyline_ends(0, word) == 0, "no vertex yet", 0, word);
            check(rr_polyline_ends(1, word) == 0, "one vertex only", 1, word);
        }
}

int main(void)
{
    lists();
    every_value();
    if (wrong) {
        printf("%d wrong\n", wrong);
        return 1;
    }
    printf("rr_polyline: all right\n");
    return 0;
}
