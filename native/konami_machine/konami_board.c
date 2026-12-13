/* The Konami 68000 boards. See konami_board.h for the source and the licence. */
#include "konami_internal.h"
#include "konami_walk.h"
#include "m68000_board_observe.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* The shared 68000 reaches its first instruction 40 clocks after the release of the reset, as the manual says; MAME's after 34. The phase of the
 * picture and of the E clock against the processor is free on a board, so both are set where MAME's are: the reset is released RESET_RELEASE clocks after
 * power-on and the board's time starts RESET_LEAD clocks late (a multiple of 10, the E clock's period). */
enum { RESET_RELEASE = 4, RESET_LEAD = 10 };
/* MAME's microcoded 68000 samples its interrupt lines this long before the end of most instructions (700 interrupts of M.I.A. measured). SUBQ to an
 * address register and a branch not taken sample earlier: not modelled (docs/KONAMI.md, section 4). */
enum { SAMPLE_LEAD = 3 };
enum { YM_CLOCK = 3579545 };

/* What the boards differ in. Those with a family are in konami_board2.c (MAME's tmnt2.cpp), konami_board3.c (xmen.cpp) and konami_board4.c (rungun.cpp). */
static const board_type board_types[] = {
    {.name = "mia", .main_clock = 8000000, .sound_clock = 3579545, .ym_clock = YM_CLOCK, .rom_bytes = 0x40000, .ram = {0x040000, 0x060000}, .left = 8, .width = 304, .palette_size = 1024,
     .shadow_numerator = 3, .shadow_denominator = 5, .ym_gain = 49152, .pcm_gain = 9830, .z80_rom = 0x8000, .z80_ram = 0x8000, .z80_ram_bytes = 0x800},
    {.name = "tmnt", .main_clock = 8000000, .sound_clock = 3579545, .ym_clock = YM_CLOCK, .rom_bytes = 0x60000, .ram = {0x060000, 0}, .left = 0, .width = 320, .palette_size = 1024,
     .shadow_numerator = 3, .shadow_denominator = 4, .ym_gain = 26214, .pcm_gain = 9830, .z80_rom = 0x8000, .z80_ram = 0x8000, .z80_ram_bytes = 0x800},
    /* ym_gain and pcm_gain are MAME's routes: the mono board adds both sides */
    {.name = "punkshot", .family = &konami2_family, .main_clock = 12000000, .sound_clock = 3579545, .ym_clock = YM_CLOCK, .rom_bytes = 0x40000, .ram = {0x080000, 0}, .left = 16, .width = 288, .palette_size = 2048,
     .ym_gain = 65536, .pcm_gain = 45875, .mono = 1, .irq_level = 4, .z80_rom = 0x8000, .z80_ram = 0xf000, .z80_ram_bytes = 0x800, .z80_ym = 0xf800, .z80_arm = 0xfa00, .z80_pcm = 0xfc00},
    {.name = "lgtnfght", .family = &konami2_family, .main_clock = 12000000, .sound_clock = 3579545, .ym_clock = YM_CLOCK, .rom_bytes = 0x40000, .ram = {0x090000, 0}, .left = 0, .width = 320, .palette_size = 2048,
     .ym_gain = 65536, .pcm_gain = 45875, .irq_level = 5, .z_rejection = 0, .z80_rom = 0x8000, .z80_ram = 0x8000, .z80_ram_bytes = 0x800, .z80_ym = 0xa000, .z80_pcm = 0xc000},
    {.name = "blswhstl", .family = &konami2_family, .main_clock = 16000000, .sound_clock = 3579545, .ym_clock = YM_CLOCK, .rom_bytes = 0x80000, .ram = {0x204000, 0}, .left = 0, .width = 320, .palette_size = 2048,
     .ym_gain = 45875, .pcm_gain = 32768, .swapped = 1, .irq_level = 4, .z_rejection = -1, .z80_rom = 0xf000, .z80_ram = 0xf000, .z80_ram_bytes = 0x800, .z80_ym = 0xf800, .z80_arm = 0xfc00, .z80_pcm = 0xfa00},
    {.name = "ssriders", .highlights = 1, .family = &konami2_family, .main_clock = 16000000, .sound_clock = 8000000, .ym_clock = YM_CLOCK, .rom_bytes = 0xc0000, .ram = {0x104000, 0}, .left = 16, .width = 288, .palette_size = 2048,
     .ym_gain = 65536, .pcm_gain = 45875, .irq_level = 4, .z_rejection = 0, .z80_rom = 0xf000, .z80_ram = 0xf000, .z80_ram_bytes = 0x800, .z80_ym = 0xf800, .z80_arm = 0xfc00, .z80_pcm = 0xfa00},
    {.name = "tmnt2", .highlights = 1, .family = &konami2_family, .main_clock = 16000000, .sound_clock = 8000000, .ym_clock = YM_CLOCK, .rom_bytes = 0x100000, .ram = {0x104000, 0}, .left = 8, .width = 304, .palette_size = 2048,
     .ym_gain = 65536, .pcm_gain = 49152, .irq_level = 4, .z_rejection = 0, .z80_rom = 0xf000, .z80_ram = 0xf000, .z80_ram_bytes = 0x800, .z80_ym = 0xf800, .z80_arm = 0xfc00, .z80_pcm = 0xfa00},
    {.name = "thndrx2", .family = &konami2_family, .main_clock = 12000000, .sound_clock = 3579545, .ym_clock = YM_CLOCK, .rom_bytes = 0x40000, .ram = {0x100000, 0}, .left = 16, .width = 288, .palette_size = 2048,
     .ym_gain = 16384, .pcm_gain = 32768, .irq_level = 4, .z80_rom = 0xf000, .z80_ram = 0xf000, .z80_ram_bytes = 0x800, .z80_ym = 0xf800, .z80_arm = 0xfa00, .z80_pcm = 0xfc00},
    {.name = "xmen", .family = &konami3_family, .main_clock = 16000000, .sound_clock = 8000000, .ym_clock = 4000000, .rom_bytes = 0x100000, .ram = {0x110000, 0}, .left = 8, .width = 304,
     .palette_size = 2048, .ym_gain = 13107, .pcm_gain = 65536, .swapped = 1, .ym_swapped = 1, .z80_rom = 0x8000, .z80_bank = 0xc000, .z80_ram = 0xc000, .z80_ram_bytes = 0x2000},
    /* Run and Gun: no YM2151; its sound clock is 64 times the 054539's 48,000 samples a second, and the 054539's two sides reach the speakers crossed */
    /* pcm_gain: four times MAME's route, on purpose. At MAME's the loudest sample of five minutes is 2,955 of 32,767, 14 dB or more under the other boards; how loud a cabinet
     * plays is its amplifier's setting. */
    {.name = "rng", .family = &konami4_family, .main_clock = 16000000, .sound_clock = 8000000, .ym_clock = 3072000, .rom_bytes = 0x300000, .ram = {0x380000, 0},
     .ram_bytes = 0x20000, .left = 72, .width = 416, .palette_size = 1024, .pcm_gain = 4 * 65536, .swapped = 1, .z80_rom = 0x8000, .z80_bank = 0xc000, .z80_bank_base = 0x10000, .z80_ram = 0xc000,
     .z80_ram_bytes = 0x2000},
};

