/* The Konami boards of MAME's src/mame/konami/tmnt2.cpp: Punk Shot, Thunder Cross II, Lightning Fighters, Bells & Whistles, Sunset Riders, Turtles in Time.
 *
 * The memory maps, the wiring, the order of the layers and the simulations of the two protection chips follow that file (BSD-3-Clause, copyright-holders: Nicola
 * Salmoria), the priority encoder src/mame/konami/k053251.cpp (BSD-3-Clause, Fabio Priuli, Acho A. Tang, R. Belmont), the shadows and the dimming
 * src/emu/dipalette.cpp and src/lib/util/palette.cpp (BSD-3-Clause, Aaron Giles), at the revision of the Konami catalogue; see licenses/konami-machine.md.
 *
 * A write to the 052109 cuts the picture: what is above the line in progress is drawn as everything stood before it, as in MAME. */
#include "konami_internal.h"
#include "konami_zoom.h"

enum { PUNKSHOT, LGTNFGHT, BLSWHSTL, SSRIDERS, TMNT2, THNDRX2 };
static int kind;                                                /* constant after init */
int konami_layer_base[3], konami_sprite_base;
static int back_base;
static int layer_priority[3];                                   /* sorted: the lowest layer first */

uint16_t konami_big(const uint8_t *p) { return (uint16_t)(p[0] << 8 | p[1]); }
void konami_store(uint8_t *p, uint16_t value, uint16_t mask)
{
    if (mask & 0xff00) p[0] = (uint8_t)(value >> 8);
    if (mask & 0x00ff) p[1] = (uint8_t)value;
}

/* ------------------------------------------------------------------ the wiring */

static void tile(void *board, int layer, unsigned bank, k052109_tile *t)
{
    (void)board;
    const unsigned color = t->color;
    if (kind == BLSWHSTL) t->code |= (color & 0x01) << 8 | (color & 0x10) << 5 | (color & 0x0c) << 8 | bank << 12 | (unsigned)M.tile_bank << 14;
    else t->code |= (color & 0x03) << 8 | (color & 0x10) << 6 | (color & 0x0c) << 9 | bank << 13;
    t->color = (unsigned)konami_layer_base[layer] + (color >> 5 & 7);
}

uint32_t konami_sprite_mask(int priority)
{
    if (priority <= layer_priority[2]) return 0;
    if (priority <= layer_priority[1]) return 0xf0;
    if (priority <= layer_priority[0]) return 0xf0 | 0xcc;
    return 0xf0 | 0xcc | 0xaa;
}

/* From the two priority bits of the sprite's colour. */
static uint32_t sprite_mask(unsigned color) { return konami_sprite_mask(0x20 | (int)((color & 0x60) >> 2)); }

static void sprite960(void *board, k051960_sprite *s)
{
    (void)board;
    s->priority = sprite_mask(s->color);
    if (kind == PUNKSHOT) s->code |= (s->color & 0x10) << 9;
    s->color = (unsigned)konami_sprite_base + (s->color & 0x0f);
}
static void sprite245(void *board, k053245_sprite *s)
{
    (void)board;
    s->priority = sprite_mask(s->color);
    s->color = (unsigned)konami_sprite_base + (s->color & 0x1f);
}

static int init(void)
{
    static const char *const names[] = {"punkshot", "lgtnfght", "blswhstl", "ssriders", "tmnt2", "thndrx2"};
    kind = -1;
    for (int n = 0; n < 6; n++) if (!strcmp(M.type->name, names[n])) kind = n;
    if (kind < 0 || !M.rom.k053260_size || M.rom.k053260_size & (M.rom.k053260_size - 1)) return 0;
    memset(M.eeprom.data, 0xff, ER5911_BYTES);                  /* a blank chip, or the starting contents of the romset */
    if (M.rom.eeprom_size == ER5911_BYTES) memcpy(M.eeprom.data, M.rom.eeprom, ER5911_BYTES);
    if (!k052109_init(&M.tiles, M.rom.tiles, M.rom.tiles_size, tile, NULL)) return 0;
    if (kind == PUNKSHOT || kind == THNDRX2) return k051960_init(&M.sprites, M.rom.sprites, M.rom.sprites_size, 0, sprite960, NULL);
    if (!k053245_init(&M.objects, M.rom.sprites, M.rom.sprites_size, sprite245, NULL)) return 0;
    M.objects.z_rejection = M.type->z_rejection;
    return 1;
}

