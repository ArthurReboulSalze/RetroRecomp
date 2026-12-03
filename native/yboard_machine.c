/* license:BSD-3-Clause
 * copyright-holders:Aaron Giles
 * The Y Board, adapted to C from MAME's src/mame/sega/segaybd.cpp (and src/devices/machine/msm6253.cpp, copyright-holders:AJR) at
 * 61a222977fd29f22ce11fbea3f7c290fd7ced091; see yboard_machine.h. */
#include "yboard_machine.h"
#include "m68000_board_sched.h"
#include "m68000_board_observe.h"
#include "z80_board_cpu.h"
#include "cps1_opm.h"
#include "segapcm.h"
#include "sega_math.h"
#include "sega_io_5296.h"
#include "sega_ysprite.h"
#include "sega16_video.h"
#include <string.h>

RR_BOARD_CPU(0)
RR_BOARD_CPU(1)
RR_BOARD_CPU(2)
RR_BOARD_Z80(0)
#define Z (&rr_bz0_ops)

enum { MAIN, SUB_X, SUB_Y, CPUS };
enum { REGION_ROM = 1, REGION_SHARED, REGION_RAM };     /* the code regions of each 68000 (retrorecomp/yboard_board.py) */
#define OBSERVED_ROWS 16384u
#define COLORS 8192u
#define OPM_STATE_LIMIT 8192u
#define RAM 0x10000u                                    /* the shared RAM and each processor's own: 64 KiB, X's two RAMs are 32 KiB together */
#define X_FIRST 0x8000u

static yboard_config config;
static yboard_inputs inputs;
static RrBoardSched sched;
static uint8_t shared_ram[RAM], own_ram[CPUS][RAM], sound_ram[0x800];   /* as the CPUs see them: big-endian. X has the second half only, the battery RAM last */
static uint16_t sprite_ram[0x800], palette_ram[COLORS];
static sega16_video video;                              /* its sprites alone, and the display enable */
static sega_ysprite sprite;
static sega_multiplier multiplier[CPUS];
static sega_divider divider[CPUS];
static sega_io_5296 io;
static segapcm pcm;
static cps1_opm *opm;
static size_t opm_bytes;
static uint8_t adc_shift, port_e, port_h, timer_irq, vblank_irq, latch, latch_pending;
static uint64_t line_count, samples_made;               /* lines since power-on, which starts with line 224 as in MAME; YM2151 samples */
static int32_t pcm_left, pcm_right;
static int drawn;                                       /* the next line to draw; 224 after the vertical blank */
static uint16_t numbers[YBOARD_HEIGHT][YBOARD_WIDTH];
static uint32_t frame[YBOARD_HEIGHT * YBOARD_WIDTH];
static int16_t samples[2 * YBOARD_MAX_SAMPLES];
static unsigned sample_count;
static yboard_counters counters;
static int observing = 1;
static RrObserved seen[CPUS];
static RrObservedRow seen_rows[CPUS][OBSERVED_ROWS];
static const RrBoardCpuOps *const ops[CPUS] = {&rr_bd0_ops, &rr_bd1_ops, &rr_bd2_ops};

/* --- time -------------------------------------------------------------------------------------------------------------------- */
/* Our 68000 starts its first instruction 40 clocks after the reset line is released, MAME's 34: the line is released at clock 4 and everything else of the
 * board starts at clock 10, a whole turn of the E clock (as on the X Board). */
#define START 10u
#define RELEASE 4u
#define LINES_A_SECOND (YBOARD_FRAME_HZ * YBOARD_LINES)
static uint64_t line_clock(uint64_t line) { return START + (line * YBOARD_CLOCK_HZ + LINES_A_SECOND - 1) / LINES_A_SECOND; }      /* the first clock not before the line */
static uint64_t z80_clock(uint64_t clock) { return clock < START ? 0 : (clock - START) * 322159u / 1000000u; }                    /* 32.2159 MHz / 8 against 12.5 MHz */
static int beam(uint64_t clock) { return (int)(((clock < START ? 0 : (clock - START) * LINES_A_SECOND / YBOARD_CLOCK_HZ) + YBOARD_HEIGHT) % YBOARD_LINES); }

