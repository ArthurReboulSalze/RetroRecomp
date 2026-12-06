/* The Konami board of X-Men (two and four players), MAME's src/mame/konami/xmen.cpp.
 *
 * The memory maps, the wiring and the interrupts follow that file (BSD-3-Clause, copyright-holders: Nicola Salmoria), the volume chip
 * src/devices/sound/k054321.cpp (BSD-3-Clause, copyright-holders: Olivier Galibert), at the revision of the Konami catalogue; see licenses/konami-machine.md. */
#include "konami_internal.h"
#include "konami_volumes.h"

enum { PCM_STEP = 96, PCM_SPAN = 125 };                         /* 48,000 samples a second against the YM2151's 62,500 */
static const mixer_wiring wiring = {{3, 0, 2}, 4, 1, 1, 0};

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
    if (!M.rom.k054539_size || M.rom.k054539_size & (M.rom.k054539_size - 1) || M.rom.audiocpu_size < 0x20000) return 0;
    memset(M.eeprom.data, 0xff, ER5911_BYTES);                  /* a blank chip, or the starting contents of the romset */
    if (M.rom.eeprom_size == ER5911_BYTES) memcpy(M.eeprom.data, M.rom.eeprom, ER5911_BYTES);
    return k052109_init(&M.tiles, M.rom.tiles, M.rom.tiles_size, tile, NULL) && k053247_init(&M.sprites247, M.rom.sprites, M.rom.sprites_size, -43, -2, sprite, NULL);
}

/* The cabinet switched on. The EEPROM keeps its contents. */
static void reset(void)
{
    er5911_reset(&M.eeprom, M.type->main_clock / 1000);
    k053247_reset(&M.sprites247);
    memset(M.sprites247.ram, 0, sizeof M.sprites247.ram);
    memset(M.sprite_ram, 0, sizeof M.sprite_ram); memset(M.mixer, 0, sizeof M.mixer);
    k054539_init(&M.pcm539, M.rom.k054539, M.rom.k054539_size);
    memset(M.latch, 0, sizeof M.latch); memset(M.pcm_sides, 0, sizeof M.pcm_sides);
    M.volume = M.speakers = M.irq5_enabled = M.irq5 = M.sound_bank = M.pcm_phase = M.last_irq = 0;
    M.muted = 1;                                                /* the output port starts at 0 */
}

/* ------------------------------------------------------------------ the sound side */

/* Straight lines between the 054539's samples, in integers. */
static void sample(int32_t pcm[2])
{
    M.pcm_phase += PCM_STEP;
    if (M.pcm_phase >= PCM_SPAN) {
        M.pcm_phase -= PCM_SPAN;
        memcpy(M.pcm_sides[0], M.pcm_sides[1], sizeof M.pcm_sides[0]);
        k054539_sample(&M.pcm539, M.pcm_sides[1]);
    }
    for (int side = 0; side < 2; side++) pcm[side] = M.pcm_sides[0][side] + (M.pcm_sides[1][side] - M.pcm_sides[0][side]) * M.pcm_phase / PCM_SPAN;
}

/* The 054321 and the mute line, on the mixed sound (16.16). Run and Gun's too. */
void konami_k054321_master(int64_t mixed[2])
{
    const uint32_t gain = M.muted ? 0 : k054321_volume[M.volume];
    for (int side = 0; side < 2; side++) mixed[side] = M.speakers & (2 >> side) ? (mixed[side] >> 8) * gain >> 8 : 0;
}

static uint8_t z80_read(uint16_t address, uint64_t now)
{
    if ((uint16_t)(address - 0xe000) < 0x230) { konami_sound_until(now); return k054539_read(&M.pcm539, address - 0xe000u); }
    if ((address & 0xfbfe) == 0xe800) { konami_sound_until(now); return cps1_opm_read(M.opm, address & 1, konami_ym_clock(now)); }
    if (address == 0xf002 || address == 0xf003) return M.latch[address & 1];
    return 0;
}

static void z80_write(uint16_t address, uint8_t value, uint64_t now)
{
    if ((uint16_t)(address - 0xe000) < 0x230) { konami_sound_until(now); k054539_write(&M.pcm539, address - 0xe000u, value); }
    else if ((address & 0xfbfe) == 0xe800) { konami_sound_until(now); cps1_opm_write(M.opm, address & 1, value, konami_ym_clock(now)); }
    else if (address == 0xf000) M.latch[2] = value;
    else if (address == 0xf800) M.sound_bank = value & 7;
}

/* ------------------------------------------------------------------ the 68000's side */

/* The sound made up to the 68000's instruction, before something of it changes from this side. */
static void sound_until_now(void) { konami_catch_up_sound(); konami_sound_until(konami_sound_time(konami_now())); }

