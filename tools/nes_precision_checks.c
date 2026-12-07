/* Precision mode of the NES host (G10, docs/HOST_KIT.md D57): the switch of native/hostkit/adapters/rrhk_nes.c on the machine itself.
 *
 *   checks <authored mapper | path of an iNES file> <PLAN>
 *
 * PLAN is a list of segments "<mode><frames>" joined by ',': f = the machine's normal paths, e = the exact ones (--exact). A
 * lowercase letter switches there through exact_apply (the adapter's own function, below), an UPPERCASE letter is the mode the
 * machine powers on in (a host started with --exact: only valid first). "f120" is a plain run, "E120" a run of --exact, "f20,e40,f30"
 * two switches in the middle of a game. One run per process (the sound mixer keeps leftovers of an earlier boot in the digests).
 * The cartridge plays on the interpreter alone (the oracle), with a fixed input, so a real game needs no generated code. It prints
 * one JSON line: per frame the digest of the machine and the hash of the frame's sound, per segment whether the deferred PPU clock
 * (rr_ppu_lazy) runs after the switch, and the final hashes. Nothing of the cartridge's bytes is printed. */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "cyc_core.h"
#include "cyc_run.h"
#include "cpu6502.h"
#include "hw_internal.h"
#include "retro_nes.h"

size_t rr_nes_snap_bound(void);
size_t rr_nes_snap_save(void *buffer, size_t capacity);
bool rr_nes_snap_load(const void *buffer, size_t size);
uint64_t rr_nes_digest(void);

bool cyc_native_has(uint16_t pc) { (void)pc; return false; }
void cyc_native_run(void) { abort(); }

#ifdef RR_PRECISION_MUTANT
/* The mutant of the selftest: the switch that never loads the snapshot back (the flag changes, the machine is not set up again). */
#define rr_nes_snap_load(image, size) ((void)(image), (void)(size), true)
#endif
/* BEGIN exact_apply (equal to the one of native/hostkit/adapters/rrhk_nes.c: tests/test_nes_precision.py compares the two texts) */
static bool exact_apply(bool on) {
    if ((rr_nes_exact != 0) == on) return true;
    const size_t size = rr_nes_snap_bound();
    void *image = size ? malloc(size) : NULL;
    bool done = false;
    if (image && rr_nes_snap_save(image, size) == size) {
        rr_nes_exact = on;
        done = rr_nes_snap_load(image, size);
        if (!done) rr_nes_exact = !on;          /* a refused image leaves the machine untouched */
    }
    free(image);
    return done;
}
/* END exact_apply */
#ifdef RR_PRECISION_MUTANT
#undef rr_nes_snap_load
#endif

#define CHECK(x) do { if (!(x)) { fprintf(stderr, "FAIL line %d: %s\n", __LINE__, #x); exit(1); } } while (0)

/* A fixed input: nothing, Start now and then, and a pseudo-random walk of the other buttons from frame 60. */
static uint8_t pad(unsigned frame) {
    if ((frame >= 40 && frame < 44) || (frame >= 90 && frame < 94) || (frame >= 200 && frame < 204)) return 0x10;
    if (frame < 60) return 0;
    const uint32_t x = (frame + 1u) * 2654435761u;
    return (uint8_t)(((x >> 13) & 0xCFu) | (frame % 7u ? 0u : 0x80u));
}
static uint64_t audio_hash(void) {
    int16_t buffer[4096];
    size_t n;
    uint64_t h = 0xcbf29ce484222325ULL;
    while ((n = cyc_audio_read(buffer, 4096))) for (size_t i = 0; i < n; i++) h = (h ^ (uint16_t)buffer[i]) * 0x100000001b3ULL;
    return h;
}
static bool load_cartridge(const char *what) {
    size_t size;
    uint8_t *rom;
    if (what[0] >= '0' && what[0] <= '9' && !strchr(what, '.') && !strchr(what, '/') && !strchr(what, '\\')) {
        const int mapper = atoi(what);       /* the authored cartridge of nes_machine_checks.c: a loop that counts in RAM */
        const size_t prg = mapper == 0 ? 32768 : mapper == 153 ? 524288 : 65536;
        size = 16 + prg;
        rom = (uint8_t *)calloc(1, size);
        CHECK(rom);
        memcpy(rom, "NES\032", 4);
        rom[4] = (uint8_t)(prg / 16384); rom[6] = (uint8_t)(mapper << 4); rom[7] = (uint8_t)(mapper & 0xF0);
        if (mapper == 153) { rom[7] |= 8; rom[10] = 0x70; rom[11] = 7; }
        for (size_t pos = 16; pos < size; pos += 4096) {
            rom[pos] = 0xE6; rom[pos + 1] = 0; rom[pos + 2] = 0x4C; rom[pos + 3] = 0; rom[pos + 4] = 0x80;
            rom[pos + 4090] = rom[pos + 4092] = rom[pos + 4094] = 0;
            rom[pos + 4091] = rom[pos + 4093] = rom[pos + 4095] = 0x80;
        }
    } else {
        FILE *file = fopen(what, "rb");
        if (!file) return false;
        fseek(file, 0, SEEK_END);
        const long length = ftell(file);
        fseek(file, 0, SEEK_SET);
        if (length <= 16) { fclose(file); return false; }
        size = (size_t)length;
        rom = (uint8_t *)malloc(size);
        CHECK(rom);
        CHECK(fread(rom, 1, size, file) == size);
        fclose(file);
    }
    const bool ok = cyc_load_ines(rom, size);
    free(rom);
    return ok;
}

