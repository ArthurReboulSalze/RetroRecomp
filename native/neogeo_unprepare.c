/* The files of a Neo Geo romset cut back out of the cartridge image its game holds, for the take-back of an original from its own export (Retro-Recomp's
 * own code, MIT; retrorecomp/neogeo_unprepare.py). The converter's helper: nothing of it goes into a game.
 *
 *     neogeo_unprepare SET CARTRIDGE.neo          in its working directory: 0.bin, 1.bin... and 0.known, 1.known... (255 where a byte is known)
 *
 * The image was made from the files by lithogen, the pinned loader (BSD-3-Clause, after MAME): it lays the files out, undoes the board's scrambling
 * and trims the regions. All of that moves bytes or bits and flips some of them. So no board has its inverse written here: the same loader is run on
 * made-up files whose contents say where each byte is, and the image it gives says where each byte went. Two steps depend on the data and are told
 * apart below: the key of the encrypted sound program is the sum of its first 64 KiB, which the loader leaves in the same 64 KiB, and one board adds
 * a part of its program to another.
 *
 * Nothing here says that a file is right: the caller checks each one against the catalogue's CRC-32 and the game's own record.
 * On its output, one line a file: number, bytes, CRC-32 wanted, known bytes, name. */
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "lithogen_internal.h"
#include "crypt/crypt.h"

static int program_only;                        /* the passes that look at the program's bits leave the other regions alone */
static uint16_t sound_key;
static int real_files;                          /* neogeo_unprepare_checks.c alone: the loader as it runs on a romset */

/* ---- the loader's own sources, with the three places that are told apart ---- */
#define nc_sum16(data, length) ((void)(data), sound_key)
#include "crypt/nc_cmc.c"
#undef nc_sum16

static void add_program(uint8_t *rom)           /* the first step of lithogen_kof2003_decrypt_68k and of its other version */
{
    for (int i = 0; i < 0x100000; i++) rom[0x800000 + i] ^= rom[0x100002 | i];
}
#define OTHER(call) do { if (!program_only) call; } while (0)
#define lithogen_cmc42_gfx_decrypt(...) OTHER(lithogen_cmc42_gfx_decrypt(__VA_ARGS__))
#define lithogen_cmc50_gfx_decrypt(...) OTHER(lithogen_cmc50_gfx_decrypt(__VA_ARGS__))
#define lithogen_cmc50_m1_decrypt(...) OTHER(lithogen_cmc50_m1_decrypt(__VA_ARGS__))
#define lithogen_sfix_decrypt(...) OTHER(lithogen_sfix_decrypt(__VA_ARGS__))
#define lithogen_pcm2_swap(...) OTHER(lithogen_pcm2_swap(__VA_ARGS__))
#define lithogen_pcm2_decrypt(...) OTHER(lithogen_pcm2_decrypt(__VA_ARGS__))
#define lithogen_decrypt_cthd2003(...) OTHER(lithogen_decrypt_cthd2003(__VA_ARGS__))
#define lithogen_decrypt_ct2k3sp(...) OTHER(lithogen_decrypt_ct2k3sp(__VA_ARGS__))
#define lithogen_decrypt_ct2k3sa(...) OTHER(lithogen_decrypt_ct2k3sa(__VA_ARGS__))
#define lithogen_matrimbl_decrypt(...) OTHER(lithogen_matrimbl_decrypt(__VA_ARGS__))
#define lithogen_kof2002b_gfx_decrypt(...) OTHER(lithogen_kof2002b_gfx_decrypt(__VA_ARGS__))
#define lithogen_sx_decrypt(...) OTHER(lithogen_sx_decrypt(__VA_ARGS__))
#define lithogen_cx_decrypt(...) OTHER(lithogen_cx_decrypt(__VA_ARGS__))
#define lithogen_kf2k5uni_sx_decrypt(...) OTHER(lithogen_kf2k5uni_sx_decrypt(__VA_ARGS__))
#define lithogen_kf2k5uni_mx_decrypt(...) OTHER(lithogen_kf2k5uni_mx_decrypt(__VA_ARGS__))
#define lithogen_lans2004_vx_decrypt(...) OTHER(lithogen_lans2004_vx_decrypt(__VA_ARGS__))
#define lithogen_samsho5b_vx_decrypt(...) OTHER(lithogen_samsho5b_vx_decrypt(__VA_ARGS__))
#define lithogen_mslug5b_vx_decrypt(...) OTHER(lithogen_mslug5b_vx_decrypt(__VA_ARGS__))
#define lithogen_mslug5b_cx_decrypt(...) OTHER(lithogen_mslug5b_cx_decrypt(__VA_ARGS__))
#define lithogen_svcboot_cx_decrypt(...) OTHER(lithogen_svcboot_cx_decrypt(__VA_ARGS__))
/* Done twice, the addition is undone: what is left of these two only moves bits. */
#define ADD_FIRST (real_files ? (void)0 : add_program(PBASE))
#define lithogen_kof2003_decrypt_68k(...) (ADD_FIRST, lithogen_kof2003_decrypt_68k(__VA_ARGS__))
#define lithogen_kof2003h_decrypt_68k(...) (ADD_FIRST, lithogen_kof2003h_decrypt_68k(__VA_ARGS__))
#include "recipes.c"
#undef P
#undef S
#undef M
#undef MX
#undef V1
#undef C
#undef PBASE

