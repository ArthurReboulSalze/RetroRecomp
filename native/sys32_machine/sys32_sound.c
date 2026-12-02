/* The sound board of the Sega System 32: a Z80, two YM3438, an RF5C68 and the interrupt controller between them and the V60. Adapted from
 * MAME's src/mame/sega/segas32.cpp (BSD-3-Clause, copyright-holders: Aaron Giles; licenses/sys32-mame.md). The chips and the Z80 are the
 * shared modules of the arcade boards. */
#include "sys32_sound.h"

#include <stdlib.h>
#include <string.h>

#include "rf5c68.h"
#include "sys32_board.h"
#include "sys32_sched.h"
#include "sys32_state.h"
#include "ym_opn.h"
#include "z80_board_cpu.h"

RR_BOARD_Z80(0)
#define B sys32_board
#define Z80 rr_bz0_ops

enum { IRQ_YM, IRQ_V60 };
enum { V60_IRQ_SOUND = 2 };
enum { CAPACITY = 8192 };                       /* stereo samples a frame can leave behind: a 60th of a second is 933 */
/* A step of the Z80 is a whole instruction and its clock the one of its start. A port is reached this many T-states later: OUT (n),A has run
 * its opcode and its operand. MAME stops inside an instruction, this board does not: a difference of a few T-states, named in SYSTEM32.md. */
enum { PORT_DELAY = 7 };

static ym_opn *ym[2];
static rf5c68 pcm;
static uint64_t ym_done, pcm_done;              /* samples made since the start */
static int32_t pcm_last[2][2];                  /* the last two samples, left and right */
static int16_t output[CAPACITY * 2];
static size_t output_frames;

static uint64_t slice_end;                      /* the Z80's clock where its slice ends */
static int in_port;

/* --- time --- */

static uint64_t clocks(uint32_t hertz) {
    Sys32Time t = sys32_sched_time();
    return (uint64_t)t.seconds * hertz + (uint64_t)(t.atto / (SYS32_ATTO / hertz));
}

static uint64_t z80_clock(void) { return Z80.now() + (in_port ? PORT_DELAY : 0); }
static int z80_left(void) { return (int)((int64_t)slice_end - (int64_t)z80_clock()); }

static int z80_run(int cycles) {
    uint64_t start = Z80.now();
    slice_end = start + (uint64_t)cycles;
    return (int)(Z80.run_until(slice_end) - start);
}

static void z80_end_slice(void) {
    slice_end = z80_clock();
    Z80.end_slice();
}

/* --- the samples, made up to the moment of each access --- */

static void pcm_until(uint64_t samples) {
    for (; pcm_done < samples; ++pcm_done) {
        memcpy(pcm_last[0], pcm_last[1], sizeof(pcm_last[0]));
        rf5c68_generate(&pcm, &pcm_last[1][0], &pcm_last[1][1]);
    }
}

/* One output sample is one of the YM3438s; the RF5C68 is slower and is read between its last two samples. */
static void make_samples(void) {
    uint64_t due = clocks(SYS32_YM_HERTZ) / YM_OPN_CLOCKS_PER_SAMPLE;
    for (; ym_done < due; ++ym_done) {
        int32_t a[2], b[2];
        ym_opn_generate(ym[0], &a[0], &a[1]);
        ym_opn_generate(ym[1], &b[0], &b[1]);
        /* (ym_done + 1) x 144 clocks of 8,053,975 Hz, in samples of 12.5 MHz / 384, with 16 bits of fraction */
        uint64_t second = (ym_done + 1) * YM_OPN_CLOCKS_PER_SAMPLE / SYS32_YM_HERTZ, rest = (ym_done + 1) * YM_OPN_CLOCKS_PER_SAMPLE % SYS32_YM_HERTZ;
        uint64_t place = (second * SYS32_PCM_HERTZ << 16) / RF5C68_CLOCKS_PER_SAMPLE + ((rest * SYS32_PCM_HERTZ / SYS32_YM_HERTZ) << 16) / RF5C68_CLOCKS_PER_SAMPLE;
        pcm_until(place >> 16);
        if (output_frames == CAPACITY) continue;                        /* nobody takes the sound */
        for (int side = 0; side < 2; ++side) {
            int32_t between = pcm_last[0][side] + (int32_t)(((int64_t)(pcm_last[1][side] - pcm_last[0][side]) * (int64_t)(place & 0xffff)) >> 16);
            int32_t mixed = (3 * a[side] + 3 * b[side] + 4 * between) / 10;
            output[output_frames * 2 + (size_t)side] = (int16_t)(mixed > 32767 ? 32767 : mixed < -32768 ? -32768 : mixed);
        }
        ++output_frames;
    }
}

/* Before an access of the RF5C68: first the output samples that still need its older ones. */
static void pcm_now(void) {
    make_samples();
    pcm_until(clocks(SYS32_PCM_HERTZ) / RF5C68_CLOCKS_PER_SAMPLE);
}

