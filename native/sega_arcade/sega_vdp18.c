/* license:BSD-3-Clause
 * copyright-holders:David Haywood
 * Adapted to C from MAME's src/devices/video/315_5313.cpp at 61a222977fd29f22ce11fbea3f7c290fd7ced091; see sega_vdp18.h. */
#include "sega_vdp18.h"
#include <string.h>

enum { DMA = 0x10, DISPLAY = 0x40, LINES_240 = 0x08 };          /* register 1 */

void sega_vdp18_init(sega_vdp18 *v, const sega_vdp18_board *board)
{
    memset(v, 0, sizeof *v);
    v->board = board;
}

/* --- the memories --------------------------------------------------------------------------------------------------------------------- */
static void next_address(sega_vdp18 *v) { v->address = (uint16_t)(v->address + v->regs[15]); }
static void vram_byte(sega_vdp18 *v, uint16_t at, uint8_t value)
{
    uint16_t *word = &v->vram[at >> 1];
    *word = (uint16_t)(at & 1 ? (*word & 0xff00) | value : (*word & 0xff) | value << 8);
}
static void vram_write(sega_vdp18 *v, uint16_t data)
{
    const int wide = v->regs[12] & 1;
    const unsigned base = (v->regs[5] & (wide ? 0x7eu : 0x7fu)) << 9, size = wide ? 0x400 : 0x200;
    if (v->address & 1) data = (uint16_t)(data << 8 | data >> 8);
    v->vram[v->address >> 1] = data;
    if (v->address >= base && v->address < base + size) v->sprites[(v->address & (size - 1)) >> 1] = data;
    next_address(v);
}
static void data_write(sega_vdp18 *v, uint16_t data)
{
    v->pending = 0;
    if (v->fill) {
        vram_byte(v, v->address, (uint8_t)data);
        for (unsigned n = 0; n <= v->fill_length; ++n) { vram_byte(v, v->address ^ 1, (uint8_t)(data >> 8)); next_address(v); }
        v->regs[0x13] = v->regs[0x14] = 0;
        return;
    }
    switch (v->code & 15) {
    case 1: vram_write(v, data); break;
    case 3: v->cram[v->address >> 1 & 0x3f] = data; next_address(v); break;
    case 5: v->vsram[v->address >> 1 & 0x3f] = data; next_address(v); break;
    default: break;
    }
}
static uint16_t data_read(sega_vdp18 *v)
{
    uint16_t value = 0;
    ++v->data_reads;
    v->pending = 0;
    switch (v->code & 15) {
    case 0: value = v->vram[v->address >> 1]; next_address(v); break;
    case 4: value = v->vsram[v->address >> 1 & 0x3f]; next_address(v); break;
    case 8: value = v->cram[v->address >> 1 & 0x3f]; next_address(v); break;
    default: break;                                     /* MAME answers a random word here: nothing can be meant by it */
    }
    return value;
}

/* --- DMA ------------------------------------------------------------------------------------------------------------------------------ */
static uint16_t from_68000(sega_vdp18 *v, uint32_t address)
{
    return address <= 0x3fffff || address >= 0xe00000 ? v->board->read_word(v->board->context, address) : 0;
}
static void dma(sega_vdp18 *v)
{
    const unsigned type = v->regs[0x17] >> 6, kind = v->code & 15, length = v->regs[0x13] | (unsigned)v->regs[0x14] << 8;
    if (!(v->regs[1] & DMA)) return;
    if (type < 2) {
        uint32_t source = (v->regs[0x15] | (uint32_t)v->regs[0x16] << 8 | (uint32_t)(v->regs[0x17] & 0x7f) << 16) << 1;
        unsigned bytes = length << 1 & 0xffff;
        if (!bytes) bytes = 0xffff;
        if (kind != 1 && kind != 3 && kind != 5) return;
        if (kind == 1) v->board->wait(v->board->context, bytes * 1000 / 3500 * 1000);
        for (unsigned n = 0; n < bytes >> 1; ++n) {
            if (kind == 5 && v->address >= 0x80) return;
            const uint16_t word = from_68000(v, source);
            ++v->dma_words;
            if (kind == 1) vram_write(v, word);
            else { (kind == 3 ? v->cram : v->vsram)[v->address >> 1 & 0x3f] = word; next_address(v); }
            source += 2;
            if (source > 0xffffff) source = kind == 1 ? 0xe00000 : 0xfe0000;
        }
        v->regs[0x13] = v->regs[0x14] = 0;
        v->regs[0x15] = (uint8_t)(source >> 1); v->regs[0x16] = (uint8_t)(source >> 9); v->regs[0x17] = (uint8_t)(source >> 17);
    } else if (type == 2) {
        if (kind == 1 || kind == 3 || kind == 5) { v->fill = 1; v->fill_length = (uint16_t)length; }
    } else if (v->code & 0x10 || kind == 1) {
        uint16_t source = (uint16_t)(v->regs[0x15] | v->regs[0x16] << 8);
        for (unsigned n = 0; n < length; ++n, ++source) {
            const uint16_t word = v->vram[source >> 1];
            vram_byte(v, v->address, (uint8_t)(source & 1 ? word : word >> 8));
            next_address(v);
        }
    }
}
static void take_command(sega_vdp18 *v)
{
    v->code = (uint8_t)(v->part1 >> 14 | (v->part2 & 0xf0) >> 2);
    v->address = (uint16_t)((v->part1 & 0x3fff) | (v->part2 & 3) << 14);
}
static void control_write(sega_vdp18 *v, uint16_t data)
{
    v->fill = 0;
    if (v->pending) {
        v->pending = 0;
        v->part2 = data;
        take_command(v);
        if (v->code & 0x20) dma(v);
    } else if ((data & 0xc000) == 0x8000) {
        const unsigned number = data >> 8 & 0x1f;
        if (v->regs[1] & 4 || number <= 10) v->regs[number] = (uint8_t)data;      /* the Master System mode ignores the others */
        v->code = 0; v->address = 0;
    } else {
        v->pending = 1;
        v->part1 = data;
        take_command(v);
    }
}

