/* Where a poly-line's list of vertices ends.
 * Source: PSX-SPX, graphicsprocessingunitgpu.md, "GPU Render Line Commands". */
#ifndef RR_POLYLINE_H
#define RR_POLYLINE_H

#include <stdint.h>

/* Called for each word that begins a vertex after the first one: the place in a plain line, the colour in a
 * shaded one, never the place of a shaded one. vertices: the whole vertices the list already has.
 * 1: the list is over and this word belongs to nothing. 0: the word is a new vertex's. */
static inline int rr_polyline_ends(uint32_t vertices, uint32_t word)
{
    /* At least two vertices must be sent: before that, no word can be the end. */
    if (vertices < 2u)
        return 0;
    /* Bits 12-15 and 28-31 both equal to 5. The whole of each group is compared: a negative place has them
     * at Fh, which holds the bits of 5 and is no end. The other 24 bits may be anything. */
    return (word & UINT32_C(0xF000F000)) == UINT32_C(0x50005000);
}

#endif