/* --- the picture ---------------------------------------------------------------------------------------------------------------- */
static void draw_to(int line)                           /* MAME's update_partial: the lines not drawn yet, this one included */
{
    if (line >= YBOARD_HEIGHT) line = YBOARD_HEIGHT - 1;
    if (line < drawn || drawn >= YBOARD_HEIGHT) return;
    if (!video.enable) memset(numbers[drawn], 0xff, (size_t)(line - drawn + 1) * sizeof numbers[0]);
    else {
        sega_ysprite_draw(&sprite);
        sega16_sprites(&video, drawn, line);
        for (int y = drawn; y <= line; ++y) {
            uint8_t priority[YBOARD_WIDTH];
            uint16_t *out = numbers[y];
            const uint16_t *over = video.sprite_pixels[y];
            sega_ysprite_rotated_line(&sprite, y, YBOARD_WIDTH, out, priority);
            for (unsigned x = 0; x < YBOARD_WIDTH; ++x) {
                const unsigned pixel = over[x];
                if (pixel == 0xffff || (pixel >> 11 & 0x1eu) >= (priority[x] & 0x1fu)) continue;
                if ((pixel & 15) == 14) out[x] = (uint16_t)(out[x] + COLORS);                     /* pen 14: the colour below, changed */
                else out[x] = (uint16_t)(0x800 | (pixel & 0x7ff));
            }
        }
    }
    drawn = line + 1;
}

/* --- sound ----------------------------------------------------------------------------------------------------------------------- */
static void opm_irq(void *context, int asserted) { (void)context; Z->set_irq(asserted); }
static int16_t mix(int32_t fm, int32_t sample)          /* MAME's gains: 0.30 and 0.70 */
{
    const int32_t value = (fm * 3 + sample * 7) / 10;
    return (int16_t)(!(port_h & 0x80) ? 0 : value > 32767 ? 32767 : value < -32768 ? -32768 : value);
}
static void sound_until(uint64_t z)                     /* every YM2151 sample that ends by the Z80 clock z; the SegaPCM makes one for two of them */
{
    while ((samples_made + 1) * 64 <= z) {
        int32_t left, right;
        if (!(samples_made & 1)) segapcm_generate(&pcm, &pcm_left, &pcm_right);
        ++samples_made;
        cps1_opm_generate(opm, &left, &right);
        if (sample_count < YBOARD_MAX_SAMPLES) { samples[2 * sample_count] = mix(left, pcm_left); samples[2 * sample_count++ + 1] = mix(right, pcm_right); }
    }
}
/* The Z80 up to a 68000 clock, stopped at each sample so that a timer of the YM2151 interrupts it at the next instruction. */
static void z80_until(uint64_t clock)
{
    const uint64_t target = z80_clock(clock);
    while (Z->now() < target) {
        const uint64_t next = (samples_made + 1) * 64;
        Z->run_until(next < target ? next : target);
        sound_until(Z->now());
    }
}

