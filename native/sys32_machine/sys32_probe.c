/* Headless runner of the System 32 board (development tool, tools/sys32_probe.py): runs a set on the reference core and writes what the
 * V60 did. No window, no sound output, no pacing. Original RetroRecomp code: MIT.
 *
 *   sys32_probe <maincpu.bin> <soundcpu.bin> <kind> <frames> [--trace FILE FRAMES] [--census FILE] [--hash FILE] [--inputs FILE]
 *
 * An input script has lines « frame p1 p2 service12 extra1 extra2 extra3 » (hexadecimal port values but the frame). */
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "sys32_board.h"
#include "sys32_sched.h"

/* The sound board and the picture are not there yet: the Z80 never runs, its interrupts go nowhere. */
void sys32_signal_sound_irq(int which) { (void)which; }
void sys32_clear_sound_irq(int which) { (void)which; }
void sys32_sound_start(void) {}
void sys32_sound_reset(void) {}
void sys32_sound_reset_line(bool asserted) { (void)asserted; }
void sys32_video_sprites(int erase, int swap) { (void)erase; (void)swap; }

static FILE *trace, *hashes, *inputs;
static uint32_t last_pc;
static uint64_t trace_frames;
/* How many times each address began an instruction. The code is in the ROM (two windows) or in the work RAM. */
static uint32_t *executed_rom, executed_ram[0x10000];
static uint64_t executed_other, instructions;
static const char *census_path;

static uint8_t *load(const char *path, uint32_t *bytes) {
    FILE *f = fopen(path, "rb");
    if (!f) { fprintf(stderr, "cannot open %s\n", path); exit(2); }
    fseek(f, 0, SEEK_END);
    *bytes = (uint32_t)ftell(f);
    fseek(f, 0, SEEK_SET);
    uint8_t *data = malloc(*bytes ? *bytes : 1);
    if (!data || fread(data, 1, *bytes, f) != *bytes) { fprintf(stderr, "cannot read %s\n", path); exit(2); }
    fclose(f);
    return data;
}

static void write_census(void);

void sys32_v60_stopped(const char *reason) {
    printf("STOPPED: %s (pc %08x, frame %" PRIu64 ", %" PRIu64 " instructions)\n", reason, sys32_v60_register(SYS32_V60_PC),
           sys32_board.frame, instructions);
    if (census_path) write_census();
    if (trace) fclose(trace);
    exit(3);
}

static void before(void *context, uint32_t pc) {
    (void)context;
    last_pc = pc;
    ++instructions;
    if (trace && sys32_board.frame < trace_frames)
        fprintf(trace, "%08X %08X %08X %08X\n", pc, sys32_v60_register(0), sys32_v60_register(1), sys32_v60_register(SYS32_V60_SP));
    if (census_path) {
        uint32_t address = pc & 0xffffff;
        if (address < 0x200000) ++executed_rom[address];
        else if (address >= 0xf00000) ++executed_rom[address & 0xfffff];
        else if (address >> 20 == 2) ++executed_ram[address & 0xffff];
        else ++executed_other;
    }
}

static void write_census(void) {
    FILE *f = fopen(census_path, "w");
    if (!f) return;
    for (uint32_t a = 0; a < 0x200000; ++a)
        if (executed_rom[a]) fprintf(f, "rom %06x %u\n", a, executed_rom[a]);
    for (uint32_t a = 0; a < 0x10000; ++a)
        if (executed_ram[a]) {
            fprintf(f, "ram %06x %u ", a, executed_ram[a]);
            for (int i = 0; i < 24; ++i) fprintf(f, "%02x", (uint8_t)(sys32_fetch16(NULL, (0x200000 + a + i) & ~1u) >> ((a + i) & 1) * 8));
            fputc('\n', f);
        }
    fprintf(f, "other %" PRIu64 "\ntotal %" PRIu64 "\n", executed_other, instructions);
    fclose(f);
}

