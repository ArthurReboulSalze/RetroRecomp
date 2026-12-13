#include "s32x_md.h"
#include "s32x_board.h"
#include "s32x_game.h"
#include "retro_md_game.h"
#include "md_timing.h"
#include <stdlib.h>
#include <string.h>

extern unsigned machine_vdp_phase(void);                /* where the access under way is in its line, in master clocks */
extern void machine_vdp_wait(unsigned cycles_68k);

#if RR_S32X_RUNS
void sh2c_install(Sh7604 *c);
#endif
static S32xBoard board;
static uint8_t rom[RR_S32X_ROM_BYTES];
/* In master clocks, ours: the engine's own count has 32 bits and turns over after 80 seconds. */
static uint64_t line_start, lines_end;                  /* of the line under way; of the last line that ran whole */
static uint64_t late, late_most;                        /* accesses whose own time was before the SH-2's, and by how many SH-2 clocks at most */
static bool wide, interpret;
static int16_t held[2];                                 /* the PWM's last pair */
static int32_t rest_level[2];                           /* its constant part, times 65536 */
static uint64_t sounded, sound_hash, pwm_samples, pwm_changes, clipped;
static int32_t pwm_peak, fm_peak;                       /* what the two parts of the mix reached */

/* The SH-2 run at 3/7 of the master clock. */
static uint64_t clock32(uint64_t master) { return master * 3 / 7; }
/* The access's own time, never before what the two SH-2 have already been run to: the Z80 and an interrupt service may stand a little behind. */
static uint64_t now(void)
{
    const uint64_t t = clock32(line_start + machine_vdp_phase());
    if (t >= board.now) return t;
    ++late;
    if (board.now - t > late_most) late_most = board.now - t;
    return board.now;
}

/* ---- what the SH-2 run, for a conversion: asked by a probe's environment, never by a game a player starts */
enum { NOTES = 1 << 20 };
static struct Note { uint32_t pc, line; uint16_t word; uint8_t slot; uint64_t count; } *notes;         /* line: which bytes its cache line held */
/* A line of SDRAM or of the cartridge may hold code and changing data: past a few contents they are no more told apart (0). */
enum { LINES = 1 << 16, CONTENTS = 8 };
static struct { uint32_t line, content[CONTENTS]; } (*contents)[1];
static uint32_t told_apart(uint32_t line, uint32_t content)
{
    uint32_t i = (line >> 4) * 2654435761u >> 16;
    for (unsigned tries = 0; contents[i]->line != line; i = (i + 1) & (LINES - 1), ++tries) {
        if (!contents[i]->line) { contents[i]->line = line; break; }
        if (tries == 64) return 0;
    }
    for (unsigned k = 0; k < CONTENTS; ++k) {
        if (!contents[i]->content[k]) contents[i]->content[k] = content;
        if (contents[i]->content[k] == content) return content;
    }
    return 0;
}
static unsigned noted;
static uint64_t notes_lost;
static void observe(Sh7604 *c, uint32_t pc, uint16_t word, bool slot)
{
    uint32_t line = 0;
    if (pc >> 29 == 6) {
        uint64_t two[2];
        memcpy(two, c->cache.set[(pc >> 4) & 63].line[(pc >> 10) & 3], sizeof two);
        line = (uint32_t)((two[0] * 0x9e3779b97f4a7c15ull ^ two[1]) * 0xff51afd7ed558ccdull >> 32);
    } else if (pc >> 29 == 0 && c->fl_addr == (pc & ~15u)) {
        uint64_t two[2];
        memcpy(two, c->cache.set[c->fl_set].line[c->fl_way], sizeof two);
        line = told_apart(pc & ~15u, (uint32_t)((two[0] * 0x9e3779b97f4a7c15ull ^ two[1]) * 0xff51afd7ed558ccdull >> 32) | 1);
    }
    uint32_t i = (uint32_t)((((uint64_t)pc << 17 ^ (uint64_t)word << 1 ^ slot) * 0x9e3779b97f4a7c15ull + line) * 0xff51afd7ed558ccdull >> 44);
    while (notes[i].count && (notes[i].pc != pc || notes[i].word != word || notes[i].slot != slot || notes[i].line != line)) i = (i + 1) & (NOTES - 1);
    if (!notes[i].count) {
        if (noted == NOTES / 2) { ++notes_lost; return; }
        ++noted;
        notes[i] = (struct Note){.pc = pc, .line = line, .word = word, .slot = slot};
    }
    ++notes[i].count;
}
static void write_notes(void)
{
    const char *path = getenv("RR_S32X_OBSERVE");
    FILE *f = notes && path ? fopen(path, "wb") : NULL;
    if (!f) return;
    for (unsigned i = 0; i < NOTES; ++i) if (notes[i].count) fprintf(f, "%08x %04x %llu %u %08x\n", notes[i].pc, notes[i].word, (unsigned long long)notes[i].count, notes[i].slot, notes[i].line);
    fclose(f);
}

