/* Directed checks of the on-chip modules (tools/sh2_chain_selftest.py): small programs whose answers come from the SH7604 Hardware Manual, not from the
   code under test. Test only. */
#include "sh2_runtime.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { RAM = 0x06000000, CODE = 0x06000800, HANDLER = 0x06001000, DATA = 0x06002000, STACK = 0x06030000, THROUGH = 0x20000000 };
static uint8_t ram[0x40000];
static int failed, done;
static unsigned device_reads, waits_left, taken_level, taken_vector, taken;
static uint64_t taken_at;

#define CHECK(what, got, want) do { const uint64_t g_ = (got), w_ = (want); ++done; \
    if (g_ != w_) { ++failed; printf("%s: %llx, the manual says %llx\n", what, (unsigned long long)g_, (unsigned long long)w_); } } while (0)

static Sh2BusResult device(Sh7604 *c, bool write, uint32_t a, unsigned n, uint32_t *v, unsigned *cost)
{
    (void)c; (void)a;
    if (waits_left) { --waits_left; return SH2_BUS_WAIT; }
    *cost = 1;
    if (!write) *v = 0x1000u + device_reads++;
    if (n == 2) *v &= 0xffff;
    return SH2_BUS_OK;
}

static void accepted(Sh7604 *c, unsigned level, unsigned vector)
{
    if (!taken++) { taken_level = level; taken_vector = vector; taken_at = c->core.state.cycles; }
    if (c->irl == level) sh2c_irl(c, 0);
}

static void put(uint32_t a, unsigned n, uint32_t v) { sh2c_store(ram + (a & 0x3ffff), n, v); }
static uint32_t get(uint32_t a, unsigned n) { return sh2c_load(ram + (a & 0x3ffff), n); }

/* A CPU at CODE with `words` there, NOP elsewhere; every vector leads to a handler that sleeps. */
static Sh7604 *fresh(const uint16_t *words, unsigned count)
{
    static Sh7604 *c;
    free(c);
    c = calloc(1, sizeof *c);
    for (unsigned i = 0; i < sizeof ram; i += 2) sh2c_store(ram + i, 2, 0x0009);
    for (unsigned i = 0; i < 256; ++i) put(RAM + 4 * i, 4, HANDLER);
    put(HANDLER, 2, 0x001b); put(HANDLER + 2, 2, 0xaffd); put(HANDLER + 4, 2, 0x0009);                  /* SLEEP ; BRA to it ; NOP */
    for (unsigned i = 0; i < count; ++i) put(CODE + 2 * i, 2, words[i]);
    sh2c_init(c, false);
    c->device = device;
    c->accepted = accepted;
    c->rpage[RAM >> PAGE_SHIFT] = c->wpage[RAM >> PAGE_SHIFT] = ram;
    c->pcost[RAM >> PAGE_SHIFT] = c->wcost[RAM >> PAGE_SHIFT] = 1;
    c->core.state.pc = CODE; c->core.state.r[15] = STACK; c->core.state.vbr = RAM;
    device_reads = waits_left = taken = taken_level = taken_vector = 0;
    taken_at = 0;
    return c;
}
static void on(Sh7604 *c, uint32_t a, unsigned n, uint32_t v) { if (sh2c_write(c, a, n, v) != SH2_STEP_OK) { ++failed; printf("write refused at %08x\n", a); } }
static uint32_t at(Sh7604 *c, uint32_t a, unsigned n) { uint32_t v = 0; if (sh2c_read(c, a, n, &v) != SH2_STEP_OK) { ++failed; printf("read refused at %08x\n", a); } return v; }
static void go(Sh7604 *c, uint64_t until) { while (sh2c_run(c, until, false) == SH2_STEP_WAIT) {} }

static void channel(Sh7604 *c, unsigned i, uint32_t from, uint32_t to, uint32_t count, uint32_t control)
{
    const uint32_t base = 0xffffff80u + 16 * i;
    on(c, base, 4, from); on(c, base + 4, 4, to); on(c, base + 8, 4, count); on(c, base + 12, 4, control);
}

