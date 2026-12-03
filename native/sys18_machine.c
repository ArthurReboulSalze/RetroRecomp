/* license:BSD-3-Clause
 * copyright-holders:Aaron Giles
 * The System 18 board, adapted to C from MAME's src/mame/sega/segas18.cpp and segas18_v.cpp at 61a222977fd29f22ce11fbea3f7c290fd7ced091; see sys16_machine.h.
 *
 * The 315-5195 mapper and the 16B's tilemaps and sprites with eight tile banks, a 315-5296 for the controls, a Mega Drive VDP whose picture goes between the layers, a Z80
 * at 8 MHz with two YM3438 and an RF5C68. Moonwalker adds an i8751 the sound side can interrupt: the three processors then take turns, instruction of the i8751 by
 * instruction. */
#include "rf5c68.h"
#include "sega_io_5296.h"
#include "sega_vdp18.h"
#include "ym_opn.h"
#define OPN_STATE_BYTES 4096u
#define BOARD_FILTER_BYTES 0u
#define BOARD_STATE_BYTES (128u + SEGA_5195_STATE_BYTES + SEGA_IO_5296_STATE_BYTES + SEGA_VDP18_STATE_BYTES + RF5C68_STATE_BYTES + 2 * OPN_STATE_BYTES)
#define EVERY_LINE 1
#include "sys16_core.inc"

enum { IO = FIRST_DEVICE, VDP, ROM_BANKS };
enum { BOARD_SHADOW, BOARD_5874, BOARD_5987, BOARD_7525 };      /* config.rom_board here, sys16_board.py */
static sega_315_5195 mapper;
static sega_5195_window windows[16];
static unsigned window_count;
static sega_io_5296 io;
static sega_vdp18 vdp;
static uint8_t vdp_enable, vdp_mixing, sound_bank;
static ym_opn *opn[2];
static size_t opn_bytes;
static ym_opn_timers timers[2];
static uint64_t opn_clock;                              /* the Z80's clock, also the YM3438s' */
static rf5c68 pcm;
static int32_t pcm_last[2];                             /* the last two samples, both sides together */
static uint64_t samples_made, pcm_made;

/* --- time -------------------------------------------------------------------------------------------------------------------- */
/* 57.23 frames of 262 lines a second, measured on a board according to MAME, in clocks of 10 MHz, rounded up from the exact value. */
static uint64_t line_clock(uint64_t line) { return START + (line * 500000000ull + 749712) / 749713; }
static uint64_t lines_at(uint64_t clock) { return (clock < START ? 0 : clock - START) * 749713 / 500000000ull; }
static int beam(uint64_t clock) { return (int)((lines_at(clock) + SYS16_HEIGHT) % 262); }
static unsigned across(uint64_t clock)                  /* of the 480 places MAME counts in a line */
{
    const uint64_t start = line_clock(lines_at(clock));
    return clock <= start ? 0 : (unsigned)((clock - start) * 480 * 749713 / 500000000ull);
}

