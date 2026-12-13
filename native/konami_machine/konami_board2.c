/* The Konami boards of MAME's src/mame/konami/tmnt2.cpp: Punk Shot, Thunder Cross II, Lightning Fighters, Bells & Whistles, Sunset Riders, Turtles in Time.
 *
 * The memory maps, the wiring, the order of the layers and the simulations of the two protection chips follow that file (BSD-3-Clause, copyright-holders: Nicola
 * Salmoria), at the revision of the Konami catalogue; see licenses/konami-machine.md. The order of the layers and the colours are konami_layers.c's.
 *
 * A write to the 052109 cuts the picture: what is above the line in progress is drawn as everything stood before it, as in MAME. */
#include "konami_internal.h"
#include "er5911.h"
#include "k051960.h"
#include "k053245.h"
#include "k053260.h"
#include "k054000.h"
#include "konami_layers.h"
#include "konami_zoom.h"

/* MAME's names of the input ports of these boards: one has a port to itself, or two players share a word. */
enum { KONAMI_COINS, KONAMI_P1, KONAMI_P2, KONAMI_P3, KONAMI_P4, KONAMI_DSW1, KONAMI_DSW2, KONAMI_DSW3, KONAMI_EEPROM, KONAMI_DSW1_DSW2, KONAMI_COINS_DSW3, KONAMI_P1_P2,
       KONAMI_P3_P4, KONAMI_P1_COINS, KONAMI_P2_EEPROM, PORT_COUNT };
static const char *const ports[PORT_COUNT] = {"COINS", "P1", "P2", "P3", "P4", "DSW1", "DSW2", "DSW3", "EEPROM", "DSW1_DSW2", "COINS_DSW3", "P1_P2", "P3_P4", "P1_COINS", "P2_EEPROM"};

enum { PUNKSHOT, LGTNFGHT, BLSWHSTL, SSRIDERS, TMNT2, THNDRX2 };
/* ym_gain and pcm_gain are MAME's routes. */
typedef struct {
    board_type type;
    int irq_level;                      /* the 052109's interrupt on the 68000 */
    int z_rejection;                    /* k053245.h */
    int highlights;                     /* the shadows may be highlights, and the picture dimmed */
    uint16_t z80_ym, z80_arm, z80_pcm;  /* the Z80's map: the YM2151, the write that lets /NMI through (0: not wired), the 053260 */
} board;
static const board boards[] = {
    [PUNKSHOT] = {{.name = "punkshot", .main_clock = 12000000, .sound_clock = 3579545, .ym_clock = YM_CLOCK, .rom_bytes = 0x40000, .ram = {0x080000, 0}, .left = 16, .width = 288,
      .palette_size = 2048, .ym_gain = 65536, .pcm_gain = 45875, .mono = 1, .z80_rom = 0x8000, .z80_ram = 0xf000, .z80_ram_bytes = 0x800}, .irq_level = 4, .z80_ym = 0xf800, .z80_arm = 0xfa00, .z80_pcm = 0xfc00},
    [LGTNFGHT] = {{.name = "lgtnfght", .main_clock = 12000000, .sound_clock = 3579545, .ym_clock = YM_CLOCK, .rom_bytes = 0x40000, .ram = {0x090000, 0}, .left = 0, .width = 320,
      .palette_size = 2048, .ym_gain = 65536, .pcm_gain = 45875, .z80_rom = 0x8000, .z80_ram = 0x8000, .z80_ram_bytes = 0x800}, .irq_level = 5, .z_rejection = 0, .z80_ym = 0xa000, .z80_pcm = 0xc000},
    [BLSWHSTL] = {{.name = "blswhstl", .main_clock = 16000000, .sound_clock = 3579545, .ym_clock = YM_CLOCK, .rom_bytes = 0x80000, .ram = {0x204000, 0}, .left = 0, .width = 320,
      .palette_size = 2048, .ym_gain = 45875, .pcm_gain = 32768, .swapped = 1, .z80_rom = 0xf000, .z80_ram = 0xf000, .z80_ram_bytes = 0x800}, .irq_level = 4, .z_rejection = -1, .z80_ym = 0xf800, .z80_arm = 0xfc00, .z80_pcm = 0xfa00},
    [SSRIDERS] = {{.name = "ssriders", .main_clock = 16000000, .sound_clock = 8000000, .ym_clock = YM_CLOCK, .rom_bytes = 0xc0000, .ram = {0x104000, 0}, .left = 16, .width = 288,
      .palette_size = 2048, .ym_gain = 65536, .pcm_gain = 45875, .z80_rom = 0xf000, .z80_ram = 0xf000, .z80_ram_bytes = 0x800}, .irq_level = 4, .z_rejection = 0, .highlights = 1, .z80_ym = 0xf800, .z80_arm = 0xfc00, .z80_pcm = 0xfa00},
    [TMNT2] = {{.name = "tmnt2", .main_clock = 16000000, .sound_clock = 8000000, .ym_clock = YM_CLOCK, .rom_bytes = 0x100000, .ram = {0x104000, 0}, .left = 8, .width = 304,
      .palette_size = 2048, .ym_gain = 65536, .pcm_gain = 49152, .z80_rom = 0xf000, .z80_ram = 0xf000, .z80_ram_bytes = 0x800}, .irq_level = 4, .z_rejection = 0, .highlights = 1, .z80_ym = 0xf800, .z80_arm = 0xfc00, .z80_pcm = 0xfa00},
    [THNDRX2] = {{.name = "thndrx2", .main_clock = 12000000, .sound_clock = 3579545, .ym_clock = YM_CLOCK, .rom_bytes = 0x40000, .ram = {0x100000, 0}, .left = 16, .width = 288,
      .palette_size = 2048, .ym_gain = 16384, .pcm_gain = 32768, .z80_rom = 0xf000, .z80_ram = 0xf000, .z80_ram_bytes = 0x800}, .irq_level = 4, .z80_ym = 0xf800, .z80_arm = 0xfa00, .z80_pcm = 0xfc00},
};
static int kind;                        /* constant after `find` */
static const board_type *find(const char *name)
{
    for (kind = 0; kind < (int)(sizeof boards / sizeof *boards); kind++) if (!strcmp(boards[kind].type.name, name)) return &boards[kind].type;
    return NULL;
}
static const board *own(void) { return &boards[kind]; }

