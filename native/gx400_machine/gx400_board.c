/* Konami's GX400 family of boards. See gx400_board.h for the source and the licence. */
#include "gx400_board.h"
#include "cps1_opm.h"
#include "gx400_psg.h"
#include "k051649/k051649.h"
#include "ym_opl/ym_opl.h"
#include "k007232.h"
#include "konami_walk.h"
#include "m68000_board_instance.h"
#include "m68000_board_observe.h"
#include "m68000_board_sched.h"
#include "vlm5030.h"
#include "z80_board_cpu.h"
#include <stdlib.h>

RR_BOARD_CPU(0)
RR_BOARD_Z80(0)

/* The phase of the picture and of the E clock against the 68000, and when it samples its lines: set where MAME's are, as on the Konami boards (konami_board.c). The lead is 4 here: every
 * event of these boards falls on a whole clock, and MAME takes an interrupt raised 3 clocks before the end of an instruction one instruction later (Red Fighter). */
enum { RESET_RELEASE = 4, RESET_LEAD = 10, SAMPLE_LEAD = 4 };
/* 384 pixels a line at 18.432 MHz / 3, 264 lines. */
enum { LINES = 264, VBLANK_LINE = GX400_TOP + GX400_HEIGHT };
enum { CHIP_CLOCK = 3579545, AUDIO_CAPACITY = 2048 };           /* the sound's clock; the Z80 runs on it, or on half of it */
enum { REGION_ROM = 1, REGION_WORK, REGION_PROGRAM, REGION_DATA, REGION_SHAPES };
enum { PALETTE_ENTRIES = 2048 };
enum { VLM_STEP = 8, VLM_SPAN = 55 };                           /* a sample is 64 clocks of the chips, one of the VLM5030 440 */

/* The RAMs of every board, in one block: a board's map says where the 68000 sees them. */
enum { WORK = 0, WORK_BYTES = 0x8000, TILES = WORK + WORK_BYTES, SHAPES = TILES + 0x4000, SPRITES = SHAPES + 0x10000, SCROLL = SPRITES + 0x1000,
       PALETTE = SCROLL + 0x2000, EXTRA = PALETTE + 0x1000, PROGRAM = EXTRA + 0x1000, RAM_BYTES = PROGRAM + 0x10000 };
typedef struct { uint32_t base, bytes, place; } ram_window;
typedef struct { uint32_t address; int port; } port_row;

/* The Z80's side: the YM2151 and the 007232, with a VLM5030 or not; two AY-3-8910 and the K005289; the same and the VLM5030, which reads a RAM;
 * the YM3812, the 051649 and the 007232 with its banks. */
typedef enum { SOUND_YM2151, SOUND_NEMESIS, SOUND_GX400, SOUND_YM3812 } sound_kind;

typedef struct {
    const char *name;
    uint32_t main_clock;
    uint32_t rom_bytes, data_base, data_bytes;          /* the program, then a second ROM */
    ram_window ram[9];
    uint32_t palette;                   /* 4,096 bytes on the low half of the bus: xBGR 1-5-5-5, the high byte first; 0: words in RAM, with a resistor network behind */
    uint32_t shared;                    /* where the 68000 sees the Z80's RAM, a byte a word; 0: nowhere */
    uint32_t sound_latch, latches;      /* the latches: the sound's and the interrupts', written whole, or as two 74259 of eight words (latched_bits) */
    port_row ports[8];
    uint16_t code[2], color[2];         /* offsets in TILES of the two tilemaps */
    uint16_t scroll_x[2], scroll_y[2];  /* offsets in SCROLL */
    uint8_t latched_bits;
    uint8_t enables[2];                 /* the interrupt level that bits 0 and 1 of the interrupts' latch allow */
    uint8_t vblank_level, every_other;  /* raised at the vertical blank, or at every second one */
    uint8_t line0_level, line120_level;
    uint32_t wheel_word;                /* the wheel, the brake and the accelerator in one word; 0: not there */
    uint32_t adc, adc_clocks;           /* an ADC0804: its address and the 68000's clocks of a conversion; 0: none */
    int adc_ready_port; uint16_t adc_ready_bit;         /* the input bit that shows its INTR */
    int32_t wave_gain;                  /* 16.16: the 005289 or the 051649 */
    sound_kind sound;
    int ym_gain, ym_swapped, pcm_gain, vlm_gain;        /* 16.16, MAME's routes */
} board_type;

#define OLD_VIDEO {0x050000, 0x2000, SCROLL}, {0x052000, 0x4000, TILES}, {0x056000, 0x1000, SPRITES}, {0x057000, 0x1000, EXTRA}, {0x05a000, 0x1000, PALETTE}
#define OLD_MAPS .code = {0, 0x1000}, .color = {0x2000, 0x3000}, .scroll_x = {0, 0x400}, .scroll_y = {0xf80, 0xf00}, .latched_bits = 1, .sound_latch = 0x05c000, .latches = 0x05e000
#define GX400_PORTS_READ {{0x05c402, GX400_DSW0}, {0x05c404, GX400_DSW1}, {0x05c406, GX400_TEST}, {0x05cc00, GX400_IN0}, {0x05cc02, GX400_IN1}, {0x05cc04, GX400_IN2}}
#define NO_EVENT UINT64_MAX
#define NEW_PORTS_READ {{0x0c0002, GX400_DSW0}, {0x0c2000, GX400_IN0}, {0x0c2002, GX400_IN1}, {0x0c2004, GX400_IN2}, {0x0c2006, GX400_DSW1}}

enum { CLOCK_9M = 9216000, CLOCK_6M = 6144000 };                /* 18.432 MHz divided by 2 and by 3 */
#define CITY_PORTS(base) {{base, GX400_DSW1}, {base + 2, GX400_IN2}, {base + 4, GX400_IN1}, {base + 6, GX400_IN0}, {base + 8, GX400_DSW0}}
#define CITY_SOUND .sound = SOUND_YM3812, .ym_gain = 65536, .pcm_gain = 19661, .wave_gain = 24904
#define CITY_MAPS .code = {0, 0x1000}, .color = {0x2000, 0x3000}, .scroll_x = {0, 0x400}, .scroll_y = {0xf80, 0xf00}, .enables = {1, 2}, .vblank_level = 1

