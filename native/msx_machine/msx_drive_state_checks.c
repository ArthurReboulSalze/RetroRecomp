/* Checks of the drive in an MSX quick state of a game of several disks (msx_state_file.inc): the machine's part of a state holds
 * the bytes of the disk in drive A, so a load puts that disk in before reading them (issue 14: they landed on whichever disk the
 * player had in). Then a match's snapshot (msx_snapshot.inc): a disk first written after it was taken comes back as the run began;
 * and the save image: asking for it changes nothing (the kit asks out of a match too), a match alone plays the original disks.
 * The two files and the real disk controller; the CPU, the machine and the player are stand-ins, the drive's bytes written as
 * msx_state.c writes them. Built by tools/msx_drive_state_selftest.py; no ROM.
 * MIT, Retro-Recomp. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "media_request.h"
#include "msx_fdc.h"
#include "platform_io.h"
#include "state_io.h"

#define RR_MSX_DISKS 3
#define RR_MSX_MODEL 3
#define RR_MSX_IDENTITY "0000000000000000000000000000000000000000000000000000000000000000"
#define RR_MSX_STATE_ABI { 1, 2, 3 }

typedef struct {
    uint8_t a, f, b, c, d, e, h, l, a_, f_, b_, c_, d_, e_, h_, l_, i, r, iff1, iff2, im, halted, q, p, ei_block;
    uint16_t pc, sp, ix, iy, wz;
    uint64_t cyc;
} Z80State;
typedef struct { unsigned line, vblank_line; unsigned long frames; uint8_t keys[16], joystick[2]; } MsxMachine;
enum { MSX_CYCLES_PER_LINE = 228, BYTES = 2 * MSX_FDC_TRACKS * MSX_FDC_SPT * MSX_FDC_SECTOR };   /* two-sided disks: three rewritten pass the session's bound */

static MsxFdc fdc;
static MsxMachine machine;
static uint8_t ram[16], disk_data[RR_MSX_DISKS][BYTES];
static const uint32_t disk_sizes[RR_MSX_DISKS] = { BYTES, BYTES, BYTES };
static uint8_t disk_ever[RR_MSX_DISKS], disk_dirty[RR_MSX_DISKS];
static unsigned disk_index;
static Z80State g_z80;
static uint32_t map_built;
static uint64_t g_next_line_cyc, smsrecomp_measured_guest_cycles, step_start;
static int smsrecomp_interp_depth;

static uint64_t msx_next_event(const MsxMachine *m) { return m->line; }
int msx_machine_state(MsxMachine *m, uint8_t *ram64, RetroStateIO *io)
{
    (void)m; (void)ram64;
    rr_state_bytes(io, fdc.disk[0].data, fdc.disk[0].size);
    return io->ok;
}
int msx_machine_state_check_io(const MsxMachine *m, const uint8_t *ram64, RetroStateIO *io, uint64_t *cycles)
{
    static uint8_t scratch[BYTES];
    (void)m; (void)ram64;
    rr_state_bytes(io, scratch, fdc.disk[0].size);
    *cycles = 0;
    return io->ok;
}
void msx_refresh_layout(MsxMachine *m) { (void)m; }

#include "msx_state_file.inc"

static unsigned msx_drive_disk(void) { return disk_index; }
static void disk_take_written(void)
{
    if (!fdc.disk[0].written) return;
    disk_dirty[disk_index] = 1;
    disk_ever[disk_index] = 1;
    fdc.disk[0].written = 0;
}
static void msx_drive_put(unsigned index)
{
    disk_take_written();
    disk_index = index;
    msx_fdc_insert(&fdc, 0, disk_data[index], disk_sizes[index], 0);
}

/* What the match's side of the player gives msx_snapshot.inc. */
static int msx_state_picture = 1, msx_effects_allowed = 1, handed_this_frame, disk_copies, play_media_ready, route_disk_now;
static RrMediaRequest play_media, route_media;
static uint32_t play_media_commands, play_media_boot, route_media_commands, route_media_boot;
static struct { unsigned long frame; } route_events[1];
static unsigned route_event_count, route_next_event;
static uint8_t sram_bytes[8];
static size_t sram_size;
static const uint8_t *rr_resource(int id, size_t *size)
{
    static uint8_t embedded[RR_MSX_DISKS * BYTES];
    for (unsigned n = 0; n < RR_MSX_DISKS; ++n) memset(embedded + n * BYTES, (int)(0x10 + n), BYTES);
    *size = id == 106 ? sizeof embedded : 0;
    return id == 106 ? embedded : NULL;
}
static uint64_t msx_sram_hash(const uint8_t *p, size_t n) { (void)p; return n; }
static uint32_t msx_frame_hash(const MsxMachine *m) { (void)m; return 0; }
static int msx_sram_path(wchar_t *out, size_t n) { (void)out; (void)n; return 0; }
static int msx_sram_notice(void) { return 0; }
static int msx_sram_flush(uint64_t ticks, int now) { (void)ticks; (void)now; return 1; }
static uint64_t SDL_GetTicks64(void) { return 0; }
static struct { struct { uint8_t held; } disk[RR_MSX_DISKS]; } copies;
static int disk_copy_path(unsigned n, wchar_t *out) { (void)n; (void)out; return 0; }
static unsigned disk_saves, notices;
static void disks_save(void) { ++disk_saves; }
static int disk_dirty_any(void) { return disk_dirty[0] || disk_dirty[1] || disk_dirty[2]; }
#define rrhk_tr(en, fr) (en)
#define rrhk_notice(text, ms) ((void)(text), ++notices)

