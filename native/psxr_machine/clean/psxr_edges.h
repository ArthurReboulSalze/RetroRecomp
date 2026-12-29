/* Which points of a row belong to a triangle: exact, in whole numbers.
 *
 * PSX-SPX, graphicsprocessingunitgpu.md, "GPU Render Polygon Commands", Notes: polygons are displayed up to, and
 * excluding, their lower-right coordinates. A row y of a triangle holds the points x with left(y) <= x < right(y),
 * where left and right are the true places of its two edges on that row. Both bounds are therefore the same
 * question, asked of one edge: the first whole x at or right of the true place, that is the place rounded up.
 *
 * Two triangles that share an edge ask that question of the same edge, taken from its top to its bottom, and get
 * the same answer: the point is the first one of the triangle on the right, the first one out of that on the left.
 */
#ifndef RR_EDGES_H
#define RR_EDGES_H

#include <stdint.h>

/* An edge on one row. Its true place there is x - lack / height, with 0 <= lack < height: so x is that place
 * rounded up, and nothing of the fraction is lost from row to row.
 * One row down, the true place moves by step - step_lack / height, with 0 <= step_lack < height. */
typedef struct rr_edge {
    int32_t x;
    int32_t lack;
    int32_t step;
    int32_t step_lack;
    int32_t height;
} rr_edge;

/* above / below rounded up, below > 0; *lack = result * below - above, from 0 to below - 1. */
static inline int32_t rr_edge_divide_up(int64_t above, int32_t below, int32_t *lack)
{
    int64_t whole = above / below; /* C rounds towards zero: already up when above is negative */
    int64_t left_over = whole * below - above;
    if (left_over < 0) {
        whole += 1;
        left_over += below;
    }
    *lack = (int32_t)left_over;
    return (int32_t)whole;
}

/* The edge from (xa, ya) down to (xb, yb), placed on row y. Needs ya < yb and ya <= y < yb. */
static inline void rr_edge_start(rr_edge *edge, int32_t xa, int32_t ya, int32_t xb, int32_t yb, int32_t y)
{
    const int32_t width = xb - xa;
    const int32_t height = yb - ya;

    edge->height = height;
    edge->step = rr_edge_divide_up(width, height, &edge->step_lack);
    edge->x = xa + rr_edge_divide_up((int64_t)width * (y - ya), height, &edge->lack);
}

/* The first whole x at or right of the true place on the present row. */
static inline int32_t rr_edge_x(const rr_edge *edge)
{
    return edge->x;
}

/* To the next row. The two lacks add up to less than 2 * height: at most one whole point has to be given back. */
static inline void rr_edge_down(rr_edge *edge)
{
    const int32_t lack = edge->lack + edge->step_lack;
    const int32_t over = lack >= edge->height;

    edge->x += edge->step - over;
    edge->lack = lack - (edge->height & -over);
}

/* The two bounds of row y. Needs y0 <= y1 <= y2, y0 < y2 and y0 <= y < y2: the row of the lowest vertex is not drawn.
 * *along: the edge from vertex 0 to vertex 2. *beside: the other side, 0 to 1 above y1, 1 to 2 from y1 on.
 * The row's points go from the smaller of the two to the larger, the larger excluded. */
static inline void rr_triangle_row(int32_t x0, int32_t y0, int32_t x1, int32_t y1, int32_t x2, int32_t y2, int32_t y,
                                   int32_t *along, int32_t *beside)
{
    rr_edge edge;

    rr_edge_start(&edge, x0, y0, x2, y2, y);
    *along = rr_edge_x(&edge);

    /* A side without height is never asked for: y < y1 needs y0 < y1, and y >= y1 needs y1 < y2. */
    if (y < y1)
        rr_edge_start(&edge, x0, y0, x1, y1, y);
    else
        rr_edge_start(&edge, x1, y1, x2, y2, y);
    *beside = rr_edge_x(&edge);
}

#endif
