/* See sys32_board.h. Adapted from MAME's src/mame/sega/segas32.cpp and segas32_v.cpp (copyright-holders: Aaron Giles) and
 * s32comm.cpp (copyright-holders: Ariane Fugmann).
 * license: BSD-3-Clause (licenses/sys32-mame.md). */
#include "sys32_board.h"

#include <string.h>

#include "sys32_sched.h"
#include "sys32_video.h"

Sys32Board sys32_board;
#define B sys32_board

enum { IRQ_VBLANK_START, IRQ_VBLANK_END, IRQ_SOUND, IRQ_TIMER0, IRQ_TIMER1 };
enum { SOUND_IRQ_YM, SOUND_IRQ_V60 };
enum { LINES = 262, VISIBLE = 224 };
static const int64_t FRAME = SYS32_ATTO / 60;

/* --- interrupt lines: they reach a processor through a timer of no delay, at the end of its current instruction --- */

static void v60_line(int parameter) { (void)parameter; sys32_v60_set_irq(B.v60_line); }

static void update_irq(void) {
    uint8_t line = (B.irq_control[7] & ~B.irq_control[6] & 0x1f) != 0;
    B.v60_line = line;
    /* Each write is an event of its own in MAME's queue; only the first one of a slice needs the timer, the last state counts. */
    if (!sys32_sched.timer[SYS32_T_V60_LINE].enabled)
        sys32_sched_arm(SYS32_T_V60_LINE, (Sys32Time){0, 0}, 0, (Sys32Time){0, 0});
}

void sys32_signal_v60_irq(int which) {
    B.irq_control[7] |= (uint8_t)(1 << which);
    update_irq();
}

static uint8_t irq_acknowledge(void *context) {
    (void)context;
    uint8_t pending = B.irq_control[7] & ~B.irq_control[6] & 0x1f;
    for (int vector = 0; vector < 5; ++vector)
        if (pending >> vector & 1) return B.irq_control[vector];
    return 0;
}

static void irq_timer(int which) { sys32_signal_v60_irq(which); }

static void irq_control_write(int offset, uint8_t data) {
    switch (offset) {
    case 0: case 1: case 2: case 3: case 4: case 5:
        B.irq_control[offset] = data;
        break;
    case 6:
        B.irq_control[6] = data;
        update_irq();
        break;
    case 7:
        B.irq_control[7] &= data;
        update_irq();
        break;
    case 8: case 9: {
        B.irq_control[offset] = data;
        uint32_t count = B.irq_control[8] | (B.irq_control[9] << 8 & 0xf00);
        if (count)
            sys32_sched_arm(SYS32_T_IRQ0, sys32_time_ticks((uint64_t)0x800 * count, SYS32_V60_HERTZ), IRQ_TIMER0, (Sys32Time){0, 0});
        break;
    }
    case 10: case 11: {
        B.irq_control[offset] = data;
        uint32_t count = B.irq_control[10] | (B.irq_control[11] << 8 & 0xf00);
        if (count) sys32_sched_arm(SYS32_T_IRQ1, sys32_time_ticks((uint64_t)0x100 * count, 3125000), IRQ_TIMER1, (Sys32Time){0, 0});
        break;
    }
    default:
        sys32_signal_sound_irq(SOUND_IRQ_V60);
        break;
    }
}

/* --- the frame --- */

static Sys32Time until_line0(void) { return sys32_time_atto((LINES - VISIBLE) * (FRAME / LINES)); }

/* The cabinet link board after MAME's simulation (s32comm.cpp), as a ring of one cabinet: what MAME does by default, its board joined to itself. The
 * master closes the ring 58 x 4 blankings after the board was switched on; then each ready message only comes back to its own place in the shared memory. A game that
 * finds no ring waits for ever. Two cabinets are never linked here. */
static void comm_tick(void) {
    static const struct { uint16_t status, linking, mode, id, count, ready, first, start, bytes; } programs[3] = {
        {0}, {0, 5, 1, 2, 3, 4, 0x010, 0x010 + 0xe0, 0xe0} /* F1 Super Lap */, {4, 0, 2, 1, 0, 3, 0x480, 0x80, 0x80} /* Rad Rally */};
    if (!B.comm_cn || !B.link) return;
    uint8_t *shared = B.comm_shared;
    bool master = shared[programs[B.link].mode] == 1;
    if (!B.comm_linked) {
        shared[programs[B.link].status] = (uint8_t)programs[B.link].linking;
        if (!master) return;
        if (B.comm_timer) {
            --B.comm_timer;
            return;
        }
        B.comm_linked = 1;
        shared[programs[B.link].status] = shared[programs[B.link].id] = shared[programs[B.link].count] = 1;
    }
    if (shared[programs[B.link].ready]) memmove(shared + programs[B.link].start, shared + programs[B.link].first, programs[B.link].bytes);
    shared[programs[B.link].ready] = 0;
}

