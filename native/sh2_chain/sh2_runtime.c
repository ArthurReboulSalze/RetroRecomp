#include "sh2_runtime.h"
#include <stddef.h>

const uint8_t sh2c_lru_keep[4] = {(uint8_t)~0x38, (uint8_t)~0x26, (uint8_t)~0x15, (uint8_t)~0x0b}, sh2c_lru_set[4] = {0x00, 0x20, 0x14, 0x0b};

enum { LINE_FILL = 12 };

static Sh2StepResult result_of(Sh2BusResult r) { return r == SH2_BUS_OK ? SH2_STEP_OK : r == SH2_BUS_WAIT ? SH2_STEP_WAIT : SH2_STEP_BUS_FAULT; }
static uint8_t *page_of(Sh7604 *c, uint32_t a, bool write)
{
    a &= 0x1fffffffu;
    if (a >= 0x08000000u) return NULL;
    uint8_t *p = (write ? c->wpage : c->rpage)[a >> PAGE_SHIFT];
    return p ? p + (a & ((1u << PAGE_SHIFT) - 1)) : !write && a < 0x4000 && c->low ? c->low + a : NULL;
}
static void no_line(Sh7604 *c) { c->fl_addr = SH2C_NO_LINE; }
static bool array_line(const Sh7604 *c) { return c->fl_addr >> 29 == 6; }
void sh2c_kick(Sh7604 *c) { c->deadline = 0; }
void sh2c_after_load(Sh7604 *c) { no_line(c); c->deadline = 0; c->onchip_next = 0; memset(&c->idle, 0, sizeof c->idle); }

/* ---- waits: a loop whose turn gave back every register, wrote nothing and read at most one shared word will do the same again until that word or the time changes */
static uint64_t odd_things(const Sh7604 *c) { return c->interrupts + c->exceptions + c->dma_units; }
/* The turns after `now` that begin before the deadline, and whose shared read (if it has one) is known. */
static uint64_t turns(uint64_t now, uint64_t deadline, uint64_t period) { return deadline > now + 1 && period ? (deadline - 1 - now) / period : 0; }
static void advance(Sh7604 *c, uint64_t k, uint64_t period, uint64_t count)
{
    c->core.state.cycles += k * period;
    c->idle.at += k * period; c->idle.time += k * period;
    c->jumped += k * count;
}
_Static_assert(offsetof(Sh2State, macl) - offsetof(Sh2State, pr) == 20, "PR to MACL are six words in a row");
uint64_t sh2c_idle(Sh7604 *c, uint32_t pc, uint64_t made)
{
    Sh2State *const s = &c->core.state;
    Sh2Idle *const w = &c->idle;
    const uint64_t now = s->cycles, odd = odd_things(c), period = now - w->at, count = made - w->made;
    const uint32_t reads = w->reads - w->seen;
    const bool again = c->jump && w->pc == pc && w->odd == odd && w->other == w->known && reads <= 1 && !memcmp(w->r, s->r, sizeof w->r) && !memcmp(w->rest, &s->pr, sizeof w->rest);
    w->pc = pc; w->odd = odd; w->known = w->other; w->seen = w->reads; w->at = now; w->made = made;
    memcpy(w->r, s->r, sizeof w->r); memcpy(w->rest, &s->pr, sizeof w->rest);
    if (!again) return 0;
    uint64_t k = turns(now, c->deadline, period);
    if (reads) {
        if (!c->peer || !k || w->read_in != w->slice) return 0;
        /* The peer made all its writes up to its own time: the reads before it are known. */
        const uint64_t t = c->peer->core.state.cycles, first = w->time + period;
        const uint64_t known = t > first ? (t - first - 1) / period + 1 : 0;
        if (known < k) {
            k = known;
            w->parked = 1; w->period = period; w->count = count; w->deadline = c->deadline;
            c->deadline = 0;                            /* leaves at the head of the loop */
        }
    }
    if (k) advance(c, k, period, count);
    w->made += k * count;
    return k * count;
}
void sh2c_unpark(Sh7604 *c, uint64_t time)
{
    Sh2Idle *const w = &c->idle;
    uint64_t k = turns(c->core.state.cycles, w->deadline, w->period);
    const uint64_t first = w->time + w->period, limit = time + !c->second;          /* at the same time the first CPU's read comes before the second's write */
    const uint64_t before = limit > first ? (limit - first - 1) / w->period + 1 : 0;
    if (before < k) k = before;
    w->parked = 0;
    if (k) { advance(c, k, w->period, w->count); c->native += k * w->count; w->made += k * w->count; }
}