/* --- sound ------------------------------------------------------------------------------------------------------------------- */
/* One output sample is the YM3438s', 144 clocks of 8 MHz; the RF5C68 (10 MHz / 384) is read between its last two samples. */
static void pcm_until(uint64_t count)
{
    for (; pcm_made < count; ++pcm_made) {
        int32_t left, right;
        rf5c68_generate(&pcm, &left, &right);
        pcm_last[0] = pcm_last[1];
        pcm_last[1] = left + right;
    }
}
static void sound_until(uint64_t z)
{
    while ((samples_made + 1) * 144 <= z) {
        int32_t a[2], b[2];
        ++samples_made;
        const uint64_t place = (samples_made * 144 * 5 / 4 << 16) / 384;
        pcm_until(place >> 16);
        ym_opn_generate(opn[0], &a[0], &a[1]);
        ym_opn_generate(opn[1], &b[0], &b[1]);
        const int32_t between = pcm_last[0] + (int32_t)(((int64_t)(pcm_last[1] - pcm_last[0]) * (int64_t)(place & 0xffff)) >> 16);
        const int32_t value = (2 * (a[0] + a[1] + b[0] + b[1])) / 5 + between;
        if (sample_count < SYS16_MAX_SAMPLES) samples[sample_count++] = (int16_t)(value > 32767 ? 32767 : value < -32768 ? -32768 : value);
    }
}
static void pcm_now(void) { sound_until(Z->now()); pcm_until(Z->now() * 5 / 4 / 384); }
static void sound_to(uint64_t clock)
{
    const uint64_t target = clock < START ? 0 : (clock - START) * 4 / 5;
    while (Z->now() < target) {
        uint64_t stop = target;
        for (int chip = 0; chip < 2; ++chip)
            for (int n = 0; n < 2; ++n) if (timers[chip].running[n] && timers[chip].due[n] < stop) stop = timers[chip].due[n];
        if (stop > Z->now()) Z->run_until(stop);
        sound_until(Z->now());
        for (int chip = 0; chip < 2; ++chip) { opn_clock = Z->now(); ym_opn_timers_run(&timers[chip], opn[chip], Z->now(), &opn_clock); }
    }
    sound_until(Z->now());
}
static void opn_irq(void *context, int asserted) { if (context == &opn[0]) Z->set_irq(asserted); }       /* the second chip's line goes nowhere */
static void opn_set_timer(void *context, unsigned which, int32_t clocks)
{
    ym_opn_timers_set(&timers[context == &opn[1]], which, clocks, opn_clock);
    Z->end_slice();
}

uint8_t rr_bz0_read(uint16_t address)
{
    if (address < 0xc000) {
        const size_t at = address < 0xa000 ? address : (size_t)sound_bank * 0x2000 + address - 0xa000;
        return at < config.sound_bytes ? config.sound[at] : 0xff;
    }
    if (address >= 0xe000) return sound_ram[address & 0x1fff];
    if (address < 0xd000) return 0xff;
    pcm_now();
    return rf5c68_memory_read(&pcm, address & 0xfff);
}
void rr_bz0_write(uint16_t address, uint8_t value)
{
    if (address >= 0xe000) { sound_ram[address & 0x1fff] = value; return; }
    if (address < 0xc000) return;
    if (address >= 0xd000) { pcm_now(); rf5c68_memory_write(&pcm, address & 0xfff, value); }
    else if ((address & 15) <= 8) { pcm_now(); rf5c68_write(&pcm, address & 15, value); }
}
uint8_t rr_bz0_port_in(uint16_t port)
{
    port &= 0xff;
    sound_until(Z->now());
    opn_clock = Z->now();
    if (port >= 0x80 && port < 0xa0) return ym_opn_read(opn[port >> 4 & 1], port & 3, opn_clock);
    return port >= 0xc0 && port < 0xe0 ? sega_5195_sound_read(&mapper) : 0xff;
}
void rr_bz0_port_out(uint16_t port, uint8_t value)
{
    port &= 0xff;
    sound_until(Z->now());
    opn_clock = Z->now();
    if (port >= 0x80 && port < 0xa0) ym_opn_write(opn[port >> 4 & 1], port & 3, value, opn_clock);
    else if (port >= 0xa0 && port < 0xc0) sound_bank = value;
    else if (port >= 0xc0 && port < 0xe0) sega_5195_sound_written(&mapper, value);
}
int rr_bz0_code_location(uint16_t address, uint32_t *offset)
{
    if (address >= 0xc000) return 0;
    *offset = address < 0xa000 ? address : sound_bank * 0x2000u + address - 0xa000;
    return *offset < config.sound_bytes;
}
uint8_t rr_bz0_fetch(uint16_t address) { return rr_bz0_read(address); }
int rr_bz0_code_byte(uint16_t address, int m1, uint8_t *byte)
{
    (void)m1;
    if (address >= 0xc000 && address < 0xe000) return 0;
    *byte = rr_bz0_read(address);
    return 1;
}
uint8_t rr_bz0_irq_acknowledge(void) { return 0xff; }

