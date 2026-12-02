/* The reference and check program of an X Board set, of a Y Board set (built with YBOARD) or of a System 24 set (with SYS24), without a window. MIT, Retro-Recomp.
 *
 *   probe <folder> <settings> <ports> <frames> [options]
 *     <settings>    four hexadecimal bytes: road behind, level 6 is 4, motor port, adc reverse (the Y Board has none: 00000000)
 *     <ports>       the hexadecimal bytes of the board's inputs together, in the order of its structure (14 on the X Board, 12 on the Y Board, 27 on the System 24)
 *     -r            every processor interpreted
 *     -i <file>     inputs: lines « frame <ports> », held until the next line
 *     -t <file>     one line a frame: CRC of the picture, of the four RAMs, of the sound, the PC of the first two 68000
 *     -p <n>=<file> the picture of frame n as a binary PPM (several allowed)
 *     -f <file>     every picture, 32 bits a pixel, one frame late and with the palette of that later frame: what MAME's Lua screen:pixels() gives
 *     -m <file>     the four RAMs at every frame end
 *     -w <file>     the sound, 16 bits stereo, at the YM2151's rate
 *     -j <file>     the places seen, for the next conversion pass
 *     -x <file>     (System 24) the second 68000's RAM when it is let go for the first time, and the end
 *     -s            a state is saved and loaded at every frame
 * <folder> holds the regions of the set, <name>.bin. */
#ifdef YBOARD
#include "yboard_machine.h"
#define B(name) yboard_##name
#define PORT_BYTES 12
#define PC(n) (unsigned)now.pc[n]
#elif defined SYS24
#include "sys24_machine.h"
#define B(name) sys24_##name
#define PORT_BYTES 27
#define PC(n) (unsigned)((n) ? now.pc_sub : now.pc_main)
#define RAMS 2
#else
#include "xboard_machine.h"
#define B(name) xboard_##name
#define PORT_BYTES 14
#define PC(n) (unsigned)((n) ? now.pc_sub : now.pc_main)
#endif
#ifdef SYS24
#define WIDTH SYS24_WIDTH
#define HEIGHT SYS24_HEIGHT
#else
#define WIDTH 320
#define HEIGHT 224
#define RAMS 4
#endif
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int optional;
static uint8_t *load(const char *folder, const char *name, size_t *bytes)
{
    char path[1024];
    size_t ignored;
    if (!bytes) bytes = &ignored;
    snprintf(path, sizeof path, "%s/%s.bin", folder, name);
    FILE *file = fopen(path, "rb");
    if (!file && optional) return NULL;
    if (!file) { fprintf(stderr, "cannot open %s\n", path); exit(2); }
    fseek(file, 0, SEEK_END); *bytes = (size_t)ftell(file); fseek(file, 0, SEEK_SET);
    uint8_t *data = malloc(*bytes);
    if (!data || fread(data, 1, *bytes, file) != *bytes) exit(2);
    fclose(file);
    return data;
}
static uint32_t crc(uint32_t value, const void *data, size_t bytes)
{
    static uint32_t table[256];
    if (!table[1]) for (uint32_t n = 0; n < 256; ++n) { uint32_t c = n; for (int k = 0; k < 8; ++k) c = c & 1 ? 0xedb88320u ^ c >> 1 : c >> 1; table[n] = c; }
    const uint8_t *p = data;
    value = ~value;
    while (bytes--) value = table[(value ^ *p++) & 255] ^ value >> 8;
    return ~value;
}
static void ppm(const char *path, const uint32_t *pixels)
{
    FILE *file = fopen(path, "wb");
    if (!file) return;
    fprintf(file, "P6\n%d %d\n255\n", WIDTH, HEIGHT);
    for (int n = 0; n < WIDTH * HEIGHT; ++n) { fputc(pixels[n] >> 16 & 255, file); fputc(pixels[n] >> 8 & 255, file); fputc(pixels[n] & 255, file); }
    fclose(file);
}
static int ports(const char *text, B(inputs) *out)
{
    uint8_t bytes[PORT_BYTES];
    if (strlen(text) != 2 * PORT_BYTES) return 0;
    for (int n = 0; n < PORT_BYTES; ++n) { unsigned value; if (sscanf(text + 2 * n, "%2x", &value) != 1) return 0; bytes[n] = (uint8_t)value; }
    memcpy(out, bytes, sizeof bytes);                        /* the structure is these bytes in this order */
    return 1;
}

