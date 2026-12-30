/* Test of rr_edges.h against exact arithmetic. Exits with 0 when all is right, prints what is wrong otherwise. */
#include <stdio.h>
#include <string.h>

#include "psxr_edges.h"

static uint64_t edges, rows, faults;

static void fault(const char *what, int64_t a, int64_t b, int64_t c, int64_t d, int64_t e, int64_t f)
{
    if (faults++ < 20)
        printf("WRONG %s: %lld %lld %lld %lld %lld %lld\n", what, (long long)a, (long long)b, (long long)c, (long long)d,
               (long long)e, (long long)f);
}

/* Any sequence will do, as long as it is the same at each run (a linear congruence, its high bits). */
static uint64_t seed = 20261229;
static int32_t pick(int32_t low, int32_t high)
{
    seed = seed * 6364136223846793005u + 1442695040888963407u;
    return low + (int32_t)((seed >> 33) % (uint64_t)((int64_t)high - low + 1));
}

/* The definition itself, without a division: x is at or right of the true place, x - 1 is not. */
static int is_first(int32_t x, int32_t xa, int32_t ya, int32_t xb, int32_t yb, int32_t y)
{
    const int64_t place = (int64_t)(xb - xa) * (y - ya);
    const int64_t here = (int64_t)(x - xa) * (yb - ya);
    return here >= place && here - (yb - ya) < place;
}

/* Rows first to last (last < yb), by stepping; and by starting on each of them when asked. */
static void check_edge(int32_t xa, int32_t ya, int32_t xb, int32_t yb, int32_t first, int32_t last, int start_each)
{
    rr_edge walk, fresh;
    int32_t y;

    edges++;
    rr_edge_start(&walk, xa, ya, xb, yb, first);
    for (y = first;; y++) {
        rows++;
        if (!is_first(rr_edge_x(&walk), xa, ya, xb, yb, y))
            fault("stepping (xa ya xb yb y x)", xa, ya, xb, yb, y, rr_edge_x(&walk));
        if (start_each) {
            rr_edge_start(&fresh, xa, ya, xb, yb, y);
            if (!is_first(rr_edge_x(&fresh), xa, ya, xb, yb, y))
                fault("starting (xa ya xb yb y x)", xa, ya, xb, yb, y, rr_edge_x(&fresh));
        }
        if (y == last)
            break;
        rr_edge_down(&walk);
    }
}

static void report(const char *what)
{
    printf("%s: %llu edges, %llu rows, %llu wrong so far\n", what, (unsigned long long)edges, (unsigned long long)rows,
           (unsigned long long)faults);
    edges = rows = 0;
}

static void console_edges(void)
{
    int32_t width, height;
    for (height = 1; height <= 511; height++)
        for (width = -1023; width <= 1023; width++) {
            const int32_t xa = pick(-1024, 1023), ya = pick(-1024, 1023);
            check_edge(xa, ya, xa + width, ya + height, ya, ya + height - 1, 1);
        }
    report("console's size, every row");
}

static void large_edges(void)
{
    static const int32_t widths[] = {-65535, -65534, -32768, -32767, -32766, -1, 0, 1, 32766, 32767, 32768, 65534, 65535};
    static const int32_t heights[] = {1, 2, 3, 32765, 32766, 32767};
    unsigned i, j;
    int32_t k;

    /* The corners of the limits, all rows, with the edge pushed against each end of the coordinates. */
    for (i = 0; i < sizeof widths / sizeof *widths; i++)
        for (j = 0; j < sizeof heights / sizeof *heights; j++) {
            const int32_t w = widths[i], h = heights[j];
            const int32_t low = w < 0 ? -65536 - w : -65536, high = w > 0 ? 65535 - w : 65535;
            check_edge(low, -65536, low + w, -65536 + h, -65536, -65536 + h - 1, 1);
            check_edge(high, 65535 - h, high + w, 65535, 65535 - h, 65534, 1);
        }
    report("corners of the limits, every row");

    for (k = 0; k < 4000000; k++) {
        const int32_t w = pick(-65535, 65535), h = pick(1, 32767);
        const int32_t xa = pick(w < 0 ? -65536 - w : -65536, w > 0 ? 65535 - w : 65535);
        const int32_t ya = pick(-65536, 65535 - h);
        const int32_t first = ya + pick(0, h - 1);
        const int32_t bottom = ya + h - 1;
        check_edge(xa, ya, xa + w, ya + h, first, bottom - first > 15 ? first + 15 : bottom, 1);
    }
    report("random large edges, up to 16 rows each");

    for (k = 0; k < 10000; k++) {
        const int32_t w = pick(-65535, 65535), h = pick(1, 32767);
        const int32_t xa = pick(w < 0 ? -65536 - w : -65536, w > 0 ? 65535 - w : 65535);
        const int32_t ya = pick(-65536, 65535 - h);
        check_edge(xa, ya, xa + w, ya + h, ya, ya + h - 1, 0);
    }
    report("random large edges, every row by stepping");
}