int main(int argc, char **argv) {
    if (argc != 3) { fprintf(stderr, "usage: checks <mapper|rom> <plan>\n"); return 2; }
    CHECK(load_cartridge(argv[1]));
    cyc_run_native = false;
    /* The plan: segments of one mode each; only the first may be uppercase (the mode at power-on). */
    struct { char mode; unsigned frames; } segment[32];
    unsigned count = 0, total = 0;
    for (const char *p = argv[2]; *p;) {
        CHECK(count < 32 && (*p == 'f' || *p == 'e' || *p == 'F' || *p == 'E') && (count == 0 || (*p == 'f' || *p == 'e')));
        segment[count].mode = *p++;
        char *end;
        segment[count].frames = (unsigned)strtoul(p, &end, 10);
        CHECK(end != p && segment[count].frames);
        total += segment[count++].frames;
        p = end;
        if (*p == ',') p++;
    }
    CHECK(count);
    if (segment[0].mode == 'E') rr_nes_exact = true;      /* --exact: set before the power-on */
    cyc_power_on(0);
    cyc_run_power_on();
    cyc_audio_enable(48000);
    uint64_t *digest = (uint64_t *)malloc(total * sizeof(uint64_t)), *sound = (uint64_t *)malloc(total * sizeof(uint64_t));
    CHECK(digest && sound);
    unsigned frame = 0;
    bool lazy[32], exact[32];
    for (unsigned s = 0; s < count; s++) {
        const char mode = segment[s].mode;
        if (mode == 'e') CHECK(exact_apply(true));
        if (mode == 'f') CHECK(exact_apply(false));
        exact[s] = rr_nes_exact;
        lazy[s] = rr_ppu_lazy;
        for (unsigned i = 0; i < segment[s].frames; i++, frame++) {
            cyc_set_controller(0, pad(frame));
            cyc_run_frame();
            digest[frame] = rr_nes_digest();
            sound[frame] = audio_hash();
        }
    }
    printf("{\"cartridge\":\"%s\",\"plan\":\"%s\",\"pal\":%d,\"frames\":%u,\"hw\":\"%016llx\",\"mem\":\"%016llx\",\"lazy\":[", argv[1], argv[2], RR_NES_PAL,
           total, (unsigned long long)cyc_hw_state_hash(), (unsigned long long)cyc_mem_state_hash());
    for (unsigned s = 0; s < count; s++) printf("%s%d", s ? "," : "", lazy[s] ? 1 : 0);
    printf("],\"exact\":[");
    for (unsigned s = 0; s < count; s++) printf("%s%d", s ? "," : "", exact[s] ? 1 : 0);
    printf("],\"digests\":\"");
    for (unsigned f = 0; f < total; f++) printf("%016llx", (unsigned long long)digest[f]);
    printf("\",\"audio\":\"");
    for (unsigned f = 0; f < total; f++) printf("%016llx", (unsigned long long)sound[f]);
    printf("\"}\n");
    free(digest); free(sound);
    return 0;
}