/* Where the events of a line are, from its counter change, in master clocks: H40's own (ares; the same source as md_timing.h for the blanking). */
enum { BLANK_ON = 228, EDGE = 780, BLANK_OFF = 872 };
static void post(uint64_t start, unsigned line, unsigned height)
{
    s32x_post(&board, clock32(start + BLANK_ON), S32X_HBLANK_ON);
    if (line == height) s32x_post(&board, clock32(start + EDGE), S32X_VBLANK_ON);
    if (line == RR_MD_LINES - 1) s32x_post(&board, clock32(start + EDGE), S32X_VBLANK_OFF);
    s32x_post(&board, clock32(start + BLANK_OFF), S32X_HBLANK_OFF);
}

void rr_s32x_power(const uint8_t *cartridge, size_t size)
{
    memset(rom, 0xff, sizeof rom);
    memcpy(rom, cartridge, size < sizeof rom ? size : sizeof rom);
    s32x_init(&board, rom, sizeof rom, RR_S32X_PAL, rr_s32x_boot_master, rr_s32x_boot_slave, rr_s32x_vectors);
    const char *reference = getenv("GENESIS_FORCE_INTERP");                 /* the reference run of every processor */
    interpret = reference && *reference == '1';
#if RR_S32X_RUNS
    board.native = !interpret;
    const char *plain = getenv("RR_S32X_PLAIN");                              /* the checks' switch: every turn of every wait is run */
    board.jump = !RR_S32X_TURNS && !interpret && !(plain && *plain == '1');
    for (unsigned i = 0; i < 2; ++i) board.cpu[i].jump = board.jump;
    for (unsigned i = 0; i < 2; ++i) sh2c_install(&board.cpu[i]);
#endif
    if (getenv("RR_S32X_OBSERVE") && !notes) { notes = calloc(NOTES, sizeof *notes); contents = calloc(LINES, sizeof *contents); }
    if (notes) for (unsigned i = 0; i < 2; ++i) board.cpu[i].observe = observe;
    line_start = lines_end = sounded = pwm_samples = pwm_changes = clipped = late = late_most = 0;
    pwm_peak = fm_peak = 0;
    sound_hash = 14695981039346656037ull;
    held[0] = held[1] = 0;
    rest_level[0] = rest_level[1] = 0;
    wide = false;
    post(0, 0, 224);
}

static bool adapter(uint32_t a) { return a < 0x100 || (a >= 0x840000 && a < 0xa00000) || (a >= 0xa130ec && a < 0xa130f0) || (a >= 0xa15100 && a < 0xa15400); }
/* The windows on the cartridge are nobody's clock: most of what the 68000 reads is its own instructions there. */
static bool window(uint32_t a, unsigned size, unsigned *value)
{
    if (a < 0x880000 || a >= 0xa00000 || !board.aden || board.rv) return false;
    const uint32_t at = a < 0x900000 ? a & 0x7ffff : (uint32_t)board.bank << 20 | (a & 0xfffff);
    *value = sh2c_load(rom + (at & (sizeof rom - 1)), size);
    return true;
}
bool rr_s32x_access(bool write, uint32_t address, unsigned size, unsigned *value)
{
    uint32_t v = *value, wait;
    address &= 0xffffff;
    if (!write && window(address, size, value)) return true;
    if (!adapter(address) || !s32x_m68k(&board, now(), write, address, size, &v, &wait)) return false;
    *value = v;
    if (wait) machine_vdp_wait((wait + 2) / 3);                             /* a 68000 clock is three of the SH-2's */
    return true;
}