typedef struct { int32_t x, y; } point;

static int64_t turn(point a, point b, point c)
{
    return (int64_t)(b.x - a.x) * (c.y - a.y) - (int64_t)(b.y - a.y) * (c.x - a.x);
}

static void sort3(point v[3])
{
    int i, j;
    for (i = 0; i < 2; i++)
        for (j = 0; j < 2 - i; j++)
            if (v[j].y > v[j + 1].y) {
                const point t = v[j];
                v[j] = v[j + 1];
                v[j + 1] = t;
            }
}

/* The points of one row, low <= x < high; 0 when the row is outside the triangle. */
static int span(point a, point b, point c, int32_t y, int32_t *low, int32_t *high)
{
    point v[3];
    int32_t along, beside;
    v[0] = a, v[1] = b, v[2] = c;
    sort3(v);
    if (y < v[0].y || y >= v[2].y)
        return 0;
    rr_triangle_row(v[0].x, v[0].y, v[1].x, v[1].y, v[2].x, v[2].y, y, &along, &beside);
    rows++;
    if (!is_first(along, v[0].x, v[0].y, v[2].x, v[2].y, y))
        fault("along (y x)", y, along, 0, 0, 0, 0);
    if (y < v[1].y ? !is_first(beside, v[0].x, v[0].y, v[1].x, v[1].y, y)
                   : !is_first(beside, v[1].x, v[1].y, v[2].x, v[2].y, y))
        fault("beside (y x)", y, beside, 0, 0, 0, 0);
    *low = along < beside ? along : beside;
    *high = along < beside ? beside : along;
    return 1;
}

/* The same rule said without rows: left and top in, right and bottom out, is the point moved right by almost nothing,
 * and down by almost nothing of that, being strictly inside. The side of an edge is then never in doubt. */
static int side(point a, point b, point p)
{
    const int64_t t = turn(a, b, p);
    if (t)
        return t > 0 ? 1 : -1;
    if (a.y != b.y)
        return a.y > b.y ? 1 : -1;
    return b.x > a.x ? 1 : -1;
}
static int inside(point a, point b, point c, point p)
{
    const int s = side(a, b, p);
    return s == side(b, c, p) && s == side(c, a, p);
}

#define GRID 32
static uint8_t drawn[GRID][GRID];
static void draw(point a, point b, point c)
{
    int32_t x, y, low, high;
    for (y = 0; y < GRID; y++) {
        if (!span(a, b, c, y, &low, &high))
            continue;
        if (low < 0 || high > GRID) {
            fault("row outside the triangle (y low high)", y, low, high, 0, 0, 0);
            continue;
        }
        for (x = low; x < high; x++)
            drawn[y][x]++;
    }
}

static point pick_point(int32_t low, int32_t high)
{
    point p;
    p.x = pick(low, high);
    p.y = pick(low, high);
    return p;
}

