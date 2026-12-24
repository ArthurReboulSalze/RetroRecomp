/* The window's icon (resource 101), included by rrhk_main.c where the program carries it itself (Windows has it in the executable's own
 * resources). It is stored without loss, a third of its size once the game is packed: every pixel comes back as it was, the colour under
 * a transparent one too. Written by retrorecomp/resources.py (`packed_icon`), which has the format:
 *   "RRIC", width and height (16 bits each, little-endian), then a raw LZMA stream (lc 4, lp 0, pb 0) of width x height x 4 bytes: the
 *   planes A, G, R, B, each byte the zigzag of its difference from the prediction of its neighbours, red and blue less green first.
 * Zeros follow the stream up to a fixed room (resources.py `ICON_ROOM`), so that another cover can take its place (cover_apply.py).
 * The decoder is this project's own code (MIT); no LZMA library is linked.
 * Unpacked by a thread of its own beside the opening of the window and the search for the pads. */
#ifndef _WIN32

typedef struct {
    const uint8_t *in, *end;
    uint32_t range, code;
    bool over;                  /* read past the end: the data is damaged */
} IconRange;

static unsigned icon_bit(IconRange *c, uint16_t *p)
{
    if (c->range < 1u << 24) {
        c->range <<= 8;
        c->code = c->code << 8 | (c->in < c->end ? *c->in++ : (c->over = true, 0));
    }
    const uint32_t bound = (c->range >> 11) * *p;
    if (c->code < bound) { c->range = bound; *p = (uint16_t)(*p + ((2048 - *p) >> 5)); return 0; }
    c->range -= bound; c->code -= bound; *p = (uint16_t)(*p - (*p >> 5));
    return 1;
}

static unsigned icon_tree(IconRange *c, uint16_t *p, int bits)
{
    unsigned m = 1;
    for (int i = 0; i < bits; ++i) m = m << 1 | icon_bit(c, p + m);
    return m - (1u << bits);
}

static unsigned icon_tree_back(IconRange *c, uint16_t *p, int bits)
{
    unsigned m = 1, v = 0;
    for (int i = 0; i < bits; ++i) { const unsigned b = icon_bit(c, p + m); m = m << 1 | b; v |= b << i; }
    return v;
}

typedef struct { uint16_t choice[2], low[8], mid[8], high[256]; } IconLength;

static unsigned icon_length(IconRange *c, IconLength *l)
{
    if (!icon_bit(c, &l->choice[0])) return 2 + icon_tree(c, l->low, 3);
    if (!icon_bit(c, &l->choice[1])) return 10 + icon_tree(c, l->mid, 3);
    return 18 + icon_tree(c, l->high, 8);
}

typedef struct {
    uint16_t match[12], rep[12], rep0[12], rep1[12], rep2[12], rep0_long[12], slot[4][64], special[128], align[16], literal[16][0x300];
    IconLength length, rep_length;
} IconModel;

/* A raw LZMA stream (lc 4, lp 0, pb 0) of exactly `size` bytes; `out` is also its dictionary. */
static bool icon_unpack(const uint8_t *in, size_t in_size, uint8_t *out, size_t size, IconModel *m)
{
    static const uint8_t after_literal[12] = {0, 0, 0, 0, 1, 2, 3, 4, 5, 6, 4, 5};
    if (in_size < 5 || in[0]) return false;
    IconRange c = {in + 5, in + in_size, 0xFFFFFFFFu, (uint32_t)in[1] << 24 | (uint32_t)in[2] << 16 | (uint32_t)in[3] << 8 | in[4], false};
    for (size_t i = 0; i < sizeof *m / sizeof(uint16_t); ++i) ((uint16_t *)m)[i] = 1024;
    size_t at = 0, rep[4] = {0, 0, 0, 0};           /* distances less one */
    unsigned state = 0;
    while (at < size) {
        unsigned length;
        if (c.over) return false;
        if (!icon_bit(&c, &m->match[state])) {
            uint16_t *p = m->literal[at ? out[at - 1] >> 4 : 0];
            unsigned s = 1;
            if (state >= 7) {
                unsigned before = out[at - rep[0] - 1];
                while (s < 0x100) {
                    const unsigned expected = before >> 7 & 1, b = icon_bit(&c, p + ((1 + expected) << 8) + s);
                    before <<= 1; s = s << 1 | b;
                    if (b != expected) break;
                }
            }
            while (s < 0x100) s = s << 1 | icon_bit(&c, p + s);
            out[at++] = (uint8_t)s;
            state = after_literal[state];
            continue;
        }
        if (!icon_bit(&c, &m->rep[state])) {
            rep[3] = rep[2]; rep[2] = rep[1]; rep[1] = rep[0];
            length = icon_length(&c, &m->length);
            state = state < 7 ? 7 : 10;
            const unsigned slot = icon_tree(&c, m->slot[length < 6 ? length - 2 : 3], 6);
            size_t distance = slot;
            if (slot >= 4) {
                const int bits = (int)(slot >> 1) - 1;
                distance = (size_t)(2 | (slot & 1)) << bits;
                if (slot < 14) distance += icon_tree_back(&c, m->special + distance - slot, bits);
                else {
                    uint32_t direct = 0;
                    for (int i = 0; i < bits - 4; ++i) {
                        if (c.range < 1u << 24) { c.range <<= 8; c.code = c.code << 8 | (c.in < c.end ? *c.in++ : (c.over = true, 0)); }
                        c.range >>= 1;
                        const uint32_t b = c.code >= c.range;
                        if (b) c.code -= c.range;
                        direct = direct << 1 | b;
                    }
                    distance += ((size_t)direct << 4) + icon_tree_back(&c, m->align, 4);
                }
            }
            rep[0] = distance;
        } else {
            if (!icon_bit(&c, &m->rep0[state])) {
                if (!icon_bit(&c, &m->rep0_long[state])) {
                    if (rep[0] >= at) return false;
                    out[at] = out[at - rep[0] - 1]; ++at;
                    state = state < 7 ? 9 : 11;
                    continue;
                }
            } else {
                size_t distance;
                if (!icon_bit(&c, &m->rep1[state])) distance = rep[1];
                else {
                    if (!icon_bit(&c, &m->rep2[state])) distance = rep[2];
                    else { distance = rep[3]; rep[3] = rep[2]; }
                    rep[2] = rep[1];
                }
                rep[1] = rep[0]; rep[0] = distance;
            }
            length = icon_length(&c, &m->rep_length);
            state = state < 7 ? 8 : 11;
        }
        if (rep[0] >= at || length > size - at) return false;
        for (; length; --length, ++at) out[at] = out[at - rep[0] - 1];
    }
    return !c.over;
}