Sh2StepResult sh2c_external(Sh7604 *c, bool write, uint32_t a, unsigned n, uint32_t *v)
{
    uint8_t *p = page_of(c, a, write);
    if (p) {
        if (c->shared && !(write && c->locked) && c->wpage[(a & 0x1fffffffu) >> PAGE_SHIFT]) {
            if (!sh2c_in_order(c) && !c->order(c, write, a & 0x1fffffffu)) return SH2_STEP_WAIT;
            if (!write) { ++c->idle.reads; c->idle.address = a & 0x1ffffffcu; c->idle.time = c->core.state.cycles; c->idle.read_in = c->idle.slice; }
        }
        if (write) sh2c_store(p, n, *v); else *v = sh2c_load(p, n);
        c->core.state.cycles += (write ? c->wcost : c->pcost)[(a & 0x1fffffffu) >> PAGE_SHIFT];
        return SH2_STEP_OK;
    }
    unsigned cost = 0;
    ++c->idle.other;                                    /* a device that knows better takes it back */
    const Sh2BusResult r = c->device(c, write, a & 0x1fffffffu, n, v, &cost);
    if (r == SH2_BUS_OK) c->core.state.cycles += cost;
    return result_of(r);
}

static void line_replaced(Sh7604 *c)
{
    if (array_line(c)) no_line(c);                  /* a fill may take the way the code runs from */
    else if (c->fl_addr != SH2C_NO_LINE) {
        const Sh7604CacheSet *set = &c->cache.set[c->fl_set];
        if (!(set->valid >> c->fl_way & 1) || set->tag[c->fl_way] != c->fl_addr >> 10) no_line(c);
    }
}

Sh2StepResult sh2c_read(Sh7604 *c, uint32_t a, unsigned n, uint32_t *v)
{
    switch (a >> 29) {
    case 0:
        if (c->sys.cache_control & SH7604_CACHE_ENABLE) {
            const bool two = (c->sys.cache_control & 8) != 0;
            const int way = sh2c_way(&c->cache.set[(a >> 4) & 63], a);
            const bool hit = way >= (two ? 2 : 0);
            const uint8_t *line = hit ? NULL : page_of(c, a & ~15u, false);
            if (line) {
                ++c->idle.other;
                if (c->shared && c->wpage[a >> PAGE_SHIFT] && !sh2c_in_order(c) && !c->order(c, false, a)) return SH2_STEP_WAIT;
            }
            if (sh7604_cache_read(&c->cache, &c->sys, a, n, false, line, v)) {
                if (!hit) { c->core.state.cycles += LINE_FILL; line_replaced(c); }
                return SH2_STEP_OK;
            }
        }
        return sh2c_external(c, false, a, n, v);
    case 1: return sh2c_external(c, false, a, n, v);
    case 2: *v = 0; return SH2_STEP_OK;
    case 3: ++c->idle.other; if (!sh7604_cache_address_read(&c->cache, &c->sys, a, n, v)) *v = 0; return SH2_STEP_OK;
    case 6: if (!sh7604_cache_array_read(&c->cache, 0xc0000000u | (a & 0xfff), n, v)) *v = 0; return SH2_STEP_OK;
    case 7: ++c->idle.other; return sh2c_onchip_read(c, a, n, v);
    default: *v = 0; return SH2_STEP_OK;
    }
}

Sh2StepResult sh2c_write(Sh7604 *c, uint32_t a, unsigned n, uint32_t v)
{
    ++c->idle.other;
    switch (a >> 29) {
    case 0: case 1: {
        const Sh2StepResult r = sh2c_external(c, true, a, n, &v);
        if (r != SH2_STEP_OK) return r;
        if (!(a >> 29)) {
            sh7604_cache_write(&c->cache, &c->sys, a, n, v);
            if ((a & ~15u) == c->fl_addr || array_line(c)) no_line(c);
        }
        return SH2_STEP_OK;
    }
    case 2: if (sh7604_cache_purge_write(&c->cache, a, n)) c->core.state.cycles += 2; no_line(c); return SH2_STEP_OK;
    case 3: sh7604_cache_address_write(&c->cache, &c->sys, a, n, v); no_line(c); return SH2_STEP_OK;
    case 6: sh7604_cache_array_write(&c->cache, 0xc0000000u | (a & 0xfff), n, v); no_line(c); return SH2_STEP_OK;
    case 7: return sh2c_onchip_write(c, a, n, v);
    default: return SH2_STEP_OK;
    }
}