/* The writer of the image, into memory. */
static uint8_t *image;
static size_t image_bytes, image_room;
static FILE *sink_open(void) { image_bytes = 0; return stderr; }
static size_t sink_write(const void *data, size_t size, size_t count)
{
    const size_t bytes = size * count;
    if (image_bytes + bytes > image_room) {
        image_room = image_bytes + bytes + (8u << 20);
        uint8_t *grown = realloc(image, image_room);
        if (!grown) return 0;
        image = grown;
    }
    if (bytes) memcpy(image + image_bytes, data, bytes);
    image_bytes += bytes;
    return count;
}
#define fopen(path, mode) ((void)(path), sink_open())
#define fwrite(data, size, count, file) ((void)(file), sink_write(data, size, count))
#define fclose(file) ((void)(file), 0)
#define remove(path) ((void)(path))
#include "neowrite.c"
#undef fopen
#undef fwrite
#undef fclose
#undef remove

/* ---- the made-up files ---- */
enum { MAX_FILES = 128 };
typedef struct { const char *name; uint32_t crc, bytes, base; int program; uint8_t *data, *known; } File;
static File files[MAX_FILES];
static int file_count;
typedef enum { ZERO, ONES, DIGIT, NOISE, BIT, OTHER } Contents;
static Contents contents;
static int place;                               /* which digit or bit of the address the contents say */

static uint8_t noise(uint32_t address)
{
    address *= 0x9e3779b1u;
    return (uint8_t)(address >> 24 ^ address >> 13);
}
static uint8_t content(uint32_t address)
{
    unsigned value = 0;
    switch (contents) {
    case ZERO: return 0;
    case ONES: return 0xff;
    case DIGIT: return (uint8_t)((address | 0x80000000u) >> 8 * place);       /* the top bit: a byte of no file never has it */
    case NOISE: return noise(address);
    case OTHER: return noise(address ^ 0x5bd1e995u) ^ (uint8_t)address;       /* neogeo_unprepare_checks.c */
    case BIT: for (unsigned bit = 0; bit < 8; bit++) value |= ((address * 8 + bit) >> place & 1u) << bit;
    }
    return (uint8_t)value;
}
static File *find(const char *name, uint32_t crc)
{
    for (int n = 0; n < file_count; n++)
        if (files[n].crc == crc && !strcmp(files[n].name, name)) return &files[n];
    return NULL;
}
/* The loader asks for a file of the romset: zipio.c's functions, without an archive. */
nc_zipset *nc_zipset_open(const char *const *paths, size_t count, char *error) { (void)paths; (void)count; (void)error; return NULL; }
void nc_zipset_close(nc_zipset *set) { (void)set; }
uint8_t *nc_zipset_read(nc_zipset *set, const char *name, uint32_t crc, size_t expected, size_t *bytes, uint32_t *found)
{
    (void)set; (void)expected;
    const File *file = find(name, crc);
    uint8_t *data = file ? malloc(file->bytes ? file->bytes : 1) : NULL;
    if (!data) return NULL;
    for (uint32_t i = 0; i < file->bytes; i++) data[i] = content(file->base + i);
    *bytes = file->bytes;
    *found = crc;
    return data;
}

