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
bool rr_s32x_access(bool write, uint32_t address, unsigned size, unsigned *value)
{
    uint32_t v = *value, wait;
    address &= 0xffffff;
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
    if (!board.aden || !(address < 0x100 || (address >= 0x880000 && address < 0xa00000))) return false;
    uint32_t v = 0, wait;
    if (!s32x_m68k(&board, board.now, false, address, size, &v, &wait)) return false;
    *value = v;
    return true;
}

void rr_s32x_line_begin(unsigned line, unsigned height)
{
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

/* ---- states: the board, then the little this file keeps */
typedef struct { uint64_t lines_end, sounded; int32_t rest_level[2]; int16_t held[2]; uint32_t wide; } Rest;
size_t rr_s32x_state_size(void) { return sizeof(S32xBoard) + sizeof(Rest); }
void rr_s32x_state_save(void *out)
{
    static S32xBoard copy;                                                  /* the block may stand at any address */
    const Rest rest = {lines_end, sounded, {rest_level[0], rest_level[1]}, {held[0], held[1]}, wide};
    s32x_save(&board, &copy);
    memcpy(out, &copy, sizeof copy);
    memcpy((uint8_t *)out + sizeof copy, &rest, sizeof rest);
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
    return s32x_valid(&board, block(in, &rest)) && rest.wide <= 1 && rest.sounded <= clock32(rest.lines_end);
}
void rr_s32x_state_load(const void *in)
{
    Rest rest;
    s32x_load(&board, block(in, &rest));
    line_start = lines_end = rest.lines_end; sounded = rest.sounded; held[0] = rest.held[0]; held[1] = rest.held[1]; wide = rest.wide;
    rest_level[0] = rest.rest_level[0]; rest_level[1] = rest.rest_level[1];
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
size_t rr_s32x_snap_bound(void) { return rr16_md_snap_bound() + rr_s32x_state_size(); }
size_t rr_s32x_snap_save(void *buffer, size_t capacity)
{
    const size_t own = rr_s32x_state_size();
    if (!buffer || capacity < own) return 0;
    const size_t half = rr16_md_snap_save((uint8_t *)buffer + own, capacity - own);
    if (!half) return 0;
    rr_s32x_state_save(buffer);
    return own + half;
}
bool rr_s32x_snap_load(const void *buffer, size_t size)
{
    const size_t own = rr_s32x_state_size();
    if (!buffer || size < own || !rr_s32x_state_valid(buffer) || !rr16_md_snap_load((const uint8_t *)buffer + own, size - own)) return false;
    rr_s32x_state_load(buffer);
    return true;
}
static uint64_t hash(uint64_t h, const void *data, size_t size)
{
    const uint8_t *p = data;
    while (size--) h = (h ^ *p++) * 1099511628211ull;
    return h;
}
/* Named fields in one order: the two SH-2's registers and clocks, SDRAM, the frame buffers, the palette and the ports, then the Mega Drive's own digest. */
uint64_t rr_s32x_digest(void)
{
    uint64_t h = rr16_md_digest();
    for (unsigned i = 0; i < 2; ++i) {
        const Sh2State *s = &board.cpu[i].core.state;
        const uint32_t rest[] = {s->pc, s->pr, s->sr, s->gbr, s->vbr, s->mach, s->macl, (uint32_t)s->cycles, (uint32_t)(s->cycles >> 32)};
        h = hash(hash(h, s->r, sizeof s->r), rest, sizeof rest);
    }
    h = hash(hash(h, board.sdram, sizeof board.sdram), board.fb, sizeof board.fb);
    h = hash(hash(h, board.palette, sizeof board.palette), board.comm, sizeof board.comm);
    const uint32_t few[] = {board.mode, board.fs, board.fm, board.bank, board.rv, board.enable[0], board.enable[1], board.active[0], board.active[1], (uint32_t)lines_end};
    return hash(h, few, sizeof few);
}
bool rr_s32x_rollback(uint16_t p1, uint16_t p2)
{
    enum { FRAMES = 6, POINTS = 320 * 224 * 4 };
    const size_t bound = rr_s32x_snap_bound();
    uint8_t *const block = malloc(bound);
    uint64_t seen[2] = {1469, 1469};
    const size_t size = block ? rr_s32x_snap_save(block, bound) : 0;
    bool good = size != 0;
    for (unsigned turn = 0; turn < 2 && good; ++turn) {
        for (unsigned i = 0; i < FRAMES && good; ++i) {
            good = rr16_frame(p1, p2);
            const uint64_t state = rr_s32x_digest();
            seen[turn] = hash(hash(seen[turn], &state, sizeof state), rr16_pixels(), POINTS);
        }
        good = good && rr_s32x_snap_load(block, size);
    }
    free(block);
    return good && seen[0] == seen[1];
}

/* ---- what a run leaves */
void rr_s32x_report(FILE *f)
{
    static const char *const names[2] = {"master", "slave"};
    write_notes();
    fprintf(f, ",\"s32x\":{\"adapter\":%d,\"running\":%d,\"fm\":%d,\"mode\":%u,\"fs\":%u,\"rv\":%d,\"bank\":%u,\"time\":%llu,\"fb_refused\":%llu,\"fifo_lost\":%llu,\"fifo_surplus\":%llu,\"stopped\":%llu,"
            "\"late_accesses\":%llu,\"late_most\":%llu,\"observed\":%u,\"observed_lost\":%llu,\"pwm_samples\":%llu,\"pwm_changes\":%llu,\"pwm_peak\":%d,\"fm_peak\":%d,\"mix_clipped\":%llu,\"pwm_lost\":%u,\"pwm_hash\":\"%016llx\",\"sdram_hash\":\"%016llx\",\"fb_hash\":\"%016llx\",\"palette_hash\":\"%016llx\",\"ports\":\"",
            board.aden, board.running, board.fm, board.mode, board.fs, board.rv, board.bank, (unsigned long long)board.now, (unsigned long long)board.fb_refused,
            (unsigned long long)board.fifo_lost, (unsigned long long)board.fifo_surplus, (unsigned long long)board.stopped, (unsigned long long)late, (unsigned long long)late_most, noted, (unsigned long long)notes_lost, (unsigned long long)pwm_samples, (unsigned long long)pwm_changes, pwm_peak, fm_peak, (unsigned long long)clipped, board.samples_lost,
            (unsigned long long)sound_hash, (unsigned long long)hash(14695981039346656037ull, board.sdram, sizeof board.sdram),
            (unsigned long long)hash(14695981039346656037ull, board.fb, sizeof board.fb), (unsigned long long)hash(14695981039346656037ull, board.palette, sizeof board.palette));
    for (unsigned i = 0; i < 8; ++i) fprintf(f, "%04x", board.comm[i]);
    fputs("\"", f);
    for (unsigned i = 0; i < 2; ++i) {
        const Sh7604 *c = &board.cpu[i];
        uint64_t h = hash(14695981039346656037ull, c->core.state.r, sizeof c->core.state.r);
        const uint32_t rest[] = {c->core.state.pc, c->core.state.sr, c->core.state.gbr, c->core.state.vbr, c->core.state.mach, c->core.state.macl, c->core.state.pr};
        h = hash(h, rest, sizeof rest);
        fprintf(f, ",\"%s\":{\"pc\":%u,\"sr\":%u,\"hash\":\"%016llx\",\"native\":%llu,\"interpreted\":%llu,\"exceptions\":%llu,\"refused\":%llu}", names[i], c->core.state.pc, c->core.state.sr,
                (unsigned long long)h, (unsigned long long)c->native, (unsigned long long)c->interpreted, (unsigned long long)c->exceptions, (unsigned long long)c->refused);
    }
    fputs("}", f);
}
