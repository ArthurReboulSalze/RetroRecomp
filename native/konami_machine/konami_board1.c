/* The Konami boards of MAME's src/mame/konami/tmnt.cpp: M.I.A. and Teenage Mutant Ninja Turtles.
 *
 * The memory maps, the interrupts, the wiring of the chips and the mix of the sound follow that file (BSD-3-Clause, copyright-holders: Nicola Salmoria), at the
 * revision of the Konami catalogue; see licenses/konami-machine.md. */
#include "konami_internal.h"
#include "k007232.h"
#include "k051960.h"
#include "k052109.h"
#include "upd7759.h"

enum { KONAMI_COINS, KONAMI_P1, KONAMI_P2, KONAMI_P3, KONAMI_P4, KONAMI_DSW1, KONAMI_DSW2, KONAMI_DSW3, PORT_COUNT };
static const char *const ports[PORT_COUNT] = {"COINS", "P1", "P2", "P3", "P4", "DSW1", "DSW2", "DSW3"};

/* ym_gain and pcm_gain are MAME's routes: the mono board adds both sides */
typedef struct { board_type type; unsigned shadow_numerator, shadow_denominator; } board;
static const board boards[] = {
    {{.name = "mia", .main_clock = 8000000, .sound_clock = 3579545, .ym_clock = YM_CLOCK, .rom_bytes = 0x40000, .ram = {0x040000, 0x060000}, .left = 8, .width = 304, .palette_size = 1024,
      .ym_gain = 49152, .pcm_gain = 9830, .mono = 1, .z80_rom = 0x8000, .z80_ram = 0x8000, .z80_ram_bytes = 0x800}, 3, 5},
    /* tmnt: the board sends 320 columns; the first 8 fall in the monitor's overscan (a US 4-player board, MAME Testers 04790), where a level's start leaves a bar */
    {{.name = "tmnt", .main_clock = 8000000, .sound_clock = 3579545, .ym_clock = YM_CLOCK, .rom_bytes = 0x60000, .ram = {0x060000, 0}, .left = 8, .width = 312, .palette_size = 1024,
      .ym_gain = 26214, .pcm_gain = 9830, .mono = 1, .z80_rom = 0x8000, .z80_ram = 0x8000, .z80_ram_bytes = 0x800}, 3, 4},
};
static const board_type *find(const char *name)
{
    for (size_t i = 0; i < sizeof boards / sizeof *boards; i++) if (!strcmp(boards[i].type.name, name)) return &boards[i].type;
    return NULL;
}
static const board *own(void) { return (const board *)M.type; }                 /* `type` is its first member */

static struct {
    konami_region title, upd;
    k052109 tiles;
    k051960 sprites;
    k007232 samples;
    upd7759 voice;
    uint8_t control, sound_latch, sound_reset_port, title_playing;
    uint64_t title_start;               /* the YM2151 sample the title music started at */
    uint8_t priority;                   /* tmnt: the two priority bits */
    int32_t k007232_out;                /* the sample held between two YM2151 samples */
    int voice_taken;                    /* the voice's part of the last state was a good one */
} U;

/* ------------------------------------------------------------------ sound */

/* TMNT's title music: counters on a 640 kHz clock read a ROM of 16-bit words straight into a YM3014 (13 significant bits, Yamaha's floating format). Bit 2
 * of the Z80's port 9000 lets them run; the music plays once. */
enum { TITLE_RATE = 640000 / 32, TITLE_WORDS = 0x40000, TITLE_GAIN = 16384 };

static int32_t title_sample(void)
{
    if (!U.title_playing) return 0;
    const uint64_t at = (M.ym_samples - U.title_start) * 64 * TITLE_RATE / YM_CLOCK;
    if (at >= TITLE_WORDS) { U.title_playing = 0; return 0; }
    const uint8_t *word = U.title.data + 2 * at;
    const unsigned value = ((unsigned)(word[0] | word[1] << 8) >> 3) ^ 0x1e00;         /* sign and exponent inverted */
    return (int16_t)(uint16_t)(value << 6) >> (value >> 10 & 7);
}

