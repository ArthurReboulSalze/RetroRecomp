/* A Mega-CD without a window (Retro-Recomp's own code, MIT): runs a disc for a number of frames with a pad script and writes what the machine did, frame by
 * frame. Conversion and development checks only, never in a game.
 *
 *     megacd_probe --bios FILE --zone us|eu|jp [--disc PACK] [--frames N] [--input FILE] [--backup FILE] [--trace FILE] [--shots FOLDER --every N] [--pads 3|6] [--rewind FRAME]
 *                  [--observe FILE --observe-z80 FILE]
 *
 * The input script has one line per change: `frame pad1 pad2` (hexadecimal), and the aim in a gun game (megacd_gun.h). `--backup` is read when it exists (a formatted
 * memory otherwise) and is written back at the end. `--rewind`: the state is taken after that frame, ten frames run, the state comes back and they run
 * again (the trace has them twice). One JSON line on the output; exit code 0 when every frame ran, 3 when the machine stopped before, 2 for an unusable command. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "megacd_backup.h"
#include "megacd_disc.h"
#include "megacd_gun.h"
#include "megacd_machine.h"
#include "retro_console16.h"
#include "megacd_z80.h"

static int usage(const char *why)
{
    fprintf(stderr, "megacd_probe: %s\n", why);
    return 2;
}
static int load(const char *path, void *data, size_t size)
{
    FILE *f = fopen(path, "rb");
    const int good = f && fread(data, 1, size, f) == size;
    if (f) fclose(f);
    return good;
}
static void picture(const char *folder, int frame)
{
    const SegaCDMachine *m = rr_megacd();
    char path[1024];
    snprintf(path, sizeof path, "%s/f%06d.ppm", folder, frame);
    FILE *f = fopen(path, "wb");
    if (!f) return;
    fprintf(f, "P6\n%u %u\n255\n", m->width, m->height);
    for (unsigned y = 0; y < m->height; ++y)
        for (unsigned x = 0; x < m->width; ++x) {
            const uint32_t p = m->pixels[y][x];
            fputc(p >> 16 & 255, f); fputc(p >> 8 & 255, f); fputc(p & 255, f);
        }
    fclose(f);
}

int main(int argc, char **argv)
{
    static uint8_t bios[RR_MEGACD_BIOS], backup[RR_MEGACD_BACKUP];
    const char *bios_path = NULL, *disc_path = NULL, *input = NULL, *backup_path = NULL, *trace_path = NULL, *shots = NULL, *observed = NULL, *observed_z80 = NULL;
    int frames = 600, every = 100, zone = -1, buttons = 3, rewind_at = 0;
    for (int i = 1; i < argc; ++i) {
        const char *a = argv[i];
        if (i + 1 >= argc) return usage(a);
        const char *value = argv[++i];
        if (!strcmp(a, "--bios")) bios_path = value;
        else if (!strcmp(a, "--disc")) disc_path = value;
        else if (!strcmp(a, "--input")) input = value;
        else if (!strcmp(a, "--backup")) backup_path = value;
        else if (!strcmp(a, "--trace")) trace_path = value;
        else if (!strcmp(a, "--shots")) shots = value;
        else if (!strcmp(a, "--observe")) observed = value;
        else if (!strcmp(a, "--observe-z80")) observed_z80 = value;
        else if (!strcmp(a, "--frames")) frames = atoi(value);
        else if (!strcmp(a, "--every")) every = atoi(value);
        else if (!strcmp(a, "--pads")) buttons = atoi(value);
        else if (!strcmp(a, "--rewind")) rewind_at = atoi(value);
        else if (!strcmp(a, "--zone")) zone = !strcmp(value, "us") ? RR_MEGACD_US : !strcmp(value, "eu") ? RR_MEGACD_EU : !strcmp(value, "jp") ? RR_MEGACD_JP : -1;
        else return usage(a);
    }
    if (!bios_path || !load(bios_path, bios, sizeof bios)) return usage("a 128 KiB BIOS is needed (--bios)");
    if (zone < 0) return usage("--zone us, eu or jp");
#if RR_MEGACD_PAL
    if (zone != RR_MEGACD_EU) return usage("this build is a 50 Hz machine");
#else
    if (zone == RR_MEGACD_EU) return usage("this build is a 60 Hz machine");
#endif
    if (every < 1) return usage("--every");
    if (!backup_path || !load(backup_path, backup, sizeof backup)) rr_megacd_backup_format(backup);
    if (observed || observed_z80) rr_megacd_observe();
    if (!rr_megacd_start(bios, (uint8_t)zone, backup, NULL)) return usage("the machine does not start");
    rr_megacd_pads(buttons == 6);
    static RrMegaCdDisc disc;
    char text[512];
    if (disc_path) {
        RrDiscPack *pack = rr_disc_pack_open(disc_path, text, sizeof text);
        if (!pack || !rr_megacd_disc_open(&disc, pack, 0, text, sizeof text)) return usage(text);
        if (!rr_megacd_insert(&disc.toc, rr_megacd_disc_read, &disc)) return usage("the drive cannot mount this disc");
    }
    FILE *trace = trace_path ? fopen(trace_path, "wb") : NULL, *script = input ? fopen(input, "rb") : NULL;
    if (input && !script) return usage("the input script cannot be opened");
    if (trace_path && !trace) return usage("the trace cannot be written");
    int next = -1, done = 0;
    RrMegaCdInput want = {0};
    uint8_t *kept = NULL;
    unsigned pad1 = 0, pad2 = 0;
    if (script && rr_megacd_input_line(script, &want)) next = (int)want.frame;
    for (; done < frames; ++done) {
        while (next == done) {
            pad1 = want.pad1; pad2 = want.pad2; rr_megacd_aim(&want);
            next = rr_megacd_input_line(script, &want) ? (int)want.frame : -1;
        }
        if (rr_megacd_frame((uint16_t)pad1, (uint16_t)pad2)) break;
        if (trace) fprintf(trace, "%d %016llx\n", done, (unsigned long long)rr_megacd_hash());
        if (shots && (done + 1) % every == 0) picture(shots, done + 1);
        if (rewind_at && done + 1 == rewind_at && !kept) {
            if (!(kept = malloc(rr_megacd_state_bytes()))) return usage("no memory for the state");
            rr_megacd_state_save(kept);
        }
        else if (kept && done + 1 == rewind_at + 10 && rewind_at) {
            if (!rr_megacd_state_load(kept, rr_megacd_state_bytes())) return usage("the state is refused");
            done = rewind_at - 1; rewind_at = 0;
        }
    }
    if (trace) fclose(trace);
    if (script) fclose(script);
    uint32_t seen = 0;
    if (observed && !rr_megacd_observed(observed, &seen)) return usage("the observed instructions cannot be written, or are too many");
    if (observed_z80) {
        FILE *f = fopen(observed_z80, "wb");
        if (!f) return usage("the observed Z80 code cannot be written");
        fputc('{', f); rr_megacd_z80_seen(f); fputc('}', f);
        if (fclose(f)) return usage("the observed Z80 code cannot be written");
    }
    if (backup_path) {
        FILE *f = fopen(backup_path, "wb");
        if (!f || fwrite(rr_megacd_backup(), 1, RR_MEGACD_BACKUP, f) != RR_MEGACD_BACKUP) return usage("the backup memory cannot be written");
        fclose(f);
    }
    RrMegaCdCounts n;
    rr_megacd_counts(&n);
    rr_megacd_fault(text, sizeof text);
    printf("{\"frames\": %d, \"asked\": %d, \"native\": [%llu, %llu, %llu], \"interpreted\": [%llu, %llu, %llu], \"open_bus\": [%llu, %llu], "
           "\"address_errors\": [%llu, %llu], \"cdda_faults\": %u, \"unknown_command\": %u, \"observed\": %u, \"hash\": \"%016llx\", \"fault\": \"%s\"", done, frames,
           (unsigned long long)n.native[0], (unsigned long long)n.native[1], (unsigned long long)n.native[2], (unsigned long long)n.interpreted[0],
           (unsigned long long)n.interpreted[1], (unsigned long long)n.interpreted[2], (unsigned long long)n.open_bus[0], (unsigned long long)n.open_bus[1],
           (unsigned long long)n.address_errors[0], (unsigned long long)n.address_errors[1], n.cdda_faults, n.unknown_command, seen,
           (unsigned long long)rr_megacd_hash(), text);
#if RR16_GUN
    rr16_gun_report(stdout);
#endif
    puts("}");
    return done == frames ? 0 : 3;
}
