/* Checks of the 32X board on an authored cartridge (tools/s32x_board_selftest.py). Test only: the 68000 is played by this file.
   The answers are those of the sources the board follows; they say the board is what was meant, not that it is a real 32X. */
#include "s32x_board.h"
#include <stdio.h>
#include <stdlib.h>

static int failed, done;
static S32xBoard *b;
static uint8_t rom[0x80000], master[2048], slave[1024], vectors[256];
static uint64_t t;

#define CHECK(what, got, want) do { const uint64_t g_ = (uint64_t)(got), w_ = (uint64_t)(want); ++done; \
    if (g_ != w_) { ++failed; printf("%s: %llx, wanted %llx\n", what, (unsigned long long)g_, (unsigned long long)w_); } } while (0)

static void put(uint32_t a, unsigned n, uint32_t v) { uint32_t wait; t += 20; if (!s32x_m68k(b, t, true, a, n, &v, &wait)) { ++failed; printf("68000 write to %06x: nobody\n", a); } t += wait; }
static uint32_t get(uint32_t a, unsigned n) { uint32_t v = 0, wait; t += 20; if (!s32x_m68k(b, t, false, a, n, &v, &wait)) { ++failed; printf("68000 read of %06x: nobody\n", a); } t += wait; return v; }
static void pass(uint64_t states) { t += states; s32x_run(b, t); }
static uint32_t sdram(uint32_t a, unsigned n) { return sh2c_load(b->sdram + (a & 0x3ffff), n); }
/* As a program would, in the middle of a run. */
static void on_chip(unsigned cpu, uint32_t a, unsigned n, uint32_t v) { b->cpu[cpu].until = UINT64_MAX; if (sh2c_write(&b->cpu[cpu], a, n, v) != SH2_STEP_OK) { ++failed; printf("SH-2 write to %08x refused\n", a); } }

static void fresh(void)
{
    if (!b) b = malloc(sizeof *b);
    s32x_init(b, rom, sizeof rom, false, master, slave, vectors);
    t = 0;
}
static void start(void) { fresh(); put(0xa15100, 2, 1); put(0xa15100, 2, 3); pass(9200000); }     /* the start adds up the whole cartridge */

/* A picture line: 1465 states, blanking for its last 300. */
static void lines(unsigned from, unsigned count)
{
    for (unsigned y = from; y < from + count; ++y) {
        const uint64_t at = t;
        if (y % 262 == 224) s32x_post(b, at + 1, S32X_VBLANK_ON);
        if (y % 262 == 261) s32x_post(b, at + 1, S32X_VBLANK_OFF);
        s32x_post(b, at + 1165, S32X_HBLANK_ON);
        s32x_post(b, at + 1464, S32X_HBLANK_OFF);
        pass(1465);
    }
}