static struct {
    k052109 tiles;
    k051960 sprites;                    /* Punk Shot and Thunder Cross II */
    k053245 objects;                    /* the others */
    k053260 pcm;
    k054000 hits;
    er5911 eeprom;
    uint8_t sprite_ram[0x4000];         /* as the 68000 sees it: the 053245 has one word in eight */
    uint8_t protection[32], extra[128];
    uint8_t dim_c, dim_v, tile_bank;
    uint8_t nmi_line;                   /* the Z80's /NMI, as the board's flip-flop holds it */
    uint64_t nmi_blocked;               /* in Z80 clocks: before this one the SH1 rise does not interrupt */
    uint32_t random;
} U;

/* ------------------------------------------------------------------ the wiring */

static void tile(void *board, int layer, unsigned bank, k052109_tile *t)
{
    (void)board;
    const unsigned color = t->color;
    if (kind == BLSWHSTL) t->code |= (color & 0x01) << 8 | (color & 0x10) << 5 | (color & 0x0c) << 8 | bank << 12 | (unsigned)U.tile_bank << 14;
    else t->code |= (color & 0x03) << 8 | (color & 0x10) << 6 | (color & 0x0c) << 9 | bank << 13;
    t->color = (unsigned)konami_layer_base[layer] + (color >> 5 & 7);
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
    const konami_region tiles = konami_rom("tiles"), sprites = konami_rom("sprites"), samples = konami_rom("k053260"), contents = konami_rom("eeprom");
    memset(&U, 0, sizeof U);
    if (!samples.size || samples.size & (samples.size - 1)) return 0;
    er5911_load(&U.eeprom, contents.data, contents.size);
    if (!k052109_init(&U.tiles, tiles.data, tiles.size, tile, NULL)) return 0;
    if (kind == PUNKSHOT || kind == THNDRX2) return k051960_init(&U.sprites, sprites.data, sprites.size, 0, sprite960, NULL);
    if (!k053245_init(&U.objects, sprites.data, sprites.size, sprite245, NULL)) return 0;
    U.objects.z_rejection = own()->z_rejection;
    return 1;
}
static void release(void) { k052109_free(&U.tiles); k051960_free(&U.sprites); k053245_free(&U.objects); }

