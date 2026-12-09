/* license:BSD-3-Clause
 * copyright-holders:Aaron Giles
 * The X Board, adapted to C from MAME's src/mame/sega/segaxbd.cpp (and src/devices/machine/cxd1095.cpp and adc0804.cpp, copyright-holders:AJR) at
 * 61a222977fd29f22ce11fbea3f7c290fd7ced091; see xboard_machine.h. */
#include "xboard_machine.h"
#include "m68000_board_sched.h"
#include "m68000_board_observe.h"
#include "z80_board_cpu.h"
#include "cps1_opm.h"
#include "segapcm.h"
#include "sega_math.h"
#include "sega_road.h"
#include "sega_xsprite.h"
#include "sega16_video.h"
#include "sega_encrypted_68000.h"
#include <string.h>

RR_BOARD_CPU_ENCRYPTED(0)
RR_BOARD_CPU(1)
RR_BOARD_Z80(0)
#define Z (&rr_bz0_ops)
#ifdef XBOARD_SOUND2
RR_BOARD_Z80(1)
#define Z2 (&rr_bz1_ops)
#define FOR_Z2(text) text
#else
#define FOR_Z2(text)
#endif

enum { REGION_ROM = 1, REGION_RAM_A, REGION_RAM_B, REGION_IMAGE };    /* the code regions of each 68000 (retrorecomp/xboard_board.py) */
#define OBSERVED_ROWS 16384u
#define COLORS 8192u
#define TILE_BASE 0x1c00u                               /* the first palette number of the tilemaps */
#define OPM_STATE_LIMIT 8192u
#define RAM 0x4000u

static xboard_config config;
static xboard_inputs inputs;
static RrBoardSched sched;
static uint8_t backup[2][RAM], sub_ram[2][RAM], sound_ram[0x800];       /* as the CPUs see them: big-endian */
static uint16_t tile_ram[0x8000], text_ram[0x800], palette_ram[COLORS];
static sega16_video video;
static sega_road road;
static sega_xsprite sprite;
static sega_multiplier multiplier[2];                   /* 0 the main one's, 1 the sub's */
static sega_divider divider[2];
static sega_compare_timer timer[2];
static segapcm pcm;
static sega_encrypted_68000 encrypted;                  /* what the main 68000 executes of its ROM */
static cps1_opm *opm;
static size_t opm_bytes;
static struct { uint8_t latch[5], input[5]; } io[2];    /* the two CXD1095; a bit set in `input` is an input */
static struct { uint64_t done; uint8_t busy, value, ready; } adc;
static uint8_t port_c, port_d, timer_irq, vblank_irq, sound_held;
static uint64_t line_count, samples_made;               /* lines since power-on, which starts with line 224 as in MAME; YM2151 samples */
static int32_t pcm_left, pcm_right;
#ifdef XBOARD_SOUND2
static uint8_t sound2_ram[0x800];
static segapcm pcm2;
static uint64_t pcm2_made;                              /* its samples, one for two of the YM2151 */
static int32_t pcm2_left, pcm2_right;
#endif
static int drawn;                                       /* the next line to draw; 224 after the vertical blank */
static uint16_t numbers[XBOARD_HEIGHT][XBOARD_WIDTH], sprite_pixels[XBOARD_HEIGHT][XBOARD_WIDTH];
static uint32_t frame[XBOARD_HEIGHT * XBOARD_WIDTH];
static int16_t samples[2 * XBOARD_MAX_SAMPLES];
static unsigned sample_count;
static xboard_counters counters;
static int observing = 1;
static RrObserved seen[2];
static RrObservedRow seen_rows[2][OBSERVED_ROWS];

/* --- time -------------------------------------------------------------------------------------------------------------------- */
/* MAME's 68000 starts its first instruction 34 clocks after power-on, the scheduler's 40 clocks after the reset line is released. The lines are released at
 * clock 4 and everything else of the board starts at clock 10: a whole turn of the E clock, which the autovectors wait for, so its phase is MAME's. */
#define START 10u
#define RELEASE 4u
static uint64_t line_clock(uint64_t line) { return START + line * XBOARD_LINE_CLOCKS; }
static uint64_t z80_clock(uint64_t clock) { return clock < START ? 0 : (clock - START) * 8 / 25; }
static int beam(uint64_t clock) { return (int)(((clock < START ? 0 : clock - START) / XBOARD_LINE_CLOCKS + XBOARD_HEIGHT) % XBOARD_LINES); }