static void boot(void)
{
    fresh();
    uint32_t v = 0, wait;
    CHECK("before ADEN the vectors are the Mega Drive's", s32x_m68k(b, 10, false, 0, 2, &v, &wait), 0);
    CHECK("MARS", (uint32_t)get(0xa130ec, 2) << 16 | get(0xa130ee, 2), 0x4d415253);
    put(0xa15100, 2, 1);
    CHECK("the vector of a reset", get(4, 2) << 16 | get(6, 2), 0x880200);
    CHECK("the vector of level 6 goes to the cartridge's table", get(0x78, 2) << 16 | get(0x7a, 2), 0x880200 + 6 * 29);
    put(0x70, 2, 0x1234); put(0x73, 1, 0x56);
    CHECK("the vector at $70 is written", get(0x70, 2) << 16 | get(0x72, 2), 0x12340056);
    pass(5000);
    CHECK("held in reset the SH-2 do nothing", b->cpu[0].interpreted + b->cpu[1].interpreted, 0);
    memset(b->sdram, 0xa5, sizeof b->sdram);
    put(0xa15100, 2, 3);
    pass(1200000);
    CHECK("the start is still adding up the cartridge", get(0xa15120, 2) << 16 | get(0xa15122, 2), 0);
    pass(8000000);
    CHECK("M_OK", get(0xa15120, 2) << 16 | get(0xa15122, 2), 0x4d5f4f4b);
    CHECK("S_OK", get(0xa15124, 2) << 16 | get(0xa15126, 2), 0x535f4f4b);
    uint32_t sum = 0;
    for (uint32_t i = 0x200; i < sizeof rom; i += 2) sum += sh2c_load(rom + i, 2);
    CHECK("the cartridge's sum, not its header's word", get(0xa15128, 2), sum & 0xffff);
    const uint32_t from = sh2c_load(rom + 0x3d4, 4), to = sh2c_load(rom + 0x3d8, 4), length = sh2c_load(rom + 0x3dc, 4);
    CHECK("SDRAM behind the program is cleared", memcmp(b->sdram + 0x30000, b->sdram + 0x30001, 0x7fff) | b->sdram[0x30000], 0);
    CHECK("the program is in SDRAM", memcmp(b->sdram + to + 0x200, rom + from + 0x200, length - 0x200), 0);
    for (unsigned i = 0; i < 2; ++i) {
        CHECK("vector base", b->cpu[i].core.state.vbr, sh2c_load(rom + 0x3e8 + 4 * i, 4));
        CHECK("exceptions in the start", b->cpu[i].exceptions, 0);
        CHECK("the stack", b->cpu[i].core.state.r[15], i ? 0x0603f800 : 0x06040000);
        CHECK("R14, the adapter", b->cpu[i].core.state.r[14], 0x20004000);
        CHECK("the cache is on", b->cpu[i].sys.cache_control & 0x11, 1);
        uint32_t bus = 0;
        CHECK("the bus register", sh2c_read(&b->cpu[i], 0xffffffec, 4, &bus) == SH2_STEP_OK ? bus & 0xffff : ~0u, 0xab8);
        CHECK("the program runs: it sleeps in its loop", b->cpu[i].core.state.sleeping, 1);
    }
    CHECK("nothing was asked in vain", b->cpu[0].refused + b->cpu[1].refused + b->fb_refused + b->fifo_lost + b->stopped, 0);
    CHECK("the first 512 KiB at $880000", get(0x880400, 2), sh2c_load(rom + 0x400, 2));
    put(0xa15104, 2, 1);
    CHECK("the bank at $900000", get(0x900002, 2), sh2c_load(rom + 2, 2));
}

/* The program counts each interrupt in SDRAM: level 12 at +0, 10 at +4, 8 at +8, 6 at +12, each CPU in its own area. */
static uint32_t count(unsigned cpu, unsigned which) { return sdram(0x06020000 + 0x100 * cpu + 4 * which, 4); }
static void interrupts(void)
{
    start();
    put(0xa15102, 2, 1); pass(2000);
    CHECK("a command to the master", count(0, 2) << 8 | count(1, 2), 1 << 8);
    CHECK("its flag is taken away by the SH-2", get(0xa15102, 2), 0);
    put(0xa15102, 2, 2); pass(2000);
    CHECK("a command to the slave", count(0, 2) << 8 | count(1, 2), 1 << 8 | 1);
    b->vblank = false;
    lines(0, 262);
    CHECK("one vertical interrupt a frame", count(0, 0) << 8 | count(1, 0), 0x101);
    CHECK("a horizontal one a line of the picture, the period being 0", count(0, 1), 225);
    on_chip(0, 0x20004004, 2, 3);
    const uint32_t before = count(0, 1);
    lines(0, 224);
    CHECK("the period register: one in four", count(0, 1) - before, 56);
}