uint8_t rr_bz0_read(uint16_t address)
{
    if (address < 0xf000) return config.sound[address];
    if (address >= 0xf800) return sound_ram[address - 0xf800];
    sound_until(Z->now());
    return segapcm_read(&pcm, (uint8_t)address);
}
void rr_bz0_write(uint16_t address, uint8_t value)
{
    if (address >= 0xf800) sound_ram[address - 0xf800] = value;
    else if (address >= 0xf000) { sound_until(Z->now()); segapcm_write(&pcm, (uint8_t)address, value); }
}
uint8_t rr_bz0_port_in(uint16_t port)
{
    sound_until(Z->now());
    if (port & 0x80) return 0xff;
    if (port & 0x40) { latch_pending = 0; return latch; }
    return cps1_opm_read(opm, port & 1, Z->now());
}
void rr_bz0_port_out(uint16_t port, uint8_t value)
{
    sound_until(Z->now());
    if (!(port & 0xc0)) cps1_opm_write(opm, port & 1, value, Z->now());
}
int rr_bz0_code_location(uint16_t address, uint32_t *offset) { *offset = address; return address < 0xf000; }
int rr_bz0_code_byte(uint16_t address, int m1, uint8_t *byte)
{
    (void)m1;
    if (address >= 0xf000 && address < 0xf800) return 0;
    *byte = address < 0xf000 ? config.sound[address] : sound_ram[address - 0xf800];
    return 1;
}
uint8_t rr_bz0_irq_acknowledge(void) { return 0xff; }

/* --- interrupts and inputs ------------------------------------------------------------------------------------------------------------ */
static void update_levels(void)                         /* timer 2, vertical blank 4, both together 6, to the three processors */
{
    for (int cpu = 0; cpu < CPUS; ++cpu) rr_sched_set_level(&sched, cpu, (timer_irq ? 2u : 0u) | (vblank_irq ? 4u : 0u));
}
static uint8_t port_in(void *context, unsigned port)
{
    (void)context;
    switch (port) {
    case 0: return inputs.port_a;
    case 1: return inputs.port_b;
    case 2: return inputs.port_c;
    case 5: return inputs.dsw;
    case 6: return inputs.coinage;
    default: return 0xff;
    }
}
static void port_out(void *context, unsigned port, uint8_t data)
{
    (void)context;
    if (port == 4) {                                    /* 7 display, 5 watchdog, 4 the Z80 runs, 3 and 2 X and Y held, 1 and 0 the fourth analogue input's choice */
        const uint64_t now = rr_sched_now(&sched);
        const uint8_t enable = data >> 7;
        if (enable != video.enable) { draw_to(beam(now)); video.enable = enable; }
        if ((data ^ port_e) & 0x10) {
            z80_until(now);
            if (!(data & 0x10)) Z->reset();
            Z->hold(!(data & 0x10));
        }
        rr_sched_set_reset(&sched, SUB_X, data >> 3 & 1);
        rr_sched_set_reset(&sched, SUB_Y, data >> 2 & 1);
        port_e = data;
    } else if (port == 7) { z80_until(rr_sched_now(&sched)); port_h = data; }
}

