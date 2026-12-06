/* The reference and check program of a System 16 or 18 set, without a window. MIT, Retro-Recomp.
 *
 *   probe <folder> <rom board> <1: alternate tiles, 2: four players, 4: guns, 8: balls> <dsw1> <dsw2> <frames> [options]
 *     -r            both processors interpreted
 *     -i <file>     inputs: lines « frame service p1 p2 [gunx1 guny1 gunx2 guny2 gunx3 guny3] » (decimal and hexadecimal), held until the next line;
 *                   with balls « frame service p1 p2 x1 y1 x2 y2 » and then, on a 16A, « bat1 bat2 » (p1 and p2 are the buttons), on a 16B, « bunt1 power1 swing1 bunt2 power2 swing2 »
 *                   (p1 is the port UNUSED, where the buttons are, and p2 is not used)
 *     -o <n>        the cabinet switched off and on before frame n, its work RAM kept
 *     -t <file>     one line a frame: CRC of the picture, of the work RAM, of the video RAMs, the 68000's PC
 *     -p <n>=<file> the picture of frame n as a binary PPM (several allowed)
 *     -f <file>     every picture, 32 bits a pixel, one frame late and with the palette of that later frame: what MAME's Lua screen:pixels() gives
 *     -m <file>     the work RAM at every frame end
 *     -w <file>     the sound, 16 bits mono, 62,500 Hz
 *     -j <file>     counters and the places seen, for the next conversion pass
 *     -s            a state is saved and loaded at every frame
 * <folder> holds maincpu.bin, soundcpu.bin, tiles.bin and sprites.bin, and for encrypted processors opcodes.bin, states.bin and soundopcodes.bin, for an i8751
 * i8751_program.bin, for a uPD7751 speech_program.bin and speech_data.bin. */
#include "sys16_machine.h"
#include "sys16_probe_guns.h"
#include "sys16_bat.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static uint8_t *load(const char *folder, const char *name, size_t *bytes)
{
    char path[1024];
    snprintf(path, sizeof path, "%s/%s.bin", folder, name);
    FILE *file = fopen(path, "rb");
    if (!file) { fprintf(stderr, "cannot open %s\n", path); exit(2); }
    fseek(file, 0, SEEK_END); *bytes = (size_t)ftell(file); fseek(file, 0, SEEK_SET);
    uint8_t *data = malloc(*bytes);
    if (!data || fread(data, 1, *bytes, file) != *bytes) exit(2);
    fclose(file);
    return data;
}
static const uint8_t *maybe(const char *folder, const char *name, size_t *bytes)
{
    char path[1024];
    snprintf(path, sizeof path, "%s/%s.bin", folder, name);
    FILE *file = fopen(path, "rb");
    *bytes = 0;
    if (!file) return NULL;
    fclose(file);
    return load(folder, name, bytes);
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
    fprintf(file, "P6\n%d %d\n255\n", SYS16_WIDTH, SYS16_HEIGHT);
    for (int n = 0; n < SYS16_WIDTH * SYS16_HEIGHT; ++n) { fputc(pixels[n] >> 16 & 255, file); fputc(pixels[n] >> 8 & 255, file); fputc(pixels[n] & 255, file); }
    fclose(file);
}

/* A line of the script as the board's inputs. */
static void give(sys16_inputs *inputs, const sys16_config *config, const unsigned next[13])
{
    inputs->service = (uint8_t)next[0]; inputs->p1 = (uint8_t)next[1]; inputs->p2 = (uint8_t)next[2];
    if (!config->balls) {
        for (int n = 0; n < 3; ++n) sys18_gun(n, (int)next[3 + 2 * n], (int)next[4 + 2 * n], inputs->gun[n]);
        return;
    }
    for (int n = 0; n < 4; ++n) inputs->ball[n >> 1][n & 1] = (uint8_t)next[3 + n];
    if (SYS16_MODEL == SYS16_A) { inputs->bat[0] = (uint8_t)next[7]; inputs->bat[1] = (uint8_t)next[8]; return; }
    inputs->p5 = (uint8_t)next[1];
    inputs->p1 = sys16_bat_port(next[7], next[8], next[9]);
    inputs->p2 = sys16_bat_port(next[10], next[11], next[12]);
}