int main(int argc, char **argv)
{
    B(config) config = {0};
    B(inputs) inputs, next;
    unsigned settings[4];
    if (argc < 5 || sizeof inputs != PORT_BYTES || sscanf(argv[2], "%2x%2x%2x%2x", settings, settings + 1, settings + 2, settings + 3) != 4 || !ports(argv[3], &inputs)) return 2;
    config.program = load(argv[1], "maincpu", NULL);
#ifdef SYS24
    const uint8_t *told = load(argv[1], "settings", NULL);
    optional = 1;
    config.romboard = load(argv[1], "romboard", &config.romboard_bytes); config.floppy = load(argv[1], "floppy", &config.floppy_bytes);
    optional = 0;
    config.track_bytes = told[0] | told[1] << 8; config.cabinet = told[2]; config.latch = told[3];
    memcpy(config.latch_table, told + 4, 8);
    size_t opcode_bytes = 0;
    optional = 1;
    config.loaded = load(argv[1], "loaded", NULL); config.opcodes = load(argv[1], "opcodes", &opcode_bytes); config.states = load(argv[1], "states", NULL);
    optional = 0;
    config.encrypted = told[12]; config.images = (unsigned)(opcode_bytes / 0x40000);
#else
    config.sound = load(argv[1], "soundcpu", NULL); config.pcm = load(argv[1], "pcm", &config.pcm_bytes);
#endif
#ifdef YBOARD
    config.program_x = load(argv[1], "subx", NULL); config.program_y = load(argv[1], "suby", NULL);
    config.sprites = load(argv[1], "bsprites", &config.sprite_bytes); config.ysprites = load(argv[1], "ysprites", &config.ysprite_bytes);
#elif !defined SYS24
    config.road_behind = (int)settings[0]; config.level_6_is_4 = (int)settings[1]; config.motor_port = (int)settings[2]; config.adc_reverse = (uint8_t)settings[3];
    config.sub_program = load(argv[1], "subcpu", NULL); config.tiles = load(argv[1], "gfx1", &config.tile_bytes);
    config.sprites = load(argv[1], "sprites", &config.sprite_bytes); config.road = load(argv[1], "segaic16road", &config.road_bytes);
    size_t opcode_bytes = 0;
    optional = 1;                                            /* some sets' only */
    config.opcodes = load(argv[1], "opcodes", &opcode_bytes); config.states = load(argv[1], "states", NULL);
    config.images = config.opcodes ? (unsigned)(opcode_bytes / 0x80000) : 0;
    config.sound2 = load(argv[1], "soundcpu2", NULL); config.pcm2 = load(argv[1], "pcm2", &config.pcm2_bytes);
    optional = 0;
#endif
    const long frames = atol(argv[4]);
    FILE *script = NULL, *trace = NULL, *wave = NULL, *film = NULL, *memory = NULL;
    const char *report = NULL, *release = NULL;
    struct { long frame; const char *path; } pictures[64];
    int picture_count = 0, states = 0, reference = 0;
    for (int n = 5; n < argc; ++n) {
        if (!strcmp(argv[n], "-r")) reference = 1;
        else if (!strcmp(argv[n], "-s")) states = 1;
        else if (n + 1 == argc) return 2;
        else if (!strcmp(argv[n], "-i")) script = fopen(argv[++n], "r");
        else if (!strcmp(argv[n], "-t")) trace = fopen(argv[++n], "wb");
        else if (!strcmp(argv[n], "-w")) wave = fopen(argv[++n], "wb");
        else if (!strcmp(argv[n], "-f")) film = fopen(argv[++n], "wb");
        else if (!strcmp(argv[n], "-m")) memory = fopen(argv[++n], "wb");
        else if (!strcmp(argv[n], "-j")) report = argv[++n];
        else if (!strcmp(argv[n], "-x")) release = argv[++n];
        else if (!strcmp(argv[n], "-p") && picture_count < 64) {
            char *equal = strchr(argv[++n], '=');
            if (!equal) return 2;
            pictures[picture_count].frame = atol(argv[n]); pictures[picture_count++].path = equal + 1;
        } else return 2;
    }
    if (!B(init)(&config)) { fprintf(stderr, "the board refuses this set\n"); return 3; }
    B(force_reference)(reference);
    long next_frame = -1;
    uint8_t *block = malloc(B(state_bytes)());
    for (long frame = 0; frame < frames; ++frame) {
        while (script && next_frame <= frame) {
            char text[128];
            if (next_frame >= 0) inputs = next;
            if (fscanf(script, "%ld %127s", &next_frame, text) != 2) { fclose(script); script = NULL; }
            else if (!ports(text, &next)) return 2;
        }
        if (states && frame) { B(state_save)(block); if (!B(state_load)(block, B(state_bytes)())) { fprintf(stderr, "state refused at frame %ld\n", frame); return 4; } }
        B(run_frame)(&inputs);
#ifdef SYS24
        if (release) {
            uint32_t size;
            B(counters) seen;
            B(get_counters)(&seen);
            if (seen.releases) { FILE *file = fopen(release, "wb"); const uint8_t *ram = B(ram)(1, &size); if (!file || fwrite(ram, 1, size, file) != size) return 2; fclose(file); return 0; }
        }
#endif
        unsigned count;
        const int16_t *sound = B(samples)(&count);
        if (wave) fwrite(sound, 4, count, wave);
        if (film) {
            static uint16_t before[WIDTH * HEIGHT];
            static uint32_t late[WIDTH * HEIGHT];
            B(color)(before, late);
            fwrite(late, 4, WIDTH * HEIGHT, film);
            memcpy(before, B(numbers)(), sizeof before);
        }
        if (memory || trace) {
            uint32_t bytes, sum = 0;
            for (unsigned n = 0; n < RAMS; ++n) {
                const uint8_t *ram = B(ram)(n, &bytes);
                if (memory) fwrite(ram, 1, bytes, memory);
                sum = crc(sum, ram, bytes);
            }
            B(counters) now;
            B(get_counters)(&now);
            if (trace) fprintf(trace, "%ld %08x %08x %08x %06x %06x\n", frame, (unsigned)crc(0, B(frame)(), 4 * WIDTH * HEIGHT), (unsigned)sum,
                               (unsigned)crc(0, sound, 4 * count), PC(0), PC(1));
        }
        for (int n = 0; n < picture_count; ++n) if (pictures[n].frame == frame) ppm(pictures[n].path, B(frame)());
    }
    B(counters) end;
    B(get_counters)(&end);
    printf("{\"frames\":%llu", (unsigned long long)end.frames);
#ifdef YBOARD
    static const char *const names[3] = {"main", "sub", "sub2"};
    for (int n = 0; n < 3; ++n)
        printf(",\"native_%s\":%llu,\"interpreted_%s\":%llu", names[n], (unsigned long long)end.native[n], names[n], (unsigned long long)end.interpreted[n]);
#else
    printf(",\"native_main\":%llu,\"interpreted_main\":%llu,\"native_sub\":%llu,\"interpreted_sub\":%llu", (unsigned long long)end.native_main,
           (unsigned long long)end.interpreted_main, (unsigned long long)end.native_sub, (unsigned long long)end.interpreted_sub);
#endif
#if !defined YBOARD && !defined SYS24
    printf(",\"unknown_states\":%llu,\"native_z80_2\":%llu,\"interpreted_z80_2\":%llu", (unsigned long long)end.unknown_states, (unsigned long long)end.native_z80_2,
           (unsigned long long)end.interpreted_z80_2);
#endif
#ifdef SYS24
    printf(",\"releases\":%llu,\"unknown_words\":%llu,\"unknown_states\":%llu,\"disk_bytes_dropped\":%llu,\"unmapped_reads\":%llu}\n", (unsigned long long)end.releases,
           (unsigned long long)end.unknown_words, (unsigned long long)end.unknown_states, (unsigned long long)end.disk_bytes_dropped, (unsigned long long)end.unmapped_reads);
#else
    printf(",\"native_z80\":%llu,\"interpreted_z80\":%llu,\"unmapped_reads\":%llu}\n", (unsigned long long)end.native_z80, (unsigned long long)end.interpreted_z80,
           (unsigned long long)end.unmapped_reads);
#endif
    if (report) { FILE *file = fopen(report, "wb"); if (!file) return 2; B(write_observed)(file); fclose(file); }
    if (trace) fclose(trace);
    if (wave) fclose(wave);
    if (film) fclose(film);
    if (memory) fclose(memory);
    return 0;
}