konami_machine konami_m;

/* ------------------------------------------------------------------ description */

static const char *const port_names[KONAMI_PORTS] = {"COINS", "P1", "P2", "P3", "P4", "DSW1", "DSW2", "DSW3",
                                                     "EEPROM", "DSW1_DSW2", "COINS_DSW3", "P1_P2", "P3_P4", "P1_COINS", "P2_EEPROM", "P1_P3", "P2_P4",
                                                     "SYSTEM", "DSW"};

int konami_port(const char *name)
{
    for (int i = 0; i < KONAMI_PORTS; i++) if (!strcmp(name, port_names[i])) return i;
    return -1;
}

int konami_config_parse(konami_config *config, const char *text, char *error, size_t error_size)
{
    memset(config, 0, sizeof *config);
    if (strncmp(text, "konami-board 1\n", 15)) { snprintf(error, error_size, "not a Konami board description"); return 0; }
    for (const char *line = text + 15; *line; ) {
        char key[16], value[32];
        int port = -1, number = 0;
        if (sscanf(line, "%15s %31s %i", key, value, &number) < 2) { snprintf(error, error_size, "bad line: %.40s", line); return 0; }
        if (!strcmp(key, "set")) snprintf(config->set, sizeof config->set, "%s", value);
        else if (!strcmp(key, "board")) snprintf(config->board, sizeof config->board, "%.15s", value);
        else if (!strcmp(key, "rotation")) config->rotation = atoi(value);
        else if (!strcmp(key, "players")) config->players = atoi(value);
        else if (!strcmp(key, "input") && (port = konami_port(value)) >= 0) config->port_default[port] = (uint16_t)number;
        else { snprintf(error, error_size, "unknown line: %.40s", line); return 0; }
        line = strchr(line, '\n');
        if (!line) break;
        line++;
    }
    return 1;
}

/* ------------------------------------------------------------------ clocks */

/* Every board's line is a whole number of 68000 clocks: 384 pixels of a 6 MHz clock. */
uint32_t konami_line_clocks(void) { return M.type->main_clock / 1000000u * LINE_PIXELS / 6u; }

/* The Z80's clock at a 68000 clock: the rule of the two processors, in integers. */
uint64_t konami_sound_time(uint64_t main_clock)
{
    const uint64_t seconds = main_clock / M.type->main_clock, rest = main_clock % M.type->main_clock;
    return seconds * M.type->sound_clock + rest * M.type->sound_clock / M.type->main_clock;
}

/* The 24 MHz clock the video chips count on. */
uint64_t konami_video_ticks(uint64_t main_clock) { return main_clock * (24000000u / 1000000u) / (M.type->main_clock / 1000000u); }

/* The board's time, in 68000 clocks: the start of the 68000's instruction in progress, seen from a handler. */
uint64_t konami_now(void)
{
    const uint64_t now = rr_sched_now(&M.sched);
    return now > RESET_LEAD ? now - RESET_LEAD : 0;
}

/* The Z80 up to a clock of its own, stopped at the one event that comes from outside it: the 053260's SH1 rise that interrupts it (konami_board2.c), or on Run and
 * Gun the 054539's timer (konami_board4.c). Taken before the first instruction that starts at or after it, however the run is cut. */
static void run_sound(uint64_t clock)
{
    for (;;) {
        const uint64_t limit = M.nmi_at < clock ? M.nmi_at : clock, now = rr_bz0_ops.run_until(limit);
        if (now >= M.nmi_at) {
            if (M.type->family && M.type->family->sound_event) M.type->family->sound_event(M.nmi_at);
            else { M.nmi_at = KONAMI_NEVER; M.nmi_line = 1; rr_bz0_ops.pulse_nmi(); }
        } else if (now >= clock) return;
    }
}

/* Every 68000 access to what the Z80 shares comes here first: the Z80 runs up to the start of the 68000's instruction. */
void konami_catch_up_sound(void) { run_sound(konami_sound_time(konami_now())); }

/* ------------------------------------------------------------------ sound */

/* TMNT's title music: counters on a 640 kHz clock read a ROM of 16-bit words straight into a YM3014 (13 significant bits, Yamaha's floating format). Bit 2
 * of the Z80's port 9000 lets them run; the music plays once. */
enum { TITLE_RATE = 640000 / 32, TITLE_WORDS = 0x40000, TITLE_GAIN = 16384 };

static int32_t title_sample(void)
{
    if (!M.title_playing) return 0;
    const uint64_t at = (M.ym_samples - M.title_start) * 64 * TITLE_RATE / YM_CLOCK;
    if (at >= TITLE_WORDS) { M.title_playing = 0; return 0; }
    const uint8_t *word = M.rom.title + 2 * at;
    const unsigned value = ((unsigned)(word[0] | word[1] << 8) >> 3) ^ 0x1e00;         /* sign and exponent inverted */
    return (int16_t)(uint16_t)(value << 6) >> (value >> 10 & 7);
}