/* The cabinet switched on. The EEPROM keeps its contents. */
static void reset(void)
{
    const konami_region samples = konami_rom("k053260");
    memset(U.tiles.ram, 0, sizeof U.tiles.ram);
    memset(U.sprites.ram, 0, sizeof U.sprites.ram); memset(U.sprites.buffer, 0, sizeof U.sprites.buffer);
    U.sprites.busy_until = 0;
    k052109_reset(&U.tiles);
    k051960_reset(&U.sprites);
    er5911_reset(&U.eeprom, M.type->main_clock / 1000);
    k053260_init(&U.pcm, samples.data, samples.size);
    k054000_reset(&U.hits);
    if (U.objects.pixels) k053245_reset(&U.objects);
    memset(U.objects.ram, 0, sizeof U.objects.ram); memset(U.objects.buffer, 0, sizeof U.objects.buffer);
    memset(U.sprite_ram, 0, sizeof U.sprite_ram); memset(konami_mixer, 0, sizeof konami_mixer);
    memset(U.protection, 0, sizeof U.protection); memset(U.extra, 0, sizeof U.extra);
    U.dim_c = U.dim_v = U.tile_bank = 0;
    U.random = 0x2545f491;
    U.nmi_blocked = 0;
    U.nmi_line = 1;                                             /* the Z80's /NMI goes low with the reset: an edge, and no other before the program clears it */
    M.nmi_at = own()->z80_arm ? 0 : KONAMI_NEVER;
}

static void update_irq(void) { rr_sched_set_level(&M.sched, 0, U.tiles.irq ? (unsigned)own()->irq_level : 0); }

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
    const board *t = own();
    const uint16_t ym = kind == THNDRX2 ? (uint16_t)(address & ~0x10) : address;
    if ((uint16_t)(ym - t->z80_ym) < 2) { konami_sound_until(now); return cps1_opm_read(M.opm, ym & 1, konami_ym_clock(now)); }
    if ((uint16_t)(address - t->z80_pcm) < 0x30) { konami_sound_until(now); return k053260_read(&U.pcm, address - t->z80_pcm); }
    return 0;
}

static void z80_write(uint16_t address, uint8_t value, uint64_t now)
{
    const board *t = own();
    const uint16_t ym = kind == THNDRX2 ? (uint16_t)(address & ~0x10) : address;
    if ((uint16_t)(ym - t->z80_ym) < 2) { konami_sound_until(now); cps1_opm_write(M.opm, ym & 1, value, konami_ym_clock(now)); return; }
    if ((uint16_t)(address - t->z80_pcm) < 0x30) { konami_sound_until(now); k053260_write(&U.pcm, address - t->z80_pcm, value); return; }
    if (t->z80_arm && address == t->z80_arm) {
        /* The flip-flop of /NMI is cleared; SH1 sets it again, not before four clocks (MAME's, from the notes of another board). The write is the end of the instruction. */
        enum { WRITE_AT = 10, BLOCKED = 4 };
        U.nmi_line = 0;
        U.nmi_blocked = now + WRITE_AT + BLOCKED;
        M.nmi_at = next_rise(U.nmi_blocked);
        rr_bz0_ops.end_slice();
    }
}

/* The 053260's SH1 rises. */
static void sound_event(uint64_t at) { (void)at; M.nmi_at = KONAMI_NEVER; U.nmi_line = 1; rr_bz0_ops.pulse_nmi(); }

/* ------------------------------------------------------------------ the chips on the 68000's bus */

static void draw_to(int last);

static uint16_t tiles_read(uint32_t offset, uint16_t mask)
{
    return mask & 0xff00 ? (uint16_t)(k052109_read(&U.tiles, offset) << 8) : k052109_read(&U.tiles, offset + 0x2000);       /* a word access reaches the first half alone */
}
static void tiles_write(uint32_t offset, uint16_t value, uint16_t mask)
{
    const int line = konami_line();
    if (line > TOP_LINE && line <= VBLANK_LINE) draw_to(line - 1);
    if (mask & 0xff00) k052109_write(&U.tiles, offset, (uint8_t)(value >> 8));
    else k052109_write(&U.tiles, offset + 0x2000, (uint8_t)value);
    update_irq();
}