/* One fetch, the same for every path: the cache model, the states, the word. */
static Sh2StepResult fetch(Sh7604 *c, uint32_t pc, uint16_t *word)
{
    uint32_t v;
    if (pc & 1) return SH2_STEP_ADDRESS_ERROR;
    const unsigned area = pc >> 29;
    if (area == 0 && (c->sys.cache_control & SH7604_CACHE_ENABLE)) {
        const uint32_t line = pc & ~15u;
        const unsigned s = (pc >> 4) & 63;
        Sh7604CacheSet *set = &c->cache.set[s];
        const bool two = (c->sys.cache_control & 8) != 0;
        int way = sh2c_way(set, pc);
        if (two && way >= 0 && way < 2) way = -1;
        if (way < 0) {
            const uint8_t *backing = page_of(c, line, false);
            if (!backing) return SH2_STEP_BUS_FAULT;
            if (!sh7604_cache_read(&c->cache, &c->sys, pc, 2, true, backing, &v)) {          /* ID: no replacement */
                no_line(c);
                *word = (uint16_t)sh2c_load(backing + (pc & 15), 2);
                c->core.state.cycles += c->pcost[(pc & 0x1fffffffu) >> PAGE_SHIFT];
                return SH2_STEP_OK;
            }
            c->core.state.cycles += LINE_FILL;
            ++c->idle.other;                            /* a turn that fetches its code is longer than the next */
            way = sh2c_way(set, pc);
        } else
            set->lru = (uint8_t)((set->lru & sh2c_lru_keep[way]) | sh2c_lru_set[way]);
        c->fl_addr = line; c->fl_set = (uint8_t)s; c->fl_way = (uint8_t)way;
        c->fl_lru = &set->lru; c->fl_mask = sh2c_lru_keep[way]; c->fl_val = sh2c_lru_set[way];
        *word = (uint16_t)sh2c_load(set->line[way] + (pc & 15), 2);
        return SH2_STEP_OK;
    }
    no_line(c);
    if (area == 6) {                                    /* the data array: the bytes are the code, no state, no turn */
        c->fl_addr = 0xc0000000u | (pc & 0xff0); c->fl_set = (uint8_t)((pc >> 4) & 63); c->fl_way = (uint8_t)((pc >> 10) & 3);
        c->fl_lru = &c->fl_none; c->fl_mask = 0xff; c->fl_val = 0;
        *word = (uint16_t)sh2c_load(c->cache.set[c->fl_set].line[c->fl_way] + (pc & 15), 2);
        return SH2_STEP_OK;
    }
    if (area > 1) return SH2_STEP_ADDRESS_ERROR;
    const uint8_t *p = page_of(c, pc, false);
    if (!p) return SH2_STEP_BUS_FAULT;
    *word = (uint16_t)sh2c_load(p, 2);
    c->core.state.cycles += c->pcost[(pc & 0x1fffffffu) >> PAGE_SHIFT];
    return SH2_STEP_OK;
}

int sh2c_fetch_word(Sh7604 *c, uint32_t pc, uint32_t want)
{
    const uint64_t before = c->core.state.cycles;
    uint16_t word;
    if (fetch(c, pc, &word) != SH2_STEP_OK) { c->core.state.cycles = before; c->mcost = 0; c->word = 0; return -2; }
    const int cost = (int)(c->core.state.cycles - before);
    c->core.state.cycles = before;
    c->word = word;
    if (word == want) return cost;
    c->mcost = cost;
    return -1;
}

/* The line the run was made from: checked whole (the words of the run in it), in the bytes the CPU fetches. */
int sh2c_fetch_line(Sh7604 *c, const Sh2Line *g, uint32_t pc)
{
    int cost = 0;
    if (c->fl_addr != (pc & ~15u)) {
        const uint64_t before = c->core.state.cycles;
        uint16_t word;
        if (fetch(c, pc, &word) != SH2_STEP_OK) { c->core.state.cycles = before; c->mcost = 0; return -2; }
        cost = (int)(c->core.state.cycles - before);
        c->core.state.cycles = before;
        if (c->fl_addr == SH2C_NO_LINE) { c->mcost = cost; c->word = word; return -1; }     /* fetched, but not from a cache line */
    } else
        *c->fl_lru = (uint8_t)((*c->fl_lru & c->fl_mask) | c->fl_val);
    const uint8_t *bytes = c->cache.set[c->fl_set].line[c->fl_way];
    uint64_t a, b;
    memcpy(&a, bytes, 8); memcpy(&b, bytes + 8, 8);
    c->word = (uint16_t)sh2c_load(bytes + (pc & 15), 2);
    if (!(((a ^ g->w0) & g->m0) | ((b ^ g->w1) & g->m1))) return cost;
    c->mcost = cost;
    return -1;
}