static const board_type board_types[] = {
    {.name = "konamigt", .main_clock = CLOCK_9M, .rom_bytes = 0x40000, .ram = {{0x060000, WORK_BYTES, WORK}, {0x040000, 0x10000, SHAPES}, OLD_VIDEO}, OLD_MAPS,
     .ports = {{0x05c400, GX400_DSW0}, {0x05c402, GX400_DSW1}, {0x05cc00, GX400_IN0}, {0x05cc02, GX400_IN1}, {0x05cc04, GX400_IN2}, {0x05cc06, GX400_TEST}},
     .enables = {2, 1}, .vblank_level = 1, .every_other = 1, .line0_level = 2, .wheel_word = 0x070000, .wave_gain = 39322, .sound = SOUND_NEMESIS},
    {.name = "rf2_gx400", .main_clock = CLOCK_9M, .rom_bytes = 0x10000, .data_base = 0x080000, .data_bytes = 0x40000,
     .ram = {{0x010000, 0x10000, PROGRAM}, {0x030000, 0x10000, SHAPES}, OLD_VIDEO}, OLD_MAPS,
     .shared = 0x020000, .ports = GX400_PORTS_READ, .enables = {2, 1}, .vblank_level = 1, .every_other = 1, .line0_level = 2, .line120_level = 4,
     .wheel_word = 0x070000, .wave_gain = 39322, .sound = SOUND_GX400, .vlm_gain = 45875},
    {.name = "hcrash", .main_clock = CLOCK_6M, .rom_bytes = 0x10000, .data_base = 0x040000, .data_bytes = 0x20000, .palette = 0x090000, .sound_latch = 0x0c0000, .latches = 0x0a0000,
     .ports = {{0x0c0002, GX400_DSW0}, {0x0c0004, GX400_DSW1}, {0x0c0006, GX400_TEST}, {0x0c000a, GX400_IN0}, {0x0c4000, GX400_IN1}},
     .ram = {{0x080000, 0x4000, WORK}, {0x100000, 0x4000, TILES}, {0x120000, 0x10000, SHAPES}, {0x180000, 0x1000, SPRITES}, {0x190000, 0x2000, SCROLL}},
     .code = {0x1000, 0}, .color = {0x3000, 0x2000}, .scroll_x = {0x400, 0}, .scroll_y = {0xf00, 0xf80}, .enables = {2, 1}, .vblank_level = 1, .line0_level = 2,
     .wheel_word = 0x0c2000, .adc = 0x0c4002, .adc_clocks = 701, .adc_ready_port = GX400_IN1, .adc_ready_bit = 0x40,          /* 73 cycles of 640 kHz */
     .ym_gain = 32768, .pcm_gain = 6554, .vlm_gain = 131072},
    {.name = "citybomb", .main_clock = CLOCK_9M, .rom_bytes = 0x20000, .data_base = 0x100000, .data_bytes = 0xc0000, .palette = 0x0e0000, .sound_latch = 0x0f0010, .latches = 0x0f8000,
     .ports = CITY_PORTS(0x0f0000),
     .ram = {{0x080000, WORK_BYTES, WORK}, {0x210000, 0x4000, TILES}, {0x200000, 0x10000, SHAPES}, {0x310000, 0x1000, SPRITES}, {0x300000, 0x2000, SCROLL}},
     CITY_MAPS, .adc = 0x0f0020, .adc_clocks = 917, .adc_ready_port = GX400_IN2, .adc_ready_bit = 0x80, CITY_SOUND},          /* 73 times 10 kohm x 150 pF / 1.1 */
    {.name = "nyanpani", .main_clock = CLOCK_9M, .rom_bytes = 0x20000, .data_base = 0x100000, .data_bytes = 0x40000, .palette = 0x060000, .sound_latch = 0x070010, .latches = 0x078000,
     .ports = CITY_PORTS(0x070000),
     .ram = {{0x040000, WORK_BYTES, WORK}, {0x200000, 0x4000, TILES}, {0x210000, 0x10000, SHAPES}, {0x300000, 0x1000, SPRITES}, {0x310000, 0x2000, SCROLL}},
     CITY_MAPS, CITY_SOUND},
    {.name = "nemesis", .main_clock = CLOCK_9M, .wave_gain = 22938, .rom_bytes = 0x40000, .ram = {{0x060000, WORK_BYTES, WORK}, {0x040000, 0x10000, SHAPES}, OLD_VIDEO}, OLD_MAPS,
     .ports = {{0x05c400, GX400_DSW0}, {0x05c402, GX400_DSW1}, {0x05cc00, GX400_IN0}, {0x05cc02, GX400_IN1}, {0x05cc04, GX400_IN2}, {0x05cc06, GX400_TEST}},
     .enables = {1, 0}, .vblank_level = 1, .sound = SOUND_NEMESIS},
    {.name = "gx400", .main_clock = CLOCK_9M, .wave_gain = 22938, .rom_bytes = 0x10000, .data_base = 0x080000, .data_bytes = 0x40000, .ram = {{0x010000, 0x10000, PROGRAM}, {0x030000, 0x10000, SHAPES}, OLD_VIDEO}, OLD_MAPS,
     .shared = 0x020000, .ports = GX400_PORTS_READ, .enables = {2, 1}, .vblank_level = 1, .every_other = 1, .line0_level = 2, .line120_level = 4,
     .sound = SOUND_GX400, .vlm_gain = 45875},
    {.name = "gradius", .main_clock = CLOCK_9M, .wave_gain = 22938, .rom_bytes = 0x10000, .data_base = 0x080000, .data_bytes = 0x40000,
     .ram = {{0x010000, 0x10000, PROGRAM}, {0x070000, 0x4000, WORK}, {0x030000, 0x10000, SHAPES}, OLD_VIDEO}, OLD_MAPS,
     .shared = 0x020000, .ports = GX400_PORTS_READ, .enables = {2, 1}, .vblank_level = 1, .every_other = 1, .line0_level = 2, .line120_level = 4,
     .sound = SOUND_GX400, .vlm_gain = 45875},
    {.name = "salamand", .main_clock = CLOCK_9M, .rom_bytes = 0x80000, .palette = 0x090000, .sound_latch = 0x0c0000, .latches = 0x0a0000, .ports = NEW_PORTS_READ,
     .ram = {{0x080000, WORK_BYTES, WORK}, {0x100000, 0x4000, TILES}, {0x120000, 0x10000, SHAPES}, {0x180000, 0x1000, SPRITES}, {0x190000, 0x2000, SCROLL}},
     .code = {0x1000, 0}, .color = {0x3000, 0x2000}, .scroll_x = {0x400, 0}, .scroll_y = {0xf00, 0xf80}, .enables = {1, 2}, .vblank_level = 1,
     .ym_gain = 78643, .ym_swapped = 1, .pcm_gain = 5243, .vlm_gain = 163840},
    {.name = "blkpnthr", .main_clock = CLOCK_9M, .rom_bytes = 0x80000, .palette = 0x080000, .sound_latch = 0x0c0000, .latches = 0x0a0000, .ports = NEW_PORTS_READ,
     .ram = {{0x090000, WORK_BYTES, WORK}, {0x100000, 0x4000, TILES}, {0x104000, 0x2000, TILES}, {0x120000, 0x10000, SHAPES}, {0x180000, 0x2000, SCROLL}, {0x190000, 0x1000, SPRITES}},
     .code = {0x2000, 0x3000}, .color = {0, 0x1000}, .scroll_x = {0, 0x400}, .scroll_y = {0xf80, 0xf00}, .enables = {2, 1}, .vblank_level = 2,
     .ym_gain = 65536, .pcm_gain = 6554},
};