/* TMNT's uPD7759, alone with its sample ROM on a 640 kHz clock. */
enum { VOICE_CLOCK = 640000, VOICE_GAIN = 19661 * 128 };       /* 0.30; the chip gives nine bits, MAME scales them by 128 */

static int has_voice(void) { return M.rom.upd_size != 0; }
/* The chip's time at a YM2151 clock, in integers. */
static uint64_t voice_clock(uint64_t ym) { return ym / YM_CLOCK * VOICE_CLOCK + ym % YM_CLOCK * VOICE_CLOCK / YM_CLOCK; }

static int32_t voice_sample(void)
{
    if (!has_voice()) return 0;
    upd7759_run_until(&M.voice, voice_clock(M.ym_samples * 64));
    return upd7759_sample(&M.voice);
}

/* Called with the sound made up to the write or the read, and the voice run to it. */
static void sound_control_write(uint8_t value)
{
    M.sound_reset_port = value;
    if (has_voice()) upd7759_reset_w(&M.voice, value >> 1 & 1);
    if (!(value & 4)) M.title_playing = 0;
    else if (!M.title_playing && M.rom.title_size >= 2 * TITLE_WORDS) { M.title_playing = 1; M.title_start = M.ym_samples; }
}

static void push_sample(void)
{
    int32_t ym[2], pcm[2] = {0, 0};
    if (M.type->family) M.type->family->sample(pcm);
    else {
        if (!(M.ym_samples & 1)) {                      /* the 007232 makes one sample for two of the YM2151 */
            int32_t a, b;
            k007232_sample(&M.samples, &a, &b);
            M.k007232_out = a + b;
        }
        pcm[0] = M.k007232_out;
    }
    if (M.type->ym_gain) cps1_opm_generate(M.opm, &ym[0], &ym[1]);
    else ym[0] = ym[1] = 0;
    M.ym_samples++;
    int64_t mixed[2];
    for (int side = 0; side < 2; side++) mixed[side] = (int64_t)ym[side ^ M.type->ym_swapped] * M.type->ym_gain + (int64_t)pcm[side ^ M.type->swapped] * M.type->pcm_gain;
    if (!M.type->family) mixed[0] += (int64_t)title_sample() * TITLE_GAIN + (int64_t)voice_sample() * VOICE_GAIN;
    if (!M.type->family || M.type->mono) mixed[0] = mixed[1] = mixed[0] + mixed[1];
    if (M.type->family && M.type->family->master) M.type->family->master(mixed);
    for (int side = 0; side < 2; side++) {
        mixed[side] >>= 16;
        if (mixed[side] > 32767) mixed[side] = 32767;
        if (mixed[side] < -32768) mixed[side] = -32768;
    }
    if (M.audio_count < AUDIO_CAPACITY) {
        M.audio[2 * M.audio_count] = (int16_t)mixed[0];
        M.audio[2 * M.audio_count + 1] = (int16_t)mixed[1];
        M.audio_count++;
    }
}

/* The chips follow the Z80's clock alone, never where a catch-up stopped. */
uint64_t konami_ym_clock(uint64_t sound_clock)
{
    const uint32_t ym = M.type->ym_clock, z80 = M.type->sound_clock;
    return z80 == ym ? sound_clock : sound_clock / z80 * ym + sound_clock % z80 * ym / z80;
}

void konami_sound_until(uint64_t sound_clock)
{
    const uint64_t wanted = konami_ym_clock(sound_clock) / 64;
    while (M.ym_samples < wanted) push_sample();
}

/* A read or a write of TMNT's voice chip: everything made up to the start of the Z80's instruction. */
static void voice_until(uint64_t sound_clock)
{
    konami_sound_until(sound_clock);
    if (has_voice()) upd7759_run_until(&M.voice, voice_clock(konami_ym_clock(sound_clock)));
}

/* The place in the sound ROM of an address of the Z80: the program, then one bank of 16 KiB where the board has some. */
static int rom_place(uint16_t address, uint32_t *offset)
{
    if (address < M.type->z80_rom) *offset = address;
    else if (address < M.type->z80_bank) *offset = M.type->z80_bank_base + M.sound_bank * 0x4000u + (address & 0x3fffu);
    else return 0;
    return 1;
}
static uint8_t *sound_ram(uint16_t address) { const uint32_t at = (uint16_t)(address - M.type->z80_ram); return at < M.type->z80_ram_bytes ? M.sound_ram + at : NULL; }

uint8_t rr_bz0_read(uint16_t address)
{
    uint32_t place;
    if (rom_place(address, &place)) return place < M.rom.audiocpu_size ? M.rom.audiocpu[place] : 0;
    const uint8_t *ram = sound_ram(address);
    if (ram) return *ram;
    const uint64_t now = rr_bz0_ops.now();
    if (M.type->family) return M.type->family->z80_read(address, now);
    switch (address) {
    case 0x9000: return M.sound_reset_port;
    case 0xa000: return M.sound_latch;
    case 0xf000:                                                /* the /BUSY pin */
        if (!has_voice()) return 0;
        voice_until(now);
        return !upd7759_busy(&M.voice);
    case 0xc000: case 0xc001: konami_sound_until(now); return cps1_opm_read(M.opm, address & 1, konami_ym_clock(now));
    default: break;
    }
    if (address >= 0xb000 && address <= 0xb00d) { konami_sound_until(now); return k007232_read(&M.samples, address & 15); }
    return 0;
}

void rr_bz0_write(uint16_t address, uint8_t value)
{
    uint8_t *ram = sound_ram(address);
    if (ram) { *ram = value; return; }
    const uint64_t now = rr_bz0_ops.now();
    if (M.type->family) { M.type->family->z80_write(address, value, now); return; }
    if (address == 0xc000 || address == 0xc001) { konami_sound_until(now); cps1_opm_write(M.opm, address & 1, value, konami_ym_clock(now)); return; }
    if (address >= 0xb000 && address <= 0xb00d) {
        konami_sound_until(now);
        if (k007232_write(&M.samples, address & 15, value)) {           /* the external port drives the two volumes */
            k007232_set_volume(&M.samples, 0, (value >> 4) * 0x11, 0);
            k007232_set_volume(&M.samples, 1, 0, (value & 15) * 0x11);
        }
        return;
    }
    if (address == 0x9000) { voice_until(now); sound_control_write(value); return; }
    if (!has_voice()) return;
    if (address == 0xd000) { voice_until(now); upd7759_port_w(&M.voice, value); }
    else if (address == 0xe000) { voice_until(now); upd7759_start_w(&M.voice, !(value & 1)); }
}

