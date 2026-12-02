/* The reference and check program of an X Board set, without a window. MIT, Retro-Recomp.
 *
 *   probe <folder> <road behind> <level 6 is 4> <motor port> <adc reverse> <ports> <frames> [options]
 *     <ports>       14 hexadecimal bytes together: port A and B of chip 0, port A and B of chip 1, the two switches, the eight analogue channels
 *     -r            every processor interpreted
 *     -i <file>     inputs: lines « frame <ports> », held until the next line
 *     -t <file>     one line a frame: CRC of the picture, of the four RAMs, of the sound, the two PC
 *     -p <n>=<file> the picture of frame n as a binary PPM (several allowed)
 *     -f <file>     every picture, 32 bits a pixel, one frame late and with the palette of that later frame: what MAME's Lua screen:pixels() gives
 *     -m <file>     the four RAMs (64 KiB) at every frame end
 *     -w <file>     the sound, 16 bits stereo, 62,500 Hz
 *     -j <file>     the places seen, for the next conversion pass
 *     -s            a state is saved and loaded at every frame
 * <folder> holds maincpu.bin, subcpu.bin, soundcpu.bin, gfx1.bin, sprites.bin, segaic16road.bin and pcm.bin. */
#include "xboard_machine.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static uint8_t *load(const char *folder, const char *name, size_t *bytes)
{
    char path[1024];
    size_t ignored;
    if (!bytes) bytes = &ignored;
    snprintf(path, sizeof path, "%s/%s.bin", folder, name);
    FILE *file = fopen(path, "rb");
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
    fprintf(file, "P6\n%d %d\n255\n", XBOARD_WIDTH, XBOARD_HEIGHT);
    for (int n = 0; n < XBOARD_WIDTH * XBOARD_HEIGHT; ++n) { fputc(pixels[n] >> 16 & 255, file); fputc(pixels[n] >> 8 & 255, file); fputc(pixels[n] & 255, file); }
    fclose(file);
}
static int ports(const char *text, xboard_inputs *out)
{
    uint8_t bytes[14];
    if (strlen(text) != 28) return 0;
    for (int n = 0; n < 14; ++n) { unsigned value; if (sscanf(text + 2 * n, "%2x", &value) != 1) return 0; bytes[n] = (uint8_t)value; }
    memcpy(out, bytes, sizeof bytes);                        /* the structure is 14 bytes in this order */
    return 1;
}