static void picture(void)
{
    uint16_t line[S32X_WIDTH];
    start();
    b->vblank = false;
    put(0xa15100, 2, 3);                                        /* FM = 0: the 68000 has the video side */
    put(0xa15180, 2, 1);
    CHECK("the mode register, and the NTSC bit", get(0xa15180, 2), 0x8001);
    CHECK("the palette is written while the picture is not shown", (put(0xa15202, 2, 0x801f), get(0xa15202, 2)), 0x801f);
    for (unsigned i = 0; i < 256; ++i) put(0xa15200 + 2 * i, 2, i | (i & 1) << 15);
    put(0x840000, 2, 0x100);                                    /* line 0 starts at word 0x100 */
    put(0x840200, 2, 0x0102); put(0x840202, 2, 0x0304);
    put(0x840201, 1, 0);
    CHECK("a zero byte is not written", get(0x840200, 2), 0x0102);
    put(0x860202, 2, 0x0005);
    CHECK("the overwrite image keeps what a zero would cover", get(0x840202, 2), 0x0305);
    put(0xa1518a, 2, 1);
    CHECK("while the mode in use is blank the swap is immediate", get(0xa1518a, 2) & 3, 1);
    put(0xa1518a, 2, 0);
    lines(0, 2);                                                /* the mode is taken at a line's end */
    put(0xa1518a, 2, 1);
    CHECK("shown, the swap waits: FEN set, FS unchanged", get(0xa1518a, 2) & 3, 2);
    {
        const uint64_t before = b->fb_refused;
        const uint32_t kept = get(0x840010, 2);
        put(0x840010, 2, 0xbeef);
        CHECK("while it waits the buffer in use answers", get(0x840010, 2), 0xbeef);
        put(0x840010, 2, kept);
        CHECK("and refuses nothing", b->fb_refused - before, 0);
    }
    lines(224, 1);
    CHECK("at the vertical blanking it is done", get(0xa1518a, 2) & 3, 1);
    CHECK("a line of the packed mode", s32x_line(b, 0, line) && line[0] == 0x8001 && line[1] == 2 && line[2] == 0x8003 && line[3] == 0x8005, 1);
    b->shift_now = 1;
    s32x_line(b, 0, line);
    CHECK("the shift register: one point to the left", line[0], 2);
    b->shift_now = 0;
    b->mode_now = 3;
    s32x_line(b, 0, line);
    CHECK("the run-length mode: two points of colour 2, four of 5", line[0] == 2 && line[1] == 2 && line[2] == 0x8005 && line[5] == 0x8005 && line[6] != 0x8005, 1);
    b->mode_now = 2;
    s32x_line(b, 0, line);
    CHECK("the direct mode", line[0] << 16 | line[1], 0x01020305);
    /* the mix: pixels 0x8001, 2, ... over a Mega Drive line whose second half is backdrop */
    uint32_t md[S32X_WIDTH], out[4 * S32X_WIDTH];
    uint8_t backdrop[S32X_WIDTH];
    for (unsigned i = 0; i < S32X_WIDTH; ++i) { md[i] = 0xabcdef; backdrop[i] = i >= 160; }
    b->mode_now = 1;
    CHECK("320 points", s32x_mix(b, 0, md, backdrop, 320, out), 320);
    CHECK("priority 0: the through bit goes over, the others under", out[0] != 0xabcdef && out[1] == 0xabcdef, 1);
    CHECK("over the backdrop always", out[160] != 0xabcdef, 1);
    b->mode_now = 0x81;
    s32x_mix(b, 0, md, backdrop, 320, out);
    CHECK("priority 1: the other way round", out[0] == 0xabcdef && out[1] != 0xabcdef, 1);
    CHECK("256 points are spread over 1280", s32x_mix(b, 0, md, backdrop, 256, out), 1280);
    b->mode_now = 0;
    s32x_mix(b, 0, md, backdrop, 320, out);
    CHECK("blank: the Mega Drive alone", out[200], 0xabcdef);
    /* the fill: n + 1 words, inside 256 words, then 7 + 3 (n + 1) states of FEN */
    put(0xa15184, 2, 3); put(0xa15186, 2, 0x40fe); put(0xa15188, 2, 0x7777);
    CHECK("FEN while the fill is said to last", get(0xa1518a, 2) >> 1 & 1, 0);       /* 19 states: over when the next access comes */
    CHECK("the fill wraps in its 256 words", get(0x840000 + 2 * 0x40ff, 2) << 16 | get(0x840000 + 2 * 0x4001, 2), 0x77777777);
    CHECK("and not beyond", get(0x840000 + 2 * 0x4100, 2), 0);
    CHECK("the address afterwards", get(0xa15186, 2), 0x4002);
    /* the palette while a line is shown: the 68000 waits for the blanking */
    b->vblank = b->hblank = false; b->mode_now = 1;
    s32x_post(b, t + 500, S32X_HBLANK_ON);
    uint32_t v, wait;
    s32x_m68k(b, t + 100, false, 0xa15200, 2, &v, &wait);
    CHECK("the palette: wait to the blanking", wait, 400);
    /* who owns the video side */
    put(0xa15100, 2, 0x8003);
    const uint64_t refused = b->fb_refused;
    put(0x840000, 2, 0x9999);
    CHECK("the SH-2 own it: the 68000's write has no effect and is counted", b->fb_refused - refused, 1);
    b->mode_now = 0;
    on_chip(0, 0x24000000, 2, 0x4321);
    uint32_t w = 0;
    b->cpu[1].core.state.cycles = b->cpu[0].core.state.cycles;         /* or the read would wait for the slave */
    sh2c_read(&b->cpu[0], 0x24000000, 2, &w);
    CHECK("the SH-2's is written", w, 0x4321);
}