/* TMNT's uPD7759, alone with its sample ROM on a 640 kHz clock. */
enum { VOICE_CLOCK = 640000, VOICE_GAIN = 19661 * 128 };       /* 0.30; the chip gives nine bits, MAME scales them by 128 */

static int has_voice(void) { return U.upd.size != 0; }
/* The chip's time at a YM2151 clock, in integers. */
static uint64_t voice_clock(uint64_t ym) { return ym / YM_CLOCK * VOICE_CLOCK + ym % YM_CLOCK * VOICE_CLOCK / YM_CLOCK; }

static int32_t voice_sample(void)
{
    if (!has_voice()) return 0;
    upd7759_run_until(&U.voice, voice_clock(M.ym_samples * 64));
    return upd7759_sample(&U.voice);
}

/* Called with the sound made up to the write or the read, and the voice run to it. */
static void sound_control_write(uint8_t value)
{
    U.sound_reset_port = value;
    if (has_voice()) upd7759_reset_w(&U.voice, value >> 1 & 1);
    if (!(value & 4)) U.title_playing = 0;
    else if (!U.title_playing && U.title.size >= 2 * TITLE_WORDS) { U.title_playing = 1; U.title_start = M.ym_samples; }
}

/* The 007232 makes one sample for two of the YM2151. */
static void sample(int32_t pcm[2])
{
    if (!(M.ym_samples & 1)) {
        int32_t a, b;
        k007232_sample(&U.samples, &a, &b);
        U.k007232_out = a + b;
    }
    pcm[0] = U.k007232_out;
}
/* The title music and the voice, on the one speaker. */
static void master(int64_t mixed[2]) { mixed[0] = mixed[1] = mixed[0] + (int64_t)title_sample() * TITLE_GAIN + (int64_t)voice_sample() * VOICE_GAIN; }

/* A read or a write of TMNT's voice chip: everything made up to the start of the Z80's instruction. */
static void voice_until(uint64_t sound_clock)
{
    konami_sound_until(sound_clock);
    if (has_voice()) upd7759_run_until(&U.voice, voice_clock(konami_ym_clock(sound_clock)));
}

static uint8_t z80_read(uint16_t address, uint64_t now)
{
    switch (address) {
    case 0x9000: return U.sound_reset_port;
    case 0xa000: return U.sound_latch;
    case 0xf000:                                                /* the /BUSY pin */
        if (!has_voice()) return 0;
        voice_until(now);
        return !upd7759_busy(&U.voice);
    case 0xc000: case 0xc001: konami_sound_until(now); return cps1_opm_read(M.opm, address & 1, konami_ym_clock(now));
    default: break;
    }
    if (address >= 0xb000 && address <= 0xb00d) { konami_sound_until(now); return k007232_read(&U.samples, address & 15); }
    return 0;
}

static void z80_write(uint16_t address, uint8_t value, uint64_t now)
{
    if (address == 0xc000 || address == 0xc001) { konami_sound_until(now); cps1_opm_write(M.opm, address & 1, value, konami_ym_clock(now)); return; }
    if (address >= 0xb000 && address <= 0xb00d) {
        konami_sound_until(now);
        if (k007232_write(&U.samples, address & 15, value)) {           /* the external port drives the two volumes */
            k007232_set_volume(&U.samples, 0, (value >> 4) * 0x11, 0);
            k007232_set_volume(&U.samples, 1, 0, (value & 15) * 0x11);
        }
        return;
    }
    if (address == 0x9000) { voice_until(now); sound_control_write(value); return; }
    if (!has_voice()) return;
    if (address == 0xd000) { voice_until(now); upd7759_port_w(&U.voice, value); }
    else if (address == 0xe000) { voice_until(now); upd7759_start_w(&U.voice, !(value & 1)); }
}

/* ------------------------------------------------------------------ the wiring of the tile and sprite chips */

