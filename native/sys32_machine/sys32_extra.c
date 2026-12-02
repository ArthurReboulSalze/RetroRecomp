/* See sys32_extra.h. license:BSD-3-Clause, copyright-holders: Aaron Giles (the modules), hap, Alex Jackson and others named in
 * licenses/sys32-mame.md (the converter and the counters). */
#include "sys32_extra.h"

#include <string.h>

#include "sys32_board.h"
#include "sys32_sched.h"
#include "sys32_v25.h"

#define B sys32_board
#define X sys32_board.extra

/* A word or a byte of the 64 KB work RAM, by its V60 address. */
#define WORD(address) (B.workram[((address) & 0xffff) >> 1])

static uint8_t ram_byte(uint32_t address) { return (uint8_t)(WORD(address) >> (address & 1) * 8); }

static void set_ram_byte(uint32_t address, uint8_t value) {
    unsigned shift = (address & 1) * 8;
    WORD(address) = (uint16_t)((WORD(address) & ~(0xff << shift)) | value << shift);
}

static uint16_t rom_word(uint32_t address) {
    return address + 1 < B.maincpu_bytes ? (uint16_t)(B.maincpu[address] | B.maincpu[address + 1] << 8) : 0;
}

static void combine(uint32_t address, uint16_t data, uint16_t mask) {
    uint16_t *word = &WORD(address);
    *word = (uint16_t)((*word & ~mask) | (data & mask));
}

/* --- the V25's time and timers on the board's scheduler --- */

static const int64_t V25_CLOCK = SYS32_ATTO / SYS32_V25_HERTZ;

uint64_t sys32_v25_now(void) {
    Sys32Time t = sys32_sched_time();
    return (uint64_t)t.seconds * SYS32_V25_HERTZ + (uint64_t)(t.atto / V25_CLOCK);
}

/* The parameter of a timer also holds its number, above the 19 bits the core uses. */
static void v25_timer(int parameter) { sys32_v25_fire(parameter >> 24, parameter & 0xffffff); }

void sys32_v25_arm(int timer, int64_t clocks, int64_t period, int parameter) {
    if (clocks < 0) sys32_sched_stop(SYS32_T_V25 + timer);
    else sys32_sched_arm(SYS32_T_V25 + timer, sys32_time_ticks((uint64_t)clocks, SYS32_V25_HERTZ), timer << 24 | parameter, sys32_time_ticks((uint64_t)period, SYS32_V25_HERTZ));
}

void sys32_v25_clock_changed(int clocks_per_cycle) {
    sys32_sched_cpu(SYS32_V25_CPU, (uint32_t)(SYS32_V25_HERTZ / clocks_per_cycle), sys32_v25_run, sys32_v25_end_slice, sys32_v25_left);
}

void sys32_extra_start(void) {
    static const struct { uint32_t first, bytes; } watched[] = {
        [SYS32_SONIC] = {0x20e5c4, 2}, [SYS32_BURNING_RIVAL] = {0x20ba00, 8}, [SYS32_J_LEAGUE] = {0x20f700, 6}};
    if (X.module >= 0 && X.module < (int)(sizeof(watched) / sizeof(watched[0]))) {
        X.watched = watched[X.module].first;
        X.watched_bytes = watched[X.module].bytes;
    }
    if (B.kind == SYS32_V25 && B.mcu) {
        for (int i = 0; i < SYS32_V25_TIMERS; ++i) sys32_sched_timer(SYS32_T_V25 + i, v25_timer);
        sys32_v25_start(B.mcu, B.mcu_table);
        sys32_v25_reset();
    }
}

/* --- the modules --- */

void sys32_extra_vblank(void) {
    if (X.module == SYS32_DARK_EDGE) {
        WORD(0x20f072) = WORD(0x20f082) = 0;
        uint8_t left = ram_byte(0x20a12c);
        if (left) {
            set_ram_byte(0x20a12c, --left);
            if (!left) set_ram_byte(0x20a12e, 1);
        }
    } else if (X.module == SYS32_F1_SUPER_LAP) {
        set_ram_byte(0x20f7c6, 0);
        if (ram_byte(0x20ee81) == 0xff) set_ram_byte(0x20ee81, 0);              /* a game does not start without it */
    }
}

uint16_t sys32_extra_ram_read(uint32_t address, uint16_t mask) {
    /* Burning Rival: three of the four words read 0, as whole words only. */
    if (X.module == SYS32_BURNING_RIVAL && mask == 0xffff && (address & 6) != 2) return 0;
    return WORD(address);
}

