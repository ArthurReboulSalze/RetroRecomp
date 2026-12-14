#include "s32x_board.h"

enum { PWM_IRQ = 1, CMD_IRQ = 2, H_IRQ = 4, V_IRQ = 8, VRES_IRQ = 16 };
enum { REFRESH = 40 };                  /* each line; the official figure ares' source gives in a comment. Programs wait for FEN to rise: Metal Head */
enum { REGISTER_COST = 1, FB_READ_COST = 5, FB_WRITE_COST = 4, PALETTE_COST = 5, ROM_COST = 8, SDRAM_READ_COST = 10, SDRAM_WRITE_COST = 1 };     /* ares; SDRAM to be measured */

/* ---- interrupts: each source holds its level until its register, or the picture, takes it away */
static void irq(S32xBoard *b, unsigned cpu)
{
    static const struct { uint8_t bit, level; } row[] = {{VRES_IRQ, 14}, {V_IRQ, 12}, {H_IRQ, 10}, {CMD_IRQ, 8}, {PWM_IRQ, 6}};
    const unsigned on = b->active[cpu] & (b->enable[cpu] | VRES_IRQ);
    unsigned level = 0;
    for (unsigned i = 0; i < 5 && !level; ++i) if (on & row[i].bit) level = row[i].level;
    sh2c_irl(&b->cpu[cpu], level);
}
static void raise_both(S32xBoard *b, unsigned bit, bool on)
{
    for (unsigned i = 0; i < 2; ++i) { b->active[i] = (uint8_t)(on ? b->active[i] | bit : b->active[i] & ~bit); irq(b, i); }
}

/* ---- PWM: a sample every `cycle - 1` SH-2 clocks (0: 4095), while one side at least is on. Cycle 1 stops it. */
static bool side_on(unsigned mode) { return mode == 1 || mode == 2; }       /* 3 is not allowed: silent, as in ares */
static uint32_t pwm_period(const S32xBoard *b) { return (b->pwm_cycle - 1u) & 0xfff; }
static void pwm_restart(S32xBoard *b, uint64_t now)
{
    const bool on = b->pwm_cycle != 1 && (side_on(b->pwm_control & 3) || side_on(b->pwm_control >> 2 & 3));
    if (!on) b->pwm_next = UINT64_MAX;
    else if (b->pwm_next == UINT64_MAX) b->pwm_next = now + pwm_period(b);
#if !RR_S32X_TURNS
    if (b->pwm_next < b->stop) {                                            /* the slice under way ends there, for both */
        b->stop = b->pwm_next;
        for (unsigned i = 0; i < 2; ++i) sh2c_shorten(&b->cpu[i], b->stop);
    }
#endif
}
static uint16_t fifo_take(S32xFifo *f)
{
    if (f->count) { f->last = f->value[0]; f->value[0] = f->value[1]; f->value[1] = f->value[2]; --f->count; }
    return f->last;
}
static void fifo_put(S32xFifo *f, uint16_t v)
{
    if (f->count == 3) fifo_take(f);                                        /* full: the oldest goes */
    f->value[f->count++] = v;
}
/* The share of the period the output is high, 0 to 32767: a side that is off and one that has nothing to say are the same silence. */
static int16_t level(const S32xBoard *b, unsigned mode, uint16_t same, uint16_t other)
{
    const int32_t period = (int32_t)pwm_period(b);
    if (!side_on(mode)) return 0;
    const int32_t v = (int32_t)(((int64_t)(mode == 1 ? same : other) * 32767) / period);
    return (int16_t)(v > 32767 ? 32767 : v);
}
static void pwm_sample(S32xBoard *b)
{
    const uint16_t left = fifo_take(&b->pwm[0]), right = fifo_take(&b->pwm[1]);
    if (b->samples < S32X_SAMPLES) {
        b->sample[b->samples][0] = level(b, b->pwm_control & 3, left, right);
        b->sample[b->samples++][1] = level(b, b->pwm_control >> 2 & 3, right, left);
    } else ++b->samples_lost;
    const unsigned timer = b->pwm_control >> 8 & 15;
    if (++b->pwm_periods >= (timer ? timer : 16)) {
        b->pwm_periods = 0;
        raise_both(b, PWM_IRQ, true);
        if (b->pwm_control & 0x80) for (unsigned i = 0; i < 2; ++i) sh2c_dreq(&b->cpu[i], 1, true);
    }
    b->pwm_next += pwm_period(b);
}