#include "msx_snapshot.inc"

static unsigned passed, failed;
static void expect(const char *what, int ok)
{
    if (ok) ++passed; else { ++failed; fprintf(stderr, "FAIL: %s\n", what); }
}

static int disk_is(unsigned index, uint8_t byte)
{
    for (unsigned n = 0; n < BYTES; ++n) if (disk_data[index][n] != byte) return 0;
    return 1;
}

static void fresh(void)
{
    for (unsigned n = 0; n < RR_MSX_DISKS; ++n) memset(disk_data[n], (int)(0x10 + n), BYTES);
    msx_drive_put(0);
}

int main(void)
{
    static const wchar_t *path = L"drive.rrstate";
    msx_fdc_reset(&fdc);
    fresh();
    msx_drive_put(2);
    expect("a state is saved with the third disk in", msx_state_save(path) == RR_STATE_OK);

    fresh();
    expect("it loads with the first disk in", msx_state_load(path) == RR_STATE_OK);
    expect("the drive has the state's disk again", disk_index == 2 && fdc.disk[0].data == disk_data[2]);
    expect("the first disk is untouched", disk_is(0, 0x10));
    expect("the second disk is untouched", disk_is(1, 0x11));
    expect("the third disk has its own bytes", disk_is(2, 0x12));

    fresh();
    msx_drive_put(2);
    memset(disk_data[2], 0x77, BYTES);
    expect("a load on the same disk", msx_state_load(path) == RR_STATE_OK);
    expect("puts that disk back as the state holds it", disk_index == 2 && disk_is(2, 0x12) && disk_is(0, 0x10));

    /* A state of another build (the one before this field, or another binding): refused as such, nothing touched. */
    static uint8_t other[sizeof disk_data + 4096];
    static const wchar_t *older = L"drive-older.rrstate";
    FILE *f = rr_fopen(path, L"rb");
    const size_t size = f ? fread(other, 1, sizeof other, f) : 0;
    if (f) fclose(f);
    expect("the state is read back", size > RR_STATE_ENVELOPE_HEADER && size < sizeof other);
    other[RR_STATE_ENVELOPE_HEADER] ^= 1;                    /* the first byte of the build binding */
    const uint32_t crc = rr_state_crc(other + RR_STATE_ENVELOPE_HEADER, size - RR_STATE_ENVELOPE_HEADER);
    for (int n = 0; n < 4; ++n) other[84 + n] = (uint8_t)(crc >> (8 * n));
    f = rr_fopen(older, L"wb");
    if (f) { fwrite(other, 1, size, f); fclose(f); }
    fresh();
    msx_drive_put(1);
    expect("another build's state is refused as incompatible", msx_state_load(older) == RR_STATE_INCOMPATIBLE);
    expect("the player's disk stays in after it", disk_index == 1 && fdc.disk[0].data == disk_data[1]);
    expect("and it changed no disk", disk_is(0, 0x10) && disk_is(1, 0x11) && disk_is(2, 0x12));
    rr_remove(older);

    /* A damaged payload: refused, the player's disk stays in and no disk changes. */
    fresh();
    f = rr_fopen(path, L"r+b");
    expect("the file opens", f != NULL);
    if (f) {
        fseek(f, -1, SEEK_END);
        const int last = fgetc(f);
        fseek(f, -1, SEEK_END);
        fputc(last ^ 1, f);
        fclose(f);
    }
    msx_drive_put(1);
    expect("a damaged state is refused", msx_state_load(path) != RR_STATE_OK);
    expect("the player's disk stays in", disk_index == 1 && fdc.disk[0].data == disk_data[1]);
    expect("and no disk changed", disk_is(0, 0x10) && disk_is(1, 0x11) && disk_is(2, 0x12));
    rr_remove(path);

    /* A match's snapshot, then the game writes a disk the snapshot did not carry. */
    static uint8_t first[sizeof disk_data + 4096], second[sizeof disk_data + 4096];
    fresh();
    memset(disk_ever, 0, sizeof disk_ever);
    disks_keep_base();
    const size_t before = msx_snap_save(first, sizeof first);
    expect("a match state is taken with no disk written", before != 0);
    msx_drive_put(2);
    memset(disk_data[2], 0x77, BYTES);
    fdc.disk[0].written = 1;
    msx_drive_put(0);
    expect("it loads after a disk was written and taken out", msx_snap_load(first, before));
    expect("that disk is as the run began", disk_is(2, 0x12) && !disk_ever[2] && disk_index == 0);
    msx_drive_put(1);
    memset(disk_data[1], 0x55, BYTES);
    fdc.disk[0].written = 1;
    expect("it loads with the written disk still in", msx_snap_load(first, before));
    expect("and that one too", disk_is(1, 0x11) && disk_is(0, 0x10) && disk_index == 0);
    msx_drive_put(2);
    memset(disk_data[2], 0x33, BYTES);
    fdc.disk[0].written = 1;
    msx_drive_put(0);
    const size_t with = msx_snap_save(second, sizeof second);
    memset(disk_data[2], 0x44, BYTES);
    expect("a later state carries the written disk", msx_snap_load(second, with) && disk_is(2, 0x33) && disk_ever[2]);
    expect("the first state still takes it back to the start", msx_snap_load(first, before) && disk_is(2, 0x12));

    /* The host's save in a match is where the run begins on every seat. */
    static uint8_t image[sizeof disk_data + 4096];
    fresh();
    memset(disk_data[2] + MSX_FDC_SECTOR, 0x66, MSX_FDC_SECTOR);
    const size_t length = msx_session_image(image, sizeof image, 1);
    fresh();
    memset(disk_ever, 0, sizeof disk_ever);
    expect("the host's disks are laid on a seat", msx_session_image_take(image, length, 1) && disk_data[2][MSX_FDC_SECTOR] == 0x66);
    const size_t shared = msx_snap_save(first, sizeof first);
    msx_drive_put(2);
    memset(disk_data[2], 0x77, BYTES);
    fdc.disk[0].written = 1;
    msx_drive_put(0);
    expect("and a write after the state goes back to the host's bytes",
           msx_snap_load(first, shared) && disk_data[2][MSX_FDC_SECTOR] == 0x66 && disk_data[2][0] == 0x12);

    /* Disks rewritten past what a session carries. The kit asks for the image out of a match too (hostkit.h session_save: Resume's
     * mark at a start): that run goes on with its own disks and saves them. */
    fresh();
    for (unsigned n = 0; n < RR_MSX_DISKS; ++n) memset(disk_data[n], (int)(0xA0 + n), BYTES);
    disks_keep_base();
    memset(disk_ever, 0, sizeof disk_ever);
    memset(disk_dirty, 0, sizeof disk_dirty);
    disk_dirty[1] = 1;
    disk_copies = 1;
    notices = 0;
    expect("the disks pass the session's bound", msx_session_image(NULL, 0, 1) > RRHK_SESSION_MAX_SAVE);
    const size_t asked = msx_session_save(NULL, 0);
    expect("an image that fits is answered", asked && asked <= sizeof image && msx_session_save(image, asked) == asked);
    expect("asking for it changes no disk", disk_is(0, 0xA0) && disk_is(1, 0xA1) && disk_is(2, 0xA2));
    expect("and the disks are still saved", disk_copies == 1 && disk_dirty[1] == 1 && !notices);
    /* A match on them: every seat plays the original disks, the host's own copies are never written, and the player is told once. */
    msx_session_keep_start();
    msx_session_begin(0);
    expect("a match plays the original disks", disk_is(0, 0x10) && disk_is(1, 0x11) && disk_is(2, 0x12));
    expect("the host is told, its copies are kept", notices == 1 && !disk_copies && !disk_dirty_any());
    expect("a restart of the match", msx_session_save_put(image, asked));
    msx_session_begin(0);
    expect("tells nothing again", notices == 1 && !disk_copies && disk_is(2, 0x12));
    disk_saves = 0;
    const bool updated = msx_session_save_commit();
    expect("and its end writes no disk", disk_saves == 0);
    expect("nor says that the save was updated", !updated);

    /* The same disks on a guest: it plays the host's, and is not told about its own. */
    static uint8_t hosts[sizeof disk_data + 4096];
    fresh();
    memset(disk_data[2] + MSX_FDC_SECTOR, 0x66, MSX_FDC_SECTOR);
    const size_t host_size = msx_session_save(hosts, sizeof hosts);
    for (unsigned n = 0; n < RR_MSX_DISKS; ++n) memset(disk_data[n], (int)(0xA0 + n), BYTES);
    notices = 0;
    msx_session_save(image, sizeof image);
    expect("a guest takes the host's image", host_size && msx_session_save_put(hosts, host_size));
    msx_session_begin(0);
    expect("and plays its disks", disk_is(0, 0x10) && disk_data[2][MSX_FDC_SECTOR] == 0x66 && disk_data[2][0] == 0x12 && !notices);

    /* Disks a session carries: the match is on them, and its end writes them back. */
    disk_copies = 1;
    msx_session_save(image, sizeof image);
    msx_session_begin(0);
    expect("a host whose disks fit plays on them and keeps saving",
           disk_copies == 1 && !notices && disk_data[2][MSX_FDC_SECTOR] == 0x66 && disk_is(1, 0x11));
    expect("and its end says so", msx_session_save_commit() && disk_saves == 1);
    printf("{\"passed\": %u, \"failed\": %u}\n", passed, failed);
    return failed != 0;
}