static void shared_edges(void)
{
    uint64_t pairs = 0, on_edge = 0;
    int32_t k;

    /* Small ones: every point of the picture, and in particular those that stand on the shared edge. */
    for (k = 0; k < 400000; k++) {
        const int32_t top = pick(1, GRID - 1);
        const point a = pick_point(0, top), b = pick_point(0, top), c = pick_point(0, top), d = pick_point(0, top);
        const int64_t tc = turn(a, b, c), td = turn(a, b, d);
        point p;
        if (!((tc > 0 && td < 0) || (tc < 0 && td > 0)))
            continue;
        pairs++;
        memset(drawn, 0, sizeof drawn);
        draw(a, b, c);
        draw(d, b, a);
        for (p.y = 0; p.y < GRID; p.y++)
            for (p.x = 0; p.x < GRID; p.x++) {
                const int count = drawn[p.y][p.x];
                if (count != inside(a, b, c, p) + inside(a, b, d, p))
                    fault("point against the rule (x y count)", p.x, p.y, count, 0, 0, 0);
                if (count > 1)
                    fault("point drawn twice (x y count)", p.x, p.y, count, 0, 0, 0);
                if (turn(a, b, p) == 0 && (int64_t)(p.x - a.x) * (p.x - b.x) + (int64_t)(p.y - a.y) * (p.y - b.y) < 0) {
                    on_edge++;
                    if (count != 1)
                        fault("point of the shared edge (x y count)", p.x, p.y, count, 0, 0, 0);
                }
            }
    }
    printf("shared edge, small: %llu pairs, %llu points standing on the edge, %llu wrong so far\n",
           (unsigned long long)pairs, (unsigned long long)on_edge, (unsigned long long)faults);

    /* Console's size and beyond: on each row of the shared edge, one triangle ends where the other begins. */
    pairs = rows = 0;
    for (k = 0; k < 300000; k++) {
        const int32_t reach = k & 1 ? 511 : 16383;
        const point a = pick_point(0, reach), b = pick_point(0, reach), c = pick_point(0, reach), d = pick_point(0, reach);
        const int64_t tc = turn(a, b, c), td = turn(a, b, d);
        const int32_t from = a.y < b.y ? a.y : b.y, to = a.y < b.y ? b.y : a.y;
        int32_t y;
        if (!((tc > 0 && td < 0) || (tc < 0 && td > 0)) || from == to)
            continue;
        pairs++;
        for (y = from; y < to; y += k & 1 ? 1 : pick(1, 200)) {
            int32_t low1, high1, low2, high2;
            if (!span(a, b, c, y, &low1, &high1) || !span(a, b, d, y, &low2, &high2) || (high1 != low2 && high2 != low1))
                fault("spans do not meet (a b y)", a.x, a.y, b.x, b.y, y, 0);
        }
    }
    printf("shared edge, large: %llu pairs, %llu triangle rows, %llu wrong so far\n", (unsigned long long)pairs,
           (unsigned long long)rows, (unsigned long long)faults);
}

/* A quad is the triangles 1,2,3 and 2,3,4 of its vertices: numbered from another corner, it is cut the other way. */
static void check_box(int32_t x, int32_t y, int32_t w, int32_t h, int cut)
{
    const point nw = {x, y}, ne = {x + w, y}, sw = {x, y + h}, se = {x + w, y + h};
    const point v1 = cut ? ne : nw, v2 = cut ? nw : ne, v3 = cut ? se : sw, v4 = cut ? sw : se;
    int32_t row;
    for (row = y - 1; row <= y + h; row++) {
        int32_t low1 = 0, high1 = 0, low2 = 0, high2 = 0;
        const int one = span(v1, v2, v3, row, &low1, &high1), two = span(v2, v3, v4, row, &low2, &high2);
        const int in = row >= y && row < y + h;
        if (one != in || two != in) {
            fault("quad's rows (x y w h row cut)", x, y, w, h, row, cut);
        } else if (in) {
            const int meet = high1 == low2 ? low1 == x && high2 == x + w : high2 == low1 && low2 == x && high1 == x + w;
            if (!meet)
                fault("quad's points (x y w h row cut)", x, y, w, h, row, cut);
        }
    }
}

static void boxes(void)
{
    uint64_t quads = 0;
    int32_t w, h, k;
    int cut;
    rows = 0;
    for (cut = 0; cut < 2; cut++) {
        for (w = 1; w <= 64; w++)
            for (h = 1; h <= 64; h++, quads++)
                check_box(pick(-1024, 1023), pick(-1024, 1023), w, h, cut);
        for (k = 0; k < 5000; k++, quads++)
            check_box(pick(-1024, 1023), pick(-1024, 1023), pick(1, 1023), pick(1, 511), cut);
        check_box(-65536, -65536, 65535, 32767, cut);
        check_box(0, 32768, 65535, 32767, cut);
        quads += 2;
    }
    printf("quads along the axes: %llu quads, %llu triangle rows, %llu wrong so far\n", (unsigned long long)quads,
           (unsigned long long)rows, (unsigned long long)faults);
}

int main(void)
{
    console_edges();
    large_edges();
    shared_edges();
    boxes();
    printf(faults ? "FAILED\n" : "all right\n");
    return faults != 0;
}
