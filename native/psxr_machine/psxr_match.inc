/* A match on PSXRecomp (hostkit_session.h, the delay tier, as on the other core): what psxr_main.c gives the host kit for it. Included there. Every seat runs the
 * whole console from the same start with the same pads, and the kit compares a digest of it. The engine's own netplay is not in the build.
 *
 * No option is the host's: the CPU alone draws the console's memory, always at its own size, and the card's picture, PGXP included, never goes back into it.
 *
 * The memory card is the host's on every seat, in memory. From the start of a program that plays a match, no card file is made nor written, on any seat
 * (`rr_card_held`, which the engine's memcard.c asks: psxr_engine.FIXES); the host's own is written once, when the match ends well, the former one kept.
 * Original RetroRecomp code: MIT. */
#include "hostkit/hostkit_session.h"
#include "psx_cycles.h"
#include "timers.h"
enum { DRIVE_BYTES = 1 << 18 };
extern int rr_card_held;
extern uint8_t *g_psx_scratchpad;       /* 1 KB */
static wchar_t card_file[4096];         /* the player's card; empty: no place for one */

static bool in_match(void) { return rr_card_held != 0; }
static bool match_asked(void) { const char *pipe = getenv(RRHK_SESSION_ENV); return pipe && *pipe; }

/* The console as it stands at the end of a frame: its processors, clock, memories (the sound's and the picture's too), what its pads are and its card.
 * It reads and changes nothing. The devices: the timers, the disc drive as the engine writes it in a state (no time of the PC is in that), the sound's voices and its
 * main registers. Left out: the film decoder, the DMA channels' and the pads' own waits, which show in these within a few frames. Little-endian, as every PC here. */
enum { PARTS = 14 };
static uint64_t digest_parts[PARTS];       /* the sum after each part, for the checks: which one is apart */
static const char *const part_names[PARTS] = {"start", "clock and pads", "registers", "cop0", "gte data", "gte control", "ram", "scratchpad", "sound ram", "picture", "card", "timers", "drive", "voices"};
static uint64_t console_digest(void) {
    static uint8_t card[MEMCARD_SIZE], drive[DRIVE_BYTES];
    static struct { SpuVoiceState voice[24]; SpuGlobalState all; uint64_t end; } sound;
    struct { uint16_t counter[3], target[3]; uint32_t mode[3], part[3]; int32_t line[3]; uint32_t end; } timer = {0};
    timers_get_snapshot(timer.counter, timer.mode, timer.target, timer.line, timer.part);
    const uint32_t drive_bytes = cdrom_snapshot_bytes();
    if (drive_bytes <= DRIVE_BYTES - 8) cdrom_snapshot_write(drive);
    for (int v = 0; v < 24; ++v) spu_get_voice_state(v, &sound.voice[v]);
    spu_get_global_state(&sound.all);
    const CPUState *cpu = debug_cpu_ptr;
    uint64_t sum = DIGEST, own[4] = {psx_cycle_count, (uint64_t)sio_get_pad_analog(0) | (uint64_t)sio_get_pad_analog(1) << 32, (uint64_t)memcard_is_present(0), (uint64_t)cdrom_disc_selected()};
    const struct { const void *data; size_t bytes; } parts[] = {
        {own, sizeof own}, {cpu ? cpu->gpr : NULL, sizeof cpu->gpr}, {cpu ? cpu->cop0 : NULL, sizeof cpu->cop0}, {cpu ? cpu->gte_data : NULL, sizeof cpu->gte_data},
        {cpu ? cpu->gte_ctrl : NULL, sizeof cpu->gte_ctrl}, {memory_get_ram_ptr(), RAM}, {g_psx_scratchpad, 1024}, {spu_get_ram(), 512 << 10},
        {gpu_get_vram(), 1 << 20}, {memcard_export_raw(0, card) ? NULL : card, sizeof card},
        {&timer, sizeof timer & ~(size_t)7}, {drive_bytes <= DRIVE_BYTES - 8 ? drive : NULL, (drive_bytes + 7u) & ~7u}, {&sound, sizeof sound & ~(size_t)7}};
    if (cpu) sum = digest(sum, (const uint32_t[]){cpu->pc, cpu->hi, cpu->lo}, 3);
    digest_parts[0] = sum;
    _Static_assert(sizeof parts / sizeof *parts == PARTS - 1, "a name for each part");
    for (size_t i = 0; i < sizeof parts / sizeof *parts; ++i) {
        const uint8_t *at = parts[i].data;
        for (size_t n = 0; at && n < parts[i].bytes; n += 8) {
            uint64_t word;
            memcpy(&word, at + n, 8);
            sum = (sum ^ word) * 0x100000001B3u;
            sum ^= sum >> 32;           /* a high bit reaches the low ones: a multiplication alone only carries upwards */
        }
        digest_parts[i + 1] = sum;
    }
    return sum;
}
/* RR_PSXR_DIGESTS=FILE, for the checks: that digest every TRACE_FRAMES frames, and the sum after each part. */
static void digests_log(void) {
    static FILE *log;
    static bool asked;
    if (!asked) {
        const wchar_t *file = _wgetenv(L"RR_PSXR_DIGESTS");
        asked = true;
        if (file && *file) log = _wfopen(file, L"wb");
    }
    if (!log || frame % TRACE_FRAMES) return;
    fprintf(log, "%llu %016llx", (unsigned long long)frame, (unsigned long long)console_digest());
    for (int i = 0; i < PARTS; ++i) fprintf(log, "%s%s %016llx", i ? ", " : " | ", part_names[i], (unsigned long long)digest_parts[i]);
    fputc('\n', log);
    fflush(log);
}

static size_t match_card(void *out, size_t capacity) {
    if (!memcard_is_present(0)) return 0;
    if (!out) return MEMCARD_SIZE;
    return capacity >= MEMCARD_SIZE && !memcard_export_raw(0, out) ? MEMCARD_SIZE : 0;
}
static bool match_card_put(const void *in, size_t size) {
    return in_match() && size == MEMCARD_SIZE && !memcard_import_raw(0, in) && memcard_is_present(0);
}
static bool match_card_commit(void) {
    static uint8_t card[MEMCARD_SIZE];
    unsigned tries = RR_SAVE_TRIES;
    if (!card_file[0] || card_notice > 1 || memcard_export_raw(0, card) || !rr_save_replaceable(card_file, MEMCARD_SIZE, &tries, NULL)) return false;
    make_folders(card_file);
    return rr_save_write_kept(card_file, card, MEMCARD_SIZE, &tries);
}
static void match_effects(bool allowed) { (void)allowed; }      /* nothing to stop: no file is written from the start */
static bool refused_in_match(void) {
    if (in_match()) rrhk_notice(rr_tr("Not during a multiplayer game"), 1800);
    return in_match();
}
static void match_machine(RrhkMachine *m) {
    m->digest = console_digest;
    m->session_no_restart = true;                   /* Restart starts the program again */
    if (!in_match()) return;                        /* alone, the kit's « Resume last session » would read these too */
    m->side_effects = match_effects;
    m->session_save = match_card;
    m->session_save_put = match_card_put;
    m->session_save_commit = match_card_commit;
}