/* ---- the picture */
static uint8_t *drawn(S32xBoard *b) { return b->fb[b->fs]; }
static void swap_if_allowed(S32xBoard *b) { if (b->vblank || !(b->mode_now & 3)) b->fs = b->fs_asked; }
static bool swap_waits(const S32xBoard *b) { return (b->mode_now & 3) && b->fs != b->fs_asked; }
static bool palette_busy(const S32xBoard *b) { return !b->vblank && !b->hblank && (b->mode_now & 1); }
static void fill(S32xBoard *b, uint64_t now)
{
    const unsigned words = b->fill_length + 1u;
    for (unsigned i = 0; i < words; ++i) {
        sh2c_store(drawn(b) + 2 * b->fill_address, 2, b->fill_data);
        b->fill_address = (uint16_t)((b->fill_address & 0xff00) | ((b->fill_address + 1) & 0xff));      /* stays in its 256 words */
    }
    b->busy_until = (b->busy_until > now ? b->busy_until : now) + 7 + 3 * words;
}

static void apply(S32xBoard *b, const S32xEvent *e)
{
    switch (e->kind) {
    case S32X_HBLANK_ON:
        b->hblank = true;
        if (b->busy_until < e->time + REFRESH) b->busy_until = e->time + REFRESH;
        raise_both(b, H_IRQ, false);
        if ((!b->vblank || b->hen) && b->h_count++ >= b->h_period) { b->h_count = 0; raise_both(b, H_IRQ, true); }
        break;
    case S32X_HBLANK_OFF:
        b->hblank = false;
        raise_both(b, H_IRQ, false);
        b->mode_now = b->mode; b->shift_now = b->shift;                     /* the registers are read once a line */
        break;
    case S32X_VBLANK_ON: b->vblank = true; raise_both(b, V_IRQ, true); swap_if_allowed(b); break;
    default: b->vblank = false; raise_both(b, V_IRQ, false); break;
    }
}
void s32x_post(S32xBoard *b, uint64_t time, unsigned kind)
{
    unsigned i = b->events;
    if (i == S32X_EVENTS) { apply(b, &b->event[0]); memmove(b->event, b->event + 1, (--b->events) * sizeof *b->event); --i; }      /* the caller runs the SH-2 each line: not reached */
    for (; i && b->event[i - 1].time > time; --i) b->event[i] = b->event[i - 1];
    b->event[i] = (S32xEvent){time, kind};
    ++b->events;
}
/* How long an access at `now` waits for the palette: to the next blanking posted. */
static uint32_t palette_wait(const S32xBoard *b, uint64_t now)
{
    if (!palette_busy(b)) return 0;
    for (unsigned i = 0; i < b->events; ++i) if (b->event[i].kind == S32X_HBLANK_ON || b->event[i].kind == S32X_VBLANK_ON) return b->event[i].time > now ? (uint32_t)(b->event[i].time - now) : 0;
    return 0;
}

/* ---- the 68000's data port: two blocks of four words; a SH-2 is asked when a block is whole (MAME). ares keeps one queue of eight. */
static void dreq_lines(S32xBoard *b) { for (unsigned i = 0; i < 2; ++i) sh2c_dreq(&b->cpu[i], 0, b->dreq_count[b->dreq_read] && (b->dreq_write != b->dreq_read || b->dreq_count[b->dreq_read] == 4)); }
/* A unit is done: one for a PWM request; the data port asks again while its block has words (an edge request is taken by its unit). */
static void dma_taken(Sh7604 *c, unsigned channel) { if (channel) sh2c_dreq(c, 1, false); else dreq_lines(c->board); }
static bool dreq_full(const S32xBoard *b) { return b->dreq_count[0] == 4 && b->dreq_count[1] == 4; }
static void dreq_clear(S32xBoard *b) { b->dreq_count[0] = b->dreq_count[1] = b->dreq_write = b->dreq_read = 0; dreq_lines(b); }
static void dreq_push(S32xBoard *b, uint16_t v)
{
    if (!b->dreq_on) { ++b->fifo_surplus; return; }                                             /* Virtua Racing Deluxe: 65 words for a length of $41, which is 64 */
    if (b->dreq_count[b->dreq_write] == 4) { ++b->fifo_lost; return; }
    b->dreq_word[b->dreq_write][b->dreq_count[b->dreq_write]++] = v;
    if (b->dreq_count[b->dreq_write] == 4 && !b->dreq_count[b->dreq_write ^ 1]) b->dreq_write ^= 1;
    if (b->dreq_length && !--b->dreq_length) b->dreq_on = false;
    dreq_lines(b);
}
static uint16_t dreq_pull(S32xBoard *b)
{
    uint8_t *count = &b->dreq_count[b->dreq_read];
    uint16_t *word = b->dreq_word[b->dreq_read];
    if (!*count) { ++b->fifo_lost; return 0xffff; }
    const uint16_t v = word[0];
    word[0] = word[1]; word[1] = word[2]; word[2] = word[3];
    if (!--*count) {                                                        /* a block is read: the other one's turn, and it may be written again */
        if (b->dreq_count[b->dreq_write] == 4) b->dreq_write = b->dreq_read;
        if (b->dreq_write != b->dreq_read || b->dreq_count[b->dreq_read ^ 1]) b->dreq_read ^= 1;
    }
    dreq_lines(b);
    return v;
}

