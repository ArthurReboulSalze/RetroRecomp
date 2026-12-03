/* The runner of one Z80 of an arcade board: see z80_board_cpu.h. MIT, Retro-Recomp.
 *
 * Compiled once per Z80 with RR_BZ_INDEX (its number) and RR_BZ_OPCODES (1: a view of its own for the instruction fetches). The pinned core is
 * included, not linked: its functions are static here. retrorecomp/z80_boards.py stages `z80_core.inc` and writes `z80_steps.inc`. */
#include <stdlib.h>
#include <string.h>
#include "z80_board_cpu.h"
#ifndef RR_BZ_INDEX
#error "RR_BZ_INDEX is the number of the Z80 this file is compiled for"
#endif
#ifndef RR_BZ_OPCODES
#define RR_BZ_OPCODES 0
#endif
#define BZ_JOIN(index,name) rr_bz##index##_##name
#define BZ_NAME(index,name) BZ_JOIN(index,name)
#define BZ(name) BZ_NAME(RR_BZ_INDEX,name)
#if RR_BZ_OPCODES
#define BZ_DECLARE(n) RR_BOARD_Z80_OPCODES(n)
#else
#define BZ_DECLARE(n) RR_BOARD_Z80(n)
#endif
#define BZ_DECLARE_(n) BZ_DECLARE(n)
BZ_DECLARE_(RR_BZ_INDEX)

static uint64_t native_count, interpreted_count;
static int force_reference, observe = 1;

/* The core talks to the board directly. */
#define Z80_EXPORT static
#define Z80_READ_BYTE(U, A) BZ(read)((uint16_t)(A))
#define Z80_WRITE_BYTE(U, A, V) BZ(write)((uint16_t)(A), (uint8_t)(V))
#if RR_BZ_OPCODES
#define RR_BZ_FETCH(A) BZ(fetch)((uint16_t)(A))
#else
#define RR_BZ_FETCH(A) BZ(read)((uint16_t)(A))
#endif
#define RR_BZ_ACKNOWLEDGE() BZ(irq_acknowledge)()
struct z80;
typedef struct { unsigned mask; uint8_t bytes[4]; unsigned (*execute)(struct z80 *); } RrBoardZ80Step;
static void note_interpreted(uint16_t pc);
#if defined(__GNUC__) || defined(__clang__)
#pragma GCC diagnostic ignored "-Wunused-function"
#endif
#include "z80_core.inc"

static z80 cpu;
static uint64_t clock_now, step_start;
static unsigned waits;
static int held, running, stop;

/* --- where interpreted instructions ran ---------------------------------------------------------------------------------- */
#define SEEN_LIMIT 4096
typedef struct { uint16_t pc; uint8_t bytes[4]; } ram_seen_t;
static uint32_t rom_seen[SEEN_LIMIT];
static ram_seen_t ram_seen[SEEN_LIMIT];
static unsigned rom_seen_count, ram_seen_count;
static uint64_t seen_truncated;

static void note_interpreted(uint16_t pc)
{
    ++interpreted_count;
    if (!observe) return;
    uint32_t offset;
    if (BZ(code_location)(pc, &offset)) {
        unsigned low = 0, high = rom_seen_count;
        while (low < high) { const unsigned middle = (low + high) / 2; if (rom_seen[middle] < offset) low = middle + 1; else high = middle; }
        if (low < rom_seen_count && rom_seen[low] == offset) return;
        if (rom_seen_count == SEEN_LIMIT) { ++seen_truncated; return; }
        memmove(rom_seen + low + 1, rom_seen + low, (rom_seen_count - low) * sizeof rom_seen[0]);
        rom_seen[low] = offset; ++rom_seen_count;
        return;
    }
    ram_seen_t value = {pc, {0}};
    for (unsigned n = 0; n < 4; ++n) if (!BZ(code_byte)((uint16_t)(pc + n), 0, &value.bytes[n])) return;
    unsigned low = 0, high = ram_seen_count;            /* sorted: a play may ask at every interpreted instruction */
    while (low < high) {
        const unsigned middle = (low + high) / 2;
        const int order = ram_seen[middle].pc != pc ? (ram_seen[middle].pc < pc ? -1 : 1) : memcmp(ram_seen[middle].bytes, value.bytes, 4);
        if (!order) return;
        if (order < 0) low = middle + 1; else high = middle;
    }
    if (ram_seen_count == SEEN_LIMIT) { ++seen_truncated; return; }
    memmove(ram_seen + low + 1, ram_seen + low, (ram_seen_count - low) * sizeof ram_seen[0]);
    ram_seen[low] = value; ++ram_seen_count;
}