uint32_t rr_s32x_place(uint32_t pc)
{
    pc &= 0xffffff;
    /* The adapter's vector ROM holds our RTS from $C0 on: the native step of any RTS of the cartridge is its own, guarded by the word that is really there. */
    if (board.aden && pc < 0x100) return pc >= 0xc0 ? RR_S32X_RTS : UINT32_MAX;
    if (pc < 0x400000) return pc < RR_MD_ROM_BYTES ? pc : UINT32_MAX;
    if (!board.aden || board.rv || pc < 0x880000 || pc >= 0xa00000) return UINT32_MAX;
    const uint32_t at = pc < 0x900000 ? pc & 0x7ffff : (uint32_t)board.bank << 20 | (pc & 0xfffff);
    return at < RR_MD_ROM_BYTES ? at : UINT32_MAX;
}
bool rr_s32x_peek(uint32_t address, unsigned size, unsigned *value)
{
    address &= 0xffffff;
    if (window(address, size, value)) return true;
    if (!board.aden || address >= 0x100) return false;
    uint32_t v = 0, wait;
    if (!s32x_m68k(&board, board.now, false, address, size, &v, &wait)) return false;
    *value = v;
    return true;
}

bool rr_s32x_jumps(void) { return board.jump; }
void rr_s32x_line_begin(unsigned line, unsigned height)
{
    if (!line) rr_s32x_main_frame();
    const uint64_t start = line_start = lines_end;
    wide = board.aden;
    post(start + RR_MD_MASTER_PER_LINE, (line + 1) % RR_MD_LINES, height);  /* an instruction may end in the next line */
}
void rr_s32x_line_end(void)
{
    lines_end += RR_MD_MASTER_PER_LINE;
    const uint64_t t = clock32(lines_end);
    if (t > board.now) s32x_run(&board, t);
}
bool rr_s32x_wide(void) { return wide; }

int rr_s32x_row(int line, uint32_t *row, const uint8_t *backdrop, int width)
{
    uint16_t over[S32X_WIDTH];
    if (!wide || (width != 256 && width != 320)) return width;
    const bool on = s32x_line(&board, (unsigned)line, over);
    if (width == 320 && !on) return width;
    /* From the last point: the row is widened in place. A 256-point line keeps one of each group of points only (the player's shell is to do better). */
    for (int x = S32X_WIDTH - 1; x >= 0; --x) {
        const int m = width == 320 ? x : x * 256 / 320;
        if (on && s32x_over(&board, over[x], backdrop[m])) {
            const uint32_t r = over[x] & 31, g = over[x] >> 5 & 31, b = over[x] >> 10 & 31;
            row[x] = 0xff000000u | (r << 3 | r >> 2) << 16 | (g << 3 | g >> 2) << 8 | (b << 3 | b >> 2);
        } else row[x] = row[m];
    }
    return S32X_WIDTH;
}