/* ---- registers both sides share: communication, PWM, video, palette. `who`: 0, 1 the SH-2; 2 the 68000. `hi`, `lo`: the bytes that are written */
static uint16_t shared_read(S32xBoard *b, unsigned r, uint64_t now)
{
    if (r >= 0x200) return b->palette[(r & 0x1ff) >> 1];
    if (r >= 0x20 && r < 0x30) return b->comm[(r & 15) >> 1];
    const S32xFifo *l = &b->pwm[0], *q = &b->pwm[1];
    switch (r) {
    case 0x30: return b->pwm_control;
    case 0x32: return b->pwm_cycle;
    case 0x34: return (uint16_t)(l->latch | !l->count << 14 | (l->count == 3) << 15);
    case 0x36: return (uint16_t)(q->latch | !q->count << 14 | (q->count == 3) << 15);
    case 0x38: return (uint16_t)((!l->count && !q->count) << 14 | (l->count == 3 || q->count == 3) << 15);
    case 0x100: return (uint16_t)(b->mode | !b->pal << 15);
    case 0x102: return b->shift;
    case 0x104: return b->fill_length;
    case 0x106: return b->fill_address;
    case 0x108: return b->fill_data;
    case 0x10a: return (uint16_t)(b->fs | (swap_waits(b) || now < b->busy_until) << 1 | !palette_busy(b) << 13 | b->hblank << 14 | b->vblank << 15);
    default: return 0;
    }
}
static void put(uint16_t *reg, uint16_t v, bool hi, bool lo) { *reg = (uint16_t)((hi ? v & 0xff00 : *reg & 0xff00) | (lo ? v & 0xff : *reg & 0xff)); }
static void pwm_write(S32xBoard *b, unsigned which, uint16_t v, bool hi, bool lo)
{
    static const uint8_t sides[3] = {1, 2, 3};
    for (unsigned i = 0; i < 2; ++i) if (sides[which] >> i & 1) {
        put(&b->pwm[i].latch, v, hi, lo);
        b->pwm[i].latch &= 0xfff;
        if (lo) fifo_put(&b->pwm[i], b->pwm[i].latch);                      /* the low byte is the one that enters it */
    }
}
static void shared_write(S32xBoard *b, unsigned who, unsigned r, uint16_t v, bool hi, bool lo, uint64_t now)
{
    if (r >= 0x20 && r < 0x30) { put(&b->comm[(r & 15) >> 1], v, hi, lo); return; }
    if (r >= 0x100 && b->fm != (who < 2)) { ++b->fb_refused; return; }       /* the video side belongs to the other */
    if (r >= 0x200) { put(&b->palette[(r & 0x1ff) >> 1], v, hi, lo); return; }
    switch (r) {
    case 0x30:
        if (who == 2) { v = (uint16_t)((v & 0x1f) | (b->pwm_control & 0xf80)); hi = false; }            /* the timer and the DMA request are the SH-2's */
        if (hi) b->pwm_periods = 0;
        put(&b->pwm_control, v, hi, lo);
        b->pwm_control &= 0xf9f;
        if (!(b->pwm_control & 0x80)) for (unsigned i = 0; i < 2; ++i) sh2c_dreq(&b->cpu[i], 1, false);
        pwm_restart(b, now);
        break;
    case 0x32: put(&b->pwm_cycle, v, hi, lo); b->pwm_cycle &= 0xfff; pwm_restart(b, now); break;
    case 0x34: case 0x36: case 0x38: pwm_write(b, (r - 0x34) >> 1, v, hi, lo); break;
    case 0x100: if (lo) b->mode = (uint8_t)(v & 0xc3); break;
    case 0x102: if (lo) b->shift = (uint8_t)(v & 1); break;
    case 0x104: if (lo) b->fill_length = (uint8_t)v; break;
    case 0x106: put(&b->fill_address, v, hi, lo); break;
    case 0x108: put(&b->fill_data, v, hi, lo); fill(b, now); break;
    case 0x10a: if (lo) { b->fs_asked = (uint8_t)(v & 1); swap_if_allowed(b); } break;
    default: break;
    }
}