/* ---- the interpreter: the core's, through the same accesses */
/* The core turns a fault of its bus into one of its steps: both end as an address error (`raise`). */
static Sh2BusResult bus_result(Sh2StepResult r) { return r == SH2_STEP_OK ? SH2_BUS_OK : r == SH2_STEP_WAIT ? SH2_BUS_WAIT : SH2_BUS_FAULT; }
static Sh2BusResult bus_read(void *user, uint32_t a, unsigned n, uint32_t *v) { return bus_result(sh2c_read(user, a, n, v)); }
static Sh2BusResult bus_write(void *user, uint32_t a, unsigned n, uint32_t v) { return bus_result(sh2c_write(user, a, n, v)); }
static Sh2BusResult bus_fetch(void *user, uint32_t a, uint16_t *w) { (void)a; *w = ((Sh7604 *)user)->word; return SH2_BUS_OK; }

void sh2c_init(Sh7604 *c, bool slave)
{
    const Sh2Bus bus = {bus_read, bus_write, bus_fetch};
    sh2_init(&c->core, &bus, c);
    sh2c_onchip_power_on(c, slave);
    no_line(c);
}

void sh2c_reset(Sh7604 *c, bool slave, uint64_t now)
{
    memset(&c->cache, 0, sizeof c->cache);
    memset(&c->divu, 0, sizeof c->divu);
    memset(&c->dma, 0, sizeof c->dma); memset(c->breaks, 0, sizeof c->breaks);
    c->started = c->fault = c->irq_level = c->irq_vector = c->irl = c->dreq = 0;
    c->dma_unit = c->dma_done = c->dma_held = c->dma_due = c->reset_request = 0;
    c->dma_next = 0;
    memset(&c->idle, 0, sizeof c->idle);
    sh2c_init(c, slave);
    c->core.state.cycles = c->frt.cycles = c->sys.watchdog_clocks = c->sys.serial_clock = c->bsc_clock = now;
    c->core.state.sr = 0xf0;
}

static void raise(Sh7604 *c, Sh2StepResult why)
{
    Sh2State *s = &c->core.state;
    c->started = 0;
    if (why == SH2_STEP_UNSUPPORTED) { c->fault = s->delay_pending ? 6 : 4; c->fault_pc = s->delay_pending ? s->delay_target : s->pc; }
    else if (why == SH2_STEP_SLOT_ILLEGAL) { c->fault = 6; c->fault_pc = s->delay_target; }
    else { c->fault = 9; c->fault_pc = s->delay_pending ? s->delay_target : s->pc + 2; }
    c->core.mac_opcode = 0; c->core.byte_write_opcode = 0;
}

static Sh2StepResult interpret(Sh7604 *c)
{
    Sh2State *s = &c->core.state;
    if (!c->started) {
        const Sh2StepResult r = fetch(c, s->pc, &c->word);
        if (r != SH2_STEP_OK) { raise(c, r); return SH2_STEP_OK; }
        c->started = 1;
        if (c->observe) c->observe(c, s->pc, c->word, s->delay_pending);
    } else if (c->started == 3) {                                   /* a run fetched it: not its words, or no entry there */
        c->started = 1;
        if (c->observe) c->observe(c, s->pc, c->word, s->delay_pending);
    }
    bool used;
    const uint32_t mask = s->sr & 0xf0;
    c->locked = (c->word & 0xf0ff) == 0x401b;
    const Sh2StepResult r = sh2_step_with_fallback(&c->core, NULL, &used);
    c->locked = 0;
    if (r == SH2_STEP_OK) {
        c->started = 0; ++c->interpreted;
        if ((s->sr & 0xf0) != mask || s->sleeping) sh2c_kick(c);
        return r;
    }
    if (r == SH2_STEP_WAIT) { c->started = 2; return r; }            /* begun here, finished here: the fetched word may not be the run's */
    raise(c, r);
    sh2c_kick(c);
    return SH2_STEP_OK;
}

