/* Used by a conversion only (retrorecomp/sys24_board.py), never part of a game: the program of an encrypted second 68000, as the main one loads it from the player's disk.
 * The second processor is not let go and nothing is decrypted here. MIT, Retro-Recomp.
 *
 *   loader <program> <disk> <track bytes> <cabinet> <out>      <out>: the 256 KiB of the second processor's RAM when the main one releases it; exit 3 if it never does */
#include "sys24_machine.h"
#include <stdlib.h>
#include <string.h>

static uint8_t *load(const char *path, size_t *bytes)
{
    FILE *file = fopen(path, "rb");
    if (!file) exit(2);
    fseek(file, 0, SEEK_END); *bytes = (size_t)ftell(file); fseek(file, 0, SEEK_SET);
    uint8_t *data = malloc(*bytes);
    if (!data || fread(data, 1, *bytes, file) != *bytes) exit(2);
    fclose(file);
    return data;
}

int main(int argc, char **argv)
{
    if (argc != 6) return 2;
    size_t program;
    sys24_config config = {.encrypted = 1, .track_bytes = (unsigned)atoi(argv[3]), .cabinet = (unsigned)atoi(argv[4])};
    sys24_inputs inputs;
    sys24_counters seen;
    config.program = load(argv[1], &program); config.floppy = load(argv[2], &config.floppy_bytes);
    if (program != 0x40000 || !sys24_init(&config)) return 2;
    memset(&inputs, 0xff, sizeof inputs); memset(inputs.dial, 0, sizeof inputs.dial); memset(inputs.pedal, 0, sizeof inputs.pedal); inputs.swing = 0;
    sys24_observe(0);
    for (int frame = 0; frame < 3600; ++frame) {
        sys24_run_frame(&inputs);
        sys24_get_counters(&seen);
        if (!seen.releases) continue;
        uint32_t bytes;
        const uint8_t *ram = sys24_ram(1, &bytes);
        FILE *file = fopen(argv[5], "wb");
        if (!file || fwrite(ram, 1, bytes, file) != bytes || fclose(file)) return 2;
        return 0;
    }
    return 3;
}
