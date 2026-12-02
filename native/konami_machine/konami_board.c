/* The Konami 68000 boards. See konami_board.h for the source and the licence. */
#include "konami_board.h"
#include "k007232.h"
#include "k051960.h"
#include "k052109.h"
#include "cps1_opm.h"
#include "m68000_board_instance.h"
#include "m68000_board_sched.h"
#include "upd7759.h"
#include "z80_board_cpu.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

RR_BOARD_CPU(0)
RR_BOARD_Z80(0)

enum { LINES = 264, LINE_PIXELS = 384, PIXEL_CLOCK = 6000000, VBLANK_LINE = 240, TOP_LINE = 16 };
/* The shared 68000 reaches its first instruction 40 clocks after the release of the reset, as the manual says; MAME's after 34. The phase of the
 * picture and of the E clock against the processor is free on a board, so both are set where MAME's are: the reset is released RESET_RELEASE clocks after
 * power-on and the board's time starts RESET_LEAD clocks late (a multiple of 10, the E clock's period). */
enum { RESET_RELEASE = 4, RESET_LEAD = 10 };
/* MAME's microcoded 68000 samples its interrupt lines this long before the end of most instructions (700 interrupts of M.I.A. measured). SUBQ to an
 * address register and a branch not taken sample earlier: not modelled (docs/KONAMI.md, section 4). */
enum { SAMPLE_LEAD = 3 };
enum { WORK_RAM = 0x4000, AUDIO_CAPACITY = 2048 };
enum { REGION_ROM = 1, REGION_RAM_A, REGION_RAM_B };

typedef struct {
    const char *name;
    uint32_t main_clock, sound_clock;
    uint32_t rom_bytes;
    uint32_t ram[2];                    /* work RAM blocks of 16 KiB; 0: none */
    int left, width;                    /* visible columns */
    int palette_size;
    unsigned shadow_numerator, shadow_denominator;
    int ym_gain, k007232_gain;          /* 16.16, of each chip output */
} board_type;

static const board_type board_types[] = {
    {"mia", 8000000, 3579545, 0x40000, {0x040000, 0x060000}, 8, 304, 1024, 3, 5, 49152, 9830},
    {"tmnt", 8000000, 3579545, 0x60000, {0x060000, 0}, 0, 320, 1024, 3, 4, 26214, 9830},
};

static struct {
    konami_config config;
    konami_regions rom;
    const board_type *type;
    k052109 tiles;
    k051960 sprites;
    k007232 samples;
    cps1_opm *opm;
    upd7759 voice;
    RrBoardSched sched;
    /* state */
    uint8_t ram[2][WORK_RAM], palette[2048], sound_ram[0x800];
    uint16_t port[KONAMI_PORTS];
    uint64_t lines_run;                 /* since the reset; line 0 of the count is the first of VBLANK */
    uint64_t ym_samples;                /* samples made since the reset */
    uint8_t control, sound_latch, sound_reset_port, title_playing;
    uint64_t title_start;               /* the YM2151 sample the title music started at */
    uint8_t priority;                   /* tmnt: the two priority bits */
    int32_t k007232_out;                /* the sample held between two YM2151 samples */
    uint64_t frame;
    /* not state */
    uint16_t indexed[KONAMI_MAX_WIDTH * KONAMI_HEIGHT];
    uint32_t rgb[KONAMI_MAX_WIDTH * KONAMI_HEIGHT];
    int16_t audio[AUDIO_CAPACITY];
    size_t audio_count;
} M;

/* ------------------------------------------------------------------ description */

static const char *const port_names[KONAMI_PORTS] = {"COINS", "P1", "P2", "P3", "P4", "DSW1", "DSW2", "DSW3"};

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
static uint32_t line_clocks(void) { return M.type->main_clock / 1000000u * LINE_PIXELS / 6u; }

/* The Z80's clock at a 68000 clock: the rule of the two processors, in integers. */
static uint64_t sound_time(uint64_t main_clock)
{
    const uint64_t seconds = main_clock / M.type->main_clock, rest = main_clock % M.type->main_clock;
    return seconds * M.type->sound_clock + rest * M.type->sound_clock / M.type->main_clock;
}

/* The 24 MHz clock the video chips count on. */
static uint64_t video_ticks(uint64_t main_clock) { return main_clock * (24000000u / 1000000u) / (M.type->main_clock / 1000000u); }

/* The board's time, in 68000 clocks: the start of the 68000's instruction in progress, seen from a handler. */
static uint64_t board_now(void)
{
    const uint64_t now = rr_sched_now(&M.sched);
    return now > RESET_LEAD ? now - RESET_LEAD : 0;
}

/* Every 68000 access to what the Z80 shares comes here first: the Z80 runs up to the start of the 68000's instruction. */
static void catch_up_sound(void) { rr_bz0_ops.run_until(sound_time(board_now())); }

/* ------------------------------------------------------------------ sound */

/* TMNT's title music: counters on a 640 kHz clock read a ROM of 16-bit words straight into a YM3014 (13 significant bits, Yamaha's floating format). Bit 2
 * of the Z80's port 9000 lets them run; the music plays once. */