int main(int argc, char **argv)
{
    xboard_config config = {0};
    xboard_inputs inputs, next;
    if (argc < 8 || sizeof inputs != 14 || !ports(argv[6], &inputs)) return 2;
    config.road_behind = atoi(argv[2]); config.level_6_is_4 = atoi(argv[3]); config.motor_port = atoi(argv[4]); config.adc_reverse = (uint8_t)atoi(argv[5]);
    config.program = load(argv[1], "maincpu", NULL); config.sub_program = load(argv[1], "subcpu", NULL); config.sound = load(argv[1], "soundcpu", NULL);
    config.tiles = load(argv[1], "gfx1", &config.tile_bytes); config.sprites = load(argv[1], "sprites", &config.sprite_bytes);
    config.road = load(argv[1], "segaic16road", &config.road_bytes); config.pcm = load(argv[1], "pcm", &config.pcm_bytes);
    const long frames = atol(argv[7]);
    FILE *script = NULL, *trace = NULL, *wave = NULL, *film = NULL, *memory = NULL;
    const char *report = NULL;
    struct { long frame; const char *path; } pictures[64];
    int picture_count = 0, states = 0, reference = 0;
    for (int n = 8; n < argc; ++n) {
        if (!strcmp(argv[n], "-r")) reference = 1;
        else if (!strcmp(argv[n], "-s")) states = 1;
        else if (n + 1 == argc) return 2;
        else if (!strcmp(argv[n], "-i")) script = fopen(argv[++n], "r");
        else if (!strcmp(argv[n], "-t")) trace = fopen(argv[++n], "wb");
        else if (!strcmp(argv[n], "-w")) wave = fopen(argv[++n], "wb");
        else if (!strcmp(argv[n], "-f")) film = fopen(argv[++n], "wb");
        else if (!strcmp(argv[n], "-m")) memory = fopen(argv[++n], "wb");
        else if (!strcmp(argv[n], "-j")) report = argv[++n];
        else if (!strcmp(argv[n], "-p") && picture_count < 64) {
            char *equal = strchr(argv[++n], '=');
            if (!equal) return 2;
            pictures[picture_count].frame = atol(argv[n]); pictures[picture_count++].path = equal + 1;
        } else return 2;
    }
    if (!xboard_init(&config)) { fprintf(stderr, "the board refuses this set\n"); return 3; }
    xboard_force_reference(reference);
    long next_frame = -1;
    uint8_t *block = malloc(xboard_state_bytes());
    for (long frame = 0; frame < frames; ++frame) {
        while (script && next_frame <= frame) {
            char text[64];
            if (next_frame >= 0) inputs = next;
            if (fscanf(script, "%ld %63s", &next_frame, text) != 2) { fclose(script); script = NULL; }
            else if (!ports(text, &next)) return 2;
        }
        if (states && frame) { xboard_state_save(block); if (!xboard_state_load(block, xboard_state_bytes())) { fprintf(stderr, "state refused at frame %ld\n", frame); return 4; } }
        xboard_run_frame(&inputs);
        unsigned count;
        const int16_t *sound = xboard_samples(&count);
        if (wave) fwrite(sound, 4, count, wave);
        if (film) {
            static uint16_t before[XBOARD_WIDTH * XBOARD_HEIGHT];
            static uint32_t late[XBOARD_WIDTH * XBOARD_HEIGHT];
            xboard_color(before, late);
            fwrite(late, 4, XBOARD_WIDTH * XBOARD_HEIGHT, film);
            memcpy(before, xboard_numbers(), sizeof before);
        }
        if (memory || trace) {
            uint32_t bytes, sum = 0;
            for (unsigned n = 0; n < 4; ++n) {
                const uint8_t *ram = xboard_ram(n, &bytes);
                if (memory) fwrite(ram, 1, bytes, memory);
                sum = crc(sum, ram, bytes);
            }
            xboard_counters now;
            xboard_get_counters(&now);
            if (trace) fprintf(trace, "%ld %08x %08x %08x %06x %06x\n", frame, (unsigned)crc(0, xboard_frame(), 4 * XBOARD_WIDTH * XBOARD_HEIGHT), (unsigned)sum,
                               (unsigned)crc(0, sound, 4 * count), (unsigned)now.pc_main, (unsigned)now.pc_sub);
        }
        for (int n = 0; n < picture_count; ++n) if (pictures[n].frame == frame) ppm(pictures[n].path, xboard_frame());
    }
    xboard_counters end;
    xboard_get_counters(&end);
    printf("{\"frames\":%llu,\"native_main\":%llu,\"interpreted_main\":%llu,\"native_sub\":%llu,\"interpreted_sub\":%llu,\"native_z80\":%llu,\"interpreted_z80\":%llu,"
           "\"unmapped_reads\":%llu,\"pc_main\":%u,\"pc_sub\":%u}\n",
           (unsigned long long)end.frames, (unsigned long long)end.native_main, (unsigned long long)end.interpreted_main, (unsigned long long)end.native_sub,
           (unsigned long long)end.interpreted_sub, (unsigned long long)end.native_z80, (unsigned long long)end.interpreted_z80, (unsigned long long)end.unmapped_reads,
           (unsigned)end.pc_main, (unsigned)end.pc_sub);
    if (report) { FILE *file = fopen(report, "wb"); if (!file) return 2; xboard_write_observed(file); fclose(file); }
    if (trace) fclose(trace);
    if (wave) fclose(wave);
    if (film) fclose(film);
    if (memory) fclose(memory);
    return 0;
}