/* --- the buses --------------------------------------------------------------------------------------------------------------------- */
static uint16_t word_at(const uint8_t *bytes) { return (uint16_t)(bytes[0] << 8 | bytes[1]); }
static uint16_t masked(uint16_t old, uint16_t data, uint16_t mask) { return (uint16_t)((old & ~mask) | (data & mask)); }
static uint16_t unmapped(void) { ++counters.unmapped_reads; return 0xffff; }
static const uint8_t *program(int cpu) { return cpu == MAIN ? config.program : cpu == SUB_X ? config.program_x : config.program_y; }
static uint32_t program_bytes(int cpu) { return cpu == MAIN ? 0x80000 : 0x40000; }
static uint8_t *ram_at(int cpu, uint32_t address)       /* which RAM a 68000 sees as memory, or NULL */
{
    if (address >> 16 == 0x0c) return shared_ram + (address & 0xffff);
    if (address >> 16 == 0x1f && (cpu != SUB_X || address & X_FIRST)) return own_ram[cpu] + (address & 0xffff);
    return NULL;
}
/* The words only one processor sees: X's sprites; Y's rotation, its other sprites and the palette. */
static uint16_t *words_at(int cpu, uint32_t address)
{
    if (cpu == SUB_X) return address >> 16 == 0x18 ? &sprite.ram[address >> 1 & (SEGA_YSPRITE_WORDS - 1)] : NULL;
    if (cpu != SUB_Y) return NULL;
    if (address >= 0x180000 && address < 0x188000) return &sprite.rotate[address >> 1 & (SEGA_ROTATE_WORDS - 1)];
    if (address >= 0x188000 && address < 0x190000) return &sprite_ram[address >> 1 & 0x7ff];
    if (address >= 0x190000 && address < 0x198000) return &palette_ram[address >> 1 & (COLORS - 1)];
    return NULL;
}
static uint16_t read_word(int cpu, uint32_t address, uint16_t mask)
{
    const uint8_t *ram;
    const uint16_t *word;
    uint16_t value = 0xffff;
    address &= 0x1ffffe;
    if (address < program_bytes(cpu)) return word_at(program(cpu) + address);
    if ((ram = ram_at(cpu, address)) != NULL) return word_at(ram);
    if ((word = words_at(cpu, address)) != NULL) return *word;
    if (address >= 0x080000 && address < 0x082000) { sega_multiplier_read(&multiplier[cpu], address >> 1 & 3, &value); return value; }
    if (address >= 0x084000 && address < 0x086000) { sega_divider_read(&divider[cpu], address >> 1 & 15, &value); return value; }
    if (cpu == SUB_Y && address >= 0x198000 && address < 0x1a0000) { sega_ysprite_exchange(&sprite); return 0xffff; }
    if (cpu == MAIN && mask & 0xff) {
        if (address >= 0x100000 && address < 0x100020) return (uint16_t)(0xff00 | sega_io_5296_read(&io, address >> 1 & 15));
        if (address >= 0x100040 && address < 0x100048) {                 /* the converter's value comes out by its highest bit */
            value = (uint16_t)(0xff7f | (adc_shift & 0x80));
            adc_shift = (uint8_t)(adc_shift << 1);
            return value;
        }
    }
    return unmapped();
}
static void write_word(int cpu, uint32_t address, uint16_t data, uint16_t mask)
{
    uint8_t *ram;
    uint16_t *word;
    address &= 0x1ffffe;
    if ((ram = ram_at(cpu, address)) != NULL) {
        if (mask & 0xff00) ram[0] = (uint8_t)(data >> 8);
        if (mask & 0x00ff) ram[1] = (uint8_t)data;
        return;
    }
    if ((word = words_at(cpu, address)) != NULL) { *word = masked(*word, data, mask); return; }
    if (address >= 0x080000 && address < 0x082000) { sega_multiplier_write(&multiplier[cpu], address >> 1 & 3, data, mask); return; }
    if (address >= 0x084000 && address < 0x086000) { sega_divider_write(&divider[cpu], address >> 1 & 15, data, mask); return; }
    if (cpu != MAIN || !(mask & 0xff)) return;
    if (address >= 0x082000 && address < 0x084000) {
        z80_until(rr_sched_now(&sched));
        latch = (uint8_t)data;
        if (!latch_pending) Z->pulse_nmi();             /* the line rises: it falls when the Z80 reads the byte */
        latch_pending = 1;
    } else if (address >= 0x100000 && address < 0x100020) sega_io_5296_write(&io, address >> 1 & 15, (uint8_t)data);
    else if (address >= 0x100040 && address < 0x100048) {
        const unsigned channel = address >> 1 & 3;
        adc_shift = inputs.analogue[channel < 3 ? channel : 3 + (port_e & 3)];
    }
}
#define BUS(n) \
    uint16_t rr_bd##n##_bus_read16(uint32_t address) { return read_word(n, address, 0xffff); } \
    uint8_t rr_bd##n##_bus_read8(uint32_t address) { return (uint8_t)(address & 1 ? read_word(n, address, 0x00ff) : read_word(n, address, 0xff00) >> 8); } \
    void rr_bd##n##_bus_write16(uint32_t address, uint16_t value) { write_word(n, address, value, 0xffff); } \
    /* The 68000 drives a byte on both halves of its bus. */ \
    void rr_bd##n##_bus_write8(uint32_t address, uint8_t value) { write_word(n, address, (uint16_t)(value << 8 | value), address & 1 ? 0x00ff : 0xff00); } \
    int rr_bd##n##_code_location(uint32_t address, RrBoardCode *code) { return code_at(n, address & 0x1ffffe, code); } \
    int rr_bd##n##_live_word(uint32_t address, uint16_t *word) { return live_at(n, address & 0x1ffffe, word); } \
    int rr_bd##n##_int_ack(int level) { (void)level; rr_sched_autovector_wait(&sched, n); return RR_BOARD_AUTOVECTOR; } \
    void rr_bd##n##_reset_instruction(void) {}          /* nothing is wired to the pin in MAME's model */ \
    void rr_bd##n##_note_interpreted(uint32_t pc) { if (observing) rr_board_observe(&seen[n], pc, rr_bd##n##_code_location, rr_bd##n##_live_word); }