uint8_t rr_bz0_port_in(uint16_t port) { (void)port; return 0; }                        /* no I/O space on these boards */
void rr_bz0_port_out(uint16_t port, uint8_t value) { (void)port; (void)value; }
uint8_t rr_bz0_irq_acknowledge(void) { return 0xff; }

int rr_bz0_code_location(uint16_t address, uint32_t *offset) { return rom_place(address, offset) && *offset < M.rom.audiocpu_size; }

int rr_bz0_code_byte(uint16_t address, int m1, uint8_t *byte)
{
    uint32_t place;
    const uint8_t *ram = sound_ram(address);
    (void)m1;
    if (ram) *byte = *ram;
    else if (rr_bz0_code_location(address, &place)) *byte = M.rom.audiocpu[place];
    else return 0;
    return 1;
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

static void put(uint8_t *bytes, uint16_t value, uint16_t mask)
{
    if (mask & 0xff00) bytes[0] = (uint8_t)(value >> 8);
    if (mask & 0x00ff) bytes[1] = (uint8_t)value;
}

uint32_t konami_work_bytes(void) { return M.type->ram_bytes ? M.type->ram_bytes : WORK_RAM; }

static uint8_t *work_ram(uint32_t address)
{
    for (int i = 0; i < 2; i++)
        if (M.type->ram[i] && address >= M.type->ram[i] && address < M.type->ram[i] + konami_work_bytes()) return M.ram[i] + (address - M.type->ram[i]);
    return NULL;
}

uint32_t konami_tile_offset(uint32_t address)                  /* A12 is not connected: the chip spans twice its range */
{
    const uint32_t offset = (address & 0x7fff) >> 1;
    return (offset & 0x3000) >> 1 | (offset & 0x07ff);
}

static uint16_t bus_read(uint32_t address, uint16_t mask)
{
    address &= 0xfffffe;
    if (address < M.type->rom_bytes) return (uint16_t)(M.rom.maincpu[address] << 8 | M.rom.maincpu[address + 1]);
    const uint8_t *ram = work_ram(address);
    if (ram) return (uint16_t)(ram[0] << 8 | ram[1]);
    if (M.type->family) return M.type->family->read(address, mask);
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
        const uint32_t offset = konami_tile_offset(address);
        if (mask & 0xff00) return (uint16_t)(k052109_read(&M.tiles, offset) << 8);          /* a word access reaches the first half alone */
        return k052109_read(&M.tiles, offset + 0x2000);
    }
    if (address >= 0x140000 && address < 0x140008) {
        const uint64_t ticks = konami_video_ticks(konami_now());
        uint16_t value = 0;
        if (mask & 0xff00) value = (uint16_t)(k051937_read(&M.sprites, address & 7, ticks) << 8);
        if (mask & 0x00ff) value |= k051937_read(&M.sprites, (address & 7) + 1, ticks);
        return value;
    }
    if (address >= 0x140400 && address < 0x140800) {
        uint16_t value = 0;
        if (mask & 0xff00) value = (uint16_t)(k051960_ram_read(&M.sprites, address & 0x3ff) << 8);
        if (mask & 0x00ff) value |= k051960_ram_read(&M.sprites, (address & 0x3ff) + 1);
        return value;
    }
    return 0;
}

static void control_write(uint16_t value)
{
    if ((M.control & 8) && !(value & 8)) {                      /* bit 3, falling: the Z80's interrupt */
        konami_catch_up_sound();
        rr_bz0_ops.pulse_irq();
    }
    M.control = (uint8_t)value;
    if (!(value & 0x20)) rr_sched_set_level(&M.sched, 0, 0);    /* bit 5: the VBLANK interrupt, dropped by writing it 0 */
    k052109_set_rmrd(&M.tiles, value & 0x80);
}

static void bus_write(uint32_t address, uint16_t value, uint16_t mask)
{
    address &= 0xfffffe;
    uint8_t *ram = work_ram(address);
    if (ram) { put(ram, value, mask); return; }
    if (M.type->family) { M.type->family->write(address, value, mask); return; }
    if (address >= 0x080000 && address < 0x081000) { if (mask & 0x00ff) M.palette[address >> 1 & 0x7ff] = (uint8_t)value; return; }
    if (address >= 0x100000 && address < 0x108000) {
        const uint32_t offset = konami_tile_offset(address);
        if (mask & 0xff00) k052109_write(&M.tiles, offset, (uint8_t)(value >> 8));
        else k052109_write(&M.tiles, offset + 0x2000, (uint8_t)value);
        return;
    }
    if (address >= 0x140000 && address < 0x140008) {
        if (mask & 0xff00) k051937_write(&M.sprites, address & 7, (uint8_t)(value >> 8));
        if (mask & 0x00ff) k051937_write(&M.sprites, (address & 7) + 1, (uint8_t)value);
        return;
    }
    if (address >= 0x140400 && address < 0x140800) {
        if (mask & 0xff00) k051960_ram_write(&M.sprites, address & 0x3ff, (uint8_t)(value >> 8));
        if (mask & 0x00ff) k051960_ram_write(&M.sprites, (address & 0x3ff) + 1, (uint8_t)value);
        return;
    }
    switch (address) {
    case 0x0a0000: control_write(value); break;
    case 0x0a0008: if (mask & 0x00ff) { konami_catch_up_sound(); M.sound_latch = (uint8_t)value; } break;
    case 0x0c0000: if (M.type->ram[1] == 0) M.priority = (value & 0x0c) >> 2; break;        /* tmnt only */
    default: break;                                              /* 0a0010: the watchdog, which never bites here */
    }
}

