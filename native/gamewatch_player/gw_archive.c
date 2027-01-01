/* The .mgw file, read within its bounds. MIT, Retro-Recomp.
 *
 * A .mgw is a tar archive (version 7, often with wrong checksums, which are not looked at) packed with bzip2: main.bs and unit1.bs (Lua
 * text as a stream of word numbers), .rle pictures and .pcm sounds. This file gives the engine the functions of its gwrom.h and bsreader.h:
 * the archive is unpacked once, up to MAX_UNPACKED bytes, every entry is checked to lie inside it, and the word stream stops at the end of
 * its entry. The table of words is the engine's own (bstree.h). */
#include <gwrom.h>
#include <bsreader.h>
#include <bstree.h>
#include <bzlib.h>
#include <limits.h>
#include <stdlib.h>
#include <string.h>
#include "gw_player.h"

#define MAX_UNPACKED (64u * 1024 * 1024)
#define MAX_ENTRIES 4096
#define MAX_LITERAL 512

typedef struct { char name[101]; unsigned char *data; size_t size; } Entry;
static Entry entries[MAX_ENTRIES];
static int entry_count;
static const unsigned char *start_text;
static size_t start_size;

void bz_internal_error(int code) { (void)code; }        /* BZ_NO_STDIO: the library asks the program for it */

void gw_archive_start_script(const void *text, size_t size) { start_text = text; start_size = text ? size : 0; }

static int unpack(const void *data, size_t size, void **out, size_t *out_size) {
    size_t cap = 4u * 1024 * 1024;
    if (size < 4 || size > UINT_MAX || memcmp(data, "BZh", 3)) return GWROM_INVALID_ROM;
    for (;; cap = cap * 4 > MAX_UNPACKED ? MAX_UNPACKED : cap * 4) {
        unsigned length = (unsigned)cap;
        char *buffer = malloc(cap);
        if (!buffer) return GWROM_NO_MEMORY;
        int result = BZ2_bzBuffToBuffDecompress(buffer, &length, (char *)data, (unsigned)size, 0, 0);
        if (result == BZ_OK) { *out = buffer; *out_size = length; return GWROM_OK; }
        free(buffer);
        if (result == BZ_MEM_ERROR) return GWROM_NO_MEMORY;
        if (result != BZ_OUTBUFF_FULL || cap == MAX_UNPACKED) return GWROM_INVALID_ROM;
    }
}

/* An octal field of a tar header; -1 when it is none. */
static long long octal(const char *text, int length) {
    long long value = 0;
    int i = 0, digits = 0;
    while (i < length && text[i] == ' ') ++i;
    for (; i < length && text[i] >= '0' && text[i] <= '7'; ++i, ++digits) value = value * 8 + (text[i] - '0');
    return digits && (i == length || text[i] == 0 || text[i] == ' ') ? value : -1;
}

static int list(unsigned char *data, size_t size) {
    size_t at = 0;
    entry_count = 0;
    while (size - at >= 512 && data[at]) {
        const char *header = (const char *)data + at;
        const long long length = octal(header + 124, 12);
        at += 512;
        if (length < 0 || (unsigned long long)length > size - at || entry_count == MAX_ENTRIES) return GWROM_INVALID_ROM;
        Entry *entry = &entries[entry_count++];
        memcpy(entry->name, header, 100);
        entry->name[100] = 0;
        entry->data = data + at;
        entry->size = (size_t)length;
        const size_t whole = ((size_t)length + 511) & ~(size_t)511;
        if (whole > size - at) break;       /* the last entry, without the zeros after it */
        at += whole;
    }
    return entry_count ? GWROM_OK : GWROM_INVALID_ROM;
}

static int find(gwrom_entry_t *file, gwrom_t *rom, const char *name) {
    (void)rom;
    memset(file, 0, sizeof *file);
    if (start_text && !strcmp(name, "main.bs")) {
        file->name = "main.bs"; file->data = (void *)start_text; file->size = start_size;
        return GWROM_OK;
    }
    for (int i = 0; i < entry_count; ++i)
        if (!strcmp(entries[i].name, name)) {
            file->name = entries[i].name; file->data = entries[i].data; file->size = entries[i].size;
            return GWROM_OK;
        }
    return GWROM_ENTRY_NOT_FOUND;
}

