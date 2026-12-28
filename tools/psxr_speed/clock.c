/* clock <thousands of instructions>: the same random instructions through the clock of psxr_translated.h and through the engine's psx_cyc.h, each on a
 * console of its own. After every one, the two consoles and their clocks must be the same, to the byte. tools/psxr_speed_selftest.py. */
#include "psxr_translated.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
uint32_t g_psx_cyc_batch, g_psx_cyc_batch_limit, g_psx_gcs_recip_q16 = 65536u, g_psx_gcs_frac, *g_psx_cyc_local_acc, g_psx_ram_mask = 0x1FFFFFu, i_stat, i_mask;
int g_psx_cyc_bb_defer, g_ls_replay_active, g_event_step_conservative, psx_in_device_service, g_psx_gcs_batch, g_psx_load_delay = 1, g_ls_mode, g_ram_read_watch_active, g_psx_guest_time_frozen;
volatile int g_ds_recording;
uint64_t psx_cycle_count, psx_next_service_cycle;
static uint8_t ram[1 << 21]; uint8_t *g_psx_ram = ram;
static unsigned slow;
int psx_load_delay_enabled(void) { return g_psx_load_delay = 1; }
/* Neither may publish the clock here: it is held back. A load that is not the main memory's goes to the engine's slow way in both. */
uint64_t psx_hr_runtime_fast_loads[3];
void psx_devices_service_to_now(void) { printf("published\n"); exit(1); }
void psx_advance_cycles_slow(uint32_t cycles) { (void)cycles; psx_devices_service_to_now(); }
uint32_t psx_cyc_load_word_slow(CPUState *cpu, uint32_t addr, uint32_t rt, uint32_t mask) { ++slow; cpu->read_absorb[rt] ^= 1u; g_psx_cyc_batch += 9u; return addr ^ mask; }
uint16_t psx_cyc_load_half_slow(CPUState *cpu, uint32_t addr, uint32_t rt, uint32_t mask) { ++slow; cpu->read_absorb[rt] ^= 2u; g_psx_cyc_batch += 7u; return (uint16_t)(addr ^ mask); }

static uint64_t s = 0x9E3779B97F4A7C15ull;
static uint32_t R(uint32_t n) { s ^= s << 13; s ^= s >> 7; s ^= s << 17; return (uint32_t)((s >> 20) % n); }
typedef struct { unsigned what; uint32_t addr, rt, mask; } Row;
static uint32_t theirs(CPUState *cpu, Row r) {      /* no guard: the names mean the engine's */
    if (r.what == 0) return psx_cyc_load_word(cpu, r.addr, r.rt, r.mask);
    if (r.what == 1) return psx_cyc_load_half(cpu, r.addr, r.rt, r.mask);
    psx_cyc_step(cpu, r.mask);
    return 0;
}
static uint32_t ours(CPUState *cpu, Row r) {
    __attribute__((cleanup(psx_cyc_bb_defer_cleanup))) int _psx_cyc_bb_guard = 1;       /* as the translator writes it; the sum stays held by main */
    psx_cyc_bb_defer_begin();
    if (r.what == 0) return psx_cyc_load_word(cpu, r.addr, r.rt, r.mask);
    if (r.what == 1) return psx_cyc_load_half(cpu, r.addr, r.rt, r.mask);
    psx_cyc_step(cpu, r.mask);
    return 0;
}
int main(int argc, char **argv) {
    static CPUState a, b;
    const int total = (argc > 1 ? atoi(argv[1]) : 1000) * 1000;
    uint32_t clock_a = 0, clock_b = 0;
    a.ld_which_t = 0x20u; a.read_fudge = 0x20u; b = a;
    for (size_t i = 0; i < sizeof ram; ++i) ram[i] = (uint8_t)R(256);
    psx_next_service_cycle = 1000; g_psx_cyc_bb_defer = 1;      /* the function around: the end of ours publishes nothing */
#ifdef RR_BREAK_CLOCK
    g_psx_gcs_recip_q16 = 32768u;       /* a scaled clock: the check of RR_CLOCK_CHECKED must stop at it */
#endif
    for (int i = 0; i < total; ++i) {
        Row r = {R(5), 0, R(32), R(3) ? (1u << R(32)) | (1u << R(32)) | (R(2) ? 1u << R(32) : 0u) : 0u};
        r.addr = (R(4) ? 0x80000000u : R(2) ? 0u : 0xA0000000u) | R(1u << 23);
        if (R(16)) r.addr &= r.what ? ~1u : ~3u; else if (R(2)) r.addr = 0x1F800000u + R(0x3000);
        g_psx_cyc_batch = clock_a; const uint32_t x = ours(&a, r); clock_a = g_psx_cyc_batch;
        g_psx_cyc_batch = clock_b; const uint32_t y = theirs(&b, r); clock_b = g_psx_cyc_batch;
        if (x != y || clock_a != clock_b || memcmp(&a, &b, sizeof a)) { printf("differ at %d (kind %u, address %08X, register %u, mask %08X)\n", i, r.what, r.addr, r.rt, r.mask); return 1; }
        if (clock_a > 1u << 30) clock_a = clock_b = 0;
    }
#ifdef psx_cyc_step
    printf("the same, %d instructions, %u by the slow way, clock %u\n", total, slow, clock_a);
#else
    printf("the engine's, %d instructions, %u by the slow way, clock %u\n", total, slow, clock_a);
#endif
    return 0;
}