static const unsigned layer_color[3] = {0, 32, 40};
enum { SPRITE_COLOR = 16 };

static void mia_tile(void *board, int layer, unsigned bank, k052109_tile *tile)
{
    (void)board;
    const unsigned color = tile->color;
    tile->flip_x = (color & 4) != 0;
    if (layer == 0) {
        tile->code |= (color & 1) << 8;
        tile->color = layer_color[0] + ((color & 0x80) >> 5) + ((color & 0x10) >> 1);
    } else {
        tile->code |= (color & 1) << 8 | (color & 0x18) << 6 | bank << 11;
        tile->color = layer_color[layer] + (color >> 5 & 7);
    }
}

static void tmnt_tile(void *board, int layer, unsigned bank, k052109_tile *tile)
{
    (void)board;
    const unsigned color = tile->color;
    tile->code |= (color & 3) << 8 | (color & 0x10) << 6 | (color & 0x0c) << 9 | bank << 13;
    tile->color = layer_color[layer] + (color >> 5 & 7);
}

static void mia_sprite(void *board, k051960_sprite *sprite)
{
    (void)board;
    sprite->color = SPRITE_COLOR + (sprite->color & 15);
}

static void tmnt_sprite(void *board, k051960_sprite *sprite)
{
    (void)board;
    sprite->code |= (sprite->color & 0x10) << 9;
    sprite->color = SPRITE_COLOR + (sprite->color & 15);
}

/* ------------------------------------------------------------------ the 68000's bus */

static uint16_t bus_read(uint32_t address, uint16_t mask)
{
    if (address >= 0x080000 && address < 0x081000) return M.palette[address >> 1 & 0x7ff];
    const int four = M.type->ram[1] == 0;                       /* tmnt: ports of the third and fourth players */
    switch (address) {
    case 0x0a0000: return M.port[KONAMI_COINS];
    case 0x0a0002: return M.port[KONAMI_P1];
    case 0x0a0004: return M.port[KONAMI_P2];
    case 0x0a0006: return four ? M.port[KONAMI_P3] : 0;
    case 0x0a0010: return M.port[KONAMI_DSW1];
    case 0x0a0012: return M.port[KONAMI_DSW2];
    case 0x0a0014: return four ? M.port[KONAMI_P4] : 0;
    case 0x0a0018: return M.port[KONAMI_DSW3];
    default: break;
    }
    if (address >= 0x100000 && address < 0x108000) {
        const uint32_t offset = k052109_offset(address);
        if (mask & 0xff00) return (uint16_t)(k052109_read(&U.tiles, offset) << 8);          /* a word access reaches the first half alone */
        return k052109_read(&U.tiles, offset + 0x2000);
    }
    if (address >= 0x140000 && address < 0x140008) {
        const uint64_t ticks = konami_video_ticks(konami_now());
        uint16_t value = 0;
        if (mask & 0xff00) value = (uint16_t)(k051937_read(&U.sprites, address & 7, ticks) << 8);
        if (mask & 0x00ff) value |= k051937_read(&U.sprites, (address & 7) + 1, ticks);
        return value;
    }
    if (address >= 0x140400 && address < 0x140800) {
        uint16_t value = 0;
        if (mask & 0xff00) value = (uint16_t)(k051960_ram_read(&U.sprites, address & 0x3ff) << 8);
        if (mask & 0x00ff) value |= k051960_ram_read(&U.sprites, (address & 0x3ff) + 1);
        return value;
    }
    return 0;
}

static void control_write(uint16_t value)
{
    if ((U.control & 8) && !(value & 8)) {                      /* bit 3, falling: the Z80's interrupt */
        konami_catch_up_sound();
        rr_bz0_ops.pulse_irq();
    }
    U.control = (uint8_t)value;
    if (!(value & 0x20)) rr_sched_set_level(&M.sched, 0, 0);    /* bit 5: the VBLANK interrupt, dropped by writing it 0 */
    k052109_set_rmrd(&U.tiles, value & 0x80);
}