static void quiet(lithogen_log_level level, const char *message, void *user) { (void)level; (void)message; (void)user; }
static int fail(const char *why) { fprintf(stderr, "%s\n", why); return 1; }

static int build(const nc_game *game, nc_regions *regions, int scramble)
{
    lithogen_options options;
    lithogen_report report;
    lithogen_options_init(&options);
    options.log = quiet;
    memset(&report, 0, sizeof report);
    if (nc_regions_build(game, NULL, regions, &options, &report) != LITHOGEN_OK) return 0;
    if (!scramble) return 1;
    return nc_recipe_apply(game->cart, regions, report.errstr) == LITHOGEN_OK;
}
/* The whole image of the made-up files, in `image`. */
static int prepare(const nc_game *game)
{
    nc_regions regions;
    lithogen_options options;
    char error[LITHOGEN_ERRSTR_MAX];
    uint32_t number;
    lithogen_options_init(&options);
    options.log = quiet;
    int good = build(game, &regions, 1);
    if (good) {
        nc_apply_meta_sizes(game, &regions, &options);
        good = nc_neo_write(game, &regions, &options, "", &number, error) == LITHOGEN_OK;
    }
    nc_regions_free(&regions);
    return good;
}

static void known(uint32_t address, uint8_t value, uint8_t mask)
{
    for (int n = 0; n < file_count; n++)
        if (address - files[n].base < files[n].bytes) {
            uint8_t *data = files[n].data + (address - files[n].base), *seen = files[n].known + (address - files[n].base);
            *data = (uint8_t)((*data & ~mask) | (value & mask));
            *seen |= mask;
            return;
        }
}

static uint32_t word(const uint8_t *at) { return at[0] | at[1] << 8 | at[2] << 16 | (uint32_t)at[3] << 24; }
static void put_word(uint8_t *at, uint32_t value) { for (int n = 0; n < 4; n++) at[n] = (uint8_t)(value >> 8 * n); }

/* A fixed-graphics ROM smaller than 128 KiB was repeated up to it after the loader (retrorecomp/neogeo.py, mirror_short_fixed_rom). */
static int unrepeat(uint8_t *cart, size_t *bytes, const uint8_t *header)
{
    const uint32_t is = word(cart + 8), was = word(header + 8), from = 4096 + word(cart + 4);
    if (is == was) return 1;
    if (is != 0x20000 || !was || is % was || from + (size_t)is > *bytes) return 0;
    for (uint32_t at = was; at < is; at += was)
        if (memcmp(cart + from, cart + from + at, was)) return 0;
    memmove(cart + from + was, cart + from + is, *bytes - from - is);
    put_word(cart + 8, was);
    *bytes -= is - was;
    return 1;
}