/* 8.4.4: TAS.B reads memory around the cache and writes to both. Table 4.6: it refuses what is not memory. */
static void tas(void)
{
    static const uint16_t code[] = {0x411b, 0x0229, 0x001b};                                            /* TAS.B @R1 ; MOVT R2 ; SLEEP */
    Sh7604 *c = fresh(code, 3);
    on(c, 0xfffffe92u, 1, 0x11);                                                                        /* purge, enable */
    put(DATA, 4, 0);
    at(c, DATA, 4);                                                                                     /* the line, with zero */
    put(DATA, 1, 0x05);                                                                                 /* another master wrote */
    CHECK("TAS: the cache is stale before", at(c, DATA, 1), 0);
    c->core.state.r[1] = DATA;
    go(c, 300);
    CHECK("TAS: T from memory, not from the line", c->core.state.r[2], 0);
    CHECK("TAS: memory", get(DATA, 1), 0x85);
    CHECK("TAS: the line", at(c, DATA, 1), 0x85);
    c = fresh(code, 3);
    c->core.state.r[1] = 0xfffffe10u;
    go(c, 300);
    CHECK("TAS on an on-chip register: address error", c->exceptions, 1);
}

static void sizes(void)
{
    static const uint16_t longs[] = {0x6212, 0x001b}, bytes[] = {0x6210, 0x001b};                       /* MOV.L @R1,R2 ; MOV.B @R1,R2 */
    static const struct { const uint16_t *code; uint32_t address; unsigned errors; } row[] = {
        {longs, 0xfffffe10u, 1}, {bytes, 0xfffffe10u, 0}, {longs, 0xffffff00u, 0}, {bytes, 0xffffff00u, 1}};
    for (unsigned i = 0; i < 4; ++i) {
        Sh7604 *c = fresh(row[i].code, 2);
        c->core.state.r[1] = row[i].address;
        go(c, 300);
        CHECK("table 4.6: an access of this size on the chip", c->exceptions, row[i].errors);
    }
}

static void dma_units(void)
{
    /* 16 bytes: four longs read then four written, the source always upwards, the count by 4, TE at the end (9.2.3, 9.2.4). */
    Sh7604 *c = fresh(NULL, 0);
    on(c, 0xfffffe92u, 1, 0x11);
    for (unsigned i = 0; i < 12; ++i) put(DATA + 4 * i, 4, 0x11110000u + i);
    put(DATA + 0x100, 4, 0xdeadbeefu);
    at(c, DATA + 0x100, 4);
    channel(c, 0, DATA, DATA + 0x100, 8, 0x4e11);                                                       /* DM up, SM fixed, 16 bytes, auto, burst, DE */
    on(c, 0xffffffb0u, 4, 1);
    go(c, 1000);
    for (unsigned i = 0; i < 8; ++i) CHECK("DMA, 16 bytes: the data", get(DATA + 0x100 + 4 * i, 4), 0x11110000u + i);
    CHECK("DMA, 16 bytes: no more than asked", get(DATA + 0x120, 4), 0x00090009u);
    CHECK("DMA: the count", at(c, 0xffffff88u, 4), 0);
    CHECK("DMA: the source register", at(c, 0xffffff80u, 4), DATA + 0x20);
    CHECK("DMA: the destination register", at(c, 0xffffff84u, 4), DATA + 0x120);
    CHECK("DMA: TE", at(c, 0xffffff8cu, 4) & 2, 2);
    CHECK("DMA: the cache does not follow (8.5.3)", at(c, DATA + 0x100, 4), 0xdeadbeefu);
    CHECK("DMA: cache-through sees it", at(c, (DATA + 0x100) | THROUGH, 4), 0x11110000u);
    /* TE is cleared by a 0 only once read as 1; DE with TE set starts nothing. */
    on(c, 0xffffff8cu, 4, 0x4e11);
    CHECK("DMA: TE cleared after its read", at(c, 0xffffff8cu, 4) & 2, 0);
    /* Words downwards. */
    c = fresh(NULL, 0);
    for (unsigned i = 0; i < 4; ++i) put(DATA + 2 * i, 2, 0x2200 + i);
    channel(c, 1, DATA + 6, DATA + 0x80, 4, 0x6611);                                                    /* DM up, SM down, words, auto, burst */
    on(c, 0xffffffb0u, 4, 1);
    go(c, 1000);
    for (unsigned i = 0; i < 4; ++i) CHECK("DMA, words downwards", get(DATA + 0x80 + 2 * i, 2), 0x2203 - i);
    /* An address off its boundary: AE, and the DMA address error exception, vector 10 (table 4.3). */
    c = fresh(NULL, 0);
    put(RAM + 4 * 10, 4, HANDLER + 0x100);
    put(HANDLER + 0x100, 2, 0x001b);
    channel(c, 0, DATA + 2, DATA + 0x80, 4, 0x5a11);
    on(c, 0xffffffb0u, 4, 1);
    go(c, 200);
    CHECK("DMA address error: AE", at(c, 0xffffffb0u, 4) & 4, 4);
    CHECK("DMA address error: vector 10", c->core.state.pc, HANDLER + 0x102);
}