/* The cabinet switched on. The EEPROM keeps its contents. */
static void reset(void)
{
    er5911_reset(&M.eeprom, M.type->main_clock / 1000);
    k053260_init(&M.pcm, M.rom.k053260, M.rom.k053260_size);
    k054000_reset(&M.hits);
    if (M.objects.pixels) k053245_reset(&M.objects);
    memset(M.objects.ram, 0, sizeof M.objects.ram); memset(M.objects.buffer, 0, sizeof M.objects.buffer);
    memset(M.sprite_ram, 0, sizeof M.sprite_ram); memset(M.mixer, 0, sizeof M.mixer);
    memset(M.protection, 0, sizeof M.protection); memset(M.extra, 0, sizeof M.extra);
    M.last_irq = M.dim_c = M.dim_v = M.tile_bank = 0;
    M.random = 0x2545f491;
    M.nmi_blocked = 0;
    M.nmi_line = 1;                                             /* the Z80's /NMI goes low with the reset: an edge, and no other before the program clears it */
    M.nmi_at = M.type->z80_arm ? 0 : KONAMI_NEVER;
}

static void update_irq(void) { rr_sched_set_level(&M.sched, 0, M.tiles.irq ? (unsigned)M.type->irq_level : 0); }

/* ------------------------------------------------------------------ the sound side */

/* The first Z80 clock at which SH1 rises after `clock`: the 053260 raises it every 64 of its clocks, from its 16th. */
static uint64_t next_rise(uint64_t clock)
{
    uint64_t n = konami_ym_clock(clock) / 64;
    for (n = n ? n - 1 : 0;; n++) {
        const uint64_t ticks = 16 + 64 * n, at = ticks / M.type->ym_clock * M.type->sound_clock + (ticks % M.type->ym_clock * M.type->sound_clock + M.type->ym_clock - 1) / M.type->ym_clock;
        if (at > clock) return at;
    }
}

static uint8_t z80_read(uint16_t address, uint64_t now)
{
    const board_type *t = M.type;
    const uint16_t ym = kind == THNDRX2 ? (uint16_t)(address & ~0x10) : address;
    if ((uint16_t)(ym - t->z80_ym) < 2) { konami_sound_until(now); return cps1_opm_read(M.opm, ym & 1, konami_ym_clock(now)); }
    if ((uint16_t)(address - t->z80_pcm) < 0x30) { konami_sound_until(now); return k053260_read(&M.pcm, address - t->z80_pcm); }
    return 0;
}

static void z80_write(uint16_t address, uint8_t value, uint64_t now)
{
    const board_type *t = M.type;
    const uint16_t ym = kind == THNDRX2 ? (uint16_t)(address & ~0x10) : address;
    if ((uint16_t)(ym - t->z80_ym) < 2) { konami_sound_until(now); cps1_opm_write(M.opm, ym & 1, value, konami_ym_clock(now)); return; }
    if ((uint16_t)(address - t->z80_pcm) < 0x30) { konami_sound_until(now); k053260_write(&M.pcm, address - t->z80_pcm, value); return; }
    if (t->z80_arm && address == t->z80_arm) {
        /* The flip-flop of /NMI is cleared; SH1 sets it again, not before four clocks (MAME's, from the notes of another board). The write is the end of the instruction. */
        enum { WRITE_AT = 10, BLOCKED = 4 };
        M.nmi_line = 0;
        M.nmi_blocked = now + WRITE_AT + BLOCKED;
        M.nmi_at = next_rise(M.nmi_blocked);
        rr_bz0_ops.end_slice();
    }
}

