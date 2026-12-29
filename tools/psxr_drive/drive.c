/* The disc drive of the engine our games are built with (its cdrom.c, corrected: psxr_engine.FIXES, native/psxr_machine/clean/psxr_drive.h), driven by its registers as a game
 * does: what it reads after each suite of commands, and the answers it gives. No disc and no BIOS: a sector holds its own number. tools/psxr_drive_selftest.py.
 * Retro-Recomp's own code (MIT). */
#include "../src/cdrom.c"
#include <stdarg.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>

/* The rest of the console, as little of it as the drive asks for. */
uint32_t i_stat, g_debug_current_func_addr, g_debug_last_store_pc;
uint64_t s_frame_count, psx_cycle_count;
int dma_cdrom_transfer_active(void) { return 0; }
void psx_irq_raise(uint32_t bit, uint32_t detail) { (void)detail; i_stat |= bit; }
static void sector(uint32_t at, uint8_t *out, int size, int place) { memset(out, 0, (size_t)size); memcpy(out + place, &at, 4); }
int iso_read_sector(void *disc, uint32_t at, uint8_t *out, int size) { (void)disc; sector(at, out, size, 0); return 1; }
int iso_read_raw_sector(void *disc, uint32_t at, uint8_t *out, int size) {
    int m, s, f;
    (void)disc;
    sector(at, out, size, 24);
    lba_to_msf((int)at, 150, &m, &s, &f);
    out[12] = bin_to_bcd(m); out[13] = bin_to_bcd(s); out[14] = bin_to_bcd(f); out[15] = 2; out[18] = out[22] = 8;
    return 1;
}
void *iso_open(const char *path) { (void)path; return &i_stat; }
void iso_close(void *disc) { (void)disc; }
uint32_t iso_sector_count(void *disc) { (void)disc; return 300000; }
int iso_track_count(void *disc) { (void)disc; return 1; }
int iso_track_is_audio(void *disc, int track) { (void)disc; (void)track; return 0; }
int iso_cdda_track_count(void *disc) { (void)disc; return 1; }
int iso_cdda_track_is_audio(void *disc, int track) { (void)disc; (void)track; return 0; }
uint32_t iso_cdda_sector_count(void *disc) { (void)disc; return 300000; }
uint32_t iso_cdda_track_start_lba(void *disc, int track) { (void)disc; (void)track; return 0; }
uint32_t iso_cdda_track_pregap_lba(void *disc, int track) { (void)disc; (void)track; return 0; }
int iso_read_cdda_sector(void *disc, uint32_t at, uint8_t *out, int size) { (void)disc; sector(at, out, size, 0); return 0; }
int iso_has_subq_replacements(void *disc) { (void)disc; return 0; }
int iso_read_subq(void *disc, uint32_t at, uint8_t *out, int size, int *valid) { (void)disc; (void)at; (void)out; (void)size; *valid = 0; return 0; }
void spu_cd_audio_reset(void) {}
void spu_cd_audio_push(const int16_t *stereo, int frames) { (void)stereo; (void)frames; }
void event_ring_record(uint16_t kind, uint8_t detail) { (void)kind; (void)detail; }
void event_ring_record_aux(uint16_t kind, uint8_t detail, uint32_t aux) { (void)kind; (void)detail; (void)aux; }
void audio_trace_event(uint16_t kind, uint32_t a, uint32_t b) { (void)kind; (void)a; (void)b; }
void savestate_set_disc_scope(int disc) { (void)disc; }
int psx_netplay_cd_bisect_active(void) { return 0; }
int psx_netplay_is_resimulating(void) { return 0; }
uint32_t psx_netplay_sim_tick(void) { return 0; }
uint32_t interrupts_get_cycles_since_vblank(void) { return 0; }

