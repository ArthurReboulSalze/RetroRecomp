/* license:BSD-3-Clause
 * copyright-holders:Aaron Giles
 * The System 16B board, adapted to C from MAME's src/mame/sega/segas16b.cpp at 61a222977fd29f22ce11fbea3f7c290fd7ced091; see sys16b_machine.h. */
#include "sys16b_machine.h"
#include "m68000_board_sched.h"
#include "m68000_board_observe.h"
#include "z80_board_cpu.h"
#include "cps1_opm.h"
#include "upd7759.h"
#include "mcs51.h"
#include "sega_315_5195.h"
#include "sega_math.h"
#include "sega16_video.h"
#include <stdlib.h>
#include <string.h>

RR_BOARD_CPU_ENCRYPTED(0)
RR_BOARD_Z80_OPCODES(0)
#define Z (&rr_bz0_ops)

enum { ROM = SEGA_5195_FIRST_KIND, WORK, SPRITE, TILE, TEXT, PALETTE, IO, TILE_BANK, MATHS, COMPARE_2 };
enum { REGION_ROM = 1, REGION_WORK = 2, REGION_IMAGE = 3 };               /* the code regions of the 68000 (retrorecomp/sys16_board.py) */
#define OBSERVED_ROWS 65536u
#define WORK_LIMIT 0x40000u
#define OPM_STATE_LIMIT 8192u

static sys16b_config config;
static sys16b_inputs inputs;
static RrBoardSched sched;
static sega_315_5195 mapper;
static sega_5195_window windows[16];
static unsigned window_count;
static sega16_video video;
static sega_multiplier multiplier;                      /* the 171-5797 only, with two compare timers nothing is wired to */
static sega_compare_timer compare[2];
static upd7759 upd;
static mcs51 mcu;                                       /* the i8751, when the set has one */
static cps1_opm *opm;
static uint8_t work[WORK_LIMIT], sound_ram[0x800];      /* the 68000's work RAM as the CPU sees it: big-endian */
static uint16_t tile_ram[0x8000], text_ram[0x800], sprite_ram[0x400], palette_ram[0x800];
static uint8_t irq_held;                                /* one bit a level: requested until accepted */
static uint32_t sound_bank;                             /* offset in the Z80's region */
static int drawn;                                       /* the next line to draw; 224 after the vertical blank */
static uint64_t line_count;                             /* lines since power-on, which starts with line 224 as in MAME */
static uint64_t samples_made;                           /* YM2151 samples since power-on */
static uint8_t last_drq;
static uint8_t state, interrupt_state;                  /* FD1094: the image the program chose, and whether an interrupt is being served */
static int16_t samples[SYS16B_MAX_SAMPLES];
static unsigned sample_count;
static uint32_t frame[SYS16B_HEIGHT * SYS16B_WIDTH];
static sys16b_counters counters;
static int bus_recursion, observing = 1;
static size_t opm_bytes;
static RrObserved seen;
static RrObservedRow seen_rows[OBSERVED_ROWS];

/* --- time -------------------------------------------------------------------------------------------------------------------- */
/* MAME's 68000 starts its first instruction 34 clocks after power-on, the scheduler's 40 clocks after the reset line is released. The line is released at
 * clock 4 and everything else of the board starts at clock 10: a whole turn of the E clock, which the autovectors wait for, so its phase is MAME's. */
#define START 10u
#define RELEASE 4u
/* The 68000 clock of the start of a line: 400 pixels at 6,293,700 Hz, in clocks of 10 MHz, rounded up from the exact value. */
static uint64_t line_clock(uint64_t line) { return START + (line * 400 * 100000 + 62936) / 62937; }
static int beam(uint64_t clock) { return (int)(((clock < START ? 0 : clock - START) * 62937 / 100000 / 400 + SYS16B_HEIGHT) % 262); }

static void draw_to(int line)                           /* MAME's update_partial: the lines not drawn yet, this one included */
{
    if (line < drawn) return;
    if (drawn < SYS16B_HEIGHT) sega16_draw(&video, drawn, line);
    drawn = line + 1;
}
static void draw_now(void) { draw_to(beam(rr_sched_now(&sched))); }

/* --- the analogue stage ---------------------------------------------------------------------------------------------------------- */
/* From the parts of the board as MAME's nl_segas16b.cpp lists them (license:CC0-1.0, copyright-holders:Couriersud), as linear filters at the sample rate (bilinear). The
 * operational amplifiers are taken as ideal; their supply limits, the 390 ohm and 1500 pF of the YM3012 (272 kHz) and the last 10 uF (0.2 Hz) are left out. */