/* The 053245 has a word in eight of the 16 KiB: A1, A5 and A6 do not reach it. */
static int object_word(uint32_t word) { return word & 0x31 ? -1 : (int)((word & 0x0e) >> 1 | (word & 0x1fc0) >> 3); }
static uint16_t objects_read(uint32_t address)
{
    const uint32_t word = address >> 1 & 0x1fff;
    const int inside = object_word(word);
    return inside < 0 || kind == TMNT2 ? konami_big(U.sprite_ram + 2 * word) : U.objects.ram[inside];
}
static void objects_write(uint32_t address, uint16_t value, uint16_t mask)
{
    const uint32_t word = address >> 1 & 0x1fff;
    const int inside = object_word(word);
    konami_store(U.sprite_ram + 2 * word, value, mask);
    if (inside >= 0) U.objects.ram[inside] = (uint16_t)((U.objects.ram[inside] & ~mask) | (value & mask));
}
static uint16_t object_regs_read(uint32_t address)
{
    const unsigned reg = address >> 1 & 0x0e;
    const uint8_t low = k053244_read(&U.objects, reg + 1);
    return (uint16_t)(k053244_read(&U.objects, reg) << 8 | low);
}
static void object_regs_write(uint32_t address, uint16_t value, uint16_t mask)
{
    const unsigned reg = address >> 1 & 0x0e;
    if (mask & 0xff00) k053244_write(&U.objects, reg, (uint8_t)(value >> 8));
    if (mask & 0x00ff) k053244_write(&U.objects, reg + 1, (uint8_t)value);
}

static uint16_t pair960_read(uint32_t address, uint16_t mask, int ram)
{
    const uint64_t ticks = konami_video_ticks(konami_now());
    uint16_t value = 0;
    if (mask & 0xff00) value = (uint16_t)((ram ? k051960_ram_read(&U.sprites, address & 0x3ff) : k051937_read(&U.sprites, address & 7, ticks)) << 8);
    if (mask & 0x00ff) value |= ram ? k051960_ram_read(&U.sprites, (address & 0x3ff) + 1) : k051937_read(&U.sprites, (address & 7) + 1, ticks);
    return value;
}
static void pair960_write(uint32_t address, uint16_t value, uint16_t mask, int ram)
{
    if (mask & 0xff00) { if (ram) k051960_ram_write(&U.sprites, address & 0x3ff, (uint8_t)(value >> 8)); else k051937_write(&U.sprites, address & 7, (uint8_t)(value >> 8)); }
    if (mask & 0x00ff) { if (ram) k051960_ram_write(&U.sprites, (address & 0x3ff) + 1, (uint8_t)value); else k051937_write(&U.sprites, (address & 7) + 1, (uint8_t)value); }
}

static uint16_t pcm_read(uint32_t address) { konami_catch_up_sound(); return k053260_main_read(&U.pcm, address >> 1); }
static void pcm_write(uint32_t address, uint16_t value, uint16_t mask) { if (mask & 0x00ff) { konami_catch_up_sound(); k053260_main_write(&U.pcm, address >> 1, (uint8_t)value); } }

/* DO and ready on the bits `shift` and up; on Sunset Riders and Turtles in Time bit 3 is the vertical blank. */
static uint16_t eeprom_port(int port, unsigned shift)
{
    uint16_t value = (uint16_t)((M.port[port] & ~(3u << shift)) | er5911_read(&U.eeprom, konami_now()) << shift);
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
            if (objects_read(0x180006u + 128u * (uint32_t)n) >> 8 == logical) { U.objects.ram[8 * n] = (uint16_t)((U.objects.ram[8 * n] & 0xff00) | (hardware & 0xff)); hardware++; }
}

static uint16_t tmnt2_word(uint32_t address)
{
    if (address <= 0x07ffff) return konami_big(M.maincpu + address);
    if (address >= 0x104000 && address <= 0x107fff) return konami_big(M.ram[0] + (address - 0x104000));
    if (address >= 0x180000 && address <= 0x183fff) return konami_big(U.sprite_ram + (address - 0x180000));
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
    const uint8_t *p = U.protection;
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
            U.random ^= U.random << 13; U.random ^= U.random >> 17; U.random ^= U.random << 5;
            return (uint16_t)U.random;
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
        case 0x1c0800: return kind == SSRIDERS ? ssriders_protection() : konami_big(U.protection);
        default: break;
        }
        if (in(address, 0x1c0500, 0x80)) return konami_big(U.extra + (address & 0x7e));
        if (kind == TMNT2 && in(address, 0x1c0800, 0x20)) return konami_big(U.protection + (address & 0x1e));
        return 0;
    }
}