void sys32_extra_ram_write(uint32_t address, uint16_t data, uint16_t mask) {
    combine(address, data, mask);
    if (X.module == SYS32_SONIC) {
        /* The number of cleared levels gives the next one, from a table of the program; its status starts again. */
        uint32_t cleared = WORD(0x20e5c4), table = 0x263a + cleared * 2;
        uint16_t entry = cleared ? rom_word(table - 2) : 0;
        WORD(0x20f06e) = cleared ? (uint16_t)(entry >> 8 | entry << 8) : 7;
        WORD(0x20f0bc) = WORD(0x20f0be) = 0;
    } else if (X.module == SYS32_J_LEAGUE) {
        if ((address & 6) == 0) set_ram_byte(0x20f708, (uint8_t)rom_word((0x7bbc0 + (uint32_t)data * 2) & 0x1fffff));
        else if ((address & 6) == 4) set_ram_byte(0x200016, (uint8_t)data);
    }
}

/* --- the expansion: the converter, the counters, the 8255 of the four-player boards --- */

void sys32_extra_frame(void) {
    for (int i = 0; i < 6; ++i) X.counter[i] = B.inputs.track[i] & 0xfff;
}

static uint8_t expansion_read(uint32_t offset, bool *mapped) {
    *mapped = true;
    if (B.kind == SYS32_ANALOG && (offset & 0x78) == 0x50) {
        uint8_t bit = X.adc_shift & 0x80;
        X.adc_shift = (uint8_t)(X.adc_shift << 1);
        return bit | 0x7f;
    }
    if (B.kind == SYS32_TRACKBALL && offset >= 0x40 && offset < 0x58) {
        unsigned axis = (offset - 0x40) / 8 * 2 + (offset >> 2 & 1);
        uint16_t latch = (uint16_t)(X.counter[axis] - X.counter_start[axis]) & 0xfff;
        return (uint8_t)(offset & 2 ? latch >> 8 : latch);
    }
    if ((B.kind == SYS32_4P || B.kind == SYS32_V25) && (offset & 0x78) == 0x60) {
        switch (offset >> 1 & 3) {
        case 0: return B.inputs.extra1;
        case 1: return B.inputs.extra2;
        case 2: return B.inputs.extra3;
        default: return 0xff;
        }
    }
    *mapped = false;
    return 0xff;
}

static bool expansion_write(uint32_t offset) {
    if (B.kind == SYS32_ANALOG && (offset & 0x78) == 0x50) {
        X.adc_shift = B.inputs.analog[offset >> 1 & 3];
        return true;
    }
    if (B.kind == SYS32_TRACKBALL && offset >= 0x40 && offset < 0x58) {
        unsigned axis = (offset - 0x40) / 8 * 2;
        X.counter_start[axis] = X.counter[axis];
        X.counter_start[axis + 1] = X.counter[axis + 1];
        return true;
    }
    return (B.kind == SYS32_4P || B.kind == SYS32_V25) && (offset & 0x78) == 0x60;      /* the 8255's ports are inputs only */
}

bool sys32_extra_read(uint32_t address, uint16_t mask, uint16_t *value) {
    *value = 0xffff;
    if (address >> 20 == 0xa && B.kind == SYS32_V25) {
        if (address & 0xff000 || !(mask & 0xff)) return !(address & 0xff000);
        *value = (uint16_t)(0xff00 | sys32_v25_shared_read(address >> 1 & 0x7ff));
        return true;
    }
    if (address >> 20 == 0xa) return (X.module == SYS32_DARK_EDGE || X.module == SYS32_DRAGON_BALL) && !(address & 0x80000);
    if (!(mask & 0xff)) return true;                                                    /* the upper byte of the expansion is open */
    bool mapped;
    uint8_t low = expansion_read(address & 0x7e, &mapped);
    *value = (uint16_t)(0xff00 | low);
    return mapped;
}

bool sys32_extra_write(uint32_t address, uint16_t data, uint16_t mask) {
    if (address >> 20 == 0xa) {
        if (B.kind == SYS32_V25) {
            if (address & 0xff000) return false;
            if (mask & 0xff) sys32_v25_shared_write(address >> 1 & 0x7ff, (uint8_t)data);
            return true;
        }
        if (X.module == SYS32_DARK_EDGE) return !(address & 0x80000);
        if (X.module == SYS32_DRAGON_BALL && !(address & 0x80000)) {
            WORD(0x2080c8) = WORD(0x200044);
            return true;
        }
        /* Burning Rival: MAME copies text of the program to a RAM of the module that nothing reads. */
        return X.module == SYS32_BURNING_RIVAL && (address & 0xfffff) < 0x1000;
    }
    return !(mask & 0xff) || expansion_write(address & 0x7e);
}