/* ---- the frame buffer: a zero byte is not written, by a byte access anywhere or by any access to the overwrite image */
static bool fb_access(S32xBoard *b, unsigned who, bool write, uint32_t a, unsigned n, uint32_t *v, uint64_t now, uint32_t *wait)
{
    /* The side that does not own it: no effect, as in ares. While a swap waits the buffer in use goes on answering, as in MAME: Doom keeps its own data behind
       the picture and stops with a bus error when these accesses are refused. */
    if (b->fm != (who < 2)) { ++b->fb_refused; if (!write) *v = n == 4 ? 0xffffffffu : (1u << 8 * n) - 1; return false; }
    if (now < b->busy_until) *wait += (uint32_t)(b->busy_until - now);
    uint8_t *p = drawn(b) + (a & 0x1ffff);
    if (!write) *v = sh2c_load(p, n);
    else if (n > 1 && !(a & 0x20000)) sh2c_store(p, n, *v);
    else for (unsigned i = 0; i < n; ++i) { const uint8_t byte = (uint8_t)(*v >> 8 * (n - 1 - i)); if (byte) p[i] = byte; }
    return true;
}

/* ---- the SH-2 side */
static uint16_t sh2_register_read(S32xBoard *b, unsigned id, unsigned r, uint64_t now)
{
    switch (r) {
    case 0x00: return (uint16_t)(b->enable[id] | b->hen << 7 | b->aden << 9 | b->fm << 15);
    case 0x04: return b->h_period;
    case 0x06: return (uint16_t)(b->rv | b->dreq_dma << 1 | b->dreq_on << 2 | (!b->dreq_count[0] && !b->dreq_count[1]) << 14 | dreq_full(b) << 15);
    case 0x08: return (uint16_t)(b->dreq_source >> 16);
    case 0x0a: return (uint16_t)b->dreq_source;
    case 0x0c: return (uint16_t)(b->dreq_target >> 16);
    case 0x0e: return (uint16_t)b->dreq_target;
    case 0x10: return b->dreq_length;
    case 0x12: return dreq_pull(b);
    default: return r >= 0x20 ? shared_read(b, r, now) : 0;
    }
}
static void sh2_register_write(S32xBoard *b, unsigned id, unsigned r, uint16_t v, bool hi, bool lo, uint64_t now)
{
    static const uint8_t clears[] = {VRES_IRQ, V_IRQ, H_IRQ, CMD_IRQ, PWM_IRQ};
    if (r == 0) {
        if (lo) { b->enable[id] = (uint8_t)(v & 15); b->hen = v >> 7 & 1; }
        if (hi) b->fm = v >> 15;
        irq(b, id);
    } else if (r == 4) { if (lo) { b->h_period = (uint8_t)v; b->h_count = 0; } }
    else if (r >= 0x14 && r <= 0x1c) { b->active[id] &= (uint8_t)~clears[(r - 0x14) >> 1]; irq(b, id); }
    else if (r >= 0x20) shared_write(b, id, r, v, hi, lo, now);
}

/* ---- the order of the two SH-2. An access to what they share is made at its own clock, the master first at the same one. The SH-2 that is ahead runs the other up to where that one
   needs it in turn, then goes on. So each runs until it really needs the other, and the result does not depend on where the slices are cut. What one does to the other's request
   lines (the data port, the PWM's) is seen by it at its next such access at the latest. */
static void stuck(S32xBoard *b, Sh7604 *c, Sh2StepResult r, uint64_t to);
static bool comm(uint32_t a) { return (a & 0x1ffffff0) == 0x4020; }
/* Whether an access of one SH-2 may change what the other, parked in a loop that reads one word, reads or is asked. */
static bool touches(const Sh7604 *parked, bool write, uint32_t a)
{
    if (a >= 0x06000000) return write && (a & 0x1ffffffc) == parked->idle.address;
    if (a >= 0x04000000) return false;                                      /* no loop is parked on the frame buffer */
    if (comm(a)) return write && ((a ^ parked->idle.address) & ~3u) == 0;
    return write || ((a & 0x3fe) != 0x10a);
}
static bool order(Sh7604 *c, bool write, uint32_t a)
{
    S32xBoard *b = c->board;
    Sh7604 *const y = c->peer;
    if (sh2c_late(c)) return false;                                         /* what the 68000 does next, or an event, may come before it */
    for (unsigned turn = 0; turn < 2; ++turn) {
        if (y->idle.parked) {
            if (!touches(y, write, a)) return true;
            sh2c_unpark(y, c->core.state.cycles);
        }
        if (sh2c_passed(c)) return true;
        if (turn || b->nested || !b->jump || y->core.state.cycles >= b->stop) return false;
        b->nested = true;
        stuck(b, y, sh2c_run(y, b->stop, b->native), b->stop);
        b->nested = false;
        if (sh2c_in_order(c)) return true;
    }
    return false;
}