static void sound_irq(void) { konami_catch_up_sound(); rr_bz0_ops.pulse_irq(); }
void konami_sound_irq_edge(unsigned bit, int rising)
{
    if (M.last_irq != bit && (int)bit == rising) sound_irq();
    M.last_irq = (uint8_t)bit;
}

/* ------------------------------------------------------------------ the chips on the 68000's bus */

static void draw_to(int last);
int konami_line(void) { return (int)((konami_now() / konami_line_clocks() + VBLANK_LINE) % LINES); }

static uint16_t tiles_read(uint32_t offset, uint16_t mask)
{
    return mask & 0xff00 ? (uint16_t)(k052109_read(&M.tiles, offset) << 8) : k052109_read(&M.tiles, offset + 0x2000);       /* a word access reaches the first half alone */
}
static void tiles_write(uint32_t offset, uint16_t value, uint16_t mask)
{
    const int line = konami_line();
    if (line > TOP_LINE && line <= VBLANK_LINE) draw_to(line - 1);
    if (mask & 0xff00) k052109_write(&M.tiles, offset, (uint8_t)(value >> 8));
    else k052109_write(&M.tiles, offset + 0x2000, (uint8_t)value);
    update_irq();
}

/* The 053245 has a word in eight of the 16 KiB: A1, A5 and A6 do not reach it. */
static int object_word(uint32_t word) { return word & 0x31 ? -1 : (int)((word & 0x0e) >> 1 | (word & 0x1fc0) >> 3); }
static uint16_t objects_read(uint32_t address)
{
    const uint32_t word = address >> 1 & 0x1fff;
    const int inside = object_word(word);
    return inside < 0 || kind == TMNT2 ? konami_big(M.sprite_ram + 2 * word) : M.objects.ram[inside];
}
static void objects_write(uint32_t address, uint16_t value, uint16_t mask)
{
    const uint32_t word = address >> 1 & 0x1fff;
    const int inside = object_word(word);
    konami_store(M.sprite_ram + 2 * word, value, mask);
    if (inside >= 0) M.objects.ram[inside] = (uint16_t)((M.objects.ram[inside] & ~mask) | (value & mask));
}
static uint16_t object_regs_read(uint32_t address)
{
    const unsigned reg = address >> 1 & 0x0e;
    const uint8_t low = k053244_read(&M.objects, reg + 1);
    return (uint16_t)(k053244_read(&M.objects, reg) << 8 | low);
}
static void object_regs_write(uint32_t address, uint16_t value, uint16_t mask)
{
    const unsigned reg = address >> 1 & 0x0e;
    if (mask & 0xff00) k053244_write(&M.objects, reg, (uint8_t)(value >> 8));
    if (mask & 0x00ff) k053244_write(&M.objects, reg + 1, (uint8_t)value);
}

static uint16_t pair960_read(uint32_t address, uint16_t mask, int ram)
{
    const uint64_t ticks = konami_video_ticks(konami_now());
    uint16_t value = 0;
    if (mask & 0xff00) value = (uint16_t)((ram ? k051960_ram_read(&M.sprites, address & 0x3ff) : k051937_read(&M.sprites, address & 7, ticks)) << 8);
    if (mask & 0x00ff) value |= ram ? k051960_ram_read(&M.sprites, (address & 0x3ff) + 1) : k051937_read(&M.sprites, (address & 7) + 1, ticks);
    return value;
}
static void pair960_write(uint32_t address, uint16_t value, uint16_t mask, int ram)
{
    if (mask & 0xff00) { if (ram) k051960_ram_write(&M.sprites, address & 0x3ff, (uint8_t)(value >> 8)); else k051937_write(&M.sprites, address & 7, (uint8_t)(value >> 8)); }
    if (mask & 0x00ff) { if (ram) k051960_ram_write(&M.sprites, (address & 0x3ff) + 1, (uint8_t)value); else k051937_write(&M.sprites, (address & 7) + 1, (uint8_t)value); }
}

