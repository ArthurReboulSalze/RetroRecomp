/* Headless runner of the System 32 board (development tool, tools/sys32_probe.py): runs a set on the reference core and writes what the
 * V60 did. No window, no sound output, no pacing. Original RetroRecomp code: MIT.
 *
 *   sys32_probe <maincpu.bin> <soundcpu.bin> <kind> <frames> [--trace FILE FRAMES] [--census FILE] [--hash FILE] [--inputs FILE]
 *               [--graphics tiles.bin sprites.bin [--pictures FILE] [--picture FRAME FILE.ppm]...] [--sound FILE] [--memory FRAME FILE] [--reference] [--state-check FRAME FRAMES] [--module NUMBER] [--link NUMBER] [--mcu FILE TABLE] [--analog A1 A2 A3 A4]
 *
 * An input script has lines « frame p1 p2 service12 extra1 extra2 extra3 » (hexadecimal port values but the frame), and more when the board
 * has them: « a1 a2 a3 a4 » the converter's inputs, then « x1 y1 x2 y2 x3 y3 » the trackballs' positions. */
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "sys32_board.h"
#include "sys32_sched.h"
#include "sys32_sound.h"
#include "sys32_state.h"
#include "sys32_v25.h"
#include "sys32_video.h"
#include "z80_board_cpu.h"

RR_BOARD_Z80(0)

static FILE *trace, *hashes, *inputs;
static uint32_t last_pc;
static uint64_t trace_frames;
/* How many times each address began an instruction. The code is in the ROM (two windows) or in the work RAM. */
static uint32_t *executed_rom, executed_ram[0x10000];
static uint64_t executed_other, instructions;
static const char *census_path, *inputs_path;
static uint64_t state_frame, state_span;
static int second_run, rewound;
/* Pictures: a checksum line a frame, and whole ones asked by number. */
static FILE *pictures, *sound;
extern const Sys32V60Native sys32_v60_game;
static uint64_t memory_frame;
static const char *memory_path;
static struct { uint64_t frame; const char *path; } wanted[32];
static int wanted_count;
static uint32_t pixels[SYS32_WIDTH * SYS32_HEIGHT];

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
    static unsigned at, v[16];
    static char line[256];
    static int pending;
    if (rewound) pending = rewound = 0;                 /* the route starts again: its lines are read up to the present frame */
    while (inputs) {
        if (!pending) {
            if (!fgets(line, sizeof(line), inputs)) { fclose(inputs); inputs = NULL; return; }
            for (int i = 0; i < 4; ++i) v[6 + i] = sys32_board.inputs.analog[i];        /* what a short line does not say stays as it was */
            for (int i = 0; i < 6; ++i) v[10 + i] = sys32_board.inputs.track[i];
            if (sscanf(line, "%u %x %x %x %x %x %x %x %x %x %x %x %x %x %x %x %x", &at, &v[0], &v[1], &v[2], &v[3], &v[4], &v[5], &v[6], &v[7], &v[8], &v[9],
                       &v[10], &v[11], &v[12], &v[13], &v[14], &v[15]) < 7) continue;
            pending = 1;
        }
        if (at > frames_begun) return;
        Sys32Inputs *in = &sys32_board.inputs;
        in->p1 = (uint8_t)v[0]; in->p2 = (uint8_t)v[1]; in->service12 = (uint8_t)v[2];
        in->extra1 = (uint8_t)v[3]; in->extra2 = (uint8_t)v[4]; in->extra3 = (uint8_t)v[5];
        for (int i = 0; i < 4; ++i) in->analog[i] = (uint8_t)v[6 + i];
        for (int i = 0; i < 6; ++i) in->track[i] = (uint16_t)v[10 + i];
        pending = 0;
    }
}

static void picture(uint64_t frame) {
    int width = sys32_video_draw(pixels);
    if (pictures) {
        uint32_t h = 0;
        for (int y = 0; y < SYS32_HEIGHT; ++y)
            for (int x = 0; x < width; ++x) h = h * 31 + pixels[y * SYS32_WIDTH + x];
        fprintf(pictures, "%" PRIu64 " %d %08x\n", frame, width, h);
    }
    for (int i = 0; i < wanted_count; ++i) {
        if (wanted[i].frame != frame) continue;
        FILE *f = fopen(wanted[i].path, "wb");
        if (!f) continue;
        fprintf(f, "P6\n%d %d\n255\n", width, SYS32_HEIGHT);
        for (int y = 0; y < SYS32_HEIGHT; ++y)
            for (int x = 0; x < width; ++x) {
                uint32_t p = pixels[y * SYS32_WIDTH + x];
                fputc(p >> 16 & 255, f); fputc(p >> 8 & 255, f); fputc(p & 255, f);
            }
        fclose(f);
    }
}

