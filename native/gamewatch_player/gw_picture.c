/* The engine's pictures and sprites, drawn in 32 bits with their transparency. MIT, Retro-Recomp.
 *
 * The engine draws in RGB565 on an opaque screen; a console in a window with no frame needs to know which of its pixels are clear. This file
 * gives the engine the functions of its rl_image.h, rl_backgrnd.h and rl_sprite.h (the same pictures, places, order and blending steps of
 * a quarter) on a premultiplied ARGB picture. A .rle picture is read within its bounds: 16-bit width and height, a 32-bit count, the
 * place of each row, then runs (the top three bits say clear, 25, 50, 75 or 100 %; the others how many pixels), all big-endian. */
#include <gwlua.h>
#include <rl_backgrnd.h>
#include <rl_image.h>
#include <rl_sprite.h>
#include <stdlib.h>
#include <string.h>
#include "gw_player.h"

#define MAX_EDGE 4096
#define MAX_SPRITES 8192

typedef struct Owned { struct Owned *next; } Owned;
static Owned *owned;                        /* pictures and sprites live until the game ends: scripts keep the places of both */
static uint32_t *background, *screen;
static int screen_w, screen_h, shift_x, shift_y;
static int body_x, body_w, body_h;
static rl_sprite_t *sprites[MAX_SPRITES];
static int sprite_count;
typedef struct { const rl_image_t *image; int x, y; } Drawn;
static Drawn drawn[MAX_SPRITES], wanted[MAX_SPRITES];
static int drawn_count, stale = 1;

static void *cleared(size_t size) {         /* in the script's memory budget, as all it makes is */
    void *block = gwlua_malloc(size);
    return block ? memset(block, 0, size) : NULL;
}

static void *keep(size_t size) {
    Owned *block = cleared(16 + size);      /* 16: the pixels after an image stay aligned */
    if (!block) return NULL;
    block->next = owned; owned = block;
    return (char *)block + 16;
}

static unsigned big16(const unsigned char *p) { return (unsigned)p[0] << 8 | p[1]; }
static uint32_t big32(const unsigned char *p) { return (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3]; }

static uint32_t colour(unsigned c, unsigned quarters) {
    const uint32_t r = c >> 11, g = c >> 5 & 63, b = c & 31, a = quarters == 4 ? 255 : quarters * 64;
    const uint32_t red = r << 3 | r >> 2, green = g << 2 | g >> 4, blue = b << 3 | b >> 2;
    return a == 255 ? 0xFF000000u | red << 16 | green << 8 | blue : a << 24 | red * a / 255 << 16 | green * a / 255 << 8 | blue * a / 255;
}

rl_image_t *rl_image_create(const void *data, size_t size) {
    const unsigned char *bytes = data;
    if (size < 8) return NULL;
    const int w = (int)big16(bytes), h = (int)big16(bytes + 2);
    if (w < 1 || h < 1 || w > MAX_EDGE || h > MAX_EDGE || size < 8 + (size_t)h * 4) return NULL;
    const unsigned char *runs = bytes + 8 + (size_t)h * 4;
    const size_t runs_size = size - 8 - (size_t)h * 4;
    rl_image_t *image = keep(sizeof *image + (size_t)w * h * 4);
    if (!image) return NULL;
    image->width = w; image->height = h; image->used = 0;
    uint32_t *pixels = (uint32_t *)(void *)image->data;
    for (int y = 0; y < h; ++y, pixels += w) {
        size_t at = big32(bytes + 8 + (size_t)y * 4);
        if (at > runs_size || runs_size - at < 2) return NULL;
        at += (size_t)big16(runs + at) * 2; /* the row's only group: the engine is built with no margin */
        if (at > runs_size || runs_size - at < 2) return NULL;
        int count = (int)big16(runs + at), x = 0;
        for (at += 2; count > 0; --count) {
            if (runs_size - at < 2) return NULL;
            const unsigned code = big16(runs + at), kind = code >> 13;
            const int length = (int)(code & 0x1FFF);
            at += 2;
            if (kind > 4 || length > w - x || (kind && (runs_size - at) / 2 < (size_t)length)) return NULL;
            if (kind) for (int i = 0; i < length; ++i, at += 2) pixels[x + i] = colour(big16(runs + at), kind);
            x += length;
        }
    }
    return image;
}