static void report_seen(FILE *file)
{
    fputs("\"rom\":[", file);
    for (unsigned n = 0; n < rom_seen_count; ++n) fprintf(file, "%s%lu", n ? "," : "", (unsigned long)rom_seen[n]);
    fputs("],\"ram\":[", file);
    for (unsigned n = 0; n < ram_seen_count; ++n)
        fprintf(file, "%s{\"address\":%u,\"bytes\":\"%02x%02x%02x%02x\"}", n ? "," : "", (unsigned)ram_seen[n].pc, (unsigned)ram_seen[n].bytes[0],
                (unsigned)ram_seen[n].bytes[1], (unsigned)ram_seen[n].bytes[2], (unsigned)ram_seen[n].bytes[3]);
    fprintf(file, "],\"truncated\":%llu", (unsigned long long)seen_truncated);
}

static void each_seen(void (*rom)(uint32_t), void (*ram)(uint16_t, const uint8_t[4]))
{
    for (unsigned n = 0; n < rom_seen_count; ++n) rom(rom_seen[n]);
    for (unsigned n = 0; n < ram_seen_count; ++n) ram(ram_seen[n].pc, ram_seen[n].bytes);
}

/* --- steps ----------------------------------------------------------------------------------------------------------------- */
static uint8_t core_port_in(z80 *z, uint16_t port) { (void)z; return BZ(port_in)(port); }
static void core_port_out(z80 *z, uint16_t port, uint8_t value) { (void)z; BZ(port_out)(port, value); }

static unsigned run_step(void)
{
    step_start = clock_now;
    waits = 0;
    /* The requests first: one given since the last step is accepted before the next instruction. An acceptance is a step. */
    unsigned used = process_interrupts(&cpu);
    if (!used) used = rr_bz_instruction(&cpu);
    used += waits;
    clock_now += used;
    return used;
}

static void enter(const char *what)
{
    if (running) { fprintf(stderr, "Z80 %d of the board: %s called from its own board function\n", RR_BZ_INDEX, what); fflush(stderr); exit(4); }
}
static void op_init(void)
{
    enter("init");
    z80_init(&cpu);
    cpu.port_in = core_port_in; cpu.port_out = core_port_out;
    clock_now = step_start = 0; waits = 0; held = stop = 0;
}
static void op_reset(void)
{
    enter("reset");
    const uint8_t level = (uint8_t)(cpu.irq_pending & Z80_ASSERT);
    z80_reset(&cpu);
    cpu.irq_pending = level;                    /* a request pulsed before the reset is lost, the line keeps its level */
}
static unsigned op_step(void)
{
    enter("step");
    running = 1; stop = 0;
    const unsigned used = run_step();
    running = 0; stop = 0;
    return used;
}
static uint64_t op_run_until(uint64_t clock)
{
    if (clock_now >= clock) return clock_now;
    enter("run_until");
    if (held) return step_start = clock_now = clock;
    running = 1; stop = 0;
    while (clock_now < clock && !stop) run_step();
    running = 0; stop = 0;
    return clock_now;
}
static uint64_t op_now(void) { return running ? step_start : clock_now; }
static void op_end_slice(void) { if (running) stop = 1; }
static void op_wait(unsigned t_states) { if (running) waits += t_states; }
static void op_set_irq(int asserted) { if (asserted) z80_assert_irq(&cpu, 0xff); else cpu.irq_pending &= (uint8_t)~Z80_ASSERT; }
static void op_pulse_irq(void) { z80_pulse_irq(&cpu, 0xff); }
static void op_pulse_nmi(void) { z80_pulse_nmi(&cpu); }
static void op_hold(int on) { held = on != 0; if (held) op_end_slice(); }
static int op_halted(void) { return cpu.halted; }