static void dma_modes(void)
{
    static const uint16_t counting[] = {0x7101, 0xaffd, 0x0009};                                        /* ADD #1,R1 ; BRA to it ; NOP */
    uint32_t steal, burst;
    Sh7604 *c = fresh(counting, 3);
    channel(c, 0, DATA, DATA + 0x400, 64, 0x5a01);                                                      /* longs, auto, cycle steal */
    on(c, 0xffffffb0u, 4, 1);
    while (!(c->dma.channels[0].control & 2)) go(c, c->core.state.cycles + 1);
    steal = c->core.state.r[1];
    c = fresh(counting, 3);
    channel(c, 0, DATA, DATA + 0x400, 64, 0x5a11);                                                      /* the same, burst */
    on(c, 0xffffffb0u, 4, 1);
    while (!(c->dma.channels[0].control & 2)) go(c, c->core.state.cycles + 1);
    burst = c->core.state.r[1];
    CHECK("cycle steal: the CPU runs between the units", steal > 10, 1);
    CHECK("burst: the CPU does not", burst, 0);
    /* An edge asks for one unit in cycle steal, for the whole transfer in burst; a level for as long as it is held (9.3.2, 9.3.4). */
    static const struct { uint32_t control; bool held; unsigned left; } row[] = {{0x5841, false, 3}, {0x5851, false, 0}, {0x5801, true, 0}};
    for (unsigned i = 0; i < 3; ++i) {
        c = fresh(counting, 3);
        channel(c, 1, DATA, DATA + 0x400, 4, row[i].control);
        on(c, 0xffffffb0u, 4, 1);
        go(c, 100);
        CHECK("no request: no transfer", at(c, 0xffffff98u, 4), 4);
        sh2c_dreq(c, 1, true);
        go(c, 300);
        CHECK("transfers left after one request", at(c, 0xffffff98u, 4), row[i].left);
        CHECK("the request afterwards", c->dreq >> 1, row[i].held);
    }
    /* A device that waits in the middle of a unit: each access happens once. */
    c = fresh(counting, 3);
    channel(c, 0, 0x4000, DATA, 8, 0x4e11);
    on(c, 0xffffffb0u, 4, 1);
    waits_left = 5;
    go(c, 1000);
    CHECK("a unit over waits: reads of the device", device_reads, 8);
    CHECK("a unit over waits: the last long", get(DATA + 28, 4), 0x1007);
    /* Both channels, fixed priority: channel 0 ends first. */
    c = fresh(counting, 3);
    channel(c, 0, DATA, DATA + 0x400, 4, 0x5a11);
    channel(c, 1, DATA, DATA + 0x800, 4, 0x5a11);
    c->core.state.cycles = 0;
    on(c, 0xffffffb0u, 4, 1);
    while (c->dma_units < 4) go(c, c->core.state.cycles + 1);
    CHECK("fixed priority: channel 0 first", c->dma.channels[0].count << 8 | c->dma.channels[1].count, 4);
}