static uint16_t pcm_read(uint32_t address) { konami_catch_up_sound(); return k053260_main_read(&M.pcm, address >> 1); }
static void pcm_write(uint32_t address, uint16_t value, uint16_t mask) { if (mask & 0x00ff) { konami_catch_up_sound(); k053260_main_write(&M.pcm, address >> 1, (uint8_t)value); } }

/* DO and ready on the bits `shift` and up; on Sunset Riders and Turtles in Time bit 3 is the vertical blank. */
static uint16_t eeprom_port(int port, unsigned shift)
{
    uint16_t value = (uint16_t)((M.port[port] & ~(3u << shift)) | er5911_read(&M.eeprom, konami_now()) << shift);
    if (kind == SSRIDERS || kind == TMNT2) {
        const int line = konami_line();
        value = (uint16_t)((value & ~8u) | (line >= VBLANK_LINE || line < TOP_LINE ? 8u : 0u));
    }
    return value;
}

/* ------------------------------------------------------------------ the protections, simulated after MAME's */

static uint16_t ssriders_protection(void)
{
    const uint8_t *ram = M.ram[0];                              /* 104000 */
    const uint16_t data = konami_big(ram + 0x1a0a), command = konami_big(ram + 0x18fc);
    switch (command) {
    case 0x100b: return 0x0064;
    case 0x6003: return data & 0x000f;
    case 0x6004: return data & 0x001f;
    case 0x6000: return data & 0x0001;
    case 0x0000: case 0x6007: return data & 0x00ff;
    case 0x8abc: {                                              /* the collision table */
        const int at = -(int)konami_big(ram + 0x1818);
        return (uint16_t)(((at / 8 - 4) & 0x1f) * 0x40 + (((konami_big(ram + 0x1cb0) + konami_big(ram + 0x00c8) - 6) / 8 + 12) & 0x3f));
    }
    default: return 0xffff;
    }
}
static void ssriders_order_sprites(void)
{
    unsigned hardware = 1;
    for (unsigned logical = 1; logical < 0x100; logical <<= 1)
        for (int n = 0; n < 128; n++)
            if (objects_read(0x180006u + 128u * (uint32_t)n) >> 8 == logical) { M.objects.ram[8 * n] = (uint16_t)((M.objects.ram[8 * n] & 0xff00) | (hardware & 0xff)); hardware++; }
}

