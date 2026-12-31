/* The cartridge save file beside the game, shared by the Mega Drive (md_battery.c), the Super Nintendo (snes_battery.c) and the
 * PC Engine (pce_backup.c): a versioned 112-byte header, then the bytes the game wrote. Load at start, save when the memory has
 * been quiet for two seconds or at once with force, atomic write (a staged file, then a replace). A machine file describes its
 * format (RrCartSaveFormat) and owns one RrCartSave; the rules are written once, here. Original RetroRecomp code: MIT. */
#ifndef RR_CART_SAVE_H
#define RR_CART_SAVE_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <wchar.h>

enum {
    /* A file the game cannot use is moved to "<file>.unusable-N" and the game starts blank, with notice 1 (notice 2 when it
     * cannot be moved: the file stays untouched and nothing is saved this session). Without the flag such a file is left
     * alone, the open fails and nothing is saved. Never deleted, never overwritten. */
    RR_CART_SAVE_SET_ASIDE = 1
};

/* RrCartSave.notice, what the player is to be told of the file found at the start, then of a write that failed; the numbers of hostkit.h's RrhkMachine.save_notice. */
enum {
    RR_CART_SAVE_NOTICE_ASIDE = 1,   /* an unusable file was set aside, the game starts blank */
    RR_CART_SAVE_NOTICE_OFF = 2,     /* it could not be: the file stays untouched, saving is off */
    RR_CART_SAVE_NOTICE_HELD = 3,    /* another program holds the file (save_read.h): left alone for the whole run, saving is off */
    RR_CART_SAVE_NOTICE_LEFT = 4,    /* an unusable file, without RR_CART_SAVE_SET_ASIDE: left alone, saving is off; the machine has its own words */
    RR_CART_SAVE_NOTICE_FAILED = 5   /* the last write failed (a full disk, a folder closed to it): the file is as it was, tried again; gone once one succeeds */
};

typedef struct {
    uint8_t magic[8];
    unsigned flags;            /* RR_CART_SAVE_* */
    size_t capacity;           /* the largest memory (and the size of the two buffers below) */
    unsigned identity_words;   /* 32-bit words stored from header offset 16 that the file must repeat (0 or 3) */
    unsigned hash_offset;      /* the FNV-1a 64 of the memory: low word here, high word 4 bytes after */
} RrCartSaveFormat;

typedef struct {
    const RrCartSaveFormat *format;
    uint8_t *saved, *observed;   /* `format->capacity` bytes each, owned by the machine file */
    wchar_t path[32768];
    bool active;
    unsigned notice;             /* RR_CART_SAVE_NOTICE_*; 0: nothing to say */
    uint64_t last_check, last_changed, retry_at;
} RrCartSave;

/* "<exe folder>/datas/saves/<game>-<card>.rrsram" */
bool rr_cart_save_path(wchar_t *path, size_t capacity);
/* Back to "nothing opened": inactive, no notice. */
void rr_cart_save_reset(RrCartSave *save);
/* Called once with the checked file's bytes (NULL when there is nothing to load: no file, or one set aside) so the machine
 * takes them; it returns the machine's memory, which is what is saved from then on. */
typedef const uint8_t *(*RrCartSaveInstall)(void *context, const uint8_t *payload);
/* Opens the file for a memory of `size` bytes. `words` are the identity words of the format. True: saving is on, or `path` is
 * NULL (off by design). False: refused (size, path or an unusable or unreadable file), the game starts anyway. A file that cannot be
 * read is tried again for two seconds: most programs let it go by then. */
bool rr_cart_save_open(RrCartSave *save, const wchar_t *path, size_t size, const uint32_t *words,
                       RrCartSaveInstall install, void *context);
/* True once a file is open. */
bool rr_cart_save_active(const RrCartSave *save);
/* Writes the memory when it has been quiet for two seconds, or at once with force. False: this write failed (retried later, RR_CART_SAVE_NOTICE_FAILED).
 * Call only when active. `memory` NULL: only the pacing is applied. */
bool rr_cart_save_flush(RrCartSave *save, const uint8_t *memory, size_t size, const uint32_t *words, uint64_t now_ms, bool force);
/* A multiplayer match ended cleanly: the host writes the memory as it is now to its own file once, atomically, and keeps the file it
 * replaces as "<file>.bak" (the previous save, one step back; save_read.h). A program that has the file open is waited for, two seconds at
 * most. False when no file is open, the previous one could not be kept or the new one written: the file and its .bak are then untouched. Call only from the host's session hook (hostkit.h
 * session_save_commit); during a match nobody flushes. */
bool rr_cart_save_commit(RrCartSave *save, const uint8_t *memory, size_t size, const uint32_t *words);
#endif
