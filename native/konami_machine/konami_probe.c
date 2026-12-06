/* Headless runner of a Konami board, or of a GX400 one (built with GX400): per-frame trace, pictures and sound, for the tests and the comparison with MAME. MIT, Retro-Recomp.
 *
 *   konami_probe BOARD_DIR --frames N [--trace FILE] [--pcm FILE] [--images DIR --every N] [--input FILE]
 *
 * BOARD_DIR is the folder written by retrorecomp/konami_board.py or gx400_board.py. A line of the input file is "FRAME PORT VALUE": the raw value of the port
 * from the start of that frame on. Pictures are raw 24-bit files DIR/%06u.rgb, sound is 16-bit little-endian, left and right, one pair a YM2151 sample. */
#ifdef GX400
#include "gx400_board.h"
#define K(name) gx400_##name
#define HEIGHT GX400_HEIGHT
#define WIDTH GX400_WIDTH
#else
#include "konami_board.h"
#define K(name) konami_##name
#define HEIGHT KONAMI_HEIGHT
#define WIDTH konami_width()
#endif
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct { unsigned frame; int port; unsigned value; } input_event;

static uint8_t *load_file(const char *directory, const char *name, size_t *size, int required)
{
    char path[1024];
    snprintf(path, sizeof path, "%s/%s", directory, name);
    FILE *file = fopen(path, "rb");
    *size = 0;
    if (!file) {
        if (required) { fprintf(stderr, "cannot open %s\n", path); exit(3); }
        return NULL;
    }
    fseek(file, 0, SEEK_END);
    const long length = ftell(file);
    fseek(file, 0, SEEK_SET);
    uint8_t *data = length > 0 ? malloc((size_t)length + 1) : NULL;
    if (!data || fread(data, 1, (size_t)length, file) != (size_t)length) { fprintf(stderr, "cannot read %s\n", path); exit(3); }
    fclose(file);
    data[length] = 0;
    *size = (size_t)length;
    return data;
}

static uint64_t fnv(uint64_t hash, const void *data, size_t size)
{
    const uint8_t *bytes = data;
    for (size_t i = 0; i < size; i++) { hash ^= bytes[i]; hash *= 0x100000001b3ull; }
    return hash;
}