uint8_t rr_bd0_bus_read8(uint32_t address)
{
    return address & 1 ? (uint8_t)bus_read(address, 0x00ff) : (uint8_t)(bus_read(address, 0xff00) >> 8);
}
uint16_t rr_bd0_bus_read16(uint32_t address) { return bus_read(address, 0xffff); }
/* The 68000 puts a byte on both halves of its data bus. */
void rr_bd0_bus_write8(uint32_t address, uint8_t value) { bus_write(address, (uint16_t)(value * 0x101), address & 1 ? 0x00ff : 0xff00); }
void rr_bd0_bus_write16(uint32_t address, uint16_t value) { bus_write(address, value, 0xffff); }

int rr_bd0_code_location(uint32_t address, RrBoardCode *code)
{
    address &= 0xffffff;
    if (address < M.type->rom_bytes) { *code = (RrBoardCode){REGION_ROM, address, M.type->rom_bytes - address, M.rom.maincpu + address}; return 1; }
    for (int i = 0; i < 2; i++)
        if (M.type->ram[i] && address >= M.type->ram[i] && address < M.type->ram[i] + konami_work_bytes()) {
            const uint32_t offset = address - M.type->ram[i];
            *code = (RrBoardCode){(uint32_t)(REGION_RAM_A + i), offset, konami_work_bytes() - offset, M.ram[i] + offset};
            return 1;
        }
    return 0;
}

int rr_bd0_live_word(uint32_t address, uint16_t *word)
{
    RrBoardCode code;
    if (!rr_bd0_code_location(address, &code) || code.available < 2) return 0;
    *word = (uint16_t)(code.bytes[0] << 8 | code.bytes[1]);
    return 1;
}

int rr_bd0_int_ack(int level)                                                    /* the game drops the line itself */
{
    (void)level;
    rr_sched_autovector_wait(&M.sched, 0);
    return RR_BOARD_AUTOVECTOR;
}
void rr_bd0_reset_instruction(void) {}                                           /* nothing is wired to the 68000's RESET output */

/* What a conversion's runs interpret, for the next pass. */
enum { OBSERVED_ROWS = 1 << 13 };
static RrObservedRow seen_rows[OBSERVED_ROWS];
static RrObserved seen;
static int observing;
void rr_bd0_note_interpreted(uint32_t pc) { if (observing) rr_board_observe(&seen, pc, rr_bd0_code_location, rr_bd0_live_word); }
void konami_observe(int on) { observing = on; *rr_bz0_ops.observe = on; }
void konami_write_observed(FILE *file)
{
    fputs("{\"m68k\":", file); rr_observed_write(&seen, file);
    fputs(",\"z80\":{", file); rr_bz0_ops.report_seen(file); fputs("}}\n", file);
}
void konami_each_observed(void (*place)(void *, uint32_t, uint32_t, const uint8_t *, unsigned), void (*sound_rom)(uint32_t), void (*sound_ram)(uint16_t, const uint8_t[4]))
{
    rr_observed_each(&seen, REGION_RAM_A, REGION_RAM_B, place, NULL);              /* The program ROM is translated whole: the work RAMs alone. */
    rr_bz0_ops.each_seen(sound_rom, sound_ram);
}
void konami_force_reference(int on) { *rr_bd0_ops.force_reference = on; *rr_bz0_ops.force_reference = on; }
void konami_get_counters(konami_counters *out)
{
    *out = (konami_counters){*rr_bd0_ops.native_instructions, *rr_bd0_ops.interpreted_instructions, *rr_bz0_ops.native_instructions,
                             *rr_bz0_ops.interpreted_instructions, rr_bd0_ops.reg(19), rr_bz0_ops.reg(7)};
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
        const unsigned n = M.type->shadow_numerator, d = M.type->shadow_denominator;
        table[i] = r << 16 | g << 8 | b;
        table[entries + i] = r * n / d << 16 | g * n / d << 8 | b * n / d;
    }
    for (int i = 0; i < M.type->width * KONAMI_HEIGHT; i++) M.rgb[i] = table[M.indexed[i]];
}

static void draw_frame(void)
{
    const int width = M.type->width, left = M.type->left, extent = 2 * left + width;
    uint16_t line[KONAMI_MAX_WIDTH];
    const sprite_target target = {M.indexed, NULL, width, left, left + width - 1, TOP_LINE, TOP_LINE + KONAMI_HEIGHT - 1, M.type->palette_size, 1, TOP_LINE};
    static const uint8_t order[3] = {2, 1, 0};                  /* layer B, A, then the fixed one */
    for (int step = 0; step < 3; step++) {
        for (int y = 0; y < KONAMI_HEIGHT; y++) {
            uint16_t *out = M.indexed + y * width;
            k052109_line(&M.tiles, order[step], TOP_LINE + y, left, width, extent, line);
            if (step == 0) for (int x = 0; x < width; x++) out[x] = line[x] & 0x7fff;       /* the background has no transparent pen */
            else for (int x = 0; x < width; x++) if (!(line[x] & K052109_CLEAR)) out[x] = line[x];
        }
        /* bit 0 of the priority: the sprites under layer A (1) or over it (0); always under the fixed layer */
        if (step == ((M.priority & 1) ? 0 : 1)) k051960_draw(&M.sprites, &target);
    }
    color_frame();
}

/* ------------------------------------------------------------------ frame */

static void vblank_start(void)
{
    const uint64_t now = M.lines_run * konami_line_clocks();
    /* the picture first, then the chips: sprites are one frame late */
    if (M.type->family) {
        M.type->family->draw_to(VBLANK_LINE - 1);
        if (M.type->family->color) M.type->family->color(); else konami_color();
    }
    else draw_frame();
    k052109_vblank(&M.tiles, 1);
    k051960_vblank(&M.sprites, konami_video_ticks(now));
    if (M.type->family) M.type->family->update_irq();
    else if (M.control & 0x20) rr_sched_set_level(&M.sched, 0, 5);
    M.frame++;
}