/* Another run for the instruction a run just fetched in vain: the first whose words are those of the line it was fetched from, whole. */
static unsigned version_at(const Sh7604 *c, uint32_t at)
{
    if (!c->versions) return UINT16_MAX;
    for (unsigned i = c->versions->first[at & 0xfff]; i < c->versions->first[(at & 0xfff) + 1]; ++i) if (c->versions->item[i].at == at) return i;
    return UINT16_MAX;
}
static Sh2Run version_of(const Sh7604 *c)
{
    const uint32_t pc = c->core.state.pc, at = pc | c->core.state.delay_pending;
    unsigned i = version_at(c, at);
    if (i == UINT16_MAX || c->fl_addr != (pc & ~15u)) return NULL;
    uint64_t a, b;
    memcpy(&a, c->cache.set[c->fl_set].line[c->fl_way], 8); memcpy(&b, c->cache.set[c->fl_set].line[c->fl_way] + 8, 8);
    for (; i < c->versions->first[(at & 0xfff) + 1]; ++i) {
        const Sh2Line *g = c->versions->item[i].line;
        if (c->versions->item[i].at == at && !(((a ^ g->w0) & g->m0) | ((b ^ g->w1) & g->m1))) return c->versions->item[i].run;
    }
    return NULL;
}

Sh2StepResult sh2c_run(Sh7604 *c, uint64_t until, bool use_native)
{
    Sh2State *s = &c->core.state;
    c->until = until;
    ++c->idle.slice;
    for (;;) {
        Sh2StepResult r;
        if (c->core.interrupt_stage) { r = sh2_interrupt(&c->core, 0, 0); if (r != SH2_STEP_OK) return r; ++c->interrupts; continue; }
        if (c->fault) { r = sh2_exception(&c->core, c->fault, c->fault_pc); if (r != SH2_STEP_OK) return r; c->fault = 0; ++c->exceptions; continue; }
        if (c->dma_unit) { r = sh2c_dma(c); if (r != SH2_STEP_OK) { ++c->waits; return r; } continue; }
        bool hold = false;
        if (!c->started && !s->delay_pending) {
            if (s->cycles >= c->until) return SH2_STEP_OK;
            if (s->cycles >= c->onchip_next) {
                sh2c_onchip(c);
                if (c->dma_due && s->cycles >= c->dma_next) { r = sh2c_dma(c); if (r != SH2_STEP_OK) { ++c->waits; return r; } continue; }
            }
            if (c->irq_level > ((s->sr >> 4) & 15)) {
                if (!s->irq_inhibit) {
                    const uint8_t level = c->irq_level, vector = c->irq_vector;
                    if (c->accepted) c->accepted(c, level, vector);
                    r = sh2_interrupt(&c->core, level, vector);
                    if (r != SH2_STEP_OK) return r;
                    ++c->interrupts;
                    continue;
                }
                hold = true;
            }
            if (s->sleeping) { if (c->onchip_next < c->until) { s->cycles = c->onchip_next; continue; } s->cycles = c->until; return SH2_STEP_OK; }
            s->irq_inhibit = false;
        }
        else hold = c->irq_level > ((s->sr >> 4) & 15);      /* a retried instruction or a slot: one instruction, then the interrupt is looked at again */
        c->deadline = hold ? 0 : c->until < c->onchip_next ? c->until : c->onchip_next;
        Sh2Run run = use_native && c->started < 2 ? sh2c_lookup(c, s->pc) : NULL;
        if (use_native && c->started == 3 && (run = version_of(c))) c->started = 1;             /* fetched: it goes on from there */
        r = run ? run(c) : SH2_STEP_NATIVE_MISS;
        if (c->idle.parked) return SH2_STEP_OK;
        if (r == SH2_STEP_NATIVE_MISS) {          /* no run here, or none that starts at this slot: the interpreter, counted */
            c->started = c->started == 3 ? 3 : c->started != 0;
            do r = interpret(c); while (r == SH2_STEP_OK && !c->fault && ((s->cycles < c->deadline && !hold && !use_native) || (s->delay_pending && !use_native)));
        }
        if (r == SH2_STEP_WAIT) {
            if (c->started == 1 && version_at(c, s->pc | s->delay_pending) != UINT16_MAX) c->started = 3;              /* the retry looks for its own version again */
            ++c->waits;
            return r;
        }
        if (r != SH2_STEP_OK) raise(c, r);
    }
}