static void data_port(uint32_t control)
{
    start();
    on_chip(0, 0xffffff8c, 4, 0);
    on_chip(0, 0xffffff80, 4, 0x20004012); on_chip(0, 0xffffff84, 4, 0x26010000); on_chip(0, 0xffffff88, 4, 64);
    on_chip(0, 0xffffff8c, 4, control); on_chip(0, 0xffffffb0, 4, 1);
    put(0xa15110, 2, 0x41);                                     /* as Virtua Racing Deluxe: the two low bits are always 0, so 64 */
    put(0xa15106, 2, 4);
    CHECK("the length is a multiple of four", get(0xa15110, 2), 64);
    for (unsigned i = 0; i < 65; ++i) put(0xa15112, 2, 0x5000 + i);                  /* one more than said */
    pass(2000);
    unsigned wrong = 0;
    for (unsigned i = 0; i < 64; ++i) wrong += sdram(0x06010000 + 2 * i, 2) != 0x5000 + i;
    CHECK("the data port by DMA: words wrong", wrong, 0);
    CHECK("the channel is done", b->cpu[0].dma.channels[0].control >> 1 & 1, 1);
    CHECK("the 65th word is a surplus, counted apart", b->fifo_surplus << 8 | b->fifo_lost, 0x100);
    CHECK("the port closed itself", get(0xa15106, 2) & 4, 0);
    CHECK("and is empty", b->dreq_count[0] | b->dreq_count[1], 0);
    put(0xa15110, 2, 64); put(0xa15106, 2, 4);
    for (unsigned i = 0; i < 8; ++i) put(0xa15112, 2, i);
    CHECK("eight words with nobody reading: full", get(0xa15106, 2) >> 7 & 1, 1);
    put(0xa15112, 2, 9);
    CHECK("a ninth is a loss", b->fifo_surplus << 8 | b->fifo_lost, 0x101);
    put(0xa15106, 2, 0);
    CHECK("closed by the 68000: emptied", get(0xa15106, 2) >> 7 & 1, 0);
}