void konami_run_frame(void)
{
    M.audio_count = 0;
    for (int n = 0; n < LINES; n++) {
        M.lines_run++;
        const uint64_t end = M.lines_run * konami_line_clocks();
        rr_sched_run_until(&M.sched, end + RESET_LEAD);
        run_sound(konami_sound_time(end));
        konami_sound_until(konami_sound_time(end));
        const int line = (int)((M.lines_run + VBLANK_LINE) % LINES);
        if (line == 0) M.drawn = TOP_LINE;
        if (M.type->family && M.type->family->line) M.type->family->line(line);
        if (line == TOP_LINE) k052109_vblank(&M.tiles, 0);
        else if (line == VBLANK_LINE) vblank_start();
    }
}

/* ------------------------------------------------------------------ lifetime */

int konami_init(const konami_config *config, const konami_regions *regions)
{
    konami_shutdown();
    memset(&M, 0, sizeof M);
    M.config = *config;
    M.rom = *regions;
    for (size_t i = 0; i < sizeof board_types / sizeof *board_types; i++) if (!strcmp(board_types[i].name, config->board)) M.type = &board_types[i];
    if (!M.type || !regions->maincpu || regions->maincpu_size < M.type->rom_bytes || !regions->audiocpu) return 0;
    if (M.type->family) { if (!M.type->family->init()) return 0; }
    else {
        const int tmnt = M.type->ram[1] == 0;
        if (!k052109_init(&M.tiles, regions->tiles, regions->tiles_size, tmnt ? tmnt_tile : mia_tile, NULL)) return 0;
        if (!k051960_init(&M.sprites, regions->sprites, regions->sprites_size, 1, tmnt ? tmnt_sprite : mia_sprite, NULL)) return 0;
    }
    M.opm = cps1_opm_create(NULL, NULL);                        /* its interrupt is not wired */
    if (!M.opm) return 0;
    M.opm_bytes = cps1_opm_save(M.opm, NULL, 0);
    rr_observed_init(&seen, seen_rows, OBSERVED_ROWS);
    konami_reset();
    M.undo = malloc(konami_state_bytes());
    return M.undo != NULL;
}

void konami_reset(void)
{
    memset(M.ram, 0, sizeof M.ram); memset(M.palette, 0, sizeof M.palette); memset(M.sound_ram, 0, sizeof M.sound_ram);
    for (int i = 0; i < KONAMI_PORTS; i++) M.port[i] = M.config.port_default[i];
    M.lines_run = M.ym_samples = M.title_start = M.frame = 0;
    M.control = M.sound_latch = M.sound_reset_port = M.priority = M.title_playing = 0;
    M.k007232_out = 0;
    memset(M.tiles.ram, 0, sizeof M.tiles.ram);
    memset(M.sprites.ram, 0, sizeof M.sprites.ram); memset(M.sprites.buffer, 0, sizeof M.sprites.buffer);
    M.sprites.busy_until = 0;
    k052109_reset(&M.tiles);
    k051960_reset(&M.sprites);
    k007232_init(&M.samples, M.rom.k007232, M.rom.k007232_size);
    M.drawn = TOP_LINE;
    M.nmi_at = KONAMI_NEVER;
    M.nmi_line = 0;
    cps1_opm_reset(M.opm);
    rr_bz0_ops.init();
    rr_bz0_ops.reset();
    upd7759_init(&M.voice, M.rom.upd, M.rom.upd_size);
    upd7759_reset_w(&M.voice, 0);                               /* the board's flip-flops are cleared: /RESET low, /START high */
    if (M.type->family) M.type->family->reset();
    const RrBoardCpuOps *cpus[1] = {&rr_bd0_ops};
    rr_sched_init(&M.sched, cpus, 1, NULL);
    M.sched.sample_lead = SAMPLE_LEAD;
    rr_sched_run_until(&M.sched, RESET_RELEASE);
    rr_sched_set_reset(&M.sched, 0, 0);
}

void konami_shutdown(void)
{
    k052109_free(&M.tiles);
    k051960_free(&M.sprites);
    k053245_free(&M.objects);
    k053247_free(&M.sprites247);
    if (M.opm) cps1_opm_destroy(M.opm);
    M.opm = NULL;
    free(M.undo);
    M.undo = NULL;
}

void konami_set_port(int port, uint16_t value) { if (port >= 0 && port < KONAMI_PORTS) M.port[port] = value; }
uint16_t konami_port_default(int port) { return port >= 0 && port < KONAMI_PORTS ? M.config.port_default[port] : 0; }
const uint32_t *konami_framebuffer(void) { return M.rgb; }
int konami_width(void) { return M.type->width; }
uint32_t konami_audio_clock(void) { return M.type->ym_clock; }
const int16_t *konami_audio(size_t *samples) { *samples = M.audio_count; return M.audio; }
/* The EEPROM of the boards that have one, for the player's save file. */
int konami_has_eeprom(void) { return M.type && M.type->family && strcmp(M.type->name, "punkshot") && strcmp(M.type->name, "lgtnfght"); }
void konami_eeprom_get(uint8_t *out) { memcpy(out, M.eeprom.data, ER5911_BYTES); }
void konami_eeprom_put(const uint8_t *in) { memcpy(M.eeprom.data, in, ER5911_BYTES); }
uint32_t konami_main_pc(void) { return rr_bd0_ops.reg(19); }

static const board_family *own_parts(void);
uint64_t konami_ram_hash(void)
{
    if (own_parts()) { uint64_t machine, memories; konami_hashes(&machine, &memories); return memories; }      /* Run and Gun: every memory of the state */
    const struct { const void *data; size_t size; } parts[] = {{M.ram[0], konami_work_bytes()}, {M.ram[1], konami_work_bytes()}, {M.palette, sizeof M.palette}, {M.sound_ram, sizeof M.sound_ram},
        {M.tiles.ram, sizeof M.tiles.ram}, {M.sprites.ram, sizeof M.sprites.ram}, {M.sprites.buffer, sizeof M.sprites.buffer}};
    uint64_t hash = 0xcbf29ce484222325ull;
    for (size_t p = 0; p < sizeof parts / sizeof *parts; p++)
        for (size_t i = 0; i < parts[p].size; i++) { hash ^= ((const uint8_t *)parts[p].data)[i]; hash *= 0x100000001b3ull; }
    return hash;
}

/* ------------------------------------------------------------------ state */

/* Fields in a fixed order, little-endian, never a raw structure. One walk writes and reads them. */
#define STATE_MAGIC "RRKONM01"