static uint16_t tmnt2_word(uint32_t address)
{
    if (address <= 0x07ffff) return konami_big(M.rom.maincpu + address);
    if (address >= 0x104000 && address <= 0x107fff) return konami_big(M.ram[0] + (address - 0x104000));
    if (address >= 0x180000 && address <= 0x183fff) return konami_big(M.sprite_ram + (address - 0x180000));
    return 0;
}
static void tmnt2_put(uint32_t address, uint16_t value)
{
    if (address >= 0x180000 && address <= 0x183fff) objects_write(address, value, 0xffff);
    else if (address >= 0x104000 && address <= 0x107fff) konami_store(M.ram[0] + (address - 0x104000), value, 0xffff);
}
static int zoomed(int offset, int zoom)
{
    int z = zoom - 0x4f00;
    if (z > 0) return offset + (int)(konami_zoom[z >> 8] * offset / 599.250121);
    if (z < 0) {
        z = (z >> 3) + (z >> 4) + (z >> 5) + (z >> 6) + zoom;
        return z > 0 ? offset * z / 0x4f00 : 0;
    }
    return offset;
}
/* The 053990: it makes a sprite from a cell in ROM and the object it belongs to. */
static void tmnt2_protection(void)
{
    const uint8_t *p = M.protection;
    const uint16_t control = konami_big(p + 16);
    if ((control & 0xff00) != 0x8200) return;
    const uint32_t source = (konami_big(p) | (uint32_t)(konami_big(p + 2) & 0xff) << 16) & ~1u, target = (konami_big(p + 4) | (uint32_t)(konami_big(p + 6) & 0xff) << 16) & ~1u;
    const uint32_t object = (konami_big(p + 8) | (uint32_t)(konami_big(p + 10) & 0xff) << 16) & ~1u;
    const int z_lock = (control & 0xff) == 1;
    uint16_t cell[4], mod[24];
    for (uint32_t n = 0; n < 4; n++) cell[n] = tmnt2_word(source + 2 * n);
    for (uint32_t n = 0; n < 24; n++) mod[n] = tmnt2_word(object + 2 * n);
    uint32_t attribute = cell[1] >> 2 & 0x3f00, second = cell[1] & 0x380;
    const uint32_t color = cell[1] & 0x1f, other = mod[21] >> 8, chosen = color != 0x0f && other <= 0x1f && !z_lock ? other : color;
    int x = (int16_t)cell[2], y = (int16_t)cell[3];
    const uint16_t flags = mod[0];
    second |= flags & 0x60;
    const int keep_aspect = (flags & 0x14) == 0x14, lock = (flags & 0x3b) == 0x20;
    if (flags & 0x8000) attribute |= 0x8000;
    if (keep_aspect) attribute |= 0x4000;
    if (flags & 0x4000) { attribute ^= 0x1000; x = -x; }
    const int zoom_x = mod[14], zoom_y = keep_aspect ? zoom_x : mod[15];
    if (!lock) { x = zoomed(x, zoom_x); y = zoomed(y, zoom_y); }
    if (!z_lock) y += (int16_t)mod[8];
    x += (int16_t)mod[6];
    y += (int16_t)mod[7];
    tmnt2_put(target, (uint16_t)attribute);
    tmnt2_put(target + 4, cell[0]);
    tmnt2_put(target + 8, (uint16_t)y);
    tmnt2_put(target + 12, (uint16_t)x);
    tmnt2_put(target + 24, (uint16_t)(second | chosen));
}

/* ------------------------------------------------------------------ the 68000's maps */

/* The parts a board may have, each at its own place; `address` is even. */
typedef struct { uint32_t palette, tiles, objects, object_regs, pair960, pcm, mixer, hits; int tiles_a12; } places;
static const places map[] = {
    [PUNKSHOT] = {.palette = 0x090000, .tiles = 0x100000, .pair960 = 0x110000, .pcm = 0x0a0040, .mixer = 0x0a0060},
    [LGTNFGHT] = {.palette = 0x080000, .tiles = 0x100000, .objects = 0x0b0000, .object_regs = 0x0c0000, .pcm = 0x0a0020, .mixer = 0x0e0000},
    [BLSWHSTL] = {.palette = 0x400000, .tiles = 0x180000, .tiles_a12 = 1, .objects = 0x300000, .object_regs = 0x680000, .pcm = 0x780600, .mixer = 0x780700, .hits = 0x500000},
    [SSRIDERS] = {.palette = 0x140000, .tiles = 0x600000, .tiles_a12 = 1, .objects = 0x180000, .object_regs = 0x5a0000, .pcm = 0x5c0600, .mixer = 0x5c0700},
    [TMNT2] = {.palette = 0x140000, .tiles = 0x600000, .tiles_a12 = 1, .objects = 0x180000, .object_regs = 0x5a0000, .pcm = 0x5c0600, .mixer = 0x5c0700},
    [THNDRX2] = {.palette = 0x200000, .tiles = 0x600000, .pair960 = 0x700000, .pcm = 0x400000, .mixer = 0x300000, .hits = 0x500000},
};
static int in(uint32_t address, uint32_t start, uint32_t bytes) { return start && address - start < bytes; }