static void sound(void)
{
    start();
    const uint32_t before = count(0, 3);
    put(0xa15132, 2, 1001);
    on_chip(0, 0x20004030, 2, 0x0305);                          /* a request every three samples, both sides */
    const uint64_t from = t;
    for (unsigned i = 0; i < 3; ++i) { put(0xa15134, 2, 1000); put(0xa15136, 2, 500); }
    CHECK("three values: full", get(0xa15134, 2) >> 15, 1);
    s32x_run(b, t = from + 3005);
    CHECK("a sample every cycle - 1 states", b->samples, 3);
    CHECK("full width on the left, half on the right", b->sample[0][0] == 32767 && abs(b->sample[0][1] - 16384) < 2, 1);
    CHECK("empty afterwards", get(0xa15134, 2) >> 14 & 3, 1);
    pass(1000);
    CHECK("the interrupt after three", count(0, 3) - before, 1);
    /* a DMA channel fed by the PWM: one unit, left and right, for each request, here one a sample */
    b->samples = 0;
    for (unsigned i = 0; i < 64; ++i) sh2c_store(b->sdram + 0x11000 + 4 * i, 4, (100 + i) << 16 | (200 + i));
    on_chip(0, 0xffffff90, 4, 0x26011000); on_chip(0, 0xffffff94, 4, 0x20004034); on_chip(0, 0xffffff98, 4, 64);
    on_chip(0, 0xffffff9c, 4, 0x1801); on_chip(0, 0xffffffb0, 4, 1);
    on_chip(0, 0x20004030, 2, 0x0185);
    const uint64_t units = b->cpu[0].dma_units;
    pass(10 * 1000 + 500);
    CHECK("a DMA unit for each request of the PWM", b->cpu[0].dma_units - units == b->samples || b->cpu[0].dma_units - units + 1 == b->samples, 1);
    CHECK("the samples are the table's, one step late", b->sample[5][0] - b->sample[4][0] > 25 && b->sample[5][0] - b->sample[4][0] < 40, 1);
    on_chip(0, 0xffffffb0, 4, 0);
    on_chip(0, 0x20004030, 2, 0x0305);
    for (unsigned i = 0; i < 4; ++i) pass(1000);
    put(0xa15130, 1, 0);
    put(0xa15131, 1, 0x0a);                                     /* each side to the other */
    put(0xa15134, 2, 1000); put(0xa15136, 2, 0);
    b->samples = 0;
    pass(1000);
    CHECK("crossed", b->samples == 1 && b->sample[0][0] == 0 && b->sample[0][1] == 32767, 1);
    put(0xa15134, 2, 0); put(0xa15136, 2, 0);
    b->samples = 0;
    pass(1000);
    CHECK("on with nothing to say: the silence of a side that is off", b->samples == 1 && !b->sample[0][0] && !b->sample[0][1], 1);
    put(0xa15131, 1, 0);
    b->samples = 0;
    pass(5000);
    CHECK("both off: no sample", b->samples, 0);
}

/* Where an access of a SH-2 must wait, said directly: whether a program happens to meet the case depends on its timing. */
static void order(void)
{
    start();
    uint32_t v = 0;
    Sh7604 *const c = &b->cpu[0];
    c->until = t + 1000;
    c->core.state.cycles = b->cpu[1].core.state.cycles = t + 10;
    CHECK("nothing before it: the access is made", sh2c_read(c, 0x2000410a, 2, &v), SH2_STEP_OK);
    s32x_post(b, t + 11, S32X_HBLANK_ON);
    c->core.state.cycles = t + 10;                              /* the read took its time */
    CHECK("an event after it does not matter", sh2c_read(c, 0x2000410a, 2, &v), SH2_STEP_OK);
    c->core.state.cycles = b->cpu[1].core.state.cycles = t + 11;
    CHECK("an event at its time comes first", sh2c_read(c, 0x2000410a, 2, &v), SH2_STEP_WAIT);
    b->events = 0;
    const uint64_t pwm = b->pwm_next;
    b->pwm_next = t + 11;
    CHECK("a PWM sample at its time comes first", sh2c_read(c, 0x2000410a, 2, &v), SH2_STEP_WAIT);
    b->pwm_next = pwm;
    b->cpu[1].core.state.cycles = t + 10;
    CHECK("the other SH-2, behind, may still come first", sh2c_read(c, 0x2000410a, 2, &v), SH2_STEP_WAIT);
    b->cpu[1].core.state.cycles = t + 500;
    c->until = t + 11;
    CHECK("past the end of the run the 68000 may: a port", sh2c_read(c, 0x2000410a, 2, &v), SH2_STEP_WAIT);
    CHECK("past the end of the run the 68000 may: the memory", sh2c_read(c, 0x26000000, 4, &v), SH2_STEP_WAIT);
    b->cpu[1].idle.parked = 1;
    CHECK("the same while the other waits in a loop", sh2c_read(c, 0x2000410a, 2, &v), SH2_STEP_WAIT);
    b->cpu[1].idle.parked = 0;
    c->until = t + 12;
    CHECK("just before it the access is made", sh2c_read(c, 0x26000000, 4, &v), SH2_STEP_OK);
}