/* ---- the game ---- */
enum { STATUS = 0x1F801800, PATIENT = 60000000, BRIEF = 200000, STEP = 64, SECTOR = 225792 };
static char told[1024];             /* what it was told: « 3 » an INT3, « 1[5000] » an INT1 and the sector it then copied */
static uint32_t last_ack, soonest;  /* cycles between an acknowledge and the interrupt after it: the least seen for an INT1 that waited */
static void say(const char *format, ...) {
    va_list values;
    const size_t at = strlen(told);
    va_start(values, format);
    vsnprintf(told + at, sizeof told - at, format, values);
    va_end(values);
}
static void bank(uint8_t number) { cdrom_write(STATUS, number); }
static void run(uint32_t cycles) { for (uint32_t n = 0; n < cycles; n += STEP) { psx_cycle_count += STEP; cdrom_advance(STEP); } }
static int interrupt(void) { bank(1); const int flags = cdrom_read(STATUS + 3) & 7; bank(0); return flags; }
static bool waited;                 /* a sector was waiting when the game acknowledged */
static void acknowledge(void) { waited = pending_dataready; bank(1); cdrom_write(STATUS + 3, 7); bank(0); last_ack = (uint32_t)psx_cycle_count; }
static uint32_t copied(void) { bank(0); cdrom_write(STATUS + 3, 0); cdrom_write(STATUS + 3, 0x80); return cdrom_dma_read(); }
static int answer(uint32_t patience) {
    for (uint32_t n = 0; n < patience; n += STEP) {
        const int flags = interrupt();
        if (flags) {
            const uint32_t after = (uint32_t)psx_cycle_count - last_ack;
            const bool late = waited;
            acknowledge();
            if (flags == 1) { if (late && after < soonest) soonest = after; run(1024); say(" 1[%u]", copied()); }      /* a handler acknowledges first and copies a little later */
            else say(" %d", flags);
            return flags;
        }
        run(STEP);
    }
    return 0;
}
static void command(uint8_t code, int parameters, ...) {
    va_list values;
    bank(0);
    va_start(values, parameters);
    while (parameters--) cdrom_write(STATUS + 2, (uint8_t)va_arg(values, int));
    va_end(values);
    cdrom_write(STATUS + 1, code);
}
static void send(const char *word) {            /* one word of a line of SUITES */
    unsigned at, code;
    if (sscanf(word, "@%u", &at) == 1) {
        int m, s, f;
        lba_to_msf((int)at, 150, &m, &s, &f);
        command(0x02, 3, bin_to_bcd(m), bin_to_bcd(s), bin_to_bcd(f));
    } else if (!strcmp(word, "mode")) command(0x0E, 1, 0x80);
    else if (sscanf(word, "%x", &code) == 1) command((uint8_t)code, 0);
    answer(BRIEF);                              /* its INT3 (or INT5) */
}

/* « @1000 »: Setloc of sector 1000. Two figures: a command. « wait »: until an answer comes, a long time if need be. « late »: the game is busy for more than two sectors, by every length up to three. `reads`: the sectors
 * copied, in order. */
typedef struct { const char *suite, *reads; } Suite;
static const Suite SUITES[] = {
    /* a place given while the drive still seeks the one before: it is for the next command, the end of the seek does not take it away */
    {"@1000 15 @5000 wait 06 wait wait", "5000 5001"}, {"@1000 15 @5000 wait 1B wait wait", "5000 5001"},
    {"@1000 16 @5000 wait 06 wait wait", "5000 5001"}, {"@1000 16 @5000 wait 1B wait wait", "5000 5001"},
    {"@1000 15 @5000 06 wait wait", "5000 5001"}, {"@1000 16 @5000 1B wait wait", "5000 5001"},
    {"@1000 15 @5000 01 wait 06 wait wait", "5000 5001"}, {"@1000 15 01 @5000 wait 06 wait wait", "5000 5001"}, {"@1000 15 mode @5000 wait 06 wait wait", "5000 5001"},
    {"@1000 15 @5000 09 wait 06 wait wait", "5000 5001"}, {"@1000 15 @5000 wait 09 wait 06 wait wait", "5000 5001"}, {"@1000 15 @5000 08 wait 06 wait wait", "5000 5001"},
    {"@1000 15 @5000 0A wait 06 wait wait", "5000 5001"}, {"@1000 15 @5000 wait 0A wait 06 wait wait", "5000 5001"},
    {"@1000 15 @5000 15 wait 06 wait wait", "5000 5001"}, {"@1000 15 @5000 wait 15 wait 06 wait wait", "5000 5001"}, {"@1000 15 @5000 wait @7000 06 wait wait", "7000 7001"},
    {"@1000 15 @1000 wait 06 wait wait", "1000 1001"}, {"@1000 15 wait 06 wait wait", "1000 1001"}, {"@1000 15 wait @5000 06 wait wait", "5000 5001"}, {"@1000 15 06 wait wait", "1000 1001"},
    /* a file read one sector at a time, each asked for while the drive reads on (what the « goes on » rule is for) */
    {"@1000 06 wait @1001 06 wait @1002 06 wait @1003 06 wait @1004 06 wait @1005 06 wait", "1000 1001 1002 1003 1004 1005"},
    {"@1000 1B wait @1001 1B wait @1002 1B wait @1003 1B wait", "1000 1001 1002 1003"},
    /* and after a seek, with the next place already given while it lasts */
    {"@1000 15 @1000 wait 06 wait @1001 06 wait @1002 06 wait", "1000 1001 1002"}, {"@1000 15 @1001 wait 06 wait @1002 06 wait @1003 06 wait", "1001 1002 1003"},
    {"@1000 06 wait @1001 06 wait @1003 06 wait wait", "1000 1001 1003 1004"}, {"@1000 06 wait @1001 06 wait @1000 06 wait wait", "1000 1001 1000 1001"},
    {"@1000 06 wait wait 09 wait 06 wait wait", "1000 1001 1002 1003"}, {"@1000 06 wait 09 mode @5000 06 wait wait", "1000 5000 5001"},
    /* a game that is late: the sector that waited is told after it has acknowledged, and it copies the right one, also when another arrives at that moment */
    {"@1000 06 wait late wait wait wait", NULL}, {"@1000 06 wait late wait wait late wait wait wait", NULL}, {"@1000 1B wait late 01 wait wait late 11 wait wait wait", NULL}};