static int code_at(int cpu, uint32_t address, RrBoardCode *code)
{
    const uint32_t size = program_bytes(cpu);
    const uint8_t *ram = ram_at(cpu, address);
    if (address < size) { *code = (RrBoardCode){REGION_ROM, address, size - address, program(cpu) + address}; return 1; }
    if (!ram) return 0;
    const uint32_t offset = address & 0xffff;
    *code = (RrBoardCode){address >> 16 == 0x0c ? REGION_SHARED : REGION_RAM, offset, RAM - offset, ram};
    return 1;
}
static int live_at(int cpu, uint32_t address, uint16_t *word)
{
    const uint8_t *bytes = address < program_bytes(cpu) ? program(cpu) + address : ram_at(cpu, address);
    if (!bytes) return 0;
    *word = word_at(bytes);
    return 1;
}
BUS(0)
BUS(1)
BUS(2)

/* --- the machine --------------------------------------------------------------------------------------------------------------- */
int yboard_init(const yboard_config *given)
{
    config = *given;
    if (!config.program || !config.program_x || !config.program_y || !config.sound || !config.sprites || !config.ysprites || !config.pcm || !config.sprite_bytes ||
        !config.ysprite_bytes || !config.pcm_bytes || (config.pcm_bytes & (config.pcm_bytes - 1))) return 0;
    if (!opm && !(opm = cps1_opm_create(opm_irq, NULL))) return 0;
    opm_bytes = cps1_opm_save(opm, NULL, 0);
    if (opm_bytes > OPM_STATE_LIMIT) return 0;
    memset(own_ram, 0, sizeof own_ram);
    yboard_power_on();
    return 1;
}
void yboard_put_backup(const uint8_t *bytes) { memcpy(own_ram[SUB_X] + RAM - YBOARD_BACKUP_BYTES, bytes, YBOARD_BACKUP_BYTES); }
const uint8_t *yboard_backup(void) { return own_ram[SUB_X] + RAM - YBOARD_BACKUP_BYTES; }