/* What a turn of a loop must not have done, for the next ones to be taken for the same: asked directly, at a branch back to one place, forty clocks apart. */
static uint64_t turn_after(void (*what)(Sh7604 *c))
{
    start();
    Sh7604 *const c = &b->cpu[0];
    c->jump = 1; c->until = UINT64_MAX;
    memset(&c->idle, 0, sizeof c->idle);
    sh2c_idle(c, 0x06000000, 100);
    if (what) what(c);
    c->core.state.cycles += 40;
    c->deadline = c->core.state.cycles + 1000;
    return sh2c_idle(c, 0x06000000, 103);
}
static void a_pause(Sh7604 *c) { uint32_t v = 1, wait; s32x_m68k(b, b->now, true, 0xa15106, 2, &v, &wait); s32x_run(b, c->core.state.cycles + 50); c->until = UINT64_MAX; }
static void a_sum(Sh7604 *c) { ++c->core.state.macl; }
static void a_call(Sh7604 *c) { c->core.state.pr += 2; }
static void a_write(Sh7604 *c) { b->cpu[1].core.state.cycles = c->core.state.cycles + 9; sh2c_write(c, 0x26000100, 4, 0); }
static void turns(void)
{
    CHECK("a turn that did nothing: the next ones are jumped", turn_after(NULL), 24 * 3);
    CHECK("a turn in which the 68000 took the bus", turn_after(a_pause), 0);
    CHECK("a turn that changed MACL", turn_after(a_sum), 0);
    CHECK("a turn that changed PR", turn_after(a_call), 0);
    CHECK("a turn that wrote", turn_after(a_write), 0);
}

static void steps(uint64_t from, uint64_t to, unsigned step) { for (; from < to; from += step) s32x_run(b, from); s32x_run(b, to); }
/* The 68000 takes the cartridge's bus at `time`, or gives it back: the two SH-2 stand still meanwhile. */
static void bus(uint64_t time, bool taken) { uint32_t v = taken, wait; s32x_m68k(b, time, true, 0xa15106, 2, &v, &wait); }
/* The two SH-2 and the 68000 talk through the ports; how often the 68000 stops to run them must not show. */
static uint64_t talk(unsigned step)
{
    start();
    uint64_t h = 1469598103934665603ull;
    put(0xa1512e, 2, 1);                                        /* lets the program's second part begin, once a command wakes it */
    put(0xa15102, 2, 3);
    b->mode_now = b->mode = 1;                                  /* the palette flag follows the line */
    for (unsigned y = 0; y < 262; ++y, t += 1465) {
        if (y == 1) s32x_post(b, t + 1, S32X_VBLANK_OFF);
        if (y == 225) s32x_post(b, t + 1, S32X_VBLANK_ON);
        s32x_post(b, t + 1165, S32X_HBLANK_ON);
        s32x_post(b, t + 1464, S32X_HBLANK_OFF);
        const uint64_t pause = t + 600 + y;                     /* at any moment of their loops */
        steps(t, pause, step); bus(pause, true);
        steps(pause, pause + 31, step); bus(pause + 31, false);
        steps(pause + 31, t + 1465, step);
    }
    for (unsigned i = 0; i < 8; ++i) h = (h ^ b->comm[i]) * 1099511628211ull;
    for (unsigned i = 0; i < 2; ++i) for (unsigned r = 0; r < 16; ++r) h = (h ^ b->cpu[i].core.state.r[r]) * 1099511628211ull;
    for (unsigned i = 0; i < 0x40000; i += 4) h = (h ^ sh2c_load(b->sdram + i, 4)) * 1099511628211ull;
    CHECK("they did talk", b->comm[5] > 100, 1);
    const uint32_t both = sdram(0x06025014, 4), own = b->cpu[0].core.state.r[12] + b->cpu[1].core.state.r[12];
    CHECK("the lock lets one in at a time: no count is lost", both > 100 && own - both + 2u <= 4u, 1);
    return h;
}

