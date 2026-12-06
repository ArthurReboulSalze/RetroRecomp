/* The dispatch of the translated regions (Retro-Recomp's own code, MIT): included in the engine's cdi.c before its run loop, whose machine structure is private.
 *
 * Between two events of the machine nothing but the CPU moves, so a region may run whole instructions on its own as long as it ends before the next event: a
 * video line (the display, the CD interface, the slave processor), the timer, the end of a serial byte, the end of the slice. */

#include "cdi_regions.h"
#include "cdi_steps.h"

#define RR_HEADS 65536                          /* a power of two */
typedef struct { uint32_t region; int next; } rr_region_entry;          /* of each place; `next`: the next one of the same eight bytes' hash, number + 1 */
static rr_region_entry *rr_entry;
static int rr_head[RR_HEADS];                   /* place number + 1 */
static struct { uint32_t pc; int entry; } rr_last[RR_HEADS];       /* the entry found at an address the last time: verified again each time */

static uint32_t rr_mix(const uint8_t *code) {
    uint64_t v;
    memcpy(&v, code, 8);
    return (uint32_t)(v * 0x9e3779b97f4a7c15ull >> 48);
}

static void rr_regions_start(void) {
    rr_entry = calloc((size_t)rr_region_place_count + 1, sizeof *rr_entry);
    if (!rr_entry) return;
    for (int n = rr_region_count - 1; n >= 0; n--)
        for (int i = rr_region_codes[n].places - 1; i >= 0; i--) {
            const int place = (int)rr_region_codes[n].first + i;
            const uint32_t at = rr_mix(rr_region_codes[n].bytes + 2 * rr_region_places[place].half);
            rr_entry[place].region = (uint32_t)n;
            rr_entry[place].next = rr_head[at];
            rr_head[at] = place + 1;
        }
}

static int rr_same(int place, const uint8_t *code, uint32_t before, uint32_t after) {
    const rr_region_code *r = &rr_region_codes[rr_entry[place].region];
    const uint32_t at = 2u * rr_region_places[place].half;
    return at <= before && r->size - at <= after && !memcmp(code - at, r->bytes, r->size);
}

/* The place (its number, -1: none) whose region's bytes are those in memory around this address. Which of two that match is taken never shows in the machine, only
 * in the counts. */
static int rr_look(const uint8_t *code, uint32_t before, uint32_t after, uint32_t pc) {
    const uint32_t slot = (pc >> 1 ^ pc >> 17) & (RR_HEADS - 1);
    if (rr_last[slot].pc == pc && rr_last[slot].entry && rr_same(rr_last[slot].entry - 1, code, before, after)) return rr_last[slot].entry - 1;
    for (int i = rr_head[rr_mix(code)]; i; i = rr_entry[i - 1].next)
        if (rr_same(i - 1, code, before, after)) {
            rr_last[slot].pc = pc;
            rr_last[slot].entry = i;
            return i - 1;
        }
    return -1;
}

#ifdef RR_CDI_CHECK
#include "cdi_regions_check.inc"
#endif

/* The clocks run in regions from here; 0 when none can run: the caller then runs one instruction as before. */
static int rr_regions_run(cdi *m, long long end) {
    m68k *const c = &m->cpu;
    if (!rr_region_count || rr_cdi_interpreted_only() || c->stopped || c->halted || c->trace_pending || m->boot_reads || m->os9trace || m->no_waits || m->faults ||
        m->prof || c->sr & 0x8000 || c->ipl > (c->sr >> 8 & 7) || c->nmi_pending)
        return 0;
    if (!rr_entry) rr_regions_start();
    if (!rr_entry) return 0;
    long long budget = LINE_CLOCKS - m->line_clock;
    if (budget > end - m->clock) budget = end - m->clock;
    const long long timer = (0x10000ll - m->scc.t0) * 96 - m->scc.prescale;
    if (budget > timer) budget = timer;
    if (m->scc.tx_busy > 0 && budget > m->scc.tx_busy) budget = m->scc.tx_busy;
    if (m->scc.rx_wait > 0 && budget > m->scc.rx_wait) budget = m->scc.rx_wait;
    static rr_region k;
    if (k.c != c) {
        memset(&k, 0, sizeof k);
        k.c = c;
        k.read[0] = k.write[0] = (uintptr_t)m->ram[0];
        k.read[0x200000 >> 19] = k.write[0x200000 >> 19] = (uintptr_t)m->ram[1] - 0x200000;
        k.read[0x400000 >> 19] = (uintptr_t)m->rom - 0x400000;
        k.read_wait[0x400000 >> 19] = WAIT_ROM * RR_CLOCK;
    }
    const int y = m->vdsc.line - m->vdsc.blank_lines;
    const int display = m->vdsc.dcr[0] & 0x8000 && y >= 0 && y < m->vdsc.active_lines ? WAIT_DISPLAY : 0;
    k.read_wait[0] = k.read_wait[0x200000 >> 19] = (WAIT_DRAM_READ + display) * RR_CLOCK;
    k.write_wait = (WAIT_DRAM_WRITE + display) * RR_CLOCK;
    int total = 0;
    for (;;) {
        const uint32_t pc = c->pc, within = pc & 0x7ffff;
        const uintptr_t bank = pc & 1 || within > 0x80000 - 8 ? 0 : rr_read1(&k, pc);
        const uint8_t *const code = (const uint8_t *)(bank + pc);
        const int place = bank ? rr_look(code, within, 0x80000 - within, pc) : -1;
        if (place < 0 || 4 * rr_region_places[place].stretch > budget - total) break;
        const rr_region_code *r = &rr_region_codes[rr_entry[place].region];
        const uint32_t at = 2u * rr_region_places[place].half;
        const int entry = place - (int)r->first;
        k.fetch_wait = k.read_wait[pc >> 19];
        k.budget = ((int)budget - total) * RR_CLOCK;
        k.code = code - at;
#ifdef RR_CDI_CHECK
        rr_region_check(m, &k, r, entry, at, pc);
#else
        r->run(&k, pc - at, entry);
#endif
        if (!k.spent) break;
        total += k.spent / RR_CLOCK;
        c->rr_translated += (unsigned)(k.spent % RR_CLOCK);
    }
    return total;
}
