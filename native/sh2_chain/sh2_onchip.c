/* The on-chip modules of one SH7604: which register an access reaches, the interrupt controller, the DMA transfers, and one time at which they must
   be looked at again. The registers of the timers, the bus controller, the divider and the DMAC are the pinned core's models; the arbitration
   and the transfers are written from the SH7604 Hardware Manual (sections 4.3, 5 and 9). Not modelled: NMI, user breaks (their registers only keep their words), external interrupt
   vectors, the serial interface's interrupts and receiver, DACK and single address mode, standby. An access that reaches nothing is counted. */
#include "sh2_runtime.h"

enum { DMA_FAULT_VECTOR = 10, DE = 1, TE = 2, IE = 4, SINGLE = 8, BURST = 0x10, EDGE = 0x40, AUTO = 0x200, ADDRESS_ERROR_FLAG = 4 };
enum { IPRA_DIVU = 12, IPRA_DMAC = 8, IPRA_WDT = 4, IPRB_FRT = 8 };
enum { VECTORS_FRT = 2, VECTORS_FRT_OVERFLOW = 3, VECTORS_WDT = 4 };

void sh2c_attention(Sh7604 *c) { c->onchip_next = 0; sh2c_kick(c); }
void sh2c_irl(Sh7604 *c, unsigned level) { if (c->irl != level) { c->irl = (uint8_t)level; sh2c_attention(c); } }
void sh2c_dreq(Sh7604 *c, unsigned channel, bool on)
{
    const uint8_t bit = (uint8_t)(1u << channel), now = (uint8_t)(on ? c->dreq | bit : c->dreq & ~bit);
    if (now != c->dreq) { c->dreq = now; sh2c_attention(c); }
}

void sh2c_onchip_power_on(Sh7604 *c, bool slave)
{
    sh7604_system_power_on(&c->sys);
    sh7604_frt_power_on(&c->frt);
    sh7604_bsc_power_on(&c->bsc, slave);
    c->onchip_next = 0;
}

static void bus_timer(Sh7604 *c, uint64_t now) { sh7604_bsc_advance(&c->bsc, now - c->bsc_clock); c->bsc_clock = now; }
static void watchdog(Sh7604 *c, uint64_t now)
{
    const Sh7604WatchdogEvent event = sh7604_system_advance_watchdog(&c->sys, now);
    if (event != SH7604_WATCHDOG_NONE) c->reset_request = (uint8_t)event;          /* the board resets the chip, or says it cannot */
}

void sh2c_settle(Sh7604 *copy)
{
    const uint64_t now = copy->core.state.cycles;
    uint32_t enable;
    sh7604_frt_read(&copy->frt, SH7604_FRT_BASE, 1, now, &enable);                 /* its first register has no effect when read */
    sh7604_system_advance_watchdog(&copy->sys, now);
    sh7604_system_advance_serial(&copy->sys, now);
    bus_timer(copy, now);
}

/* ---- registers */
/* The user break controller (6.2): words, alone or in pairs, with their reserved bits at 0. Programs use them as storage; a break asked for is counted. */
static uint16_t break_bits(uint32_t a)
{
    if (a < 0x48 || (a >= 0x60 && a < 0x68) || (a >= 0x70 && a < 0x78)) return 0xffff;
    return a == 0x48 || a == 0x68 ? 0x00ff : a == 0x78 ? 0xf4dc : 0;
}
static bool break_register(Sh7604 *c, bool write, uint32_t a, unsigned n, uint32_t *v)
{
    a &= 0xff;
    if (a < 0x40 || a >= 0x7a || !break_bits(a & ~1u)) return false;
    for (unsigned i = 0; i < n; i += 2) {
        const uint16_t bits = break_bits(a + i);
        uint8_t *p = bits ? c->breaks + (a + i - 0x40) : NULL;
        const unsigned shift = 8 * (n - 2 - i);
        if (write && p) sh2c_store(p, 2, *v >> shift & bits);
        if (write && (a + i == 0x48 || a + i == 0x68) && (*v >> shift & 0xc0)) ++c->refused;      /* CPx: a break is wanted */
        if (!write) *v = (i ? *v : 0) | (p ? sh2c_load(p, 2) << shift : 0);
    }
    return true;
}
static bool read_one(Sh7604 *c, uint32_t a, unsigned n, uint32_t *v)
{
    if (a >= 0xffffff40u && a < 0xffffff7au) return break_register(c, false, a, n, v);
    const uint64_t now = c->core.state.cycles;
    if (a >= 0xfffffe10u && a < 0xfffffe1au) return sh7604_frt_read(&c->frt, a, n, now, v);
    if (a >= 0xfffffe80u && a < 0xfffffe90u) { watchdog(c, now); return sh7604_system_read_watchdog(&c->sys, a, n, v); }
    if (a >= 0xffffffe0u) { bus_timer(c, now); return sh7604_bsc_read(&c->bsc, a, n, v); }
    if (a < 0xfffffe06u) sh7604_system_advance_serial(&c->sys, now);
    return sh7604_dmac_read(&c->dma, a, n, v) || sh7604_system_read(&c->sys, a, n, v);
}