static struct {
    gx400_config config;
    gx400_regions rom;
    const board_type *type;
    cps1_opm *opm;
    ym_opl *opl;
    k051649 waves;
    k007232 samples;
    gx400_psg psg;
    vlm5030 speech;
    RrBoardSched sched;
    /* state */
    uint8_t ram[RAM_BYTES], sound_ram[0x4000], voice_ram[0x800];
    uint16_t port[GX400_PORTS];
    uint64_t lines_run;                 /* since the reset; line 0 of the count is the first of VBLANK */
    uint64_t samples_made, frame;
    uint8_t out_latch, int_latch, sound_latch;
    uint8_t irqs;                       /* the interrupts raised and not dropped yet, a bit a level */
    uint8_t opl_phase;                  /* how far the sample is between two of the YM3812, in ninths */
    int32_t opl_out[2];
    uint8_t selected, adc_result, adc_ready;            /* the input of the ADC0804, its last result, its INTR */
    uint64_t adc_due;                   /* the 68000's clock its conversion ends at */
    uint8_t speech_lines;               /* GX400: the address lines of the last write to the VLM5030 */
    uint8_t speech_phase;               /* how far the YM2151's sample is between the two of the VLM5030, in 55ths */
    int32_t k007232_out, speech_out[2];
    /* not state */
    size_t opm_bytes, opl_bytes;
    uint8_t *undo;                      /* one state, for a load that is refused half way and for the hashes */
    uint16_t indexed[GX400_WIDTH * GX400_HEIGHT];
    uint32_t rgb[GX400_WIDTH * GX400_HEIGHT];
    int16_t audio[2 * AUDIO_CAPACITY];
    size_t audio_count;
} M;

/* ------------------------------------------------------------------ description */

static const char *const port_names[GX400_PORTS] = {"IN0", "IN1", "IN2", "IN3", "DSW0", "DSW1", "TEST", "WHEEL", "ACCEL"};

int gx400_port(const char *name)
{
    for (int i = 0; i < GX400_PORTS; i++) if (!strcmp(name, port_names[i])) return i;
    return -1;
}

int gx400_config_parse(gx400_config *config, const char *text, char *error, size_t error_size)
{
    memset(config, 0, sizeof *config);
    if (strncmp(text, "gx400-board 1\n", 14)) { snprintf(error, error_size, "not a GX400 board description"); return 0; }
    for (const char *line = text + 14; *line; ) {
        char key[16], value[32];
        int port = -1, number = 0;
        if (sscanf(line, "%15s %31s %i", key, value, &number) < 2) { snprintf(error, error_size, "bad line: %.40s", line); return 0; }
        if (!strcmp(key, "set")) snprintf(config->set, sizeof config->set, "%s", value);
        else if (!strcmp(key, "board")) snprintf(config->board, sizeof config->board, "%.15s", value);
        else if (!strcmp(key, "rotation")) config->rotation = atoi(value);
        else if (!strcmp(key, "players")) config->players = atoi(value);
        else if (!strcmp(key, "input") && (port = gx400_port(value)) >= 0) config->port_default[port] = (uint16_t)number;
        else { snprintf(error, error_size, "unknown line: %.40s", line); return 0; }
        line = strchr(line, '\n');
        if (!line) break;
        line++;
    }
    return 1;
}

/* ------------------------------------------------------------------ clocks */

/* The chips' clock at a 68000 clock, and the Z80's: the rule of the two processors, in integers. */
static uint64_t chip_time(uint64_t main_clock) { const uint32_t c = M.type->main_clock; return main_clock / c * CHIP_CLOCK + main_clock % c * CHIP_CLOCK / c; }
static int old_sound(void) { return M.type->sound == SOUND_NEMESIS || M.type->sound == SOUND_GX400; }
static unsigned z80_divider(void) { return old_sound() ? 2 : 1; }
/* The 68000's clocks of a line: 384 pixels of 6.144 MHz. */
static uint64_t line_clocks(void) { return M.type->main_clock / 6144u * 384u / 1000u; }
static uint64_t sound_time(uint64_t main_clock) { return chip_time(main_clock) / z80_divider(); }

/* The board's time: the start of the 68000's instruction in progress, seen from a handler. Every 68000 access to what the Z80 shares comes here first. */
static uint64_t main_now(void)
{
    const uint64_t now = rr_sched_now(&M.sched);
    return now > RESET_LEAD ? now - RESET_LEAD : 0;
}
static void catch_up_sound(void) { rr_bz0_ops.run_until(sound_time(main_now())); }

/* ------------------------------------------------------------------ sound */

static void push_sample(void)
{
    int32_t ym[2] = {0, 0};
    int64_t both = 0;
    if (M.type->vlm_gain) {
        M.speech_phase += VLM_STEP;
        if (M.speech_phase >= VLM_SPAN) {
            M.speech_phase -= VLM_SPAN;
            M.speech_out[0] = M.speech_out[1];
            M.speech_out[1] = vlm5030_sample(&M.speech) * 64;   /* ten bits to sixteen */
        }
        both = (int64_t)((M.speech_out[0] * (VLM_SPAN - M.speech_phase) + M.speech_out[1] * M.speech_phase) / VLM_SPAN) * M.type->vlm_gain;
    }
    if (!old_sound()) {
        int32_t a, b;
        if (!(M.samples_made & 1)) { k007232_sample(&M.samples, &a, &b); M.k007232_out = a + b; }        /* one sample for two of these */
        both += (int64_t)M.k007232_out * M.type->pcm_gain;
        if (M.type->sound == SOUND_YM2151) cps1_opm_generate(M.opm, &ym[0], &ym[1]);
        else {                                                  /* a sample of the YM3812 is 72 clocks: straight lines between them */
            M.opl_phase += 8;
            if (M.opl_phase >= 9) { M.opl_phase -= 9; M.opl_out[0] = M.opl_out[1]; M.opl_out[1] = ym_opl_generate(M.opl); }
            ym[0] = ym[1] = (M.opl_out[0] * (9 - M.opl_phase) + M.opl_out[1] * M.opl_phase) / 9;
            both += (int64_t)k051649_run(&M.waves, 64) * M.type->wave_gain / 2;         /* 64 samples of 1/1024: 32768 is 2 of it */
        }
    } else both += (int64_t)gx400_psg_sample(&M.psg) * 65536;
    M.samples_made++;
    for (int side = 0; side < 2; side++) {
        int64_t mixed = ((int64_t)ym[side ^ M.type->ym_swapped] * M.type->ym_gain + both) >> 16;
        if (mixed > 32767) mixed = 32767;
        if (mixed < -32768) mixed = -32768;
        if (M.audio_count < AUDIO_CAPACITY) M.audio[2 * M.audio_count + (size_t)side] = (int16_t)mixed;
    }
    if (M.audio_count < AUDIO_CAPACITY) M.audio_count++;
}

