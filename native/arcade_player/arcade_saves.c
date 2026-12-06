/* See arcade_saves.h. MIT, Retro-Recomp. */
#include "platform_io.h"
#include <stdlib.h>
#include <string.h>
#include "arcade_core.h"
#include "arcade_saves.h"
#include "cart_save.h"

/* The image: for every piece its name (NAME bytes, zeros after it) and its size, in the board's order; then the pieces' bytes. */
enum { NAME = 24, ENTRY = NAME + 4, LIMIT = 1 << 20, CHECK_MS = 500, LONGEST_MS = 60000 };
static const RrCartSaveFormat format = {{'R', 'R', 'A', 'R', 'C', 'S', 'V', '1'}, RR_CART_SAVE_SET_ASIDE | RR_CART_SAVE_NOTICE_UNREADABLE, LIMIT, 0, 16};
static RrCartSave file = {&format, NULL, NULL};
static uint8_t *image;
static uint64_t looked, same;                   /* the last look; the last one that found the memory as the file has it */
static bool effects = true, refused, fresh;

static void put32(uint8_t *at, uint32_t value) { for (int n = 0; n < 4; ++n) at[n] = (uint8_t)(value >> (8 * n)); }

/* 0: the set keeps nothing, or its table cannot be held. */
static size_t image_bytes(void)
{
    const ArcadeBoard *board = arcade_machine();
    size_t total = 0;
    for (int n = 0; n < board->save_count; ++n) {
        const ArcadeSave *save = &board->saves[n];
        if (!save->bytes || save->bytes > LIMIT || !save->id || strlen(save->id) >= NAME) return 0;
        total += ENTRY + save->bytes;
    }
    return total <= LIMIT ? total : 0;
}

static void write_directory(uint8_t *out)
{
    const ArcadeBoard *board = arcade_machine();
    memset(out, 0, (size_t)board->save_count * ENTRY);
    for (int n = 0; n < board->save_count; ++n) {
        memcpy(out + n * ENTRY, board->saves[n].id, strlen(board->saves[n].id));
        put32(out + n * ENTRY + NAME, (uint32_t)board->saves[n].bytes);
    }
}

static void take(uint8_t *out)
{
    const ArcadeBoard *board = arcade_machine();
    write_directory(out);
    out += (size_t)board->save_count * ENTRY;
    for (int n = 0; n < board->save_count; ++n) { board->saves[n].get(out); out += board->saves[n].bytes; }
}

/* An image of exactly image_bytes(): refused, nothing changed, unless it holds these very pieces. */
static bool give(const uint8_t *in)
{
    const ArcadeBoard *board = arcade_machine();
    uint8_t wanted[ARCADE_SAVES * ENTRY];
    const size_t directory = (size_t)board->save_count * ENTRY;
    write_directory(wanted);
    if (memcmp(in, wanted, directory)) return false;
    in += directory;
    for (int n = 0; n < board->save_count; ++n) { board->saves[n].put(in); in += board->saves[n].bytes; }
    return true;
}

static const uint8_t *install(void *context, const uint8_t *payload)
{
    (void)context;
    if (payload && !give(payload)) { refused = true; return NULL; }         /* a whole file with other pieces: left alone, nothing is saved over it */
    fresh = payload == NULL;
    take(image);
    return image;
}

static void release(void)
{
    free(image); free(file.saved); free(file.observed);
    image = file.saved = file.observed = NULL;
}

bool arcade_saves_begin(const wchar_t *path)
{
    const size_t size = image_bytes();
    static wchar_t chosen[32768];
    rr_cart_save_reset(&file);
    looked = same = 0; effects = true; refused = false; fresh = false;
    release();
    if (!arcade_machine()->save_count) return true;
    if (!size) { refused = true; return false; }
    if (!path && !rr_cart_save_path(chosen, 32768)) { refused = true; return false; }
    image = malloc(size); file.saved = malloc(size); file.observed = malloc(size);
    if (image && file.saved && file.observed && rr_cart_save_open(&file, path ? path : chosen, size, NULL, install, NULL)) return true;
    if (!file.notice) refused = true;
    release();
    return false;
}

void arcade_saves_frame(uint64_t now_ms)
{
    if (!rr_cart_save_active(&file) || !effects || now_ms - looked < CHECK_MS) return;
    looked = now_ms;
    take(image);
    /* Two quiet seconds, or a minute without them: a cabinet whose work RAM has the battery changes it at every frame. The bytes are those of one frame's end. */
    const size_t size = image_bytes();
    if (!same || !memcmp(file.saved, image, size)) same = now_ms;
    const bool overdue = now_ms - same >= LONGEST_MS;
    if (overdue) same = now_ms;                             /* written or not, the next one is a minute away */
    rr_cart_save_flush(&file, image, size, NULL, now_ms, overdue);          /* a failed write is tried again ten seconds later */
}

void arcade_saves_side_effects(bool allowed) { effects = allowed; }

size_t arcade_saves_session(void *out, size_t capacity)
{
    const size_t size = image_bytes();
    if (!out || !size) return size;
    if (capacity < size) return 0;
    take(out);
    return size;
}

bool arcade_saves_session_put(const void *in, size_t size) { return in && size && size == image_bytes() && give(in); }

bool arcade_saves_commit(void)
{
    if (!rr_cart_save_active(&file)) return false;
    take(image);
    return rr_cart_save_commit(&file, image, image_bytes(), NULL);
}

bool arcade_saves_close(void)
{
    bool written = true;
    if (rr_cart_save_active(&file) && effects) {
        take(image);
        written = rr_cart_save_flush(&file, image, image_bytes(), NULL, looked, true);
    }
    rr_cart_save_reset(&file);
    release();
    return written;
}

unsigned arcade_saves_notice(void) { return refused ? 2 : file.notice; }
bool arcade_saves_fresh(void) { return fresh && rr_cart_save_active(&file); }