static void blit(uint32_t *to, const rl_image_t *image, int x, int y) {
    const uint32_t *from = (const uint32_t *)(const void *)image->data;
    const int x0 = x < 0 ? -x : 0, y0 = y < 0 ? -y : 0;
    const int x1 = image->width < screen_w - x ? image->width : screen_w - x, y1 = image->height < screen_h - y ? image->height : screen_h - y;
    for (int row = y0; row < y1; ++row) {
        const uint32_t *source = from + (size_t)row * image->width;
        uint32_t *target = to + (size_t)(y + row) * screen_w + x;
        for (int i = x0; i < x1; ++i) {
            const uint32_t c = source[i], a = c >> 24;
            if (a == 255) target[i] = c;
            else if (a) {
                target[i] = c + gw_scaled(target[i], 255 - a);
            }
        }
    }
}

int rl_backgrnd_create(int width, int height) {
    if (width < 1 || height < 1 || width > MAX_EDGE || height > MAX_EDGE) return -1;
    const size_t size = (size_t)width * height * 4;
    uint32_t *under = cleared(size), *over = cleared(size);
    if (!under || !over) { gwlua_free(under); gwlua_free(over); return -1; }        /* the one shown stays */
    rl_backgrnd_destroy();
    background = under; screen = over;
    screen_w = width; screen_h = height; stale = 1;
    return 0;
}

void rl_backgrnd_destroy(void) {
    gwlua_free(background); gwlua_free(screen);
    background = screen = NULL;
    screen_w = screen_h = body_x = body_w = body_h = 0;
}

void rl_backgrnd_clear(uint16_t colour_) { (void)colour_; if (background) memset(background, 0, (size_t)screen_w * screen_h * 4); stale = 1; }
void rl_backgrnd_scroll(int dx, int dy) { (void)dx; (void)dy; }
uint16_t *rl_backgrnd_fb(int *width, int *height) {
    if (width) *width = screen_w;
    if (height) *height = screen_h;
    return NULL;                            /* the engine keeps it and never draws there itself */
}

/* A body drawn with no clear pixel at all, its four corners of one colour (Sleep Walker: white paper around a round case): what that colour
 * covers from the corners inwards is clear. More than a tenth of the picture is no corner: then nothing changes. */
static void clear_corners(int x0, int w, int h) {
    uint32_t *at = background + x0;
    const size_t row = (size_t)screen_w;
    const uint32_t paper = at[0];
    for (int y = 0; y < h; ++y) for (int x = 0; x < w; ++x) if (at[y * row + x] >> 24 != 255) return;
    if (at[w - 1] != paper || at[(h - 1) * row] != paper || at[(h - 1) * row + w - 1] != paper) return;
    const int most = w * h / 10;
    int *found = malloc(((size_t)most + 4) * sizeof *found), count = 0, done = 0;
    if (!found) return;
    const int corners[4][2] = {{0, 0}, {w - 1, 0}, {0, h - 1}, {w - 1, h - 1}};
    for (int i = 0; i < 4; ++i) {
        const int place = corners[i][1] * w + corners[i][0];
        if (at[corners[i][1] * row + corners[i][0]]) { found[count++] = place; at[corners[i][1] * row + corners[i][0]] = 0; }
    }
    while (done < count && count < most) {
        const int x = found[done] % w, y = found[done] / w;
        const int next[4][2] = {{x - 1, y}, {x + 1, y}, {x, y - 1}, {x, y + 1}};
        ++done;
        for (int i = 0; i < 4 && count < most; ++i) {
            const int nx = next[i][0], ny = next[i][1];
            if (nx < 0 || ny < 0 || nx >= w || ny >= h || at[ny * row + nx] != paper) continue;
            at[ny * row + nx] = 0;
            found[count++] = ny * w + nx;
        }
    }
    if (count >= most) for (int i = 0; i < count; ++i) at[(found[i] / w) * row + found[i] % w] = paper;
    free(found);
}