/* The program's bits, when a board moves them inside the bytes: the region alone, a pass for each bit of an address. */
static int program_bits(const nc_game *game, const uint8_t *cart, uint32_t bytes)
{
    nc_game alone = *game;
    while (alone.nregions && alone.regions[0].kind != NC_REG_P) { alone.regions++; alone.nregions--; }
    if (!alone.nregions) return 0;
    alone.nregions = 1;
    uint32_t end = 0;
    for (int n = 0; n < file_count; n++)
        if (files[n].program && files[n].base + files[n].bytes > end) end = files[n].base + files[n].bytes;
    int passes = 0;
    while (end && (uint64_t)(end - 1) * 8 + 7 >> passes) passes++;
    uint8_t *seen[40] = {0};                    /* 0 and 1: the program of empty and of full files, then one a bit */
    program_only = 1;
    int good = passes + 2 <= 40;
    for (int pass = 0; good && pass < passes + 2; pass++) {
        nc_regions regions;
        contents = pass == 0 ? ZERO : pass == 1 ? ONES : BIT;
        place = pass - 2;
        good = build(&alone, &regions, 1) && regions.size[NC_REG_P] >= bytes && (seen[pass] = malloc(bytes)) != NULL;
        if (good) memcpy(seen[pass], regions.data[NC_REG_P], bytes);
        nc_regions_free(&regions);
    }
    program_only = 0;
    for (uint32_t at = 0; good && at < bytes; at++) {
        const uint8_t moved = seen[0][at] ^ seen[1][at], value = cart[4096 + at] ^ seen[0][at];
        for (unsigned bit = 0; bit < 8; bit++) {
            if (!(moved >> bit & 1)) continue;
            uint32_t address = 0;
            for (int pass = 0; pass < passes; pass++) address |= (uint32_t)((seen[pass + 2][at] ^ seen[0][at]) >> bit & 1) << pass;
            known(address >> 3, (uint8_t)((value >> bit & 1) << (address & 7)), (uint8_t)(1u << (address & 7)));
        }
    }
    for (int pass = 0; pass < 40; pass++) free(seen[pass]);
    return good;
}

/* What add_program left out: the same addition, on the files. */
static int add_program_back(const nc_game *game)
{
    uint8_t *digits[4] = {0};
    int good = 1;
    program_only = 1;
    for (int digit = 0; good && digit < 4; digit++) {
        nc_regions regions;
        contents = DIGIT;
        place = digit;
        good = build(game, &regions, 0) && regions.size[NC_REG_P] >= 0x900000 && (digits[digit] = malloc(0x900000)) != NULL;
        if (good) memcpy(digits[digit], regions.data[NC_REG_P], 0x900000);
        nc_regions_free(&regions);
    }
    program_only = 0;
    for (uint32_t i = 0; good && i < 0x100000; i++) {
        uint32_t address[2];
        const uint32_t at[2] = {0x800000 + i, 0x100002 | i};
        File *owner[2] = {0};
        for (int side = 0; side < 2; side++) {
            address[side] = 0;
            for (int digit = 0; digit < 4; digit++) address[side] |= (uint32_t)digits[digit][at[side]] << 8 * digit;
            if (address[side] >> 31)
                for (int n = 0; n < file_count; n++)
                    if ((address[side] & 0x7fffffffu) - files[n].base < files[n].bytes) owner[side] = &files[n];
            address[side] &= 0x7fffffffu;
        }
        if (!owner[0]) continue;
        const uint32_t to = address[0] - owner[0]->base;
        if (owner[1]) {
            owner[0]->data[to] ^= owner[1]->data[address[1] - owner[1]->base];
            owner[0]->known[to] &= owner[1]->known[address[1] - owner[1]->base];
        } else owner[0]->known[to] = 0;
    }
    for (int digit = 0; digit < 4; digit++) free(digits[digit]);
    return good;
}

/* The files a set loads, each with a place of its own in one address space: the program's first. */
static int list_files(const nc_game *game)
{
    uint32_t base = 0;
    for (int r = 0; r < game->nregions; r++) {
        File *current = NULL;
        for (int n = 0; n < game->regions[r].nloads; n++) {
            const nc_load *load = &game->loads[game->regions[r].load0 + n];
            if (load->kind == NC_LOAD) {
                current = NULL;
                if (!load->group || find(load->file, load->crc)) continue;
                if (file_count == MAX_FILES) return 0;
                current = &files[file_count++];
                *current = (File){.name = load->file, .crc = load->crc, .bytes = load->length, .base = base, .program = game->regions[r].kind == NC_REG_P};
            } else if ((load->kind == NC_CONTINUE || load->kind == NC_IGNORE) && current) current->bytes += load->length;
            else if (load->kind == NC_RELOAD) continue;
            if (current) base = current->base + current->bytes;
        }
    }
    for (int n = 0; n < file_count; n++) {
        files[n].data = calloc(files[n].bytes + 1, 1);
        files[n].known = calloc(files[n].bytes + 1, 1);
        if (!files[n].data || !files[n].known) return 0;
    }
    return base < 0x40000000u;
}