/* The prediction undone, plane by plane, then green added back: R, G, B, A bytes into `pixels`. */
static void icon_pixels(const uint8_t *planes, int w, int h, uint8_t *pixels, int pitch)
{
    static const uint8_t channel[4] = {3, 1, 0, 2};
    for (int k = 0; k < 4; ++k) for (int y = 0; y < h; ++y) {
        uint8_t *row = pixels + (size_t)y * (size_t)pitch + channel[k];
        const uint8_t *above = y ? row - pitch : NULL;
        int left = 0, corner = 0;
        for (int x = 0; x < w; ++x) {
            const int up = above ? above[4 * x] : 0, v = *planes++;
            const int low = left < up ? left : up, high = left < up ? up : left;
            const int guess = corner >= high ? low : corner <= low ? high : left + up - corner;
            left = row[4 * x] = (uint8_t)(guess + (v >> 1 ^ -(v & 1)));
            corner = up;
        }
    }
    for (int y = 0; y < h; ++y) for (int x = 0; x < w; ++x) {
        uint8_t *p = pixels + (size_t)y * (size_t)pitch + 4 * x;
        p[0] = (uint8_t)(p[0] + p[1]); p[2] = (uint8_t)(p[2] + p[1]);
    }
}

static SDL_Surface *icon_surface(const uint8_t *data, size_t size)
{
    if (!data || size < 8 || memcmp(data, "RRIC", 4)) return NULL;
    const int w = data[4] | data[5] << 8, h = data[6] | data[7] << 8;
    if (!w || !h || w > 1024 || h > 1024) return NULL;
    const size_t bytes = (size_t)w * (size_t)h * 4;
    uint8_t *planes = (uint8_t *)malloc(bytes);
    IconModel *model = (IconModel *)malloc(sizeof *model);
    SDL_Surface *icon = NULL;
    if (planes && model && icon_unpack(data + 8, size - 8, planes, bytes, model) &&
        (icon = SDL_CreateRGBSurfaceWithFormat(0, w, h, 32, SDL_PIXELFORMAT_RGBA32)) != NULL)
        icon_pixels(planes, w, h, (uint8_t *)icon->pixels, icon->pitch);
    free(planes); free(model);
    return icon;
}

static SDL_Thread *icon_thread;
static SDL_Surface *icon_ready;
static int SDLCALL icon_read(void *unused)
{
    size_t size = 0;
    const void *data = rr_resource(101, &size);
    (void)unused;
    icon_ready = icon_surface((const uint8_t *)data, size);
    return 0;
}
static void icon_begin(void)
{
    icon_ready = NULL;
    icon_thread = SDL_CreateThread(icon_read, "icon", NULL);
    if (!icon_thread) icon_read(NULL);
}
/* The icon given to the window, on the thread that owns it (NULL: the window did not open). */
static void icon_give(SDL_Window *window)
{
    if (icon_thread) SDL_WaitThread(icon_thread, NULL);
    icon_thread = NULL;
    if (icon_ready && window) SDL_SetWindowIcon(window, icon_ready);
    SDL_FreeSurface(icon_ready);
    icon_ready = NULL;
}
#else
static void icon_begin(void) { }
static void icon_give(SDL_Window *window) { (void)window; }
#endif