static void walk_board(walk *w)
{
    FIELD(M.lines_run, 8); FIELD(M.ym_samples, 8); FIELD(M.title_start, 8); FIELD(M.frame, 8);
    FIELD(M.control, 1); FIELD(M.sound_latch, 1); FIELD(M.sound_reset_port, 1); FIELD(M.title_playing, 1); FIELD(M.priority, 1);
    FIELD(M.k007232_out, 4);
    FIELD(M.drawn, 4); FIELD(M.nmi_at, 8); FIELD(M.nmi_blocked, 8); FIELD(M.nmi_line, 1); FIELD(M.last_irq, 1); FIELD(M.dim_c, 1); FIELD(M.dim_v, 1); FIELD(M.tile_bank, 1);
    FIELD(M.random, 4);
    block(w, M.latch, 3); FIELD(M.volume, 1); FIELD(M.speakers, 1); FIELD(M.muted, 1); FIELD(M.irq5_enabled, 1); FIELD(M.irq5, 1); FIELD(M.sound_bank, 1); FIELD(M.pcm_phase, 1);
    for (int n = 0; n < 4; n++) FIELD(M.pcm_sides[n >> 1][n & 1], 4);
    block(w, M.mixer, sizeof M.mixer); block(w, M.hits.regs, sizeof M.hits.regs); block(w, M.protection, sizeof M.protection); block(w, M.extra, sizeof M.extra);
}

static void walk_chips(walk *w)
{
    k052109 *t = &M.tiles;
    block(w, t->rom_bank, 4); block(w, t->rom_bank_test, 4);
    FIELD(t->tile_flip, 1); FIELD(t->rmrd, 1); FIELD(t->irq_control, 1); FIELD(t->rom_sub_bank, 1); FIELD(t->scroll_control, 1); FIELD(t->address_map, 1);
    FIELD(t->extra_ram, 1); FIELD(t->latched_control, 1); FIELD(t->irq, 1);
    block(w, t->latched_x[0], sizeof t->latched_x); block(w, t->latched_y[0], sizeof t->latched_y);
    k051960 *s = &M.sprites;
    block(w, s->rom_select, 3); FIELD(s->control, 1); FIELD(s->shadow_config, 1); FIELD(s->rom_offset, 4); FIELD(s->busy_until, 8); FIELD(s->irq, 1);
    walk_k007232(w, &M.samples);
    block(w, M.objects.regs, 16); FIELD(M.objects.rom_bank, 1);
    for (int n = 0; n < 4; n++) {
        k053260_voice *v = &M.pcm.voice[n];
        FIELD(v->position, 4); FIELD(v->start, 4); FIELD(v->counter, 2); FIELD(v->length, 2); FIELD(v->pitch, 2); FIELD(v->output, 1); FIELD(v->playing, 1);
        FIELD(v->volume, 1); FIELD(v->pan, 1); FIELD(v->loop, 1); FIELD(v->kadpcm, 1); FIELD(v->reverse, 1);
    }
    block(w, M.pcm.port, 4); FIELD(M.pcm.key_on, 1); FIELD(M.pcm.mode, 1);
    er5911 *e = &M.eeprom;
    block(w, e->data, ER5911_BYTES); FIELD(e->state, 1); FIELD(e->command, 1); FIELD(e->locked, 1); FIELD(e->cs, 1); FIELD(e->clk, 1); FIELD(e->di, 1); FIELD(e->bits, 1);
    FIELD(e->address, 1); FIELD(e->accumulator, 2); FIELD(e->shift, 4); FIELD(e->cs_rise, 8); FIELD(e->ready_at, 8);
}

/* The 054539's fields, without its RAM (with the memories). */
void konami_walk_k054539(walk *w, k054539 *p)
{
    block(w, p->regs, sizeof p->regs); block(w, p->latch[0], sizeof p->latch);
    for (int n = 0; n < 8; n++) { FIELD(p->voice[n].pos, 4); FIELD(p->voice[n].pfrac, 4); FIELD(p->voice[n].val, 4); FIELD(p->voice[n].pval, 4); }
    FIELD(p->reverb_at, 4); FIELD(p->pointer, 4); FIELD(p->bank, 1);
}

/* X-Men's two chips, in its states and Run and Gun's alone. */
static int has_539(void) { return M.rom.k054539_size != 0; }
static void walk_xmen(walk *w)
{
    block(w, M.sprites247.regs, 8); FIELD(M.sprites247.rom_reading, 1);
    konami_walk_k054539(w, &M.pcm539);
}
static const board_family *own_parts(void) { return M.type->family && M.type->family->walk_state ? M.type->family : NULL; }
enum { XMEN_BYTES = 9 + 0x230 + 24 + 8 * 16 + 9 };

static void walk_memories(walk *w)
{
    block(w, M.ram[0], konami_work_bytes());
    if (M.type->ram[1]) block(w, M.ram[1], konami_work_bytes());
    block(w, M.palette, sizeof M.palette); block(w, M.sound_ram, M.type->z80_ram_bytes); block(w, M.tiles.ram, sizeof M.tiles.ram);
    block(w, M.sprites.ram, sizeof M.sprites.ram); block(w, M.sprites.buffer, sizeof M.sprites.buffer);
    if (has_539()) {
        block(w, M.sprite_ram, sizeof M.sprite_ram);
        for (int n = 0; n < 0x800; n++) FIELD(M.sprites247.ram[n], 2);
        for (int n = 0; n < 0x4000; n++) FIELD(M.pcm539.reverb[n], 2);
    } else if (M.type->family) {
        block(w, M.sprite_ram, sizeof M.sprite_ram);
        for (int n = 0; n < 0x400; n++) { FIELD(M.objects.ram[n], 2); FIELD(M.objects.buffer[n], 2); }
    }
    if (own_parts()) own_parts()->walk_memories(w);
}

enum { HEAD_BYTES = 8 + 8 + 16, BOARD_BYTES = 4 * 8 + 5 + 4 + 4 + 16 + 5 + 4 + 10 + 16 + 16 + 32 + 32 + 128,
       CHIP_BYTES = 8 + 9 + 0x400 + 0x80 + 3 + 2 + 4 + 8 + 1 + WALK_K007232_BYTES + 17 + 4 * 21 + 6 + ER5911_BYTES + 8 + 2 + 4 + 16 };