const int16_t *sys32_sound_take(size_t *frames) {
    make_samples();
    *frames = output_frames;
    output_frames = 0;
    return output;
}

/* --- the interrupt controller --- */

static void z80_line(int parameter) { (void)parameter; Z80.set_irq(B.z80_line); }

static void update_irq(void) {
    int pending = B.sound_irq_input & ~B.sound_irq_control[3] & 7;
    B.z80_line = pending != 0;
    if (pending) B.sound_irq_vector = pending & 1 ? 0 : pending & 2 ? 2 : 4;
    if (!sys32_sched.timer[SYS32_T_Z80_LINE].enabled) sys32_sched_arm(SYS32_T_Z80_LINE, (Sys32Time){0, 0}, 0, (Sys32Time){0, 0});
}

void sys32_signal_sound_irq(int which) {
    for (int i = 0; i < 3; ++i)
        if (B.sound_irq_control[i] == which) B.sound_irq_input |= (uint8_t)(1 << i);
    update_irq();
}

void sys32_clear_sound_irq(int which) {
    for (int i = 0; i < 3; ++i)
        if (B.sound_irq_control[i] == which) B.sound_irq_input &= (uint8_t)~(1 << i);
    update_irq();
}

/* --- the YM3438s: their timers, and what a processor's access puts off to the next synchronisation --- */

static int chip_of(const void *context) { return context == &ym[1]; }

static void ym_irq(void *context, int asserted) {
    if (chip_of(context)) return;                                       /* the second chip's line goes nowhere */
    if (asserted) sys32_signal_sound_irq(IRQ_YM);
    else sys32_clear_sound_irq(IRQ_YM);
}

static void ym_set_timer(void *context, unsigned which, int32_t ticks) {
    int timer = SYS32_T_YM1_A + 2 * chip_of(context) + (int)which;
    if (ticks < 0) sys32_sched_stop(timer);
    else sys32_sched_arm(timer, sys32_time_ticks((uint64_t)ticks, SYS32_YM_HERTZ), timer - SYS32_T_YM1_A, (Sys32Time){0, 0});
}

static void ym_sync(void *context, int kind, uint8_t data) {
    int timer = (kind == YM_OPN_MODE_WRITE ? SYS32_T_YM1_MODE : SYS32_T_YM1_CHECK) + chip_of(context);
    sys32_sched_arm(timer, (Sys32Time){0, 0}, chip_of(context) << 8 | data, (Sys32Time){0, 0});
}

static void ym_timer(int parameter) { ym_opn_timer(ym[parameter >> 1], (unsigned)parameter & 1, clocks(SYS32_YM_HERTZ)); }
static void ym_mode(int parameter) {
    make_samples();
    ym_opn_sync(ym[parameter >> 8], YM_OPN_MODE_WRITE, (uint8_t)parameter);
}
static void ym_check(int parameter) { ym_opn_sync(ym[parameter >> 8], YM_OPN_CHECK_INTERRUPTS, 0); }

/* --- the Z80's memory and ports --- */

static bool sound_rom(uint16_t address, uint32_t *offset) {
    if (address >= 0xc000) return false;
    *offset = address < 0xa000 ? address : (uint32_t)B.sound_bank * 0x2000 + (address - 0xa000);
    return *offset < B.soundcpu_bytes;
}

uint8_t rr_bz0_read(uint16_t address) {
    uint32_t offset;
    if (address < 0xc000) return sound_rom(address, &offset) ? B.soundcpu[offset] : 0;
    if (address >= 0xe000) return B.shared[address & 0x1fff];
    if (address < 0xd000) return 0xff;
    pcm_now();
    return rf5c68_memory_read(&pcm, address & 0xfff);
}

void rr_bz0_write(uint16_t address, uint8_t value) {
    if (address >= 0xe000) {
        B.shared[address & 0x1fff] = value;
        return;
    }
    if (address < 0xc000) return;
    if (address >= 0xd000) {
        pcm_now();
        rf5c68_memory_write(&pcm, address & 0xfff, value);
    } else if ((address & 15) <= 8) {
        pcm_now();
        rf5c68_write(&pcm, address & 15, value);
    }
}

uint8_t rr_bz0_port_in(uint16_t port) {
    uint8_t value = 0xff;
    port &= 0xff;
    in_port = 1;
    if (port >= 0x80 && port < 0xa0) {
        make_samples();
        value = ym_opn_read(ym[port >> 4 & 1], port & 3, clocks(SYS32_YM_HERTZ));
    } else if (port == 0xf1) value = B.sound_dummy;
    in_port = 0;
    return value;
}