enum { TITLE_RATE = 640000 / 32, TITLE_WORDS = 0x40000, TITLE_GAIN = 16384 };

static int32_t title_sample(void)
{
    if (!M.title_playing) return 0;
    const uint64_t at = (M.ym_samples - M.title_start) * 64 * TITLE_RATE / KONAMI_YM_CLOCK;
    if (at >= TITLE_WORDS) { M.title_playing = 0; return 0; }
    const uint8_t *word = M.rom.title + 2 * at;
    const unsigned value = ((unsigned)(word[0] | word[1] << 8) >> 3) ^ 0x1e00;         /* sign and exponent inverted */
    return (int16_t)(uint16_t)(value << 6) >> (value >> 10 & 7);
}

/* TMNT's uPD7759, alone with its sample ROM on a 640 kHz clock. */
enum { VOICE_CLOCK = 640000, VOICE_GAIN = 19661 * 128 };       /* 0.30; the chip gives nine bits, MAME scales them by 128 */

static int has_voice(void) { return M.rom.upd_size != 0; }
/* The chip's time at a YM2151 clock, in integers. */
static uint64_t voice_clock(uint64_t ym) { return ym / KONAMI_YM_CLOCK * VOICE_CLOCK + ym % KONAMI_YM_CLOCK * VOICE_CLOCK / KONAMI_YM_CLOCK; }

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
    int32_t left, right, a, b;
    if (!(M.ym_samples & 1)) {                          /* the 007232 makes one sample for two of the YM2151 */
        k007232_sample(&M.samples, &a, &b);
        M.k007232_out = a + b;
    }
    cps1_opm_generate(M.opm, &left, &right);
    M.ym_samples++;
    int64_t mixed = (int64_t)(left + right) * M.type->ym_gain + (int64_t)M.k007232_out * M.type->k007232_gain +
                    (int64_t)title_sample() * TITLE_GAIN + (int64_t)voice_sample() * VOICE_GAIN;
    mixed >>= 16;
    if (mixed > 32767) mixed = 32767;
    if (mixed < -32768) mixed = -32768;
    if (M.audio_count < AUDIO_CAPACITY) M.audio[M.audio_count++] = (int16_t)mixed;
}

/* The chips follow the Z80's clock alone, never where a catch-up stopped. */
static uint64_t ym_clock(uint64_t sound_clock)
{
    return M.type->sound_clock == KONAMI_YM_CLOCK ? sound_clock : sound_clock / M.type->sound_clock * KONAMI_YM_CLOCK +
           sound_clock % M.type->sound_clock * KONAMI_YM_CLOCK / M.type->sound_clock;
}

static void sound_until(uint64_t sound_clock)
{
    const uint64_t wanted = ym_clock(sound_clock) / 64;
    while (M.ym_samples < wanted) push_sample();
}

/* A read or a write of TMNT's voice chip: everything made up to the start of the Z80's instruction. */
static void voice_until(uint64_t sound_clock)
{
    sound_until(sound_clock);
    if (has_voice()) upd7759_run_until(&M.voice, voice_clock(ym_clock(sound_clock)));
}

uint8_t rr_bz0_read(uint16_t address)
{
    if (address < 0x8000) return address < M.rom.audiocpu_size ? M.rom.audiocpu[address] : 0;
    if (address < 0x8800) return M.sound_ram[address & 0x7ff];
    const uint64_t now = rr_bz0_ops.now();
    switch (address) {
    case 0x9000: return M.sound_reset_port;
    case 0xa000: return M.sound_latch;
    case 0xf000:                                                /* the /BUSY pin */
        if (!has_voice()) return 0;
        voice_until(now);
        return !upd7759_busy(&M.voice);
    case 0xc000: case 0xc001: sound_until(now); return cps1_opm_read(M.opm, address & 1, ym_clock(now));
    default: break;
    }
    if (address >= 0xb000 && address <= 0xb00d) { sound_until(now); return k007232_read(&M.samples, address & 15); }
    return 0;
}