typedef struct { double b0, b1, b2, a1, a2, z1, z2; } filter;
enum { SPEECH_1, SPEECH_2, SPEECH_IN, FM_IN, MIX, OUTPUT, FILTERS };
static filter stage[FILTERS];
static double pass(filter *f, double x)
{
    const double y = f->b0 * x + f->z1;
    f->z1 = f->b1 * x - f->a1 * y + f->z2;
    f->z2 = f->b2 * x - f->a2 * y;
    return y;
}
/* A first order filter of time constant rc: low pass, or high pass. */
static filter first_order(double rc, int high)
{
    const double k = 2.0 * SYS16B_SAMPLE_HZ * rc, a = 1.0 / (1.0 + k);
    return high ? (filter){k * a, -k * a, 0, (1.0 - k) * a, 0, 0, 0} : (filter){a, a, 0, (1.0 - k) * a, 0, 0, 0};
}
/* A unity gain Sallen and Key low pass: r1, r2, the capacitor to the output and the one to ground. */
static filter second_order(double r1, double r2, double to_output, double to_ground)
{
    const double k = 2.0 * SYS16B_SAMPLE_HZ, s1 = to_ground * (r1 + r2) * k, s2 = r1 * r2 * to_output * to_ground * k * k, a = 1.0 / (1.0 + s1 + s2);
    return (filter){a, 2 * a, a, (2.0 - 2.0 * s2) * a, (1.0 - s1 + s2) * a, 0, 0};
}
static void analogue_reset(void)
{
    stage[SPEECH_1] = second_order(6600.0 * 6800.0 / 13400.0, 12000.0, 0.022e-6, 0.0022e-6);     /* R11 + R14 beside R16, R15, C26, C25 */
    stage[SPEECH_2] = second_order(1300.0, 6200.0, 0.022e-6, 0.01e-6);                           /* R12, R13, C23, C24 */
    stage[SPEECH_IN] = first_order(10000.0 * 2.2e-6, 1);                                         /* C62, R6 */
    stage[FM_IN] = first_order(47000.0 * 2.2e-6, 1);                                             /* C21 and C22, R9 and R10 */
    stage[MIX] = first_order(47000.0 * 1000e-12, 0);                                             /* R7, C20 */
    stage[OUTPUT] = first_order(12000.0 * 2.2e-6, 1);                                            /* C63, R3, VR1 */
}
static int32_t analogue(int32_t fm, int32_t speech)
{
    /* Volts. The YM3012 gives half a volt each way; the uPD7759 sinks up to 1.02 mA from 1 kohm, of which 6800 / 13400 stays. The inputs have MAME's 0.43 and 0.48. */
    const double fm_volts = fm * (0.43 * 0.5 / 32768.0), speech_volts = speech * (-0.48 * 0.51 * 6800.0 / 13400.0 / 32768.0);
    const double mixed = pass(&stage[FM_IN], fm_volts) + 4.7 * pass(&stage[SPEECH_IN], pass(&stage[SPEECH_2], pass(&stage[SPEECH_1], speech_volts)));
    /* The mixer inverts; the volume potentiometer (2 kohm, 100 kohm beside it) after 10 kohm; MAME then counts 0.2 V as full scale. */
    const double out = -pass(&stage[OUTPUT], pass(&stage[MIX], mixed)) * ((2000.0 * 100000.0 / 102000.0) / (10000.0 + 2000.0 * 100000.0 / 102000.0)) * 5.0 * 32768.0;
    return out > 32767 ? 32767 : out < -32768 ? -32768 : (int32_t)out;
}

/* --- sound ------------------------------------------------------------------------------------------------------------------- */
static void upd_until(uint64_t z)                       /* 640 kHz from 5 MHz: 16 clocks for 125 */
{
    const uint64_t clock = z * 16 / 125;
    for (;;) {
        const uint64_t event = upd7759_next_event(&upd);
        upd7759_run_until(&upd, event < clock ? event : clock);
        const int drq = upd7759_drq(&upd);
        if (drq && !last_drq) Z->pulse_nmi();
        last_drq = (uint8_t)drq;
        if (event >= clock) return;
    }
}
static void sound_until(uint64_t z)
{
    while ((samples_made + 1) * 80 <= z) {
        int32_t left, right;
        upd_until(++samples_made * 80);
        cps1_opm_generate(opm, &left, &right);
        const int32_t mono = analogue(left + right, upd7759_sample(&upd) * 128);
        if (sample_count < SYS16B_MAX_SAMPLES) samples[sample_count++] = (int16_t)mono;
    }
    upd_until(z);
}
/* The Z80 up to a 68000 clock, stopped at each change of the uPD7759 so that its request is seen at the next instruction. */
static void z80_until(uint64_t clock_68k)
{
    const uint64_t target = clock_68k < START ? 0 : (clock_68k - START) / 2;
    while (Z->now() < target) {
        const uint64_t event = upd7759_next_event(&upd);
        uint64_t stop = target;
        if (event != UPD7759_NEVER && (event * 125 + 15) / 16 < stop) stop = (event * 125 + 15) / 16;
        if (stop > Z->now()) Z->run_until(stop);
        sound_until(Z->now());
    }
}