int main(int argc, char **argv)
{
    const char *directory = argc > 1 ? argv[1] : NULL, *trace_path = NULL, *pcm_path = NULL, *image_dir = NULL, *input_path = NULL;
    unsigned frames = 600, every = 1;
    for (int i = 2; i + 1 < argc; i += 2) {
        if (!strcmp(argv[i], "--frames")) frames = (unsigned)strtoul(argv[i + 1], NULL, 10);
        else if (!strcmp(argv[i], "--trace")) trace_path = argv[i + 1];
        else if (!strcmp(argv[i], "--pcm")) pcm_path = argv[i + 1];
        else if (!strcmp(argv[i], "--images")) image_dir = argv[i + 1];
        else if (!strcmp(argv[i], "--every")) every = (unsigned)strtoul(argv[i + 1], NULL, 10);
        else if (!strcmp(argv[i], "--input")) input_path = argv[i + 1];
        else { fprintf(stderr, "unknown argument %s\n", argv[i]); return 2; }
    }
    if (!directory || !every) { fprintf(stderr, "usage: konami_probe BOARD_DIR --frames N [options]\n"); return 2; }

    size_t size, count = 0, capacity = 0;
    input_event *events = NULL;
    if (input_path) {
        FILE *file = fopen(input_path, "r");
        char name[16];
        input_event event;
        if (!file) { fprintf(stderr, "cannot open %s\n", input_path); return 2; }
        while (fscanf(file, "%u %15s %i", &event.frame, name, (int *)&event.value) == 3) {
            event.port = K(port)(name);
            if (event.port < 0) { fprintf(stderr, "unknown port %s\n", name); return 2; }
            if (count == capacity) events = realloc(events, (capacity = capacity ? capacity * 2 : 256) * sizeof *events);
            if (!events) return 2;
            events[count++] = event;
        }
        fclose(file);
    }
    char *text = (char *)load_file(directory, "board.txt", &size, 1), error[128];
    K(config) config;
    if (!K(config_parse)(&config, text, error, sizeof error)) { fprintf(stderr, "%s\n", error); return 3; }
    K(regions) regions = {0};
    regions.maincpu = load_file(directory, "maincpu.bin", &regions.maincpu_size, 1);
    regions.audiocpu = load_file(directory, "audiocpu.bin", &regions.audiocpu_size, 1);
#ifdef GX400
    regions.vlm = load_file(directory, "vlm.bin", &regions.vlm_size, 0);
    regions.k007232 = load_file(directory, "k007232.bin", &regions.k007232_size, 0);
    regions.maindata = load_file(directory, "maindata.bin", &regions.maindata_size, 0);
    regions.k005289 = load_file(directory, "k005289.bin", &regions.k005289_size, 0);
#else
    regions.tiles = load_file(directory, "tiles.bin", &regions.tiles_size, 0);
    regions.sprites = load_file(directory, "sprites.bin", &regions.sprites_size, 1);
    regions.k007232 = load_file(directory, "k007232.bin", &regions.k007232_size, 0);
    regions.upd = load_file(directory, "upd.bin", &regions.upd_size, 0);
    regions.title = load_file(directory, "title.bin", &regions.title_size, 0);
    regions.k053260 = load_file(directory, "k053260.bin", &regions.k053260_size, 0);
    regions.k054539 = load_file(directory, "k054539.bin", &regions.k054539_size, 0);
    regions.eeprom = load_file(directory, "eeprom.bin", &regions.eeprom_size, 0);
    regions.roz = load_file(directory, "roz.bin", &regions.roz_size, 0);
    regions.text = load_file(directory, "text.bin", &regions.text_size, 0);
#endif
    if (!K(init)(&config, &regions)) { fprintf(stderr, "cannot start the board %s\n", config.board); return 4; }

    FILE *trace = trace_path ? fopen(trace_path, "w") : NULL, *pcm = pcm_path ? fopen(pcm_path, "wb") : NULL;
    if ((trace_path && !trace) || (pcm_path && !pcm)) { fprintf(stderr, "cannot write the outputs\n"); return 5; }
    const uint64_t seed = 0xcbf29ce484222325ull;
    uint64_t video_all = seed, audio_all = seed;
    const int pixels = WIDTH * HEIGHT;
    size_t next = 0, total = 0;
    for (unsigned frame = 1; frame <= frames; frame++) {
        for (; next < count && events[next].frame <= frame; next++) K(set_port)(events[next].port, (uint16_t)events[next].value);
        K(run_frame)();
        size_t samples;
        const int16_t *audio = K(audio)(&samples);
        const uint32_t *rgb = K(framebuffer)();
        const uint64_t video = fnv(seed, rgb, sizeof *rgb * (size_t)pixels), sound = fnv(seed, audio, 2 * samples * sizeof *audio);
        video_all = fnv(video_all, &video, sizeof video);
        audio_all = fnv(audio_all, &sound, sizeof sound);
        total += samples;
        if (pcm) fwrite(audio, 2 * sizeof *audio, samples, pcm);
        if (trace) fprintf(trace, "%u %016llx %016llx %zu %016llx %06x\n", frame, (unsigned long long)video, (unsigned long long)sound, samples,
                           (unsigned long long)K(ram_hash)(), K(main_pc)());
        if (image_dir && frame % every == 0) {
            char path[1024];
            snprintf(path, sizeof path, "%s/%06u.rgb", image_dir, frame);
            FILE *file = fopen(path, "wb");
            if (!file) { fprintf(stderr, "cannot write %s\n", path); return 5; }
            for (int i = 0; i < pixels; i++) {
                const uint8_t out[3] = {(uint8_t)(rgb[i] >> 16), (uint8_t)(rgb[i] >> 8), (uint8_t)rgb[i]};
                fwrite(out, 1, 3, file);
            }
            fclose(file);
        }
    }
    if (trace) fclose(trace);
    if (pcm) fclose(pcm);
    printf("{\"set\":\"%s\",\"board\":\"%s\",\"width\":%d,\"frames\":%u,\"video\":\"%016llx\",\"audio\":\"%016llx\",\"samples\":%zu,\"ram\":\"%016llx\",\"pc\":%u}\n",
           config.set, config.board, WIDTH, frames, (unsigned long long)video_all, (unsigned long long)audio_all, total,
           (unsigned long long)K(ram_hash)(), K(main_pc)());
    K(shutdown)();
    return 0;
}