/* ---- sound */
void rr_s32x_sound(int16_t *fm, size_t frames)
{
    rr_s32x_main_frame();                                                   /* the frame has run */
    const uint64_t end = clock32(lines_end), start = sounded;
    const uint32_t count = board.samples, period = board.pwm_cycle == 1 ? 0 : (board.pwm_cycle - 1u) & 0xfff;
    /* The chip holds a sample until the next: each is put where its own time is, counted back from the next one to come. */
    const uint64_t first = count && board.pwm_next != UINT64_MAX && board.pwm_next > (uint64_t)count * period ? board.pwm_next - (uint64_t)count * period : start;
    uint32_t taken = 0;
    for (uint32_t i = 0; i < count; ++i) for (unsigned s = 0; s < 2; ++s) {
        sound_hash = (sound_hash ^ (uint16_t)board.sample[i][s]) * 1099511628211ull;
        pwm_changes += i && board.sample[i][s] != board.sample[i - 1][s];
    }
    pwm_samples += count;
    for (size_t i = 0; i < frames; ++i) {
        const uint64_t t = start + (end - start) * i / frames;
        while (taken < count && first + (uint64_t)taken * period <= t) { held[0] = board.sample[taken][0]; held[1] = board.sample[taken][1]; ++taken; }
        for (unsigned s = 0; s < 2; ++s) {
            const int32_t level = held[s] * 65536, moving = level - rest_level[s];      /* its constant part leaves slowly (about 17 Hz), as ares filters it */
            rest_level[s] += moving / 512;
            const int32_t part = moving / 65536, v = fm[2 * i + s] + part;  /* the width of the output as it is, half of a 16-bit scale up and down: ares's share beside the FM */
            if (abs(part) > pwm_peak) pwm_peak = abs(part);
            if (abs(fm[2 * i + s]) > fm_peak) fm_peak = abs(fm[2 * i + s]);
            clipped += v > 32767 || v < -32768;
            fm[2 * i + s] = (int16_t)(v > 32767 ? 32767 : v < -32768 ? -32768 : v);
        }
    }
    if (taken < count) { held[0] = board.sample[count - 1][0]; held[1] = board.sample[count - 1][1]; }
    board.samples = 0;
    sounded = end;
}

/* ---- states: the board, the little this file keeps, then the four-player adapters and the six-button pads' edges, which the Mega Drive half leaves out of a quick state
   (retrorecomp/megadrive_multitap.py): NBA Jam TE reads its adapter in several frames, and a fresh process went on from an idle one */
extern size_t rr_md_tap_live_size(void);
extern void rr_md_tap_live_save(void *data), rr_md_tap_live_load(const void *data);
typedef struct { uint64_t line_start, lines_end, sounded; int32_t rest_level[2]; int16_t held[2]; uint32_t wide; } Rest;
size_t rr_s32x_state_size(void) { return sizeof(S32xBoard) + sizeof(Rest) + rr_md_tap_live_size(); }
void rr_s32x_state_save(void *out)
{
    static S32xBoard copy;                                                  /* the block may stand at any address */
    const Rest rest = {line_start, lines_end, sounded, {rest_level[0], rest_level[1]}, {held[0], held[1]}, wide};
    s32x_save(&board, &copy);
    memcpy(out, &copy, sizeof copy);
    memcpy((uint8_t *)out + sizeof copy, &rest, sizeof rest);
    rr_md_tap_live_save((uint8_t *)out + sizeof copy + sizeof rest);
}
static const S32xBoard *block(const void *in, Rest *rest)
{
    static S32xBoard copy;
    memcpy(&copy, in, sizeof copy);
    memcpy(rest, (const uint8_t *)in + sizeof copy, sizeof *rest);
    return &copy;
}
bool rr_s32x_state_valid(const void *in)
{
    Rest rest;
    return s32x_valid(&board, block(in, &rest)) && rest.wide <= 1 && rest.line_start <= rest.lines_end && rest.sounded <= clock32(rest.lines_end);
}
void rr_s32x_state_load(const void *in)
{
    Rest rest;
    s32x_load(&board, block(in, &rest));
    line_start = rest.line_start; lines_end = rest.lines_end; sounded = rest.sounded; held[0] = rest.held[0]; held[1] = rest.held[1]; wide = rest.wide;
    rest_level[0] = rest.rest_level[0]; rest_level[1] = rest.rest_level[1];
    rr_md_tap_live_load((const uint8_t *)in + sizeof(S32xBoard) + sizeof rest);
}

extern uint64_t rr16_interpreted(void);
uint64_t rr_s32x_interpreted(void)
{
    const uint64_t main = rr16_interpreted();
    return main ? main : board.cpu[0].interpreted ? board.cpu[0].interpreted : board.cpu[1].interpreted;
}