/* Up to a clock of the Z80. The chips follow it alone, never where a catch-up stopped. */
static void sound_until(uint64_t clock) { while (M.samples_made < clock * z80_divider() / 64) push_sample(); }

/* The Z80's maps: the end of its ROM, its RAM. */
static uint32_t z80_rom(void) { return !old_sound() ? 0x8000 : M.type->sound == SOUND_NEMESIS ? 0x4000 : 0x2000; }
static uint8_t *z80_ram(uint16_t address)
{
    if (!old_sound()) return address >= 0x8000 && address < 0x8800 ? M.sound_ram + (address & 0x7ff) : NULL;
    if (M.type->sound == SOUND_NEMESIS) return address >= 0x4000 && address < 0x4800 ? M.sound_ram + (address & 0x7ff) : NULL;
    if (address >= 0x4000 && address < 0x8000) return M.sound_ram + (address & 0x3fff);
    return address >= 0x8000 && address < 0x8800 ? M.voice_ram + (address & 0x7ff) : NULL;
}
static size_t sound_ram_bytes(void) { return M.type->sound == SOUND_GX400 ? sizeof M.sound_ram : 0x800; }

static uint8_t old_sound_read(uint16_t address, uint64_t now)
{
    if (address == 0xe001) return M.sound_latch;
    if (address != 0xe086 && address != 0xe205) return 0;
    sound_until(now);
    /* the first AY's port A: a counter of the Z80's clock, the VLM5030's BSY; the other lines are high */
    return gx400_ay_read(&M.psg, address == 0xe205, (uint8_t)((now / 512 & 15) | 0xd0 | (M.type->vlm_gain && vlm5030_busy(&M.speech) ? 0x20 : 0)));
}

static void old_sound_write(uint16_t address, uint8_t value, uint64_t now)
{
    sound_until(now);
    if (address >= 0xa000 && address < 0xb000) k005289_latch(&M.psg, 0, address);
    else if (address >= 0xc000 && address < 0xd000) k005289_latch(&M.psg, 1, address);
    else if (address == 0xe003) k005289_trigger(&M.psg, 0);
    else if (address == 0xe004) k005289_trigger(&M.psg, 1);
    else if (address == 0xe005) gx400_ay_address(&M.psg, 1, value);
    else if (address == 0xe006) gx400_ay_address(&M.psg, 0, value);
    else if (address == 0xe106) gx400_ay_write(&M.psg, 0, value);
    else if (address == 0xe405) gx400_ay_write(&M.psg, 1, value);
    else if (M.type->sound == SOUND_NEMESIS) { if (address == 0xe007) gx400_psg_set_filter(&M.psg, 0); }
    else if (address >= 0xe000 && (address & 7) == 7) gx400_psg_set_filter(&M.psg, address >> 11 & 1);
    else if ((address & ~0x78) == 0xe000) {                             /* the data of the VLM5030 is taken when line 3 falls; 5 is its ST, 6 its RST */
        if (!(address & 8) && M.speech_lines & 8) vlm5030_data_write(&M.speech, value);
        vlm5030_set_st(&M.speech, address & 0x20);
        vlm5030_set_rst(&M.speech, address & 0x40);
        M.speech_lines = (uint8_t)(address & 0x78);
    }
}

static uint8_t city_sound_read(uint16_t address, uint64_t now)
{
    if (address == 0xd000) return M.sound_latch;
    sound_until(now);
    if (address >= 0x9800 && address < 0x9900) return k051649_read(&M.waves, (uint8_t)address);
    if (address == 0xa000 || address == 0xa001) return ym_opl_read(M.opl, address & 1, now);
    return address >= 0xb000 && address <= 0xb00d ? k007232_read(&M.samples, address & 15) : 0;
}

static void write_007232(uint16_t address, uint8_t value)
{
    if (k007232_write(&M.samples, address & 15, value)) {               /* the external port drives the two volumes */
        k007232_set_volume(&M.samples, 0, (value >> 4) * 0x11, 0);
        k007232_set_volume(&M.samples, 1, 0, (value & 15) * 0x11);
    }
}

static void city_sound_write(uint16_t address, uint8_t value, uint64_t now)
{
    sound_until(now);
    if (address >= 0x9800 && address < 0x9900) k051649_write(&M.waves, (uint8_t)address, value);
    else if (address == 0xa000 || address == 0xa001) ym_opl_write(M.opl, address & 1, value, now);
    else if (address >= 0xb000 && address <= 0xb00d) write_007232(address, value);
    else if (address == 0xc000) k007232_set_bank(&M.samples, value & 3, value >> 2 & 3);
}

uint8_t rr_bz0_read(uint16_t address)
{
    if (address < z80_rom()) return address < M.rom.audiocpu_size ? M.rom.audiocpu[address] : 0;
    const uint8_t *ram = z80_ram(address);
    if (ram) return *ram;
    const uint64_t now = rr_bz0_ops.now();
    if (old_sound()) return old_sound_read(address, now);
    if (M.type->sound == SOUND_YM3812) return city_sound_read(address, now);
    if (address == 0xa000) return M.sound_latch;
    if (address >= 0xb000 && address <= 0xb00d) { sound_until(now); return k007232_read(&M.samples, address & 15); }
    if (address == 0xc000 || address == 0xc001) { sound_until(now); return cps1_opm_read(M.opm, address & 1, now); }
    if (address == 0xe000 && M.rom.vlm_size) { sound_until(now); return (uint8_t)vlm5030_busy(&M.speech); }
    return 0;
}