static uint16_t port_read(uint32_t address)
{
    switch (kind) {
    case PUNKSHOT:
        switch (address) {
        case 0x0a0000: return M.port[KONAMI_DSW1_DSW2];
        case 0x0a0002: return M.port[KONAMI_COINS_DSW3];
        case 0x0a0004: return M.port[KONAMI_P3_P4];
        case 0x0a0006: return M.port[KONAMI_P1_P2];
        case 0xfffffc: case 0xfffffe:                           /* nobody knows what is there: MAME answers with chance, here it is a part of the state */
            M.random ^= M.random << 13; M.random ^= M.random >> 17; M.random ^= M.random << 5;
            return (uint16_t)M.random;
        default: return 0;
        }
    case LGTNFGHT:
        switch (address) {
        case 0x0a0000: return M.port[KONAMI_COINS];
        case 0x0a0002: return M.port[KONAMI_P1];
        case 0x0a0004: return M.port[KONAMI_P2];
        case 0x0a0006: return M.port[KONAMI_DSW1];
        case 0x0a0008: return M.port[KONAMI_DSW2];
        case 0x0a0010: return M.port[KONAMI_DSW3];
        default: return 0;
        }
    case BLSWHSTL:
        switch (address) {
        case 0x700000: return M.port[KONAMI_P1];
        case 0x700002: return M.port[KONAMI_P2];
        case 0x700004: return M.port[KONAMI_COINS];
        case 0x700006: return eeprom_port(KONAMI_EEPROM, 0);
        default: return 0;
        }
    case THNDRX2:
        switch (address) {
        case 0x500200: return M.port[KONAMI_P1_COINS];
        case 0x500202: return eeprom_port(KONAMI_P2_EEPROM, 8);
        default: return 0;
        }
    default:
        switch (address) {
        case 0x1c0000: return M.port[KONAMI_P1];
        case 0x1c0002: return M.port[KONAMI_P2];
        case 0x1c0004: return M.port[KONAMI_P3];
        case 0x1c0006: return M.port[KONAMI_P4];
        case 0x1c0100: return M.port[KONAMI_COINS];
        case 0x1c0102: return eeprom_port(KONAMI_EEPROM, 0);
        case 0x1c0800: return kind == SSRIDERS ? ssriders_protection() : konami_big(M.protection);
        default: break;
        }
        if (in(address, 0x1c0500, 0x80)) return konami_big(M.extra + (address & 0x7e));
        if (kind == TMNT2 && in(address, 0x1c0800, 0x20)) return konami_big(M.protection + (address & 0x1e));
        return 0;
    }
}

static uint16_t bus_read(uint32_t address, uint16_t mask)
{
    const places *at = &map[kind];
    if (in(address, at->palette, 0x1000)) return konami_big(M.palette + (address & 0xffe));
    if (in(address, at->tiles, at->tiles_a12 ? 0x4000 : 0x8000)) return tiles_read(at->tiles_a12 ? address >> 1 & 0x1fff : konami_tile_offset(address), mask);
    if (in(address, at->objects, 0x4000)) return objects_read(address);
    if (in(address, at->object_regs, 0x20)) return object_regs_read(address);
    if (in(address, at->pair960, 8)) return pair960_read(address, mask, 0);
    if (in(address, at->pair960 ? at->pair960 + 0x400 : 0, 0x400)) return pair960_read(address, mask, 1);
    if (in(address, at->pcm, 4)) return pcm_read(address);
    if (in(address, at->hits, 0x40)) return k054000_read(&M.hits, address >> 1);
    return port_read(address);
}