/* --- the picture ---------------------------------------------------------------------------------------------------------------- */
static void draw_line(int y)
{
    uint16_t *out = numbers[y], tiles[XBOARD_WIDTH];
    uint8_t marks[XBOARD_WIDTH] = {0};
    memset(out, 0, sizeof numbers[y]);
    sega_road_background(&road, (unsigned)y, out);
    if (config.road_behind) sega_road_foreground(&road, (unsigned)y, out);
    memset(tiles, 0xff, sizeof tiles);
    sega16_layer_line(&video, 1, y, tiles, marks, 1, 2, 0);
    sega16_layer_line(&video, 0, y, tiles, marks, 2, 4, 0);
    for (unsigned x = 0; x < XBOARD_WIDTH; ++x) if (tiles[x] != 0xffff) out[x] = (uint16_t)(TILE_BASE + tiles[x]);
    if (!config.road_behind) sega_road_foreground(&road, (unsigned)y, out);
    memset(tiles, 0xff, sizeof tiles);
    sega16_text_line(&video, y, tiles, marks);
    for (unsigned x = 0; x < XBOARD_WIDTH; ++x) if (tiles[x] != 0xffff) out[x] = (uint16_t)(TILE_BASE + tiles[x]);
    for (unsigned x = 0; x < XBOARD_WIDTH; ++x) {
        const uint16_t pixel = sprite_pixels[y][x];
        if (pixel == SEGA_XSPRITE_NONE || 1u << (pixel >> 12 & 3) <= marks[x]) continue;
        if ((pixel & 0x400f) == 0x400a) out[x] = (uint16_t)(out[x] + COLORS);            /* pen 10 of a shadow sprite: the colour below, changed */
        else out[x] = pixel & 0xfff;
    }
}
static void draw_to(int line)                           /* MAME's update_partial: the lines not drawn yet, this one included */
{
    if (line >= XBOARD_HEIGHT) line = XBOARD_HEIGHT - 1;
    if (line < drawn || drawn >= XBOARD_HEIGHT) return;
    if (!video.enable) memset(numbers[drawn], 0xff, (size_t)(line - drawn + 1) * sizeof numbers[0]);
    else {
        memset(sprite_pixels[drawn], 0xff, (size_t)(line - drawn + 1) * sizeof sprite_pixels[0]);
        sega_xsprite_draw(&sprite, drawn, line, sprite_pixels[0]);
        for (int y = drawn; y <= line; ++y) draw_line(y);
    }
    drawn = line + 1;
}
static void draw_now(void) { draw_to(beam(rr_sched_now(&sched))); }

/* --- sound ----------------------------------------------------------------------------------------------------------------------- */
static void opm_irq(void *context, int asserted) { (void)context; Z->set_irq(asserted); }
static int16_t mix(int32_t fm, int32_t sample)          /* MAME's gains: 0.15 and 0.35; `sample` is the sum of the PCM chips */
{
    const int32_t value = (fm * 15 + sample * 35) / 100;
    return (int16_t)(!(port_d & 0x80) ? 0 : value > 32767 ? 32767 : value < -32768 ? -32768 : value);
}
static void sound_until(uint64_t z)                     /* every YM2151 sample that ends by the Z80 clock z; the SegaPCM makes one for two of them */
{
    while ((samples_made + 1) * 64 <= z) {
        int32_t left, right;
        if (!(samples_made & 1)) segapcm_generate(&pcm, &pcm_left, &pcm_right);
        ++samples_made;
        cps1_opm_generate(opm, &left, &right);
        int32_t sample_left = pcm_left, sample_right = pcm_right;
        FOR_Z2(sample_left += pcm2_left; sample_right += pcm2_right;)
        if (sample_count < XBOARD_MAX_SAMPLES) { samples[2 * sample_count] = mix(left, sample_left); samples[2 * sample_count++ + 1] = mix(right, sample_right); }
    }
}
#ifdef XBOARD_SOUND2
static void pcm2_until(uint64_t z) { while ((2 * pcm2_made + 1) * 64 <= z) { segapcm_generate(&pcm2, &pcm2_left, &pcm2_right); ++pcm2_made; } }
uint8_t rr_bz1_read(uint16_t address)
{
    if (address < 0xf000) return config.sound2[address];
    if (address >= 0xf800) return sound2_ram[address - 0xf800];
    pcm2_until(Z2->now());
    return segapcm_read(&pcm2, (uint8_t)address);
}
void rr_bz1_write(uint16_t address, uint8_t value)
{
    if (address >= 0xf800) sound2_ram[address - 0xf800] = value;
    else if (address >= 0xf000) { pcm2_until(Z2->now()); segapcm_write(&pcm2, (uint8_t)address, value); }
}
uint8_t rr_bz1_port_in(uint16_t port) { return (port & 0xc0) == 0x40 ? sega_compare_timer_sound_read(&timer[0]) : 0xff; }
void rr_bz1_port_out(uint16_t port, uint8_t value) { (void)port; (void)value; }
int rr_bz1_code_location(uint16_t address, uint32_t *offset) { *offset = address; return address < 0xf000; }
int rr_bz1_code_byte(uint16_t address, int m1, uint8_t *byte)
{
    (void)m1;
    if (address >= 0xf000 && address < 0xf800) return 0;
    *byte = address < 0xf000 ? config.sound2[address] : sound2_ram[address - 0xf800];
    return 1;
}
uint8_t rr_bz1_irq_acknowledge(void) { return 0xff; }
#endif
/* The Z80 up to a 68000 clock, stopped at each sample so that a timer of the YM2151 interrupts it at the next instruction. The second one goes first in each
 * piece: the sample of its chip is then ready for the sum. */