/* Table 5.4: the vectors of the IRL levels, and the order between requests of one level. */
static void interrupts(void)
{
    static const uint16_t nothing[] = {0x0009, 0xaffd, 0x0009};
    for (unsigned level = 1; level < 16; ++level) {
        Sh7604 *c = fresh(nothing, 3);
        sh2c_irl(c, level);
        go(c, 60);
        CHECK("an IRL level is taken", taken, 1);
        CHECK("an IRL level's vector", taken_vector, 64 + level / 2);
        CHECK("the mask of an interrupt that was taken", c->core.state.sr >> 4 & 15, level);
    }
    for (unsigned mask = 4; mask < 7; ++mask) {
        Sh7604 *c = fresh(nothing, 3);
        c->core.state.sr = mask << 4;
        sh2c_irl(c, 5);
        go(c, 60);
        CHECK("a level is taken only above the mask", taken, mask < 5);
    }
    /* All at level 6, then the first one taken away each time. */
    for (unsigned first = 0; first < 6; ++first) {
        static const unsigned vector[] = {67, 72, 73, 74, 75, 77};
        Sh7604 *c = fresh(nothing, 3);
        on(c, 0xfffffee2u, 2, 0x6660); on(c, 0xfffffe60u, 2, 0x0600);
        on(c, 0xffffff0cu, 4, 72); on(c, 0xffffffa0u, 4, 73); on(c, 0xffffffa8u, 4, 74);
        on(c, 0xfffffee4u, 2, 75 << 8 | 76); on(c, 0xfffffe66u, 2, 77 << 8 | 78);
        if (first < 1) sh2c_irl(c, 6);
        if (first < 2) { on(c, 0xffffff08u, 4, 2); on(c, 0xffffff00u, 4, 0); on(c, 0xffffff04u, 4, 1); }             /* a division by zero */
        if (first < 3) c->dma.channels[0].control = 6;
        if (first < 4) c->dma.channels[1].control = 6;
        if (first < 5) c->sys.watchdog_control = 0x80;
        on(c, 0xfffffe10u, 1, 0x81);
        sh7604_frt_capture_pulse(&c->frt, 0);
        c->core.state.cycles = 10;                                                                                   /* the divider says it at 6 */
        sh2c_attention(c);
        go(c, 60);
        CHECK("requests of one level: the order of table 5.4", taken_vector, vector[first]);
    }
}