static void bus_write(uint32_t address, uint16_t value, uint16_t mask)
{
    if (address >= 0x080000 && address < 0x081000) { if (mask & 0x00ff) M.palette[address >> 1 & 0x7ff] = (uint8_t)value; return; }
    if (address >= 0x100000 && address < 0x108000) {
        const uint32_t offset = k052109_offset(address);
        if (mask & 0xff00) k052109_write(&U.tiles, offset, (uint8_t)(value >> 8));
        else k052109_write(&U.tiles, offset + 0x2000, (uint8_t)value);
        return;
    }
    if (address >= 0x140000 && address < 0x140008) {
        if (mask & 0xff00) k051937_write(&U.sprites, address & 7, (uint8_t)(value >> 8));
        if (mask & 0x00ff) k051937_write(&U.sprites, (address & 7) + 1, (uint8_t)value);
        return;
    }
    if (address >= 0x140400 && address < 0x140800) {
        if (mask & 0xff00) k051960_ram_write(&U.sprites, address & 0x3ff, (uint8_t)(value >> 8));
        if (mask & 0x00ff) k051960_ram_write(&U.sprites, (address & 0x3ff) + 1, (uint8_t)value);
        return;
    }
    switch (address) {
    case 0x0a0000: control_write(value); break;
    case 0x0a0008: if (mask & 0x00ff) { konami_catch_up_sound(); U.sound_latch = (uint8_t)value; } break;
    case 0x0c0000: if (M.type->ram[1] == 0) U.priority = (value & 0x0c) >> 2; break;        /* tmnt only */
    default: break;                                              /* 0a0010: the watchdog, which never bites here */
    }
}

/* ------------------------------------------------------------------ picture */

static uint8_t expand5(unsigned value) { return (uint8_t)(value << 3 | value >> 2); }

static void color_frame(void)
{
    static uint32_t table[2048 * 2];
    const int entries = M.type->palette_size;
    for (int i = 0; i < entries; i++) {
        const unsigned raw = (unsigned)(M.palette[2 * i] << 8 | M.palette[2 * i + 1]);
        const unsigned r = expand5(raw & 31), g = expand5(raw >> 5 & 31), b = expand5(raw >> 10 & 31);
        const unsigned n = own()->shadow_numerator, d = own()->shadow_denominator;
        table[i] = r << 16 | g << 8 | b;
        table[entries + i] = r * n / d << 16 | g * n / d << 8 | b * n / d;
    }
    for (int i = 0; i < M.type->width * KONAMI_HEIGHT; i++) M.rgb[i] = table[M.indexed[i]];
}

static void draw_frame(void)
{
    /* the flip turns the 320 columns the chips send, whatever part of them the monitor shows */
    const int width = M.type->width, left = M.type->left, extent = 320;
    uint16_t line[KONAMI_MAX_WIDTH];
    const sprite_target target = {M.indexed, NULL, width, left, left + width - 1, TOP_LINE, TOP_LINE + KONAMI_HEIGHT - 1, M.type->palette_size, 1, TOP_LINE};
    static const uint8_t order[3] = {2, 1, 0};                  /* layer B, A, then the fixed one */
    for (int step = 0; step < 3; step++) {
        for (int y = 0; y < KONAMI_HEIGHT; y++) {
            uint16_t *out = M.indexed + y * width;
            k052109_line(&U.tiles, order[step], TOP_LINE + y, left, width, extent, line);
            if (step == 0) for (int x = 0; x < width; x++) out[x] = line[x] & 0x7fff;       /* the background has no transparent pen */
            else for (int x = 0; x < width; x++) if (!(line[x] & K052109_CLEAR)) out[x] = line[x];
        }
        /* bit 0 of the priority: the sprites under layer A (1) or over it (0); always under the fixed layer */
        if (step == ((U.priority & 1) ? 0 : 1)) k051960_draw(&U.sprites, &target);
    }
    color_frame();
}