void yboard_power_on(void)
{
    memset(shared_ram, 0, sizeof shared_ram); memset(own_ram[MAIN], 0, RAM); memset(own_ram[SUB_Y], 0, RAM);
    memset(own_ram[SUB_X], 0, RAM - YBOARD_BACKUP_BYTES);
    memset(sound_ram, 0, sizeof sound_ram); memset(sprite_ram, 0, sizeof sprite_ram); memset(palette_ram, 0, sizeof palette_ram);
    memset(&counters, 0, sizeof counters); memset(&inputs, 0xff, sizeof inputs);
    adc_shift = port_e = port_h = timer_irq = vblank_irq = latch = latch_pending = 0;
    pcm_left = pcm_right = 0;
    video.sprites = config.sprites; video.sprite_bytes = config.sprite_bytes; video.sprite_ram = sprite_ram; video.sprite_words = 0x800;
    sega16_video_init(&video);
    video.enable = 0;
    for (unsigned n = 0; n < 16; ++n) video.sprite_bank[n] = (uint8_t)n;
    sprite.rom = config.ysprites; sprite.rom_bytes = config.ysprite_bytes;
    sega_ysprite_init(&sprite);
    for (unsigned n = 0; n < CPUS; ++n) {
        sega_multiplier_init(&multiplier[n]); sega_divider_init(&divider[n]);
        rr_observed_init(&seen[n], seen_rows[n], OBSERVED_ROWS);
    }
    rr_sched_init(&sched, ops, CPUS, NULL);
    segapcm_init(&pcm, config.pcm, config.pcm_bytes, SEGAPCM_BANK_12M, SEGAPCM_MASK_F8);
    Z->init();
    Z->reset();
    Z->hold(1);                                         /* every port of the I/O chip is 0 after a reset: the Z80 is held, the 68000 are not, the sound is off */
    cps1_opm_reset(opm);
    const sega_io_5296_board board = {NULL, port_in, port_out, NULL};
    sega_io_5296_init(&io, &board);
    line_count = samples_made = 0;
    drawn = YBOARD_HEIGHT;
    sched.sample_lead = 4;                              /* as on the X Board */
    rr_sched_run_until(&sched, RELEASE);
    for (int cpu = 0; cpu < CPUS; ++cpu) rr_sched_set_reset(&sched, cpu, 0);
}

void yboard_run_frame(const yboard_inputs *given)
{
    inputs = *given;
    sample_count = 0;
    for (;;) {
        const unsigned line = (unsigned)((++line_count + YBOARD_HEIGHT) % YBOARD_LINES);
        const uint64_t clock = line_clock(line_count);
        rr_sched_run_until(&sched, clock);
        z80_until(clock);
        if (line == 0) drawn = 0;
        else if (line == 170 || line == 171) { timer_irq = line == 170; update_levels(); }
        else if (line == 223) { vblank_irq = 1; update_levels(); }
        else if (line == 224) {
            draw_to(YBOARD_HEIGHT - 1);
            vblank_irq = 0;
            update_levels();
            break;
        }
    }
    yboard_color(numbers[0], frame);
    ++counters.frames;
}
void yboard_color(const uint16_t *from, uint32_t *pixels)
{
    static uint32_t colors[2 * COLORS];
    sega16_palette(palette_ram, COLORS, colors);
    for (unsigned n = 0; n < YBOARD_HEIGHT * YBOARD_WIDTH; ++n) pixels[n] = from[n] < 2 * COLORS ? colors[from[n]] : 0;      /* ffff: the display is off */
}
const uint16_t *yboard_numbers(void) { return numbers[0]; }
const uint32_t *yboard_frame(void) { return frame; }
const int16_t *yboard_samples(unsigned *count) { *count = sample_count; return samples; }
const uint8_t *yboard_ram(unsigned which, uint32_t *bytes)
{
    const int x = which == 2;
    *bytes = x ? RAM - X_FIRST : RAM;
    return which == 0 ? shared_ram : own_ram[which - 1] + (x ? X_FIRST : 0);
}
void yboard_observe(int on) { observing = on; *Z->observe = on; }
void yboard_force_reference(int on) { for (int cpu = 0; cpu < CPUS; ++cpu) *ops[cpu]->force_reference = on; *Z->force_reference = on; }
void yboard_write_observed(FILE *file)
{
    static const char *const names[CPUS] = {"main", "sub", "sub2"};
    for (int cpu = 0; cpu < CPUS; ++cpu) { fprintf(file, "%s\"%s\":", cpu ? "," : "{", names[cpu]); rr_observed_write(&seen[cpu], file); }
    fputs(",\"z80\":{", file); Z->report_seen(file); fputs("}}\n", file);
}
void yboard_each_observed(void (*place)(void *cpu, uint32_t region, uint32_t offset, const uint8_t *bytes, unsigned length),
                          void (*sound_rom)(uint32_t offset), void (*sound_ram)(uint16_t address, const uint8_t bytes[4]))
{
    for (int cpu = 0; cpu < CPUS; ++cpu) rr_observed_each(&seen[cpu], REGION_SHARED, REGION_RAM, place, &cpu);
    Z->each_seen(sound_rom, sound_ram);
}
void yboard_get_counters(yboard_counters *out)
{
    *out = counters;
    for (int cpu = 0; cpu < CPUS; ++cpu) {
        out->native[cpu] = *ops[cpu]->native_instructions;
        out->interpreted[cpu] = *ops[cpu]->interpreted_instructions;
        out->pc[cpu] = ops[cpu]->reg(19);
    }
    out->native_z80 = *Z->native_instructions; out->interpreted_z80 = *Z->interpreted_instructions; out->pc_z80 = Z->reg(7);
}