uint8_t rr_bz0_read(uint16_t address)
{
    if (address < 0x8000) return address < config.sound_bytes ? config.sound[address] : 0xff;
    if (address < 0xe000) {
        const size_t at = (size_t)sound_bank + address - 0x8000;
        return at < config.sound_bytes ? config.sound[at] : 0xff;
    }
    if (address == 0xe800) return sega_5195_sound_read(&mapper);
    return address >= 0xf800 ? sound_ram[address - 0xf800] : 0xff;
}
void rr_bz0_write(uint16_t address, uint8_t value) { if (address >= 0xf800) sound_ram[address - 0xf800] = value; }
uint8_t rr_bz0_port_in(uint16_t port)
{
    sound_until(Z->now());
    switch (port >> 6 & 3) {
    case 0: return cps1_opm_read(opm, port & 1, Z->now() * 4 / 5);
    case 2: return upd7759_busy(&upd) ? 0x00 : 0x80;    /* the /BUSY pin */
    case 3: return sega_5195_sound_read(&mapper);
    default: return 0xff;
    }
}
static void sample_control(uint8_t data)
{
    if (config.sound_bytes <= 0x10000) return;
    const uint32_t size = (uint32_t)(config.sound_bytes - 0x10000);
    upd7759_md_w(&upd, !(data & 0x80));                 /* this order: /MD falling with /RESET must start nothing */
    upd7759_reset_w(&upd, data >> 6 & 1);
    Z->end_slice();                                     /* the next request has another date */
    uint32_t bank = 0;
    switch (config.rom_board) {
    case SYS16B_5358_SMALL: case SYS16B_5358:
        for (unsigned n = 0; n < 4; ++n) if (!(data & 4u << n)) bank = n * 0x10000;
        bank += (data & 3u) * 0x4000;
        break;
    case SYS16B_5521: case SYS16B_5704: bank = (data >> 3 & 1u) * 0x20000 + (data & 7u) * 0x4000; break;
    default: bank = (data >> 3 & 1u) * 0x40000 + (data >> 4 & 1u) * 0x20000 + (data & 7u) * 0x4000; break;
    }
    sound_bank = 0x10000 + bank % size;
}
void rr_bz0_port_out(uint16_t port, uint8_t value)
{
    sound_until(Z->now());
    switch (port >> 6 & 3) {
    case 0: cps1_opm_write(opm, port & 1, value, Z->now() * 4 / 5); break;
    case 1: sample_control(value); break;
    case 2: upd7759_port_w(&upd, value); break;
    default: break;
    }
}
int rr_bz0_code_location(uint16_t address, uint32_t *offset)
{
    if (address < 0x8000) *offset = address;
    else if (address < 0xe000) *offset = sound_bank + address - 0x8000;
    else return 0;
    return *offset < config.sound_bytes;
}
uint8_t rr_bz0_fetch(uint16_t address) { return address < 0x8000 && config.sound_opcodes ? config.sound_opcodes[address] : rr_bz0_read(address); }
int rr_bz0_code_byte(uint16_t address, int m1, uint8_t *byte)
{
    if (m1 && address < 0x8000) { *byte = rr_bz0_fetch(address); return 1; }
    if (address >= 0xe000 && address < 0xf800) return 0;
    *byte = rr_bz0_read(address);
    return 1;
}
uint8_t rr_bz0_irq_acknowledge(void) { return 0xff; }

/* --- the mapper's board ------------------------------------------------------------------------------------------------------- */
static void update_level(void)
{
    unsigned level = 0;
    for (unsigned n = 1; n < 8; ++n) if (irq_held >> n & 1) level = n;
    rr_sched_set_level(&sched, 0, level);
}
static void map_cpu_reset(void *context, int held) { (void)context; rr_sched_set_reset(&sched, 0, held); }
static void map_to_sound(void *context, uint8_t data)
{
    (void)context;
    z80_until(rr_sched_now(&sched));
    sega_5195_sound_arrived(&mapper, data);
}
static void map_irq(void *context, unsigned level) { (void)context; irq_held = (uint8_t)(level ? 1u << level : 0); update_level(); }
static uint16_t map_read(void *context, uint32_t address) { (void)context; return rr_bd0_bus_read16(address); }
static void map_write(void *context, uint32_t address, uint16_t data) { (void)context; rr_bd0_bus_write16(address, data); }
static void map_sound_line(void *context, int asserted) { (void)context; Z->set_irq(asserted); }
static const sega_5195_board map_board = {NULL, map_cpu_reset, map_to_sound, map_irq, map_read, map_write, map_sound_line, NULL};

static void window(unsigned region, uint8_t read, uint8_t write, uint32_t offset, uint32_t length, uint32_t mirror, uint32_t base)
{
    windows[window_count++] = (sega_5195_window){(uint8_t)region, read, write, offset, length, mirror, base};
}
/* A ROM window ends with the ROMs; a write to any of it is lost, and never reaches the mapper's registers below (shdancer needs that on the 18). */
static void rom_window(unsigned region, uint32_t length, uint32_t mirror, uint32_t base)
{
    if (base < config.program_bytes)
        window(region, ROM, SEGA_5195_BELOW, 0, config.program_bytes - base < length ? (uint32_t)(config.program_bytes - base) : length, mirror, base);
    window(region, SEGA_5195_BELOW, SEGA_5195_NOTHING, 0, length, mirror, 0);
}
static int board_map(void)
{
    window_count = 0;
    window(7, IO, IO, 0, 0x4000, 0xffc000, 0);
    window(6, PALETTE, PALETTE, 0, 0x1000, 0xfff000, 0);
    window(5, TILE, TILE, 0, 0x10000, 0xfe0000, 0);
    window(5, TEXT, TEXT, 0x10000, 0x1000, 0xfef000, 0);
    window(4, SPRITE, SPRITE, 0, 0x800, 0xfff800, 0);
    window(3, WORK, WORK, 0, config.work_bytes, ~(config.work_bytes - 1) & 0xffffff, 0);
    switch (config.rom_board) {
    case SYS16B_5358_SMALL:
        for (unsigned n = 0; n < 3; ++n) rom_window(n, 0x20000, 0xfe0000, n * 0x10000);
        break;
    case SYS16B_5358:
        for (unsigned n = 0; n < 3; ++n) rom_window(n, 0x20000, 0xfe0000, n * 0x20000);
        break;
    case SYS16B_5521: case SYS16B_5704:
        window(2, SEGA_5195_BELOW, TILE_BANK, 0, 0x10000, 0xff0000, 0);
        rom_window(1, 0x40000, 0xfc0000, 0x40000);
        rom_window(0, 0x40000, 0xfc0000, 0);
        break;
    case SYS16B_5797:
        window(2, COMPARE_2, COMPARE_2, 0, 0x10000, 0xff0000, 0);
        window(1, MATHS, MATHS, 0, 0x4000, 0xffc000, 0);
        rom_window(0, 0x80000, 0xf80000, 0);
        break;
    default: return 0;
    }
    return sega_5195_init(&mapper, &map_board, windows, window_count);
}