static bool write_one(Sh7604 *c, uint32_t a, unsigned n, uint32_t v)
{
    if (a >= 0xffffff40u && a < 0xffffff7au) return break_register(c, true, a, n, &v);
    const uint64_t now = c->core.state.cycles;
    if (a >= 0xfffffe10u && a < 0xfffffe1au) return sh7604_frt_write(&c->frt, a, n, now, v);
    if (a >= 0xfffffe80u && a < 0xfffffe90u) { watchdog(c, now); return sh7604_system_write_watchdog(&c->sys, a, n, v); }
    if (a >= 0xffffffe0u) { bus_timer(c, now); return sh7604_bsc_write(&c->bsc, a, n, v); }
    if (a < 0xfffffe06u) sh7604_system_advance_serial(&c->sys, now);
    if (sh7604_dmac_write(&c->dma, a, n, v)) {
        for (unsigned i = 0; i < 2; ++i) if (!(c->dma.channels[i].control & DE)) c->dma_held &= (uint8_t)~(1u << i);
        return true;
    }
    const Sh7604SystemWrite done = sh7604_system_write(&c->sys, a, n, v);
    if (done == SH7604_SYSTEM_CACHE_PURGE) sh7604_cache_purge(&c->cache);
    return done != SH7604_SYSTEM_UNMAPPED;
}

/* Manual, table 4.6: no longword in FE00 to FEFF, no byte in FF00 to FFFF. */
static bool wrong_size(uint32_t a, unsigned n) { return (a >= 0xffffff00u && n == 1) || (a >= 0xfffffe00u && a < 0xffffff00u && n == 4); }

Sh2StepResult sh2c_onchip_read(Sh7604 *c, uint32_t a, unsigned n, uint32_t *v)
{
    unsigned extra = 0;
    uint32_t low;
    if (wrong_size(a, n)) return SH2_STEP_ADDRESS_ERROR;
    *v = 0;
    if (sh7604_divu_read(&c->divu, a, n, c->core.state.cycles, v, &extra)) { c->core.state.cycles += extra; return SH2_STEP_OK; }
    if (read_one(c, a, n, v)) return SH2_STEP_OK;
    if (n == 2 && a < 0xffffff00u && read_one(c, a, 1, v) && read_one(c, a + 1, 1, &low)) { *v = *v << 8 | low; return SH2_STEP_OK; }     /* a module of bytes */
    *v = 0;
    ++c->refused;
    return SH2_STEP_OK;
}

Sh2StepResult sh2c_onchip_write(Sh7604 *c, uint32_t a, unsigned n, uint32_t v)
{
    unsigned extra = 0;
    const uint8_t divider = c->divu.control;
    if (wrong_size(a, n)) return SH2_STEP_ADDRESS_ERROR;
    if (sh7604_divu_write(&c->divu, a, n, c->core.state.cycles, v, &extra)) {
        c->core.state.cycles += extra;
        if ((divider | c->divu.control) & 2) sh2c_attention(c);                 /* only its overflow asks for an interrupt: now, or no more */
        return SH2_STEP_OK;
    }
    c->fl_addr = SH2C_NO_LINE;                                                  /* the cache control register may be the one */
    if (!write_one(c, a, n, v) && !(n == 2 && a < 0xffffff00u && write_one(c, a, 1, v >> 8) && write_one(c, a + 1, 1, v & 255)))
        if (a < 0xffff8000u || a >= 0xffffc000u) ++c->refused;                  /* the SDRAM mode window: nothing to keep */
    sh2c_attention(c);
    return SH2_STEP_OK;
}

