/* Checks of the drive in an MSX quick state of a game of several disks (msx_state_file.inc): the machine's part of a state holds
 * the bytes of the disk in drive A, so a load puts that disk in before reading them (issue 14: they landed on whichever disk the
 * player had in). The file and the real disk controller; the CPU, the machine and the player's two drive functions are
 * stand-ins, the drive's bytes written as msx_state.c writes them. Built by tools/msx_drive_state_selftest.py; no ROM.
 * MIT, Retro-Recomp. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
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
typedef struct { unsigned line; } MsxMachine;
enum { MSX_CYCLES_PER_LINE = 228, BYTES = MSX_FDC_TRACKS * MSX_FDC_SPT * MSX_FDC_SECTOR };   /* a one-sided disk, the smallest the drive takes */

static MsxFdc fdc;
static MsxMachine machine;
static uint8_t ram[16], disk[RR_MSX_DISKS][BYTES];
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
static void msx_drive_put(unsigned index)
{
    disk_index = index;
    msx_fdc_insert(&fdc, 0, disk[index], BYTES, 0);
}

static unsigned passed, failed;
static void expect(const char *what, int ok)
{
    if (ok) ++passed; else { ++failed; fprintf(stderr, "FAIL: %s\n", what); }
}

static int disk_is(unsigned index, uint8_t byte)
{
    for (unsigned n = 0; n < BYTES; ++n) if (disk[index][n] != byte) return 0;
    return 1;
}

static void fresh(void)
{
    for (unsigned n = 0; n < RR_MSX_DISKS; ++n) memset(disk[n], (int)(0x10 + n), BYTES);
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
    expect("the drive has the state's disk again", disk_index == 2 && fdc.disk[0].data == disk[2]);
    expect("the first disk is untouched", disk_is(0, 0x10));
    expect("the second disk is untouched", disk_is(1, 0x11));
    expect("the third disk has its own bytes", disk_is(2, 0x12));

    fresh();
    msx_drive_put(2);
    memset(disk[2], 0x77, BYTES);
    expect("a load on the same disk", msx_state_load(path) == RR_STATE_OK);
    expect("puts that disk back as the state holds it", disk_index == 2 && disk_is(2, 0x12) && disk_is(0, 0x10));

    /* A damaged payload: refused, the player's disk stays in and no disk changes. */
    fresh();
    FILE *f = rr_fopen(path, L"r+b");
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
    expect("the player's disk stays in", disk_index == 1 && fdc.disk[0].data == disk[1]);
    expect("and no disk changed", disk_is(0, 0x10) && disk_is(1, 0x11) && disk_is(2, 0x12));
    rr_remove(path);
    printf("{\"passed\": %u, \"failed\": %u}\n", passed, failed);
    return failed != 0;
}