/* --- the ports ------------------------------------------------------------------------------------------------------------------------- */
uint16_t sega_vdp18_read(sega_vdp18 *v, unsigned offset, unsigned line, unsigned across)
{
    switch (offset >> 2 & 3) {
    case 0: return data_read(v);
    case 1: {
        ++v->status_reads;
        v->pending = 0;
        const int blank = v->vblank || !(v->regs[1] & DISPLAY), side = across > 400 && across <= 460, odd = v->mode & 1 && !v->odd;
        return (uint16_t)(0x3600 | v->interrupt << 7 | v->collision << 5 | odd << 4 | blank << 3 | side << 2);
    }
    default: {
        unsigned row = line + (across > 460);
        row %= 262;
        if (!(v->regs[1] & LINES_240) && row > 0xea) row -= 6;                    /* 00-EA, then E5-FF */
        if (across > 0xf7) across -= 0x49;
        return (uint16_t)((row & 0xff) << 8 | (across & 0xff));
    }
    }
}
void sega_vdp18_write(sega_vdp18 *v, unsigned offset, uint16_t data)
{
    switch (offset >> 2 & 3) {
    case 0: data_write(v, data); break;
    case 1: control_write(v, data); break;
    default: break;
    }
}
void sega_vdp18_line(sega_vdp18 *v, unsigned line)
{
    if (!line) {
        v->vblank = v->collision = 0;
        v->mode = v->regs[12] >> 1 & 3;
        v->odd ^= 1;
    } else if (line == (v->regs[1] & LINES_240 ? 240u : 224u)) v->interrupt = v->vblank = 1;
}

/* --- a line ------------------------------------------------------------------------------------------------------------------------------ */
static unsigned tile_pixel(const sega_vdp18 *v, unsigned code, unsigned x, unsigned y) { return v->vram[(code & 0x7ff) * 16 + 2 * y + (x >> 2)] >> (12 - 4 * (x & 3)) & 15; }

/* The sprites: colour, 40h behind the high tiles or 80h in front of them, at x + 128. */
static void sprite_line(sega_vdp18 *v, int line, uint8_t *out)
{
    const int wide = v->regs[12] & 1;
    const unsigned base = (v->regs[5] & (wide ? 0x7eu : 0x7fu)) << 8;             /* in words */
    int left = wide ? 80 : 64, pixels = wide ? 320 : 256, mask = 0;
    unsigned number = 0, link;
    memset(out, 0, 512);
    do {
        const uint16_t second = v->sprites[(number * 4 + 1) & 0x1ff];
        const int top = (v->sprites[(number * 4) & 0x1ff] & 0x1ff) - 128, height = (second >> 8 & 3) + 1, width = (second >> 10 & 3) + 1;
        link = second & 0x7f;
        if (top <= line && top + 8 * height > line) {
            const uint16_t look = v->vram[(base + number * 4 + 2) & 0x7fff], position = v->vram[(base + number * 4 + 3) & 0x7fff] & 0x1ff;
            if (!position) mask |= 1;
            if (position > 0 && position < 0x40) mask |= 2;
            if (mask == 3) return;
            const int y = look & 0x1000 ? 8 * height - 1 - (line - top) : line - top;
            for (int column = 0; column < width; ++column) {
                const unsigned code = look + (unsigned)((look & 0x800 ? width - 1 - column : column) * height + (y >> 3));
                for (int x = 0; x < 8; ++x) {
                    const unsigned at = (position + 8u * (unsigned)column + (unsigned)x) & 0x1ff, pixel = tile_pixel(v, code, (unsigned)(look & 0x800 ? 7 - x : x), (unsigned)y & 7);
                    if (pixel) {
                        if (out[at]) v->collision = 1;
                        else out[at] = (uint8_t)(pixel | (look >> 13 & 3) << 4 | (look & 0x8000 ? 0x80 : 0x40));
                    }
                    if (!--pixels) return;
                }
            }
        }
        number = link;
        --left;
    } while (left >= 0 && link);
}