static int written(const char *suffix, int number, const uint8_t *data, uint32_t bytes)
{
    char name[32];
    snprintf(name, sizeof name, "%d.%s", number, suffix);
    FILE *out = fopen(name, "wb");
    if (!out) return 0;
    const int good = fwrite(data, 1, bytes, out) == bytes;
    return !fclose(out) && good;
}

int main(int argc, char **argv)
{
    if (argc != 3) return fail("neogeo_unprepare SET CARTRIDGE.neo");
    const int index = lithogen_find_game(argv[1]);
    if (index < 0) return fail("a set the loader does not know");
    const nc_game *game = &nc_games[index];
    FILE *in = fopen(argv[2], "rb");
    if (!in) return fail("the cartridge image cannot be opened");
    fseek(in, 0, SEEK_END);
    const long length = ftell(in);
    fseek(in, 0, SEEK_SET);
    size_t bytes = length > 4096 ? (size_t)length : 0;
    uint8_t *cart = malloc(bytes + 1);
    if (!bytes || !cart || fread(cart, 1, bytes, in) != bytes) return fail("the cartridge image cannot be read");
    fclose(in);
    if (!list_files(game)) return fail("the set has too many files");
    /* The image of empty files: its sizes are the set's. */
    contents = ZERO;
    if (!prepare(game)) return fail("the loader does not prepare this set");
    if (!unrepeat(cart, &bytes, image) || bytes != image_bytes || memcmp(cart, image, 28)) return fail("this image was not made from this set");
    const uint32_t program = word(cart + 4), sound = 4096 + program + word(cart + 8);
    for (uint32_t i = 0; i < 0x10000 && i < word(cart + 12); i++) sound_key = (uint16_t)(sound_key + cart[sound + i]);
    if (!prepare(game)) return fail("the loader does not prepare this set");
    uint8_t *empty = malloc(bytes);
    uint32_t *source = calloc(bytes, sizeof *source);
    if (!empty || !source) return fail("not enough memory");
    memcpy(empty, image, bytes);
    contents = DIGIT;
    for (place = 0; place < 4; place++) {
        if (!prepare(game)) return fail("the loader does not prepare this set");
        for (size_t at = 4096; at < bytes; at++) source[at] |= (uint32_t)(image[at] ^ empty[at]) << 8 * place;
    }
    contents = NOISE;                           /* what the four passes say, tried on other contents */
    if (!prepare(game)) return fail("the loader does not prepare this set");
    int bits = 0;
    for (size_t at = 4096; at < bytes; at++) {
        const uint32_t address = source[at] & 0x7fffffffu;
        if (source[at] >> 31 && (image[at] ^ empty[at]) == noise(address)) known(address, cart[at] ^ empty[at], 0xff);
        else if (at < 4096 + (size_t)program && image[at] != empty[at]) bits = 1;
    }
    free(source);
    free(empty);
    if (bits) {
        for (int n = 0; n < file_count; n++)    /* a byte whose bits were moved may have passed by chance */
            if (files[n].program) memset(files[n].known, 0, files[n].bytes);
        if (!program_bits(game, cart, program)) return fail("not enough memory");
    }
    if (!strncmp(game->cart, "pvc_kf2k3", 9) && !add_program_back(game)) return fail("not enough memory");
    for (int n = 0; n < file_count; n++) {
        uint32_t count = 0;
        for (uint32_t i = 0; i < files[n].bytes; i++) count += (files[n].known[i] = files[n].known[i] == 0xff ? 0xff : 0) & 1;
        if (!written("bin", n, files[n].data, files[n].bytes) || (count != files[n].bytes && !written("known", n, files[n].known, files[n].bytes)))
            return fail("a file cannot be written");
        printf("%d %u %u %u %s\n", n, files[n].bytes, files[n].crc, count, files[n].name);
    }
    return 0;
}