static void z80_until(uint64_t clock)
{
    const uint64_t target = z80_clock(clock);
    while (Z->now() < target) {
        const uint64_t next = (samples_made + 1) * 64;
        FOR_Z2(Z2->run_until(next < target ? next : target); pcm2_until(Z2->now());)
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
    return port & 0x40 ? sega_compare_timer_sound_read(&timer[0]) : port & 1 ? cps1_opm_read(opm, 1, Z->now()) : cps1_opm_read(opm, 0, Z->now());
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

/* --- interrupts, timers, inputs ----------------------------------------------------------------------------------------------------- */
static void update_levels(void)                         /* timer 2, vertical blank 4, both together 6; the sub has the vertical blank only */
{
    unsigned level = (timer_irq ? 2u : 0u) | (vblank_irq ? 4u : 0u);
    if (config.level_6_is_4 && level > 4) level = 4;
    rr_sched_set_level(&sched, 0, level);
    rr_sched_set_level(&sched, 1, vblank_irq ? 4 : 0);
}
static void timer_interrupt(void *context, int asserted) { (void)context; timer_irq = asserted != 0; update_levels(); }
static void timer_to_sound(void *context, uint8_t data)
{
    (void)context;
    z80_until(rr_sched_now(&sched));
    if (sega_compare_timer_sound_arrived(&timer[0], data)) { Z->pulse_nmi(); FOR_Z2(Z2->pulse_nmi();) }       /* the edge of its line to the Z80 */
}

/* The converter takes its value at the END of a conversion (73 clocks of the 68000's E clock), from the channel port C of the first chip then selects. */
static void adc_until(uint64_t clock)
{
    if (!adc.busy || clock < adc.done) return;
    const unsigned channel = port_c >> 2 & 7u;
    const uint8_t value = inputs.analogue[channel];
    adc.value = config.adc_reverse >> channel & 1 ? (uint8_t)(255 - value) : value;
    adc.busy = 0;
    adc.ready = 1;
}
static uint8_t io_input(unsigned chip, unsigned port)
{
    if (chip) return (const uint8_t[5]){inputs.port_1a, inputs.port_1b, inputs.dsw_a, inputs.dsw_b, 0}[port];
    if (port == 0) {
        adc_until(rr_sched_now(&sched));
        const uint8_t value = (uint8_t)((inputs.port_0a & ~0x40) | (adc.ready ? 0 : 0x40));
        return config.motor_port == 1 ? value | 0x3f : config.motor_port == 2 ? value & 0xc0 : value;
    }
    return port == 1 ? inputs.port_0b : 0;
}
static uint8_t io_read(unsigned chip, unsigned reg)
{
    if (reg >= 5) return 0;
    const uint8_t input = reg == 4 ? io[chip].input[4] & 0x0f : io[chip].input[reg];
    const uint8_t live = input ? io_input(chip, reg) & input : 0;
    return (uint8_t)(live | (io[chip].latch[reg] & ~io[chip].input[reg]));
}
static void io_write(unsigned chip, unsigned reg, uint8_t data)
{
    if (reg < 5) {
        if (reg == 4) data &= 0x0f;
        io[chip].latch[reg] = data;
        const uint8_t out = data & (uint8_t)~io[chip].input[reg];
        if (chip) return;
        if (reg == 2) {
            const uint64_t now = rr_sched_now(&sched);
            const uint8_t enable = out >> 5 & 1, held = !(out & 1);
            adc_until(now);                             /* a conversion that ended before kept the old channel */
            port_c = out;
            if (enable != video.enable) { draw_now(); video.enable = enable; }
            if (held != sound_held) {
                z80_until(now);
                sound_held = held;
                if (held) Z->reset();
                Z->hold(held);
                FOR_Z2(if (held) Z2->reset(); Z2->hold(held);)
            }
        } else if (reg == 3) { z80_until(rr_sched_now(&sched)); port_d = out; }
    } else if (reg == 6) {
        for (unsigned port = 0; port < 4; ++port) io[chip].input[port] = (uint8_t)((data >> (2 * port) & 1 ? 0x0f : 0) | (data >> (2 * port) & 2 ? 0xf0 : 0));
    } else if (reg == 7) io[chip].input[4] = (uint8_t)((data & 0x0f) | 0xf0);
}

/* --- the buses --------------------------------------------------------------------------------------------------------------------- */
static uint16_t word_at(const uint8_t *bytes) { return (uint16_t)(bytes[0] << 8 | bytes[1]); }
static void store(uint8_t *bytes, uint16_t data, uint16_t mask)
{
    if (mask & 0xff00) bytes[0] = (uint8_t)(data >> 8);
    if (mask & 0x00ff) bytes[1] = (uint8_t)data;
}
static uint16_t masked(uint16_t old, uint16_t data, uint16_t mask) { return (uint16_t)((old & ~mask) | (data & mask)); }
static uint16_t unmapped(void) { ++counters.unmapped_reads; return 0xffff; }
/* The multiplier, the divider and the compare timer of one 68000, 4000h bytes each from E0000: nothing answers as FFFF, as on an open address. */
static uint16_t math_read(unsigned cpu, uint32_t address)
{
    const unsigned reg = address >> 1 & 15u;
    uint16_t value = 0xffff;
    switch (address >> 14 & 3) {
    case 0: sega_multiplier_read(&multiplier[cpu], reg & 3, &value); return value;
    case 1: sega_divider_read(&divider[cpu], reg, &value); return value;
    case 2: sega_compare_timer_read(&timer[cpu], cpu ? reg & 7 : reg, &value); return value;      /* the sub's has three address lines */
    default: return unmapped();
    }
}
static void math_write(unsigned cpu, uint32_t address, uint16_t data, uint16_t mask)
{
    const unsigned reg = address >> 1 & 15u;
    switch (address >> 14 & 3) {
    case 0: sega_multiplier_write(&multiplier[cpu], reg & 3, data, mask); break;
    case 1: sega_divider_write(&divider[cpu], reg, data, mask); break;
    case 2: sega_compare_timer_write(&timer[cpu], cpu ? reg & 7 : reg, data, mask); break;
    default: break;
    }
}

/* Which RAM a 68000 sees as memory, or NULL. The sub's 20 address lines see what the main one sees from 200000. */
static uint8_t *ram_at(uint32_t address)
{
    const uint32_t at = address & (RAM - 2);
    switch (address >> 17) {
    case 0x080000 >> 17: return backup[0] + at;
    case 0x0a0000 >> 17: return backup[1] + at;
    case 0x280000 >> 17: return sub_ram[0] + at;
    case 0x2a0000 >> 17: return sub_ram[1] + at;
    default: return address >= 0x3fc000 ? backup[1] + at : address >= 0x3f8000 ? backup[0] + at : NULL;
    }
}
static uint16_t chip_read(uint32_t address)             /* the sub's maths chips and the road, from 2E0000 */
{
    if ((address & 0xffff) < 0xc000) return math_read(1, address);
    switch (address >> 12 & 0xff) {
    case 0xec: case 0xed: return road.ram[address >> 1 & (SEGA_ROAD_WORDS - 1)];
    case 0xee: case 0xef: return sega_road_control_read(&road);          /* MAME draws nothing before the exchange: the lines follow the road shown at the end */
    default: return unmapped();
    }
}
static void chip_write(uint32_t address, uint16_t data, uint16_t mask)
{
    uint16_t *word;
    if ((address & 0xffff) < 0xc000) { math_write(1, address, data, mask); return; }
    switch (address >> 12 & 0xff) {
    case 0xec: case 0xed: word = &road.ram[address >> 1 & (SEGA_ROAD_WORDS - 1)]; *word = masked(*word, data, mask); break;
    case 0xee: case 0xef: if (mask & 0xff) sega_road_control_write(&road, (uint8_t)data); break;
    default: break;
    }
}

static uint16_t read_word(uint32_t address, uint16_t mask)
{
    const uint8_t *ram;
    address &= 0x3ffffe;
    if (address < 0x080000) return word_at(config.program + address);
    if (address >= 0x200000 && address < 0x280000) return word_at(config.sub_program + (address - 0x200000));
    if ((ram = ram_at(address)) != NULL) return word_at(ram);
    if (address >= 0x2e0000 && address < 0x2f0000) return chip_read(address);
    const unsigned reg = address >> 1 & 15u;
    switch (address >> 16) {
    case 0x0c: return tile_ram[address >> 1 & 0x7fff];
    case 0x0d: return text_ram[address >> 1 & 0x7ff];
    case 0x0e: return math_read(0, address);
    case 0x10: return sprite.ram[address >> 1 & (SEGA_XSPRITE_WORDS - 1)];
    case 0x12: return palette_ram[address >> 1 & (COLORS - 1)];
    case 0x13:
        if (!(mask & 0xff)) return 0xffff;
        adc_until(rr_sched_now(&sched));
        adc.ready = 0;
        return (uint16_t)(0xff00 | adc.value);
    case 0x14: case 0x15: return (uint16_t)(mask & 0xff ? 0xff00 | io_read(address >> 16 & 1, reg & 7) : 0xffff);
    default: return unmapped();
    }
}
static void write_word(uint32_t address, uint16_t data, uint16_t mask)
{
    uint8_t *ram;
    uint16_t *word;
    address &= 0x3ffffe;
    if ((ram = ram_at(address)) != NULL) { store(ram, data, mask); return; }
    if (address >= 0x2e0000 && address < 0x2f0000) { chip_write(address, data, mask); return; }
    const unsigned reg = address >> 1 & 15u;
    switch (address >> 16) {
    case 0x0c: word = &tile_ram[address >> 1 & 0x7fff]; break;
    case 0x0d:
        if ((address & 0xffe) >= 0xe80) draw_now();
        word = &text_ram[address >> 1 & 0x7ff];
        break;
    case 0x0e: math_write(0, address, data, mask); return;
    case 0x10: word = &sprite.ram[address >> 1 & (SEGA_XSPRITE_WORDS - 1)]; break;
    case 0x11: sega_xsprite_exchange(&sprite); return;
    case 0x12: word = &palette_ram[address >> 1 & (COLORS - 1)]; break;
    case 0x13:
        if (!(mask & 0xff)) return;
        adc_until(rr_sched_now(&sched));
        adc.ready = 0;
        if (!adc.busy) { adc.busy = 1; adc.done = rr_sched_now(&sched) + 730; }
        return;
    case 0x14: case 0x15: if (mask & 0xff) io_write(address >> 16 & 1, reg & 7, (uint8_t)data); return;
    default: return;                                    /* 16: the I/O control, which MAME ignores too */
    }
    *word = masked(*word, data, mask);
}
#define SUB(address) (0x200000u | ((address) & 0xfffffu))
#define ADDRESS_0(address) (address)
#define ADDRESS_1(address) SUB(address)
#define BUS(n) \
    uint16_t rr_bd##n##_bus_read16(uint32_t address) { return read_word(ADDRESS_##n(address), 0xffff); } \
    uint8_t rr_bd##n##_bus_read8(uint32_t address) \
    { return (uint8_t)(address & 1 ? read_word(ADDRESS_##n(address), 0x00ff) : read_word(ADDRESS_##n(address), 0xff00) >> 8); } \
    void rr_bd##n##_bus_write16(uint32_t address, uint16_t value) { write_word(ADDRESS_##n(address), value, 0xffff); } \
    /* The 68000 drives a byte on both halves of its bus. */ \
    void rr_bd##n##_bus_write8(uint32_t address, uint8_t value) \
    { write_word(ADDRESS_##n(address), (uint16_t)(value << 8 | value), address & 1 ? 0x00ff : 0xff00); } \
    int rr_bd##n##_code_location(uint32_t address, RrBoardCode *code) { return code_at(n, ADDRESS_##n(address) & 0x3ffffe, code); } \
    int rr_bd##n##_live_word(uint32_t address, uint16_t *word) { return live_at(ADDRESS_##n(address) & 0x3ffffe, word); } \
    int rr_bd##n##_int_ack(int level) { (void)level; if (!n) sega_encrypted_interrupt(&encrypted); rr_sched_autovector_wait(&sched, n); return RR_BOARD_AUTOVECTOR; } \
    void rr_bd##n##_note_interpreted(uint32_t pc) { if (observing) rr_board_observe(&seen[n], pc, rr_bd##n##_code_location, rr_bd##n##_live_word); }

/* --- the encrypted main 68000 ----------------------------------------------------------------------------------------------------------- */
static const uint8_t *executed(void) { return sega_encrypted_executed(&encrypted, config.program); }
uint16_t rr_bd0_fetch16(uint32_t address)
{
    address &= 0x3ffffe;
    return address < 0x80000 ? word_at(executed() + address) : read_word(address, 0xffff);
}
uint16_t rr_bd0_fetch_relative16(uint32_t address) { return rr_bd0_fetch16(address); }
uint8_t rr_bd0_fetch_relative8(uint32_t address) { return (uint8_t)(address & 1 ? rr_bd0_fetch16(address) : rr_bd0_fetch16(address) >> 8); }
void rr_bd0_state_compare(unsigned value, unsigned reg) { sega_encrypted_compare(&encrypted, value, reg); }
void rr_bd0_state_rte(void) { sega_encrypted_rte(&encrypted); }
void rr_bd0_state_reset(void) { sega_encrypted_reset(&encrypted); }

static int code_at(int cpu, uint32_t address, RrBoardCode *code)
{
    const uint8_t *program = cpu ? config.sub_program : executed();
    const uint32_t base = cpu ? 0x200000 : 0, at = address - base;
    if (at < 0x80000) {
        const unsigned image = cpu ? 0 : sega_encrypted_image(&encrypted);
        if (!cpu && sega_encrypted_vector(&encrypted, at)) return 0;
        *code = (RrBoardCode){image ? REGION_IMAGE + image - 1 : REGION_ROM, at, 0x80000 - at, program + at};
        return 1;
    }
    const uint8_t *const *rams = cpu ? (const uint8_t *const[2]){sub_ram[0], sub_ram[1]} : (const uint8_t *const[2]){backup[0], backup[1]};
    const uint8_t *ram = ram_at(address);
    for (unsigned n = 0; ram && n < 2; ++n)
        if (ram >= rams[n] && ram < rams[n] + RAM) {
            const uint32_t offset = (uint32_t)(ram - rams[n]);
            *code = (RrBoardCode){REGION_RAM_A + n, offset, RAM - offset, ram};
            return 1;
        }
    return 0;                                           /* code in the other processor's memory: interpreted and counted */
}
static int live_at(uint32_t address, uint16_t *word)
{
    const uint8_t *ram = ram_at(address);
    if (address < 0x80000) *word = word_at(executed() + address);
    else if (address >= 0x200000 && address < 0x280000) *word = word_at(config.sub_program + (address - 0x200000));
    else if (ram) *word = word_at(ram);
    else return 0;
    return 1;
}
BUS(0)
BUS(1)
/* The pin of the main one's RESET holds the sub's for the 124 clocks it is low, so the sub starts at the end of the instruction (our reset sequence is 6 clocks
 * longer than MAME's). MAME 0.289 starts it at the first edge, 116 clocks earlier by the time of its first write; no picture of After Burner II depends on it. */
void rr_bd0_reset_instruction(void)
{
    rr_sched_pulse_reset(&sched, 1);
    rr_sched_hold_until(&sched, 1, rr_sched_now(&sched) + 122);
}
void rr_bd1_reset_instruction(void) {}                  /* nothing is wired to the sub's pin */

/* --- the machine --------------------------------------------------------------------------------------------------------------- */
int xboard_init(const xboard_config *given)
{
    config = *given;
    if (!config.program || !config.sub_program || !config.sound || !config.tiles || !config.sprites || !config.road || !config.pcm || !config.road_bytes ||
        !config.pcm_bytes || (config.pcm_bytes & (config.pcm_bytes - 1)) || (config.images && (!config.opcodes || !config.states))) return 0;
    FOR_Z2(if (!config.sound2 || !config.pcm2 || !config.pcm2_bytes || (config.pcm2_bytes & (config.pcm2_bytes - 1))) return 0;)
    if (!opm && !(opm = cps1_opm_create(opm_irq, NULL))) return 0;
    opm_bytes = cps1_opm_save(opm, NULL, 0);
    if (opm_bytes > OPM_STATE_LIMIT) return 0;
    memset(backup, 0, sizeof backup);
    xboard_power_on();
    return 1;
}
void xboard_put_backup(unsigned which, const uint8_t *bytes) { memcpy(backup[which & 1], bytes, RAM); }

void xboard_power_on(void)
{
    const RrBoardCpuOps *const cpus[2] = {&rr_bd0_ops, &rr_bd1_ops};
    memset(sub_ram, 0, sizeof sub_ram); memset(sound_ram, 0, sizeof sound_ram);
    memset(tile_ram, 0, sizeof tile_ram); memset(text_ram, 0, sizeof text_ram); memset(palette_ram, 0, sizeof palette_ram);
    memset(&counters, 0, sizeof counters); memset(&adc, 0, sizeof adc); memset(&io, 0, sizeof io);
    for (unsigned chip = 0; chip < 2; ++chip) memset(io[chip].input, 0xff, sizeof io[chip].input);
    memset(&inputs, 0xff, sizeof inputs);
    port_c = timer_irq = vblank_irq = sound_held = 0;
    port_d = 0x80;                                      /* MAME's mixer is not muted before the first write */
    pcm_left = pcm_right = 0;
    video.tiles = config.tiles; video.tile_bytes = config.tile_bytes; video.tile_ram = tile_ram; video.text_ram = text_ram; video.banks = 2;
    sega16_video_init(&video);
    road.color1 = 0x1700; road.color2 = 0x1720; road.color3 = 0x1780; road.x_offset = -166; road.control_mask = 7;
    sega_road_init(&road, config.road, config.road_bytes);
    sprite.rom = config.sprites; sprite.rom_bytes = config.sprite_bytes;
    sega_xsprite_init(&sprite);
    for (unsigned n = 0; n < 2; ++n) {
        sega_multiplier_init(&multiplier[n]); sega_divider_init(&divider[n]);
        rr_observed_init(&seen[n], seen_rows[n], OBSERVED_ROWS);
    }
    rr_sched_init(&sched, cpus, 2, NULL);
    sega_compare_timer_init(&timer[0], timer_interrupt, timer_to_sound, NULL);
    sega_compare_timer_init(&timer[1], NULL, NULL, NULL);
    segapcm_init(&pcm, config.pcm, config.pcm_bytes, SEGAPCM_BANK_512, SEGAPCM_MASK_7);
    Z->init();
    Z->reset();
    encrypted = (sega_encrypted_68000){config.opcodes, config.states, config.images, 0x80000, 0, 0, 0};
#ifdef XBOARD_SOUND2
    memset(sound2_ram, 0, sizeof sound2_ram);
    segapcm_init(&pcm2, config.pcm2, config.pcm2_bytes, SEGAPCM_BANK_512, SEGAPCM_MASK_7);
    Z2->init();
    Z2->reset();
    pcm2_made = 0; pcm2_left = pcm2_right = 0;
#endif
    cps1_opm_reset(opm);
    line_count = samples_made = 0;
    drawn = XBOARD_HEIGHT;
    sched.sample_lead = 4;                              /* MAME's 68000 (m68000_board_sched.h): of 0, 3 and 4 the one that gives the most equal memories */
    rr_sched_run_until(&sched, RELEASE);
    rr_sched_set_reset(&sched, 0, 0);
    rr_sched_set_reset(&sched, 1, 0);
}

void xboard_run_frame(const xboard_inputs *given)
{
    inputs = *given;
    sample_count = 0;
    for (;;) {
        const unsigned line = (unsigned)((++line_count + XBOARD_HEIGHT) % XBOARD_LINES);
        const uint64_t clock = line_clock(line_count);
        rr_sched_run_until(&sched, clock);
        z80_until(clock);
        /* The vertical blank and the timer change at the same moment: a 68000 stopped by STOP must see their sum, never one of them alone (A.B. Cop, whose
         * encrypted handler is lost when a second interrupt comes before its first instruction). */
        if (line == 223) vblank_irq = 1;
        else if (line == 224) vblank_irq = 0;
        /* MAME's line timer starts with the first line 0 after power-on. */
        if (line_count + XBOARD_HEIGHT >= XBOARD_LINES) sega_compare_timer_clock(&timer[0], line & 1);
        if (line == 0) drawn = 0;
        else if (line == 223) update_levels();
        else if (line == 261) sega16_latch(&video);
        else if (line == 224) {
            draw_to(XBOARD_HEIGHT - 1);
            update_levels();
            break;
        }
    }
    xboard_color(numbers[0], frame);
    ++counters.frames;
}
void xboard_color(const uint16_t *from, uint32_t *pixels)
{
    static uint32_t colors[2 * COLORS];
    sega16_palette(palette_ram, COLORS, colors);
    for (unsigned n = 0; n < XBOARD_HEIGHT * XBOARD_WIDTH; ++n) pixels[n] = from[n] < 2 * COLORS ? colors[from[n]] : 0;      /* ffff: the display is off */
}
const uint16_t *xboard_numbers(void) { return numbers[0]; }
const uint32_t *xboard_frame(void) { return frame; }
const int16_t *xboard_samples(unsigned *count) { *count = sample_count; return samples; }
unsigned xboard_lamps(void) { return (port_d >> 5 & 1u) | (port_d >> 6 & 1u) << 1 | (port_d >> 1 & 1u) << 2 | (port_d >> 2 & 1u) << 3; }
const uint8_t *xboard_ram(unsigned which, uint32_t *bytes) { *bytes = RAM; return which < 2 ? backup[which] : sub_ram[which & 1]; }
void xboard_observe(int on) { observing = on; *Z->observe = on; FOR_Z2(*Z2->observe = on;) }
void xboard_force_reference(int on) { *rr_bd0_ops.force_reference = on; *rr_bd1_ops.force_reference = on; *Z->force_reference = on; FOR_Z2(*Z2->force_reference = on;) }
void xboard_write_observed(FILE *file)
{
    fputs("{\"main\":", file); rr_observed_write(&seen[0], file);
    fputs(",\"sub\":", file); rr_observed_write(&seen[1], file);
    fputs(",\"z80\":{", file); Z->report_seen(file);
    FOR_Z2(fputs("},\"z80_2\":{", file); Z2->report_seen(file);)
    fputs("}}\n", file);
}
void xboard_each_observed(void (*place)(void *cpu, uint32_t region, uint32_t offset, const uint8_t *bytes, unsigned length),
                          void (*const sound_rom[2])(uint32_t offset), void (*const sound_ram[2])(uint16_t address, const uint8_t bytes[4]))
{
    for (int cpu = 0; cpu < 2; ++cpu) rr_observed_each(&seen[cpu], REGION_RAM_A, REGION_RAM_B, place, &cpu);
    Z->each_seen(sound_rom[0], sound_ram[0]);
    FOR_Z2(Z2->each_seen(sound_rom[1], sound_ram[1]);)
}
void xboard_get_counters(xboard_counters *out)
{
    *out = counters;
    out->native_main = *rr_bd0_ops.native_instructions; out->interpreted_main = *rr_bd0_ops.interpreted_instructions;
    out->native_sub = *rr_bd1_ops.native_instructions; out->interpreted_sub = *rr_bd1_ops.interpreted_instructions;
    out->native_z80 = *Z->native_instructions; out->interpreted_z80 = *Z->interpreted_instructions;
    FOR_Z2(out->native_z80_2 = *Z2->native_instructions; out->interpreted_z80_2 = *Z2->interpreted_instructions; out->pc_z80_2 = Z2->reg(7);)
    out->unknown_states = encrypted.unknown;
    out->pc_main = rr_bd0_ops.reg(19); out->pc_sub = rr_bd1_ops.reg(19); out->pc_z80 = Z->reg(7);
}

/* --- state --------------------------------------------------------------------------------------------------------------------------- */
#ifdef XBOARD_SOUND2
#define STATE_MAGIC "RRXB0003"                          /* with the second sound board */
#define SOUND2_BYTES (sizeof sound2_ram + SEGAPCM_STATE_BYTES + RR_BOARD_Z80_STATE_BYTES + 16u)
#else
#define STATE_MAGIC "RRXB0002"
#define SOUND2_BYTES 0u
#endif
#define STATE_HEAD 96u
#define MATH_BYTES (2u * (SEGA_MULTIPLIER_STATE_BYTES + SEGA_DIVIDER_STATE_BYTES + SEGA_COMPARE_TIMER_STATE_BYTES))
static size_t fixed_bytes(void)
{
    return STATE_HEAD + sizeof backup + sizeof sub_ram + sizeof sound_ram + sizeof tile_ram + sizeof text_ram + sizeof palette_ram + sizeof road.ram +
           sizeof road.shown + sizeof sprite.ram + sizeof sprite.shown + MATH_BYTES + SEGA16_VIDEO_STATE_BYTES + SEGAPCM_STATE_BYTES + RR_BOARD_Z80_STATE_BYTES;
}
size_t xboard_state_bytes(void) { return fixed_bytes() + rr_sched_state_bytes(&sched) + opm_bytes + SOUND2_BYTES; }
xboard_state_parts xboard_state_layout(void)
{
    return (xboard_state_parts){STATE_HEAD, fixed_bytes() - STATE_HEAD - MATH_BYTES - SEGA16_VIDEO_STATE_BYTES - SEGAPCM_STATE_BYTES - RR_BOARD_Z80_STATE_BYTES};
}
static uint8_t *put(uint8_t *at, uint64_t value, unsigned bytes) { for (unsigned n = 0; n < bytes; ++n) *at++ = (uint8_t)(value >> (8 * n)); return at; }
static uint64_t take(const uint8_t **at, unsigned bytes) { uint64_t value = 0; for (unsigned n = 0; n < bytes; ++n) value |= (uint64_t)*(*at)++ << (8 * n); return value; }
/* The word memories in their order in the block. */
static struct { uint16_t *words; size_t count; } const memories[] = {{tile_ram, 0x8000}, {text_ram, 0x800}, {palette_ram, COLORS}, {road.ram, SEGA_ROAD_WORDS},
    {road.shown, SEGA_ROAD_WORDS}, {sprite.ram, SEGA_XSPRITE_WORDS}, {sprite.shown, SEGA_XSPRITE_WORDS}};
enum { MEMORIES = sizeof memories / sizeof *memories };

void xboard_state_save(uint8_t *block)
{
    memset(block, 0, STATE_HEAD);
    memcpy(block, STATE_MAGIC, 8);
    uint8_t *p = put(block + 8, xboard_state_bytes(), 8);
    p = put(p, line_count, 8); p = put(p, samples_made, 8); p = put(p, adc.done, 8);
    p = put(p, (uint32_t)pcm_left, 4); p = put(p, (uint32_t)pcm_right, 4); p = put(p, (uint32_t)drawn, 4);
    const uint8_t small[] = {adc.busy, adc.value, adc.ready, port_c, port_d, timer_irq, vblank_irq, sound_held, road.control, encrypted.state, encrypted.interrupt};
    memcpy(p, small, sizeof small); p += sizeof small;
    memcpy(p, io, sizeof io);
    p = block + STATE_HEAD;
    memcpy(p, backup, sizeof backup); p += sizeof backup;
    memcpy(p, sub_ram, sizeof sub_ram); p += sizeof sub_ram;
    memcpy(p, sound_ram, sizeof sound_ram); p += sizeof sound_ram;
    for (unsigned n = 0; n < MEMORIES; ++n) for (size_t w = 0; w < memories[n].count; ++w) p = put(p, memories[n].words[w], 2);
    for (unsigned n = 0; n < 2; ++n) {
        sega_multiplier_state_get(&multiplier[n], p); p += SEGA_MULTIPLIER_STATE_BYTES;
        sega_divider_state_get(&divider[n], p); p += SEGA_DIVIDER_STATE_BYTES;
        sega_compare_timer_state_get(&timer[n], p); p += SEGA_COMPARE_TIMER_STATE_BYTES;
    }
    sega16_video_state_get(&video, p); p += SEGA16_VIDEO_STATE_BYTES;
    segapcm_state_get(&pcm, p); p += SEGAPCM_STATE_BYTES;
    Z->state_get(p); p += RR_BOARD_Z80_STATE_BYTES;
    rr_sched_state_save(&sched, p); p += rr_sched_state_bytes(&sched);
    cps1_opm_save(opm, p, opm_bytes);
#ifdef XBOARD_SOUND2
    p += opm_bytes;
    memcpy(p, sound2_ram, sizeof sound2_ram); p += sizeof sound2_ram;
    segapcm_state_get(&pcm2, p); p += SEGAPCM_STATE_BYTES;
    Z2->state_get(p); p += RR_BOARD_Z80_STATE_BYTES;
    p = put(p, pcm2_made, 8); p = put(p, (uint32_t)pcm2_left, 4); put(p, (uint32_t)pcm2_right, 4);
#endif
}

/* What can refuse is checked before anything of the board is written; a refusal after a CPU is put back. */
int xboard_state_load(const uint8_t *block, size_t size)
{
    const uint8_t *p = block + 8;
    if (size != xboard_state_bytes() || memcmp(block, STATE_MAGIC, 8) || take(&p, 8) != size) return 0;
    const uint64_t lines = take(&p, 8), made = take(&p, 8), done = take(&p, 8);
    const int32_t left = (int32_t)(uint32_t)take(&p, 4), right = (int32_t)(uint32_t)take(&p, 4);
    const uint32_t next_line = (uint32_t)take(&p, 4);
    const uint8_t *small = p, *chips = p + 11;
    if (next_line > XBOARD_HEIGHT || small[0] > 1 || small[2] > 1 || small[5] > 1 || small[6] > 1 || small[7] > 1 || small[8] > 7 || !sega_encrypted_check(&encrypted, small[9], small[10])) return 0;
    const uint8_t *sched_block = block + fixed_bytes(), *z80_block = sched_block - RR_BOARD_Z80_STATE_BYTES, *pcm_block = z80_block - SEGAPCM_STATE_BYTES;
    const uint8_t *video_block = pcm_block - SEGA16_VIDEO_STATE_BYTES, *math_block = video_block - MATH_BYTES;
    for (unsigned n = 0; n < 2; ++n) {                  /* the timers can refuse: on a copy first */
        sega_compare_timer copy = timer[n];
        if (!sega_compare_timer_state_set(&copy, math_block + (n + 1) * (MATH_BYTES / 2) - SEGA_COMPARE_TIMER_STATE_BYTES)) return 0;
    }
    uint8_t old_z80[RR_BOARD_Z80_STATE_BYTES], old_video[SEGA16_VIDEO_STATE_BYTES], old_pcm[SEGAPCM_STATE_BYTES];
    Z->state_get(old_z80); sega16_video_state_get(&video, old_video); segapcm_state_get(&pcm, old_pcm);
#ifdef XBOARD_SOUND2
    const uint8_t *second = sched_block + rr_sched_state_bytes(&sched) + opm_bytes, *pcm2_block = second + sizeof sound2_ram, *z2_block = pcm2_block + SEGAPCM_STATE_BYTES;
    uint8_t old_z2[RR_BOARD_Z80_STATE_BYTES], old_pcm2[SEGAPCM_STATE_BYTES];
    Z2->state_get(old_z2); segapcm_state_get(&pcm2, old_pcm2);
    if (!Z2->state_set(z2_block)) return 0;
    if (!segapcm_state_set(&pcm2, pcm2_block)) { Z2->state_set(old_z2); return 0; }
#endif
    if (!Z->state_set(z80_block)) { FOR_Z2(Z2->state_set(old_z2); segapcm_state_set(&pcm2, old_pcm2);) return 0; }
    if (!sega16_video_state_set(&video, video_block) || !segapcm_state_set(&pcm, pcm_block) || !rr_sched_state_load(&sched, sched_block, rr_sched_state_bytes(&sched))) {
        Z->state_set(old_z80); sega16_video_state_set(&video, old_video); segapcm_state_set(&pcm, old_pcm);
        FOR_Z2(Z2->state_set(old_z2); segapcm_state_set(&pcm2, old_pcm2);)
        return 0;
    }
    cps1_opm_load(opm, sched_block + rr_sched_state_bytes(&sched), opm_bytes);
#ifdef XBOARD_SOUND2
    memcpy(sound2_ram, second, sizeof sound2_ram);
    p = z2_block + RR_BOARD_Z80_STATE_BYTES;
    pcm2_made = take(&p, 8); pcm2_left = (int32_t)(uint32_t)take(&p, 4); pcm2_right = (int32_t)(uint32_t)take(&p, 4);
#endif
    line_count = lines; samples_made = made; adc.done = done; pcm_left = left; pcm_right = right; drawn = (int)next_line;
    adc.busy = small[0]; adc.value = small[1]; adc.ready = small[2]; port_c = small[3]; port_d = small[4];
    timer_irq = small[5]; vblank_irq = small[6]; sound_held = small[7]; road.control = small[8]; encrypted.state = small[9]; encrypted.interrupt = small[10];
    memcpy(io, chips, sizeof io);
    p = block + STATE_HEAD;
    memcpy(backup, p, sizeof backup); p += sizeof backup;
    memcpy(sub_ram, p, sizeof sub_ram); p += sizeof sub_ram;
    memcpy(sound_ram, p, sizeof sound_ram); p += sizeof sound_ram;
    for (unsigned n = 0; n < MEMORIES; ++n) for (size_t w = 0; w < memories[n].count; ++w) memories[n].words[w] = (uint16_t)take(&p, 2);
    for (unsigned n = 0; n < 2; ++n) {
        sega_multiplier_state_set(&multiplier[n], p); p += SEGA_MULTIPLIER_STATE_BYTES;
        sega_divider_state_set(&divider[n], p); p += SEGA_DIVIDER_STATE_BYTES;
        sega_compare_timer_state_set(&timer[n], p); p += SEGA_COMPARE_TIMER_STATE_BYTES;
    }
    return 1;
}