static size_t memory_bytes(void)
{
    return (M.type->ram[1] ? 2u : 1u) * konami_work_bytes() + (own_parts() ? own_parts()->memory_bytes : 0) + sizeof M.palette + M.type->z80_ram_bytes + sizeof M.tiles.ram + sizeof M.sprites.ram + sizeof M.sprites.buffer +
           (has_539() ? sizeof M.sprite_ram + sizeof M.sprites247.ram + sizeof M.pcm539.reverb : M.type->family ? sizeof M.sprite_ram + sizeof M.objects.ram + sizeof M.objects.buffer : 0);
}

size_t konami_state_bytes(void)
{
    return HEAD_BYTES + BOARD_BYTES + CHIP_BYTES + (has_539() ? XMEN_BYTES : 0) + (own_parts() ? own_parts()->state_bytes : 0) + UPD7759_STATE_BYTES + RR_BOARD_Z80_STATE_BYTES + rr_sched_state_bytes(&M.sched) + memory_bytes() + M.opm_bytes;
}

void konami_state_save(uint8_t *out)
{
    walk w = {out, 0};
    memset(out, 0, HEAD_BYTES);
    memcpy(out, STATE_MAGIC, 8);
    w.at = out + 8; give(&w, konami_state_bytes(), 8);
    memcpy(w.at, M.type->name, strlen(M.type->name));           /* shorter than the 16 bytes left */
    w.at = out + HEAD_BYTES;
    walk_board(&w); walk_chips(&w);
    if (has_539()) walk_xmen(&w);
    if (own_parts()) own_parts()->walk_state(&w);
    upd7759_state_get(&M.voice, w.at); w.at += UPD7759_STATE_BYTES;
    rr_bz0_ops.state_get(w.at); w.at += RR_BOARD_Z80_STATE_BYTES;
    rr_sched_state_save(&M.sched, w.at); w.at += rr_sched_state_bytes(&M.sched);
    walk_memories(&w);
    cps1_opm_save(M.opm, w.at, M.opm_bytes);
}

/* What the code of the board and of its chips relies on; every other value is one the game could have written. */
static int plausible(void)
{
    const uint64_t due = konami_ym_clock(konami_sound_time(M.lines_run * konami_line_clocks())) / 64;
    if (M.lines_run % LINES || M.frame != M.lines_run / LINES || M.ym_samples < due || M.ym_samples > due + 2 || M.title_start > M.ym_samples) return 0;
    if (M.title_playing > 1 || (M.title_playing && M.rom.title_size < 2 * TITLE_WORDS) || M.priority > 3 || M.tiles.tile_flip > 7 || M.sprites.rom_offset > 0xff) return 0;
    if (!plausible_k007232(&M.samples, 1)) return 0;
    for (int n = 0; n < 4; n++) {
        const k053260_voice *v = &M.pcm.voice[n];
        if (v->pitch > 0xfff || v->counter >= 0x2000 || v->pan > 7 || v->kadpcm > 1 || v->playing > 1 || v->loop > 1 || v->reverse > 1 || v->volume > 127) return 0;
    }
    if (M.drawn < TOP_LINE || M.drawn > VBLANK_LINE || M.nmi_line > 1 || M.last_irq > 1 || M.tile_bank > 1 || M.eeprom.state > 5 || M.eeprom.address >= ER5911_BYTES || M.eeprom.di > 1) return 0;
    if (M.volume > 64 || M.muted > 1 || M.irq5_enabled > 1 || M.irq5 > 1 || M.sound_bank > 7 || M.pcm_phase > 124) return 0;
    if (M.pcm539.reverb_at > 0x1fff || M.pcm539.pointer > 0x1ffff) return 0;
    for (int n = 0; n < 8; n++) if (M.pcm539.voice[n].pfrac > 1 << 28 || M.pcm539.voice[n].pfrac < -(1 << 28)) return 0;
    return 1;
}

static int apply(const uint8_t *in)
{
    walk w = {(uint8_t *)in + HEAD_BYTES, 1};                   /* read only: the walk is loading */
    walk_board(&w); walk_chips(&w);
    if (has_539()) walk_xmen(&w);
    if (own_parts()) own_parts()->walk_state(&w);
    if (!plausible() || (own_parts() && !own_parts()->plausible())) return 0;
    if (!upd7759_state_set(&M.voice, w.at)) return 0;
    w.at += UPD7759_STATE_BYTES;
    if (!rr_bz0_ops.state_set(w.at)) return 0;
    w.at += RR_BOARD_Z80_STATE_BYTES;
    if (!rr_sched_state_load(&M.sched, w.at, rr_sched_state_bytes(&M.sched))) return 0;
    w.at += rr_sched_state_bytes(&M.sched);
    walk_memories(&w);
    return cps1_opm_load(M.opm, w.at, M.opm_bytes);
}

int konami_state_load(const uint8_t *in, size_t size)
{
    uint8_t head[HEAD_BYTES];
    if (size != konami_state_bytes()) return 0;
    konami_state_save(M.undo);
    memcpy(head, M.undo, HEAD_BYTES);
    if (memcmp(in, head, HEAD_BYTES)) return 0;                 /* another board, another size, another version */
    if (!apply(in)) { apply(M.undo); return 0; }
    M.audio_count = 0;
    return 1;
}

/* Everything but the memories, and the memories: together the whole state. */
void konami_hashes(uint64_t *machine, uint64_t *memories)
{
    const size_t size = konami_state_bytes(), memory = memory_bytes(), first = size - M.opm_bytes - memory;
    uint64_t hash[2] = {0xcbf29ce484222325ull, 0xcbf29ce484222325ull};
    konami_state_save(M.undo);
    for (size_t i = 0; i < size; i++) {
        uint64_t *h = &hash[i >= first && i < first + memory];
        *h = (*h ^ M.undo[i]) * 0x100000001b3ull;
    }
    *machine = hash[0]; *memories = hash[1];
}