/* --- the i8751 --------------------------------------------------------------------------------------------------------------------- */
/* At 8 MHz one of its machine cycles is 15 clocks of the 68000. It is only run between two runs of the 68000. */
static uint64_t mcu_clock(void) { return START + mcu.cycles * 15; }
static uint8_t mcu_read(void *context, uint16_t address)
{
    int open;
    (void)context;
    rr_sched_run_until(&sched, mcu_clock());
    if ((address & 0xff) >= 0x20) return 0xff;
    const uint8_t value = sega_5195_read(&mapper, address & 0x1f, &open);
    return open ? 0xff : value;
}
static void mcu_write(void *context, uint16_t address, uint8_t value)
{
    (void)context;
    rr_sched_run_until(&sched, mcu_clock());
    if ((address & 0xff) < 0x20) { ++counters.mapper_writes; sega_5195_write(&mapper, address & 0x1f, value); }
}
static uint8_t mcu_port_in(void *context, unsigned port) { (void)context; return port == 1 ? inputs.service : 0xff; }
/* MAME's rule, named a probable hack there (spin_68k_w): a write of port 1 holds the 68000 for 2 ms, without which Golden Axe hangs in places. */
enum { PORT_1_HOLD = 20000 };
static void mcu_port_out(void *context, unsigned port, uint8_t value)
{
    (void)context; (void)value;
    if (port != 1) return;
    rr_sched_run_until(&sched, mcu_clock());
    rr_sched_hold_until(&sched, 0, mcu_clock() + PORT_1_HOLD);
}
static const mcs51_board mcu_board = {mcu_read, mcu_write, mcu_port_in, mcu_port_out, NULL};
static void run_to(uint64_t clock)
{
    if (config.mcu) while (mcu_clock() < clock) { mcs51_step(&mcu); ++counters.mcu_instructions; }
    rr_sched_run_until(&sched, clock);
}

/* --- the 68000's bus ---------------------------------------------------------------------------------------------------------- */
static uint16_t word_at(const uint8_t *bytes) { return (uint16_t)(bytes[0] << 8 | bytes[1]); }

/* What nothing answers: the word the CPU has fetched ahead, as the ROM holds it (an encrypted one stays encrypted). */
static uint16_t open_bus(void)
{
    if (bus_recursion) return 0xffff;
    ++counters.open_bus_reads;
    bus_recursion = 1;
    const uint16_t word = rr_bd0_bus_read16(rr_bd0_ops.reg(19) & 0xfffffe);
    bus_recursion = 0;
    return word;
}
static uint16_t io_read(uint32_t offset)
{
    switch (offset >> 12 & 3) {
    case 1: return (const uint8_t[4]){inputs.service, inputs.p1, 0xff, inputs.p2}[offset >> 1 & 3];
    case 2: return offset >> 1 & 1 ? inputs.dsw1 : inputs.dsw2;
    case 3: if (config.four_players) return (const uint8_t[4]){inputs.p1, inputs.p2, inputs.p3, inputs.p4}[offset >> 1 & 3];
        return open_bus();
    default: return open_bus();
    }
}
/* A register that does not exist answers ones, as in MAME. */
static uint16_t maths_read(uint32_t offset)
{
    uint16_t value = 0xffff;
    switch (offset >> 12 & 3) {
    case 0: sega_multiplier_read(&multiplier, offset >> 1, &value); return value;
    case 1: sega_compare_timer_read(&compare[0], offset >> 1 & 15, &value); return value;
    default: return open_bus();
    }
}
static void set_tile_bank(unsigned bank, uint16_t data)
{
    if (video.bank[bank] != (data & 7)) { draw_now(); video.bank[bank] = data & 7; }
}
static void maths_write(uint32_t offset, uint16_t data, uint16_t mask)
{
    switch (offset >> 12 & 3) {
    case 0: sega_multiplier_write(&multiplier, offset >> 1, data, mask); break;
    case 1: sega_compare_timer_write(&compare[0], offset >> 1 & 15, data, mask); break;
    case 2: if (mask & 0xff) set_tile_bank(offset >> 1 & 1, data); break;
    default: break;
    }
}
static void io_write(uint32_t offset, uint16_t data)
{
    if (offset >> 12 & 3) return;
    const uint8_t flip = data >> 6 & 1, enable = data >> 5 & 1;
    if (flip != video.flip) { draw_now(); video.flip = flip; }
    if (enable != video.enable) { draw_now(); video.enable = enable; }
}