/* ---- an answer and its interrupt come together ---- */
static void begin(uint8_t enabled) {
    psx_cycle_count = 1000000;
    cdrom_init("authored");
    bank(1); cdrom_write(STATUS + 2, enabled); bank(0);
    command(0x0A, 0);
    answer(PATIENT); answer(PATIENT);
    run(8192);                                  /* the last acknowledge's own delays */
    i_stat = 0;
}
/* What PsyQ's CdFlush does: acknowledge whatever the flags show. */
static bool flush(void) { const bool shown = interrupt() != 0; if (shown) acknowledge(); return shown; }
/* The game empties the drive `at` cycles after a command. The answer has to reach it by its interrupt all the same, or it had been told already. */
static bool flushed_and_lost(uint8_t code, uint32_t at) {
    bool heard = false, taken = false;
    begin(0x1F);
    command(code, 0);
    for (uint32_t cycles = 0; cycles < 80000; cycles += STEP) {
        if (i_stat) { i_stat = 0; heard = true; flush(); }
        if (cycles == at) taken = flush();
        run(STEP);
    }
    return taken && !heard;
}
/* A game that uses no interrupt: every `pace` cycles it looks at the flags (`by` 0), at the bit that says a response is there (1) or at the busy bit (2, which tells of first answers only), reads
 * the response and acknowledges once. How many of these commands it saw the end of, with an answer that was one; each is sent when the one before has given all its answers. */