static void timers(void)
{
    static const uint16_t sleeping[] = {0x001b, 0xaffd, 0x0009};
    /* The free-running timer at phi/8, OCRA = 100: the flag is set when the count leaves 100, at 101 * 8 = 808 (11.4.6). */
    Sh7604 *c = fresh(sleeping, 3);
    on(c, 0xfffffe60u, 2, 0x0300); on(c, 0xfffffe66u, 2, 80 << 8 | 81);
    on(c, 0xfffffe14u, 1, 0); on(c, 0xfffffe15u, 1, 100);
    on(c, 0xfffffe10u, 1, 0x09);
    go(c, 5000);
    CHECK("FRT compare A: vector", taken_vector, 81);
    CHECK("FRT compare A: time", taken_at, 808);
    /* Its overflow, from a counter set to 0xfff0: 16 counts. */
    c = fresh(sleeping, 3);
    on(c, 0xfffffe60u, 2, 0x0300); on(c, 0xfffffe68u, 2, 82 << 8);
    on(c, 0xfffffe12u, 1, 0xff); on(c, 0xfffffe13u, 1, 0xf0);
    on(c, 0xfffffe10u, 1, 0x03);
    go(c, 5000);
    CHECK("FRT overflow: vector", taken_vector, 82);
    CHECK("FRT overflow: time", taken_at, 128);
    /* TEMP: the low byte read is the one of the moment the high byte was read (11.3). */
    c = fresh(sleeping, 3);
    on(c, 0xfffffe12u, 1, 0x12); on(c, 0xfffffe13u, 1, 0xff);
    CHECK("FRC high", at(c, 0xfffffe12u, 1), 0x12);
    c->core.state.cycles = 8;
    CHECK("FRC low, from TEMP", at(c, 0xfffffe13u, 1), 0xff);
    CHECK("FRC high, later", at(c, 0xfffffe12u, 1), 0x13);
    /* The watchdog as an interval timer, phi/64: 256 counts (12.2.1, 12.2.2). */
    c = fresh(sleeping, 3);
    on(c, 0xfffffee2u, 2, 0x0040); on(c, 0xfffffee4u, 2, 83 << 8);
    on(c, 0xfffffe80u, 2, 0xa521);
    go(c, 40000);
    CHECK("WDT interval: vector", taken_vector, 83);
    CHECK("WDT interval: time", taken_at, 256 * 64);
    CHECK("WDT: OVF", at(c, 0xfffffe80u, 1) >> 7, 1);
    /* As a watchdog it asks for a reset, when RSTE allows it (12.2.3). */
    c = fresh(sleeping, 3);
    on(c, 0xfffffe82u, 2, 0x5a40);
    on(c, 0xfffffe80u, 2, 0xa560);
    go(c, 3000);
    CHECK("WDT as a watchdog: the reset is asked", c->reset_request, SH7604_WATCHDOG_POWER_RESET);
    /* The refresh timer's compare match, phi/16, RTCOR = 10 (7.2.5). */
    c = fresh(sleeping, 3);
    on(c, 0xfffffee2u, 2, 0x0040); on(c, 0xfffffee4u, 2, 84);
    on(c, 0xfffffff8u, 4, 0xa55a000a); on(c, 0xfffffff0u, 4, 0xa55a0050);
    go(c, 5000);
    CHECK("refresh timer: vector", taken_vector, 84);
    CHECK("refresh timer: time", taken_at, 160);
    /* A register nobody models is counted, never silent. */
    c = fresh(sleeping, 3);
    at(c, 0xffffff50u, 4);
    CHECK("an access that reaches nothing is counted", c->refused, 1);
    /* The user break controller's registers keep their words, the reserved bits at 0 (6.2). */
    c = fresh(sleeping, 3);
    on(c, 0xffffff60u, 4, 0x12345678); on(c, 0xffffff46u, 2, 0x9abc); on(c, 0xffffff78u, 4, 0xffffffff); on(c, 0xffffff48u, 2, 0xff3f);
    CHECK("BARB: a long", at(c, 0xffffff60u, 4), 0x12345678);
    CHECK("BARBL: its low word", at(c, 0xffffff62u, 2), 0x5678);
    CHECK("BAMRAL: a word", at(c, 0xffffff46u, 2), 0x9abc);
    CHECK("BAMRAH: not written", at(c, 0xffffff44u, 2), 0);
    CHECK("BRCR: its reserved bits, and nothing behind it", at(c, 0xffffff78u, 4), 0xf4dc0000);
    CHECK("BBRA: its reserved bits", at(c, 0xffffff48u, 2), 0x003f);
    CHECK("no break asked: nothing counted", c->refused, 0);
    on(c, 0xffffff68u, 2, 0x0054);
    CHECK("a break that is asked is counted", c->refused, 1);
}

int main(void)
{
    tas(); sizes(); dma_units(); dma_modes(); interrupts(); timers();
    printf("on-chip modules: %d answers of the manual, %d wrong\n", done, failed);
    return failed != 0;
}