static Sh2BusResult device(Sh7604 *c, bool write, uint32_t a, unsigned n, uint32_t *v, unsigned *cost)
{
    S32xBoard *b = c->board;
    const unsigned id = c == &b->cpu[1];
    const uint64_t now = c->core.state.cycles;
    /* Applied when nothing can come before it: by time, then by number; and after the events up to it. */
    const bool held = write && c->locked;                                   /* TAS.B has the bus since its read */
    if (!held && !sh2c_in_order(c) && !order(c, write, a)) return SH2_BUS_WAIT;
    if (!held && ((b->events && b->event[0].time <= now) || b->pwm_next <= now)) return SH2_BUS_WAIT;
    /* What a loop may read again and again: the ports, and the picture's status once the frame buffer is free (it changes with an event or the other SH-2's doing). */
    if (!write && n < 4 && (comm(a) || ((a & ~1u) == 0x410a && now >= b->busy_until))) { --c->idle.other; ++c->idle.reads; c->idle.address = a & ~3u; c->idle.time = now; c->idle.read_in = c->idle.slice; }
    uint32_t wait = 0;
    if (a >= 0x4000 && a < 0x4400) {
        const unsigned r = a & 0x3fe;
        *cost = REGISTER_COST;
        if (r >= 0x200) { wait = palette_wait(b, now); *cost = PALETTE_COST; }
        if (n == 4) {                                                       /* two accesses of the 16-bit bus */
            if (write) { sh2_register_write(b, id, r, (uint16_t)(*v >> 16), true, true, now); sh2_register_write(b, id, r + 2, (uint16_t)*v, true, true, now); }
            else { const uint32_t h = sh2_register_read(b, id, r, now); *v = h << 16 | sh2_register_read(b, id, r + 2, now); }
            *cost *= 2;
        } else if (write) sh2_register_write(b, id, r, n == 2 ? (uint16_t)*v : (uint16_t)(*v << 8 | *v), n == 2 || !(a & 1), n == 2 || (a & 1), now);
        else { const uint16_t w = sh2_register_read(b, id, r, now); *v = n == 2 ? w : a & 1 ? w & 255 : w >> 8; }
    } else if (a >= 0x04000000 && a < 0x06000000) {
        fb_access(b, id, write, a, n, v, now, &wait);
        *cost = (write ? FB_WRITE_COST : FB_READ_COST) * (n == 4 ? 2 : 1);
    } else {
        ++c->refused;                                                       /* nothing there: the cartridge is not written by a SH-2 */
        *cost = REGISTER_COST;
        if (!write) *v = 0;
    }
    *cost += wait;
    return SH2_BUS_OK;
}

static void start_cpu(S32xBoard *b, unsigned id, uint64_t now)
{
    Sh7604 *c = &b->cpu[id];
    sh2c_reset(c, id, now);
    c->core.state.pc = sh2c_load(b->boot[id], 4);
    c->core.state.r[15] = sh2c_load(b->boot[id] + 4, 4);
    b->active[id] = b->enable[id] = 0;
    irq(b, id);
}

void s32x_init(S32xBoard *b, const uint8_t *rom, uint32_t rom_size, bool pal, const uint8_t *master, const uint8_t *slave, const uint8_t *vectors)
{
    memset(b, 0, sizeof *b);
    b->rom = rom; b->rom_size = rom_size; b->pal = pal;
    memcpy(b->boot[0], master, 2048); memcpy(b->boot[1], slave, 1024); memcpy(b->vectors, vectors, 256);
    b->pwm_next = UINT64_MAX;
    b->vblank = true;
    for (unsigned id = 0; id < 2; ++id) {
        Sh7604 *c = &b->cpu[id];
        sh2c_init(c, id);
        c->board = b; c->device = device; c->dma_taken = dma_taken; c->low = b->boot[id];
        c->peer = &b->cpu[id ^ 1]; c->order = order; c->second = (uint8_t)id; c->shared = !RR_S32X_TURNS;
        for (unsigned p = 0; p < 16; ++p) {                                 /* 4 MiB, the cartridge repeated */
            c->rpage[(0x02000000 >> PAGE_SHIFT) + p] = (uint8_t *)rom + ((p << PAGE_SHIFT) & (rom_size - 1));
            c->pcost[(0x02000000 >> PAGE_SHIFT) + p] = ROM_COST;
        }
        c->rpage[0x06000000 >> PAGE_SHIFT] = c->wpage[0x06000000 >> PAGE_SHIFT] = b->sdram;
        c->pcost[0x06000000 >> PAGE_SHIFT] = SDRAM_READ_COST; c->wcost[0x06000000 >> PAGE_SHIFT] = SDRAM_WRITE_COST;
    }
}