uint16_t rr_bd0_bus_read16(uint32_t address)
{
    uint32_t at;
    address &= 0xfffffe;
    switch (sega_5195_read_kind(&mapper, address, &at)) {
    case ROM: return word_at(config.program + at);
    case WORK: return word_at(work + at);
    case SPRITE: return sprite_ram[at >> 1];
    case TILE: return tile_ram[at >> 1];
    case TEXT: return text_ram[at >> 1];
    case PALETTE: return palette_ram[at >> 1];
    case IO: return io_read(at);
    case MATHS: return maths_read(at);
    case COMPARE_2: {
        uint16_t value = 0xffff;
        sega_compare_timer_read(&compare[1], at >> 1 & 15, &value);
        return value;
    }
    case SEGA_5195_MAPPER: {
        int open;
        const uint8_t low = sega_5195_read(&mapper, address >> 1, &open);
        return (uint16_t)(0xff00 | (open ? open_bus() & 0xff : low));
    }
    default: return 0xffff;
    }
}
uint8_t rr_bd0_bus_read8(uint32_t address)
{
    uint32_t at;
    address &= 0xffffff;
    const uint8_t kind = sega_5195_read_kind(&mapper, address, &at);
    if (kind == ROM) return config.program[at];
    if (kind == WORK) return work[at];
    if (kind == SEGA_5195_MAPPER && !(address & 1)) return 0xff;         /* the mapper is on the low byte only: the high one has no effect */
    return (uint8_t)(rr_bd0_bus_read16(address) >> (address & 1 ? 0 : 8));
}

/* A write of the two bytes `mask` names. */
static void write_masked(uint32_t address, uint16_t data, uint16_t mask)
{
    uint32_t at;
    uint16_t *ram;
    switch (sega_5195_write_kind(&mapper, address, &at)) {
    case WORK:
        if (mask & 0xff00) work[at & ~1u] = (uint8_t)(data >> 8);
        if (mask & 0x00ff) work[at | 1u] = (uint8_t)data;
        return;
    case SPRITE: ram = &sprite_ram[at >> 1]; break;
    case TILE: ram = &tile_ram[at >> 1]; break;
    case TEXT:
        if (at >= 0xe80) draw_now();
        ram = &text_ram[at >> 1];
        break;
    case PALETTE: ram = &palette_ram[at >> 1]; break;
    case IO: io_write(at, data); return;
    case TILE_BANK:
        if (mask & 0xff) set_tile_bank(at >> 1 & 1, data);
        return;
    case MATHS: maths_write(at, data, mask); return;
    case COMPARE_2: sega_compare_timer_write(&compare[1], at >> 1 & 15, data, mask); return;
    case SEGA_5195_MAPPER:
        if (mask & 0xff) { ++counters.mapper_writes; sega_5195_write(&mapper, address >> 1, (uint8_t)data); }
        return;
    default: return;
    }
    *ram = (uint16_t)((*ram & ~mask) | (data & mask));
}
void rr_bd0_bus_write16(uint32_t address, uint16_t value) { write_masked(address & 0xfffffe, value, 0xffff); }
void rr_bd0_bus_write8(uint32_t address, uint8_t value)
{
    /* The 68000 drives a byte on both halves of its bus. */
    write_masked(address & 0xffffff, (uint16_t)(value << 8 | value), address & 1 ? 0x00ff : 0xff00);
}

/* --- the encrypted processors ---------------------------------------------------------------------------------------------------- */
/* The image the 68000 executes now; a plain processor executes the ROM. */
static unsigned image(void) { return interrupt_state ? 1 : state; }
static const uint8_t *executed(void) { return config.images ? config.opcodes + (size_t)image() * config.program_bytes : config.program; }
uint16_t rr_bd0_fetch16(uint32_t address)
{
    uint32_t at;
    if (config.images && sega_5195_read_kind(&mapper, address & 0xfffffe, &at) == ROM) return word_at(executed() + at);
    return rr_bd0_bus_read16(address);
}
uint16_t rr_bd0_fetch_relative16(uint32_t address) { return rr_bd0_fetch16(address); }
uint8_t rr_bd0_fetch_relative8(uint32_t address)
{
    uint32_t at;
    if (config.images && sega_5195_read_kind(&mapper, address & 0xffffff, &at) == ROM) return executed()[at];
    return rr_bd0_bus_read8(address);
}
/* MAME's fd1094.cpp: CMPI.L #xxyyFFFF,D0 is the command. xx 0: state yy; 1: the same, and out of the interrupt state; 2: in; 3: out. */
void rr_bd0_state_compare(unsigned value, unsigned reg)
{
    if (config.images < 2 || reg || (value & 0xffff) != 0xffff) return;
    const unsigned command = value >> 24, asked = value >> 16 & 0xff;
    if (command == 2 || command == 3) { interrupt_state = command == 2; return; }
    if (command > 3) return;
    for (unsigned n = 0; n < config.images; ++n)
        if (config.states[2 * n] && config.states[2 * n + 1] == asked) { state = (uint8_t)n; if (command) interrupt_state = 0; return; }
    ++counters.unknown_states;
}
void rr_bd0_state_rte(void) { interrupt_state = 0; }
void rr_bd0_state_reset(void) { state = interrupt_state = 0; }