/* --- the mapper ---------------------------------------------------------------------------------------------------------------- */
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
static int nmi_line;
static void map_sound_line(void *context, int asserted)
{
    (void)context;
    if (asserted && !nmi_line) Z->pulse_nmi();
    nmi_line = asserted;
}
static void map_mcu_line(void *context, int asserted) { (void)context; if (config.mcu) mcs51_set_int(&mcu, 1, asserted); }
static const sega_5195_board map_board = {NULL, map_cpu_reset, map_to_sound, map_irq, map_read, map_write, map_sound_line, map_mcu_line};

static void window(unsigned region, uint8_t read, uint8_t write, uint32_t offset, uint32_t length, uint32_t mirror, uint32_t base)
{
    windows[window_count++] = (sega_5195_window){(uint8_t)region, read, write, offset, length, mirror, base};
}
/* A ROM window ends with the ROMs; a write to any of it goes nowhere or to the bank registers, and never to the mapper's registers below (shdancer needs that). */
static void rom_window(unsigned region, uint32_t length, uint32_t base, uint8_t write)
{
    const uint32_t mirror = ~(length - 1) & 0xffffff;
    if (base < config.program_bytes)
        window(region, ROM, SEGA_5195_BELOW, 0, config.program_bytes - base < length ? (uint32_t)(config.program_bytes - base) : length, mirror, base);
    window(region, SEGA_5195_BELOW, write, 0, length, mirror, 0);
}
static int board_map(void)
{
    const uint32_t size = config.program_bytes <= 0x100000 ? 0x80000 : 0x100000;
    window_count = 0;
    window(7, IO, IO, 0, 0x4000, 0xffc000, 0);
    window(6, PALETTE, PALETTE, 0, 0x1000, 0xfff000, 0);
    window(5, TILE, TILE, 0, 0x10000, 0xfe0000, 0);
    window(5, TEXT, TEXT, 0x10000, 0x1000, 0xfef000, 0);
    window(4, SPRITE, SPRITE, 0, 0x800, 0xfff800, 0);
    window(3, WORK, WORK, 0, config.work_bytes, ~(config.work_bytes - 1) & 0xffffff, 0);
    /* The VDP's sixteen bytes repeat over the whole region. */
    window(config.rom_board == BOARD_SHADOW ? 1 : 2, VDP, VDP, 0, 0x10000, 0xff0000, 0);
    if (config.rom_board == BOARD_5874) rom_window(1, 0x80000, 0x80000, SEGA_5195_NOTHING);
    else if (config.rom_board == BOARD_5987) rom_window(1, size, size, ROM_BANKS);
    else if (config.rom_board == BOARD_7525) rom_window(1, 0x80000, 0x80000, ROM_BANKS);
    else if (config.rom_board != BOARD_SHADOW) return 0;
    rom_window(0, config.rom_board == BOARD_SHADOW || config.rom_board == BOARD_5874 ? 0x80000 : size, 0, SEGA_5195_NOTHING);
    return sega_5195_init(&mapper, &map_board, windows, window_count);
}
static uint8_t read_kind(uint32_t address, uint32_t *offset) { return sega_5195_read_kind(&mapper, address, offset); }
static uint8_t write_kind(uint32_t address, uint32_t *offset) { return sega_5195_write_kind(&mapper, address, offset); }

/* --- the 315-5296 ------------------------------------------------------------------------------------------------------------------ */
static void tile_bank(unsigned bank, unsigned value)
{
    if (video.bank[bank] != value) { draw_now(); video.bank[bank] = (uint16_t)value; }
}
static uint8_t io_in(void *context, unsigned port)
{
    (void)context;
    switch (port) {
    case 0: return inputs.p1;
    case 1: return inputs.p2;
    case 2: return inputs.p3;
    case 4: return inputs.service;
    case 5: return inputs.dsw1;
    case 6: return inputs.dsw2;
    default: return 0xff;
    }
}
static void io_out(void *context, unsigned port, uint8_t data)
{
    (void)context;
    if (port == 3) {
        const uint8_t flip = data >> 5 & 1;             /* bit 6 would show the picture in greys: MAME notes it and draws nothing of it */
        if (flip != video.flip) { draw_now(); video.flip = flip; }
    } else if (port == 7 && (config.rom_board == BOARD_5874 || config.rom_board == BOARD_SHADOW))
        for (unsigned n = 0; n < 4; ++n) { tile_bank(n, (data & 15) * 4 + n); tile_bank(4 + n, (data >> 4) * 4u + n); }
}
static void io_pin(void *context, unsigned pin, int level)
{
    (void)context;
    if (pin == 1 && level != video.enable) { draw_now(); video.enable = (uint8_t)level; }
    if (pin == 2 && level != vdp_enable) { draw_now(); vdp_enable = (uint8_t)level; }
}
static const sega_io_5296_board io_board = {NULL, io_in, io_out, io_pin};