/* The picture first, then the chips: sprites are one frame late. */
static void vblank(void)
{
    draw_frame();
    k052109_vblank(&U.tiles, 1);
    k051960_vblank(&U.sprites, konami_vblank_ticks());
    if (U.control & 0x20) rr_sched_set_level(&M.sched, 0, 5);
}
static void line(int at) { if (at == TOP_LINE) k052109_vblank(&U.tiles, 0); }

/* ------------------------------------------------------------------ lifetime */

static int init(void)
{
    const int tmnt = M.type->ram[1] == 0;
    const konami_region tiles = konami_rom("tiles"), sprites = konami_rom("sprites");
    memset(&U, 0, sizeof U);
    U.title = konami_rom("title"); U.upd = konami_rom("upd");
    return k052109_init(&U.tiles, tiles.data, tiles.size, tmnt ? tmnt_tile : mia_tile, NULL) &&
           k051960_init(&U.sprites, sprites.data, sprites.size, 1, tmnt ? tmnt_sprite : mia_sprite, NULL);
}
static void release(void) { k052109_free(&U.tiles); k051960_free(&U.sprites); }

static void reset(void)
{
    const konami_region samples = konami_rom("k007232");
    U.title_start = 0;
    U.control = U.sound_latch = U.sound_reset_port = U.priority = U.title_playing = 0;
    U.k007232_out = 0;
    memset(U.tiles.ram, 0, sizeof U.tiles.ram);
    memset(U.sprites.ram, 0, sizeof U.sprites.ram); memset(U.sprites.buffer, 0, sizeof U.sprites.buffer);
    U.sprites.busy_until = 0;
    k052109_reset(&U.tiles);
    k051960_reset(&U.sprites);
    k007232_init(&U.samples, samples.data, samples.size);
    upd7759_init(&U.voice, U.upd.data, U.upd.size);
    upd7759_reset_w(&U.voice, 0);                               /* the board's flip-flops are cleared: /RESET low, /START high */
}
static uint8_t *eeprom(void) { return NULL; }                   /* these boards keep nothing */

/* ------------------------------------------------------------------ the family's parts of a state */

static void walk_state(walk *w)
{
    FIELD(U.title_start, 8); FIELD(U.control, 1); FIELD(U.sound_latch, 1); FIELD(U.sound_reset_port, 1); FIELD(U.title_playing, 1); FIELD(U.priority, 1); FIELD(U.k007232_out, 4);
    k052109_walk(&U.tiles, w); k051960_walk(&U.sprites, w); walk_k007232(w, &U.samples);
    if (w->loading) U.voice_taken = upd7759_state_set(&U.voice, w->at);
    else upd7759_state_get(&U.voice, w->at);
    w->at += UPD7759_STATE_BYTES;
}
enum { STATE_BYTES = 8 + 5 + 4 + K052109_STATE_BYTES + K051960_STATE_BYTES + WALK_K007232_BYTES + UPD7759_STATE_BYTES };

static void walk_memories(walk *w) { block(w, U.tiles.ram, sizeof U.tiles.ram); block(w, U.sprites.ram, sizeof U.sprites.ram); block(w, U.sprites.buffer, sizeof U.sprites.buffer); }
enum { MEMORY_BYTES = K052109_MEMORY_BYTES + K051960_MEMORY_BYTES };

static int plausible(void)
{
    return U.voice_taken && U.title_start <= M.ym_samples && U.title_playing <= 1 && (!U.title_playing || U.title.size >= 2 * TITLE_WORDS) && U.priority <= 3 &&
           U.tiles.tile_flip <= 7 && U.sprites.rom_offset <= 0xff && plausible_k007232(&U.samples, 1);
}

const board_family konami_family = {ports, PORT_COUNT, find, init, release, reset, bus_read, bus_write, z80_read, z80_write, NULL, sample, master, line, vblank, eeprom,
                                    STATE_BYTES, MEMORY_BYTES, walk_state, walk_memories, plausible};