void rr_bz0_write(uint16_t address, uint8_t value)
{
    uint8_t *ram = z80_ram(address);
    if (ram) {
        if (ram >= M.voice_ram && ram < M.voice_ram + sizeof M.voice_ram) sound_until(rr_bz0_ops.now());      /* the VLM5030 reads it */
        *ram = value;
        return;
    }
    const uint64_t now = rr_bz0_ops.now();
    if (old_sound()) { old_sound_write(address, value, now); return; }
    if (M.type->sound == SOUND_YM3812) { city_sound_write(address, value, now); return; }
    if (address >= 0xb000 && address <= 0xb00d) { sound_until(now); write_007232(address, value); }
    else if (address == 0xc000 || address == 0xc001) { sound_until(now); cps1_opm_write(M.opm, address & 1, value, now); }
    else if (!M.rom.vlm_size) return;
    else if (address == 0xd000) { sound_until(now); vlm5030_data_write(&M.speech, value); }
    else if (address == 0xf000) { sound_until(now); vlm5030_set_rst(&M.speech, value & 1); vlm5030_set_st(&M.speech, value & 2); }
}

uint8_t rr_bz0_port_in(uint16_t port) { (void)port; return 0; }                        /* no I/O space on these boards */
void rr_bz0_port_out(uint16_t port, uint8_t value) { (void)port; (void)value; }
uint8_t rr_bz0_irq_acknowledge(void) { return 0xff; }

int rr_bz0_code_location(uint16_t address, uint32_t *offset) { *offset = address; return address < z80_rom() && address < M.rom.audiocpu_size; }
int rr_bz0_code_byte(uint16_t address, int m1, uint8_t *byte)
{
    uint32_t place;
    const uint8_t *ram = z80_ram(address);
    (void)m1;
    if (ram) *byte = *ram;
    else if (rr_bz0_code_location(address, &place)) *byte = M.rom.audiocpu[place];
    else return 0;
    return 1;
}

/* ------------------------------------------------------------------ the 68000's bus */

static uint8_t *ram_at(uint32_t address)
{
    for (const ram_window *w = M.type->ram; w < M.type->ram + sizeof M.type->ram / sizeof *M.type->ram && w->bytes; w++)
        if (address - w->base < w->bytes) return M.ram + w->place + (address - w->base);
    return NULL;
}
static int in_shared(uint32_t address) { return M.type->shared && address - M.type->shared < 2 * sizeof M.sound_ram; }
static int in_palette(uint32_t address) { return M.type->palette && address - M.type->palette < 4 * PALETTE_ENTRIES; }

/* The ADC0804: a write starts a conversion, whose end takes the selected input and raises INTR; a read drops it. Looked at before anything it depends on changes. */
static void run_adc(uint64_t now)
{
    if (M.adc_due > now) return;
    M.adc_due = NO_EVENT;
    const unsigned input = M.type->sound == SOUND_YM3812 ? (M.selected ? 1 : 0) : (M.selected & 15) == 0 || (M.selected & 15) == 12 ? 0 : (M.selected & 15) == 1 || (M.selected & 15) == 13 ? 1 : 2;
    M.adc_result = input == 0 ? (uint8_t)M.port[GX400_ACCEL] : input == 1 ? (uint8_t)M.port[GX400_WHEEL] : 0xff;
    M.adc_ready = 1;
}
static uint16_t wheel_word(void)
{
    const uint16_t pedals = M.port[GX400_IN3];
    return (uint16_t)((pedals & 0x20 ? 0x0300 : 0) | (pedals & 0x40 ? 0xf000 : 0) | (M.port[GX400_WHEEL] & 0x7f));
}
static uint16_t read_port(int port)
{
    if (!M.type->adc || port != M.type->adc_ready_port) return M.port[port];
    run_adc(main_now());
    return (uint16_t)((M.port[port] & ~M.type->adc_ready_bit) | (M.adc_ready ? 0 : M.type->adc_ready_bit));         /* INTR is active low */
}

static uint16_t bus_read(uint32_t address)
{
    address &= 0xfffffe;
    if (address < M.type->rom_bytes) return (uint16_t)(M.rom.maincpu[address] << 8 | M.rom.maincpu[address + 1]);
    const uint8_t *ram = ram_at(address);
    if (ram) return (uint16_t)(ram[0] << 8 | ram[1]);
    const uint32_t data = address - M.type->data_base;
    if (data < M.type->data_bytes) return (uint16_t)(M.rom.maindata[data] << 8 | M.rom.maindata[data + 1]);
    if (in_palette(address)) return M.ram[PALETTE + ((address - M.type->palette) >> 1)];
    if (in_shared(address)) { catch_up_sound(); return M.sound_ram[(address - M.type->shared) >> 1]; }
    for (const port_row *p = M.type->ports; p < M.type->ports + 8 && p->address; p++) if (p->address == address) return read_port(p->port);
    if (M.type->wheel_word && address == M.type->wheel_word) return wheel_word();
    if (M.type->adc && address == M.type->adc) { run_adc(main_now()); M.adc_ready = 0; return M.adc_result; }
    return 0;
}

/* The 68000 sees the highest of the interrupts raised. */
static void update_irq(void) { rr_sched_set_level(&M.sched, 0, M.irqs & 16 ? 4 : M.irqs & 4 ? 2 : M.irqs & 2 ? 1 : 0); }
static int allowed(unsigned level)
{
    return level == 4 ? M.out_latch >> 7 : (M.int_latch & 1 && M.type->enables[0] == level) || (M.int_latch & 2 && M.type->enables[1] == level);
}
static void raise_irq(unsigned level) { if (level && allowed(level)) { M.irqs |= (uint8_t)(1u << level); update_irq(); } }

/* An interrupt whose enable is written 0 is dropped; the game has no other way. */
static void drop_irqs(void)
{
    for (unsigned level = 1; level <= 4; level <<= 1) if (!allowed(level)) M.irqs &= (uint8_t)~(1u << level);
    update_irq();
}

static void set_out_latch(uint8_t value)
{
    const uint8_t sound = M.type->latched_bits ? 4 : 8;                         /* rising: the Z80's interrupt; the others lock the coins out */
    if (value & sound && !(M.out_latch & sound)) { catch_up_sound(); rr_bz0_ops.pulse_irq(); }
    if (M.type->adc && M.type->sound == SOUND_YM3812) { run_adc(main_now()); M.selected = !(value >> 4 & 1); }
    M.out_latch = value;
    drop_irqs();
}
static void set_int_latch(uint8_t value) { M.int_latch = value; drop_irqs(); }  /* bits 0 and 1: the enables; 2 and 3: the picture flipped */