int main(int argc, char **argv)
{
    if (argc < 7) return 2;
    sys16_config config = {0};
    config.rom_board = atoi(argv[2]); config.alternate_tiles = atoi(argv[3]) & 1; config.four_players = atoi(argv[3]) >> 1 & 1; config.guns = atoi(argv[3]) >> 2 & 1; config.balls = atoi(argv[3]) >> 3; config.work_bytes = 0x4000;
    config.program = load(argv[1], "maincpu", &config.program_bytes); config.sound = load(argv[1], "soundcpu", &config.sound_bytes);
    config.tiles = load(argv[1], "tiles", &config.tile_bytes); config.sprites = load(argv[1], "sprites", &config.sprite_bytes);
    size_t bytes;
    config.opcodes = maybe(argv[1], "opcodes", &bytes); config.images = (unsigned)(bytes / config.program_bytes);
    config.states = maybe(argv[1], "states", &bytes); config.sound_opcodes = maybe(argv[1], "soundopcodes", &bytes);
    config.mcu = maybe(argv[1], "i8751_program", &bytes); config.speech = maybe(argv[1], "speech_program", &bytes);
    config.speech_data = maybe(argv[1], "speech_data", &config.speech_data_bytes);
    sys16_inputs inputs = {0xff, 0xff, 0xff, (uint8_t)strtol(argv[4], NULL, 16), (uint8_t)strtol(argv[5], NULL, 16), 0xff, 0xff, 0xff, 0xff, {{0}}};
    for (int n = 0; n < 3; ++n) sys18_gun(n, 0x80, 0x80, inputs.gun[n]);
    const long frames = atol(argv[6]);
    FILE *script = NULL, *trace = NULL, *wave = NULL, *film = NULL, *memory = NULL;
    const char *report = NULL;
    struct { long frame; const char *path; } pictures[64];
    int picture_count = 0, states = 0, reference = 0;
    long off_at = 0;
    for (int n = 7; n < argc; ++n) {
        if (!strcmp(argv[n], "-r")) reference = 1;
        else if (!strcmp(argv[n], "-s")) states = 1;
        else if (n + 1 == argc) return 2;
        else if (!strcmp(argv[n], "-i")) script = fopen(argv[++n], "r");
        else if (!strcmp(argv[n], "-t")) trace = fopen(argv[++n], "wb");
        else if (!strcmp(argv[n], "-w")) wave = fopen(argv[++n], "wb");
        else if (!strcmp(argv[n], "-f")) film = fopen(argv[++n], "wb");
        else if (!strcmp(argv[n], "-m")) memory = fopen(argv[++n], "wb");
        else if (!strcmp(argv[n], "-j")) report = argv[++n];
        else if (!strcmp(argv[n], "-o")) off_at = atol(argv[++n]);
        else if (!strcmp(argv[n], "-p") && picture_count < 64) {
            char *equal = strchr(argv[++n], '=');
            if (!equal) return 2;
            pictures[picture_count].frame = atol(argv[n]); pictures[picture_count++].path = equal + 1;
        } else return 2;
    }
    if (!sys16_init(&config)) { fprintf(stderr, "the board refuses this set\n"); return 3; }
    sys16_force_reference(reference);
    long next_frame = -1;
    unsigned next[13] = {0xff, 0xff, 0xff, 0x80, 0x80, 0x80, 0x80, 0x80, 0x80};        /* service, p1, p2, and the three guns' X and Y, or the balls and bats, when the line has them */
    if (config.balls) { for (int n = 3; n < 13; ++n) next[n] = 0; if (SYS16_MODEL == SYS16_A) next[7] = next[8] = 0x80; give(&inputs, &config, next); }
    uint8_t *block = malloc(sys16_state_bytes());
    for (long frame = 0; frame < frames; ++frame) {
        while (script && next_frame <= frame) {
            char line[128];
            if (next_frame >= 0) {
                give(&inputs, &config, next);
            }
            if (!fgets(line, sizeof line, script) || sscanf(line, "%ld %x %x %x %x %x %x %x %x %x %x %x %x %x", &next_frame, &next[0], &next[1], &next[2], &next[3], &next[4], &next[5],
                                                            &next[6], &next[7], &next[8], &next[9], &next[10], &next[11], &next[12]) < 4) { fclose(script); script = NULL; }
        }
        if (states && frame) { sys16_state_save(block); if (!sys16_state_load(block, sys16_state_bytes())) { fprintf(stderr, "state refused at frame %ld\n", frame); return 4; } }
        if (off_at && frame == off_at) {           /* the cabinet switched off and on, its work RAM kept as MAME keeps it */
            static uint8_t kept[0x4000];
            uint32_t bytes;
            memcpy(kept, sys16_work_ram(&bytes), sizeof kept);
            sys16_power_on();
            sys16_set_work_ram(kept);
        }
        sys16_run_frame(&inputs);
        unsigned count;
        const int16_t *sound = sys16_samples(&count);
        if (wave) fwrite(sound, 2, count, wave);
        if (film) {
            static uint16_t before[SYS16_WIDTH * SYS16_HEIGHT];
            static uint32_t late[SYS16_WIDTH * SYS16_HEIGHT];
            sys16_color(before, late);
            fwrite(late, 4, SYS16_WIDTH * SYS16_HEIGHT, film);
            memcpy(before, sys16_numbers(), sizeof before);
        }
        if (memory) { uint32_t bytes; const uint8_t *work = sys16_work_ram(&bytes); fwrite(work, 1, bytes, memory); }
        if (trace) {
            uint32_t bytes;
            const uint8_t *work = sys16_work_ram(&bytes);
            sys16_counters now;
            sys16_get_counters(&now);
            fprintf(trace, "%ld %08x %08x %08x %06x %08x\n", frame, (unsigned)crc(0, sys16_frame(), 4 * SYS16_WIDTH * SYS16_HEIGHT), (unsigned)crc(0, work, bytes),
                    (unsigned)sys16_video_crc(crc), (unsigned)now.pc, (unsigned)crc(0, sound, 2 * count));
        }
        for (int n = 0; n < picture_count; ++n) if (pictures[n].frame == frame) ppm(pictures[n].path, sys16_frame());
    }
    sys16_counters end;
    sys16_get_counters(&end);
    printf("{\"frames\":%llu,\"native_68k\":%llu,\"interpreted_68k\":%llu,\"native_z80\":%llu,\"interpreted_z80\":%llu,\"open_bus_reads\":%llu,\"mapper_writes\":%llu,\"unknown_states\":%llu,\"mcu_instructions\":%llu,\"pc\":%u}\n",
           (unsigned long long)end.frames, (unsigned long long)end.native_68k, (unsigned long long)end.interpreted_68k, (unsigned long long)end.native_z80,
           (unsigned long long)end.interpreted_z80, (unsigned long long)end.open_bus_reads, (unsigned long long)end.mapper_writes, (unsigned long long)end.unknown_states, (unsigned long long)end.mcu_instructions,
           (unsigned)end.pc);
    if (report) { FILE *file = fopen(report, "wb"); if (!file) return 2; sys16_write_observed(file); fclose(file); }
    if (trace) fclose(trace);
    if (wave) fclose(wave);
    if (film) fclose(film);
    if (memory) fclose(memory);
    return 0;
}
