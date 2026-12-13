/* The waits of the 68000, jumped (docs/SEGA_32X.md, section 4). Included in the staged glue.c, which keeps the 68000's clock and its continuation.
 *
 * Between two interrupts a 68000 that comes back to the same branch with the same registers and the same prefetched words, having written nothing and read only its own RAM and the cartridge, will do the
 * same again until something else writes that RAM. All the machine sees of it then is its clock. The bus cycles, internal clocks and instruction ends of one turn are noted; while the program sleeps its
 * continuation stays at the head of the loop, and each budget the scheduler gives walks that list with the same stops. It is put back where it stands before anything it could notice: an interrupt, a
 * write of the Z80 to main RAM, the last line of the frame (so no state ever holds a sleeping 68000). The turn under way is then run again up to there, with the clocks it had. */
#include "md_prefetch.h"
#include "s32x_md.h"

extern int rr_md_exact;
enum { W68_OPS = 96, W68_FAR = 64, W68_REST = 30 };                        /* a longer turn, or a branch further back, is run */
enum { W68_BUS, W68_IDLE, W68_END };                                    /* a bus cycle; internal clocks; what is left at the end of an instruction */
uint32_t rr_md_cpu_transaction;
uint64_t rr_s32x_main_jumped;
static struct {
    struct { uint8_t kind, access; uint16_t clocks; } op[W68_OPS];
    M68KState cpu;
    RrMdPrefetch queue;
    unsigned count, tries, rest;
    bool recording, other;                                              /* other: this turn did something a wait does not */
    bool asleep;
    unsigned at, how, left;                                             /* stopped before op `at`, the kind of stop, and the internal clocks not yet passed */
    uint32_t since;                                                     /* the clock at that stop: the Z80's bus cycles may move it */
    bool returning, hold;                                               /* running again up to `replay` ops further; then stop there */
    unsigned replay;
    int32_t passed;                                                     /* instructions of the jumped turns in this frame, not yet in the counts of the process */
} w68;

static void w68_note(unsigned kind, unsigned clocks)
{
    if (!w68.recording) return;
    if (w68.count == W68_OPS || rr_cpu_bus_locked || clocks > 0xffff) { w68.recording = false; return; }
    w68.op[w68.count].kind = (uint8_t)kind;
    w68.op[w68.count].access = 0;
    w68.op[w68.count++].clocks = (uint16_t)clocks;
}
static void w68_read(uint32_t a)
{
    if (!w68.recording) return;
    if (a < 0xe00000 && (a < 0x880000 || a >= 0xa00000)) w68.other = true;
    if (w68.count) w68.op[w68.count - 1].access = 1;
}
void rr_s32x_main_busy(void) { w68.other = true; }
/* On the host's side, before the first line of a frame and after the last: nothing of one frame is kept for the next, so that a state taken between two needs none of this. The counts of the process go on
   through a replay: they are added here, and never in the stack of a paused processor, which a snapshot holds. */
void rr_s32x_main_frame(void)
{
    g_native_insn_count += (uint64_t)(int64_t)w68.passed;
    rr_s32x_main_jumped += (uint64_t)(int64_t)w68.passed;
    w68.passed = 0;
    w68.recording = false;
    w68.tries = w68.rest = 0;
}

/* Nothing this 68000 could notice happens before the next budget is asked for. */
static bool w68_quiet(void)
{
    const GVDP *v = &g_machine.vdp;
    return !v->rr_irq.vint_stage && gvdp_irq_level(v) <= ((g_cpu.SR >> 8) & 7u) && v->scanline != RR_MD_LINES - 1 && !gvdp_dma_blocks_cpu(v) && s_main_cpu_divisor == 1 && !s_own_vint_latched;
}

/* Clocks of the Z80's bus cycles that passed during internal work overlap it, as in rr_md_cpu_idle. */
static void w68_overlap(void)
{
    if (w68.how != W68_IDLE) return;
    uint32_t over = g_audio_cycle_counter - w68.since;
    if (over > w68.left) over = w68.left;
    w68.left -= over;
    g_cycle_accumulator += over;
    w68.since = g_audio_cycle_counter;
}

/* The budget just given, walked: the stops are those of rr_md_cpu_bus_wait, rr_md_cpu_idle and check_cycle_budget. */
static void w68_walk(void)
{
    const bool split = machine_main_bus_split();
    w68_overlap();
    for (;;) {
        if (w68.at == w68.count) w68.at = 0;
        const unsigned kind = w68.op[w68.at].kind;
        const uint32_t elapsed = g_audio_cycle_counter - s_budget_cyc_seen;
        unsigned clocks = w68.op[w68.at].clocks;
        if (kind == W68_BUS) {
            if (split && elapsed >= (uint32_t)s_cycle_budget) { w68.how = kind; break; }
            rr_md_cpu_transaction = g_audio_cycle_counter;
            if (w68.op[w68.at].access) { ++s_watchdog_counter; g_hybrid_cycle_counter += CYCLES_PER_BUS_ACCESS; }
        } else if (kind == W68_IDLE) {
            if (w68.how != W68_IDLE) { w68.how = W68_IDLE; w68.left = clocks; }
            clocks = w68.left;
            if (split && clocks && elapsed >= (uint32_t)s_cycle_budget) break;
            if (split && clocks > (uint32_t)s_cycle_budget - elapsed) {
                clocks = (uint32_t)s_cycle_budget - elapsed;
                w68.left -= clocks; g_audio_cycle_counter += clocks; g_cycle_accumulator += clocks;
                continue;
            }
        }
        g_audio_cycle_counter += clocks; g_cycle_accumulator += clocks;
        w68.how = W68_END;
        ++w68.at;
        if (kind != W68_END) continue;
        ++w68.passed;
        s_cycle_budget -= (int32_t)(g_audio_cycle_counter - s_budget_cyc_seen);
        s_budget_cyc_seen = g_audio_cycle_counter;
        if (s_cycle_budget <= 0) { s_watchdog_counter = 0; ++g_chunk_yield_count; if (w68.at == w68.count) w68.at = 0; break; }
    }
    w68.since = g_audio_cycle_counter;
    s_yield_site = GLUE_YIELD_BUDGET;
}