typedef struct { uint8_t code, answers; } Polled;
static const Polled POLLED[] = {{0x01, 1}, {0x1A, 2}, {0x01, 1}, {0x0A, 2}, {0x11, 1}, {0x09, 2}, {0x13, 1}, {0x01, 1}};
static const Polled FIRST_ONLY[] = {{0x01, 1}, {0x11, 1}, {0x01, 1}, {0x13, 1}, {0x01, 1}, {0x11, 1}, {0x13, 1}, {0x01, 1}};
static const char *const BY[] = {"flags", "response bit", "busy bit"};
enum { COMMANDS = 8, LONGEST = 16 };        /* a response has at most sixteen bytes: a bound, so that a wrong drive is named and not waited for */
static unsigned polled(int by, uint8_t enabled, uint32_t pace) {
    begin(enabled);
    for (unsigned n = 0; n < COMMANDS; ++n) {
        const Polled one = by == 2 ? FIRST_ONLY[n] : POLLED[n];
        command(one.code, 0);
        for (unsigned got = 0; got < one.answers; ++got) {
            unsigned read = 0, first;
            for (uint32_t waited_for = 0;; waited_for += pace) {
                if (waited_for > PATIENT / 8) return n;
                run(pace);
                bank(1);
                if (by == 2 ? !(cdrom_read(STATUS) & 0x80) : by ? cdrom_read(STATUS) & 0x20 : cdrom_read(STATUS + 3) & 7) break;
            }
            first = cdrom_read(STATUS + 1);             /* the drive's state or a track: never 0 here */
            while (cdrom_read(STATUS) & 0x20 && ++read < LONGEST) (void)cdrom_read(STATUS + 1);
            if (!first || read == LONGEST) return n;
            acknowledge();
        }
    }
    return COMMANDS;
}
/* A GetStat whose answer is filled and whose interrupt is not due yet, `into` cycles after it was. false: that time is over. */
static bool in_the_gap(uint32_t into) {
    begin(0x1F);
    command(0x01, 0);
    for (uint32_t n = 0; !irq_flag && n < BRIEF; n += STEP) run(STEP);
    run(into);
    return irq_flag && !i_stat && into < BRIEF;
}
/* The interrupt: how long it took to come, the flags and the bytes of its answer. */
typedef struct { uint32_t after; int flags; unsigned bytes; uint8_t byte[LONGEST]; } Told;
static Told heard(void) {
    Told now = {0};
    while (!i_stat && now.after < BRIEF) { run(STEP); now.after += STEP; }
    if (!i_stat) return now;
    i_stat = 0;
    now.flags = interrupt();
    while (cdrom_read(STATUS) & 0x20 && now.bytes < LONGEST) now.byte[now.bytes++] = (uint8_t)cdrom_read(STATUS + 1);
    acknowledge();
    return now;
}
static bool right(const Told *now, unsigned bytes) { return now->flags == 3 && now->bytes == bytes && now->byte[0]; }
static unsigned told_together(unsigned *tried) {
    static const uint8_t CODES[] = {0x01, 0x0A, 0x11, 0x13, 0x1A};
    static const uint32_t PACES[] = {64, 192, 1024, 4992, 5056, 20032};
    static uint8_t state[1 << 20];
    unsigned failed = 0, looked = 0, blind = 0, sent = 0, saved = 0, moments = 0;
    for (size_t n = 0; n < sizeof CODES; ++n) {
        unsigned lost = 0;
        uint32_t first = 0, last = 0;
        for (uint32_t at = 0; at < 40000; at += 5 * STEP) if (flushed_and_lost(CODES[n], at)) { if (!lost++) first = at; last = at; }
        ++*tried;
        if (lost) { ++failed; printf("BAD  %02X: its answer is thrown away without its interrupt at %u moments (%u to %u cycles after the command)\n", CODES[n], lost, first, last); }
    }
    for (int by = 0; by < 3; ++by) for (int enabled = 0; enabled < 2; ++enabled) for (size_t n = 0; n < sizeof PACES / sizeof *PACES; ++n) {
        const unsigned ended = polled(by, enabled ? 0x1F : 0, PACES[n]);
        ++*tried;
        if (ended != COMMANDS) { ++failed; printf("BAD  no interrupt used, the %s looked at every %u cycles, interrupts %s: command %u has no answer\n", BY[by], PACES[n], enabled ? "on" : "off", ended); }
    }
    for (uint32_t into = 0; in_the_gap(into); into += STEP, ++moments) {
        /* the response read without a look at anything first: nothing is there yet, and nothing is taken from the answer */
        const uint8_t early = (uint8_t)cdrom_read(STATUS + 1);
        Told now = heard(), next;
        looked += early || !right(&now, 1);
        /* an acknowledge written without a look: it takes nothing away */
        in_the_gap(into);
        acknowledge();
        now = heard();
        blind += !right(&now, 1);
        /* a new command written in that time: the answer it follows, then its own */
        in_the_gap(into);
        command(0x11, 0);
        now = heard(); next = heard();
        sent += !right(&now, 1) || !right(&next, 8);
        /* a quick state taken in that time and loaded on another clock: the same answer at the same moment, and still not seen before */
        in_the_gap(into);
        if (cdrom_snapshot_bytes() > sizeof state) { ++saved; continue; }
        cdrom_snapshot_write(state);
        now = heard();
        begin(0x1F);
        psx_cycle_count = 777000000;
        const bool taken = cdrom_snapshot_read(state, cdrom_snapshot_bytes());
        const bool shown = interrupt() || cdrom_read(STATUS) & 0x20;
        i_stat = 0;
        next = heard();
        saved += !taken || shown || !right(&now, 1) || memcmp(&now, &next, sizeof now);
    }
    *tried += 4;
    if (!moments) { ++failed; printf("BAD  no moment between an answer and its interrupt was found\n"); }
    if (looked) { ++failed; printf("BAD  the response read before its interrupt: wrong at %u moments of %u\n", looked, moments); }
    if (blind) { ++failed; printf("BAD  an acknowledge written before the interrupt: the answer is gone at %u moments of %u\n", blind, moments); }
    if (sent) { ++failed; printf("BAD  a command written before the interrupt of the one before: wrong at %u moments of %u\n", sent, moments); }
    if (saved) { ++failed; printf("BAD  a quick state taken before the interrupt: wrong at %u moments of %u\n", saved, moments); }
    return failed;
}