void konami_k054321_write(unsigned reg, uint8_t value)
{
    switch (reg) {
    case 0x0: sound_until_now(); M.speakers = value; break;
    case 0x2: sound_until_now(); M.volume = 0; break;
    case 0x3: sound_until_now(); if (value && M.volume < 64) M.volume++; break;
    case 0x6: case 0x7: konami_catch_up_sound(); M.latch[reg & 1] = value; break;
    default: break;
    }
}

static void update_irq(void) { rr_sched_set_level(&M.sched, 0, M.irq5 ? 5u : M.tiles.irq ? 3u : 0u); }

static void control_write(uint16_t value, uint16_t mask)
{
    if (mask & 0x00ff) {
        er5911_write(&M.eeprom, (value >> 2 & 1u) | (value >> 4 & 1u) << 1 | (value >> 3 & 1u) << 2, konami_now());
        M.irq5_enabled = value >> 5 & 1;
        if (!M.irq5_enabled) M.irq5 = 0;
        update_irq();
    }
    if (mask & 0xff00) {
        const uint8_t muted = !(value & 0x0800);
        M.sprites247.rom_reading = value >> 8 & 1;
        k052109_set_rmrd(&M.tiles, value & 0x0200);
        konami_sound_irq_edge(value >> 10 & 1, 1);
        if (muted != M.muted) { sound_until_now(); M.muted = muted; }
    }
}

/* The end of the sprites' copy, at the first line of the picture. */
static void line(int at)
{
    if (at || !M.irq5_enabled || !(M.sprites247.regs[5] & 0x10)) return;
    M.irq5 = 1;
    update_irq();
}

static uint16_t bus_read(uint32_t address, uint16_t mask)
{
    if (address >= 0x100000 && address < 0x101000) return M.sprites247.ram[address >> 1 & 0x7ff];
    if (address >= 0x101000 && address < 0x102000) return konami_big(M.sprite_ram + (address & 0xffe));        /* a plain RAM on this board */
    if (address >= 0x104000 && address < 0x105000) return konami_big(M.palette + (address & 0xffe));
    if (address >= 0x18c000 && address < 0x198000) return mask & 0x00ff ? k052109_read(&M.tiles, (address - 0x18c000) >> 1) : 0;
    switch (address) {
    case 0x10a000: return M.port[KONAMI_P2_P4];
    case 0x10a002: return M.port[KONAMI_P1_P3];
    case 0x10a004: return (uint16_t)((M.port[KONAMI_EEPROM] & ~0xc0u) | er5911_read(&M.eeprom, konami_now()) << 6);
    case 0x10a00c: return (uint16_t)(k053246_read(&M.sprites247, 0) << 8 | k053246_read(&M.sprites247, 1));
    case 0x108054: if (mask & 0x00ff) { konami_catch_up_sound(); return M.latch[2]; } return 0;
    default: return 0;                                          /* 108050: the 054321 is never busy */
    }
}

static void bus_write(uint32_t address, uint16_t value, uint16_t mask)
{
    if (address >= 0x100000 && address < 0x101000) {
        uint16_t *word = &M.sprites247.ram[address >> 1 & 0x7ff];
        *word = (uint16_t)((*word & ~mask) | (value & mask));
    } else if (address >= 0x101000 && address < 0x102000) konami_store(M.sprite_ram + (address & 0xffe), value, mask);
    else if (address >= 0x104000 && address < 0x105000) konami_store(M.palette + (address & 0xffe), value, mask);
    else if (address >= 0x18c000 && address < 0x198000) {
        if (mask & 0x00ff) { k052109_write(&M.tiles, (address - 0x18c000) >> 1, (uint8_t)value); update_irq(); }
    } else if (address == 0x108000) control_write(value, mask);
    else if (address >= 0x108020 && address < 0x108028) {
        if (mask & 0xff00) M.sprites247.regs[address & 6] = (uint8_t)(value >> 8);
        if (mask & 0x00ff) M.sprites247.regs[(address & 6) + 1] = (uint8_t)value;
    } else if (address >= 0x108040 && address < 0x108060) { if (mask & 0x00ff) konami_k054321_write(address >> 1 & 15, (uint8_t)value); }
    else if (address >= 0x108060 && address < 0x108080) { if (mask & 0x00ff) M.mixer[address >> 1 & 15] = value & 0x3f; }
    /* 10a000: the watchdog, which never bites here */
}

/* ------------------------------------------------------------------ the picture, whole at the start of the vertical blank */

static void draw_to(int last)
{
    const int first = M.drawn, left = M.type->left, width = M.type->width;
    if (last < first) return;
    M.drawn = last + 1;
    konami_draw_layers(&wiring, first, last);
    const sprite_target target = {M.indexed, M.order, width, left, left + width - 1, first, last, M.type->palette_size, 1, TOP_LINE};
    k053247_draw(&M.sprites247, &target);
}

const board_family konami3_family = {init, reset, bus_read, bus_write, z80_read, z80_write, sample, konami_k054321_master, line, draw_to, update_irq,
                                     NULL, NULL, 0, 0, NULL, NULL, NULL};