/* ---- the interrupt controller: the modules ask by level, as long as their flag and its enable bit are both set */
static void ask(Sh7604 *c, unsigned level, unsigned vector)
{
    if (level > c->irq_level) { c->irq_level = (uint8_t)level; c->irq_vector = (uint8_t)(vector & 0x7f); }      /* equal levels: the first asked wins */
}

static void requests(Sh7604 *c, uint64_t now)
{
    const unsigned a = c->sys.interrupt_priority_a, b = c->sys.interrupt_priority_b;
    const uint16_t *vectors = c->sys.interrupt_vectors;
    const unsigned dmac = (a >> IPRA_DMAC) & 15, wdt = (a >> IPRA_WDT) & 15, frt = (b >> IPRB_FRT) & 15;
    uint8_t vector;
    c->irq_level = c->irq_vector = 0;
    ask(c, c->irl, 64 + c->irl / 2);                                            /* the order of table 5.4 */
    if (sh7604_divu_interrupt(&c->divu, now, &vector)) ask(c, (a >> IPRA_DIVU) & 15, vector);
    for (unsigned i = 0; i < 2; ++i) if ((c->dma.channels[i].control & (TE | IE)) == (TE | IE)) ask(c, dmac, c->dma.channels[i].vector);
    if ((c->sys.watchdog_control & 0xc0) == 0x80) ask(c, wdt, vectors[VECTORS_WDT] >> 8);
    if (sh7604_bsc_compare_irq(&c->bsc)) ask(c, wdt, vectors[VECTORS_WDT]);
    const unsigned flags = sh7604_frt_interrupt_flags(&c->frt, now);
    if (flags & 0x80) ask(c, frt, vectors[VECTORS_FRT] >> 8);
    if (flags & 0x0c) ask(c, frt, vectors[VECTORS_FRT]);
    if (flags & 0x02) ask(c, frt, vectors[VECTORS_FRT_OVERFLOW] >> 8);
}

/* ---- the next time something can ask. Too early is harmless, too late is not. */
static void earlier(uint64_t *next, uint64_t t) { if (t < *next) *next = t; }

static void timer_next(const Sh7604Frt *t, uint64_t *next)
{
    const unsigned clock = t->control & 3, shift = 3 + 2 * clock, wanted = t->enable & ~t->status & 0x0e;
    uint32_t counts = 0x10000u - t->counter;
    if (!wanted || clock == 3) return;
    const uint32_t a = (uint16_t)(t->compare[0] - t->counter) + 1u, b = (uint16_t)(t->compare[1] - t->counter) + 1u;
    if (a < counts) counts = a;
    if (b < counts) counts = b;
    earlier(next, ((t->cycles >> shift) + counts) << shift);
}

static void bus_timer_next(const Sh7604Bsc *b, uint64_t clock, uint64_t *next)
{
    static const uint16_t divisors[] = {0, 4, 16, 64, 256, 1024, 2048, 4096};
    const unsigned divider = divisors[b->rtcsr >> 3 & 7], counts = (uint8_t)(b->rtcor - b->rtcnt);
    if (!divider || (b->rtcsr & 0xc0) != 0x40) return;
    earlier(next, clock + (uint64_t)(counts ? counts : 256) * divider - b->clock_phase);
}

static unsigned dma_ready(const Sh7604 *c)
{
    unsigned asked = c->dreq | c->dma_held;
    for (unsigned i = 0; i < 2; ++i) if (c->dma.channels[i].request_source) asked &= ~(1u << i);       /* the serial interface never asks */
    return sh7604_dmac_next(&c->dma, asked);
}

void sh2c_onchip(Sh7604 *c)
{
    const uint64_t now = c->core.state.cycles;
    uint64_t next = UINT64_MAX;
    watchdog(c, now);
    bus_timer(c, now);
    requests(c, now);
    timer_next(&c->frt, &next);
    if (c->sys.watchdog_deadline) earlier(&next, c->sys.watchdog_deadline);
    bus_timer_next(&c->bsc, now, &next);
    if (c->divu.pending && c->divu.overflow && (c->divu.control & 2)) earlier(&next, c->divu.ready_cycle);
    c->dma_due = dma_ready(c) != SH7604_DMAC_NONE;
    if (c->dma_due) earlier(&next, c->dma_next);
    c->onchip_next = next > now ? next : now + 1;
}