/* --- the VDP ----------------------------------------------------------------------------------------------------------------------------- */
static uint16_t vdp_word(void *context, uint32_t address) { (void)context; return rr_bd0_bus_read16(address); }
static void vdp_wait(void *context, unsigned nanoseconds) { (void)context; if (sched.running >= 0) rr_bd0_ops.wait((int)(nanoseconds / 100)); }
static const sega_vdp18_board vdp_board = {vdp_word, vdp_wait, NULL};
/* Its picture between two layers: 0 after the background's bottom, 1 after the background, 2 after the foreground, 3 after the text. Colours from 1000h. */
static void mix(void *context, int place, int y, uint16_t *pixels, uint8_t *marks)
{
    (void)context; (void)y;
    if (!vdp_enable || (vdp_mixing >> 1 & 3) != place) return;
    const uint8_t mark = vdp_mixing & 1 ? (uint8_t)(1u << place) : 0;
    for (int x = 0; x < SYS16_WIDTH; ++x) {
        const uint16_t own = vdp.line[x];
        if (!(own & 0x100) || !(own & 15)) continue;
        if (place || !(pixels[x] & 7)) pixels[x] = (uint16_t)(2 * SEGA16_COLORS + (own & 0x3f));       /* at place 0 the background's own pixels are drawn again over it */
        marks[x] |= mark;
    }
}
static void line_starts(unsigned line)
{
    sega_vdp18_line(&vdp, line);
    if (line && line < SYS16_HEIGHT) draw_to((int)line - 1);
    if (line < SYS16_HEIGHT) { run_to(line_clock(line_count) + 10); sega_vdp18_render(&vdp, line); }      /* a microsecond later */
}
static uint32_t extra_color(unsigned number) { return number < 64 ? sega_vdp18_color(&vdp, number) : 0; }