/* What a board is, by name: its timers may be brought forward sooner or later, which is no difference. */
static uint64_t digest(S32xBoard *x)
{
    uint64_t h = 14695981039346656037ull;
#define MIX(value) h = (h ^ (uint64_t)(value)) * 1099511628211ull
    for (unsigned i = 0; i < 2; ++i) {
        const Sh2State *s = &x->cpu[i].core.state;
        uint32_t v = 0;
        for (unsigned r = 0; r < 16; ++r) MIX(s->r[r]);
        MIX(s->pc); MIX(s->sr); MIX(s->gbr); MIX(s->vbr); MIX(s->mach); MIX(s->macl); MIX(s->pr); MIX(s->cycles); MIX(s->delay_pending);
        sh2c_read(&x->cpu[i], 0xfffffe12u, 2, &v); MIX(v);
        for (unsigned k = 0; k < sizeof x->cpu[i].cache; ++k) MIX(((const uint8_t *)&x->cpu[i].cache)[k]);
    }
    for (unsigned k = 0; k < sizeof x->sdram; ++k) MIX(x->sdram[k]);
    for (unsigned k = 0; k < sizeof x->fb; ++k) MIX(((const uint8_t *)x->fb)[k]);
    for (unsigned k = 0; k < 8; ++k) MIX(x->comm[k]);
    for (unsigned k = 0; k < 256; ++k) MIX(x->palette[k]);
    MIX(x->now); MIX(x->samples); MIX(x->pwm_next); MIX(x->events); MIX(x->h_count); MIX(x->fs); MIX(x->vblank); MIX(x->hblank);
#undef MIX
    return h;
}

/* A state taken while the two SH-2 talk, the picture and the PWM under way: run on, put back, run on again; then in another board. */
static void states(void)
{
    S32xBoard *const mine = b, *const other = malloc(sizeof *b);
    uint8_t *const taken = malloc(sizeof *b), *const two = malloc(sizeof *b);
    talk(333);
    on_chip(0, 0xfffffe10u, 1, 0);
    s32x_save(b, taken);
    const uint64_t at = t;
    const uint64_t before = digest(b);
    s32x_run(b, at + 60000);
    const uint64_t after = digest(b);
    CHECK("a state: the board went on", before != after, 1);
    CHECK("a state: it is one", s32x_valid(b, taken), 1);
    s32x_load(b, taken); s32x_save(b, two);
    CHECK("a state put back is the same", memcmp(taken, two, sizeof *b), 0);
    CHECK("a state put back, by name", digest(b), before);
    s32x_run(b, at + 60000);
    CHECK("a state: the same follows", digest(b), after);
    memset(other, 0x5a, sizeof *other);
    s32x_init(other, rom, sizeof rom, false, master, slave, vectors);
    s32x_load(other, taken); s32x_save(other, two);
    CHECK("a state holds no address of this process", memcmp(taken, two, sizeof *b), 0);
    s32x_run(other, at + 60000);
    CHECK("a state in another board: the same follows", digest(other), after);
    ((S32xBoard *)taken)->events = 200;
    CHECK("a block no board wrote is refused", s32x_valid(b, taken), 0);
    memset(taken, 0xff, sizeof *b);
    CHECK("and one of $FF", s32x_valid(b, taken), 0);
    b = mine;
    free(other); free(taken); free(two);
}

int main(int argc, char **argv)
{
    static const struct { const char *name; uint8_t *to; size_t size; } file[] = {{"rom.bin", rom, sizeof rom}, {"master.bin", master, sizeof master}, {"slave.bin", slave, sizeof slave}, {"vectors.bin", vectors, sizeof vectors}};
    for (unsigned i = 0; i < 4; ++i) {
        char path[1024];
        snprintf(path, sizeof path, "%s/%s", argc > 1 ? argv[1] : ".", file[i].name);
        FILE *f = fopen(path, "rb");
        if (!f || fread(file[i].to, 1, file[i].size, f) != file[i].size) { printf("%s\n", path); return 2; }
        fclose(f);
    }
    boot(); interrupts(); picture();
    data_port(0x4401); data_port(0x4441);                       /* words, cycle steal: by level, by edge */
    data_port(0x4411); data_port(0x4c41 ^ 0x0800);              /* burst by level; words again by edge */
    sound(); order(); turns();
    const uint64_t one = talk(1000);
    CHECK("the same at every step of the 68000: 7", talk(7), one);
    CHECK("the same at every step of the 68000: 333", talk(333), one);
    CHECK("the same at every step of the 68000: 50000", talk(50000), one);
    states();
    printf("32X board: %d answers, %d wrong\n", done, failed);
    return failed != 0;
}