static uint8_t one_bit(uint8_t latch, uint32_t address, uint8_t value)           /* a 74259: the address says which bit takes D0 */
{
    const unsigned bit = address >> 1 & 7;
    return (uint8_t)((latch & ~(1u << bit)) | (value & 1u) << bit);
}

static void bus_write(uint32_t address, uint16_t value, uint16_t mask)
{
    address &= 0xfffffe;
    uint8_t *ram = ram_at(address);
    const int direct = !M.type->latched_bits;
    if (ram) {
        if (mask & 0xff00) ram[0] = (uint8_t)(value >> 8);
        if (mask & 0x00ff) ram[1] = (uint8_t)value;
    } else if (in_palette(address)) {
        if (mask & 0x00ff) M.ram[PALETTE + ((address - M.type->palette) >> 1)] = (uint8_t)value;
    } else if (in_shared(address)) {
        if (mask & 0x00ff) { catch_up_sound(); M.sound_ram[(address - M.type->shared) >> 1] = (uint8_t)value; }
    } else if (address - M.type->latches < (direct ? 2u : 16u)) {
        const uint8_t high = (uint8_t)(value >> 8), low = (uint8_t)value;
        if (mask & 0xff00) set_out_latch(direct ? high : one_bit(M.out_latch, address, high));
        if (mask & 0x00ff) set_int_latch(direct ? low : one_bit(M.int_latch, address, low));
    } else if (address == M.type->sound_latch && mask & 0x00ff) { catch_up_sound(); M.sound_latch = (uint8_t)value; }
    else if (M.type->adc && address == M.type->adc && mask & 0x00ff) {
        run_adc(main_now());
        M.adc_ready = 0;
        if (M.adc_due == NO_EVENT) M.adc_due = main_now() + M.type->adc_clocks;
    } else if (M.type->adc && M.type->sound == SOUND_YM2151 && address == M.type->adc - 2 && mask & 0x00ff) { run_adc(main_now()); M.selected = (uint8_t)value; }       /* Hyper Crash */
    /* 0c0004, 05c800: the watchdog, which never bites here */
}

uint8_t rr_bd0_bus_read8(uint32_t address) { const uint16_t value = bus_read(address); return address & 1 ? (uint8_t)value : (uint8_t)(value >> 8); }
uint16_t rr_bd0_bus_read16(uint32_t address) { return bus_read(address); }
/* The 68000 puts a byte on both halves of its data bus. */
void rr_bd0_bus_write8(uint32_t address, uint8_t value) { bus_write(address, (uint16_t)(value * 0x101), address & 1 ? 0x00ff : 0xff00); }
void rr_bd0_bus_write16(uint32_t address, uint16_t value) { bus_write(address, value, 0xffff); }