static void output_write(uint32_t address, uint16_t value, uint16_t mask)
{
    const int low = mask & 0x00ff;
    switch (kind) {
    case PUNKSHOT:
        if (address == 0x0a0020 && low) { konami_sound_irq_edge(value >> 2 & 1, 0); k052109_set_rmrd(&M.tiles, value & 8); }
        return;
    case LGTNFGHT:
        if (address == 0x0a0018 && low) { konami_sound_irq_edge(value >> 2 & 1, 1); k052109_set_rmrd(&M.tiles, value & 8); }
        return;
    case THNDRX2:
        if (address == 0x500100 && low) { er5911_write(&M.eeprom, value, konami_now()); konami_sound_irq_edge(value >> 5 & 1, 1); k052109_set_rmrd(&M.tiles, value & 0x40); }
        return;
    case BLSWHSTL:
        if (address == 0x700200 && low) er5911_write(&M.eeprom, value, konami_now());
        else if (address == 0x700300 && low) { k052109_set_rmrd(&M.tiles, value & 8); M.tile_bank = value >> 7 & 1; }
        else if (address == 0x780604) sound_irq();
        return;
    default:
        if (address == 0x1c0200 && low) {
            er5911_write(&M.eeprom, value, konami_now());
            M.dim_c = value & 0x18;                             /* how the shadows and the dimming combine */
            M.objects.rom_bank = (uint8_t)((value >> 5 & 1) << 2);
        } else if (address == 0x1c0300 && low) { k052109_set_rmrd(&M.tiles, value & 8); M.dim_v = value >> 4 & 7; }
        else if (address == 0x5c0604) sound_irq();
        else if (in(address, 0x1c0500, 0x80)) konami_store(M.extra + (address & 0x7e), value, mask);
        else if (kind == SSRIDERS && address == 0x1c0802) ssriders_order_sprites();
        else if (kind == TMNT2 && in(address, 0x1c0800, 0x20)) {
            konami_store(M.protection + (address & 0x1e), value, mask);
            if (address == 0x1c0818 && mask & 0xff00) tmnt2_protection();
        }
        return;
    }
}

static void bus_write(uint32_t address, uint16_t value, uint16_t mask)
{
    const places *at = &map[kind];
    if (in(address, at->palette, 0x1000)) konami_store(M.palette + (address & 0xffe), value, mask);
    else if (in(address, at->tiles, at->tiles_a12 ? 0x4000 : 0x8000)) tiles_write(at->tiles_a12 ? address >> 1 & 0x1fff : konami_tile_offset(address), value, mask);
    else if (in(address, at->objects, 0x4000)) objects_write(address, value, mask);
    else if (in(address, at->object_regs, 0x20)) object_regs_write(address, value, mask);
    else if (in(address, at->pair960, 8)) pair960_write(address, value, mask, 0);
    else if (in(address, at->pair960 ? at->pair960 + 0x400 : 0, 0x400)) pair960_write(address, value, mask, 1);
    else if (in(address, at->pcm, 4)) pcm_write(address, value, mask);
    else if (in(address, at->mixer, 0x20)) { if (mask & 0x00ff) M.mixer[address >> 1 & 15] = value & 0x3f; }
    else if (in(address, at->hits, 0x40)) { if (mask & 0x00ff) k054000_write(&M.hits, address >> 1, (uint8_t)value); }
    else output_write(address, value, mask);
}

/* ------------------------------------------------------------------ the picture */

/* What the 053251 makes of its registers, then the layers from the lowest to the highest: the largest number is the lowest. */
void konami_draw_layers(const mixer_wiring *wiring, int first, int last)
{
    const int width = M.type->width, left = M.type->left, extent = 2 * left + width;
    const int bases[5] = {32 * (M.mixer[9] & 3), 32 * (M.mixer[9] >> 2 & 3), 32 * (M.mixer[9] >> 4 & 3), 16 * (M.mixer[10] & 7), 16 * (M.mixer[10] >> 3 & 7)};
    int layer[3];
    back_base = bases[wiring->back]; konami_sprite_base = bases[wiring->sprites];
    for (int n = 0; n < 3; n++) { konami_layer_base[n] = bases[wiring->layer[n]]; layer[n] = n; layer_priority[n] = M.mixer[wiring->layer[n]]; }
    for (int a = 0; a < 2; a++)
        for (int b = a + 1; b < 3; b++)
            if (layer_priority[a] < layer_priority[b]) {
                const int l = layer[a], p = layer_priority[a];
                layer[a] = layer[b]; layer_priority[a] = layer_priority[b]; layer[b] = l; layer_priority[b] = p;
            }
    for (int y = first; y <= last; y++) {
        uint16_t line[KONAMI_MAX_WIDTH], *out = M.indexed + (y - TOP_LINE) * width;
        uint8_t *order = M.order + (y - TOP_LINE) * width;
        for (int x = 0; x < width; x++) { out[x] = (uint16_t)(16 * back_base + wiring->back_pen); order[x] = 0; }
        for (int step = 0; step < 3; step++) {
            k052109_line(&M.tiles, layer[step], y, left, width, extent, line);
            const int opaque = wiring->opaque && step == 0;
            for (int x = 0; x < width; x++)
                if (opaque || !(line[x] & K052109_CLEAR)) { out[x] = line[x] & 0x7fff; order[x] |= (uint8_t)(1 << step); }
        }
    }
}