/* --- the devices of the 68000's bus -------------------------------------------------------------------------------------------- */
/* Laser Ghost, after MAME's segas18.cpp and msm6253.cpp (license:BSD-3-Clause, copyright-holders:AJR): an MSM6253 turns the guns' six potentiometers into bits, read one at a time. Player 2's and player 3's share its last two channels. */
static uint8_t gun_shift, gun_select;
static void gun_start(unsigned channel)
{
    const unsigned player = channel < 2 ? 0 : 1u + gun_select;
    gun_shift = inputs.gun[player][channel & 1 ? 0 : 1];
}
static uint16_t device_read(uint8_t kind, uint32_t at, uint32_t address)
{
    switch (kind) {
    case IO:
        if (at >> 12 < 2) {
            const unsigned offset = at >> 1 & 0x3f;
            return (uint16_t)((open_bus() & 0xff00) | (sega_io_5296_used(offset) ? sega_io_5296_read(&io, offset) : open_bus() & 0xff));
        }
        if (at >> 12 == 2) return at >> 1 & 1 ? inputs.dsw2 : inputs.dsw1;
        if (config.guns && at >= 0x3010 && at < 0x3018) {
            const uint16_t bit = (uint16_t)(0x7f | (gun_shift & 0x80));
            gun_shift = (uint8_t)(gun_shift << 1);
            return bit;
        }
        if (config.four_players && at >= 0x3020 && at < 0x3026) return (const uint8_t[3]){inputs.p4, inputs.p5, inputs.service2}[(at >> 1 & 3)];
        return open_bus();
    case VDP: {
        const uint64_t now = rr_sched_now(&sched);
        return sega_vdp18_read(&vdp, at & 15, (unsigned)beam(now), across(now));
    }
    case SEGA_5195_MAPPER: {
        int open;
        sound_to(rr_sched_now(&sched));
        const uint8_t low = sega_5195_read(&mapper, address >> 1, &open);
        return (uint16_t)(0xff00 | (open ? open_bus() & 0xff : low));
    }
    default: return 0xffff;
    }
}
static void device_write(uint8_t kind, uint32_t at, uint32_t address, uint16_t data, uint16_t mask)
{
    switch (kind) {
    case IO:
        if (config.guns && at >= 0x3010 && at < 0x3018) { gun_start(at >> 1 & 3); return; }
        if (config.guns && at >> 1 == 0x3020 >> 1) { gun_select = data & 1; return; }
        if (!(mask & 0xff)) return;
        if (at >> 12 < 2) sega_io_5296_write(&io, at >> 1 & 0x3f, (uint8_t)data);
        else if (at >> 12 == 2 && vdp_mixing != (uint8_t)data) { draw_now(); vdp_mixing = (uint8_t)data; }
        return;
    case VDP: ++counters.vdp_writes; sega_vdp18_write(&vdp, at & 15, data); return;
    case ROM_BANKS: {
        if (!(mask & 0xff)) return;
        const unsigned number = at >> 1 & 15, value = data & 0xff;
        if (config.rom_board == BOARD_7525) {
            if (number < 8) tile_bank(number, ((value & 0x9f) + (value & 0x80 ? 0x20 : 0)) & 0x3f);
        } else if (number < 8) {
            const unsigned banks = (unsigned)(config.tile_bytes / 24 >> 10);
            tile_bank(number, banks ? value % banks : 0);
        } else {
            const unsigned banks = (unsigned)(config.sprite_bytes >> 18), bank = value >= banks ? 255 : value;
            video.sprite_bank[(number - 8) * 2] = (uint8_t)(bank * 2);
            video.sprite_bank[(number - 8) * 2 + 1] = (uint8_t)(bank * 2 + 1);
        }
        return;
    }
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
    if ((address & 0xff) >= 0x20) return 0xff;
    const uint8_t value = sega_5195_read(&mapper, address & 0x1f, &open);
    return open ? 0xff : value;
}
static void mcu_write(void *context, uint16_t address, uint8_t value)
{
    (void)context;
    if ((address & 0xff) < 0x20) { ++counters.mapper_writes; sega_5195_write(&mapper, address & 0x1f, value); }
}
static uint8_t mcu_port_in(void *context, unsigned port) { (void)context; (void)port; return 0xff; }
static void mcu_port_out(void *context, unsigned port, uint8_t value) { (void)context; (void)port; (void)value; }
static void mcu_taken(void *context, unsigned line) { (void)context; if (!line) mcs51_set_int(&mcu, 0, 0); }       /* MAME's HOLD_LINE */
static const mcs51_board mcu_board = {mcu_read, mcu_write, mcu_port_in, mcu_port_out, NULL, mcu_taken};
static void run_to(uint64_t clock)
{
    if (config.mcu)
        while (mcu_clock() < clock) {
            rr_sched_run_until(&sched, mcu_clock());
            sound_to(mcu_clock());
            mcs51_step(&mcu);
            ++counters.mcu_instructions;
        }
    rr_sched_run_until(&sched, clock);
}
static void vblank(int starts)
{
    if (!starts) return;
    if (config.mcu) mcs51_set_int(&mcu, 0, 1);
    else { irq_held |= 1u << 4; update_level(); }
}

/* --- the board ------------------------------------------------------------------------------------------------------------------ */
static int board_init(void)
{
    if (!board_map()) return 0;
    video.banks = 8;
    video.mix = mix;
    for (int n = 0; n < 2; ++n) {
        const ym_opn_board board = {&opn[n], opn_irq, opn_set_timer, NULL};
        if (!opn[n] && !(opn[n] = ym_opn_create(&board))) return 0;
    }
    opn_bytes = ym_opn_state_bytes(opn[0]);
    return opn_bytes <= OPN_STATE_BYTES;
}
static void board_power_on(void)
{
    samples_made = pcm_made = opn_clock = 0;
    pcm_last[0] = pcm_last[1] = 0;
    memset(timers, 0, sizeof timers);
    rf5c68_init(&pcm);
    sega_vdp18_init(&vdp, &vdp_board);
    sega_io_5296_init(&io, &io_board);
    if (config.mcu) mcs51_init(&mcu, &mcu_board, config.mcu);
}
static void board_reset(void)
{
    vdp_enable = vdp_mixing = sound_bank = 0;
    gun_shift = gun_select = 0;
    nmi_line = 0;
    for (unsigned n = 0; n < 16; ++n) video.sprite_bank[n] = (uint8_t)n;
    if (config.mcu) mcs51_reset(&mcu);
    sega_5195_reset(&mapper);
    Z->reset();
    for (int n = 0; n < 2; ++n) ym_opn_reset(opn[n]);
    sega_io_5296_reset(&io);
}

static void board_state_get(uint8_t *block)
{
    memset(block, 0, BOARD_STATE_BYTES);
    uint8_t *p = put(put(put(put(put(block, samples_made, 8), pcm_made, 8), opn_clock, 8), (uint32_t)pcm_last[0], 4), (uint32_t)pcm_last[1], 4);
    *p++ = vdp_enable; *p++ = vdp_mixing; *p++ = sound_bank; *p++ = (uint8_t)nmi_line;
    for (int chip = 0; chip < 2; ++chip) for (int n = 0; n < 2; ++n) { p = put(p, timers[chip].due[n], 8); *p++ = timers[chip].running[n]; }
    *p++ = gun_shift; *p++ = gun_select;
    p = block + 128;
    sega_5195_state_get(&mapper, p); p += SEGA_5195_STATE_BYTES;
    sega_io_5296_state_get(&io, p); p += SEGA_IO_5296_STATE_BYTES;
    sega_vdp18_state_get(&vdp, p); p += SEGA_VDP18_STATE_BYTES;
    rf5c68_state_get(&pcm, p); p += RF5C68_STATE_BYTES;
    for (int n = 0; n < 2; ++n) ym_opn_state_get(opn[n], p + (size_t)n * OPN_STATE_BYTES);
}
static const uint8_t *vdp_block(const uint8_t *block) { return block + 128 + SEGA_5195_STATE_BYTES + SEGA_IO_5296_STATE_BYTES; }
static int board_state_check(const uint8_t *block)
{
    static sega_315_5195 map;
    static rf5c68 chip;
    map = mapper; chip = pcm;
    return block[32] <= 1 && block[35] <= 1 && block[73] <= 1 && sega_5195_state_set(&map, block + 128) && sega_vdp18_state_check(vdp_block(block)) &&
           rf5c68_state_set(&chip, vdp_block(block) + SEGA_VDP18_STATE_BYTES);
}
static void board_state_set(const uint8_t *block)
{
    const uint8_t *p = block;
    samples_made = take(&p, 8); pcm_made = take(&p, 8); opn_clock = take(&p, 8);
    pcm_last[0] = (int32_t)(uint32_t)take(&p, 4); pcm_last[1] = (int32_t)(uint32_t)take(&p, 4);
    vdp_enable = *p++; vdp_mixing = *p++; sound_bank = *p++; nmi_line = *p++;
    for (int chip = 0; chip < 2; ++chip) for (int n = 0; n < 2; ++n) { timers[chip].due[n] = take(&p, 8); timers[chip].running[n] = *p++; }
    gun_shift = *p++; gun_select = *p++;
    p = block + 128;
    sega_5195_state_set(&mapper, p); p += SEGA_5195_STATE_BYTES;
    sega_io_5296_state_set(&io, p); p += SEGA_IO_5296_STATE_BYTES;
    sega_vdp18_state_set(&vdp, p); p += SEGA_VDP18_STATE_BYTES;
    rf5c68_state_set(&pcm, p); p += RF5C68_STATE_BYTES;
    for (int n = 0; n < 2; ++n) ym_opn_state_set(opn[n], p + (size_t)n * OPN_STATE_BYTES, opn_bytes);
}