/* ---- DMA. A unit is whole once begun: an access that waits is retried alone, with the CPU held. The transfers do not touch the cache (manual, 8.5.3).
   Burst: the CPU is held to the end. Cycle steal: the CPU runs one instruction at least between two units. Real hardware lets the CPU run
   from its cache meanwhile in both modes; this does not. */
static Sh2StepResult dma_access(Sh7604 *c, bool write, uint32_t a, unsigned n, uint32_t *v)
{
    if (a >> 30 == 0) return sh2c_external(c, write, a, n, v);
    if (a >> 29 != 7 || (a >= 0xffffff80u && a < 0xffffffc0u) || a >= 0xffffffe0u) {      /* the DMAC and the bus controller are out of its reach */
        if (!write) *v = 0;
        ++c->refused;
        return SH2_STEP_OK;
    }
    return write ? sh2c_onchip_write(c, a, n, *v) : sh2c_onchip_read(c, a, n, v);
}

static void dma_error(Sh7604 *c)
{
    c->dma.operation |= ADDRESS_ERROR_FLAG;
    c->dma_unit = 0;
    c->fault = DMA_FAULT_VECTOR;
    c->fault_pc = c->core.state.pc;
    c->core.state.sleeping = false;
    c->onchip_next = 0;
}

Sh2StepResult sh2c_dma(Sh7604 *c)
{
    if (!c->dma_unit) {
        const unsigned i = dma_ready(c);
        if (i == SH7604_DMAC_NONE) { c->onchip_next = 0; return SH2_STEP_OK; }
        const Sh7604DmaChannel *d = &c->dma.channels[i];
        const unsigned ts = d->control >> 10 & 3, align = ts == 1 ? 1 : ts ? 3 : 0;
        if ((d->source | d->destination) & align) { dma_error(c); return SH2_STEP_OK; }
        if (d->control & SINGLE) ++c->refused;                                  /* run as dual address: no board here has a DACK device */
        c->dma_unit = (uint8_t)(1 + i);
        c->dma_done = 0;
    }
    const unsigned index = c->dma_unit - 1u;
    Sh7604DmaChannel *d = &c->dma.channels[index];
    const unsigned ts = d->control >> 10 & 3, longs = ts == 3 ? 4 : 1, n = ts == 3 ? 4 : 1u << ts;
    while (c->dma_done < 2 * longs) {
        const bool write = c->dma_done >= longs;
        const unsigned k = c->dma_done % longs;
        const Sh2StepResult r = dma_access(c, write, (write ? d->destination : d->source) + 4 * k, n, &c->dma_data[k]);
        if (r == SH2_STEP_WAIT) return r;
        if (r != SH2_STEP_OK) { dma_error(c); return SH2_STEP_OK; }
        ++c->dma_done;
    }
    const unsigned size = ts == 3 ? 16 : n, from = d->control >> 12 & 3, to = d->control >> 14 & 3, gone = longs;
    d->source += ts == 3 ? 16 : from == 1 ? size : from == 2 ? 0u - size : 0;                                   /* 16 bytes: always upwards */
    d->destination += to == 1 ? size : to == 2 ? 0u - size : 0;
    d->count = !d->count || d->count > gone ? (d->count - gone) & 0xffffff : 0;                                 /* 0 is 2^24; a count that is no multiple of 4 ends too */
    if (!(d->control & AUTO)) {
        const uint8_t bit = (uint8_t)(1u << index);
        if (d->control & EDGE) { c->dreq &= (uint8_t)~bit; if (d->control & BURST) c->dma_held |= bit; }        /* one edge: a unit, or a whole burst */
    }
    if (!d->count) { d->control |= TE; c->dma_held &= (uint8_t)~(1u << index); }
    c->dma.last_channel = (uint8_t)index;
    c->dma_unit = 0;
    ++c->dma_units;
    c->dma_next = c->core.state.cycles + !(d->control & BURST);
    c->onchip_next = 0;
    if (c->dma_taken) c->dma_taken(c, index);
    return SH2_STEP_OK;
}