typedef struct { uint32_t low[SEGA_VDP18_WIDTH + 16]; uint8_t high[SEGA_VDP18_WIDTH + 16]; } planes;
/* Pixels from `from` to `to` of the tile whose name is `name`, at x. The front plane's high tiles keep what the back one's hold behind their pixels 0. */
static int draw_tile(const sega_vdp18 *v, planes *p, uint16_t name, unsigned y, int from, int to, int x, int front)
{
    for (int n = from; n < to; ++n, ++x) {
        const unsigned pixel = tile_pixel(v, name, (unsigned)(name & 0x800 ? 7 - n : n), name & 0x1000 ? 7 - (y & 7) : y & 7), color = pixel | (unsigned)(name >> 13 & 3) << 4;
        if (!(name & 0x8000)) { if (pixel) p->low[x] = color; }
        else if (front && !pixel) p->high[x] |= 0x80;
        else p->high[x] = (uint8_t)(color | 0x80);
    }
    return x;
}

static void scroll_plane(const sega_vdp18 *v, planes *p, int line, int front, int first, int last, int bugged)
{
    static const uint8_t wide[4] = {32, 64, 64, 128};
    const unsigned across = v->regs[0x10] & 3, down = v->regs[0x10] >> 4 & 3, columns = wide[across];
    unsigned rows = across == 2 ? 1 : down == 0 ? 32 : down == 3 && across != 1 ? 128 : 64;
    if (across == 3 && down == 1) rows = 32;
    const unsigned base = front ? (v->regs[2] & 0x38u) << 10 >> 1 : (v->regs[4] & 7u) << 13 >> 1, table = (v->regs[13] & 0x3fu) << 10 >> 1;
    const unsigned mode = v->regs[11] & 3, row = mode == 0 ? 0 : mode == 1 ? (unsigned)line & 7 : mode == 2 ? (unsigned)line & ~7u : (unsigned)line;
    const int hscroll = v->vram[(table + (front ? 0 : 1) + 2 * row) & 0x7fff], part = 8 - (hscroll & 7), plane = front ? 0 : 1;
    for (int column = first; column < last; ++column) {
        const int by_column = v->regs[11] & 4;
        const unsigned here = v->vsram[by_column ? (column * 2 + plane) & 0x3f : plane];
        const unsigned before = v->vsram[by_column ? ((hscroll & 15 ? column - 1 : column) * 2 + plane) & 0x3f : plane];
        const int bug = front && bugged && hscroll & 15 && column == first;
        const int tiles[3] = {column * 2 + (bug ? 1 : -1), column * 2 + (bug && (hscroll & 15) >= 8 ? 2 : 0), column * 2 + 1};
        int x = column * 16;
        for (int n = 0; n < 3; ++n) {
            const unsigned y = ((n < 2 ? before : here) + (unsigned)line) & (rows * 8 - 1);
            const unsigned at = base + (y >> 3) * columns + ((unsigned)(tiles[n] - (hscroll >> 3)) & (columns - 1));
            x = draw_tile(v, p, v->vram[at & 0x7fff], y, n == 0 ? part : 0, n == 2 ? part : 8, x, front);
        }
    }
}