static void comm_switch(uint8_t on) {
    B.comm_cn = on;
    B.comm_linked = 0;
    B.comm_timer = 58 * 4;              /* with the tick below: MAME's 0xe8, then the two messages that go round */
    comm_tick();
}

static void vblank_start(int parameter) {
    (void)parameter;
    if (B.at_vblank) B.at_vblank();
    sys32_signal_v60_irq(IRQ_VBLANK_START);
    sys32_extra_vblank();
    comm_tick();
    sys32_extra_frame();
    sys32_sched_arm(SYS32_T_VBLANK_STOP, until_line0(), 0, (Sys32Time){0, 0});
    sys32_sched_arm(SYS32_T_VBLANK_SCREEN_END, until_line0(), 0, (Sys32Time){0, 0});
    ++B.frame;
    B.frame_done = true;
}

static void vblank_stop(int parameter) {
    (void)parameter;
    sys32_signal_v60_irq(IRQ_VBLANK_END);
    sys32_sched_arm(SYS32_T_SPRITES, sys32_time_atto(50 * (SYS32_ATTO / 1000000)), 1, (Sys32Time){0, 0});
}

static void nothing(int parameter) { (void)parameter; }        /* timers that only cut a slice, as MAME's do */

static void sprites(int parameter) {
    (void)parameter;
    if (!(B.sprite_control[3] & 2)) {
        if (B.sprite_render_count-- == 0) {
            B.sprite_control[0] = 3;
            B.sprite_render_count = B.sprite_control[3] & 1;
        }
    }
    if (B.sprite_control[0] & 2) sys32_video_erase_sprites();
    if (B.sprite_control[0] & 1) {
        B.sprite_buffer ^= 1;
        memcpy(B.sprite_latched, B.sprite_control, sizeof(B.sprite_latched));
        sys32_video_draw_sprites();
    }
    B.sprite_control[0] = 0;
}

/* --- the I/O chip (315-5296) --- */

static uint8_t io_input(int port) {
    switch (port) {
    case 0: return B.inputs.p1;
    case 1: return B.inputs.p2;
    case 2: return B.inputs.portc;
    case 4: return B.inputs.service12;
    case 5: return (uint8_t)((B.inputs.service34 & 0x7f) | sys32_eeprom_output() << 7);
    default: return 0xff;
    }
}

static void io_output(int port, uint8_t data) {
    if (port == 3) sys32_eeprom_write(data);
    else if (port == 7) B.tilebank_external = data;
}

static uint8_t io_port_in(void *context, unsigned port) { (void)context; return io_input((int)port); }
static void io_port_out(void *context, unsigned port, uint8_t data) { (void)context; io_output((int)port, data); }
static void io_pin(void *context, unsigned pin, int level) {
    (void)context;
    if (pin == 1) B.display_enable = (uint8_t)level;
    else if (pin == 2) sys32_sound_reset_line(!level);
}
static const sega_io_5296_board io_board = {NULL, io_port_in, io_port_out, io_pin};

/* --- the V60's memory --- */

static uint16_t to_second_format(uint16_t v) {
    int r = v & 0x1f, g = v >> 5 & 0x1f, b = v >> 10 & 0x1f;
    return (uint16_t)((v & 0x8000) | (b & 1) << 14 | (g & 1) << 13 | (r & 1) << 12 | (b & 0x1e) << 7 | (g & 0x1e) << 3 | (r & 0x1e) >> 1);
}

static uint16_t to_first_format(uint16_t v) {
    int r = (v >> 12 & 1) | (v << 1 & 0x1e), g = (v >> 13 & 1) | (v >> 3 & 0x1e), b = (v >> 14 & 1) | (v >> 7 & 0x1e);
    return (uint16_t)((v & 0x8000) | b << 10 | g << 5 | r);
}

static void palette_write(uint32_t offset, uint16_t data, uint16_t mask) {
    bool second = offset >> 14 & 1;
    offset &= 0x3fff;
    for (int half = 0; half < (B.mixer[0x4e / 2] & 0x0880 ? 2 : 1); ++half, offset ^= 0x2000) {
        uint16_t value = B.paletteram[offset];
        if (second) value = to_second_format(value);
        value = (uint16_t)((value & ~mask) | (data & mask));
        B.paletteram[offset] = second ? to_first_format(value) : value;
    }
}