void rr_bz0_port_out(uint16_t port, uint8_t value) {
    port &= 0xff;
    in_port = 1;
    switch (port >> 4) {
    case 0x8: case 0x9:
        make_samples();
        ym_opn_write(ym[port >> 4 & 1], port & 3, value, clocks(SYS32_YM_HERTZ));
        break;
    case 0xa: B.sound_bank = (uint16_t)((B.sound_bank & ~0x3f) | (value & 0x3f)); break;
    case 0xb: B.sound_bank = (uint16_t)((B.sound_bank & 0x3f) | (value & 0x04) << 4 | (value & 0x03) << 7); break;
    case 0xc:
        if (port & 1) {
            B.sound_irq_input &= value;
            update_irq();
        }
        if (port & 4) sys32_signal_v60_irq(V60_IRQ_SOUND);
        break;
    case 0xd:
        if (port & 8) break;
        B.sound_irq_control[port & 3] = value;
        update_irq();
        break;
    case 0xf:
        if (port == 0xf1) B.sound_dummy = value;
        break;
    default: break;
    }
    in_port = 0;
}

int rr_bz0_code_location(uint16_t address, uint32_t *offset) { return sound_rom(address, offset); }

int rr_bz0_code_byte(uint16_t address, int m1, uint8_t *byte) {
    (void)m1;
    uint32_t offset;
    if (address >= 0xe000) *byte = B.shared[address & 0x1fff];
    else if (sound_rom(address, &offset)) *byte = B.soundcpu[offset];
    else return 0;
    return 1;
}

uint8_t rr_bz0_irq_acknowledge(void) { return B.sound_irq_vector; }

/* --- start, reset --- */

static void z80_reset(int parameter) {
    (void)parameter;
    bool held = sys32_sched.cpu[SYS32_Z80_CPU].next_suspended;
    if (held && !B.z80_reset) Z80.reset();
    if (held != (bool)B.z80_reset) sys32_sched_suspend(SYS32_Z80_CPU, B.z80_reset);
}

void sys32_sound_reset_line(bool asserted) {
    B.z80_reset = asserted;
    if (!sys32_sched.timer[SYS32_T_Z80_RESET].enabled) sys32_sched_arm(SYS32_T_Z80_RESET, (Sys32Time){0, 0}, 0, (Sys32Time){0, 0});
}

void sys32_sound_start(void) {
    sys32_sched_cpu(SYS32_Z80_CPU, SYS32_Z80_HERTZ, z80_run, z80_end_slice, z80_left);
    sys32_sched_timer(SYS32_T_Z80_LINE, z80_line);
    sys32_sched_timer(SYS32_T_Z80_RESET, z80_reset);
    for (int i = 0; i < 4; ++i) sys32_sched_timer(SYS32_T_YM1_A + i, ym_timer);
    for (int i = 0; i < 2; ++i) {
        sys32_sched_timer(SYS32_T_YM1_MODE + i, ym_mode);
        sys32_sched_timer(SYS32_T_YM1_CHECK + i, ym_check);
        ym_opn_board board = {&ym[i], ym_irq, ym_set_timer, ym_sync};
        ym_opn_destroy(ym[i]);
        ym[i] = ym_opn_create(&board);
    }
    rf5c68_init(&pcm);
    memset(pcm.ram, 0xff, sizeof(pcm.ram));                             /* F1 Exhaust Note needs it, MAME says */
    ym_done = pcm_done = 0;
    output_frames = 0;
    memset(pcm_last, 0, sizeof(pcm_last));
    Z80.init();
}

void sys32_sound_reset(void) {
    for (int i = 0; i < 2; ++i) ym_opn_reset(ym[i]);
    Z80.reset();
}

/* --- the state --- */

void sys32_sound_cpu_walk(Sys32StateWalk *w) {
    uint8_t block[RR_BOARD_Z80_STATE_BYTES];
    Z80.state_get(block);
    SYS32_STATE_ARRAY(w, block);
    if (w->mode == SYS32_STATE_LOAD && !Z80.state_set(block)) w->good = false;
}

/* Between two frames the samples have been taken: none is waiting. */
void sys32_sound_walk(Sys32StateWalk *w) {
    static uint8_t *block;
    static size_t chip_bytes;
    if (!block) {                                                       /* once, at the first use */
        chip_bytes = ym_opn_state_bytes(ym[0]);
        block = malloc(chip_bytes > RF5C68_STATE_BYTES ? chip_bytes : RF5C68_STATE_BYTES);
        if (!block) { w->good = false; return; }
    }
    for (int i = 0; i < 2; ++i) {
        ym_opn_state_get(ym[i], block);
        sys32_state_values(w, block, 1, chip_bytes);
        if (w->mode == SYS32_STATE_LOAD && !ym_opn_state_set(ym[i], block, chip_bytes)) w->good = false;
    }
    rf5c68_state_get(&pcm, block);
    sys32_state_values(w, block, 1, RF5C68_STATE_BYTES);
    if (w->mode == SYS32_STATE_LOAD && !rf5c68_state_set(&pcm, block)) w->good = false;
    SYS32_STATE(w, ym_done);
    SYS32_STATE(w, pcm_done);
    sys32_state_values(w, pcm_last, 4, 4);
}