int rr_bd0_code_location(uint32_t address, RrBoardCode *code)
{
    uint32_t at, next;
    address &= 0xfffffe;
    const uint8_t kind = sega_5195_read_kind(&mapper, address, &at);
    if (kind != ROM && kind != WORK) return 0;
    const uint32_t page = 1u << SEGA_5195_PAGE_BITS, left = page - (address & (page - 1));
    code->available = left;
    if (left < 16 && sega_5195_read_kind(&mapper, address + left, &next) == kind && next == at + left) code->available += page;
    code->offset = at;
    if (kind == WORK) { code->region = REGION_WORK; code->bytes = work + at; return 1; }
    /* The first four words of an image were read as the reset vectors, by another rule than instructions. */
    if (config.images > 1 && at < 8) return 0;
    code->region = config.images && image() ? REGION_IMAGE + image() - 1 : REGION_ROM;
    code->bytes = executed() + at;
    return 1;
}
int rr_bd0_live_word(uint32_t address, uint16_t *word)
{
    uint32_t at;
    const uint8_t kind = sega_5195_read_kind(&mapper, address & 0xfffffe, &at);
    switch (kind) {
    case ROM: *word = word_at(executed() + at); return 1;
    case WORK: *word = word_at(work + at); return 1;
    case SPRITE: *word = sprite_ram[at >> 1]; return 1;
    case TILE: *word = tile_ram[at >> 1]; return 1;
    case TEXT: *word = text_ram[at >> 1]; return 1;
    case PALETTE: *word = palette_ram[at >> 1]; return 1;
    default: return 0;
    }
}
int rr_bd0_int_ack(int level)
{
    irq_held &= (uint8_t)~(1u << level);
    update_level();
    interrupt_state = config.images > 1;
    rr_sched_autovector_wait(&sched, 0);
    return RR_BOARD_AUTOVECTOR;
}
void rr_bd0_note_interpreted(uint32_t pc) { if (observing) rr_board_observe(&seen, pc, rr_bd0_code_location, rr_bd0_live_word); }
void rr_bd0_reset_instruction(void) {}                  /* nothing is wired to the pin in MAME's board */

/* --- the machine --------------------------------------------------------------------------------------------------------------- */
int sys16b_init(const sys16b_config *given)
{
    config = *given;
    if (!config.program || !config.program_bytes || config.program_bytes & 0xfff || !config.sound || !config.sound_bytes || !config.tiles || !config.sprites ||
        (config.work_bytes != 0x4000 && config.work_bytes != WORK_LIMIT)) return 0;
    if ((config.images && !config.opcodes) || (config.images > 1 && !config.states) || (config.sound_opcodes && config.sound_bytes < 0x8000)) return 0;
    if (!board_map()) return 0;
    video.tiles = config.tiles; video.tile_bytes = config.tile_bytes;
    video.sprites = config.sprites; video.sprite_bytes = config.sprite_bytes;
    video.tile_ram = tile_ram; video.text_ram = text_ram; video.sprite_ram = sprite_ram; video.sprite_words = 0x400;
    video.alternate = config.alternate_tiles; video.banks = 2; video.sprite_colors = 0x400;
    if (!opm && !(opm = cps1_opm_create(NULL, NULL))) return 0;
    opm_bytes = cps1_opm_save(opm, NULL, 0);
    if (opm_bytes > OPM_STATE_LIMIT) return 0;
    sys16b_power_on();
    return 1;
}

void sys16b_power_on(void)
{
    const RrBoardCpuOps *const cpus[1] = {&rr_bd0_ops};
    rr_observed_init(&seen, seen_rows, OBSERVED_ROWS);
    rr_sched_init(&sched, cpus, 1, NULL);
    rr_sched_run_until(&sched, RELEASE);
    Z->init();
    line_count = samples_made = 0;
    memset(work, 0, sizeof work); memset(sound_ram, 0, sizeof sound_ram);
    memset(tile_ram, 0, sizeof tile_ram); memset(text_ram, 0, sizeof text_ram);
    memset(sprite_ram, 0, sizeof sprite_ram); memset(palette_ram, 0, sizeof palette_ram);
    memset(&counters, 0, sizeof counters);
    analogue_reset();
    upd7759_init(&upd, NULL, 0);
    sega16_video_init(&video);
    if (config.mcu) mcs51_init(&mcu, &mcu_board, config.mcu);
    sega_multiplier_init(&multiplier);
    for (int n = 0; n < 2; ++n) sega_compare_timer_init(&compare[n], NULL, NULL, NULL);
    drawn = SYS16B_HEIGHT;
    sys16b_reset();
}

void sys16b_reset(void)
{
    /* The sprite ROM sockets of the 171-5358, through its bank bits (MAME's list); the other boards count straight. */
    static const uint8_t sockets[16] = {0, 255, 255, 255, 255, 255, 255, 3, 255, 255, 255, 2, 255, 1, 0, 255};
    irq_held = 0;
    update_level();
    sega_5195_reset(&mapper);
    Z->reset();
    cps1_opm_reset(opm);
    for (unsigned n = 0; n < 16; ++n)
        video.sprite_bank[n] = config.rom_board == SYS16B_5358 || config.rom_board == SYS16B_5358_SMALL ? sockets[n] : (uint8_t)n;
    if (config.mcu) { mcs51_reset(&mcu); mcs51_set_int(&mcu, 0, 1); }       /* the machine starts in the vertical blank */
    sound_bank = 0x10000;
    last_drq = 0;
}

