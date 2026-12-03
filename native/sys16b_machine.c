/* license:BSD-3-Clause
 * copyright-holders:Aaron Giles
 * The System 16B board, adapted to C from MAME's src/mame/sega/segas16b.cpp at 61a222977fd29f22ce11fbea3f7c290fd7ced091; see sys16_machine.h. */
#include "cps1_opm.h"
#include "sega_math.h"
#include "upd7759.h"
#define OPM_STATE_BYTES 4096u
#define FILTERS 6
#define BOARD_FILTER_BYTES (FILTERS * 16u)
#define BOARD_STATE_BYTES (32u + SEGA_5195_STATE_BYTES + SEGA_MULTIPLIER_STATE_BYTES + 2 * SEGA_COMPARE_TIMER_STATE_BYTES + UPD7759_STATE_BYTES + OPM_STATE_BYTES + BOARD_FILTER_BYTES)
#include "sys16_core.inc"

enum { IO = FIRST_DEVICE, TILE_BANK, MATHS, COMPARE_2 };
static sega_315_5195 mapper;
static sega_5195_window windows[16];
static unsigned window_count;
static sega_multiplier multiplier;                      /* the 171-5797 only, with two compare timers nothing is wired to */
static sega_compare_timer compare[2];
static upd7759 upd;
static cps1_opm *opm;
static size_t opm_bytes;
static uint32_t sound_bank;                             /* offset in the Z80's region */
static uint64_t samples_made;                           /* YM2151 samples since power-on */
static uint8_t last_drq;

/* --- time -------------------------------------------------------------------------------------------------------------------- */
/* The 68000 clock of the start of a line: 400 pixels at 6,293,700 Hz, in clocks of 10 MHz, rounded up from the exact value. */
static uint64_t line_clock(uint64_t line) { return START + (line * 400 * 100000 + 62936) / 62937; }
static int beam(uint64_t clock) { return (int)(((clock < START ? 0 : clock - START) * 62937 / 100000 / 400 + SYS16_HEIGHT) % 262); }

/* --- the analogue stage ---------------------------------------------------------------------------------------------------------- */
/* From the parts of the board as MAME's nl_segas16b.cpp lists them (license:CC0-1.0, copyright-holders:Couriersud), as linear filters at the sample rate (bilinear). The
 * operational amplifiers are taken as ideal; their supply limits, the 390 ohm and 1500 pF of the YM3012 (272 kHz) and the last 10 uF (0.2 Hz) are left out. */