static uint16_t bus_read(uint32_t address, uint16_t mask)
{
    const places *at = &map[kind];
    if (in(address, at->palette, 0x1000)) return konami_big(M.palette + (address & 0xffe));
    if (in(address, at->tiles, at->tiles_a12 ? 0x4000 : 0x8000)) return tiles_read(at->tiles_a12 ? address >> 1 & 0x1fff : k052109_offset(address), mask);
    if (in(address, at->objects, 0x4000)) return objects_read(address);
    if (in(address, at->object_regs, 0x20)) return object_regs_read(address);
    if (in(address, at->pair960, 8)) return pair960_read(address, mask, 0);
    if (in(address, at->pair960 ? at->pair960 + 0x400 : 0, 0x400)) return pair960_read(address, mask, 1);
    if (in(address, at->pcm, 4)) return pcm_read(address);
    if (in(address, at->hits, 0x40)) return k054000_read(&U.hits, address >> 1);
    return port_read(address);
}

static void output_write(uint32_t address, uint16_t value, uint16_t mask)
{
    const int low = mask & 0x00ff;
    switch (kind) {
    case PUNKSHOT:
        if (address == 0x0a0020 && low) { konami_sound_irq_edge(value >> 2 & 1, 0); k052109_set_rmrd(&U.tiles, value & 8); }
        return;
    case LGTNFGHT:
        if (address == 0x0a0018 && low) { konami_sound_irq_edge(value >> 2 & 1, 1); k052109_set_rmrd(&U.tiles, value & 8); }
        return;
    case THNDRX2:
        if (address == 0x500100 && low) { er5911_write(&U.eeprom, value, konami_now()); konami_sound_irq_edge(value >> 5 & 1, 1); k052109_set_rmrd(&U.tiles, value & 0x40); }
        return;
    case BLSWHSTL:
        if (address == 0x700200 && low) er5911_write(&U.eeprom, value, konami_now());
        else if (address == 0x700300 && low) { k052109_set_rmrd(&U.tiles, value & 8); U.tile_bank = value >> 7 & 1; }
        else if (address == 0x780604) konami_sound_irq();
        return;
    default:
        if (address == 0x1c0200 && low) {
            er5911_write(&U.eeprom, value, konami_now());
            U.dim_c = value & 0x18;                             /* how the shadows and the dimming combine */
            U.objects.rom_bank = (uint8_t)((value >> 5 & 1) << 2);
        } else if (address == 0x1c0300 && low) { k052109_set_rmrd(&U.tiles, value & 8); U.dim_v = value >> 4 & 7; }
        else if (address == 0x5c0604) konami_sound_irq();
        else if (in(address, 0x1c0500, 0x80)) konami_store(U.extra + (address & 0x7e), value, mask);
        else if (kind == SSRIDERS && address == 0x1c0802) ssriders_order_sprites();
        else if (kind == TMNT2 && in(address, 0x1c0800, 0x20)) {
            konami_store(U.protection + (address & 0x1e), value, mask);
            if (address == 0x1c0818 && mask & 0xff00) tmnt2_protection();
        }
        return;
    }
}

static void bus_write(uint32_t address, uint16_t value, uint16_t mask)
{
    const places *at = &map[kind];
    if (in(address, at->palette, 0x1000)) konami_store(M.palette + (address & 0xffe), value, mask);
    else if (in(address, at->tiles, at->tiles_a12 ? 0x4000 : 0x8000)) tiles_write(at->tiles_a12 ? address >> 1 & 0x1fff : k052109_offset(address), value, mask);
    else if (in(address, at->objects, 0x4000)) objects_write(address, value, mask);
    else if (in(address, at->object_regs, 0x20)) object_regs_write(address, value, mask);
    else if (in(address, at->pair960, 8)) pair960_write(address, value, mask, 0);
    else if (in(address, at->pair960 ? at->pair960 + 0x400 : 0, 0x400)) pair960_write(address, value, mask, 1);
    else if (in(address, at->pcm, 4)) pcm_write(address, value, mask);
    else if (in(address, at->mixer, 0x20)) { if (mask & 0x00ff) konami_mixer[address >> 1 & 15] = value & 0x3f; }
    else if (in(address, at->hits, 0x40)) { if (mask & 0x00ff) k054000_write(&U.hits, address >> 1, (uint8_t)value); }
    else output_write(address, value, mask);
}

/* ------------------------------------------------------------------ the picture */