void sys16b_run_frame(const sys16b_inputs *given)
{
    inputs = *given;
    sample_count = 0;
    for (;;) {
        /* The next line of interest: 0 (nothing drawn), 224 (the vertical blank), 261 (the scrolls are taken). */
        const unsigned line = (unsigned)((line_count + SYS16B_HEIGHT) % 262);
        const unsigned next = line < 224 ? 224 : line < 261 ? 261 : 262;
        line_count += next - line;
        const uint64_t clock = line_clock(line_count);
        run_to(clock);
        if (next == 262) { drawn = 0; if (config.mcu) mcs51_set_int(&mcu, 0, 0); }
        else if (next == 261) sega16_latch(&video);
        else {
            draw_to(SYS16B_HEIGHT - 1);
            z80_until(clock);
            if (config.mcu) mcs51_set_int(&mcu, 0, 1); else { irq_held |= 1u << 4; update_level(); }
            break;
        }
    }
    sys16b_color(&video.pixels[0][0], frame);
    ++counters.frames;
}
void sys16b_color(const uint16_t *numbers, uint32_t *pixels)
{
    static uint32_t colors[2 * SEGA16_COLORS];
    sega16_palette(palette_ram, SEGA16_COLORS, colors);
    for (unsigned n = 0; n < SYS16B_HEIGHT * SYS16B_WIDTH; ++n) pixels[n] = numbers[n] < 2 * SEGA16_COLORS ? colors[numbers[n]] : 0;     /* ffff: the display is off */
}
const uint16_t *sys16b_numbers(void) { return &video.pixels[0][0]; }

const uint32_t *sys16b_frame(void) { return frame; }
const int16_t *sys16b_samples(unsigned *count) { *count = sample_count; return samples; }
const uint8_t *sys16b_work_ram(uint32_t *bytes) { *bytes = config.work_bytes; return work; }
void sys16b_set_work_ram(const uint8_t *bytes) { memcpy(work, bytes, config.work_bytes); }
void sys16b_observe(int on) { observing = on; *Z->observe = on; }
void sys16b_force_reference(int on) { *rr_bd0_ops.force_reference = on; *Z->force_reference = on; }
uint32_t sys16b_video_crc(uint32_t (*crc)(uint32_t value, const void *data, size_t bytes))
{
    return crc(crc(crc(crc(0, tile_ram, sizeof tile_ram), text_ram, sizeof text_ram), sprite_ram, sizeof sprite_ram), palette_ram, sizeof palette_ram);
}
void sys16b_write_observed(FILE *file)
{
    fputs("{\"m68k\":", file); rr_observed_write(&seen, file);
    fputs(",\"z80\":{", file); Z->report_seen(file); fputs("}}\n", file);
}
void sys16b_get_counters(sys16b_counters *out)
{
    *out = counters;
    out->native_68k = *rr_bd0_ops.native_instructions; out->interpreted_68k = *rr_bd0_ops.interpreted_instructions;
    out->native_z80 = *Z->native_instructions; out->interpreted_z80 = *Z->interpreted_instructions;
    out->pc = rr_bd0_ops.reg(19); out->z80_pc = Z->reg(7);
    out->mcu_pc = mcu.pc;
}

/* --- state --------------------------------------------------------------------------------------------------------------------- */
#define STATE_MAGIC "RS16B003"
#define STATE_HEAD 48u
#define MATHS_BYTES (SEGA_MULTIPLIER_STATE_BYTES + 2 * SEGA_COMPARE_TIMER_STATE_BYTES)
static size_t fixed_bytes(void)
{
    return STATE_HEAD + config.work_bytes + sizeof sound_ram + sizeof tile_ram + sizeof text_ram + sizeof sprite_ram + sizeof palette_ram +
           SEGA_5195_STATE_BYTES + SEGA16_VIDEO_STATE_BYTES + MATHS_BYTES + MCS51_STATE_BYTES + UPD7759_STATE_BYTES + RR_BOARD_Z80_STATE_BYTES + FILTERS * 16;
}
size_t sys16b_state_bytes(void) { return fixed_bytes() + rr_sched_state_bytes(&sched) + opm_bytes; }

sys16b_state_parts sys16b_state_layout(void)
{
    const size_t ram = config.work_bytes + sizeof sound_ram + sizeof tile_ram + sizeof text_ram + sizeof sprite_ram + sizeof palette_ram;
    return (sys16b_state_parts){STATE_HEAD, ram, fixed_bytes() - FILTERS * 16, FILTERS * 16};
}

static uint8_t *put(uint8_t *at, uint64_t value, unsigned bytes) { for (unsigned n = 0; n < bytes; ++n) *at++ = (uint8_t)(value >> (8 * n)); return at; }
static uint64_t take(const uint8_t **at, unsigned bytes) { uint64_t value = 0; for (unsigned n = 0; n < bytes; ++n) value |= (uint64_t)*(*at)++ << (8 * n); return value; }
static uint8_t *put_words(uint8_t *at, const uint16_t *words, size_t count) { for (size_t n = 0; n < count; ++n) at = put(at, words[n], 2); return at; }
static void take_words(const uint8_t **at, uint16_t *words, size_t count) { for (size_t n = 0; n < count; ++n) words[n] = (uint16_t)take(at, 2); }

