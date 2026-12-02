/* A CD-i machine without a window (Retro-Recomp's own code, MIT): runs a disc for a number of fields with a pointer script and writes what the
 * machine did, field by field. Development and conversion checks only, never in a game.
 *
 *     cdi_probe --rom FILE [--disc TABLE] [--fields N] [--input FILE] [--trace FILE] [--shots FOLDER --every N] [--wav FILE]
 *               [--nvram FILE] [--ntsc] [--menu] [--start SECONDS] [--log N] [--os9] [--report] [--observe FILE]
 *     cdi_probe --handlers FILE      the engine's handler of each opcode, for the generator of the steps
 *
 * The input script has one line per change: `field x y buttons` (x 0-767, y 0-559, buttons bit 0 and 1). `--menu` shows the player's own menu
 * instead of starting the disc. The exit code is 0 when every field ran, 3 when the machine stopped before. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "cdi.h"
#include "cdi_machine.h"
#include "cdi_steps.h"
#include "disc.h"

static uint8_t rom[0x80000];
static int16_t sound[2 * 4096];

static int usage(const char *why) {
    fprintf(stderr, "cdi_probe: %s\n", why);
    return 2;
}

static int load(const char *path, void *data, size_t size) {
    FILE *f = fopen(path, "rb");
    const int good = f && fread(data, 1, size, f) == size;
    if (f) fclose(f);
    return good;
}

static void picture(const cdi *m, const char *folder, int field) {
    char path[1024];
    int w, h, stride;
    const uint32_t *p = cdi_screen((cdi *)m, &w, &h, &stride);
    snprintf(path, sizeof path, "%s/f%06d.ppm", folder, field);
    FILE *f = fopen(path, "wb");
    if (!f) return;
    fprintf(f, "P6\n%d %d\n255\n", w, h);
    for (int y = 0; y < h; y++)
        for (int x = 0; x < w; x++) {
            const uint32_t v = p[y * stride + x];
            fputc(v >> 16 & 255, f);
            fputc(v >> 8 & 255, f);
            fputc(v & 255, f);
        }
    fclose(f);
}

static void le32(FILE *f, uint32_t v) {
    for (int i = 0; i < 4; i++) fputc(v >> 8 * i & 255, f);
}

static void wav_header(FILE *f, uint32_t bytes) {
    fwrite("RIFF", 1, 4, f);
    le32(f, bytes + 36);
    fwrite("WAVEfmt ", 1, 8, f);
    le32(f, 16);
    le32(f, 1 | 2 << 16);
    le32(f, CDI_AUDIO_RATE);
    le32(f, CDI_AUDIO_RATE * 4);
    le32(f, 4 | 16 << 16);
    fwrite("data", 1, 4, f);
    le32(f, bytes);
}

int main(int argc, char **argv) {
    const char *rom_path = NULL, *disc_path = NULL, *input = NULL, *trace_path = NULL, *shots = NULL, *wav_path = NULL, *nvram = NULL;
    int fields = 600, every = 100, ntsc = 0, menu = 0, log = 0, os9 = 0, report = 0;
    int64_t start = rr_cdi_seconds(2000, 1, 1, 12, 0, 0);
    for (int i = 1; i < argc; i++) {
        const char *a = argv[i];
        if (!strcmp(a, "--ntsc")) ntsc = 1;
        else if (!strcmp(a, "--menu")) menu = 1;
        else if (!strcmp(a, "--os9")) os9 = 1;
        else if (!strcmp(a, "--report")) report = 1;
        else if (i + 1 >= argc) return usage(a);
        else if (!strcmp(a, "--handlers")) {
            FILE *f = fopen(argv[++i], "wb");
            if (!f) return usage("the list of handlers cannot be written");
            for (int op = 0; op < 65536; op++) fprintf(f, "%s\n", rr_cdi_handler(op));
            fclose(f);
            return 0;
        }
        else if (!strcmp(a, "--observe")) rr_cdi_observe(argv[++i]);
        else if (!strcmp(a, "--rom")) rom_path = argv[++i];
        else if (!strcmp(a, "--disc")) disc_path = argv[++i];
        else if (!strcmp(a, "--input")) input = argv[++i];
        else if (!strcmp(a, "--trace")) trace_path = argv[++i];
        else if (!strcmp(a, "--shots")) shots = argv[++i];
        else if (!strcmp(a, "--wav")) wav_path = argv[++i];
        else if (!strcmp(a, "--nvram")) nvram = argv[++i];
        else if (!strcmp(a, "--fields")) fields = atoi(argv[++i]);
        else if (!strcmp(a, "--every")) every = atoi(argv[++i]);
        else if (!strcmp(a, "--log")) log = atoi(argv[++i]);
        else if (!strcmp(a, "--start")) start = strtoll(argv[++i], NULL, 10);
        else return usage(a);
    }
    if (!rom_path || !load(rom_path, rom, sizeof rom)) return usage("a 512 KiB player ROM is needed (--rom)");
    if (every < 1) return usage("--every");
    cdi *m = cdi_create(rom, sizeof rom);
    disc *d = NULL;
    if (!m) return usage("no memory");
    if (nvram) load(nvram, rr_cdi_nvram(m), RR_CDI_NVRAM_BYTES);       /* a missing file: a blank memory, as a new player */
    cdi_set_pal(m, !ntsc);
    cdi_set_log(m, log);
    cdi_set_faults(m, log > 0);
    cdi_set_os9trace(m, os9);
    if (disc_path) {
        char err[256];
        d = disc_open(disc_path, err, sizeof err, NULL, NULL);
        if (!d) return usage(err);
        cdi_set_disc(m, d);
    }
    rr_cdi_start(m, start);
    cdi_reset(m);

    FILE *trace = trace_path ? fopen(trace_path, "wb") : NULL, *script = input ? fopen(input, "rb") : NULL;
    FILE *wav = wav_path ? fopen(wav_path, "wb") : NULL;
    if (input && !script) return usage("the input script cannot be opened");
    if (wav) wav_header(wav, 0);
    int next = -1, x = 0, y = 0, buttons = 0, done = 0;
    uint32_t sound_bytes = 0;
    if (script && fscanf(script, "%d %d %d %d", &next, &x, &y, &buttons) != 4) next = -1;
    uint64_t audio = 0xcbf29ce484222325ull;
    for (; done < fields; done++) {
        while (next == done) {
            cdi_set_pointer(m, x, y, buttons);
            if (fscanf(script, "%d %d %d %d", &next, &x, &y, &buttons) != 4) next = -1;
        }
        int px, py, pressed;
        if (d && !menu && rr_cdi_play(done, &px, &py, &pressed)) cdi_set_pointer(m, px, py, pressed);
        if (!cdi_run_frame(m)) break;
        for (int n; (n = cdi_audio(m, sound, 4096)) > 0;) {
            for (int i = 0; i < 2 * n; i++) audio = (audio ^ (uint16_t)sound[i]) * 0x100000001b3ull;
            if (wav) sound_bytes += (uint32_t)fwrite(sound, 1, (size_t)n * 4, wav);
        }
        if (trace) {
            RrCdiHashes h;
            rr_cdi_hashes(m, &h);
            fprintf(trace, "%d\t%lld\t%06x\t%016llx\t%016llx\t%016llx\t%016llx\n", done, h.clock, h.pc, (unsigned long long)h.cpu,
                    (unsigned long long)h.ram, (unsigned long long)h.picture, (unsigned long long)audio);
        }
        if (shots && (done + 1) % every == 0) picture(m, shots, done + 1);
    }
    if (trace) fclose(trace);
    if (script) fclose(script);
    if (wav) {
        rewind(wav);
        wav_header(wav, sound_bytes);
        fclose(wav);
    }
    if (nvram) {
        FILE *f = fopen(nvram, "wb");
        if (f) {
            fwrite(rr_cdi_nvram(m), 1, RR_CDI_NVRAM_BYTES, f);
            fclose(f);
        }
    }
    if (report) cdi_report(m);
    unsigned long long native, interpreted;
    rr_cdi_counts(m, &native, &interpreted);
    printf("fields %d of %d, %.2f s of the machine, native %llu, interpreted %llu\n", done, fields, cdi_seconds(m), native, interpreted);
    cdi_destroy(m);
    disc_close(d);
    return done == fields ? 0 : 3;
}