static void draw_to(int last)
{
    const mixer_wiring wiring = {{2, 4, 3}, 0, 1, 0, kind == PUNKSHOT};
    const int first = M.drawn, width = M.type->width, left = M.type->left;
    if (last < first) return;
    M.drawn = last + 1;
    konami_draw_layers(&U.tiles, &wiring, first, last);
    const int highlights = own()->highlights && !(U.dim_c & 0x10);
    const sprite_target target = {M.indexed, M.order, width, left, left + width - 1, first, last, M.type->palette_size, highlights ? 2 : 1, TOP_LINE};
    if (U.objects.pixels) k053245_draw(&U.objects, &target, highlights);
    else k051960_draw(&U.sprites, &target);
}

/* The dimming of Sunset Riders and Turtles in Time, by the layers' blocks of the palette. */
static void color(void)
{
    float dim[8] = {1.0f, 1.0f, 1.0f, 1.0f, 1.0f, 1.0f, 1.0f, 1.0f};
    if (own()->highlights && konami_mixer[5] != 0x3e) {
        unsigned dimmed = 1u << (konami_layer_base[1] >> 4 & 7);
        if (!(konami_mixer[5] & 0x10)) {
            for (int n = 0; n < 2; n++) dimmed |= 1u << (((konami_sprite_base >> 4) | n) & 7);
            dimmed |= 1u << (konami_layer_base[2] >> 4 & 7);
        }
        const int factor = U.dim_v | (~U.dim_c & 0x10) >> 1;
        const float bright = (float)(1.0 - (1.0 - (double)0.6f) * factor / 8);
        for (int n = 0; n < 8; n++) if (dimmed >> n & 1) dim[n] = bright;
    }
    konami_color(dim);
}

static void vblank(void)
{
    draw_to(VBLANK_LINE - 1);
    color();
    k052109_vblank(&U.tiles, 1);
    k051960_vblank(&U.sprites, konami_vblank_ticks());
    update_irq();
}
static void line(int at) { if (at == TOP_LINE) k052109_vblank(&U.tiles, 0); }

static void sample(int32_t pcm[2]) { k053260_sample(&U.pcm, pcm); }

static uint8_t *eeprom(void) { return kind == PUNKSHOT || kind == LGTNFGHT ? NULL : U.eeprom.data; }

/* ------------------------------------------------------------------ the family's parts of a state */

static void walk_state(walk *w)
{
    FIELD(U.nmi_blocked, 8); FIELD(U.nmi_line, 1); FIELD(U.dim_c, 1); FIELD(U.dim_v, 1); FIELD(U.tile_bank, 1); FIELD(U.random, 4);
    block(w, konami_mixer, sizeof konami_mixer); block(w, U.hits.regs, sizeof U.hits.regs); block(w, U.protection, sizeof U.protection); block(w, U.extra, sizeof U.extra);
    k052109_walk(&U.tiles, w); k051960_walk(&U.sprites, w); k053245_walk(&U.objects, w); k053260_walk(&U.pcm, w); er5911_walk(&U.eeprom, w);
}
enum { STATE_BYTES = 8 + 4 + 4 + 16 + 32 + 32 + 128 + K052109_STATE_BYTES + K051960_STATE_BYTES + K053245_STATE_BYTES + K053260_STATE_BYTES + ER5911_STATE_BYTES };

static void walk_memories(walk *w)
{
    block(w, U.tiles.ram, sizeof U.tiles.ram); block(w, U.sprites.ram, sizeof U.sprites.ram); block(w, U.sprites.buffer, sizeof U.sprites.buffer);
    block(w, U.sprite_ram, sizeof U.sprite_ram);
    k053245_walk_memories(&U.objects, w);
}
enum { MEMORY_BYTES = K052109_MEMORY_BYTES + K051960_MEMORY_BYTES + 0x4000 + K053245_MEMORY_BYTES };

static int plausible(void)
{
    return U.nmi_line <= 1 && U.tile_bank <= 1 && U.tiles.tile_flip <= 7 && U.sprites.rom_offset <= 0xff && k053260_plausible(&U.pcm) && er5911_plausible(&U.eeprom);
}

const board_family konami_family = {ports, PORT_COUNT, find, init, release, reset, bus_read, bus_write, z80_read, z80_write, sound_event, sample, NULL, line, vblank, eeprom,
                                    STATE_BYTES, MEMORY_BYTES, walk_state, walk_memories, plausible};