/* The engine draws only the body this way, once, on the screen it has just cleared. */
void rl_image_blit_nobg(const rl_image_t *image, int x, int y) {
    if (!image || !background) return;
    blit(background, image, x, y);
    body_x = x < 0 ? 0 : x; body_w = image->width; body_h = image->height; stale = 1;
    if (x >= 0 && y == 0 && body_w > 1 && body_h > 1 && body_w <= screen_w - x && body_h <= screen_h) clear_corners(x, body_w, body_h);
}

void rl_sprite_init(void) { sprite_count = drawn_count = 0; shift_x = shift_y = 0; stale = 1; }

rl_sprite_t *rl_sprite_create(void) {
    rl_sprite_t *sprite = sprite_count < MAX_SPRITES ? keep(sizeof *sprite) : NULL;
    if (sprite) sprites[sprite_count++] = sprite;
    return sprite;
}

void rl_sprites_translate(int x, int y) { shift_x = x; shift_y = y; }

int gw_picture_left(void) { return body_x; }

int gw_picture_draw(GwPicture *out) {
    int kept = 0, count = 0, changed;
    memset(out, 0, sizeof *out);
    if (!screen || body_w < 1 || body_h < 1) return 0;
    for (int i = 0; i < sprite_count; ++i) if (!(sprites[i]->flags & RL_SPRITE_UNUSED)) sprites[kept++] = sprites[i];
    sprite_count = kept;
    /* By layer, and by age within a layer: an insertion sort, on a list that is in order already but for what was just made. */
    for (int i = 1; i < sprite_count; ++i) {
        rl_sprite_t *sprite = sprites[i];
        int j = i;
        for (; j > 0 && sprites[j - 1]->layer > sprite->layer; --j) sprites[j] = sprites[j - 1];
        sprites[j] = sprite;
    }
    for (int i = 0; i < sprite_count; ++i)
        if (sprites[i]->image && !(sprites[i]->flags & RL_SPRITE_INVISIBLE)) {
            memset(&wanted[count], 0, sizeof wanted[count]);
            wanted[count].image = sprites[i]->image;
            wanted[count].x = shift_x + sprites[i]->x; wanted[count].y = shift_y + sprites[i]->y;
            ++count;
        }
    changed = stale || count != drawn_count || memcmp(wanted, drawn, (size_t)count * sizeof *wanted);
    if (changed) {
        memcpy(drawn, wanted, (size_t)count * sizeof *wanted);
        drawn_count = count; stale = 0;
        memcpy(screen, background, (size_t)screen_w * screen_h * 4);
        for (int i = 0; i < count; ++i)     /* a place far outside the screen draws nothing, and must not overflow */
            if (drawn[i].x > -MAX_EDGE && drawn[i].x < MAX_EDGE && drawn[i].y > -MAX_EDGE && drawn[i].y < MAX_EDGE)
                blit(screen, drawn[i].image, drawn[i].x, drawn[i].y);
    }
    out->pixels = screen + body_x; out->stride = screen_w;
    out->width = body_w < screen_w - body_x ? body_w : screen_w - body_x;
    out->height = body_h < screen_h ? body_h : screen_h;
    return changed;
}

void gw_picture_reset(void) {
    while (owned) { Owned *next = owned->next; gwlua_free(owned); owned = next; }
    rl_backgrnd_destroy();
    rl_sprite_init();
}