/* ---- the order of the SH-2 and the events */
static uint64_t next_event(const S32xBoard *b) { const uint64_t t = b->events ? b->event[0].time : UINT64_MAX; return t < b->pwm_next ? t : b->pwm_next; }

/* A CPU stands still until `to`. The turn of a loop it stood still in says nothing of the next ones. */
static void held(Sh7604 *c, uint64_t to) { if (c->core.state.cycles < to) { c->core.state.cycles = to; ++c->idle.other; } }
/* A CPU whose exception entry itself faults (its stack is nowhere) does nothing more: held and counted, never retried for ever. */
static void stuck(S32xBoard *b, Sh7604 *c, Sh2StepResult r, uint64_t to)
{
    if (r == SH2_STEP_OK || r == SH2_STEP_WAIT) return;
    ++b->stopped;
    held(c, to);
}

void s32x_run(S32xBoard *b, uint64_t until)
{
    Sh7604 *const m = &b->cpu[0], *const s = &b->cpu[1];
    while (b->now < until) {
        const uint64_t next = next_event(b);
        b->stop = next < until ? next : until;
        if (!b->running || b->rv) {                                         /* held in reset; or the 68000 has the cartridge bus: both wait (a real one goes on from its SDRAM) */
            held(m, b->stop);
            held(s, b->stop);
        }
        while (m->core.state.cycles < b->stop || s->core.state.cycles < b->stop) {
            Sh7604 *x = m->core.state.cycles <= s->core.state.cycles ? m : s, *const y = x == m ? s : m;
            if (x->idle.parked) {                                           /* its loop waits for a word: the other first, then all its turns at once */
                if (y->idle.parked || y->core.state.cycles >= b->stop) { sh2c_unpark(x, b->stop); continue; }
                x = y;
            }
#if RR_S32X_TURNS
            const uint64_t lead = y->core.state.cycles + RR_S32X_TURNS;
            const Sh2StepResult r = sh2c_run(x, lead < b->stop ? lead : b->stop, b->native);
            if (r == SH2_STEP_WAIT && x->core.state.cycles < b->stop) {
                const uint64_t t = x->core.state.cycles + 1;                /* the other must pass it first */
                if (y->core.state.cycles < t) stuck(b, y, sh2c_run(y, t, b->native), t);
            }
            stuck(b, x, r, b->stop);
#else
            stuck(b, x, sh2c_run(x, b->stop, b->native), b->stop);
#endif
        }
        if (m->idle.parked) sh2c_unpark(m, b->stop);
        if (s->idle.parked) sh2c_unpark(s, b->stop);
        const uint64_t event = next_event(b);
        if (event <= b->stop) {                                             /* several may be at one time */
            if (b->events && b->event[0].time == event) { const S32xEvent e = b->event[0]; memmove(b->event, b->event + 1, (--b->events) * sizeof *b->event); apply(b, &e); }
            else pwm_sample(b);
            if (next_event(b) <= b->stop) continue;
        }
        b->now = b->stop;
    }
    b->stop = 0;
}