/* --- state ----------------------------------------------------------------------------------------------------------------- */
#define STATE_VERSION 1u
static uint8_t *put(uint8_t *at, uint64_t value, unsigned bytes) { for (unsigned n = 0; n < bytes; ++n) *at++ = (uint8_t)(value >> (8 * n)); return at; }
static uint64_t take(const uint8_t **at, unsigned bytes)
{
    uint64_t value = 0;
    for (unsigned n = 0; n < bytes; ++n) value |= (uint64_t)*(*at)++ << (8 * n);
    return value;
}
static void op_state_get(uint8_t *block)
{
    enter("state_get");
    memset(block, 0, RR_BOARD_Z80_STATE_BYTES);
    uint8_t *p = put(block, STATE_VERSION, 4);
    p = put(p, clock_now, 8);
    const uint16_t words[] = {cpu.af, cpu.bc, cpu.de, cpu.hl, cpu.ix, cpu.iy, cpu.sp, cpu.pc, cpu.a_f_, cpu.b_c_, cpu.d_e_, cpu.h_l_, cpu.mem_ptr};
    for (unsigned n = 0; n < sizeof words / sizeof words[0]; ++n) p = put(p, words[n], 2);
    const uint8_t bytes[] = {cpu.i, cpu.r, cpu.iff_delay, cpu.interrupt_mode, cpu.irq_data, cpu.irq_pending, cpu.nmi_pending,
                             cpu.iff1, cpu.iff2, cpu.halted, (uint8_t)held};
    for (unsigned n = 0; n < sizeof bytes; ++n) *p++ = bytes[n];
}
static int op_state_set(const uint8_t *block)
{
    enter("state_set");
    const uint8_t *p = block;
    if (take(&p, 4) != STATE_VERSION) return 0;
    const uint8_t *flags = block + 4 + 8 + 13 * 2;
    if (flags[2] > 1 || flags[3] > 2 || flags[5] > 3 || flags[6] > 3 || flags[7] > 1 || flags[8] > 1 || flags[9] > 1 || flags[10] > 1) return 0;
    clock_now = step_start = take(&p, 8);
    uint16_t *const words[] = {&cpu.af, &cpu.bc, &cpu.de, &cpu.hl, &cpu.ix, &cpu.iy, &cpu.sp, &cpu.pc, &cpu.a_f_, &cpu.b_c_, &cpu.d_e_, &cpu.h_l_,
                               &cpu.mem_ptr};
    for (unsigned n = 0; n < sizeof words / sizeof words[0]; ++n) *words[n] = (uint16_t)take(&p, 2);
    cpu.i = flags[0]; cpu.r = flags[1]; cpu.iff_delay = flags[2]; cpu.interrupt_mode = flags[3]; cpu.irq_data = flags[4];
    cpu.irq_pending = flags[5]; cpu.nmi_pending = flags[6]; cpu.iff1 = flags[7]; cpu.iff2 = flags[8]; cpu.halted = flags[9]; held = flags[10];
    waits = 0; stop = 0;
    return 1;
}
static uint16_t op_reg(unsigned index)
{
    const uint16_t values[] = {cpu.af, cpu.bc, cpu.de, cpu.hl, cpu.ix, cpu.iy, cpu.sp, cpu.pc, cpu.a_f_, cpu.b_c_, cpu.d_e_, cpu.h_l_,
                               (uint16_t)(cpu.i << 8 | cpu.r), cpu.mem_ptr};
    return index < sizeof values / sizeof values[0] ? values[index] : 0;
}

const RrBoardZ80Ops BZ(ops) = {
    op_init, op_reset, op_step, op_run_until, op_now, op_end_slice, op_wait, op_set_irq, op_pulse_irq, op_pulse_nmi, op_hold, op_halted,
    op_state_get, op_state_set, op_reg, &native_count, &interpreted_count, &force_reference, &observe, report_seen, each_seen};