/* ---- multiplayer */
extern size_t rr16_md_snap_bound(void), rr16_md_snap_save(void *buffer, size_t capacity);
extern bool rr16_md_snap_load(const void *buffer, size_t size);
extern uint64_t rr16_md_digest(void);
extern bool rr16_frame(uint16_t p1, uint16_t p2);
extern const uint32_t *rr16_pixels(void);
extern uint64_t rr16_audio_frame_fingerprint(void);
size_t rr_s32x_snap_bound(void) { return rr16_md_snap_bound() + rr_s32x_state_size(); }
size_t rr_s32x_snap_save(void *buffer, size_t capacity)
{
    const size_t own = rr_s32x_state_size();
    if (!buffer || capacity < own) return 0;
    const size_t half = rr16_md_snap_save((uint8_t *)buffer + own, capacity - own);
    if (!half) return 0;
    rr_s32x_state_save(buffer);
    rr_s32x_stacks_clean();
    return own + half;
}
bool rr_s32x_snap_load(const void *buffer, size_t size)
{
    const size_t own = rr_s32x_state_size();
    if (!buffer || size < own || !rr_s32x_state_valid(buffer) || !rr16_md_snap_load((const uint8_t *)buffer + own, size - own)) return false;
    rr_s32x_state_load(buffer);
    rr_s32x_stacks_clean();
    return true;
}
static uint64_t hash(uint64_t h, const void *data, size_t size)
{
    const uint8_t *p = data;
    while (size--) h = (h ^ *p++) * 1099511628211ull;
    return h;
}
/* What two PCs compare: named fields in one order, never a structure with its holes, no address, no count of how the code was run. The Mega Drive's own digest, then each
   SH-2 (registers, cache, on-chip modules at the CPU's own time, transfers under way), the memories, the registers, the FIFOs, the events and the board's clock. */