void rr_bz0_write(uint16_t address, uint8_t value)
{
    if (address >= 0x8000 && address < 0x8800) { M.sound_ram[address & 0x7ff] = value; return; }
    const uint64_t now = rr_bz0_ops.now();
    if (address == 0xc000 || address == 0xc001) { sound_until(now); cps1_opm_write(M.opm, address & 1, value, ym_clock(now)); return; }
    if (address >= 0xb000 && address <= 0xb00d) {
        sound_until(now);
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

/* The program ROM is in one piece: no sound bank on the boards of this file. */
int rr_bz0_code_location(uint16_t address, uint32_t *offset)
{
    if (address >= 0x8000 || address >= M.rom.audiocpu_size) return 0;
    *offset = address;
    return 1;
}

int rr_bz0_code_byte(uint16_t address, int m1, uint8_t *byte)
{
    (void)m1;
    if (address < 0x8000 && address < M.rom.audiocpu_size) *byte = M.rom.audiocpu[address];
    else if (address >= 0x8000 && address < 0x8800) *byte = M.sound_ram[address & 0x7ff];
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

static uint8_t *work_ram(uint32_t address)
{
    for (int i = 0; i < 2; i++)
        if (M.type->ram[i] && address >= M.type->ram[i] && address < M.type->ram[i] + WORK_RAM) return M.ram[i] + (address - M.type->ram[i]);
    return NULL;
}

static uint32_t tile_offset(uint32_t address)                  /* A12 is not connected: the chip spans twice its range */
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
        const uint32_t offset = tile_offset(address);
        if (mask & 0xff00) return (uint16_t)(k052109_read(&M.tiles, offset) << 8);          /* a word access reaches the first half alone */
        return k052109_read(&M.tiles, offset + 0x2000);
    }
    if (address >= 0x140000 && address < 0x140008) {
        const uint64_t ticks = video_ticks(board_now());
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
        catch_up_sound();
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
    if (address >= 0x080000 && address < 0x081000) { if (mask & 0x00ff) M.palette[address >> 1 & 0x7ff] = (uint8_t)value; return; }
    if (address >= 0x100000 && address < 0x108000) {
        const uint32_t offset = tile_offset(address);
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
    case 0x0a0008: if (mask & 0x00ff) { catch_up_sound(); M.sound_latch = (uint8_t)value; } break;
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
        if (M.type->ram[i] && address >= M.type->ram[i] && address < M.type->ram[i] + WORK_RAM) {
            const uint32_t offset = address - M.type->ram[i];
            *code = (RrBoardCode){(uint32_t)(REGION_RAM_A + i), offset, WORK_RAM - offset, M.ram[i] + offset};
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
void rr_bd0_note_interpreted(uint32_t pc) { (void)pc; }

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
    const k051960_target target = {M.indexed, width, left, left + width - 1, TOP_LINE, TOP_LINE + KONAMI_HEIGHT - 1, M.type->palette_size};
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
    const uint64_t now = M.lines_run * line_clocks();
    draw_frame();                                               /* the picture first, then the chips: sprites are one frame late */
    k052109_vblank(&M.tiles, 1);
    k051960_vblank(&M.sprites, video_ticks(now));
    if (M.control & 0x20) rr_sched_set_level(&M.sched, 0, 5);
    M.frame++;
}

void konami_run_frame(void)
{
    M.audio_count = 0;
    for (int n = 0; n < LINES; n++) {
        M.lines_run++;
        const uint64_t end = M.lines_run * line_clocks();
        rr_sched_run_until(&M.sched, end + RESET_LEAD);
        rr_bz0_ops.run_until(sound_time(end));
        sound_until(sound_time(end));
        const int line = (int)((M.lines_run + VBLANK_LINE) % LINES);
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
    const int tmnt = M.type->ram[1] == 0;
    if (!k052109_init(&M.tiles, regions->tiles, regions->tiles_size, tmnt ? tmnt_tile : mia_tile, NULL)) return 0;
    if (!k051960_init(&M.sprites, regions->sprites, regions->sprites_size, 1, tmnt ? tmnt_sprite : mia_sprite, NULL)) return 0;
    M.opm = cps1_opm_create(NULL, NULL);                        /* its interrupt is not wired */
    if (!M.opm) return 0;
    const RrBoardCpuOps *cpus[1] = {&rr_bd0_ops};
    rr_sched_init(&M.sched, cpus, 1, NULL);
    konami_reset();
    return 1;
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
    cps1_opm_reset(M.opm);
    rr_bz0_ops.init();
    rr_bz0_ops.reset();
    upd7759_init(&M.voice, M.rom.upd, M.rom.upd_size);
    upd7759_reset_w(&M.voice, 0);                               /* the board's flip-flops are cleared: /RESET low, /START high */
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
    if (M.opm) cps1_opm_destroy(M.opm);
    M.opm = NULL;
}

void konami_set_port(int port, uint16_t value) { if (port >= 0 && port < KONAMI_PORTS) M.port[port] = value; }
uint16_t konami_port_default(int port) { return port >= 0 && port < KONAMI_PORTS ? M.config.port_default[port] : 0; }
const uint32_t *konami_framebuffer(void) { return M.rgb; }
int konami_width(void) { return M.type->width; }
const int16_t *konami_audio(size_t *samples) { *samples = M.audio_count; return M.audio; }
uint32_t konami_main_pc(void) { return rr_bd0_ops.reg(19); }

uint64_t konami_ram_hash(void)
{
    const struct { const void *data; size_t size; } parts[] = {{M.ram, sizeof M.ram}, {M.palette, sizeof M.palette}, {M.sound_ram, sizeof M.sound_ram},
        {M.tiles.ram, sizeof M.tiles.ram}, {M.sprites.ram, sizeof M.sprites.ram}, {M.sprites.buffer, sizeof M.sprites.buffer}};
    uint64_t hash = 0xcbf29ce484222325ull;
    for (size_t p = 0; p < sizeof parts / sizeof *parts; p++)
        for (size_t i = 0; i < parts[p].size; i++) { hash ^= ((const uint8_t *)parts[p].data)[i]; hash *= 0x100000001b3ull; }
    return hash;
}