typedef struct { double b0, b1, b2, a1, a2, z1, z2; } filter;
enum { SPEECH_1, SPEECH_2, SPEECH_IN, FM_IN, MIX, OUTPUT };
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
    const double k = 2.0 * SYS16_SAMPLE_HZ * rc, a = 1.0 / (1.0 + k);
    return high ? (filter){k * a, -k * a, 0, (1.0 - k) * a, 0, 0, 0} : (filter){a, a, 0, (1.0 - k) * a, 0, 0, 0};
}
/* A unity gain Sallen and Key low pass: r1, r2, the capacitor to the output and the one to ground. */
static filter second_order(double r1, double r2, double to_output, double to_ground)
{
    const double k = 2.0 * SYS16_SAMPLE_HZ, s1 = to_ground * (r1 + r2) * k, s2 = r1 * r2 * to_output * to_ground * k * k, a = 1.0 / (1.0 + s1 + s2);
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
        if (sample_count < SYS16_MAX_SAMPLES) samples[sample_count++] = (int16_t)mono;
    }
    upd_until(z);
}
/* The Z80 up to a 68000 clock, stopped at each change of the uPD7759 so that its request is seen at the next instruction. */
static void sound_to(uint64_t clock_68k)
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
static void map_cpu_reset(void *context, int held) { (void)context; rr_sched_set_reset(&sched, 0, held); }
static void map_to_sound(void *context, uint8_t data)
{
    (void)context;
    sound_to(rr_sched_now(&sched));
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

static uint8_t read_kind(uint32_t address, uint32_t *offset) { return sega_5195_read_kind(&mapper, address, offset); }
static uint8_t write_kind(uint32_t address, uint32_t *offset) { return sega_5195_write_kind(&mapper, address, offset); }

/* --- the devices of the 68000's bus -------------------------------------------------------------------------------------------- */
static uint16_t io_read(uint32_t offset)
{
    switch (offset >> 12 & 3) {
    case 1: return (const uint8_t[4]){inputs.service, inputs.p1, inputs.p5, inputs.p2}[offset >> 1 & 3];
    case 2: return offset >> 1 & 1 ? inputs.dsw1 : inputs.dsw2;
    case 3: if (config.four_players) return (const uint8_t[4]){inputs.p1, inputs.p2, inputs.p3, inputs.p4}[offset >> 1 & 3];
        if (config.balls) return inputs.ball[offset >> 3 & 1][offset >> 2 & 1];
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

static uint16_t device_read(uint8_t kind, uint32_t at, uint32_t address)
{
    switch (kind) {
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
static void device_write(uint8_t kind, uint32_t at, uint32_t address, uint16_t data, uint16_t mask)
{
    switch (kind) {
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
}

/* --- the i8751 --------------------------------------------------------------------------------------------------------------------- */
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
static const mcs51_board mcu_board = {mcu_read, mcu_write, mcu_port_in, mcu_port_out, NULL, NULL};
static void run_to(uint64_t clock)
{
    if (config.mcu) while (mcu_clock() < clock) { mcs51_step(&mcu); ++counters.mcu_instructions; }
    rr_sched_run_until(&sched, clock);
}

/* An FD1089 reads a ROM by a rule that has the address's bits 16 to 23 in it, and the images were made for one place of each ROM (sys16_board.py: the second ROMs of the
 * 171-5704 at 80000, every other one at its offset). A game that maps one elsewhere is said, as a state without an image is: the conversion refuses it. The lowest place of a
 * ROM is looked at, as MAME does; its mirrors in the same window are not. */
static void look_at_the_map(void)
{
    static uint64_t looked;
    uint8_t found[32] = {0};
    if (looked == counters.mapper_writes) return;
    looked = counters.mapper_writes;
    for (uint32_t page = 0; page < 256; ++page) {
        uint32_t at;
        if (read_kind(page << 16, &at) != ROM || at >> 16 >= sizeof found || found[at >> 16]) continue;
        found[at >> 16] = 1;
        if (page != (at >> 16) + (config.rom_board == SYS16B_5704 && at >= 0x40000 ? 4 : 0)) ++encrypted.unknown;
    }
}
static void vblank(int starts)
{
    if (starts && config.images == 1) look_at_the_map();
    if (config.mcu) mcs51_set_int(&mcu, 0, starts);
    else if (starts) { irq_held |= 1u << 4; update_level(); }
}

/* --- the board ------------------------------------------------------------------------------------------------------------------ */
static int board_init(void)
{
    if (!board_map()) return 0;
    if (!opm && !(opm = cps1_opm_create(NULL, NULL))) return 0;
    opm_bytes = cps1_opm_save(opm, NULL, 0);
    return opm_bytes <= OPM_STATE_BYTES;
}
static void board_power_on(void)
{
    samples_made = 0;
    analogue_reset();
    upd7759_init(&upd, NULL, 0);
    if (config.mcu) mcs51_init(&mcu, &mcu_board, config.mcu);
    sega_multiplier_init(&multiplier);
    for (int n = 0; n < 2; ++n) sega_compare_timer_init(&compare[n], NULL, NULL, NULL);
}
static void board_reset(void)
{
    /* The sprite ROM sockets of the 171-5358, through its bank bits (MAME's list); the other boards count straight. */
    static const uint8_t sockets[16] = {0, 255, 255, 255, 255, 255, 255, 3, 255, 255, 255, 2, 255, 1, 0, 255};
    sega_5195_reset(&mapper);
    Z->reset();
    cps1_opm_reset(opm);
    for (unsigned n = 0; n < 16; ++n)
        video.sprite_bank[n] = config.rom_board == SYS16B_5358 || config.rom_board == SYS16B_5358_SMALL ? sockets[n] : (uint8_t)n;
    if (config.mcu) { mcs51_reset(&mcu); mcs51_set_int(&mcu, 0, 1); }       /* the machine starts in the vertical blank */
    sound_bank = 0x10000;
    last_drq = 0;
}

static void board_state_get(uint8_t *block)
{
    memset(block, 0, BOARD_STATE_BYTES);
    put(put(put(block, samples_made, 8), sound_bank, 4), last_drq, 1);
    uint8_t *p = block + 32;
    sega_5195_state_get(&mapper, p); p += SEGA_5195_STATE_BYTES;
    sega_multiplier_state_get(&multiplier, p); p += SEGA_MULTIPLIER_STATE_BYTES;
    for (int n = 0; n < 2; ++n) { sega_compare_timer_state_get(&compare[n], p); p += SEGA_COMPARE_TIMER_STATE_BYTES; }
    upd7759_state_get(&upd, p); p += UPD7759_STATE_BYTES;
    cps1_opm_save(opm, p, opm_bytes); p += OPM_STATE_BYTES;
    for (unsigned n = 0; n < FILTERS; ++n) {
        uint64_t bits[2];
        memcpy(&bits[0], &stage[n].z1, 8); memcpy(&bits[1], &stage[n].z2, 8);
        p = put(put(p, bits[0], 8), bits[1], 8);
    }
}
static int board_state_load(const uint8_t *block, int apply)
{
    const uint8_t *p = block;
    const uint64_t made = take(&p, 8);
    const uint32_t bank = (uint32_t)take(&p, 4);
    const uint8_t drq = *p;
    sega_315_5195 map = mapper;
    sega_compare_timer timers[2] = {compare[0], compare[1]};
    upd7759 chip = upd;
    if (bank < 0x10000 || (config.sound_bytes > 0x10000 && bank >= config.sound_bytes) || drq > 1) return 0;
    p = block + 32;
    if (!sega_5195_state_set(&map, p)) return 0;
    p += SEGA_5195_STATE_BYTES;
    const uint8_t *maths = p;
    p += SEGA_MULTIPLIER_STATE_BYTES;
    for (int n = 0; n < 2; ++n, p += SEGA_COMPARE_TIMER_STATE_BYTES) if (!sega_compare_timer_state_set(&timers[n], p)) return 0;
    if (!upd7759_state_set(&chip, p)) return 0;
    p += UPD7759_STATE_BYTES;
    if (!apply) return 1;
    mapper = map; compare[0] = timers[0]; compare[1] = timers[1]; upd = chip;
    sega_multiplier_state_set(&multiplier, maths);
    cps1_opm_load(opm, p, opm_bytes); p += OPM_STATE_BYTES;
    for (unsigned n = 0; n < FILTERS; ++n) {
        uint64_t bits[2];
        bits[0] = take(&p, 8); bits[1] = take(&p, 8);
        memcpy(&stage[n].z1, &bits[0], 8); memcpy(&stage[n].z2, &bits[1], 8);
    }
    samples_made = made; sound_bank = bank; last_drq = drq;
    return 1;
}
static int board_state_check(const uint8_t *block) { return board_state_load(block, 0); }
static void board_state_set(const uint8_t *block) { board_state_load(block, 1); }