static void unmapped(uint32_t address, uint16_t data, int write) {
    static int shown;
    if (shown++ < 40) printf("unmapped %s %06x %04x (pc %08x frame %" PRIu64 ")\n",
                             write == 0 ? "read" : write == 1 ? "write" : write == 2 ? "in" : "out", address, data,
                             sys32_v60_register(SYS32_V60_PC), sys32_board.frame);
}

/* The checksums tools/sys32_probe.py compares with MAME's: 32-bit little-endian words. */
static uint32_t checksum(const uint16_t *words, size_t count) {
    uint32_t h = 0;
    for (size_t i = 0; i < count; i += 2) h = h * 31 + (words[i] | (uint32_t)words[i + 1] << 16);
    return h;
}

static uint64_t frames_begun;

static void next_inputs(void) {
    static unsigned at, v[6];
    static int pending;
    while (inputs) {
        if (!pending) {
            if (fscanf(inputs, "%u %x %x %x %x %x %x", &at, &v[0], &v[1], &v[2], &v[3], &v[4], &v[5]) != 7) { fclose(inputs); inputs = NULL; return; }
            pending = 1;
        }
        if (at > frames_begun) return;
        Sys32Inputs *in = &sys32_board.inputs;
        in->p1 = (uint8_t)v[0]; in->p2 = (uint8_t)v[1]; in->service12 = (uint8_t)v[2];
        in->extra1 = (uint8_t)v[3]; in->extra2 = (uint8_t)v[4]; in->extra3 = (uint8_t)v[5];
        pending = 0;
    }
}

static void at_vblank(void) {
    if (hashes) fprintf(hashes, "%" PRIu64 " %08x %08x %08x %08x\n", sys32_board.frame + 1, last_pc, checksum(sys32_board.workram, 0x8000),
                        checksum(sys32_board.videoram, 0x10000), checksum(sys32_board.spriteram, 0x10000));
    /* The values the program reads from this frame on (a route line « 1 » is the state of the first blanking). */
    ++frames_begun;
    next_inputs();
}

int main(int argc, char **argv) {
    if (argc < 5) { fprintf(stderr, "usage: sys32_probe maincpu soundcpu kind frames [options]\n"); return 2; }
    sys32_board.maincpu = load(argv[1], &sys32_board.maincpu_bytes);
    sys32_board.soundcpu = load(argv[2], &sys32_board.soundcpu_bytes);
    sys32_board.kind = atoi(argv[3]);
    uint64_t frames = strtoull(argv[4], NULL, 10);
    for (int i = 5; i < argc; ++i) {
        if (!strcmp(argv[i], "--trace") && i + 2 < argc) { trace = fopen(argv[++i], "w"); trace_frames = strtoull(argv[++i], NULL, 10); }
        else if (!strcmp(argv[i], "--census") && i + 1 < argc) census_path = argv[++i];
        else if (!strcmp(argv[i], "--hash") && i + 1 < argc) hashes = fopen(argv[++i], "w");
        else if (!strcmp(argv[i], "--inputs") && i + 1 < argc) inputs = fopen(argv[++i], "r");
        else { fprintf(stderr, "unknown option %s\n", argv[i]); return 2; }
    }
    memset(&sys32_board.inputs, 0xff, sizeof(sys32_board.inputs));
    if (census_path && !(executed_rom = calloc(0x200000, sizeof(*executed_rom)))) return 2;
    sys32_board.unmapped = unmapped;
    sys32_board.at_vblank = at_vblank;
    sys32_board_trace(before);
    sys32_board_start();
    while (sys32_board.frame < frames) {
        sys32_board_frame();
    }
    if (census_path) write_census();
    if (trace) fclose(trace);
    if (hashes) fclose(hashes);
    printf("frames %" PRIu64 " instructions %" PRIu64 " pc %08x\n", sys32_board.frame, instructions, sys32_v60_register(SYS32_V60_PC));
    return 0;
}