void sys16b_state_save(uint8_t *block)
{
    memset(block, 0, STATE_HEAD);
    memcpy(block, STATE_MAGIC, 8);
    uint8_t *p = put(block + 8, sys16b_state_bytes(), 8);
    p = put(p, line_count, 8); p = put(p, samples_made, 8); p = put(p, sound_bank, 4); p = put(p, (uint32_t)drawn, 4);
    *p++ = irq_held; *p++ = last_drq; *p++ = state; *p++ = interrupt_state;
    p = block + STATE_HEAD;
    memcpy(p, work, config.work_bytes); p += config.work_bytes;
    memcpy(p, sound_ram, sizeof sound_ram); p += sizeof sound_ram;
    p = put_words(p, tile_ram, 0x8000); p = put_words(p, text_ram, 0x800); p = put_words(p, sprite_ram, 0x400); p = put_words(p, palette_ram, 0x800);
    sega_5195_state_get(&mapper, p); p += SEGA_5195_STATE_BYTES;
    sega16_video_state_get(&video, p); p += SEGA16_VIDEO_STATE_BYTES;
    sega_multiplier_state_get(&multiplier, p); p += SEGA_MULTIPLIER_STATE_BYTES;
    for (int n = 0; n < 2; ++n) { sega_compare_timer_state_get(&compare[n], p); p += SEGA_COMPARE_TIMER_STATE_BYTES; }
    mcs51_state_get(&mcu, p); p += MCS51_STATE_BYTES;
    upd7759_state_get(&upd, p); p += UPD7759_STATE_BYTES;
    Z->state_get(p); p += RR_BOARD_Z80_STATE_BYTES;
    for (unsigned n = 0; n < FILTERS; ++n) {
        uint64_t bits[2];
        memcpy(&bits[0], &stage[n].z1, 8); memcpy(&bits[1], &stage[n].z2, 8);
        p = put(put(p, bits[0], 8), bits[1], 8);
    }
    rr_sched_state_save(&sched, p); p += rr_sched_state_bytes(&sched);
    cps1_opm_save(opm, p, opm_bytes);
}

/* The parts that can refuse are checked before anything is written: the chips on copies, the CPUs first. A refusal after the CPUs is put back. */
int sys16b_state_load(const uint8_t *block, size_t size)
{
    const uint8_t *p = block + 8;
    if (size != sys16b_state_bytes() || memcmp(block, STATE_MAGIC, 8) || take(&p, 8) != size) return 0;
    const uint64_t lines = take(&p, 8), made = take(&p, 8);
    const uint32_t bank = (uint32_t)take(&p, 4), next_line = (uint32_t)take(&p, 4);
    const uint8_t held = *p++, drq = *p++, chosen = *p++, interrupts = *p++;
    if (chosen >= (config.images ? config.images : 1) || interrupts > (config.images > 1)) return 0;
    if (bank < 0x10000 || (config.sound_bytes > 0x10000 && bank >= config.sound_bytes) || next_line > 262 || drq > 1) return 0;
    const uint8_t *chips = block + STATE_HEAD + config.work_bytes + sizeof sound_ram + sizeof tile_ram + sizeof text_ram + sizeof sprite_ram + sizeof palette_ram;
    const uint8_t *map_block = chips, *video_block = map_block + SEGA_5195_STATE_BYTES, *maths_block = video_block + SEGA16_VIDEO_STATE_BYTES, *mcu_block = maths_block + MATHS_BYTES, *upd_block = mcu_block + MCS51_STATE_BYTES;
    const uint8_t *z80_block = upd_block + UPD7759_STATE_BYTES, *filter_block = z80_block + RR_BOARD_Z80_STATE_BYTES;
    const uint8_t *sched_block = filter_block + FILTERS * 16;
    uint8_t old_z80[RR_BOARD_Z80_STATE_BYTES], old_map[SEGA_5195_STATE_BYTES], old_video[SEGA16_VIDEO_STATE_BYTES];
    upd7759 chip = upd;
    mcs51 controller = mcu;
    Z->state_get(old_z80); sega_5195_state_get(&mapper, old_map); sega16_video_state_get(&video, old_video);
    sega_compare_timer timers[2] = {compare[0], compare[1]};
    for (int n = 0; n < 2; ++n)
        if (!sega_compare_timer_state_set(&timers[n], maths_block + SEGA_MULTIPLIER_STATE_BYTES + n * SEGA_COMPARE_TIMER_STATE_BYTES)) return 0;
    if (!upd7759_state_set(&chip, upd_block) || !mcs51_state_set(&controller, mcu_block) || !Z->state_set(z80_block)) return 0;
    if (!sega_5195_state_set(&mapper, map_block) || !sega16_video_state_set(&video, video_block) ||
        !rr_sched_state_load(&sched, sched_block, rr_sched_state_bytes(&sched))) {
        Z->state_set(old_z80); sega_5195_state_set(&mapper, old_map); sega16_video_state_set(&video, old_video);
        return 0;
    }
    cps1_opm_load(opm, sched_block + rr_sched_state_bytes(&sched), opm_bytes);
    for (unsigned n = 0; n < FILTERS; ++n) {
        uint64_t bits[2];
        bits[0] = take(&filter_block, 8); bits[1] = take(&filter_block, 8);
        memcpy(&stage[n].z1, &bits[0], 8); memcpy(&stage[n].z2, &bits[1], 8);
    }
    sega_multiplier_state_set(&multiplier, maths_block);
    compare[0] = timers[0]; compare[1] = timers[1];
    upd = chip; mcu = controller;
    line_count = lines; samples_made = made; sound_bank = bank; drawn = (int)next_line; irq_held = held; last_drq = drq; state = chosen; interrupt_state = interrupts;
    p = block + STATE_HEAD;
    memcpy(work, p, config.work_bytes); p += config.work_bytes;
    memcpy(sound_ram, p, sizeof sound_ram); p += sizeof sound_ram;
    take_words(&p, tile_ram, 0x8000); take_words(&p, text_ram, 0x800); take_words(&p, sprite_ram, 0x400); take_words(&p, palette_ram, 0x800);
    return 1;
}