/* --- state --------------------------------------------------------------------------------------------------------------------------- */
#define STATE_MAGIC "RRYB0001"
#define STATE_HEAD 64u
#define MATH_BYTES (CPUS * (SEGA_MULTIPLIER_STATE_BYTES + SEGA_DIVIDER_STATE_BYTES))
#define CHIP_BYTES (MATH_BYTES + SEGA_IO_5296_STATE_BYTES + SEGA16_VIDEO_STATE_BYTES + SEGAPCM_STATE_BYTES + RR_BOARD_Z80_STATE_BYTES)
#define RAM_BYTES (sizeof shared_ram + sizeof own_ram + sizeof sound_ram + sizeof sprite_ram + sizeof palette_ram + sizeof sprite.ram + sizeof sprite.rotate + sizeof sprite.shown)
size_t yboard_state_bytes(void) { return STATE_HEAD + RAM_BYTES + CHIP_BYTES + rr_sched_state_bytes(&sched) + opm_bytes; }
yboard_state_parts yboard_state_layout(void) { return (yboard_state_parts){STATE_HEAD, RAM_BYTES}; }
static uint8_t *put(uint8_t *at, uint64_t value, unsigned bytes) { for (unsigned n = 0; n < bytes; ++n) *at++ = (uint8_t)(value >> (8 * n)); return at; }
static uint64_t take(const uint8_t **at, unsigned bytes) { uint64_t value = 0; for (unsigned n = 0; n < bytes; ++n) value |= (uint64_t)*(*at)++ << (8 * n); return value; }
/* The memories in their order in the block: bytes, then words. */
static struct { uint8_t *bytes; size_t count; } const byte_memories[] = {{shared_ram, sizeof shared_ram}, {own_ram[0], sizeof own_ram}, {sound_ram, sizeof sound_ram}};
static struct { uint16_t *words; size_t count; } const word_memories[] = {{sprite_ram, 0x800}, {palette_ram, COLORS}, {sprite.ram, SEGA_YSPRITE_WORDS},
    {sprite.rotate, SEGA_ROTATE_WORDS}, {sprite.shown, SEGA_ROTATE_WORDS}};
#define COUNT(list) (sizeof list / sizeof *list)

void yboard_state_save(uint8_t *block)
{
    memset(block, 0, STATE_HEAD);
    memcpy(block, STATE_MAGIC, 8);
    uint8_t *p = put(block + 8, yboard_state_bytes(), 8);
    p = put(p, line_count, 8); p = put(p, samples_made, 8);
    p = put(p, (uint32_t)pcm_left, 4); p = put(p, (uint32_t)pcm_right, 4);
    const uint8_t small[] = {(uint8_t)drawn, adc_shift, port_e, port_h, timer_irq, vblank_irq, latch, latch_pending};
    memcpy(p, small, sizeof small);
    p = block + STATE_HEAD;
    for (size_t n = 0; n < COUNT(byte_memories); ++n) { memcpy(p, byte_memories[n].bytes, byte_memories[n].count); p += byte_memories[n].count; }
    for (size_t n = 0; n < COUNT(word_memories); ++n) for (size_t w = 0; w < word_memories[n].count; ++w) p = put(p, word_memories[n].words[w], 2);
    for (unsigned n = 0; n < CPUS; ++n) {
        sega_multiplier_state_get(&multiplier[n], p); p += SEGA_MULTIPLIER_STATE_BYTES;
        sega_divider_state_get(&divider[n], p); p += SEGA_DIVIDER_STATE_BYTES;
    }
    sega_io_5296_state_get(&io, p); p += SEGA_IO_5296_STATE_BYTES;
    sega16_video_state_get(&video, p); p += SEGA16_VIDEO_STATE_BYTES;
    segapcm_state_get(&pcm, p); p += SEGAPCM_STATE_BYTES;
    Z->state_get(p); p += RR_BOARD_Z80_STATE_BYTES;
    rr_sched_state_save(&sched, p); p += rr_sched_state_bytes(&sched);
    cps1_opm_save(opm, p, opm_bytes);
}