#define ONE(v) (h = number(h, (uint64_t)(v)))
static uint64_t number(uint64_t h, uint64_t v) { for (unsigned i = 0; i < 64; i += 8) h = (h ^ (v >> i & 255)) * 1099511628211ull; return h; }
static uint64_t digest_cpu(uint64_t h, const Sh7604 *live)
{
    static Sh7604 c;
    memcpy(&c, live, sizeof c);
    sh2c_settle(&c);
    const Sh2State *s = &c.core.state;
    for (unsigned i = 0; i < 16; ++i) ONE(s->r[i]);
    ONE(s->pc); ONE(s->pr); ONE(s->sr); ONE(s->gbr); ONE(s->vbr); ONE(s->mach); ONE(s->macl); ONE(s->delay_target); ONE(s->delay_pending); ONE(s->irq_inhibit); ONE(s->sleeping); ONE(s->cycles);
    ONE(c.started); ONE(c.word); ONE(c.fault); ONE(c.irl); ONE(c.dreq); ONE(c.reset_request);
    for (unsigned i = 0; i < 64; ++i) {
        const Sh7604CacheSet *set = &c.cache.set[i];
        for (unsigned w = 0; w < 4; ++w) ONE(set->tag[w]);
        h = hash(h, set->line, sizeof set->line);
        ONE(set->valid); ONE(set->lru);
    }
    ONE(c.frt.counter); ONE(c.frt.compare[0]); ONE(c.frt.compare[1]); ONE(c.frt.capture); ONE(c.frt.enable); ONE(c.frt.status); ONE(c.frt.control); ONE(c.frt.output);
    ONE(c.frt.temporary); ONE(c.frt.observed_flags);
    ONE(c.sys.standby_control); ONE(c.sys.cache_control); ONE(c.sys.interrupt_control); ONE(c.sys.interrupt_priority_a); ONE(c.sys.interrupt_priority_b);
    for (unsigned i = 0; i < 5; ++i) ONE(c.sys.interrupt_vectors[i]);
    ONE(c.sys.serial_mode); ONE(c.sys.serial_baud); ONE(c.sys.serial_control); ONE(c.sys.serial_tx); ONE(c.sys.serial_buffered); ONE(c.sys.serial_deadline);
    ONE(c.sys.watchdog_control); ONE(c.sys.watchdog_count); ONE(c.sys.watchdog_reset); ONE(c.sys.watchdog_read_flags);
    ONE(c.divu.divisor); ONE(c.divu.dividend_high); ONE(c.divu.dividend_low); ONE(c.divu.quotient); ONE(c.divu.remainder); ONE(c.divu.ready_cycle); ONE(c.divu.control);
    ONE(c.divu.vector); ONE(c.divu.pending); ONE(c.divu.overflow);
    ONE(c.bsc.bcr1); ONE(c.bsc.bcr2); ONE(c.bsc.wcr); ONE(c.bsc.mcr); ONE(c.bsc.rtcsr); ONE(c.bsc.rtcnt); ONE(c.bsc.rtcor); ONE(c.bsc.clock_phase); ONE(c.bsc.compare_read);
    for (unsigned i = 0; i < 2; ++i) {
        const Sh7604DmaChannel *d = &c.dma.channels[i];
        ONE(d->source); ONE(d->destination); ONE(d->count); ONE(d->control); ONE(d->vector); ONE(d->request_source); ONE(d->end_read);
    }
    ONE(c.dma.operation); ONE(c.dma.operation_read); ONE(c.dma.last_channel); ONE(c.dma_unit); ONE(c.dma_done); ONE(c.dma_held); ONE(c.dma_next);
    for (unsigned i = 0; i < 4; ++i) ONE(c.dma_data[i]);
    return hash(h, c.breaks, sizeof c.breaks);
}
uint64_t rr_s32x_digest(void)
{
    uint64_t h = digest_cpu(digest_cpu(rr16_md_digest(), &board.cpu[0]), &board.cpu[1]);
    h = hash(hash(h, board.sdram, sizeof board.sdram), board.fb, sizeof board.fb);
    for (unsigned i = 0; i < 256; ++i) ONE(board.palette[i]);
    for (unsigned i = 0; i < 8; ++i) ONE(board.comm[i]);
    ONE(board.aden); ONE(board.running); ONE(board.fm); ONE(board.bank); ONE(board.tv); ONE(board.hen); ONE(board.h_period); ONE(board.h_count);
    for (unsigned i = 0; i < 4; ++i) ONE(board.hint[i]);
    for (unsigned i = 0; i < 2; ++i) { ONE(board.enable[i]); ONE(board.active[i]); }
    ONE(board.rv); ONE(board.dreq_dma); ONE(board.dreq_on); ONE(board.dreq_source); ONE(board.dreq_target); ONE(board.dreq_length); ONE(board.dreq_write); ONE(board.dreq_read);
    for (unsigned i = 0; i < 2; ++i) { ONE(board.dreq_count[i]); for (unsigned k = 0; k < 4; ++k) ONE(board.dreq_word[i][k]); }
    ONE(board.mode); ONE(board.mode_now); ONE(board.shift); ONE(board.shift_now); ONE(board.fs); ONE(board.fs_asked); ONE(board.hblank); ONE(board.vblank);
    ONE(board.fill_length); ONE(board.fill_address); ONE(board.fill_data); ONE(board.busy_until); ONE(board.events);
    for (unsigned i = 0; i < board.events; ++i) { ONE(board.event[i].time); ONE(board.event[i].kind); }
    ONE(board.pwm_control); ONE(board.pwm_cycle); ONE(board.pwm_periods); ONE(board.pwm_next);
    for (unsigned i = 0; i < 2; ++i) { for (unsigned k = 0; k < 3; ++k) ONE(board.pwm[i].value[k]); ONE(board.pwm[i].last); ONE(board.pwm[i].latch); ONE(board.pwm[i].count); }
    ONE(board.now); ONE(line_start); ONE(lines_end);
    return h;
}
/* One byte of each part of the machine, for the two checks below. */
static uint8_t *part(size_t i)
{
    uint8_t *const all[] = {board.sdram + 0x1234, board.fb[0] + 5, board.fb[1] + 0x1fffe, (uint8_t *)&board.palette[9], (uint8_t *)&board.comm[3], &board.mode, &board.bank, &board.enable[1],
        (uint8_t *)&board.dreq_word[1][2], (uint8_t *)&board.pwm[1].value[2], (uint8_t *)&board.pwm_next, (uint8_t *)&board.now, (uint8_t *)&board.cpu[0].core.state.r[7],
        (uint8_t *)&board.cpu[1].core.state.macl, board.cpu[0].cache.set[17].line[2] + 3, (uint8_t *)&board.cpu[1].cache.set[63].tag[1], (uint8_t *)&board.cpu[0].frt.compare[1],
        (uint8_t *)&board.cpu[1].divu.quotient, (uint8_t *)&board.cpu[0].dma.channels[1].source, (uint8_t *)&board.cpu[1].sys.interrupt_priority_b, (uint8_t *)&line_start, (uint8_t *)&lines_end};
    return i < sizeof all / sizeof *all ? all[i] : NULL;
}
/* The digest must move when a part does, and come back with it. */
static bool digest_sees(void)
{
    const uint64_t whole = rr_s32x_digest();
    for (size_t i = 0; part(i); ++i) {
        *part(i) ^= 1;
        const bool seen = rr_s32x_digest() != whole;
        *part(i) ^= 1;
        if (!seen || rr_s32x_digest() != whole) { fprintf(stderr, "rollback: the digest does not see part %zu\n", i); return false; }
    }
    return true;
}
/* A load into a machine where every part was changed: what was not in the snapshot stays changed, whatever the program does. */
static bool load_over_changes(const uint8_t *snapshot, size_t size, uint64_t wanted)
{
    for (size_t i = 0; part(i); ++i) *part(i) ^= 1;
    if (!rr_s32x_snap_load(snapshot, size)) { fprintf(stderr, "rollback: the snapshot was refused\n"); return false; }
    if (rr_s32x_digest() == wanted) return true;
    fprintf(stderr, "rollback: a load does not bring back every part\n");
    return false;
}
/* A snapshot as it is compared: when a timer was last looked at is left out. */
static void settled(uint8_t *snapshot)
{
    static S32xBoard copy;
    memcpy(&copy, snapshot, sizeof copy);
    for (unsigned i = 0; i < 2; ++i) sh2c_settle(&copy.cpu[i]);
    memcpy(snapshot, &copy, sizeof copy);
}
enum { TURN = 8 };                                                          /* frames */
static bool turn(uint64_t seen[3][TURN], uint16_t p1, uint16_t p2)
{
    for (unsigned i = 0; i < TURN; ++i) {
        if (!rr16_frame(p1, p2)) return false;
        seen[0][i] = rr_s32x_digest();
        seen[1][i] = hash(1469, rr16_pixels(), 320 * 224 * 4);
        seen[2][i] = rr16_audio_frame_fingerprint();
    }
    return true;
}
static bool alike(uint64_t seen[2][3][TURN], const char *when)
{
    static const char *const what[3] = {"digest", "picture", "sound"};
    for (unsigned k = 0; k < 3; ++k) for (unsigned i = 0; i < TURN; ++i) if (seen[0][k][i] != seen[1][k][i]) {
        fprintf(stderr, "rollback: another %s, frame %u %s\n", what[k], i + 1, when);
        return false;
    }
    return true;
}
/* Eight frames, then the same eight from the snapshot: each frame's digest, picture and sound, and the whole snapshot taken after them, byte for byte. A paused processor's stack has slots that no
   code reads: the compiler leaves in them what a register held, a count of the process among others, which goes on through a replay. Bytes that differ there only are let pass when
   the two snapshots, loaded in turn, go on alike for eight frames more. */