/* ---- the 68000 side */
static uint16_t m68k_register_read(S32xBoard *b, unsigned r, uint64_t now)
{
    switch (r) {
    case 0x00: return (uint16_t)(b->aden | b->running << 1 | 0x80 | b->fm << 15);
    case 0x02: return (uint16_t)((b->active[0] & CMD_IRQ) >> 1 | (b->active[1] & CMD_IRQ));
    case 0x04: return b->bank;
    case 0x06: return (uint16_t)(b->rv | b->dreq_dma << 1 | b->dreq_on << 2 | dreq_full(b) << 7);
    case 0x08: return (uint16_t)(b->dreq_source >> 16);
    case 0x0a: return (uint16_t)b->dreq_source;
    case 0x0c: return (uint16_t)(b->dreq_target >> 16);
    case 0x0e: return (uint16_t)b->dreq_target;
    case 0x10: return b->dreq_length;
    case 0x1a: return b->tv;
    default: return r >= 0x20 ? shared_read(b, r, now) : 0;
    }
}
static void half(uint32_t *address, unsigned shift, uint16_t v, bool hi, bool lo) { uint16_t w = (uint16_t)(*address >> shift); put(&w, v, hi, lo); *address = (*address & ~(0xffffu << shift)) | (uint32_t)w << shift; }
static void m68k_register_write(S32xBoard *b, unsigned r, uint16_t v, bool hi, bool lo, uint64_t now)
{
    switch (r) {
    case 0x00:
        if (lo) {
            const bool run = v >> 1 & 1;
            b->aden = v & 1;
            if (run && !b->running) { start_cpu(b, 0, now); start_cpu(b, 1, now); }
            b->running = run;
        }
        if (hi) b->fm = v >> 15;
        break;
    case 0x02: if (lo) for (unsigned i = 0; i < 2; ++i) { b->active[i] = (uint8_t)((b->active[i] & ~CMD_IRQ) | (v >> i & 1) * CMD_IRQ); irq(b, i); } break;
    case 0x04: if (lo) b->bank = (uint8_t)(v & 3); break;
    case 0x06:
        if (lo) {
            b->rv = v & 1; b->dreq_dma = v >> 1 & 1;
            if (!(v & 4)) dreq_clear(b);
            b->dreq_on = v >> 2 & 1;
        }
        break;
    case 0x08: if (lo) half(&b->dreq_source, 16, v & 0xff, false, true); break;
    case 0x0a: half(&b->dreq_source, 0, v & 0xfffe, hi, lo); break;
    case 0x0c: if (lo) half(&b->dreq_target, 16, v & 0xff, false, true); break;
    case 0x0e: half(&b->dreq_target, 0, v, hi, lo); break;
    case 0x10: put(&b->dreq_length, v, hi, lo); b->dreq_length &= 0xfffc; break;
    case 0x12: dreq_push(b, v); break;
    case 0x1a: if (lo) b->tv = v & 1; break;
    default: if (r >= 0x20) shared_write(b, 2, r, v, hi, lo, now); break;
    }
}

bool s32x_m68k(S32xBoard *b, uint64_t time, bool write, uint32_t a, unsigned n, uint32_t *v, uint32_t *wait)
{
    static const uint8_t name[4] = {'M', 'A', 'R', 'S'};
    a &= 0xffffff;
    *wait = 0;
    const uint16_t word = n == 2 ? (uint16_t)*v : (uint16_t)(*v << 8 | (*v & 0xff));
    const bool hi = n == 2 || !(a & 1), lo = n == 2 || (a & 1);
    if (a >= 0xa130ec && a < 0xa130f0) { if (write) return false; *v = n == 2 ? (uint32_t)(name[a & 2] << 8 | name[(a & 2) + 1]) : name[a & 3]; return true; }
    if (a >= 0xa15100 && a < 0xa15400) {
        unsigned r = a & 0x3fe;                                             /* A15100: 0x100 to 0x3ff here, as the SH-2 sees them: 0x000, 0x100, 0x200 */
        r = r < 0x180 ? r - 0x100 : r < 0x200 ? r - 0x80 : r;
        s32x_run(b, time);
        if (r >= 0x200) *wait = palette_wait(b, time);
        if (write) m68k_register_write(b, r, word, hi, lo, time);
        else { const uint16_t w = m68k_register_read(b, r, time); *v = n == 2 ? w : a & 1 ? w & 255u : w >> 8; }
        return true;
    }
    if (!b->aden) return false;
    if (a < 0x100) {
        uint8_t *p = a >= 0x70 && a < 0x74 ? b->hint + (a - 0x70) : b->vectors + a;
        if (write) { if (a >= 0x70 && a < 0x74) sh2c_store(p, n, *v); } else *v = sh2c_load(p, n);
        return true;
    }
    if (a >= 0x840000 && a < 0x880000) { s32x_run(b, time); fb_access(b, 2, write, a & 0x3ffff, n, v, time, wait); return true; }
    if (a >= 0x880000 && a < 0xa00000 && !b->rv) {
        const uint32_t at = a < 0x900000 ? a & 0x7ffff : (uint32_t)b->bank << 20 | (a & 0xfffff);
        if (write) return false;                                            /* a cartridge with RAM there answers through the Mega Drive's side */
        *v = sh2c_load(b->rom + (at & (b->rom_size - 1)), n);
        return true;
    }
    return false;
}