/* What can refuse is checked before anything of the board is written; a refusal after a CPU is put back. */
int yboard_state_load(const uint8_t *block, size_t size)
{
    const uint8_t *p = block + 8;
    if (size != yboard_state_bytes() || memcmp(block, STATE_MAGIC, 8) || take(&p, 8) != size) return 0;
    const uint64_t lines = take(&p, 8), made = take(&p, 8);
    const int32_t left = (int32_t)(uint32_t)take(&p, 4), right = (int32_t)(uint32_t)take(&p, 4);
    const uint8_t *small = p;
    if (small[0] > YBOARD_HEIGHT || small[4] > 1 || small[5] > 1 || small[7] > 1) return 0;
    const uint8_t *chips = block + STATE_HEAD + RAM_BYTES, *io_block = chips + MATH_BYTES, *video_block = io_block + SEGA_IO_5296_STATE_BYTES;
    const uint8_t *pcm_block = video_block + SEGA16_VIDEO_STATE_BYTES, *z80_block = pcm_block + SEGAPCM_STATE_BYTES, *sched_block = z80_block + RR_BOARD_Z80_STATE_BYTES;
    uint8_t old_z80[RR_BOARD_Z80_STATE_BYTES], old_video[SEGA16_VIDEO_STATE_BYTES], old_pcm[SEGAPCM_STATE_BYTES];
    Z->state_get(old_z80); sega16_video_state_get(&video, old_video); segapcm_state_get(&pcm, old_pcm);
    if (!Z->state_set(z80_block)) return 0;
    if (!sega16_video_state_set(&video, video_block) || !segapcm_state_set(&pcm, pcm_block) || !rr_sched_state_load(&sched, sched_block, rr_sched_state_bytes(&sched))) {
        Z->state_set(old_z80); sega16_video_state_set(&video, old_video); segapcm_state_set(&pcm, old_pcm);
        return 0;
    }
    cps1_opm_load(opm, sched_block + rr_sched_state_bytes(&sched), opm_bytes);
    sega_io_5296_state_set(&io, io_block);
    line_count = lines; samples_made = made; pcm_left = left; pcm_right = right;
    drawn = small[0]; adc_shift = small[1]; port_e = small[2]; port_h = small[3]; timer_irq = small[4]; vblank_irq = small[5]; latch = small[6]; latch_pending = small[7];
    p = block + STATE_HEAD;
    for (size_t n = 0; n < COUNT(byte_memories); ++n) { memcpy(byte_memories[n].bytes, p, byte_memories[n].count); p += byte_memories[n].count; }
    for (size_t n = 0; n < COUNT(word_memories); ++n) for (size_t w = 0; w < word_memories[n].count; ++w) word_memories[n].words[w] = (uint16_t)take(&p, 2);
    for (unsigned n = 0; n < CPUS; ++n) {
        sega_multiplier_state_set(&multiplier[n], p); p += SEGA_MULTIPLIER_STATE_BYTES;
        sega_divider_state_set(&divider[n], p); p += SEGA_DIVIDER_STATE_BYTES;
    }
    return 1;
}