bool rr_s32x_rollback(uint16_t p1, uint16_t p2)
{
    const size_t bound = rr_s32x_snap_bound(), own = rr_s32x_state_size();
    uint8_t *const block = malloc(3 * bound);                               /* before, after the first turn, after the second */
    uint64_t seen[2][3][TURN];
    size_t size[3] = {block ? rr_s32x_snap_save(block, bound) : 0};
    static bool looked;
    const uint64_t before = rr_s32x_digest();
    bool good = size[0] != 0;
    for (unsigned i = 1; i < 3 && good; ++i) {
        good = turn(seen[i - 1], p1, p2);
        size[i] = good ? rr_s32x_snap_save(block + i * bound, bound) : 0;
        good = good && size[i] && load_over_changes(block, size[0], before);
        if (size[i]) settled(block + i * bound);
    }
    if (!good) fprintf(stderr, "rollback: no frame or no snapshot (%zu, %zu, %zu bytes of %zu)\n", size[0], size[1], size[2], bound);
    good = good && alike(seen, "of the replay");
    bool unread = false;
    for (size_t i = 0; good && (i < size[1] || size[1] != size[2]); ++i) if (size[1] != size[2] || block[bound + i] != block[2 * bound + i]) {
        if (size[1] == size[2] && i >= own && rr_s32x_in_a_stack(block + bound + own, i - own)) { unread = true; continue; }
        fprintf(stderr, "rollback: another snapshot, byte %zu of %s (%zu and %zu bytes)\n", i < own ? i : i - own, i < own ? "the board" : "the Mega Drive half", size[1], size[2]);
        good = false;
    }
    if (good && unread) {
        for (unsigned i = 1; i < 3 && good; ++i) good = rr_s32x_snap_load(block + i * bound, size[i]) && turn(seen[i - 1], p1, p2);
        good = good && alike(seen, "after two snapshots whose stacks differ") && load_over_changes(block, size[0], before);
    }
    free(block);
    good = good && (looked || digest_sees());
    looked = true;
    return good;
}