int rr_bd0_code_location(uint32_t address, RrBoardCode *code)
{
    address &= 0xffffff;
    if (address < M.type->rom_bytes) { *code = (RrBoardCode){REGION_ROM, address, M.type->rom_bytes - address, M.rom.maincpu + address}; return 1; }
    const uint32_t data = address - M.type->data_base;
    if (data < M.type->data_bytes) { *code = (RrBoardCode){REGION_DATA, data, M.type->data_bytes - data, M.rom.maindata + data}; return 1; }
    for (const ram_window *w = M.type->ram; w < M.type->ram + 3; w++) {         /* the RAMs code runs from are the first windows */
        const uint32_t offset = address - w->base;
        const uint32_t region = w->place == WORK ? REGION_WORK : w->place == PROGRAM ? REGION_PROGRAM : w->place == SHAPES && M.type->sound == SOUND_GX400 ? REGION_SHAPES : 0;
        if (!region || offset >= w->bytes) continue;                            /* the loader of the GX400 runs in the RAM of the shapes while it fills the program's */
        *code = (RrBoardCode){region, offset, w->bytes - offset, M.ram + w->place + offset};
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

int rr_bd0_int_ack(int level)                                                   /* the game drops the line itself */
{
    (void)level;
    rr_sched_autovector_wait(&M.sched, 0);
    return RR_BOARD_AUTOVECTOR;
}
void rr_bd0_reset_instruction(void) {}                                          /* nothing is wired to the 68000's RESET output */

/* What a conversion's runs interpret, for the next pass. */
enum { OBSERVED_ROWS = 1 << 15 };
static RrObservedRow seen_rows[OBSERVED_ROWS];
static RrObserved seen;
static int observing;
void rr_bd0_note_interpreted(uint32_t pc) { if (observing) rr_board_observe(&seen, pc, rr_bd0_code_location, rr_bd0_live_word); }
void gx400_observe(int on) { observing = on; *rr_bz0_ops.observe = on; }
void gx400_write_observed(FILE *file)
{
    fputs("{\"m68k\":", file); rr_observed_write(&seen, file);
    fputs(",\"z80\":{", file); rr_bz0_ops.report_seen(file); fputs("}}\n", file);
}
void gx400_each_observed(void (*place)(void *, uint32_t, uint32_t, const uint8_t *, unsigned), void (*sound_rom)(uint32_t), void (*sound_ram)(uint16_t, const uint8_t[4]))
{
    rr_observed_each(&seen, REGION_WORK, REGION_SHAPES, place, NULL);              /* The program ROM is translated whole: the RAMs, and the second ROM. */
    rr_bz0_ops.each_seen(sound_rom, sound_ram);
}
void gx400_force_reference(int on) { *rr_bd0_ops.force_reference = on; *rr_bz0_ops.force_reference = on; }
void gx400_get_counters(gx400_counters *out)
{
    *out = (gx400_counters){*rr_bd0_ops.native_instructions, *rr_bd0_ops.interpreted_instructions, *rr_bz0_ops.native_instructions,
                            *rr_bz0_ops.interpreted_instructions, rr_bd0_ops.reg(19), rr_bz0_ops.reg(7)};
}

/* ------------------------------------------------------------------ picture and frame */

static void draw_frame(void)
{
    static uint32_t colors[PALETTE_ENTRIES];
    const board_type *t = M.type;
    gx400_video video = {.shapes = M.ram + SHAPES, .sprites = M.ram + SPRITES, .flip_x = M.int_latch >> 2 & 1, .flip_y = M.int_latch >> 3 & 1};
    for (int n = 0; n < 2; n++) {
        video.code[n] = M.ram + TILES + t->code[n]; video.color[n] = M.ram + TILES + t->color[n];
        video.scroll_x[n] = M.ram + SCROLL + t->scroll_x[n]; video.scroll_y[n] = M.ram + SCROLL + t->scroll_y[n];
    }
    gx400_draw(&video, M.indexed);
    /* The resistor network of the older boards: 1,000 ohms to 5 V, 4,700 to 300 ohms to the open collectors, black and white brought to 0 and 255 (MAME's numbers). */
    static const uint8_t network[32] = {0, 1, 2, 4, 5, 6, 8, 9, 11, 13, 15, 18, 20, 22, 25, 28, 33, 36, 41, 46, 51, 57, 64, 73, 80, 91, 104, 120, 142, 168, 204, 255};
    for (int i = 0; i < PALETTE_ENTRIES; i++) {
        const uint8_t *entry = M.ram + PALETTE + 2 * i;
        const unsigned raw = (unsigned)(entry[0] << 8 | entry[1]), r = raw & 31, g = raw >> 5 & 31, b = raw >> 10 & 31;
        colors[i] = t->palette ? (r << 3 | r >> 2) << 16 | (g << 3 | g >> 2) << 8 | (b << 3 | b >> 2) : (uint32_t)network[r] << 16 | (uint32_t)network[g] << 8 | network[b];
    }
    for (int i = 0; i < GX400_WIDTH * GX400_HEIGHT; i++) M.rgb[i] = colors[M.indexed[i]];
}

static void run_lines(int lines)
{
    M.lines_run += (uint64_t)lines;
    const uint64_t end = M.lines_run * line_clocks();
    rr_sched_run_until(&M.sched, end + RESET_LEAD);
    rr_bz0_ops.run_until(sound_time(end));
    sound_until(sound_time(end));
    run_adc(end);                                                               /* its inputs may change with the frame */
}

void gx400_run_frame(void)                                                      /* from one start of the vertical blank, line 240, to the next */
{
    M.audio_count = 0;
    run_lines(LINES - VBLANK_LINE);
    raise_irq(M.type->line0_level);
    run_lines(120);
    raise_irq(M.type->line120_level);
    run_lines(VBLANK_LINE - 120);
    draw_frame();
    M.frame++;
    if (!M.type->every_other || M.frame & 1) raise_irq(M.type->vblank_level);
    if (M.type->sound == SOUND_GX400) rr_bz0_ops.pulse_nmi();
}

/* ------------------------------------------------------------------ lifetime */

int gx400_init(const gx400_config *config, const gx400_regions *regions)
{
    gx400_shutdown();
    memset(&M, 0, sizeof M);
    M.config = *config;
    M.rom = *regions;
    for (size_t i = 0; i < sizeof board_types / sizeof *board_types; i++) if (!strcmp(board_types[i].name, config->board)) M.type = &board_types[i];
    if (!M.type || !regions->maincpu || regions->maincpu_size < M.type->rom_bytes || !regions->audiocpu || regions->maindata_size < M.type->data_bytes) return 0;
    if (old_sound() ? regions->k005289_size != 0x200
                    : !regions->k007232_size || regions->vlm_size & (regions->vlm_size - 1) || !regions->vlm_size != !M.type->vlm_gain) return 0;
    M.opm = cps1_opm_create(NULL, NULL);                        /* its interrupt is not wired */
    if (!M.opm) return 0;
    M.opm_bytes = cps1_opm_save(M.opm, NULL, 0);
    if (M.type->sound == SOUND_YM3812) {
        M.opl = ym_opl_create();
        if (!M.opl) return 0;
        M.opl_bytes = ym_opl_state_bytes(M.opl);
    }
    rr_observed_init(&seen, seen_rows, OBSERVED_ROWS);
    gx400_reset();
    M.undo = malloc(gx400_state_bytes());
    return M.undo != NULL;
}

void gx400_reset(void)
{
    memset(M.ram, 0, sizeof M.ram); memset(M.sound_ram, 0, sizeof M.sound_ram); memset(M.voice_ram, 0, sizeof M.voice_ram);
    for (int i = 0; i < GX400_PORTS; i++) M.port[i] = M.config.port_default[i];
    M.lines_run = M.samples_made = M.frame = 0;
    M.out_latch = M.int_latch = M.sound_latch = M.speech_phase = M.irqs = M.speech_lines = M.opl_phase = M.selected = M.adc_result = M.adc_ready = 0;
    M.adc_due = NO_EVENT;
    M.opl_out[0] = M.opl_out[1] = 0;
    k051649_reset(&M.waves);
    if (M.opl) ym_opl_reset(M.opl);
    M.k007232_out = M.speech_out[0] = M.speech_out[1] = 0;
    k007232_init(&M.samples, M.rom.k007232, M.rom.k007232_size);
    if (M.type->sound == SOUND_GX400) vlm5030_init(&M.speech, M.voice_ram, sizeof M.voice_ram);
    else vlm5030_init(&M.speech, M.rom.vlm, M.rom.vlm_size > 0x4000 ? 0x4000 : M.rom.vlm_size);        /* the chip sees 16 KiB */
    if (old_sound()) gx400_psg_init(&M.psg, M.rom.k005289, M.type->wave_gain);
    cps1_opm_reset(M.opm);
    rr_bz0_ops.init();
    rr_bz0_ops.reset();
    const RrBoardCpuOps *cpus[1] = {&rr_bd0_ops};
    rr_sched_init(&M.sched, cpus, 1, NULL);
    M.sched.sample_lead = SAMPLE_LEAD;
    rr_sched_run_until(&M.sched, RESET_RELEASE);
    rr_sched_set_reset(&M.sched, 0, 0);
}

void gx400_shutdown(void)
{
    if (M.opm) cps1_opm_destroy(M.opm);
    M.opm = NULL;
    if (M.opl) ym_opl_destroy(M.opl);
    M.opl = NULL;
    free(M.undo);
    M.undo = NULL;
}

void gx400_set_port(int port, uint16_t value) { if (port >= 0 && port < GX400_PORTS) M.port[port] = value; }
const uint32_t *gx400_framebuffer(void) { return M.rgb; }
const int16_t *gx400_audio(size_t *samples) { *samples = M.audio_count; return M.audio; }
uint32_t gx400_main_pc(void) { return rr_bd0_ops.reg(19); }

/* ------------------------------------------------------------------ state */

#define STATE_MAGIC "RRGX4001"
enum { HEAD_BYTES = 8 + 8 + 16, BOARD_BYTES = 3 * 8 + 6 + 12 + 4 + 8 + 8 };

static void walk_board(walk *w)
{
    FIELD(M.lines_run, 8); FIELD(M.samples_made, 8); FIELD(M.frame, 8);
    FIELD(M.out_latch, 1); FIELD(M.int_latch, 1); FIELD(M.sound_latch, 1); FIELD(M.speech_phase, 1); FIELD(M.irqs, 1); FIELD(M.speech_lines, 1);
    FIELD(M.k007232_out, 4); FIELD(M.speech_out[0], 4); FIELD(M.speech_out[1], 4);
    FIELD(M.opl_phase, 1); FIELD(M.selected, 1); FIELD(M.adc_result, 1); FIELD(M.adc_ready, 1); FIELD(M.opl_out[0], 4); FIELD(M.opl_out[1], 4); FIELD(M.adc_due, 8);
    walk_k007232(w, &M.samples);
}
/* The RAMs the board has, each once, then the palette where no window holds it, and the Z80's. */
static void walk_memories(walk *w)
{
    const ram_window *const first = M.type->ram;
    for (const ram_window *a = first; a < first + sizeof M.type->ram / sizeof *first && a->bytes; a++) {
        const ram_window *b = first;
        while (b->place != a->place) b++;
        if (a == b) block(w, M.ram + a->place, a->bytes);
    }
    if (M.type->palette) block(w, M.ram + PALETTE, 2 * PALETTE_ENTRIES);
    block(w, M.sound_ram, sound_ram_bytes());
    if (M.type->sound == SOUND_GX400) block(w, M.voice_ram, sizeof M.voice_ram);
}
static size_t memory_bytes(void)
{
    static uint8_t ignored[RAM_BYTES + sizeof M.sound_ram + sizeof M.voice_ram];
    walk w = {ignored, 0};
    walk_memories(&w);
    return (size_t)(w.at - ignored);
}
static size_t psg_bytes(void) { return old_sound() ? GX400_PSG_STATE_BYTES : M.type->sound == SOUND_YM3812 ? K051649_STATE_BYTES : 0; }

size_t gx400_state_bytes(void)
{
    return HEAD_BYTES + BOARD_BYTES + WALK_K007232_BYTES + VLM5030_STATE_BYTES + psg_bytes() + RR_BOARD_Z80_STATE_BYTES + rr_sched_state_bytes(&M.sched) + memory_bytes() + M.opm_bytes + M.opl_bytes;
}

void gx400_state_save(uint8_t *out)
{
    walk w = {out, 0};
    memset(out, 0, HEAD_BYTES);
    memcpy(out, STATE_MAGIC, 8);
    w.at = out + 8; give(&w, gx400_state_bytes(), 8);
    memcpy(w.at, M.type->name, strlen(M.type->name));           /* shorter than the 16 bytes left */
    w.at = out + HEAD_BYTES;
    walk_board(&w);
    vlm5030_state_get(&M.speech, w.at); w.at += VLM5030_STATE_BYTES;
    if (old_sound()) gx400_psg_state_get(&M.psg, w.at);
    else if (psg_bytes()) k051649_state_get(&M.waves, w.at);
    w.at += psg_bytes();
    rr_bz0_ops.state_get(w.at); w.at += RR_BOARD_Z80_STATE_BYTES;
    rr_sched_state_save(&M.sched, w.at); w.at += rr_sched_state_bytes(&M.sched);
    walk_memories(&w);
    cps1_opm_save(M.opm, w.at, M.opm_bytes);
    if (M.opl) ym_opl_state_get(M.opl, w.at + M.opm_bytes);
}

/* What the code of the board and of its chips relies on; every other value is one the game could have written. */
static int plausible(void)
{
    const uint64_t due = chip_time(M.lines_run * line_clocks()) / 64;
    if (M.lines_run % LINES || M.frame != M.lines_run / LINES || M.samples_made + 1 < due || M.samples_made > due + 2 || M.speech_phase >= VLM_SPAN || M.irqs & ~0x16) return 0;
    for (int n = 0; n < 2; n++) if (M.speech_out[n] > 32767 || M.speech_out[n] < -32768) return 0;
    if (M.opl_phase > 8 || M.adc_ready > 1 || M.opl_out[0] > 65535 || M.opl_out[0] < -65536 || M.opl_out[1] > 65535 || M.opl_out[1] < -65536) return 0;
    return plausible_k007232(&M.samples, 4);
}

static int apply(const uint8_t *in)
{
    walk w = {(uint8_t *)in + HEAD_BYTES, 1};                   /* read only: the walk is loading */
    walk_board(&w);
    if (!plausible() || !vlm5030_state_set(&M.speech, w.at)) return 0;
    w.at += VLM5030_STATE_BYTES;
    if (old_sound() ? !gx400_psg_state_set(&M.psg, w.at) : psg_bytes() && !k051649_state_set(&M.waves, w.at)) return 0;
    w.at += psg_bytes();
    if (!rr_bz0_ops.state_set(w.at)) return 0;
    w.at += RR_BOARD_Z80_STATE_BYTES;
    if (!rr_sched_state_load(&M.sched, w.at, rr_sched_state_bytes(&M.sched))) return 0;
    w.at += rr_sched_state_bytes(&M.sched);
    walk_memories(&w);
    return (!M.opl || ym_opl_state_set(M.opl, w.at + M.opm_bytes, M.opl_bytes)) && cps1_opm_load(M.opm, w.at, M.opm_bytes);
}

int gx400_state_load(const uint8_t *in, size_t size)
{
    uint8_t head[HEAD_BYTES];
    if (size != gx400_state_bytes()) return 0;
    gx400_state_save(M.undo);
    memcpy(head, M.undo, HEAD_BYTES);
    if (memcmp(in, head, HEAD_BYTES)) return 0;                 /* another board, another size, another version */
    if (!apply(in)) { apply(M.undo); return 0; }
    M.audio_count = 0;
    return 1;
}

/* Everything but the memories, and the memories: together the whole state. */
void gx400_hashes(uint64_t *machine, uint64_t *memories)
{
    const size_t size = gx400_state_bytes(), memory = memory_bytes(), first = size - M.opm_bytes - M.opl_bytes - memory;
    uint64_t hash[2] = {0xcbf29ce484222325ull, 0xcbf29ce484222325ull};
    gx400_state_save(M.undo);
    for (size_t i = 0; i < size; i++) {
        uint64_t *h = &hash[i >= first && i < first + memory];
        *h = (*h ^ M.undo[i]) * 0x100000001b3ull;
    }
    *machine = hash[0]; *memories = hash[1];
}
uint64_t gx400_ram_hash(void) { uint64_t machine, memories; gx400_hashes(&machine, &memories); return memories; }