int main(int count, char **words) {
    unsigned tried = 0, failed = told_together(&tried);
    if (count > 1 && !strcmp(words[1], "answers")) { printf("%u of %u wrong\n", failed, tried); return failed != 0; }      /* this part alone, for the drives spoiled there */
    for (size_t n = 0; n < sizeof SUITES / sizeof *SUITES; ++n) for (uint32_t busy = 2 * SECTOR + STEP; busy < 3 * SECTOR; busy += SUITES[n].reads ? SECTOR : 640) {
        char line[256], reads[256] = "";
        psx_cycle_count = 1000000;
        cdrom_init("authored");
        bank(1); cdrom_write(STATUS + 2, 0x1F); bank(0);
        command(0x0A, 0);
        while (answer(PATIENT)) ;
        send("mode");
        told[0] = 0; soonest = UINT32_MAX;
        snprintf(line, sizeof line, "%s", SUITES[n].suite);
        for (char *word = strtok(line, " "); word; word = strtok(NULL, " ")) {
            if (!strcmp(word, "wait")) answer(PATIENT);
            else if (!strcmp(word, "late")) run(busy);
            else send(word);
        }
        for (const char *at = told; (at = strchr(at, '[')); ++at) { unsigned got; sscanf(at, "[%u", &got); snprintf(reads + strlen(reads), sizeof reads - strlen(reads), "%s%u", *reads ? " " : "", got); }
        bool ok = SUITES[n].reads ? !strcmp(reads, SUITES[n].reads) : true;
        if (!SUITES[n].reads) {                 /* in order, none twice, and never within the routine that acknowledged */
            unsigned before = 0, got;
            for (const char *at = told; (at = strchr(at, '[')); ++at) { sscanf(at, "[%u", &got); ok = ok && got > before; before = got; }
            ok = ok && soonest + STEP >= rr_drive_next_sector_delay();
        }
        ++tried;
        if (ok && !SUITES[n].reads && busy > 2 * SECTOR + STEP) continue;      /* one line for all the moments, but for those that are wrong */
        printf("%s %s: read %s;%s\n", ok ? "ok  " : "BAD ", SUITES[n].suite, reads, told);
        failed += !ok;
    }
    /* a game that writes the acknowledge register at a steady pace, whatever is there: every sector is told all the same */
    static const uint32_t PACES[] = {256, 1000, 2000, 3000, 4000, 8000, 50000};
    for (size_t n = 0; n < 2 * (sizeof PACES / sizeof *PACES); ++n) {
        const uint32_t pace = PACES[n / 2];
        const uint8_t written = n & 1 ? 0x47 : 0x07;        /* with the parameters emptied, or not */
        unsigned got = 0;
        psx_cycle_count = 1000000;
        cdrom_init("authored");
        bank(1); cdrom_write(STATUS + 2, 0x1F); bank(0);
        command(0x0A, 0);
        while (answer(PATIENT)) ;
        send("mode"); send("@1000"); send("06"); answer(PATIENT);
        for (uint32_t cycles = 0; cycles < 40 * SECTOR; cycles += pace) {
            run(pace);
            got += interrupt() == 1;
            bank(1); cdrom_write(STATUS + 3, written); bank(0);
        }
        ++tried;
        if (got < 38 || got > 41) { ++failed; printf("BAD  acknowledged every %u cycles (%02X): %u sectors told in the time of 40\n", pace, written, got); }
    }
    printf("%u of %u wrong\n", failed, tried);
    return failed != 0;
}