/* ---- a line of the picture */
bool s32x_line(const S32xBoard *b, unsigned y, uint16_t out[S32X_WIDTH])
{
    const uint8_t *fb = b->fb[b->fs ^ 1];
    const unsigned mode = b->mode_now & 3;
    if (!mode || y >= (b->mode_now & 0x40 ? 240u : 224u)) return false;
    uint32_t at = sh2c_load(fb + 2 * y, 2);                                 /* the line table, in words */
    if (mode == 1) for (unsigned x = 0; x < S32X_WIDTH; ++x) out[x] = b->palette[fb[(2 * at + x + b->shift_now) & 0x1ffff]];        /* ares shifts this mode alone, MAME all three */
    else if (mode == 2) for (unsigned x = 0; x < S32X_WIDTH; ++x) out[x] = (uint16_t)sh2c_load(fb + 2 * (at++ & 0xffff), 2);
    else for (unsigned x = 0; x < S32X_WIDTH;) {
        const uint32_t run = sh2c_load(fb + 2 * (at++ & 0xffff), 2);
        for (unsigned k = 0; k <= run >> 8 && x < S32X_WIDTH; ++k) out[x++] = b->palette[run & 255];
    }
    return true;
}

static uint32_t rgb(uint16_t p)
{
    const uint32_t r = p & 31, g = p >> 5 & 31, u = p >> 10 & 31;
    return (r << 3 | r >> 2) << 16 | (g << 3 | g >> 2) << 8 | (u << 3 | u >> 2);
}
unsigned s32x_mix(const S32xBoard *b, unsigned y, const uint32_t *md, const uint8_t *backdrop, unsigned width, uint32_t *out)
{
    uint16_t line[S32X_WIDTH];
    const bool on = s32x_line(b, y, line);
    const unsigned total = width == S32X_WIDTH ? S32X_WIDTH : 4 * S32X_WIDTH;       /* 256 points are 5 wide where ours are 4 */
    for (unsigned i = 0; i < total; ++i) {
        const unsigned m = i * width / total, x = i * S32X_WIDTH / total;
        out[i] = on && s32x_over(b, line[x], backdrop[m]) ? rgb(line[x]) : md[m];
    }
    return total;
}

/* ---- states */
#define CPU_ADDRESSES(X) X(peer) X(order) X(rpage) X(wpage) X(low) X(runs) X(array_runs) X(versions) X(device) X(observe) X(accepted) X(dma_taken) X(board) X(fl_lru) X(core.bus) X(core.user)
void s32x_save(const S32xBoard *b, void *out)
{
    S32xBoard *s = out;
    memcpy(s, b, sizeof *s);
    s->rom = NULL; s->jump = false; s->stop = 0;
    for (unsigned i = 0; i < 2; ++i) {
#define CLEAR(field) memset(&s->cpu[i].field, 0, sizeof s->cpu[i].field);
        CPU_ADDRESSES(CLEAR)
#undef CLEAR
        s->cpu[i].native = s->cpu[i].interpreted = s->cpu[i].jumped = s->cpu[i].waits = s->cpu[i].jump = 0;       /* how it was run is no state */
        memset(&s->cpu[i].idle, 0, sizeof s->cpu[i].idle);
        s->cpu[i].fl_addr = SH2C_NO_LINE; s->cpu[i].fl_mask = s->cpu[i].fl_val = s->cpu[i].fl_none = s->cpu[i].fl_set = s->cpu[i].fl_way = 0;
        s->cpu[i].deadline = s->cpu[i].until = s->cpu[i].onchip_next = 0;                     /* looked at again at once: sh2c_after_load */
    }
}
bool s32x_valid(const S32xBoard *b, const void *in)
{
    const S32xBoard *s = in;
    if (s->rom || s->rom_size != b->rom_size || s->pal != b->pal || s->events > S32X_EVENTS || s->samples > S32X_SAMPLES || s->bank > 3 || s->fs > 1 || s->fs_asked > 1 ||
        s->dreq_count[0] > 4 || s->dreq_count[1] > 4 || s->dreq_write > 1 || s->dreq_read > 1 || s->pwm[0].count > 3 || s->pwm[1].count > 3) return false;
    for (unsigned i = 0; i < 2; ++i) if (s->cpu[i].board || s->cpu[i].dma_unit > 2 || s->cpu[i].started > 3 || s->cpu[i].irl > 15) return false;
    return true;
}
void s32x_load(S32xBoard *b, const void *in)
{
    static Sh7604 live[2];
    const uint8_t *const rom = b->rom;
    const bool native = b->native, jump = b->jump;
    memcpy(live, b->cpu, sizeof live);
    memcpy(b, in, sizeof *b);
    b->rom = rom; b->native = native; b->jump = jump;
    for (unsigned i = 0; i < 2; ++i) {
#define KEEP(field) memcpy(&b->cpu[i].field, &live[i].field, sizeof live[i].field);
        CPU_ADDRESSES(KEEP)
        KEEP(native) KEEP(interpreted) KEEP(jumped) KEEP(waits) KEEP(jump)
#undef KEEP
        sh2c_after_load(&b->cpu[i]);
    }
}