/* ---- what a run leaves */
void rr_s32x_report(FILE *f)
{
    static const char *const names[2] = {"master", "slave"};
    write_notes();
    fprintf(f, ",\"s32x\":{\"adapter\":%d,\"running\":%d,\"fm\":%d,\"mode\":%u,\"fs\":%u,\"rv\":%d,\"bank\":%u,\"time\":%llu,\"fb_refused\":%llu,\"fifo_lost\":%llu,\"fifo_surplus\":%llu,\"stopped\":%llu,"
            "\"main_jumped\":%llu,\"late_accesses\":%llu,\"late_most\":%llu,\"observed\":%u,\"observed_lost\":%llu,\"pwm_samples\":%llu,\"pwm_changes\":%llu,\"pwm_peak\":%d,\"fm_peak\":%d,\"mix_clipped\":%llu,\"pwm_lost\":%u,\"pwm_hash\":\"%016llx\",\"sdram_hash\":\"%016llx\",\"fb_hash\":\"%016llx\",\"palette_hash\":\"%016llx\",\"ports\":\"",
            board.aden, board.running, board.fm, board.mode, board.fs, board.rv, board.bank, (unsigned long long)board.now, (unsigned long long)board.fb_refused,
            (unsigned long long)board.fifo_lost, (unsigned long long)board.fifo_surplus, (unsigned long long)board.stopped, (unsigned long long)rr_s32x_main_jumped, (unsigned long long)late, (unsigned long long)late_most, noted, (unsigned long long)notes_lost, (unsigned long long)pwm_samples, (unsigned long long)pwm_changes, pwm_peak, fm_peak, (unsigned long long)clipped, board.samples_lost,
            (unsigned long long)sound_hash, (unsigned long long)hash(14695981039346656037ull, board.sdram, sizeof board.sdram),
            (unsigned long long)hash(14695981039346656037ull, board.fb, sizeof board.fb), (unsigned long long)hash(14695981039346656037ull, board.palette, sizeof board.palette));
    for (unsigned i = 0; i < 8; ++i) fprintf(f, "%04x", board.comm[i]);
    fputs("\"", f);
    for (unsigned i = 0; i < 2; ++i) {
        const Sh7604 *c = &board.cpu[i];
        uint64_t h = hash(14695981039346656037ull, c->core.state.r, sizeof c->core.state.r);
        const uint32_t rest[] = {c->core.state.pc, c->core.state.sr, c->core.state.gbr, c->core.state.vbr, c->core.state.mach, c->core.state.macl, c->core.state.pr};
        h = hash(h, rest, sizeof rest);
        fprintf(f, ",\"%s\":{\"pc\":%u,\"sr\":%u,\"hash\":\"%016llx\",\"native\":%llu,\"interpreted\":%llu,\"jumped\":%llu,\"exceptions\":%llu,\"refused\":%llu}", names[i], c->core.state.pc, c->core.state.sr,
                (unsigned long long)h, (unsigned long long)c->native, (unsigned long long)c->interpreted, (unsigned long long)c->jumped, (unsigned long long)c->exceptions, (unsigned long long)c->refused);
    }
    fputs("}", f);
}