static void at_vblank(void) {
    if (memory_path && sys32_board.frame + 1 == memory_frame) {
        FILE *f = fopen(memory_path, "wb");
        if (f) {
            fwrite(sys32_board.workram, 1, sizeof(sys32_board.workram), f);
            fwrite(sys32_board.shared, 1, sizeof(sys32_board.shared), f);
            fclose(f);
        }
    }
    if (sys32_graphics.tiles && (pictures || wanted_count)) picture(sys32_board.frame + 1);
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
    int reference = 0;
    memset(&sys32_board.inputs, 0xff, sizeof(sys32_board.inputs));
    memset(sys32_board.inputs.track, 0, sizeof(sys32_board.inputs.track));
    for (int i = 5; i < argc; ++i) {
        if (!strcmp(argv[i], "--trace") && i + 2 < argc) { trace = fopen(argv[++i], "w"); trace_frames = strtoull(argv[++i], NULL, 10); }
        else if (!strcmp(argv[i], "--census") && i + 1 < argc) census_path = argv[++i];
        else if (!strcmp(argv[i], "--hash") && i + 1 < argc) hashes = fopen(argv[++i], "w");
        else if (!strcmp(argv[i], "--inputs") && i + 1 < argc) inputs = fopen(inputs_path = argv[++i], "r");
        else if (!strcmp(argv[i], "--graphics") && i + 2 < argc) {
            sys32_graphics.tiles = load(argv[++i], &sys32_graphics.tiles_bytes);
            sys32_graphics.sprites = load(argv[++i], &sys32_graphics.sprites_bytes);
        } else if (!strcmp(argv[i], "--mcu") && i + 2 < argc) {          /* the V25's 64 KB and its opcode table */
            uint32_t bytes;
            sys32_board.mcu = load(argv[++i], &bytes);
            if (bytes != 0x10000) { fprintf(stderr, "the V25's program has %u bytes\n", bytes); return 2; }
            sys32_board.mcu_table = atoi(argv[++i]);
        } else if (!strcmp(argv[i], "--state-check") && i + 2 < argc) {
            state_frame = strtoull(argv[++i], NULL, 10);
            state_span = strtoull(argv[++i], NULL, 10);
        } else if (!strcmp(argv[i], "--link") && i + 1 < argc) sys32_board.link = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--module") && i + 1 < argc) sys32_board.extra.module = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--analog") && i + 4 < argc) { for (int n = 0; n < 4; ++n) sys32_board.inputs.analog[n] = (uint8_t)atoi(argv[++i]); }
        else if (!strcmp(argv[i], "--reference")) reference = 1;              /* every instruction on the core */
        else if (!strcmp(argv[i], "--memory") && i + 2 < argc) {          /* the work RAM and the shared RAM at that blanking */
            memory_frame = strtoull(argv[++i], NULL, 10);
            memory_path = argv[++i];
        } else if (!strcmp(argv[i], "--sound") && i + 1 < argc) sound = fopen(argv[++i], "wb");    /* 16-bit stereo, SYS32_AUDIO_RATE */
        else if (!strcmp(argv[i], "--pictures") && i + 1 < argc) pictures = fopen(argv[++i], "w");
        else if (!strcmp(argv[i], "--picture") && i + 2 < argc && wanted_count < 32) {
            wanted[wanted_count].frame = strtoull(argv[++i], NULL, 10);
            wanted[wanted_count++].path = argv[++i];
        } else { fprintf(stderr, "unknown option %s\n", argv[i]); return 2; }
    }
    if (census_path && !(executed_rom = calloc(0x200000, sizeof(*executed_rom)))) return 2;
    sys32_board.unmapped = unmapped;
    sys32_board.at_vblank = at_vblank;
    sys32_board_trace(before);
    if (!reference) sys32_v60_native(&sys32_v60_game, sys32_board.maincpu);
    sys32_board_start();
    static uint8_t *block;
    static uint64_t digests[4096];
    while (sys32_board.frame < frames) {
        sys32_board_frame();
        size_t count;
        const int16_t *samples = sys32_sound_take(&count);
        if (sound) fwrite(samples, 4, count, sound);
        if (!state_frame || sys32_board.frame < state_frame) continue;
        /* --state-check N M: the M frames after frame N run twice, the second time from the state saved at N after the board went elsewhere. */
        uint64_t at = sys32_board.frame - state_frame;
        uint64_t digest = sys32_state_cpu_hash() * 31 + sys32_state_ram_hash();
        for (size_t i = 0; i < count * 2; ++i) digest = digest * 31 + (uint16_t)samples[i];
        if (!at && !block) {
            block = malloc(sys32_state_bytes());
            if (!block) return 2;
            sys32_state_save(block);
            printf("state: %zu bytes at frame %" PRIu64 "\n", sys32_state_bytes(), sys32_board.frame);
            if (sys32_state_load(block, sys32_state_bytes() - 1)) { printf("STATE: a short one was taken\n"); return 4; }
            block[0] ^= 1;
            if (sys32_state_load(block, sys32_state_bytes())) { printf("STATE: a wrong one was taken\n"); return 4; }
            block[0] ^= 1;
        }
        if (at < 4096 && !second_run) digests[at] = digest;
        else if (at < 4096 && at && digests[at] != digest) { printf("STATE: frame %" PRIu64 " after the load differs\n", at); return 4; }
        if (at == state_span && !second_run) {
            second_run = 1;
            if (!sys32_state_load(block, sys32_state_bytes())) { printf("STATE: refused\n"); return 4; }
            frames_begun = sys32_board.frame;
            if (inputs_path) { fclose(inputs ? inputs : fopen(inputs_path, "r")); inputs = fopen(inputs_path, "r"); rewound = 1; next_inputs(); }
        } else if (at == state_span) {
            printf("state check: %" PRIu64 " frames equal after the load\n", state_span);
            break;
        }
    }
    if (census_path) write_census();
    if (trace) fclose(trace);
    if (hashes) fclose(hashes);
    if (pictures) fclose(pictures);
    if (sound) fclose(sound);
    if (sys32_board.mcu) printf("V25 (emulated): %" PRIu64 " instructions\n", sys32_v25_instructions);
    printf("frames %" PRIu64 " instructions %" PRIu64 " pc %08x, V60 native %" PRIu64 " interpreted %" PRIu64 ", Z80 native %" PRIu64 " interpreted %" PRIu64 "\n", sys32_board.frame, instructions,
           sys32_v60_register(SYS32_V60_PC), sys32_v60_counts.native, sys32_v60_counts.interpreted, *rr_bz0_ops.native_instructions, *rr_bz0_ops.interpreted_instructions);
    return 0;
}
