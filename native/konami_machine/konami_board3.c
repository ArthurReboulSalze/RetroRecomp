/* The Konami board of X-Men (two and four players), MAME's src/mame/konami/xmen.cpp.
 *
 * The memory maps, the wiring and the interrupts follow that file (BSD-3-Clause, copyright-holders: Nicola Salmoria), at the
 * revision of the Konami catalogue; see licenses/konami-machine.md. */
#include "konami_internal.h"
#include "er5911.h"
#include "k053247.h"
#include "k054321.h"
#include "k054539.h"
#include "konami_layers.h"

enum { KONAMI_P1_P3, KONAMI_P2_P4, KONAMI_EEPROM, PORT_COUNT };
static const char *const ports[PORT_COUNT] = {"P1_P3", "P2_P4", "EEPROM"};
static const board_type type =
    {.name = "xmen", .main_clock = 16000000, .sound_clock = 8000000, .ym_clock = 4000000, .rom_bytes = 0x100000, .ram = {0x110000, 0}, .left = 8, .width = 304,
     .palette_size = 2048, .ym_gain = 13107, .pcm_gain = 65536, .swapped = 1, .ym_swapped = 1, .z80_rom = 0x8000, .z80_bank = 0xc000, .z80_ram = 0xc000, .z80_ram_bytes = 0x2000};
static const board_type *find(const char *name) { return strcmp(type.name, name) ? NULL : &type; }

enum { PCM_STEP = 96, PCM_SPAN = 125 };                         /* 48,000 samples a second against the YM2151's 62,500 */
static const mixer_wiring wiring = {{3, 0, 2}, 4, 1, 1, 0};

static struct {
    k052109 tiles;
    k053247 sprites;
    k054539 pcm;
    k054321 latches;
    er5911 eeprom;
    uint8_t sprite_ram[0x1000];         /* a plain RAM on this board */
    uint8_t irq5_enabled, irq5;
    int32_t pcm_sides[2][2];            /* the two samples of the 054539 around the YM2151's, and how far it is between them, in 125ths */
    uint8_t pcm_phase;
} U;

/* ------------------------------------------------------------------ the wiring of the tile and sprite chips */

static void tile(void *board, int layer, unsigned bank, k052109_tile *t)
{
    (void)board; (void)bank;
    t->color = (unsigned)konami_layer_base[layer] + (layer ? t->color >> 2 & 0x1f : t->color >> 4 & 0x0f);
}

static void sprite(void *board, k053247_sprite *s)
{
    (void)board;
    s->priority = konami_sprite_mask((int)((s->color & 0xe0) >> 4));
    s->color = (unsigned)konami_sprite_base + (s->color & 0x1f);
}

static int init(void)
{
    const konami_region tiles = konami_rom("tiles"), sprites = konami_rom("sprites"), samples = konami_rom("k054539"), contents = konami_rom("eeprom");
    memset(&U, 0, sizeof U);
    if (!samples.size || samples.size & (samples.size - 1) || M.audiocpu_size < 0x20000) return 0;
    er5911_load(&U.eeprom, contents.data, contents.size);
    return k052109_init(&U.tiles, tiles.data, tiles.size, tile, NULL) && k053247_init(&U.sprites, sprites.data, sprites.size, -43, -2, sprite, NULL);
}
static void release(void) { k052109_free(&U.tiles); k053247_free(&U.sprites); }

/* The cabinet switched on. The EEPROM keeps its contents. */
static void reset(void)
{
    const konami_region samples = konami_rom("k054539");
    memset(U.tiles.ram, 0, sizeof U.tiles.ram);
    k052109_reset(&U.tiles);
    er5911_reset(&U.eeprom, M.type->main_clock / 1000);
    k053247_reset(&U.sprites);
    memset(U.sprites.ram, 0, sizeof U.sprites.ram);
    memset(U.sprite_ram, 0, sizeof U.sprite_ram); memset(konami_mixer, 0, sizeof konami_mixer);
    k054539_init(&U.pcm, samples.data, samples.size);
    k054321_reset(&U.latches);
    memset(U.pcm_sides, 0, sizeof U.pcm_sides);
    U.irq5_enabled = U.irq5 = U.pcm_phase = 0;
}

/* ------------------------------------------------------------------ the sound side */