static void iterate(gwrom_t *rom, int (*callback)(gwrom_entry_t *, gwrom_t *)) {
    gwrom_entry_t file;
    for (int i = 0; i < entry_count; ++i) {
        memset(&file, 0, sizeof file);
        file.name = entries[i].name; file.data = entries[i].data; file.size = entries[i].size;
        if (!callback(&file, rom)) return;
    }
}

static void destroy(gwrom_t *rom) { free(rom->data); rom->data = NULL; entry_count = 0; }

int gwrom_init(gwrom_t *rom, void *data, size_t size, uint32_t flags) {
    memset(rom, 0, sizeof *rom);
    int result = unpack(data, size, &rom->data, &rom->size);
    if (result != GWROM_OK) return result;
    if ((result = list(rom->data, rom->size)) != GWROM_OK) { free(rom->data); rom->data = NULL; return result; }
    rom->flags = flags; rom->destroy = destroy; rom->find = find; rom->iterate = iterate;
    return GWROM_OK;
}

void gwrom_destroy(gwrom_t *rom) { if (rom->destroy) rom->destroy(rom); }

const char *gwrom_error_message(int error) {
    return error == GWROM_OK ? "no error" : error == GWROM_NO_MEMORY ? "out of memory"
         : error == GWROM_ENTRY_NOT_FOUND ? "a file the game needs is not in the .mgw" : "not a .mgw file, or a damaged one";
}

/* --- the script's words ------------------------------------------------------------------------------------------------------- */

typedef struct { const unsigned char *data; size_t size, at; unsigned char bit; int plain; char literal[MAX_LITERAL]; } Words;

static void *begin(Words *words, const void *data) {
    if (!words) return NULL;
    memset(words, 0, sizeof *words);
    words->data = data; words->bit = 128;
    if (data == start_text && start_text) { words->size = start_size; words->plain = 1; return words; }
    for (int i = 0; i < entry_count; ++i) if (entries[i].data == data) { words->size = entries[i].size; break; }
    return words;
}
/* For the engine itself, which frees it. */
void *bsnew(void *data) { return begin(malloc(sizeof(Words)), data); }
/* For a script (the staged functions.c): a block of the script's own memory, pushed on its stack, which lives as long as what reads it. */
void *gw_words_new(lua_State *L, void *data) { return begin(lua_newuserdata(L, sizeof(Words)), data); }

static int next_bit(Words *words) {
    if (words->at >= words->size) return -1;
    const int bit = (words->data[words->at] & words->bit) != 0;
    if (!(words->bit >>= 1)) { words->bit = 128; ++words->at; }
    return bit;
}

const char *bsread(lua_State *L, void *stream, size_t *size) {
    Words *words = stream;
    (void)L;
    *size = 0;
    if (words->plain) {
        words->plain = 0;
        *size = words->size; words->at = words->size;
        return *size ? (const char *)words->data : NULL;
    }
    const bsnode_t *node = BS_ROOT;
    while (node->token == -1) {
        const int bit = next_bit(words);
        if (bit < 0) return NULL;           /* the entry ends without its end mark: so does the text */
        node = bit ? node->right : node->left;
    }
    if (node->token == BS_EOF) return NULL;
    if (node->token != BS_LITERAL) { *size = tokens[node->token].len; return tokens[node->token].literal; }
    if (words->bit == 128) next_bit(words); /* the writer leaves one bit there */
    size_t length = 0;
    while (length < MAX_LITERAL) {
        int byte = 0;
        for (int i = 0; i < 8; ++i) { const int bit = next_bit(words); if (bit < 0) return NULL; byte = byte << 1 | bit; }
        if (!byte) break;
        words->literal[length++] = (char)byte;
    }
    *size = length;
    return words->literal;
}