static void draw_to(int last)
{
    const mixer_wiring wiring = {{2, 4, 3}, 0, 1, 0, kind == PUNKSHOT};
    const int first = M.drawn, width = M.type->width, left = M.type->left;
    if (last < first) return;
    M.drawn = last + 1;
    konami_draw_layers(&wiring, first, last);
    const int highlights = M.type->highlights && !(M.dim_c & 0x10);
    const sprite_target target = {M.indexed, M.order, width, left, left + width - 1, first, last, M.type->palette_size, highlights ? 2 : 1, TOP_LINE};
    if (M.objects.pixels) k053245_draw(&M.objects, &target, highlights);
    else k051960_draw(&M.sprites, &target);
}

/* Once a frame, when its last line is drawn. Single precision on purpose: the products and their truncation are MAME's, and the same on every x86-64 system. */
/* MAME's adjusted level of each five-bit value under a brightness factor, in floats as it computes them. */
void konami_levels(float contrast, uint32_t level[32])
{
    for (int v = 0; v < 32; v++) {
        const int value = (int)((float)(v << 3 | v >> 2) * contrast);
        level[v] = value > 255 ? 255u : (uint32_t)value;
    }
}

void konami_color(void)
{
    static uint32_t table[3 * 2048];
    static const float group[3] = {1.0f, 0.6f, 1.0f / 0.6f};
    float dim[8] = {1.0f, 1.0f, 1.0f, 1.0f, 1.0f, 1.0f, 1.0f, 1.0f};
    if (M.type->highlights && M.mixer[5] != 0x3e) {
        unsigned dimmed = 1u << (konami_layer_base[1] >> 4 & 7);
        if (!(M.mixer[5] & 0x10)) {
            for (int n = 0; n < 2; n++) dimmed |= 1u << (((konami_sprite_base >> 4) | n) & 7);
            dimmed |= 1u << (konami_layer_base[2] >> 4 & 7);
        }
        const int factor = M.dim_v | (~M.dim_c & 0x10) >> 1;
        const float bright = (float)(1.0 - (1.0 - (double)0.6f) * factor / 8);
        for (int n = 0; n < 8; n++) if (dimmed >> n & 1) dim[n] = bright;
    }
    for (int g = 0; g < 3; g++) {
        for (int block = 0; block < 8; block++) {
            uint32_t level[32];
            konami_levels(group[g] * dim[block], level);
            for (int n = 0; n < 256; n++) {
                const int entry = block * 256 + n;
                const unsigned raw = konami_big(M.palette + 2 * entry);
                table[2048 * g + entry] = level[raw & 31] << 16 | level[raw >> 5 & 31] << 8 | level[raw >> 10 & 31];
            }
        }
    }
    for (int i = 0; i < M.type->width * KONAMI_HEIGHT; i++) M.rgb[i] = table[M.indexed[i]];
}

static void sample(int32_t pcm[2]) { k053260_sample(&M.pcm, pcm); }

const board_family konami2_family = {init, reset, bus_read, bus_write, z80_read, z80_write, sample, NULL, NULL, draw_to, update_irq,
                                     NULL, NULL, 0, 0, NULL, NULL, NULL};