/* Straight lines between the 054539's samples, in integers. */
static void sample(int32_t pcm[2])
{
    U.pcm_phase += PCM_STEP;
    if (U.pcm_phase >= PCM_SPAN) {
        U.pcm_phase -= PCM_SPAN;
        memcpy(U.pcm_sides[0], U.pcm_sides[1], sizeof U.pcm_sides[0]);
        k054539_sample(&U.pcm, U.pcm_sides[1]);
    }
    for (int side = 0; side < 2; side++) pcm[side] = U.pcm_sides[0][side] + (U.pcm_sides[1][side] - U.pcm_sides[0][side]) * U.pcm_phase / PCM_SPAN;
}

static void master(int64_t mixed[2]) { k054321_master(&U.latches, mixed); }

static uint8_t z80_read(uint16_t address, uint64_t now)
{
    if ((uint16_t)(address - 0xe000) < 0x230) { konami_sound_until(now); return k054539_read(&U.pcm, address - 0xe000u); }
    if ((address & 0xfbfe) == 0xe800) { konami_sound_until(now); return cps1_opm_read(M.opm, address & 1, konami_ym_clock(now)); }
    if (address == 0xf002 || address == 0xf003) return U.latches.latch[address & 1];
    return 0;
}

static void z80_write(uint16_t address, uint8_t value, uint64_t now)
{
    if ((uint16_t)(address - 0xe000) < 0x230) { konami_sound_until(now); k054539_write(&U.pcm, address - 0xe000u, value); }
    else if ((address & 0xfbfe) == 0xe800) { konami_sound_until(now); cps1_opm_write(M.opm, address & 1, value, konami_ym_clock(now)); }
    else if (address == 0xf000) U.latches.latch[2] = value;
    else if (address == 0xf800) M.sound_bank = value & 7;
}

/* ------------------------------------------------------------------ the 68000's side */

static void update_irq(void) { rr_sched_set_level(&M.sched, 0, U.irq5 ? 5u : U.tiles.irq ? 3u : 0u); }

static void control_write(uint16_t value, uint16_t mask)
{
    if (mask & 0x00ff) {
        er5911_write(&U.eeprom, (value >> 2 & 1u) | (value >> 4 & 1u) << 1 | (value >> 3 & 1u) << 2, konami_now());
        U.irq5_enabled = value >> 5 & 1;
        if (!U.irq5_enabled) U.irq5 = 0;
        update_irq();
    }
    if (mask & 0xff00) {
        U.sprites.rom_reading = value >> 8 & 1;
        k052109_set_rmrd(&U.tiles, value & 0x0200);
        konami_sound_irq_edge(value >> 10 & 1, 1);
        k054321_mute(&U.latches, !(value & 0x0800));
    }
}

/* Line 0: the end of the sprites' copy. */
static void line(int at)
{
    if (at == TOP_LINE) k052109_vblank(&U.tiles, 0);
    if (at || !U.irq5_enabled || !(U.sprites.regs[5] & 0x10)) return;
    U.irq5 = 1;
    update_irq();
}

static uint16_t bus_read(uint32_t address, uint16_t mask)
{
    if (address >= 0x100000 && address < 0x101000) return U.sprites.ram[address >> 1 & 0x7ff];
    if (address >= 0x101000 && address < 0x102000) return konami_big(U.sprite_ram + (address & 0xffe));        /* a plain RAM on this board */
    if (address >= 0x104000 && address < 0x105000) return konami_big(M.palette + (address & 0xffe));
    if (address >= 0x18c000 && address < 0x198000) return mask & 0x00ff ? k052109_read(&U.tiles, (address - 0x18c000) >> 1) : 0;
    switch (address) {
    case 0x10a000: return M.port[KONAMI_P2_P4];
    case 0x10a002: return M.port[KONAMI_P1_P3];
    case 0x10a004: return (uint16_t)((M.port[KONAMI_EEPROM] & ~0xc0u) | er5911_read(&U.eeprom, konami_now()) << 6);
    case 0x10a00c: return (uint16_t)(k053246_read(&U.sprites, 0) << 8 | k053246_read(&U.sprites, 1));
    case 0x108054: if (mask & 0x00ff) { konami_catch_up_sound(); return U.latches.latch[2]; } return 0;
    default: return 0;                                          /* 108050: the 054321 is never busy */
    }
}