void sega_vdp18_render(sega_vdp18 *v, unsigned number)
{
    static planes p;
    static uint8_t sprite[512];
    const int line = (int)number, shade = v->regs[12] & 8, wide = v->regs[12] & 1, cells = wide ? 40 : 32;
    if (v->mode == 3) ++v->unsupported;
    sprite_line(v, line, sprite);
    for (int x = 0; x < SEGA_VDP18_WIDTH; ++x) p.low[x] = (v->regs[7] & 0x3f) | 0x20000u;                       /* the backdrop */
    memset(p.high, 0, sizeof p.high);
    if (v->regs[1] & DISPLAY && !(v->regs[0] & 1)) {
        const int bound = (v->regs[0x11] & 0x1f) * 16 > cells * 8 ? cells * 8 : (v->regs[0x11] & 0x1f) * 16, right = v->regs[0x11] & 0x80;
        const int height = v->regs[1] & LINES_240 ? 240 : 224, split = (v->regs[0x12] & 0x1f) * 8 > height ? height : (v->regs[0x12] & 0x1f) * 8;
        int window_first = right ? bound : 0, window_last = right ? cells * 8 : bound, first = right ? 0 : bound, last = right ? bound : cells * 8;
        const int bugged = !right && bound;
        if (v->regs[0x12] & 0x80 ? line >= split : line < split) { window_first = 0; window_last = cells * 8; first = last = 0; }
        scroll_plane(v, &p, line, 0, 0, cells / 2, 0);
        const unsigned base = ((v->regs[3] >> 1 & (wide ? 0x1eu : 0x1fu)) << 11) >> 1, columns = wide ? 64 : 32;
        for (int column = window_first / 16; column < window_last / 16; ++column)
            for (int n = 0; n < 2; ++n)
                draw_tile(v, &p, v->vram[(base + ((unsigned)line >> 3 & 31) * columns + (unsigned)(column * 2 + n)) & 0x7fff], (unsigned)line & 7, 0, 8, column * 16 + 8 * n, 1);
        scroll_plane(v, &p, line, 1, first / 16, last / 16, bugged);
        for (int pass = 0; pass < 3; ++pass)                                    /* the low sprites, the high tiles, the high sprites */
            for (int x = 0; x < SEGA_VDP18_WIDTH; ++x) {
                const uint8_t own = sprite[x + 128], high = p.high[x], color = own & 0x3f;
                if (pass == 1) { if (high & 0x80 && high & 15) p.low[x] = high & 0x3f; }
                else if (!(own & (pass ? 0x80 : 0x40)) || (shade && color >= 0x3e)) continue;                    /* 3e and 3f change the light of what is below */
                else p.low[x] = color;
            }
    }
    for (int x = 0; x < SEGA_VDP18_WIDTH; ++x) v->line[x] = (uint16_t)((p.low[x] & 0x3f) | (p.low[x] & 0x20000 ? 0 : 0x100));
}

uint32_t sega_vdp18_color(const sega_vdp18 *v, unsigned number)
{
    static const uint8_t level[8] = {0, 52, 87, 116, 144, 172, 206, 255};
    const uint16_t word = v->cram[number & 0x3f];
    return (uint32_t)level[word >> 1 & 7] << 16 | (uint32_t)level[word >> 5 & 7] << 8 | level[word >> 9 & 7];
}

/* --- state ------------------------------------------------------------------------------------------------------------------------ */
static uint8_t *put_words(uint8_t *p, const uint16_t *words, unsigned count) { for (unsigned n = 0; n < count; ++n) { *p++ = (uint8_t)words[n]; *p++ = (uint8_t)(words[n] >> 8); } return p; }
static const uint8_t *take_words(const uint8_t *p, uint16_t *words, unsigned count) { for (unsigned n = 0; n < count; ++n, p += 2) words[n] = (uint16_t)(p[0] | p[1] << 8); return p; }
void sega_vdp18_state_get(const sega_vdp18 *v, uint8_t *block)
{
    const uint16_t words[4] = {v->part1, v->part2, v->address, v->fill_length};
    const uint8_t bytes[8] = {v->code, v->pending, v->fill, v->collision, v->interrupt, v->vblank, v->mode, v->odd};
    memset(block, 0, SEGA_VDP18_STATE_BYTES);
    uint8_t *p = put_words(put_words(put_words(put_words(block, v->vram, 0x8000), v->sprites, 0x200), v->cram, 0x40), v->vsram, 0x40);
    memcpy(p, v->regs, 0x20);
    memcpy(put_words(p + 0x20, words, 4), bytes, 8);
}
int sega_vdp18_state_check(const uint8_t *block)
{
    const uint8_t *p = block + 0x10000 + 0x400 + 0x80 + 0x80 + 0x20 + 8;
    return p[0] < 64 && p[1] <= 1 && p[2] <= 1 && p[3] <= 1 && p[4] <= 1 && p[5] <= 1 && p[6] <= 3 && p[7] <= 1;
}
void sega_vdp18_state_set(sega_vdp18 *v, const uint8_t *block)
{
    uint16_t words[4];
    const uint8_t *p = take_words(take_words(take_words(take_words(block, v->vram, 0x8000), v->sprites, 0x200), v->cram, 0x40), v->vsram, 0x40);
    memcpy(v->regs, p, 0x20);
    p = take_words(p + 0x20, words, 4);
    v->part1 = words[0]; v->part2 = words[1]; v->address = words[2]; v->fill_length = words[3];
    v->code = p[0]; v->pending = p[1]; v->fill = p[2]; v->collision = p[3]; v->interrupt = p[4]; v->vblank = p[5]; v->mode = p[6]; v->odd = p[7];
}
