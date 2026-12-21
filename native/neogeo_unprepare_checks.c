/* The checks of neogeo_unprepare.c (tools/neogeo_unprepare_selftest.py): made-up files prepared by the real loader, then found again. No ROM, never in a game.
 *
 *     neogeo_unprepare_checks make SET        the cartridge image of made-up files, "cartridge.neo" in the working directory
 *     neogeo_unprepare_checks compare SET     the files the helper wrote there against them: « whole, partly known, wrong » on its output */
#define main unprepare_main
#include "neogeo_unprepare.c"
#undef main

int main(int argc, char **argv)
{
    const int index = argc == 3 ? lithogen_find_game(argv[2]) : -1;
    if (index < 0 || !list_files(&nc_games[index])) return fail("an unknown set");
    const nc_game *game = &nc_games[index];
    contents = OTHER;
    if (!strcmp(argv[1], "make")) {
        nc_regions regions;
        real_files = 1;
        if (!build(game, &regions, 0)) return fail("the loader does not read this set");
        if (regions.data[NC_REG_MX]) for (int i = 0; i < 0x10000; i++) sound_key = (uint16_t)(sound_key + regions.data[NC_REG_MX][i]);
        nc_regions_free(&regions);
        if (!prepare(game)) return fail("the loader does not prepare this set");
        FILE *out = fopen("cartridge.neo", "wb");
        return !out || fwrite(image, 1, image_bytes, out) != image_bytes || fclose(out) ? fail("the image cannot be written") : 0;
    }
    int whole = 0, partly = 0, wrong = 0;
    for (int n = 0; n < file_count; n++) {
        char name[32];
        snprintf(name, sizeof name, "%d.bin", n);
        FILE *in = fopen(name, "rb");
        if (!in || fread(files[n].data, 1, files[n].bytes, in) != files[n].bytes) return fail("a file is missing");
        fclose(in);
        snprintf(name, sizeof name, "%d.known", n);
        in = fopen(name, "rb");
        if (!in) memset(files[n].known, 0xff, files[n].bytes);
        else if (fread(files[n].known, 1, files[n].bytes, in) != files[n].bytes) return fail("a mask is cut");
        if (in) fclose(in);
        int bad = 0;
        for (uint32_t i = 0; i < files[n].bytes; i++) bad |= files[n].known[i] && files[n].data[i] != content(files[n].base + i);
        if (bad) wrong++;
        else if (in) partly++;
        else whole++;
    }
    printf("%d %d %d\n", whole, partly, wrong);
    return 0;
}