static uint8_t sprite_control_read(int offset) {
    switch (offset) {
    case 0: return (uint8_t)(0xfc | B.sprite_buffer);
    case 1: return 0xfc | 1;
    case 2: case 3: case 4: case 5: return (uint8_t)(0xfc | B.sprite_latched[offset]);
    case 6: return (uint8_t)(0xfc | (B.sprite_latched[6] & 1));
    default: return 0xfc;
    }
}

static uint32_t random_number(void) {
    B.random_seed = 1664525 * B.random_seed + 1013904223;
    return B.random_seed >> 16 | B.random_seed << 16;
}

static uint16_t rom16(const uint8_t *rom, uint32_t bytes, uint32_t address) {
    return address + 1 < bytes ? (uint16_t)(rom[address] | rom[address + 1] << 8) : 0;
}

static void unmapped(uint32_t address, uint16_t data, int write) {
    if (B.unmapped) B.unmapped(address, data, write);
}

uint16_t sys32_read16(void *context, uint32_t address, uint16_t mask) {
    (void)context;
    address &= 0xfffffe;
    switch (address >> 20) {
    case 0x0: case 0x1: return rom16(B.maincpu, B.maincpu_bytes, address);
    case 0xf: return rom16(B.maincpu, B.maincpu_bytes, address & 0xfffff);
    case 0x2:
        if (address - B.extra.watched < B.extra.watched_bytes) return sys32_extra_ram_read(address, mask);
        return B.workram[address >> 1 & 0x7fff];
    case 0x3: return B.videoram[address >> 1 & 0xffff];
    case 0x4: return B.spriteram[address >> 1 & 0xffff];
    case 0x5: return (uint16_t)(0xff00 | sprite_control_read(address >> 1 & 7));
    case 0x6:
        if (!(address >> 16 & 1)) {
            uint32_t offset = address >> 1 & 0x7fff;
            return offset & 0x4000 ? to_second_format(B.paletteram[offset & 0x3fff]) : B.paletteram[offset];
        }
        return B.mixer[address >> 1 & 0x3f];
    case 0x7: return (uint16_t)(B.shared[address & 0x1ffe] | B.shared[(address & 0x1ffe) + 1] << 8);
    case 0x8:
        if (address < 0x801000) return (uint16_t)(0xff00 | B.comm_shared[address >> 1 & 0x7ff]);
        if (address == 0x801000) return (uint16_t)(0xff00 | B.comm_cn | 0xfe);
        if (address == 0x801002) return (uint16_t)(0xff00 | B.comm_fg | 0x80 | 0x7e);
        break;
    case 0xc: {
        uint32_t low = address & 0x7f;
        if (low < 0x20) return (uint16_t)(0xff00 | sega_io_5296_read(&B.io, low >> 1));
        uint16_t value;
        if (sys32_extra_read(address, mask, &value)) return value;
        break;
    }
    case 0xa: {
        uint16_t value;
        if (sys32_extra_read(address, mask, &value)) return value;
        break;
    }
    case 0xd:
        if (address & 0x80000) return (uint16_t)random_number();
        return 0xffff;                              /* the interrupt controller: no timer reads back */
    default: break;
    }
    unmapped(address, mask, 0);
    return 0xffff;
}

void sys32_write16(void *context, uint32_t address, uint16_t data, uint16_t mask) {
    (void)context;
    address &= 0xfffffe;
#define COMBINE(word) ((word) = (uint16_t)(((word) & ~mask) | (data & mask)))
    switch (address >> 20) {
    case 0x2:
        if (address - B.extra.watched < B.extra.watched_bytes) sys32_extra_ram_write(address, data, mask);
        else COMBINE(B.workram[address >> 1 & 0x7fff]);
        return;
    case 0x3: COMBINE(B.videoram[address >> 1 & 0xffff]); return;
    case 0x4: COMBINE(B.spriteram[address >> 1 & 0xffff]); return;
    case 0x5:
        if (mask & 0xff) B.sprite_control[address >> 1 & 7] = (uint8_t)data;
        return;
    case 0x6:
        if (!(address >> 16 & 1)) palette_write(address >> 1 & 0x7fff, data, mask);
        else COMBINE(B.mixer[address >> 1 & 0x3f]);
        return;
    case 0x7:
        if (mask & 0xff) B.shared[address & 0x1ffe] = (uint8_t)data;
        if (mask & 0xff00) B.shared[(address & 0x1ffe) + 1] = (uint8_t)(data >> 8);
        return;
    case 0x8:
        if (!(mask & 0xff)) return;
        if (address < 0x801000) B.comm_shared[address >> 1 & 0x7ff] = (uint8_t)data;
        else if (address == 0x801000) comm_switch(data & 1);
        else if (address == 0x801002 && B.comm_cn) B.comm_fg = data & 1;
        return;
    case 0xc:
        if ((address & 0x7f) < 0x20) {
            if (mask & 0xff) sega_io_5296_write(&B.io, address >> 1 & 15, (uint8_t)data);
            return;
        }
        if (sys32_extra_write(address, data, mask)) return;
        break;
    case 0xa:
        if (sys32_extra_write(address, data, mask)) return;
        break;
    case 0xd:
        if (address & 0x80000) return;
        if (mask & 0xff) irq_control_write(address & 0xe, (uint8_t)data);
        if (mask & 0xff00) irq_control_write((address & 0xe) | 1, (uint8_t)(data >> 8));
        return;
    default: break;
    }
#undef COMBINE
    unmapped(address, data, 1);
}