/* Awake: the clocks go back to the head of the turn under way, and the continuation runs it up to where the list stood. */
static void w68_wake(void)
{
    uint32_t done = 0, ends = 0, accesses = 0;
    w68_overlap();
    for (unsigned i = 0; i < w68.at; ++i) { done += w68.op[i].clocks; ends += w68.op[i].kind == W68_END; accesses += w68.op[i].access; }
    if (w68.how == W68_IDLE) done += w68.op[w68.at].clocks - w68.left;
    g_audio_cycle_counter -= done; g_cycle_accumulator -= done;
    w68.passed -= (int32_t)ends;
    s_watchdog_counter -= accesses; g_hybrid_cycle_counter -= accesses * CYCLES_PER_BUS_ACCESS;
    w68.asleep = w68.recording = false;
    w68.replay = w68.at;
    w68.returning = w68.at || w68.how != W68_END;
}
static void w68_arrived(void)
{
    w68.returning = false;
    if (!w68.hold) return;
    w68.hold = false;
    fiber_switch(s_main_fiber);
}
/* The Z80 is about to write main RAM. */
void rr_s32x_main_wake(void)
{
    if (!w68.asleep) return;
    w68_wake();
    if (!w68.returning) return;
    w68.hold = true;
    fiber_t caller = s_main_fiber;
    s_main_fiber = fiber_current();
    fiber_switch(s_game_fiber);
    s_main_fiber = caller;
}
/* Asked by glue_run_game_chunk, the budget set: true when the list passed it. */
static bool w68_chunk(void)
{
    if (!w68.asleep) return false;
    if (w68_quiet()) { w68_walk(); return true; }
    w68_wake();
    return false;
}

/* On the 68000's own continuation. The program is back at the target of a branch a little before. */
static void w68_head(void)
{
    if (!rr_s32x_jumps() || rr_md_exact) return;
    if (w68.rest) { --w68.rest; return; }
    if (w68.recording && g_cpu.PC == w68.cpu.PC) {
        if (!memcmp(&g_cpu, &w68.cpu, sizeof g_cpu) && !memcmp(&rr_md_prefetch, &w68.queue, sizeof w68.queue) && !w68.other) {
            if (s_interleave_active && !s_in_vblank_service && !s_irq_cycle_debt && !rr_md_cpu_stopped && w68_quiet()) {
                w68.asleep = true; w68.recording = false;
                w68.at = 0; w68.how = W68_END;
                w68_walk();
                fiber_switch(s_main_fiber);
                return;
            }
        } else if (++w68.tries > 3) { w68.tries = 0; w68.rest = W68_REST; w68.recording = false; return; }
    }
    w68.cpu = g_cpu; w68.queue = rr_md_prefetch;
    w68.count = 0; w68.other = false; w68.recording = true;
}
static bool w68_runs_again(void) { return w68.returning; }
/* A bus cycle or internal clocks of the turn run again: true when it is passed already. */
static bool w68_again(unsigned kind, unsigned clocks)
{
    if (!w68.returning) return false;
    if (!w68.replay) { if (kind == W68_BUS || w68.how != W68_IDLE) w68_arrived(); return false; }
    --w68.replay;
    if (kind == W68_BUS) rr_md_cpu_transaction = g_audio_cycle_counter;
    g_audio_cycle_counter += clocks; g_cycle_accumulator += clocks; rr_cpu_bus_cycles += clocks;
    return true;
}
/* The internal clocks it stood in: what is left of them, the Z80's bus cycles since then taken off. */
static unsigned w68_rest_of(unsigned clocks)
{
    if (!w68.returning) return clocks;
    const unsigned part = clocks - w68.left;
    clocks = w68.left;
    g_audio_cycle_counter += part; g_cycle_accumulator += part; rr_cpu_bus_cycles += part;
    const uint32_t before = g_audio_cycle_counter;
    w68_arrived();
    uint32_t over = g_audio_cycle_counter - before;                     /* it was held there */
    if (over > clocks) over = clocks;
    rr_cpu_bus_cycles += over; g_cycle_accumulator += over;
    return clocks - over;
}
/* An instruction ended: true when that was one run again, whose budget is already counted. */
static bool w68_end(void)
{
    if (!w68.returning) return false;
    if (!w68.replay) { w68_arrived(); return false; }                  /* not where it stood: it cannot be, the turn is the same */
    if (!--w68.replay && w68.how == W68_END) w68_arrived();
    return true;
}