static void bus_write(uint32_t address, uint16_t value, uint16_t mask)
{
    if (address >= 0x100000 && address < 0x101000) {
        uint16_t *word = &U.sprites.ram[address >> 1 & 0x7ff];
        *word = (uint16_t)((*word & ~mask) | (value & mask));
    } else if (address >= 0x101000 && address < 0x102000) konami_store(U.sprite_ram + (address & 0xffe), value, mask);
    else if (address >= 0x104000 && address < 0x105000) konami_store(M.palette + (address & 0xffe), value, mask);
    else if (address >= 0x18c000 && address < 0x198000) {
        if (mask & 0x00ff) { k052109_write(&U.tiles, (address - 0x18c000) >> 1, (uint8_t)value); update_irq(); }
    } else if (address == 0x108000) control_write(value, mask);
    else if (address >= 0x108020 && address < 0x108028) {
        if (mask & 0xff00) U.sprites.regs[address & 6] = (uint8_t)(value >> 8);
        if (mask & 0x00ff) U.sprites.regs[(address & 6) + 1] = (uint8_t)value;
    } else if (address >= 0x108040 && address < 0x108060) { if (mask & 0x00ff) k054321_write(&U.latches, address >> 1 & 15, (uint8_t)value); }
    else if (address >= 0x108060 && address < 0x108080) { if (mask & 0x00ff) konami_mixer[address >> 1 & 15] = value & 0x3f; }
    /* 10a000: the watchdog, which never bites here */
}

/* ------------------------------------------------------------------ the picture, whole at the start of the vertical blank */

static void draw_to(int last)
{
    const int first = M.drawn, left = M.type->left, width = M.type->width;
    if (last < first) return;
    M.drawn = last + 1;
    konami_draw_layers(&U.tiles, &wiring, first, last);
    const sprite_target target = {M.indexed, M.order, width, left, left + width - 1, first, last, M.type->palette_size, 1, TOP_LINE};
    k053247_draw(&U.sprites, &target);
}

static void vblank(void)
{
    static const float dim[8] = {1.0f, 1.0f, 1.0f, 1.0f, 1.0f, 1.0f, 1.0f, 1.0f};
    draw_to(VBLANK_LINE - 1);
    konami_color(dim);
    k052109_vblank(&U.tiles, 1);
    update_irq();
}
static uint8_t *eeprom(void) { return U.eeprom.data; }

/* ------------------------------------------------------------------ the board's parts of a state */

static void walk_state(walk *w)
{
    k054321_walk(&U.latches, w); FIELD(U.irq5_enabled, 1); FIELD(U.irq5, 1); FIELD(U.pcm_phase, 1);
    for (int n = 0; n < 4; n++) FIELD(U.pcm_sides[n >> 1][n & 1], 4);
    block(w, konami_mixer, sizeof konami_mixer);
    k052109_walk(&U.tiles, w); er5911_walk(&U.eeprom, w); k053247_walk(&U.sprites, w); k054539_walk(&U.pcm, w);
}
enum { STATE_BYTES = K054321_STATE_BYTES + 3 + 16 + 16 + K052109_STATE_BYTES + ER5911_STATE_BYTES + K053247_STATE_BYTES + K054539_STATE_BYTES };

static void walk_memories(walk *w)
{
    block(w, U.tiles.ram, sizeof U.tiles.ram); block(w, U.sprite_ram, sizeof U.sprite_ram);
    k053247_walk_memories(&U.sprites, w); k054539_walk_memories(&U.pcm, w);
}
enum { MEMORY_BYTES = K052109_MEMORY_BYTES + 0x1000 + K053247_MEMORY_BYTES + K054539_MEMORY_BYTES };

static int plausible(void)
{
    return k054321_plausible(&U.latches) && U.irq5_enabled <= 1 && U.irq5 <= 1 && U.pcm_phase < PCM_SPAN && U.tiles.tile_flip <= 7 && er5911_plausible(&U.eeprom) &&
           k054539_plausible(&U.pcm);
}

const board_family konami_family = {ports, PORT_COUNT, find, init, release, reset, bus_read, bus_write, z80_read, z80_write, NULL, sample, master, line, vblank, eeprom,
                                    STATE_BYTES, MEMORY_BYTES, walk_state, walk_memories, plausible};