uint16_t sys32_fetch16(void *context, uint32_t address) {
    (void)context;
    address &= 0xfffffe;
    switch (address >> 20) {
    case 0x0: case 0x1: return rom16(B.maincpu, B.maincpu_bytes, address);
    case 0xf: return rom16(B.maincpu, B.maincpu_bytes, address & 0xfffff);
    case 0x2: return B.workram[address >> 1 & 0x7fff];
    default: return sys32_read16(context, address, 0xffff);
    }
}

static uint16_t io_space_read(void *context, uint32_t address, uint16_t mask) {
    (void)context;
    unmapped(address, mask, 2);
    return 0xffff;
}
static void io_space_write(void *context, uint32_t address, uint16_t data, uint16_t mask) {
    (void)context; (void)mask;
    unmapped(address, data, 3);
}

static Sys32V60Bus bus = {NULL, sys32_read16, sys32_write16, sys32_fetch16, io_space_read, io_space_write, irq_acknowledge, NULL};

static void power_on(void) {
    /* What is neither a ROM, an input nor a set's own constant. */
    memset(B.workram, 0, (size_t)((uint8_t *)&B.inputs - (uint8_t *)B.workram));
    B.extra = (Sys32Extra){.module = B.extra.module};
    B.frame = 0;
    memset(sys32_sprite_frame, 0, sizeof(sys32_sprite_frame));
    memset(sys32_sprite_blend, 0, sizeof(sys32_sprite_blend));
    sys32_eeprom_power_on();
}

void sys32_board_start(void) {
    sys32_sched_reset();
    power_on();
    sys32_v60_start(&bus);
    sys32_sched_cpu(SYS32_V60_CPU, SYS32_V60_HERTZ, sys32_v60_run, sys32_v60_end_slice, sys32_v60_left);
    sys32_sched_timer(SYS32_T_VBLANK, vblank_start);
    sys32_sched_timer(SYS32_T_VBLANK_SCREEN_END, nothing);
    sys32_sched_timer(SYS32_T_LINE0, nothing);
    sys32_sched_timer(SYS32_T_VBLANK_STOP, vblank_stop);
    sys32_sched_timer(SYS32_T_SPRITES, sprites);
    sys32_sched_timer(SYS32_T_IRQ0, irq_timer);
    sys32_sched_timer(SYS32_T_IRQ1, irq_timer);
    sys32_sched_timer(SYS32_T_V60_LINE, v60_line);
    sys32_sched_timer(SYS32_T_STREAMS, nothing);
    B.random_seed = 0x9d14abd7;
    B.videoram[0x1ff00 / 2] = 0x8000;
    B.sprite_buffer = 1;
    memset(B.mixer, 0xff, sizeof(B.mixer));
    sega_io_5296_init(&B.io, &io_board);
    sys32_extra_start();
    sys32_sound_start();
    sys32_board_reset();
    sys32_sched_arm(SYS32_T_VBLANK, sys32_time_atto(FRAME), 0, sys32_time_atto(FRAME));
    sys32_sched_arm(SYS32_T_LINE0, until_line0(), 0, sys32_time_atto(FRAME));
    sys32_sched_arm(SYS32_T_STREAMS, sys32_time_atto(SYS32_ATTO / 50), 0, sys32_time_atto(SYS32_ATTO / 50));
}

void sys32_board_reset(void) {
    memset(B.irq_control, 0xff, sizeof(B.irq_control));
    B.sound_irq_vector = 0;
    B.v60_line = 0;
    sys32_sound_reset();
    sega_io_5296_reset(&B.io);
    B.comm_cn = B.comm_fg = B.comm_linked = 0;
    B.comm_timer = 0;
    sys32_v60_reset();
}

void sys32_board_frame(void) {
    B.frame_done = false;
    while (!B.frame_done) sys32_sched_slice();
}

void sys32_board_trace(void (*before)(void *, uint32_t)) { bus.before_instruction = before; }
